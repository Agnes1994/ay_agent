"""Clinical trials node - searches ClinicalTrials.gov."""

from agent.state import AgentState
from tools import clinicaltrials
from services.cache import get as cache_get, put as cache_put


async def run(state: AgentState) -> dict:
    """Search ClinicalTrials.gov for GLP-1 related trials."""
    query = state["query"]
    drug_names = state.get("drug_names", [])

    targets = state.get("targets", [])

    cache_key = f"{query}|{'|'.join(sorted(drug_names + targets))}"
    cached = cache_get("trials", cache_key)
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

        cache_put("trials", cache_key, all_trials)
        return {"clinical_trials": all_trials}
    except Exception as e:
        return {"clinical_trials": [], "errors": [f"ClinicalTrials.gov error: {str(e)}"]}
