"""
General-purpose memory tools (remember / recall).

Stores arbitrary facts about the user — preferences, financial goals, tone hints.
Uses a separate namespace from transactions so searches don't cross-contaminate.

Namespace: /strategies/{MEMORY_STRATEGY_ID}/actors/{actorId}
"""

import os
from langchain_core.tools import tool
from langgraph.config import get_config
from greennode_agentbase.memory import MemoryClient
from greennode_agentbase.memory.models import MemoryRecordSearchRequest

from tools.wallet import MEMORY_ID

MEMORY_STRATEGY_ID = os.environ.get("MEMORY_STRATEGY_ID", "default")

_memory_client = MemoryClient()


def _actor_id() -> str:
    try:
        config = get_config()
        return config["configurable"].get("actor_id", "default-user")
    except Exception:
        return "default-user"


def _namespace(actor_id: str) -> str:
    return f"/strategies/{MEMORY_STRATEGY_ID}/actors/{actor_id}"


@tool
async def remember(fact: str) -> str:
    """Store an important fact about the user's financial preferences, goals, or notes.

    Args:
        fact: The fact to remember. Examples:
              "User's monthly salary is 20,000,000 VND"
              "User wants to save at least 20% of income each month"
              "User prefers to spend max 200,000 VND/day on food"
    """
    actor_id = _actor_id()
    await _memory_client.insert_memory_records_directly_async(
        id=MEMORY_ID,
        namespace=_namespace(actor_id),
        request={"memoryRecords": [fact]},
    )
    return f"✅ Remembered: {fact}"


@tool
async def recall(query: str) -> str:
    """Recall stored facts about the user's financial preferences, goals, or notes.

    Args:
        query: What to look for (e.g. "spending preferences", "savings goal",
               "budget limits", "financial notes").
    """
    actor_id = _actor_id()
    results = await _memory_client.search_memory_records_async(
        id=MEMORY_ID,
        namespace=_namespace(actor_id),
        request=MemoryRecordSearchRequest(query=query, limit=10),
    )
    if not results:
        return "No relevant memories found."
    return "\n".join(f"- {r['memory']} (relevance: {r['score']:.2f})" for r in results)
