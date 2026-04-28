"""Clinical trials node - searches ClinicalTrials.gov."""

from agent.state import AgentState
from services.cache import get as cache_get, put as cache_put
from services.query_mapper import map_query_async
from tools import clinicaltrials


async def run(state: AgentState) -> dict:
    """Search ClinicalTrials.gov for trials related to the mapped query."""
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

    all_trials = []
    seen_nct = set()

    try:
        for drug in drug_names:
            trials = await clinicaltrials.search_studies(query=drug)
            for t in trials:
                if t["nct_id"] not in seen_nct:
                    seen_nct.add(t["nct_id"])
                    all_trials.append(t)

        if not all_trials and targets:
            target_query = " OR ".join(targets)
            trials = await clinicaltrials.search_studies(query=target_query)
            for t in trials:
                if t["nct_id"] not in seen_nct:
                    seen_nct.add(t["nct_id"])
                    all_trials.append(t)

        if not all_trials and search_query:
            trials = await clinicaltrials.search_studies(query=search_query)
            for t in trials:
                if t["nct_id"] not in seen_nct:
                    seen_nct.add(t["nct_id"])
                    all_trials.append(t)

        cache_put("trials", cache_key, all_trials)
        return {
            "clinical_trials": all_trials,
            "drug_names": drug_names or state.get("drug_names", []),
            "targets": targets or state.get("targets", []),
        }
    except Exception as e:
        return {"clinical_trials": [], "errors": [f"ClinicalTrials.gov error: {str(e)}"]}
