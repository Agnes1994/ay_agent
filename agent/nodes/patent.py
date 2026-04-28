"""Patent search node."""

from agent.nodes._base import node_safe
from agent.state import AgentState
from services.cache import get as cache_get, put as cache_put
from tools import patents


@node_safe("patent", defaults={"patent_results": []})
async def run(state: AgentState) -> dict:
    """检索专利，按药物 / 靶点 / 原始 query 多渠道并去重。"""
    query = state["query"]
    drug_names = state.get("drug_names", [])
    targets = state.get("targets", [])

    cache_key = f"{query}|{'|'.join(sorted(drug_names + targets))}"
    cached = None if state.get("force_refresh") else cache_get("patents", cache_key)
    if cached is not None:
        return {"patent_results": cached}

    all_patents: list[dict] = []
    seen: set[str] = set()

    async def _collect(term: str) -> None:
        for p in await patents.search(term):
            pid = p.get("patent_id", "")
            if pid and pid not in seen:
                seen.add(pid)
                all_patents.append(p)

    for drug in drug_names:
        await _collect(drug)
    for term in [query, *targets]:
        await _collect(term)

    cache_put("patents", cache_key, all_patents)
    return {"patent_results": all_patents}
