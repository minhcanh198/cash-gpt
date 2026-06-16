# Smart E-Wallet Agent — Session Handoff

This file captures the full context of the Cowork session that built this project.
Load it in Claude Code so it can continue where we left off.

---

## What Was Built

A **smart e-wallet AI agent** running on GreenNode AgentBase with:

1. **Conversational wallet assistant** — answers questions about spending in natural language
2. **Spending analysis** — breaks down expenses by category, identifies trends
3. **Transaction search** — semantic search to find specific transactions
4. **Spending recommendations** — personalized advice based on habits
5. **Alerts** — set and check spending alert rules
6. **Scheduled reports** — auto-generate spending reports via AgentBase scheduled tasks

### Stack
- **Framework**: LangChain + Memory (AgentBaseMemoryEvents checkpointer)
- **Data store**: AgentBase Memory (long-term memory records for transactions + alerts)
- **LLM**: GreenNode AI Platform (OpenAI-compatible endpoint)
- **Platform**: GreenNode AgentBase Runtime

### Project Files
```
smart-ewallet/
├── main.py              # Agent entrypoint — LangChain agent + action dispatch
├── tools/
│   ├── __init__.py
│   └── wallet.py        # 6 wallet tools: add_transaction, get_wallet_history,
│                        #   analyze_spending, find_transaction,
│                        #   set_spending_alert, check_alerts
├── seed.py              # Seeds 40 realistic demo transactions into AgentBase Memory
├── requirements.txt
├── Dockerfile
├── .env.example
├── .env                 # Partially filled — see "What's Left" below
├── .gitignore
├── .dockerignore
└── .greennode.json
```

### API Actions (POST /invocations)
| Action | Payload | Description |
|--------|---------|-------------|
| `chat` | `{"action":"chat","message":"..."}` | Conversational assistant (default) |
| `report` | `{"action":"report","user_id":"...","period":"weekly"}` | Generate spending report |
| `alert_check` | `{"action":"alert_check","user_id":"..."}` | Check alert thresholds |

Required headers for `chat`:
- `X-GreenNode-AgentBase-User-Id: <user_id>`
- `X-GreenNode-AgentBase-Session-Id: <session_id>`

---

## Current .env Status

```
GREENNODE_CLIENT_ID=a706577b-cf43-4a74-8957-71c555c51b70   ✅ filled
GREENNODE_CLIENT_SECRET=<filled>                             ✅ filled
GREENNODE_AGENT_IDENTITY=                                    (optional for local dev)
LLM_API_KEY=<filled>                                         ✅ filled
LLM_BASE_URL=https://maas-llm-aiplatform-hcm.api.vngcloud.vn/v1  ✅
LLM_MODEL=openai/gpt-4o-mini                                 ✅
MEMORY_ID=                                                   ❌ MISSING — see below
MEMORY_STRATEGY_ID=default                                   ✅
TRANSACTION_STRATEGY_ID=default                              ✅
```

---

## What's Left To Do

### 1. Create AgentBase Memory store → get MEMORY_ID

Run these commands in the terminal (from the `greennode-agentbase-skills` folder):

```bash
cd ~/Documents/claw-test/greennode-agentbase-skills

export GREENNODE_CLIENT_ID=a706577b-cf43-4a74-8957-71c555c51b70
export GREENNODE_CLIENT_SECRET=<the secret from .env>

TOKEN=$(bash .claude/skills/agentbase/scripts/get_token.sh)
echo "Token: $TOKEN"

curl -s -X POST "https://agentbase.api.vngcloud.vn/memory/memories" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "smart-ewallet-memory",
    "description": "Memory store for smart e-wallet agent",
    "eventExpiryDuration": 90,
    "longTermMemoryStrategies": [{
      "name": "default",
      "type": "SEMANTIC",
      "enableAutomaticMemoryRecordGeneration": true
    }]
  }' | python3 -m json.tool
```

Copy the `id` field from the response and set it in `.env`:
```
MEMORY_ID=<paste-id-here>
```

### 2. Seed demo data

```bash
cd ~/Documents/claw-test/smart-ewallet
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python seed.py demo-user
```

### 3. Run locally and test

```bash
python main.py
```

Test chat:
```bash
curl -X POST http://localhost:8080/invocations \
  -H "Content-Type: application/json" \
  -H "X-GreenNode-AgentBase-User-Id: demo-user" \
  -H "X-GreenNode-AgentBase-Session-Id: session-001" \
  -d '{"action": "chat", "message": "Tóm tắt chi tiêu của tôi tháng này"}'
```

Test scheduled report:
```bash
curl -X POST http://localhost:8080/invocations \
  -H "Content-Type: application/json" \
  -d '{"action": "report", "user_id": "demo-user", "period": "this month"}'
```

### 4. Deploy (when ready)

Use the `/agentbase-deploy` skill in Claude Code or Cowork:
```
deploy my agent
```
It will guide through: Docker build → push to GreenNode CR → create runtime → get endpoint URL.

### 5. Set up scheduled reports (optional)

Use `/agentbase-wizard` or the AgentBase console to create a scheduled task that calls:
```json
POST /invocations
{"action": "report", "user_id": "demo-user", "period": "weekly"}
```
on a cron like `0 9 * * 1` (every Monday 9am).

---

## Key Design Notes

- **Transactions stored as memory records** in namespace:
  `/strategies/default/actors/{user_id}/transactions`
- **Alerts stored** in namespace:
  `/strategies/default/actors/{user_id}/alerts`
- **User preferences/notes** stored in namespace:
  `/strategies/default/actors/{user_id}`
- Transaction format: `TXID:... | Date:YYYY-MM-DD | Amount:±N VND | Merchant:... | Category:... | Note:...`
- The agent uses **semantic search** to find transactions — natural language queries work well
- `get_config()` from langgraph provides `actor_id` (user_id) inside tool calls — do not expose as tool parameter

---

## AgentBase Console Links
- Memory: https://aiplatform.console.vngcloud.vn/memory
- Runtime: https://aiplatform.console.vngcloud.vn/agent-runtime?tab=runtime
- IAM: https://iam.console.vngcloud.vn/service-accounts
- AI Platform (LLM keys): https://aiplatform.console.vngcloud.vn/api-keys
