# Smart E-Wallet — Architecture

> **Rule for agents and developers:** Read this file before making any change.
> Every file, data format, and design decision is documented here.
> If a change affects the architecture, update this file as part of the same PR/commit.

---

## Module Map

```
smart-ewallet/
├── main.py                  # Thin entrypoint — app init, route wiring, action dispatch table
│
├── core/                    # Runtime infrastructure (not business logic)
│   ├── db.py                # SQLite connection factory (get_conn) + schema init (init_db)
│   ├── agent.py             # LLM + SYSTEM_PROMPT + wallet_agent assembly
│   └── loop.py              # Persistent async event loop (_agent_loop, _run_async)
│
├── tools/                   # LangChain @tool definitions (used by wallet_agent)
│   ├── wallet.py            # Personal wallet: transactions, alerts, spending analysis
│   ├── group_wallet.py      # Group wallet: create/join/leave/kick, group transactions
│   └── memory.py            # General memory: remember / recall user facts & preferences
│
├── handlers/                # Direct (non-LLM) request handlers — fast, no agent round-trip
│   ├── chat.py              # action=chat → wallet_agent.ainvoke
│   ├── report.py            # action=report → fetch txs → LLM report
│   ├── alerts.py            # action=alert_check → fetch alerts+txs → LLM check
│   └── groups.py            # action=list_groups|group_members|create_group|join_group|
│                            #         update_nickname|kick_member|leave_group
│
├── chat.html                # Single-file frontend (all CSS/JS inline)
├── CLAUDE.md                # Always-read rules for Claude Code (survives context compaction)
├── docs/
│   ├── SKILL.md             # UX rules, patterns, checklist
│   └── ARCHITECTURE.md      # This file
│
├── Dockerfile               # python:3.13-slim, copies all .py + chat.html
├── requirements.txt         # Python dependencies
├── .env.deploy              # Runtime env vars (git-excluded) — see Env Vars section
└── .gitignore               # Excludes .env*, .greennode.json, __pycache__
```

---

## Request Flow

```
Browser / Scheduler
       │
       ▼
POST /invocations  {action: "...", ...payload}
       │
       ▼
main.py handler()
  └── _ACTIONS dict → dispatches to the right handler
         │
         ├── action=chat       → handlers/chat.py
         │     └── wallet_agent.ainvoke (LangGraph + tools + checkpointer)
         │
         ├── action=report     → handlers/report.py
         │     └── memory fetch → llm.ainvoke (direct, no agent)
         │
         ├── action=alert_check → handlers/alerts.py
         │     └── memory fetch → llm.ainvoke (direct, no agent)
         │
         └── action=*_group*   → handlers/groups.py
               └── async memory ops (no LLM)
```

All async work uses `_run_async()` from `loop.py` — never `asyncio.run()`.

---

## Component Responsibilities

### `main.py`
- Calls `init_db()` at startup to create SQLite tables if they don't exist
- Creates the `GreenNodeAgentBaseApp` with CORS middleware
- Registers `GET /` → `chat.html`
- Defines the `_ACTIONS` dispatch table — **add new actions here**
- Contains no business logic

### `core/db.py`
- `DB_PATH` — defaults to `/app/data/wallet.db`; override via `DB_PATH` env var for local dev
- `get_conn()` — per-thread SQLite connection with WAL mode + foreign keys enabled
- `init_db()` — creates all tables and indexes; safe to call multiple times (IF NOT EXISTS)
- **Do not** call `sqlite3.connect()` anywhere else — always go through `get_conn()`
- **WAL mode** allows concurrent reads from multiple threads; writes are serialized by SQLite
- **Multi-replica warning**: SQLite is safe only when `max-replicas=1`. If you need to scale beyond one replica, migrate to Postgres.

### `core/agent.py`
- Defines the `llm` (ChatOpenAI) instance — imported by `handlers/report.py` and `handlers/alerts.py`
- Defines `SYSTEM_PROMPT` (tone adaptation, data rules)
- Assembles `wallet_agent = create_agent(llm, tools=[...], checkpointer=...)`
- Assembles `checkpointer = AgentBaseMemoryEvents(memory_id=MEMORY_ID)`
- **To add a new tool:** add to `tools/`, import here, add to the tools list

### `core/loop.py`
- Starts one persistent `asyncio` event loop in a background thread at import time
- Exports `_run_async(coro)` — the only way handlers should run async code
- **Never** create a second event loop or use `asyncio.run()` in handlers

### `tools/wallet.py`
- Personal wallet LangChain tools: `add_transaction`, `get_wallet_history`, `analyze_spending`, `find_transaction`, `set_spending_alert`, `check_alerts`
- Exports `memory_client`, `MEMORY_ID`, `TRANSACTION_STRATEGY_ID` — imported by handlers and other tools
- Namespace: `/strategies/{TRANSACTION_STRATEGY_ID}/actors/{userId}/transactions`

### `tools/group_wallet.py`
- Group wallet LangChain tools: `create_group_wallet`, `join_group_wallet`, `update_group_nickname`, `kick_group_member`, `leave_group_wallet`, `list_my_groups`, `get_group_members`, `add_group_transaction`, `get_group_history`, `analyze_group_spending`
- Namespaces:
  - Group meta: `/strategies/{TRANSACTION_STRATEGY_ID}/groups/{groupId}/meta`
  - Group transactions: `/strategies/{TRANSACTION_STRATEGY_ID}/groups/{groupId}/transactions`
  - Membership index: `/strategies/{TRANSACTION_STRATEGY_ID}/actors/{userId}/groups`

