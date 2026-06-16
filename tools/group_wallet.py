"""
Group wallet LangChain tools.

All data is stored in SQLite (groups, group_members, group_transactions).
AgentBase Memory is no longer used for group data.
"""

import uuid
from datetime import datetime
from langchain_core.tools import tool
from langgraph.config import get_config

from core.db import get_conn


def _get_actor_id() -> str:
    try:
        config = get_config()
        return config["configurable"].get("actor_id", "default-user")
    except Exception:
        return "default-user"


def _slugify(name: str) -> str:
    return name.lower().strip().replace(" ", "-")


def _fmt_gtx(row) -> str:
    sign = "+" if row["amount"] > 0 else ""
    line = (
        f"Date:{row['date']} | Amount:{sign}{row['amount']:,.0f} VND"
        f" | Merchant:{row['merchant']} | Category:{row['category']}"
        f" | Member:{row['user_id']}"
    )
    if row["note"]:
        line += f" | Note:{row['note']}"
    return line


# ─── Tools ────────────────────────────────────────────────────────────────────

@tool
async def create_group_wallet(group_name: str, your_nickname: str = "") -> str:
    """Create a new shared group wallet.

    Args:
        group_name: Friendly name for the group (e.g. "Nhóm bạn thân", "Du lịch Đà Nẵng").
        your_nickname: Your display name in the group. Defaults to your user ID.
    """
    actor_id = _get_actor_id()
    nickname = your_nickname.strip() or actor_id
    ts = datetime.now().strftime("%m%d%H%M")
    group_id = f"grp-{_slugify(group_name)}-{ts}"
    now = datetime.now().isoformat()
    conn = get_conn()
    conn.execute(
        "INSERT INTO groups (id, name, created_by, created_at) VALUES (?,?,?,?)",
        (group_id, group_name, actor_id, now),
    )
    conn.execute(
        "INSERT INTO group_members (group_id, user_id, nickname, role, joined_at) VALUES (?,?,?,?,?)",
        (group_id, actor_id, nickname, "owner", now),
    )
    conn.commit()
    return (
        f"✅ Đã tạo ví nhóm **{group_name}**!\n"
        f"Group ID: `{group_id}`\n\n"
        f"Chia sẻ Group ID này để các thành viên khác tham gia."
    )


@tool
async def join_group_wallet(group_id: str, your_nickname: str = "") -> str:
    """Join an existing group wallet using its group ID.

    Args:
        group_id: The group ID shared by the group creator.
        your_nickname: Your display name in the group. Defaults to your user ID.
    """
    actor_id = _get_actor_id()
    conn = get_conn()
    row = conn.execute("SELECT * FROM groups WHERE id=?", (group_id,)).fetchone()
    if not row:
        return f"❌ Không tìm thấy nhóm `{group_id}`. Kiểm tra lại Group ID."
    existing = conn.execute(
        "SELECT role FROM group_members WHERE group_id=? AND user_id=?",
        (group_id, actor_id),
    ).fetchone()
    if existing:
        if existing["role"] == "removed":
            # Re-join after being removed
            conn.execute(
                "UPDATE group_members SET role='member', nickname=?, updated_at=? WHERE group_id=? AND user_id=?",
                (your_nickname.strip() or actor_id, datetime.now().isoformat(), group_id, actor_id),
            )
            conn.commit()
            return f"✅ Đã tham gia lại nhóm **{row['name']}**!"
        return f"ℹ️ Bạn đã là thành viên của nhóm **{row['name']}** rồi."
    nickname = your_nickname.strip() or actor_id
    now = datetime.now().isoformat()
    conn.execute(
        "INSERT INTO group_members (group_id, user_id, nickname, role, joined_at) VALUES (?,?,?,?,?)",
        (group_id, actor_id, nickname, "member", now),
    )
    conn.commit()
    return f"✅ Đã tham gia nhóm **{row['name']}**!"


