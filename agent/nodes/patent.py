"""Patent search node."""

from agent.state import AgentState
from tools import patents
from services.cache import get as cache_get, put as cache_put


async def run(state: AgentState) -> dict:
    """Search for relevant patents."""
    query = state["query"]
    drug_names = state.get("drug_names", [])

    targets = state.get("targets", [])

    cache_key = f"{query}|{'|'.join(sorted(drug_names + targets))}"
    cached = None if state.get("force_refresh") else cache_get("patents", cache_key)
    if cached is not None:
        return {"patent_results": cached}

    all_patents = []
    seen = set()

    try:
        for drug in drug_names:
            results = await patents.search(drug)
            for p in results:
                pid = p.get("patent_id", "")
                if pid and pid not in seen:
                    seen.add(pid)
                    all_patents.append(p)

        # Also search by raw query and each target to catch class-level patents
        for q in ([query] + targets):
            results = await patents.search(q)
            for p in results:
                pid = p.get("patent_id", "")
                if pid and pid not in seen:
                    seen.add(pid)
                    all_patents.append(p)

        cache_put("patents", cache_key, all_patents)
        return {"patent_results": all_patents}
    except Exception as e:
        return {"patent_results": [], "errors": [f"Patent search error: {str(e)}"]}
