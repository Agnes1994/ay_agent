"""LangGraph StateGraph - the core agent orchestration."""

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

    return g.compile()


# Compiled graph instance
graph = build_graph()


async def run_agent(query: str) -> AgentState:
    """Run the agent with a user query."""
    initial_state: AgentState = {
        "query": query,
        "drug_names": [],
        "targets": [],
        "intent": "chat",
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
        "report_charts": [],
        "errors": [],
    }

    result = await graph.ainvoke(initial_state)
    return result
