"""Agent state definition for LangGraph."""

from operator import add
from typing import Annotated, Literal, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """State shared across all nodes in the agent graph."""

    # User input
    query: str
    drug_names: list[str]
    targets: list[str]  # biological targets / mechanisms, e.g. ["GLP-1R", "GIPR"]
    intent: Literal[
        "literature", "pipeline", "patent", "regulatory",
        "kg_query", "full_report", "chat", "deep_research",
    ]

    # Conversation messages
    messages: Annotated[list, add_messages]

    # Data source results
    pubmed_results: list[dict]
    clinical_trials: list[dict]
    patent_results: list[dict]
    fda_approvals: list[dict]
    nmpa_approvals: list[dict]

    # Knowledge graph extraction
    entities: list[dict]
    relations: list[dict]

    # Analysis & output
    analysis: dict
    report_markdown: str
    report_payload: dict
    report_charts: list[dict]

    # Control
    force_intent: str  # If set, router uses this instead of LLM-determined intent
    force_refresh: bool  # If True, skip node-level caches
    query_type: str  # "", "drug", "target", "biomarker", "disease" — user-provided type hint
    # 多个并行节点都可能写入 errors，用 add reducer 累加而不是覆盖
    errors: Annotated[list[str], add]
