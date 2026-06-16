"""
Personal wallet LangChain tools.

All structured data (transactions, alerts) is stored in SQLite via core/db.py.
AgentBase Memory is no longer used for transactions — only MEMORY_ID is kept
here as an export for the conversation checkpointer and remember/recall tools.
"""

import os
import uuid
from datetime import datetime
from langchain_core.tools import tool
from langgraph.config import get_config

from core.db import get_conn

MEMORY_ID = os.environ.get("MEMORY_ID", "")


def _get_actor_id() -> str:
    try:
        config = get_config()
        return config["configurable"].get("actor_id", "default-user")
    except Exception:
        return "default-user"


def _fmt_tx(row) -> str:
    sign = "+" if row["amount"] > 0 else ""
    line = (
        f"TXID:{row['id']} | Date:{row['date']}"
        f" | Amount:{sign}{row['amount']:,.0f} VND"
        f" | Merchant:{row['merchant']} | Category:{row['category']}"
    )
    if row["note"]:
        line += f" | Note:{row['note']}"
    return line


# ─── Tools ────────────────────────────────────────────────────────────────────

@tool
async def add_transaction(
    amount: float,
    merchant: str,
    category: str,
    description: str = "",
    date: str = "",
) -> str:
    """Record a personal wallet transaction.

    Args:
        amount: Amount in VND. Negative for expenses, positive for income/top-up.
        merchant: Where the transaction happened (shop, app, person name).
        category: One of: Food & Dining, Transport, Shopping, Entertainment,
                  Health, Utilities, Education, Travel, Income, Top-up, Transfer, Other.
        description: Optional note about the transaction.
        date: Date in YYYY-MM-DD format. Defaults to today.
    """
    actor_id = _get_actor_id()
    if not date:
        date = datetime.now().strftime("%Y-%m-%d")
    txid = f"TX{uuid.uuid4().hex}"
    conn = get_conn()
    conn.execute(
        "INSERT INTO transactions (id, user_id, date, amount, merchant, category, note, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (txid, actor_id, date, amount, merchant, category, description, datetime.now().isoformat()),
    )
    conn.commit()
    direction = "Chi tiêu" if amount < 0 else "Thu nhập"
    msg = f"✅ {direction} đã ghi: {abs(amount):,.0f} VND tại {merchant} ({category}) ngày {date}"

    # Budget check — only for expense transactions
    if amount < 0:
        msg += _check_budget_after_add(conn, actor_id, category, date)

    return msg


def _check_budget_after_add(conn, user_id: str, category: str, tx_date: str) -> str:
    """Return a budget warning/recommendation string, or empty string if all is fine."""
    import json
    row = conn.execute(
        "SELECT value FROM user_settings WHERE user_id=? AND key='budgets'", (user_id,)
    ).fetchone()
    if not row:
        return ""
    try:
        budgets = json.loads(row["value"])
    except Exception:
        return ""

    limit = budgets.get(category, 0)
    if not limit:
        return ""

    month = tx_date[:7]  # YYYY-MM
    spent_row = conn.execute(
        "SELECT SUM(ABS(amount)) AS total FROM transactions "
        "WHERE user_id=? AND category=? AND amount<0 AND date LIKE ?",
        (user_id, category, f"{month}%"),
    ).fetchone()
    spent = spent_row["total"] or 0
    pct = spent / limit * 100

    cat_vi = {
        "Food & Dining": "Ăn uống", "Transport": "Di chuyển", "Shopping": "Mua sắm",
        "Entertainment": "Giải trí", "Health": "Sức khỏe", "Utilities": "Hóa đơn",
        "Education": "Giáo dục", "Travel": "Du lịch", "Other": "Khác",
        "Transfer": "Chuyển khoản", "Top-up": "Nạp tiền",
    }.get(category, category)

    remaining = max(limit - spent, 0)

    if pct >= 100:
        return (
            f"\n\n⚠️ **Cảnh báo ngân sách [{cat_vi}]:** Bạn đã vượt giới hạn tháng này! "
            f"Đã chi {spent:,.0f} / {limit:,.0f} VND ({pct:.0f}%). "
            f"Hãy cân nhắc cắt giảm chi tiêu danh mục này."
        )
    elif pct >= 80:
        return (
            f"\n\n🟡 **Gần hết ngân sách [{cat_vi}]:** Đã dùng {pct:.0f}% "
            f"({spent:,.0f} / {limit:,.0f} VND). "
            f"Còn lại {remaining:,.0f} VND — hãy tiêu thận trọng hơn."
        )
    elif pct >= 60:
        return (
            f"\n\n💡 **Nhắc nhở [{cat_vi}]:** Đã dùng {pct:.0f}% ngân sách tháng "
            f"({spent:,.0f} / {limit:,.0f} VND). Còn {remaining:,.0f} VND."
        )
    return ""


