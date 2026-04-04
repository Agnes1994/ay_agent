"""Literature search node - searches PubMed and indexes results."""

from agent.state import AgentState
from tools import pubmed
from services import rag as rag_service


async def run(state: AgentState) -> dict:
    """Search PubMed for relevant literature."""
    query = state["query"]
    drug_names = state.get("drug_names", [])

    # Build search query
    if drug_names:
        search_terms = " OR ".join(f'"{name}"' for name in drug_names)
        search_query = f"({search_terms}) AND ({query})"
    else:
        search_query = query

    # Ensure GLP-1 context
    if "glp-1" not in search_query.lower() and "glp1" not in search_query.lower():
        search_query = f"GLP-1 receptor agonist AND ({search_query})"

    try:
        articles = await pubmed.search_and_fetch(search_query)

        # Index into ChromaDB for RAG
        if articles:
            indexed = await rag_service.index_pubmed_articles(articles)

        return {"pubmed_results": articles}
    except Exception as e:
        return {"pubmed_results": [], "errors": [f"PubMed search error: {str(e)}"]}
