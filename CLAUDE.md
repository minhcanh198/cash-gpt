# Smart E-Wallet — Always-Read Rules

This file is read by Claude Code automatically on every conversation, including after context compaction.

**Full docs:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | [docs/SKILL.md](docs/SKILL.md)

---

## Before ANY change — read docs/ARCHITECTURE.md

The module map, action dispatch table, and data storage schema are all there. Never guess which file owns a feature.

## Module ownership (quick reference)

| What you're changing | File to edit |
|----------------------|-------------|
| New LLM tool | `tools/` + register in `core/agent.py` tools list |
| New UI action (non-LLM) | `handlers/` + add to `_ACTIONS` in `main.py` |
| LLM tone / system prompt | `core/agent.py` SYSTEM_PROMPT |
| DB schema | `core/db.py` init_db() + update docs/ARCHITECTURE.md |
| Async event loop | `core/loop.py` |

## Hard rules — never break these

- **Async**: Always use `_run_async(coro)` from `core/loop`. Never `asyncio.run()`.
- **Database**: Always use `get_conn()` from `core/db`. Never call `sqlite3.connect()` elsewhere.
- **No browser primitives**: Never `window.prompt()`, `window.alert()`, `window.confirm()`. Use `.g-modal` + `showToast()`.
- **Dual-path**: Every feature needs both a UI element (button/modal) and a LangChain `@tool`.
- **IDs**: Use `uuid.uuid4().hex` for all database primary keys. Never timestamp-based IDs.
- **Vietnamese UI, English docstrings**: All labels/toasts → Vietnamese. All `@tool` docstrings + Args → English.

## Data storage split

- **SQLite** (`/app/data/wallet.db` via `core/db.py`): transactions, alerts, groups, group_members, group_transactions
- **AgentBase Memory**: conversation history (checkpointer) + user preferences (remember/recall tools only)

## Key files

```
main.py              — entrypoint + _ACTIONS dispatch (55 lines)
core/db.py           — SQLite schema + get_conn()
core/agent.py        — LLM + wallet_agent assembly
core/loop.py         — _run_async()
tools/wallet.py      — personal wallet @tools
tools/group_wallet.py — group wallet @tools
tools/memory.py      — remember / recall @tools
handlers/groups.py   — direct group handlers (no LLM)
handlers/chat.py     — chat handler
handlers/report.py   — scheduled report handler
handlers/alerts.py   — alert check handler
chat.html            — entire frontend (CSS/JS inline)
docs/ARCHITECTURE.md — full architecture reference
docs/SKILL.md        — UX rules, patterns, checklist
```
