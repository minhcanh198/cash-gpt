"""
Scheduled spending report handler.

Fetches transactions from SQLite and generates a structured narrative via LLM.
Intended for scheduled/background calls, not real-time chat.
"""

from datetime import datetime

from greennode_agentbase import RequestContext

from core.db import get_conn
from core.agent import llm
from core.loop import _run_async


async def _generate_report_async(user_id: str, period: str) -> str:
    conn = get_conn()

    rows = conn.execute(
        "SELECT * FROM transactions WHERE user_id=? ORDER BY date DESC",
        (user_id,),
    ).fetchall()
    if not rows:
        return f"No transactions found for user {user_id}."

    summary = conn.execute(
        """SELECT
             SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END) AS income,
             SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END) AS expenses
           FROM transactions WHERE user_id=?""",
        (user_id,),
    ).fetchone()

    cat_rows = conn.execute(
        """SELECT category, SUM(ABS(amount)) AS total, COUNT(*) AS cnt
           FROM transactions WHERE user_id=? AND amount < 0
           GROUP BY category ORDER BY total DESC""",
        (user_id,),
    ).fetchall()

    income = summary["income"] or 0
    expenses = summary["expenses"] or 0

    tx_lines = "\n".join(
        f"  {r['date']} | {'+' if r['amount']>0 else ''}{r['amount']:,.0f} VND | {r['merchant']} | {r['category']}"
        + (f" | {r['note']}" if r["note"] else "")
        for r in rows
    )
    cat_summary = "\n".join(
        f"  {r['category']}: -{r['total']:,.0f} VND ({r['cnt']} transactions)"
        for r in cat_rows
    )

    report_prompt = f"""You are a financial analyst. Generate a clear, friendly spending report for the period: {period}.

Pre-computed summary:
- Total income: +{income:,.0f} VND
- Total expenses: -{expenses:,.0f} VND
- Net: {'+' if income-expenses>=0 else ''}{income-expenses:,.0f} VND

Spending by category:
{cat_summary}

All transactions:
{tx_lines}

Report format:
1. **Summary** — total income vs expenses, net balance
2. **Spending by Category** — ranked list with amounts and % of total
3. **Top 3 Expenses** — biggest individual transactions
4. **Trends & Insights** — notable patterns or anomalies
5. **Recommendations** — 2-3 concrete actionable tips

Keep it concise. Format amounts in VND with commas."""

    response = await llm.ainvoke([{"role": "user", "content": report_prompt}])
    return response.content


def handle_report(payload: dict, context: RequestContext) -> dict:
    user_id = payload.get("user_id") or (context.user_id or None)
    if not user_id:
        return {"status": "error", "error": "Missing 'user_id' in payload or X-GreenNode-AgentBase-User-Id header."}
    period = payload.get("period", "this month")
    return {
        "status": "success",
        "action": "report",
        "user_id": user_id,
        "period": period,
        "report": _run_async(_generate_report_async(user_id, period)),
        "generated_at": datetime.now().isoformat(),
    }
