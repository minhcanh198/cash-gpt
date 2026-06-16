# Smart E-Wallet — Project Rules & Design Principles

This document defines the non-negotiable rules for developing this project.
Every feature, bug fix, and UI change must follow these guidelines.

## Before Making Any Change — Read ARCHITECTURE.md

**This is mandatory.** Before touching any file:

1. Read [ARCHITECTURE.md](docs/ARCHITECTURE.md) to understand the module structure
2. Identify which file(s) own the thing you're changing (see the Module Map and Action Dispatch Table)
3. If your change adds a new file or changes how modules connect, update ARCHITECTURE.md in the same commit

**Why:** The codebase is split across `main.py`, `agent.py`, `loop.py`, `tools/`, and `handlers/`. Making a change in the wrong file (e.g. adding a tool to `main.py` instead of `tools/`, or putting business logic in `main.py` instead of a handler) creates the exact spaghetti this architecture was designed to prevent.

**Quick orientation:**
- Adding an LLM tool → `tools/` + register in `agent.py`
- Adding a UI action (non-LLM) → `handlers/` + register in `main.py` `_ACTIONS`
- Changing tone/prompting → `core/agent.py` SYSTEM_PROMPT
- Changing the event loop or async pattern → `core/loop.py`
- Changing memory record format → update both the handler in `handlers/groups.py` AND the format table in ARCHITECTURE.md

---

## Core Rule: Dual-Path for Every Feature

Every user-facing capability MUST work through both paths:

| Path | What it means |
|------|---------------|
| **UI element** | A button, modal, or inline control the user can click — no typing required |
| **Chat agent** | An LLM tool that handles the same operation conversationally |

If you add a backend action, add both a UI control and a LangChain `@tool`.
If you add an LLM tool, add a corresponding UI control. Never ship one without the other.

### Examples
- Create group → UI: "Tạo nhóm" button in groups panel + modal; Agent: `create_group_wallet` tool
- Edit nickname → UI: ✏️ button in members modal; Agent: `update_group_nickname` tool
- Join group → UI: "Tham gia nhóm" modal + `?join=` URL param; Agent: `join_group_wallet` tool

---

## UI Rules

### Minimum Clicks Rule
Every feature MUST be completable in ≤ 3 clicks from any state. Count from the moment the user decides to act.

| Clicks | Rating | Example |
|--------|--------|---------|
| 1 | Ideal | Copy invite link from group actions bar (already on group context) |
| 2 | Standard | Edit nickname: group actions bar ✏️ → type + Enter |
| 3 | Acceptable | Create group: + button → fill form → Enter |
| 4+ | **Redesign required** | Opening a panel, then a modal, then another modal |

**How to achieve minimum clicks:**
- Use contextual quick-action strips instead of buried menus (e.g. group actions bar appears when group is selected)
- Close modals and auto-switch state on success — never show a "done" screen the user must dismiss
- Pre-fill inputs wherever possible (URL params, last used values)
- Enter key confirms every modal — never require a mouse click to submit
- Auto-focus the first input when any modal opens

**Anti-patterns (never do these):**
- Panel → modal → another modal for one action (flatten to modal only)
- "Result" screen after an action with a "Close" button (auto-close + toast instead)
- Confirmation modals for low-risk actions (creating, joining, renaming)
- Buttons that open another panel before reaching the actual action

### Progressive Disclosure
Show only what's needed now; reveal more on demand.
- Context bar: always visible — 1-tap group switching + create/join
- Group actions bar: appears only when a group is selected
- Members modal: open on demand from group actions bar
- Settings: hidden in sidebar, rarely needed

### No Browser Primitives
**Never** use `window.prompt()`, `window.alert()`, or `window.confirm()`.
These are not UI — they are browser interrupts that break layout, look terrible on mobile, and can't be styled.

**Instead:**
- For input → use a `.g-modal` with a styled `<input>` + Cancel/Confirm buttons
- For confirmation → use a styled confirmation modal with explicit buttons
- For feedback → use `showToast(msg)` — non-blocking, auto-dismissing

### Modal Pattern
Use the established `.g-modal` / `.g-modal-box` pattern for all overlays:
```html
<div class="g-modal" id="myModal" onclick="closeGModalIfBg(event,'myModal')">
  <div class="g-modal-box">
    <h3>Title</h3>
    <label>Field</label>
    <input id="myInput" placeholder="..."/>
    <div class="g-modal-actions">
      <button onclick="closeGModal('myModal')">Hủy</button>
      <button class="primary" onclick="submitMyAction()">Xác nhận</button>
    </div>
  </div>
</div>
```
- Always support `Enter` key to confirm (add a `keydown` listener)
- Always auto-focus the first input when a modal opens (`setTimeout(...focus, 120)`)
- Always close before async work, show toast for result

### Feedback
- **Success** → `showToast('✅ ...')` — green checkmark prefix
- **Validation error** → `showToast('⚠️ ...')` — warning prefix, do NOT close modal
- **Network/server error** → `showToast('❌ ...')` — red prefix
- **Loading state** → use `loading-text` class inside containers, replace with real content on load

