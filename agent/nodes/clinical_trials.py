"""Clinical trials node - searches ClinicalTrials.gov."""

from agent.state import AgentState
from tools import clinicaltrials


async def run(state: AgentState) -> dict:
    """Search ClinicalTrials.gov for GLP-1 related trials."""
    query = state["query"]
    drug_names = state.get("drug_names", [])
    targets = state.get("targets", [])

    all_trials = []
    seen_nct = set()

    try:
        # Search by drug names
        for drug in drug_names:
            trials = await clinicaltrials.search_studies(query=drug)
            for t in trials:
                if t["nct_id"] not in seen_nct:
                    seen_nct.add(t["nct_id"])
                    all_trials.append(t)

        # Also search broader GLP-1 query if no drug-specific results
        if not all_trials:
            fallback = targets[0] if targets else "GLP-1 receptor agonist"
            trials = await clinicaltrials.search_studies(query=fallback)
            for t in trials:
                if t["nct_id"] not in seen_nct:
                    seen_nct.add(t["nct_id"])
                    all_trials.append(t)

        return {"clinical_trials": all_trials}
    except Exception as e:
        return {"clinical_trials": [], "errors": [f"ClinicalTrials.gov error: {str(e)}"]}
