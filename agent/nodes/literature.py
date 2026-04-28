"""Literature search node - searches PubMed and indexes results."""

from agent.nodes._base import node_safe
from agent.state import AgentState
from services.cache import get as cache_get, put as cache_put
from tools import pubmed


@node_safe("literature", defaults={"pubmed_results": []})
async def run(state: AgentState) -> dict:
    """检索 PubMed 文献。异常由 node_safe 兜底，不会让整图崩溃。"""
    query = state["query"]
    drug_names = state.get("drug_names", [])
    targets = state.get("targets", [])

    terms = [f'"{name}"' for name in drug_names] + [f'"{t}"' for t in targets]
    search_query = f"({' OR '.join(terms)}) AND ({query})" if terms else query

    cached = None if state.get("force_refresh") else cache_get("pubmed", search_query)
    if cached is not None:
        return {"pubmed_results": cached}

    articles = await pubmed.search_and_fetch(search_query)
    if articles:
        cache_put("pubmed", search_query, articles)
    return {"pubmed_results": articles}
