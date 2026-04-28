"""Router node - parses user intent and extracts drug names."""

from langchain_core.messages import HumanMessage

from agent.state import AgentState
from services.query_mapper import map_query_async


async def run(state: AgentState) -> dict:
    """解析用户 query，推断 intent / 药物 / 靶点，并把原始 query 入 messages。"""
    raw_query = state["query"]
    query_type = state.get("query_type", "")
    parsed = await map_query_async(raw_query, query_type=query_type)

    # force_intent 优先，否则用 LLM 推断的 intent
    intent = state.get("force_intent", "") or parsed.get("intent", "chat")

    return {
        "intent": intent,
        "drug_names": parsed.get("drug_names", []),
        "targets": parsed.get("targets", []),
        "query": parsed.get("search_query", raw_query),
        "query_type": query_type,
        "messages": [HumanMessage(content=raw_query)],
    }