@tool
async def get_wallet_history(limit: int = 20, category: str = "") -> str:
    """Retrieve recent personal wallet transactions.

    Args:
        limit: Number of transactions to return (default 20, max 100).
        category: Filter by category (leave empty for all categories).
    """
    actor_id = _get_actor_id()
    conn = get_conn()
    if category:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE user_id=? AND category=? ORDER BY date DESC, created_at DESC LIMIT ?",
            (actor_id, category, min(limit, 100)),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE user_id=? ORDER BY date DESC, created_at DESC LIMIT ?",
            (actor_id, min(limit, 100)),
        ).fetchall()
    if not rows:
        return "Chưa có giao dịch nào."
    lines = [_fmt_tx(r) for r in rows]
    return f"Lịch sử {len(lines)} giao dịch gần nhất:\n" + "\n".join(f"  {l}" for l in lines)


@tool
async def analyze_spending(period: str = "all time") -> str:
    """Analyze personal spending — totals by category and income vs expense summary.

    Args:
        period: Description of time period for context (e.g. "this month",
                "last 30 days", "all time"). Used as label only — all data
                is returned for the LLM to filter by date if needed.
    """
    actor_id = _get_actor_id()
    conn = get_conn()

    summary = conn.execute(
        """SELECT
             SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END) AS income,
             SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END) AS expenses
           FROM transactions WHERE user_id=?""",
        (actor_id,),
    ).fetchone()

    cat_rows = conn.execute(
        """SELECT category,
                  SUM(ABS(amount)) AS total,
                  COUNT(*) AS cnt
           FROM transactions WHERE user_id=? AND amount < 0
           GROUP BY category ORDER BY total DESC""",
        (actor_id,),
    ).fetchall()

    income = summary["income"] or 0
    expenses = summary["expenses"] or 0
    net = income - expenses

    if not cat_rows:
        return "Chưa có giao dịch nào để phân tích."

    lines = [
        f"Kỳ: {period}",
        f"Tổng thu: +{income:,.0f} VND",
        f"Tổng chi: -{expenses:,.0f} VND",
        f"Số dư ròng: {'+' if net >= 0 else ''}{net:,.0f} VND",
        "",
        "Chi tiêu theo danh mục:",
    ]
    for r in cat_rows:
        pct = r["total"] / expenses * 100 if expenses > 0 else 0
        lines.append(f"  {r['category']}: -{r['total']:,.0f} VND ({pct:.1f}%, {r['cnt']} giao dịch)")

    return "\n".join(lines)


@tool
async def find_transaction(query: str) -> str:
    """Search personal transactions by merchant, category, note, or date.

    Args:
        query: Search term — merchant name, category, note keyword, or date (YYYY-MM-DD or YYYY-MM).
    """
    actor_id = _get_actor_id()
    conn = get_conn()
    rows = conn.execute(
        """SELECT * FROM transactions
           WHERE user_id=? AND (merchant LIKE ? OR category LIKE ? OR note LIKE ? OR date LIKE ?)
           ORDER BY date DESC LIMIT 30""",
        (actor_id, f"%{query}%", f"%{query}%", f"%{query}%", f"%{query}%"),
    ).fetchall()
    if not rows:
        return f"Không tìm thấy giao dịch nào khớp với '{query}'."
    lines = [_fmt_tx(r) for r in rows]
    return f"Tìm thấy {len(rows)} giao dịch khớp '{query}':\n" + "\n".join(f"  {l}" for l in lines)


@tool
async def set_spending_alert(alert_type: str, threshold: float, category: str = "") -> str:
    """Set a spending alert that triggers when a threshold is exceeded.

    Args:
        alert_type: "daily" (daily total), "monthly" (monthly total),
                    or "category" (total spend in a category).
        threshold: Amount in VND that triggers the alert.
        category: Required when alert_type is "category". Ignored otherwise.
    """
    actor_id = _get_actor_id()
    if alert_type == "category" and not category:
        return "❌ Cần cung cấp tên danh mục cho cảnh báo loại 'category'."
    conn = get_conn()
    alert_id = f"ALERT{uuid.uuid4().hex}"
    conn.execute(
        "INSERT INTO alerts (id, user_id, type, threshold, category, set_at) VALUES (?,?,?,?,?,?)",
        (alert_id, actor_id, alert_type, threshold, category, datetime.now().isoformat()),
    )
    conn.commit()
    desc = alert_type + (f" - {category}" if category else "")
    return f"✅ Đã đặt cảnh báo chi tiêu [{desc}]: {threshold:,.0f} VND"