### Sidebar vs Header
- **Desktop**: sidebar handles all navigation actions (theme, settings, groups, refresh). Header shows only title + status.
- **Mobile**: sidebar is hidden. Header actions are visible via `.header-actions`.
- **Rule**: `@media (min-width: 768px) { .header-actions { display: none; } }` keeps them in sync.

### CSS Variables — Always Use These
```
var(--brand)        brand color (ZaloPay blue or dark red)
var(--brand-light)  brand tint (hover backgrounds)
var(--brand-dark)   brand shade (active/pressed states)
var(--surface)      card / panel background
var(--surface2)     slightly offset surface
var(--border)       border color
var(--text)         primary text
var(--text2)        secondary text
var(--muted)        hint / timestamp text
var(--input-bg)     input field background
```
Never hardcode hex colors in components — theme toggling must work automatically.

### Mobile
- Fixed bottom input bar (`position: fixed; bottom: 0`) — never rely on `100vh`
- Blur input before clearing value to flush Vietnamese IME composition buffer
- Do not re-focus input after send on mobile (would pop keyboard up after every reply)
- Safe area inset: `padding-bottom: env(safe-area-inset-bottom, 0px)` on fixed bottom elements
- Test horizontal scroll on the context bar: `overflow-x: auto; -webkit-overflow-scrolling: touch`

---

## Backend Rules

### Action Dispatch Pattern
Every UI-triggered operation goes through a **direct action** (bypasses the LLM for speed):
```python
# In handler():
elif action == "my_action":
    return handle_my_action(payload, context)
```
Handler signature: `def handle_x(payload: dict, context: RequestContext) -> dict`
Return shape: `{"status": "success", ...data}` or `{"status": "error", "error": "message"}`

### LLM Tool (Agent Path)
Every operation also needs a LangChain `@tool` in the appropriate `tools/*.py` file:
```python
@tool
async def my_tool(param: str) -> str:
    """One-line summary. Vietnamese responses expected.

    Args:
        param: Description.
    """
```
Register it in `wallet_agent` tools list in `main.py`.

### Memory Namespace Convention
```
Personal transactions:  /strategies/{TRANSACTION_STRATEGY_ID}/actors/{userId}/transactions
Personal general notes: /strategies/{MEMORY_STRATEGY_ID}/actors/{userId}
Group transactions:     /strategies/{TRANSACTION_STRATEGY_ID}/groups/{groupId}/transactions
Group metadata:         /strategies/{TRANSACTION_STRATEGY_ID}/groups/{groupId}/meta
User group index:       /strategies/{TRANSACTION_STRATEGY_ID}/actors/{userId}/groups
```

### Memory Record Formats
```
# Group member (with deduplication — keep latest UpdatedAt per UserId)
MEMBER | UserId:{id} | Nickname:{nick} | Role:owner|member | JoinedAt:{iso} | UpdatedAt:{iso}

# Group record
GROUP | Name:{name} | GroupId:{id} | CreatedBy:{userId} | CreatedAt:{iso}

# Membership index (per user)
GROUP_MEMBERSHIP | GroupId:{id} | GroupName:{name} | JoinedAt:{iso}

# Transaction
TXID:{id} | Date:{YYYY-MM-DD} | Amount:{sign}{amount} VND | Merchant:{name} | Category:{cat} | Member:{userId} | Note:{text}
```

### Deduplication Rule
When multiple records exist for the same logical entity (e.g. updated nickname), always keep the one with the latest `UpdatedAt` (or `JoinedAt` as fallback). Filter this in the Python handler, not in the LLM prompt.

### Async / Event Loop
All async work goes through `_run_async(coro)` — which submits to the single persistent `_agent_loop`. Never use `asyncio.run()` in a handler — it creates a new loop and breaks stateful objects (checkpointer, HTTP clients).

---

## UX Checklist — Before Shipping Any Feature

- [ ] Works without touching the keyboard (UI path complete)
- [ ] Works from chat with natural Vietnamese text (agent tool complete)
- [ ] No `window.prompt` / `alert` / `confirm` anywhere
- [ ] Loading state shown while async operations run
- [ ] Toast shown for success and error
- [ ] Modal can be confirmed with Enter key, dismissed with Escape / backdrop click
- [ ] Tested on mobile viewport (375px width)
- [ ] CSS uses variables only — works in both light and dark theme
- [ ] Vietnamese strings for all user-facing labels
- [ ] Agent tool docstring explains params in English (LLM reads these)
- [ ] Backend handler returns `{"status": "success"|"error", ...}`

---

## Language
- All **UI labels, toasts, placeholders, modal titles** → Vietnamese
- All **LLM tool docstrings and `Args:` sections** → English (the model reads these)
- All **code comments** → English
- LLM responses → Vietnamese (enforced by SYSTEM_PROMPT)
