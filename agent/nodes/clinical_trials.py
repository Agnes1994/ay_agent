"""Clinical trials node - searches ClinicalTrials.gov."""

from agent.nodes._base import node_safe
from agent.state import AgentState
from services.cache import get as cache_get, put as cache_put
from services.query_mapper import map_query_async
from tools import clinicaltrials


@node_safe("clinical_trials", defaults={"clinical_trials": []})
async def run(state: AgentState) -> dict:
    """检索 ClinicalTrials.gov，按映射后的药物 / 靶点 / 原始 query 三层 fallback。"""
    query = state["query"]
    query_type = state.get("query_type", "")
    mapped = await map_query_async(query, query_type=query_type)
    drug_names = mapped.get("drug_names", []) or state.get("drug_names", [])
    targets = mapped.get("targets", []) or state.get("targets", [])
    search_query = mapped.get("search_query", query)

    cache_key = f"{search_query}|{'|'.join(sorted(drug_names + targets))}"
    cached = None if state.get("force_refresh") else cache_get("trials", cache_key)
    if cached is not None:
        return {"clinical_trials": cached}

    all_trials: list[dict] = []
    seen_nct: set[str] = set()

    def _merge(trials: list[dict]) -> None:
        for t in trials:
            nct = t.get("nct_id")
            if nct and nct not in seen_nct:
                seen_nct.add(nct)
                all_trials.append(t)

    for drug in drug_names:
        _merge(await clinicaltrials.search_studies(query=drug))

    if not all_trials and targets:
        _merge(await clinicaltrials.search_studies(query=" OR ".join(targets)))

    if not all_trials and search_query:
        _merge(await clinicaltrials.search_studies(query=search_query))

    cache_put("trials", cache_key, all_trials)
    return {
        "clinical_trials": all_trials,
        "drug_names": drug_names or state.get("drug_names", []),
        "targets": targets or state.get("targets", []),
    }
