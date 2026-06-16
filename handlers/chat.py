"""
Conversational chat handler.

Routes user messages through the LangGraph agent with per-user memory.
Thread ID = session_id, actor ID = user_id (injected via LangGraph configurable).
"""

import asyncio
import json
import logging
import time
from datetime import datetime

from opentelemetry import trace
from starlette.responses import StreamingResponse
from greennode_agentbase import RequestContext

from core.agent import wallet_agent
from core.loop import _agent_loop, _run_async
from core.tracing import get_tracer

logger = logging.getLogger(__name__)


def handle_chat(payload: dict, context: RequestContext) -> dict:
    if not context.user_id or not context.session_id:
        return {
            "status": "error",
            "error": "Missing required headers: X-GreenNode-AgentBase-User-Id and X-GreenNode-AgentBase-Session-Id",
        }

    message = payload.get("message") or payload.get("question", "")
    if not message:
        return {"status": "error", "error": "Missing 'message' in request body."}

    tracer = get_tracer()
    with tracer.start_as_current_span("chat.handle") as span:
        span.set_attribute("user.id", context.user_id)
        span.set_attribute("session.id", context.session_id or "")
        span.set_attribute("message.length", len(message))

        t0 = time.perf_counter()
        try:
            with tracer.start_as_current_span("agent.invoke") as agent_span:
                result = _run_async(wallet_agent.ainvoke(
                    {"messages": [{"role": "user", "content": message}]},
                    config={"configurable": {"thread_id": context.session_id, "actor_id": context.user_id}},
                ))

            elapsed = time.perf_counter() - t0
            messages = result["messages"]
            tool_calls = sum(1 for m in messages if getattr(m, "type", "") == "tool")
            llm_steps = len(messages) - 1

            span.set_attribute("tool.calls", tool_calls)
            span.set_attribute("llm.steps", llm_steps)
            span.set_attribute("duration_ms", round(elapsed * 1000))

            logger.info(
                "chat ok | user=%s | %.2fs | %d tool call(s) | llm_steps=%d",
                context.user_id, elapsed, tool_calls, llm_steps,
            )
            return {
                "status": "success",
                "response": messages[-1].content,
                "user_id": context.user_id,
                "session_id": context.session_id,
                "timestamp": datetime.now().isoformat(),
            }
        except Exception as exc:
            elapsed = time.perf_counter() - t0
            span.set_attribute("error", True)
            span.set_attribute("error.message", str(exc))
            span.record_exception(exc)
            span.set_status(trace.StatusCode.ERROR, str(exc))
            logger.error("chat error | user=%s | %.2fs | %s", context.user_id, elapsed, exc)
            return {
                "status": "error",
                "error": f"Agent error: {exc}",
                "user_id": context.user_id,
                "session_id": context.session_id,
                "timestamp": datetime.now().isoformat(),
            }


async def handle_chat_stream(payload: dict, user_id: str, session_id: str) -> StreamingResponse:
    """Return an SSE StreamingResponse that yields LLM tokens as they arrive.

    Uses two event loops:
    - _agent_loop runs astream_events (owns the LangGraph/LLM async objects)
    - Starlette's loop drives the async generator consumed by StreamingResponse
    Items cross loops via call_soon_threadsafe into an asyncio.Queue.
    """
    message = payload.get("message") or payload.get("question", "")
    if not message:
        async def _err():
            yield 'data: {"error": "Missing message"}\n\n'
        return StreamingResponse(_err(), media_type="text/event-stream")

    starlette_loop = asyncio.get_event_loop()
    aio_q: asyncio.Queue = asyncio.Queue()

    async def _astream():
        try:
            async for event in wallet_agent.astream_events(
                {"messages": [{"role": "user", "content": message}]},
                config={"configurable": {"thread_id": session_id, "actor_id": user_id}},
                version="v2",
            ):
                if event["event"] == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    content = chunk.content
                    # Tool-call chunks produce list/dict content; skip those.
                    if isinstance(content, str) and content:
                        starlette_loop.call_soon_threadsafe(aio_q.put_nowait, ("t", content))
            starlette_loop.call_soon_threadsafe(aio_q.put_nowait, ("d", None))
        except Exception as exc:
            logger.error("stream error | user=%s | %s", user_id, exc)
            starlette_loop.call_soon_threadsafe(aio_q.put_nowait, ("e", str(exc)))

    asyncio.run_coroutine_threadsafe(_astream(), _agent_loop)

    async def _gen():
        while True:
            k, v = await asyncio.wait_for(aio_q.get(), timeout=120)
            if k == "t":
                yield f"data: {json.dumps({'token': v})}\n\n"
            elif k == "d":
                yield "data: [DONE]\n\n"
                break
            else:
                yield f"data: {json.dumps({'error': v})}\n\n"
                break

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
