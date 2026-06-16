"""
Spending alert check handler.

Computes alert status directly from SQLite — no LLM needed for threshold checks.
LLM is only used to generate a human-readable summary of results.
Called by scheduled tasks.
"""

from datetime import datetime

from greennode_agentbase import RequestContext

from core.db import get_conn
from core.agent import llm
from core.loop import _run_async


async def _check_alerts_async(user_id: str) -> str:
    conn = get_conn()
    alerts = conn.execute("SELECT * FROM alerts WHERE user_id=?", (user_id,)).fetchall()
    if not alerts:
        return "No alerts configured for this user."

    today = datetime.now().strftime("%Y-%m-%d")
    month = datetime.now().strftime("%Y-%m")
    triggered = []
    ok = []

    for a in alerts:
        if a["type"] == "daily":
            row = conn.execute(
                "SELECT SUM(ABS(amount)) AS total FROM transactions WHERE user_id=? AND date=? AND amount<0",
                (user_id, today),
            ).fetchone()
            total = row["total"] or 0
            entry = f"daily limit {a['threshold']:,.0f} VND | spent today: {total:,.0f} VND"
            (triggered if total > a["threshold"] else ok).append(entry)

        elif a["type"] == "monthly":
            row = conn.execute(
                "SELECT SUM(ABS(amount)) AS total FROM transactions WHERE user_id=? AND date LIKE ? AND amount<0",
                (user_id, f"{month}%"),
            ).fetchone()
            total = row["total"] or 0
            entry = f"monthly limit {a['threshold']:,.0f} VND | spent this month: {total:,.0f} VND"
            (triggered if total > a["threshold"] else ok).append(entry)

        elif a["type"] == "category":
            row = conn.execute(
                "SELECT SUM(ABS(amount)) AS total FROM transactions WHERE user_id=? AND category=? AND amount<0",
                (user_id, a["category"]),
            ).fetchone()
            total = row["total"] or 0
            entry = f"{a['category']} limit {a['threshold']:,.0f} VND | spent: {total:,.0f} VND"
            (triggered if total > a["threshold"] else ok).append(entry)

    if not triggered:
        return "✅ No alerts triggered. All spending within limits:\n" + "\n".join(f"  {e}" for e in ok)

    alert_text = "\n".join(f"  🔴 {e}" for e in triggered)
    ok_text = "\n".join(f"  ✅ {e}" for e in ok)

    prompt = f"""You are a spending alert system. The following thresholds were exceeded for user {user_id}:

{alert_text}

Within limits:
{ok_text}

Write a short, friendly Vietnamese alert message explaining what was triggered and suggest 1-2 quick actions."""

    response = await llm.ainvoke([{"role": "user", "content": prompt}])
    return response.content


def handle_alert_check(payload: dict, context: RequestContext) -> dict:
    user_id = payload.get("user_id") or (context.user_id or None)
    if not user_id:
        return {"status": "error", "error": "Missing 'user_id' in payload or X-GreenNode-AgentBase-User-Id header."}
    return {
        "status": "success",
        "action": "alert_check",
        "user_id": user_id,
        "result": _run_async(_check_alerts_async(user_id)),
        "checked_at": datetime.now().isoformat(),
    }