@tool
async def update_group_nickname(group_id: str, new_nickname: str) -> str:
    """Update your display nickname in a group wallet.

    Args:
        group_id: The group ID to update your nickname in.
        new_nickname: Your new display name in this group.
    """
    actor_id = _get_actor_id()
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM group_members WHERE group_id=? AND user_id=?",
        (group_id, actor_id),
    ).fetchone()
    if not row:
        return f"❌ Bạn không phải thành viên của nhóm `{group_id}`."
    conn.execute(
        "UPDATE group_members SET nickname=?, updated_at=? WHERE group_id=? AND user_id=?",
        (new_nickname, datetime.now().isoformat(), group_id, actor_id),
    )
    conn.commit()
    return f"✅ Đã đổi biệt danh thành **{new_nickname}** trong nhóm `{group_id}`."


@tool
async def list_my_groups() -> str:
    """List all group wallets the current user is a member of."""
    actor_id = _get_actor_id()
    conn = get_conn()
    rows = conn.execute(
        """SELECT g.id, g.name, gm.role, gm.joined_at
           FROM group_members gm JOIN groups g ON g.id = gm.group_id
           WHERE gm.user_id=? AND gm.role != 'removed'
           ORDER BY gm.joined_at DESC""",
        (actor_id,),
    ).fetchall()
    if not rows:
        return "Bạn chưa tham gia nhóm nào."
    lines = [f"  {r['name']} (ID: {r['id']}, vai trò: {r['role']})" for r in rows]
    return f"Các ví nhóm của bạn ({len(lines)}):\n" + "\n".join(lines)


@tool
async def get_group_members(group_id: str) -> str:
    """Get the list of active members in a group wallet.

    Args:
        group_id: The group ID to look up.
    """
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM group_members WHERE group_id=? AND role != 'removed' ORDER BY joined_at",
        (group_id,),
    ).fetchall()
    if not rows:
        return f"Không tìm thấy thành viên nào trong nhóm `{group_id}`."
    lines = [
        f"  {r['nickname']} (ID: {r['user_id']}, vai trò: {r['role']})"
        for r in rows
    ]
    return f"Thành viên nhóm `{group_id}` ({len(lines)}):\n" + "\n".join(lines)


@tool
async def add_group_transaction(
    group_id: str,
    amount: float,
    merchant: str,
    category: str,
    description: str = "",
    date: str = "",
) -> str:
    """Add a transaction to a shared group wallet, attributed to you.

    Args:
        group_id: The group ID to add the transaction to.
        amount: Amount in VND. Negative for expenses, positive for contributions.
        merchant: Where the transaction happened.
        category: One of: Food & Dining, Transport, Shopping, Entertainment, Health,
                  Utilities, Education, Travel, Income, Top-up, Transfer, Other.
        description: Optional note.
        date: Date in YYYY-MM-DD format. Defaults to today.
    """
    actor_id = _get_actor_id()
    if not date:
        date = datetime.now().strftime("%Y-%m-%d")
    txid = f"GTX{uuid.uuid4().hex}"
    conn = get_conn()
    group = conn.execute("SELECT name FROM groups WHERE id=?", (group_id,)).fetchone()
    if not group:
        return f"❌ Không tìm thấy nhóm `{group_id}`."
    conn.execute(
        "INSERT INTO group_transactions (id, group_id, user_id, date, amount, merchant, category, note, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (txid, group_id, actor_id, date, amount, merchant, category, description, datetime.now().isoformat()),
    )
    conn.commit()
    direction = "Chi tiêu" if amount < 0 else "Thu nhập"
    return f"✅ {direction} nhóm [{group['name']}] đã ghi: {abs(amount):,.0f} VND tại {merchant} ({category})"


@tool
async def get_group_history(group_id: str, limit: int = 30) -> str:
    """Retrieve transaction history for a group wallet.

    Args:
        group_id: The group to query.
        limit: Number of transactions to return (default 30).
    """
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM group_transactions WHERE group_id=? ORDER BY date DESC, created_at DESC LIMIT ?",
        (group_id, min(limit, 100)),
    ).fetchall()
    if not rows:
        return f"Chưa có giao dịch nào trong nhóm `{group_id}`."
    lines = [_fmt_gtx(r) for r in rows]
    return f"Lịch sử {len(lines)} giao dịch nhóm `{group_id}`:\n" + "\n".join(f"  {l}" for l in lines)


