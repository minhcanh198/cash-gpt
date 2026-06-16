"""
Persistent async event loop shared across all request handlers.

Using asyncio.run() per request would create a new loop each time, breaking
stateful async objects (checkpointer, HTTP clients) that bind to a specific loop.
All async work in handlers goes through _run_async().
"""

import asyncio
import threading

_agent_loop = asyncio.new_event_loop()
threading.Thread(target=_agent_loop.run_forever, daemon=True).start()


def _run_async(coro):
    """Submit a coroutine to the persistent loop and block until done."""
    return asyncio.run_coroutine_threadsafe(coro, _agent_loop).result()
