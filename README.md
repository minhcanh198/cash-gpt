# CashGPT

![CashGPT](static/thumbnail.svg)

Hầu hết người đi làm biết mình tiêu nhiều, nhưng không rõ tiêu vào đâu — vì ghi chép thủ công quá mất công và các app quản lý chi tiêu truyền thống đòi hỏi thao tác phức tạp để duy trì thói quen.

CashGPT dành cho người đi làm muốn kiểm soát tài chính cá nhân mà không mất thời gian. Thay vì mở app, tìm đúng danh mục, điền form — người dùng chỉ cần nhắn tin như nhắn cho bạn bè: *"vừa ăn trưa 65k"*, *"cuối tháng còn bao nhiêu?"*, *"tháng này tôi tiêu nhiều nhất vào đâu?"*.

Agent tự hiểu ngữ cảnh, ghi nhận giao dịch, phân tích xu hướng, và đưa ra lời khuyên — tất cả qua hội thoại tự nhiên, không cần thao tác thủ công. Kết quả: người dùng nắm được bức tranh tài chính của mình mà không cần thay đổi thói quen hàng ngày.

## Features

- **Ghi chép thu chi** — dùng ngôn ngữ đời thường để thêm giao dịch
- **Phân tích chi tiêu** — báo cáo theo tháng, danh mục, xu hướng
- **Ngân sách** — đặt giới hạn chi tiêu, cảnh báo khi vượt ngưỡng
- **Ví nhóm** — quản lý chi tiêu chung cho nhóm bạn bè / gia đình
- **Tư vấn tài chính** — hỏi đáp về tài chính cá nhân

## Stack

| Layer | Công nghệ |
|-------|-----------|
| LLM | GreenNode AI Platform (OpenAI-compatible) |
| Agent | LangGraph + LangChain |
| Database | SQLite (transactions, groups, budgets) |
| UI | Single-page chat (chat.html) |
| Runtime | GreenNode AgentBase |
| Tracing | OpenTelemetry |

## Project Structure

```
cashgpt/
├── main.py              # Entrypoint — routes, AgentBase app
├── chat.html            # Chat UI (single file)
├── core/
│   ├── agent.py         # LangGraph agent definition
│   ├── db.py            # SQLite schema + connection
│   ├── loop.py          # Agent execution loop
│   └── tracing.py       # OpenTelemetry setup
├── handlers/
│   ├── chat.py          # Chat & streaming handlers
│   ├── report.py        # Spending report generation
│   ├── alerts.py        # Budget alert checks
│   └── groups.py        # Group wallet CRUD
├── tools/
│   ├── wallet.py        # Personal wallet tools
│   ├── group_wallet.py  # Group wallet tools
│   └── memory.py        # Memory/context tools
├── seed.py              # Seed demo transactions
├── Dockerfile
├── requirements.txt
└── .env.example
```

## API

### POST /invocations

| Action | Payload | Mô tả |
|--------|---------|-------|
| `chat` | `{"action":"chat","message":"..."}` | Hội thoại chính |
| `report` | `{"action":"report","user_id":"...","period":"monthly"}` | Tạo báo cáo |
| `alert_check` | `{"action":"alert_check","user_id":"..."}` | Kiểm tra cảnh báo ngân sách |

Headers bắt buộc cho `chat`:
```
X-GreenNode-AgentBase-User-Id: <user_id>
X-GreenNode-AgentBase-Session-Id: <session_id>
```

### REST endpoints

| Method | Path | Mô tả |
|--------|------|-------|
| GET | `/` | Chat UI |
| GET/PUT | `/budget` | Lương + ngân sách theo danh mục |
| GET | `/transactions` | Danh sách giao dịch |
| DELETE/PATCH | `/transactions/{id}` | Xóa / sửa giao dịch |
| GET | `/group-transactions` | Giao dịch nhóm |
| DELETE/PATCH | `/group-transactions/{id}` | Xóa / sửa giao dịch nhóm |

## Setup

### 1. Cấu hình môi trường

```bash
cp .env.example .env
```

Điền các giá trị vào `.env`:

```env
LLM_API_KEY=...           # GreenNode AI Platform API key
LLM_BASE_URL=https://maas-llm-aiplatform-hcm.api.vngcloud.vn/v1
LLM_MODEL=openai/gpt-4o-mini
```

### 2. Chạy local

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python main.py
```

Truy cập http://localhost:8080

### 3. Seed dữ liệu demo

```bash
python seed.py <user_id>
```

### 4. Chạy với Docker

```bash
docker build -t cashgpt .
docker run -p 8080:8080 --env-file .env cashgpt
```

## Deploy lên AgentBase

```bash
# Build & push
docker build --platform linux/amd64 -t vcr.vngcloud.vn/<repo>/cashgpt:latest .
docker push vcr.vngcloud.vn/<repo>/cashgpt:latest

# Update runtime
bash .claude/skills/agentbase/scripts/runtime.sh update <runtime-id> \
  --image vcr.vngcloud.vn/<repo>/cashgpt:latest \
  --flavor runtime-s2-general-2x4 \
  --env-file .env \
  --from-cr
```

## Console

- Runtime: https://aiplatform.console.vngcloud.vn/agent-runtime?tab=runtime
- AI Platform: https://aiplatform.console.vngcloud.vn/api-keys
