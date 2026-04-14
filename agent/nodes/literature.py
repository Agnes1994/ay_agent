"""Literature search node - searches PubMed and indexes results."""

from agent.state import AgentState
from tools import pubmed
from services import rag as rag_service
from services.cache import get as cache_get, put as cache_put


async def run(state: AgentState) -> dict:
    """Search PubMed for relevant literature."""
    query = state["query"]
    drug_names = state.get("drug_names", [])

    targets = state.get("targets", [])

    # Build search query from drugs and targets
    terms = [f'"{name}"' for name in drug_names] + [f'"{t}"' for t in targets]
    if terms:
        search_query = f"({' OR '.join(terms)}) AND ({query})"
    else:
        search_query = query

    try:
        cached = cache_get("pubmed", search_query)
        if cached is not None:
            return {"pubmed_results": cached}

        articles = await pubmed.search_and_fetch(search_query)

        # Index into ChromaDB for RAG
        if articles:
            await rag_service.index_pubmed_articles(articles)
            cache_put("pubmed", search_query, articles)

        return {"pubmed_results": articles}
    except Exception as e:
        return {"pubmed_results": [], "errors": [f"PubMed search error: {str(e)}"]}
