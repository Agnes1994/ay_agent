"""LangGraph StateGraph - the core agent orchestration."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from agent.nodes import (
    agent_loop,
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
    """根据 router 解析出的 intent 路由到不同后续节点。

    full_report：固定 DAG 并行抓 4 个数据源
    deep_research：交给 ReAct 工具循环（LLM 自主决定调用次数与顺序）
    其余意图按数据源拆分
    """
    intent = state.get("intent", "chat")

    if intent == "full_report":
        return ["literature", "clinical_trials", "patent", "regulatory"]
    if intent == "deep_research":
        return ["agent_loop"]
    if intent == "literature":
        return ["literature"]
    if intent == "pipeline":
        return ["clinical_trials"]
    if intent == "patent":
        return ["patent"]
    if intent == "regulatory":
        return ["regulatory"]
    if intent == "kg_query":
        return ["analyst"]
    return ["analyst"]  # chat 默认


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
    g.add_node("agent_loop", agent_loop.run)

    g.add_edge(START, "router")

    g.add_conditional_edges(
        "router",
        route_by_intent,
        {
            "literature": "literature",
            "clinical_trials": "clinical_trials",
            "patent": "patent",
            "regulatory": "regulatory",
            "analyst": "analyst",
            "agent_loop": "agent_loop",
        },
    )

    # 固定 DAG 路径：4 个数据节点 → KG → Analyst → Reporter
    g.add_edge("literature", "kg_builder")
    g.add_edge("clinical_trials", "kg_builder")
    g.add_edge("patent", "kg_builder")
    g.add_edge("regulatory", "kg_builder")

    g.add_edge("kg_builder", "analyst")
    g.add_edge("analyst", "reporter")
    g.add_edge("reporter", END)

    # ReAct 路径：agent_loop 自闭环结束
    g.add_edge("agent_loop", END)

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
    """运行 agent 一轮。传入 thread_id 可在同一会话内继承上次的状态。

    每次调用前会清零 token 用量计数；调用方可在 run 结束后用
    ``services.llm.get_usage_snapshot()`` 读出本轮的 LLM 用量与成本。
    """
    from services.llm import reset_usage  # 延迟导入避免在 import graph 时触发 LLM 模块初始化
    reset_usage()
    state = _initial_state(query, force_intent, force_refresh, query_type)
    result = await graph.ainvoke(state, config=_config(thread_id))
    return result


# 节点名 -> 用户可读的中文提示
_NODE_LABELS = {
    "router": "解析意图与药物 / 靶点",
    "literature": "检索 PubMed 文献",
    "clinical_trials": "检索 ClinicalTrials.gov",
    "patent": "检索专利",
    "regulatory": "查询 FDA / NMPA 监管状态",
    "kg_builder": "抽取实体并写入知识图谱",
    "analyst": "生成竞品分析",
    "reporter": "组装双语报告",
    "agent_loop": "ReAct 工具循环（自主探索）",
}


async def run_agent_stream(
    query: str,
    force_intent: str = "",
    force_refresh: bool = False,
    query_type: str = "",
    thread_id: str | None = None,
):
    """运行 agent 并以事件流方式产出进度。

    每个事件形如：
      {"type": "node_start"|"node_end"|"final"|"error", "node": str, "msg": str, "state": dict?}

    最后一个事件 type=="final" 携带完整 state（与 run_agent 返回值等价）。
    """
    state = _initial_state(query, force_intent, force_refresh, query_type)
    config = _config(thread_id)

    final_state: dict = {}
    try:
        async for ev in graph.astream_events(state, config=config, version="v2"):
            etype = ev.get("event", "")
            name = ev.get("name", "")
            # 只关心节点级事件，忽略内部 LLM / chain 子事件以减少噪声
            if name not in _NODE_LABELS:
                continue
            if etype == "on_chain_start":
                yield {"type": "node_start", "node": name, "msg": _NODE_LABELS[name]}
            elif etype == "on_chain_end":
                yield {"type": "node_end", "node": name, "msg": f"{_NODE_LABELS[name]} 完成"}

        # astream_events 不直接返回最终 state，再 ainvoke 一次拿结果（命中 checkpointer，无重复 LLM 调用代价由缓存层吸收）
        # 用 graph.aget_state 也行，但 ainvoke 更稳。这里改用 astream 拿 final values 避免重复执行：
    except Exception as exc:  # noqa: BLE001
        yield {"type": "error", "node": "graph", "msg": f"{type(exc).__name__}: {exc}"}
        return

    # 最终 state：从 checkpointer 读取
    try:
        snap = await graph.aget_state(config)
        final_state = dict(snap.values) if snap and snap.values else {}
    except Exception as exc:  # noqa: BLE001
        yield {"type": "error", "node": "graph", "msg": f"读取最终 state 失败: {exc}"}
        return

    yield {"type": "final", "node": "graph", "msg": "完成", "state": final_state}