@tool
async def update_transaction(
    txid: str,
    amount: float = None,
    merchant: str = None,
    category: str = None,
    description: str = None,
    date: str = None,
) -> str:
    """Update fields of an existing personal wallet transaction.

    Args:
        txid: The transaction ID to update (starts with TX).
        amount: New amount in VND (optional).
        merchant: New merchant name (optional).
        category: New category (optional).
        description: New note (optional).
        date: New date in YYYY-MM-DD format (optional).
    """
    actor_id = _get_actor_id()
    fields = {}
    if amount is not None:      fields["amount"]   = amount
    if merchant is not None:    fields["merchant"] = merchant
    if category is not None:    fields["category"] = category
    if description is not None: fields["note"]     = description
    if date is not None:        fields["date"]     = date
    if not fields:
        return "❌ Không có trường nào để cập nhật."
    conn = get_conn()
    set_clause = ", ".join(f"{k}=?" for k in fields)
    result = conn.execute(
        f"UPDATE transactions SET {set_clause} WHERE id=? AND user_id=?",
        list(fields.values()) + [txid, actor_id],
    )
    conn.commit()
    if result.rowcount == 0:
        return f"❌ Không tìm thấy giao dịch {txid}."
    return f"✅ Đã cập nhật giao dịch {txid}."


@tool
async def delete_transaction(txid: str) -> str:
    """Permanently delete a personal wallet transaction.

    Args:
        txid: The transaction ID to delete (starts with TX).
    """
    actor_id = _get_actor_id()
    conn = get_conn()
    result = conn.execute(
        "DELETE FROM transactions WHERE id=? AND user_id=?", (txid, actor_id)
    )
    conn.commit()
    if result.rowcount == 0:
        return f"❌ Không tìm thấy giao dịch {txid}."
    return f"✅ Đã xóa giao dịch {txid}."


@tool
async def check_alerts() -> str:
    """Check whether any spending alert thresholds have been exceeded."""
    actor_id = _get_actor_id()
    conn = get_conn()
    alerts = conn.execute("SELECT * FROM alerts WHERE user_id=?", (actor_id,)).fetchall()
    if not alerts:
        return "Bạn chưa đặt cảnh báo nào."

    today = datetime.now().strftime("%Y-%m-%d")
    month = datetime.now().strftime("%Y-%m")
    results = []

    for a in alerts:
        if a["type"] == "daily":
            row = conn.execute(
                "SELECT SUM(ABS(amount)) AS total FROM transactions WHERE user_id=? AND date=? AND amount<0",
                (actor_id, today),
            ).fetchone()
            total = row["total"] or 0
            status = "🔴 VƯỢT HẠN" if total > a["threshold"] else "✅ OK"
            results.append(f"{status} Chi tiêu hôm nay: {total:,.0f} / giới hạn {a['threshold']:,.0f} VND")

        elif a["type"] == "monthly":
            row = conn.execute(
                "SELECT SUM(ABS(amount)) AS total FROM transactions WHERE user_id=? AND date LIKE ? AND amount<0",
                (actor_id, f"{month}%"),
            ).fetchone()
            total = row["total"] or 0
            status = "🔴 VƯỢT HẠN" if total > a["threshold"] else "✅ OK"
            results.append(f"{status} Chi tiêu tháng {month}: {total:,.0f} / giới hạn {a['threshold']:,.0f} VND")

        elif a["type"] == "category":
            row = conn.execute(
                "SELECT SUM(ABS(amount)) AS total FROM transactions WHERE user_id=? AND category=? AND amount<0",
                (actor_id, a["category"]),
            ).fetchone()
            total = row["total"] or 0
            status = "🔴 VƯỢT HẠN" if total > a["threshold"] else "✅ OK"
            results.append(f"{status} {a['category']}: {total:,.0f} / giới hạn {a['threshold']:,.0f} VND")

    return "\n".join(results) if results else "Không có cảnh báo nào được kích hoạt."
