"""
Direct (non-LLM) handlers for group wallet operations.

All reads and writes go straight to SQLite — no agent round-trip.
SQL replaces the old soft-delete/dedup pattern: role='removed' is a real
column value, and re-joining is a simple UPDATE.
"""

from datetime import datetime

from greennode_agentbase import RequestContext

from core.db import get_conn
from core.loop import _run_async


# ─── Async helpers ────────────────────────────────────────────────────────────

async def _list_groups_async(user_id: str) -> list:
    conn = get_conn()
    rows = conn.execute(
        """SELECT g.id, g.name, gm.role, gm.joined_at
           FROM group_members gm JOIN groups g ON g.id = gm.group_id
           WHERE gm.user_id=? AND gm.role != 'removed'
           ORDER BY gm.joined_at DESC""",
        (user_id,),
    ).fetchall()
    return [{"id": r["id"], "name": r["name"], "role": r["role"]} for r in rows]


async def _get_members_async(group_id: str) -> list:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM group_members WHERE group_id=? AND role != 'removed' ORDER BY joined_at",
        (group_id,),
    ).fetchall()
    return [
        {"user_id": r["user_id"], "nickname": r["nickname"], "role": r["role"], "joined_at": r["joined_at"]}
        for r in rows
    ]


async def _create_group_async(user_id: str, group_name: str, nickname: str) -> dict:
    slug = group_name.lower().strip().replace(" ", "-")
    ts = datetime.now().strftime("%m%d%H%M")
    group_id = f"grp-{slug}-{ts}"
    now = datetime.now().isoformat()
    conn = get_conn()
    conn.execute(
        "INSERT INTO groups (id, name, created_by, created_at) VALUES (?,?,?,?)",
        (group_id, group_name, user_id, now),
    )
    conn.execute(
        "INSERT INTO group_members (group_id, user_id, nickname, role, joined_at) VALUES (?,?,?,?,?)",
        (group_id, user_id, nickname, "owner", now),
    )
    conn.commit()
    return {"group_id": group_id, "group_name": group_name}


async def _join_group_async(user_id: str, group_id: str, nickname: str) -> dict:
    conn = get_conn()
    group = conn.execute("SELECT * FROM groups WHERE id=?", (group_id,)).fetchone()
    if not group:
        raise ValueError(f"Nhóm '{group_id}' không tồn tại.")
    existing = conn.execute(
        "SELECT role FROM group_members WHERE group_id=? AND user_id=?",
        (group_id, user_id),
    ).fetchone()
    now = datetime.now().isoformat()
    if existing:
        if existing["role"] == "removed":
            conn.execute(
                "UPDATE group_members SET role='member', nickname=?, updated_at=? WHERE group_id=? AND user_id=?",
                (nickname, now, group_id, user_id),
            )
            conn.commit()
        # already active member — silently succeed
    else:
        conn.execute(
            "INSERT INTO group_members (group_id, user_id, nickname, role, joined_at) VALUES (?,?,?,?,?)",
            (group_id, user_id, nickname, "member", now),
        )
        conn.commit()
    return {"group_id": group_id, "group_name": group["name"]}


async def _update_nickname_async(user_id: str, group_id: str, nickname: str) -> dict:
    conn = get_conn()
    result = conn.execute(
        "UPDATE group_members SET nickname=?, updated_at=? WHERE group_id=? AND user_id=? AND role != 'removed'",
        (nickname, datetime.now().isoformat(), group_id, user_id),
    )
    conn.commit()
    if result.rowcount == 0:
        raise ValueError(f"Bạn không phải thành viên của nhóm '{group_id}'.")
    return {"group_id": group_id, "nickname": nickname}


async def _kick_member_async(caller_id: str, group_id: str, target_id: str) -> dict:
    conn = get_conn()
    caller = conn.execute(
        "SELECT role FROM group_members WHERE group_id=? AND user_id=?",
        (group_id, caller_id),
    ).fetchone()
    if not caller or caller["role"] != "owner":
        raise PermissionError("Chỉ chủ nhóm mới có thể xóa thành viên.")
    result = conn.execute(
        "UPDATE group_members SET role='removed', updated_at=? WHERE group_id=? AND user_id=? AND role != 'removed'",
        (datetime.now().isoformat(), group_id, target_id),
    )
    conn.commit()
    if result.rowcount == 0:
        raise ValueError(f"Thành viên '{target_id}' không tồn tại trong nhóm.")
    return {"group_id": group_id, "removed_user_id": target_id}


