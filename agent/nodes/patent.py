"""Patent search node."""

from agent.state import AgentState
from tools import patents


async def run(state: AgentState) -> dict:
    """Search for relevant patents."""
    query = state["query"]
    drug_names = state.get("drug_names", [])

    targets = state.get("targets", [])

    all_patents = []
    seen = set()

    try:
        # Search by drug names
        for drug in drug_names:
            results = await patents.search(drug)
            for p in results:
                pid = p.get("patent_id", "")
                if pid and pid not in seen:
                    seen.add(pid)
                    all_patents.append(p)

        # Broader search by targets
        if not all_patents and targets:
            target_query = " ".join(targets)
            results = await patents.search(target_query)
            for p in results:
                pid = p.get("patent_id", "")
                if pid and pid not in seen:
                    seen.add(pid)
                    all_patents.append(p)

        return {"patent_results": all_patents}
    except Exception as e:
        return {"patent_results": [], "errors": [f"Patent search error: {str(e)}"]}
