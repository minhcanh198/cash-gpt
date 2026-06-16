"""
Smart E-Wallet — entrypoint.

See ARCHITECTURE.md for the full module map.

POST /invocations  — action-based dispatch (see handler() below)
GET  /             — serves chat.html
"""

import os
from dotenv import load_dotenv

load_dotenv()

from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from greennode_agentbase import GreenNodeAgentBaseApp, RequestContext, PingStatus

from core.db import init_db
from core.tracing import init_tracing
from handlers.chat import handle_chat, handle_chat_stream
from handlers.report import handle_report
from handlers.alerts import handle_alert_check
from handlers.groups import (
    handle_list_groups,
    handle_group_members,
    handle_create_group,
    handle_join_group,
    handle_update_nickname,
    handle_kick_member,
    handle_leave_group,
)

# ─── DB + Tracing + App ───────────────────────────────────────────────────────

init_db()
init_tracing()

app = GreenNodeAgentBaseApp(middleware=[
    Middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
])

try:
    from opentelemetry.instrumentation.starlette import StarletteInstrumentor
    StarletteInstrumentor().instrument_app(app)
except Exception:
    pass  # non-fatal if instrumentor unavailable

# ─── Routes ───────────────────────────────────────────────────────────────────

async def _serve_chat_ui(request: Request) -> HTMLResponse:
    with open(os.path.join(os.path.dirname(__file__), "chat.html")) as f:
        return HTMLResponse(f.read(), headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        })

async def _chat_stream_route(request: Request):
    user_id = request.headers.get("X-GreenNode-AgentBase-User-Id", "")
    session_id = request.headers.get("X-GreenNode-AgentBase-Session-Id", "")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    return await handle_chat_stream(payload, user_id, session_id)

async def _get_transactions(request: Request) -> JSONResponse:
    user_id = request.query_params.get("user_id", "")
    if not user_id:
        return JSONResponse({"status": "error", "error": "user_id required"}, status_code=400)
    from core.db import get_conn
    rows = get_conn().execute(
        "SELECT * FROM transactions WHERE user_id=? ORDER BY date DESC, created_at DESC LIMIT 200",
        (user_id,),
    ).fetchall()
    return JSONResponse({"status": "success", "transactions": [dict(r) for r in rows]})


async def _transaction_item(request: Request) -> JSONResponse:
    txid = request.path_params["txid"]
    user_id = request.query_params.get("user_id", "")
    if not user_id:
        return JSONResponse({"status": "error", "error": "user_id required"}, status_code=400)
    from core.db import get_conn
    conn = get_conn()
    if request.method == "DELETE":
        r = conn.execute("DELETE FROM transactions WHERE id=? AND user_id=?", (txid, user_id))
        conn.commit()
        return JSONResponse({"status": "success"} if r.rowcount else {"status": "error", "error": "not found"})
    if request.method == "PATCH":
        body = await request.json()
        allowed = {"amount", "merchant", "category", "note", "date"}
        fields = {k: v for k, v in body.items() if k in allowed}
        if not fields:
            return JSONResponse({"status": "error", "error": "no valid fields"}, status_code=400)
        set_clause = ", ".join(f"{k}=?" for k in fields)
        r = conn.execute(
            f"UPDATE transactions SET {set_clause} WHERE id=? AND user_id=?",
            list(fields.values()) + [txid, user_id],
        )
        conn.commit()
        return JSONResponse({"status": "success"} if r.rowcount else {"status": "error", "error": "not found"})
    return JSONResponse({"status": "error", "error": "method not allowed"}, status_code=405)


app.add_route("/", _serve_chat_ui, methods=["GET"])
app.add_route("/chat/stream", _chat_stream_route, methods=["POST"])
async def _get_group_transactions(request: Request) -> JSONResponse:
    group_id = request.query_params.get("group_id", "")
    if not group_id:
        return JSONResponse({"status": "error", "error": "group_id required"}, status_code=400)
    from core.db import get_conn
    rows = get_conn().execute("""
        SELECT gt.*, COALESCE(gm.nickname, gt.user_id) AS member_name
        FROM group_transactions gt
        LEFT JOIN group_members gm ON gm.group_id = gt.group_id AND gm.user_id = gt.user_id
        WHERE gt.group_id = ?
        ORDER BY gt.date DESC, gt.created_at DESC LIMIT 200
    """, (group_id,)).fetchall()
    return JSONResponse({"status": "success", "transactions": [dict(r) for r in rows]})