### `tools/memory.py`
- General memory tools: `remember`, `recall`
- Stores free-form user facts (preferences, tone, budgets)
- Namespace: `/strategies/{MEMORY_STRATEGY_ID}/actors/{userId}`
- Uses a separate `MEMORY_STRATEGY_ID` from transactions (no cross-contamination)

### `handlers/groups.py`
- Contains both async helpers (`_*_async`) and sync public handlers (`handle_*`)
- All handlers bypass the LLM — reads/writes go directly to AgentBase Memory
- Soft-delete pattern: removal inserts `Role:removed | UpdatedAt:{now}`. Dedup (keep latest UpdatedAt per UserId) makes it win. Filter `role != removed` on read.
- `GROUP_MEMBERSHIP_REMOVED` marker excludes group from a user's list without deleting the original record

---

## Data Storage

### SQLite — structured data (`/app/data/wallet.db`)

```sql
transactions (id, user_id, date, amount, merchant, category, note, created_at)
alerts       (id, user_id, type, threshold, category, set_at)
groups       (id, name, created_by, created_at)
group_members(group_id, user_id, nickname, role, joined_at, updated_at)
               role values: owner | member | removed
group_transactions(id, group_id, user_id, date, amount, merchant, category, note, created_at)
```

Key design decisions:
- `role='removed'` replaces the old soft-delete/dedup pattern — no separate removal marker needed
- Re-joining a group is an `UPDATE role='member'`, not a new INSERT
- Kick and leave are both `UPDATE role='removed'` — no DELETE anywhere

### AgentBase Memory — unstructured / semantic data

| Namespace | What's stored |
|-----------|--------------|
| `/strategies/{MEMORY_STRATEGY_ID}/actors/{userId}` | Free-form user facts (remember/recall tools) |
| Conversation checkpointer | Per-user/session message history (AgentBaseMemoryEvents) |

---

## Action Dispatch Table

All actions handled by `main.py` → `_ACTIONS`:

| Action | Handler | Description |
|--------|---------|-------------|
| `chat` | `handlers/chat.py` | LLM conversation with per-user memory |
| `report` | `handlers/report.py` | Scheduled spending report (LLM-generated) |
| `alert_check` | `handlers/alerts.py` | Scheduled alert threshold check (LLM-generated) |
| `list_groups` | `handlers/groups.py` | List groups the user is a member of |
| `group_members` | `handlers/groups.py` | List members of a group |
| `create_group` | `handlers/groups.py` | Create a new group wallet |
| `join_group` | `handlers/groups.py` | Join an existing group by ID |
| `update_nickname` | `handlers/groups.py` | Change the user's display name in a group |
| `kick_member` | `handlers/groups.py` | Owner removes another member (soft-delete) |
| `leave_group` | `handlers/groups.py` | User removes themselves (soft-delete) |

**Adding a new action:** add the handler function, import it in `main.py`, add a row to `_ACTIONS`.

---

## Env Vars

Set in `.env.deploy` (git-excluded). **Do NOT** set the auto-injected vars below — the runtime injects them.

| Variable | Source | Purpose |
|----------|--------|---------|
| `LLM_API_KEY` | `.env.deploy` | API key for LLM provider |
| `LLM_BASE_URL` | `.env.deploy` | LLM endpoint (OpenAI-compatible) |
| `LLM_MODEL` | `.env.deploy` | Model name/path |
| `DB_PATH` | `.env.deploy` | SQLite file path (default `/app/data/wallet.db`; set `./wallet.db` for local dev) |
| `MEMORY_ID` | `.env.deploy` | AgentBase Memory store ID (for conversation history + remember/recall) |
| `MEMORY_STRATEGY_ID` | `.env.deploy` | Strategy for general user facts |
| `GREENNODE_CLIENT_ID` | **Auto-injected** | IAM service account ID |
| `GREENNODE_CLIENT_SECRET` | **Auto-injected** | IAM service account secret |
| `GREENNODE_AGENT_IDENTITY` | **Auto-injected** | Agent identity name |
| `GREENNODE_ENDPOINT_URL` | **Auto-injected** | This runtime's public endpoint URL |

---

## Data Persistence

SQLite writes to `/app/data/wallet.db` (created by the Dockerfile). **Data resets on container restart** — GreenNode managed volumes use object storage (vStorage/S3) which cannot be mounted as a filesystem. Persistent block storage is not currently available for this runtime.

For local development, add to `.env`:
```
DB_PATH=./wallet.db
```

---

## Frontend (`chat.html`)

Single-file HTML/CSS/JS. All styles and scripts are inline — no build step.

Key JS globals:
- `getUserId()` — returns the user ID (stored in `localStorage`)
- `sessionId` — UUID generated per page load
- `_chatContext` — `{type, id, name}` — which wallet is active (personal or group)
- `getEndpoint()` — returns the backend URL from `localStorage` or default

UI structure:
```
sidebar
  └── groups panel (list of groups)
chat area
  ├── context bar (pills for personal + each group, + create/join buttons)
  ├── group-actions bar (visible only when group context is active)
  ├── message list
  └── input bar (fixed bottom)
modals (g-modal): createGroup, joinGroup, groupMembers, editNickname
```

All modals follow the `.g-modal` pattern from `SKILL.md`. No `window.prompt/alert/confirm`.