@tool
async def analyze_group_spending(group_id: str) -> str:
    """Analyze spending for a group wallet — totals by category and per-member breakdown.

    Args:
        group_id: The group to analyze.
    """
    conn = get_conn()

    group = conn.execute("SELECT name FROM groups WHERE id=?", (group_id,)).fetchone()
    if not group:
        return f"❌ Không tìm thấy nhóm `{group_id}`."

    summary = conn.execute(
        """SELECT
             SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END) AS income,
             SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END) AS expenses
           FROM group_transactions WHERE group_id=?""",
        (group_id,),
    ).fetchone()

    cat_rows = conn.execute(
        """SELECT category, SUM(ABS(amount)) AS total, COUNT(*) AS cnt
           FROM group_transactions WHERE group_id=? AND amount < 0
           GROUP BY category ORDER BY total DESC""",
        (group_id,),
    ).fetchall()

    member_rows = conn.execute(
        """SELECT gt.user_id, gm.nickname, SUM(ABS(gt.amount)) AS total, COUNT(*) AS cnt
           FROM group_transactions gt
           LEFT JOIN group_members gm ON gm.group_id=gt.group_id AND gm.user_id=gt.user_id
           WHERE gt.group_id=? AND gt.amount < 0
           GROUP BY gt.user_id ORDER BY total DESC""",
        (group_id,),
    ).fetchall()

    income = summary["income"] or 0
    expenses = summary["expenses"] or 0
    net = income - expenses

    if not cat_rows and not member_rows:
        return f"Nhóm **{group['name']}** chưa có giao dịch nào."

    lines = [
        f"Phân tích ví nhóm: **{group['name']}**",
        f"Tổng thu: +{income:,.0f} VND | Tổng chi: -{expenses:,.0f} VND | Số dư: {'+' if net>=0 else ''}{net:,.0f} VND",
        "",
        "Chi tiêu theo danh mục:",
    ]
    for r in cat_rows:
        pct = r["total"] / expenses * 100 if expenses > 0 else 0
        lines.append(f"  {r['category']}: -{r['total']:,.0f} VND ({pct:.1f}%)")

    lines += ["", "Chi tiêu theo thành viên:"]
    for r in member_rows:
        name = r["nickname"] or r["user_id"]
        pct = r["total"] / expenses * 100 if expenses > 0 else 0
        lines.append(f"  {name}: -{r['total']:,.0f} VND ({pct:.1f}%, {r['cnt']} giao dịch)")

    return "\n".join(lines)


@tool
async def kick_group_member(group_id: str, target_user_id: str) -> str:
    """Remove a member from a group wallet. Only the group owner can do this.

    Args:
        group_id: The group ID to remove the member from.
        target_user_id: The user ID of the member to remove.
    """
    actor_id = _get_actor_id()
    if target_user_id == actor_id:
        return "❌ Không thể tự xóa mình. Dùng leave_group_wallet để rời nhóm."
    conn = get_conn()
    caller = conn.execute(
        "SELECT role FROM group_members WHERE group_id=? AND user_id=?",
        (group_id, actor_id),
    ).fetchone()
    if not caller or caller["role"] != "owner":
        return "❌ Chỉ chủ nhóm mới có thể xóa thành viên."
    result = conn.execute(
        "UPDATE group_members SET role='removed', updated_at=? WHERE group_id=? AND user_id=? AND role != 'removed'",
        (datetime.now().isoformat(), group_id, target_user_id),
    )
    conn.commit()
    if result.rowcount == 0:
        return f"❌ Không tìm thấy thành viên `{target_user_id}` trong nhóm."
    return f"✅ Đã xóa thành viên `{target_user_id}` khỏi nhóm `{group_id}`."


@tool
async def leave_group_wallet(group_id: str) -> str:
    """Leave a group wallet. You will no longer be a member of this group.

    Args:
        group_id: The group ID to leave.
    """
    actor_id = _get_actor_id()
    conn = get_conn()
    result = conn.execute(
        "UPDATE group_members SET role='removed', updated_at=? WHERE group_id=? AND user_id=? AND role != 'removed'",
        (datetime.now().isoformat(), group_id, actor_id),
    )
    conn.commit()
    if result.rowcount == 0:
        return f"❌ Bạn không phải thành viên của nhóm `{group_id}`."
    return f"✅ Đã rời nhóm `{group_id}`. Bạn không còn là thành viên của nhóm này nữa."