async def _leave_group_async(user_id: str, group_id: str) -> dict:
    conn = get_conn()
    result = conn.execute(
        "UPDATE group_members SET role='removed', updated_at=? WHERE group_id=? AND user_id=? AND role != 'removed'",
        (datetime.now().isoformat(), group_id, user_id),
    )
    conn.commit()
    if result.rowcount == 0:
        raise ValueError(f"Bạn không phải thành viên của nhóm '{group_id}'.")
    return {"group_id": group_id, "removed_user_id": user_id}


# ─── Sync handlers ────────────────────────────────────────────────────────────

def handle_list_groups(payload: dict, context: RequestContext) -> dict:
    user_id = context.user_id or payload.get("user_id", "")
    if not user_id:
        return {"status": "error", "error": "Missing X-GreenNode-AgentBase-User-Id header"}
    return {"status": "success", "groups": _run_async(_list_groups_async(user_id))}


def handle_group_members(payload: dict, context: RequestContext) -> dict:
    group_id = payload.get("group_id", "").strip()
    if not group_id:
        return {"status": "error", "error": "Missing group_id"}
    return {"status": "success", "group_id": group_id, "members": _run_async(_get_members_async(group_id))}


def handle_create_group(payload: dict, context: RequestContext) -> dict:
    user_id = context.user_id or payload.get("user_id", "")
    group_name = payload.get("group_name", "").strip()
    nickname = payload.get("nickname", "").strip() or user_id
    if not user_id:
        return {"status": "error", "error": "Missing X-GreenNode-AgentBase-User-Id header"}
    if not group_name:
        return {"status": "error", "error": "Missing group_name"}
    try:
        return {"status": "success", **_run_async(_create_group_async(user_id, group_name, nickname))}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def handle_join_group(payload: dict, context: RequestContext) -> dict:
    user_id = context.user_id or payload.get("user_id", "")
    group_id = payload.get("group_id", "").strip()
    nickname = payload.get("nickname", "").strip() or user_id
    if not user_id:
        return {"status": "error", "error": "Missing X-GreenNode-AgentBase-User-Id header"}
    if not group_id:
        return {"status": "error", "error": "Missing group_id"}
    try:
        return {"status": "success", **_run_async(_join_group_async(user_id, group_id, nickname))}
    except ValueError as exc:
        return {"status": "error", "error": str(exc)}
    except Exception as exc:
        return {"status": "error", "error": f"Lỗi: {exc}"}


def handle_update_nickname(payload: dict, context: RequestContext) -> dict:
    user_id = context.user_id or payload.get("user_id", "")
    group_id = payload.get("group_id", "").strip()
    nickname = payload.get("nickname", "").strip()
    if not user_id:
        return {"status": "error", "error": "Missing X-GreenNode-AgentBase-User-Id header"}
    if not group_id or not nickname:
        return {"status": "error", "error": "Missing group_id or nickname"}
    try:
        return {"status": "success", **_run_async(_update_nickname_async(user_id, group_id, nickname))}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def handle_kick_member(payload: dict, context: RequestContext) -> dict:
    user_id = context.user_id or payload.get("user_id", "")
    group_id = payload.get("group_id", "").strip()
    target_user_id = payload.get("target_user_id", "").strip()
    if not user_id or not group_id or not target_user_id:
        return {"status": "error", "error": "Missing group_id or target_user_id"}
    if target_user_id == user_id:
        return {"status": "error", "error": "Dùng leave_group để rời khỏi nhóm."}
    try:
        return {"status": "success", **_run_async(_kick_member_async(user_id, group_id, target_user_id))}
    except (PermissionError, ValueError) as exc:
        return {"status": "error", "error": str(exc)}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def handle_leave_group(payload: dict, context: RequestContext) -> dict:
    user_id = context.user_id or payload.get("user_id", "")
    group_id = payload.get("group_id", "").strip()
    if not user_id or not group_id:
        return {"status": "error", "error": "Missing group_id"}
    try:
        return {"status": "success", **_run_async(_leave_group_async(user_id, group_id))}
    except ValueError as exc:
        return {"status": "error", "error": str(exc)}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}