async def _group_transaction_item(request: Request) -> JSONResponse:
    txid = request.path_params["txid"]
    group_id = request.query_params.get("group_id", "")
    if not group_id:
        return JSONResponse({"status": "error", "error": "group_id required"}, status_code=400)
    from core.db import get_conn
    conn = get_conn()
    if request.method == "DELETE":
        r = conn.execute("DELETE FROM group_transactions WHERE id=? AND group_id=?", (txid, group_id))
        conn.commit()
        return JSONResponse({"status": "success"} if r.rowcount else {"status": "error", "error": "not found"})
    if request.method == "PATCH":
        body = await request.json()
        allowed = {"amount", "merchant", "category", "note", "date"}
        fields = {k: v for k, v in body.items() if k in allowed}
        if not fields:
            return JSONResponse({"status": "error", "error": "no valid fields"}, status_code=400)
        set_clause = ", ".join(f"{k}=?" for k in fields)
        r = conn.execute(
            f"UPDATE group_transactions SET {set_clause} WHERE id=? AND group_id=?",
            list(fields.values()) + [txid, group_id],
        )
        conn.commit()
        return JSONResponse({"status": "success"} if r.rowcount else {"status": "error", "error": "not found"})
    return JSONResponse({"status": "error", "error": "method not allowed"}, status_code=405)


async def _get_budget(request: Request) -> JSONResponse:
    user_id = request.query_params.get("user_id", "")
    if not user_id:
        return JSONResponse({"status": "error", "error": "user_id required"}, status_code=400)
    from core.db import get_conn
    from datetime import datetime
    rows = get_conn().execute(
        "SELECT key, value FROM user_settings WHERE user_id=?", (user_id,)
    ).fetchall()
    data = {r["key"]: r["value"] for r in rows}
    return JSONResponse({"status": "success", "salary": int(data.get("salary", 0)), "budgets": __import__("json").loads(data.get("budgets", "{}"))})


async def _put_budget(request: Request) -> JSONResponse:
    user_id = request.query_params.get("user_id", "")
    if not user_id:
        return JSONResponse({"status": "error", "error": "user_id required"}, status_code=400)
    import json
    from datetime import datetime
    from core.db import get_conn
    body = await request.json()
    conn = get_conn()
    now = datetime.now().isoformat()
    for key in ("salary", "budgets"):
        if key in body:
            val = str(body[key]) if key == "salary" else json.dumps(body[key])
            conn.execute(
                "INSERT OR REPLACE INTO user_settings (user_id, key, value, updated_at) VALUES (?,?,?,?)",
                (user_id, key, val, now),
            )
    conn.commit()
    return JSONResponse({"status": "success"})


app.add_route("/budget", _get_budget, methods=["GET"])
app.add_route("/budget", _put_budget, methods=["PUT"])
app.add_route("/transactions", _get_transactions, methods=["GET"])
app.add_route("/transactions/{txid}", _transaction_item, methods=["DELETE", "PATCH"])
app.add_route("/group-transactions", _get_group_transactions, methods=["GET"])
app.add_route("/group-transactions/{txid}", _group_transaction_item, methods=["DELETE", "PATCH"])

# ─── Entrypoint ───────────────────────────────────────────────────────────────

_ACTIONS = {
    "chat":         handle_chat,
    "report":       handle_report,
    "alert_check":  handle_alert_check,
    "list_groups":  handle_list_groups,
    "group_members": handle_group_members,
    "create_group": handle_create_group,
    "join_group":   handle_join_group,
    "update_nickname": handle_update_nickname,
    "kick_member":  handle_kick_member,
    "leave_group":  handle_leave_group,
}


@app.entrypoint
def handler(payload: dict, context: RequestContext) -> dict:
    action = payload.get("action", "chat")
    fn = _ACTIONS.get(action)
    if fn is None:
        return {
            "status": "error",
            "error": f"Unknown action '{action}'. Valid: {', '.join(_ACTIONS)}.",
        }
    return fn(payload, context)


@app.ping
def health_check() -> PingStatus:
    return PingStatus.HEALTHY


if __name__ == "__main__":
    app.run(port=8080, host="0.0.0.0")
