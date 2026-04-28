"""LangGraph StateGraph - the core agent orchestration."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from agent.nodes import (
    analyst,
    clinical_trials,
    kg_builder,
    literature,
    patent,
    regulatory,
    reporter,
    router,
)
from agent.state import AgentState

logger = logging.getLogger(__name__)

# 进程内 checkpoint，按 thread_id 维护多轮会话状态。
# 后续可升级为 AsyncSqliteSaver(data/checkpoints.sqlite) 获得跨重启持久化，
# 需要 `pip install aiosqlite` 并修改下方 _build_checkpointer。
_CHECKPOINTER = MemorySaver()


def route_by_intent(state: AgentState) -> list[str]:
    """Route to appropriate nodes based on parsed intent."""
    intent = state.get("intent", "chat")

    if intent == "full_report":
        return ["literature", "clinical_trials", "patent", "regulatory"]
    elif intent == "literature":
        return ["literature"]
    elif intent == "pipeline":
        return ["clinical_trials"]
    elif intent == "patent":
        return ["patent"]
    elif intent == "regulatory":
        return ["regulatory"]
    elif intent == "kg_query":
        return ["analyst"]  # Skip data retrieval, use existing KG
    else:  # chat
        return ["analyst"]


def build_graph() -> StateGraph:
    """Build and compile the agent graph."""
    g = StateGraph(AgentState)

    # Add nodes
    g.add_node("router", router.run)
    g.add_node("literature", literature.run)
    g.add_node("clinical_trials", clinical_trials.run)
    g.add_node("patent", patent.run)
    g.add_node("regulatory", regulatory.run)
    g.add_node("kg_builder", kg_builder.run)
    g.add_node("analyst", analyst.run)
    g.add_node("reporter", reporter.run)

    # Entry
    g.add_edge(START, "router")

    # Conditional routing from router
    g.add_conditional_edges(
        "router",
        route_by_intent,
        {
            "literature": "literature",
            "clinical_trials": "clinical_trials",
            "patent": "patent",
            "regulatory": "regulatory",
            "analyst": "analyst",
        },
    )

    # Data source nodes -> KG builder -> Analyst -> Reporter
    g.add_edge("literature", "kg_builder")
    g.add_edge("clinical_trials", "kg_builder")
    g.add_edge("patent", "kg_builder")
    g.add_edge("regulatory", "kg_builder")

    g.add_edge("kg_builder", "analyst")
    g.add_edge("analyst", "reporter")
    g.add_edge("reporter", END)

    return g.compile(checkpointer=_CHECKPOINTER)


# Compiled graph instance
graph = build_graph()


def _initial_state(query: str, force_intent: str, force_refresh: bool, query_type: str) -> AgentState:
    return {
        "query": query,
        "drug_names": [],
        "targets": [],
        "intent": "chat",
        "force_intent": force_intent,
        "force_refresh": force_refresh,
        "query_type": query_type,
        "messages": [],
        "pubmed_results": [],
        "clinical_trials": [],
        "patent_results": [],
        "fda_approvals": [],
        "nmpa_approvals": [],
        "entities": [],
        "relations": [],
        "analysis": {},
        "report_markdown": "",
        "report_payload": {},
        "report_charts": [],
        "errors": [],
    }


def _config(thread_id: str | None) -> dict[str, Any]:
    tid = thread_id or f"oneshot-{uuid.uuid4().hex[:12]}"
    return {"configurable": {"thread_id": tid}}


async def run_agent(
    query: str,
    force_intent: str = "",
    force_refresh: bool = False,
    query_type: str = "",
    thread_id: str | None = None,
) -> AgentState:
    """运行 agent 一轮。传入 thread_id 可在同一会话内继承上次的状态。"""
    state = _initial_state(query, force_intent, force_refresh, query_type)
    result = await graph.ainvoke(state, config=_config(thread_id))
    return result
