"""
Demo data seeder for the smart e-wallet agent.

Populates AgentBase Memory with realistic Vietnamese e-wallet transactions
for a demo user so you can immediately test the agent.

Usage:
    python seed.py [user_id]

    user_id defaults to "demo-user" if not provided.

Requirements:
    .env must have GREENNODE_CLIENT_ID, GREENNODE_CLIENT_SECRET, and MEMORY_ID set.
"""

import os
import sys
import asyncio
from datetime import datetime, timedelta
from dotenv import load_dotenv
from greennode_agentbase.memory import MemoryClient
from greennode_agentbase.memory.models import MemoryRecordSearchRequest

load_dotenv()

MEMORY_ID = os.environ.get("MEMORY_ID", "")
TRANSACTION_STRATEGY_ID = os.environ.get("TRANSACTION_STRATEGY_ID", "default")

memory_client = MemoryClient()

# ─── Demo transactions ────────────────────────────────────────────────────────
# Realistic Vietnamese daily spending for June 2025
# (negative = expense, positive = income/top-up)

def make_date(days_ago: int) -> str:
    return (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")


DEMO_TRANSACTIONS = [
    # Salary & income
    {"amount": 22_000_000, "merchant": "Công ty ABC", "category": "Income",
     "note": "Lương tháng 6", "days_ago": 12},
    {"amount": 500_000, "merchant": "Grab Driver Bonus", "category": "Income",
     "note": "Thưởng hoàn thành 50 chuyến", "days_ago": 5},

    # Food & Dining
    {"amount": -85_000, "merchant": "Grab Food", "category": "Food & Dining",
     "note": "Bún bò buổi sáng", "days_ago": 1},
    {"amount": -120_000, "merchant": "Lotteria", "category": "Food & Dining",
     "note": "Ăn trưa với đồng nghiệp", "days_ago": 2},
    {"amount": -45_000, "merchant": "Phúc Long Coffee", "category": "Food & Dining",
     "note": "Trà sữa buổi chiều", "days_ago": 2},
    {"amount": -230_000, "merchant": "Nhà hàng Hoa Viên", "category": "Food & Dining",
     "note": "Ăn tối gia đình", "days_ago": 3},
    {"amount": -55_000, "merchant": "Circle K", "category": "Food & Dining",
     "note": "Mua snack và nước uống", "days_ago": 3},
    {"amount": -180_000, "merchant": "Baemin", "category": "Food & Dining",
     "note": "Order cơm tối", "days_ago": 4},
    {"amount": -95_000, "merchant": "Highlands Coffee", "category": "Food & Dining",
     "note": "Cà phê họp nhóm", "days_ago": 5},
    {"amount": -75_000, "merchant": "Cơm Tấm Thuận Kiều", "category": "Food & Dining",
     "note": "Ăn sáng", "days_ago": 6},
    {"amount": -320_000, "merchant": "The Coffee House", "category": "Food & Dining",
     "note": "Họp với khách hàng", "days_ago": 7},
    {"amount": -145_000, "merchant": "ShopeeFood", "category": "Food & Dining",
     "note": "Pizza buổi tối", "days_ago": 8},
    {"amount": -60_000, "merchant": "Bánh Mì Huỳnh Hoa", "category": "Food & Dining",
     "note": "Ăn sáng", "days_ago": 9},
    {"amount": -210_000, "merchant": "Bún Đậu Mắm Tôm 79", "category": "Food & Dining",
     "note": "Ăn trưa bạn bè", "days_ago": 10},
    {"amount": -90_000, "merchant": "Grab Food", "category": "Food & Dining",
     "note": "Phở buổi sáng", "days_ago": 11},

    # Transport
    {"amount": -45_000, "merchant": "Grab Bike", "category": "Transport",
     "note": "Đi làm buổi sáng", "days_ago": 1},
    {"amount": -52_000, "merchant": "Grab Bike", "category": "Transport",
     "note": "Về nhà buổi tối", "days_ago": 1},
    {"amount": -38_000, "merchant": "Be App", "category": "Transport",
     "note": "Đi họp khách hàng", "days_ago": 3},
    {"amount": -280_000, "merchant": "Xăng Petrolimex", "category": "Transport",
     "note": "Đổ xăng xe máy", "days_ago": 6},
    {"amount": -120_000, "merchant": "Grab Car", "category": "Transport",
     "note": "Đi sân bay đón khách", "days_ago": 8},
    {"amount": -25_000, "merchant": "Vé xe buýt", "category": "Transport",
     "note": "Đi làm về", "days_ago": 10},

    # Shopping
    {"amount": -1_250_000, "merchant": "Shopee", "category": "Shopping",
     "note": "Mua quần áo sale 6/6", "days_ago": 6},
    {"amount": -450_000, "merchant": "Lazada", "category": "Shopping",
     "note": "Tai nghe bluetooth", "days_ago": 9},
    {"amount": -175_000, "merchant": "Guardian", "category": "Shopping",
     "note": "Mỹ phẩm và kem dưỡng da", "days_ago": 11},
    {"amount": -85_000, "merchant": "Co.opmart", "category": "Shopping",
     "note": "Đi chợ cuối tuần", "days_ago": 7},
    {"amount": -320_000, "merchant": "Tiki", "category": "Shopping",
     "note": "Sách và văn phòng phẩm", "days_ago": 13},

    # Entertainment
    {"amount": -155_000, "merchant": "CGV Cinema", "category": "Entertainment",
     "note": "Xem phim cuối tuần (2 vé)", "days_ago": 7},
    {"amount": "−59_000", "merchant": "Netflix", "category": "Entertainment",
     "note": "Gia hạn tháng 6", "days_ago": 1},
    {"amount": -99_000, "merchant": "Spotify", "category": "Entertainment",
     "note": "Gia hạn gói Premium", "days_ago": 3},
    {"amount": -250_000, "merchant": "Topgolf Hồ Chí Minh", "category": "Entertainment",
     "note": "Chơi golf driving range", "days_ago": 10},

    # Utilities & Bills
    {"amount": -380_000, "merchant": "EVN Điện lực", "category": "Utilities",
     "note": "Tiền điện tháng 5", "days_ago": 5},
    {"amount": -199_000, "merchant": "Viettel Mobile", "category": "Utilities",
     "note": "Nạp tiền điện thoại", "days_ago": 4},
    {"amount": -220_000, "merchant": "VNPT Internet", "category": "Utilities",
     "note": "Tiền internet tháng 6", "days_ago": 2},
    {"amount": -3_500_000, "merchant": "Chủ nhà trọ", "category": "Utilities",
     "note": "Tiền thuê nhà tháng 6", "days_ago": 1},

    # Health
    {"amount": -350_000, "merchant": "Bệnh viện FV", "category": "Health",
     "note": "Khám sức khỏe định kỳ", "days_ago": 8},
    {"amount": -120_000, "merchant": "Pharmacity", "category": "Health",
     "note": "Mua thuốc cảm cúm", "days_ago": 4},
    {"amount": -680_000, "merchant": "Phòng gym California", "category": "Health",
     "note": "Tháng tập gym tháng 6", "days_ago": 1},

    # Transfer / savings
    {"amount": -2_000_000, "merchant": "Tài khoản tiết kiệm", "category": "Transfer",
     "note": "Chuyển tiết kiệm tháng 6", "days_ago": 12},
    {"amount": -500_000, "merchant": "Nguyễn Văn An", "category": "Transfer",
     "note": "Trả tiền chia sẻ ăn uống", "days_ago": 5},
]


def format_tx(tx: dict) -> str:
    amount = tx["amount"]
    if isinstance(amount, str):
        # Handle string amounts like "−59_000"
        amount = float(amount.replace("−", "-").replace("_", ""))
    days_ago = tx.get("days_ago", 0)
    date = make_date(days_ago)
    txid = f"TX{date.replace('-','')}{''.join(tx['merchant'].split()[:1])}"[:20]
    sign = "-" if amount < 0 else "+"
    abs_amount = abs(amount)
    record = (
        f"TXID:{txid} | Date:{date} | Amount:{sign}{abs_amount:,.0f} VND"
        f" | Merchant:{tx['merchant']} | Category:{tx['category']}"
    )
    if tx.get("note"):
        record += f" | Note:{tx['note']}"
    return record


async def seed(user_id: str):
    namespace = f"/strategies/{TRANSACTION_STRATEGY_ID}/actors/{user_id}/transactions"

    print(f"Seeding {len(DEMO_TRANSACTIONS)} transactions for user '{user_id}'...")
    print(f"Memory ID: {MEMORY_ID}")
    print(f"Namespace: {namespace}")
    print()

    records = [format_tx(tx) for tx in DEMO_TRANSACTIONS]

    # Insert in batches of 10
    batch_size = 10
    for i in range(0, len(records), batch_size):
        batch = records[i : i + batch_size]
        await memory_client.insert_memory_records_directly_async(
            id=MEMORY_ID,
            namespace=namespace,
            request={"memoryRecords": batch},
        )
        print(f"  ✅ Inserted batch {i // batch_size + 1} ({len(batch)} records)")

    # Also seed some sample alert rules
    alert_namespace = f"/strategies/{TRANSACTION_STRATEGY_ID}/actors/{user_id}/alerts"
    alerts = [
        f"ALERT | Type:daily_limit | Threshold:500,000 VND | SetAt:{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"ALERT | Type:category_limit | Threshold:2,000,000 VND | Category:Food & Dining | SetAt:{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"ALERT | Type:large_transaction | Threshold:1,000,000 VND | SetAt:{datetime.now().strftime('%Y-%m-%d %H:%M')}",
    ]
    await memory_client.insert_memory_records_directly_async(
        id=MEMORY_ID,
        namespace=alert_namespace,
        request={"memoryRecords": alerts},
    )
    print(f"  ✅ Inserted {len(alerts)} sample alert rules")

    # Seed a financial profile note
    profile_namespace = f"/strategies/{TRANSACTION_STRATEGY_ID}/actors/{user_id}"
    profile_notes = [
        f"User monthly salary: 22,000,000 VND (paid around 18th each month)",
        f"User savings goal: save at least 2,000,000 VND per month",
        f"User budget preference: max 150,000 VND/day on food",
    ]
    await memory_client.insert_memory_records_directly_async(
        id=MEMORY_ID,
        namespace=profile_namespace,
        request={"memoryRecords": profile_notes},
    )
    print(f"  ✅ Inserted financial profile notes")

    print()
    print(f"✨ Done! Seeded data for user '{user_id}'.")
    print()
    print("Test with:")
    print(f'  curl -X POST http://localhost:8080/invocations \\')
    print(f'    -H "Content-Type: application/json" \\')
    print(f'    -H "X-GreenNode-AgentBase-User-Id: {user_id}" \\')
    print(f'    -H "X-GreenNode-AgentBase-Session-Id: session-001" \\')
    print(f'    -d \'{{"action": "chat", "message": "Tóm tắt chi tiêu của tôi tháng này"}}\' ')


if __name__ == "__main__":
    if not MEMORY_ID:
        print("❌ MEMORY_ID is not set. Please set it in your .env file.")
        print("   Create a memory store with /agentbase-memory then set MEMORY_ID=<id>")
        sys.exit(1)

    user_id = sys.argv[1] if len(sys.argv) > 1 else "demo-user"
    asyncio.run(seed(user_id))
