"""Regulatory status node - checks FDA and NMPA approvals."""

from agent.state import AgentState
from tools import fda, nmpa
from services.cache import get as cache_get, put as cache_put


async def run(state: AgentState) -> dict:
    """Check FDA and NMPA approval status."""
    drug_names = state.get("drug_names", [])
    targets = state.get("targets", [])

    # Expand drug list from targets via KB if none specified
    if not drug_names and targets:
        from services.target_kb import get_drugs_for_target
        seen = set()
        for t in targets:
            for d in get_drugs_for_target(t):
                if d not in seen:
                    seen.add(d)
                    drug_names.append(d)

    cache_key = f"regulatory|{'|'.join(sorted(drug_names + targets))}"
    cached = cache_get("regulatory", cache_key)
    if cached is not None:
        return cached

    all_fda = []
    all_nmpa = []
    errors = []

    for drug in drug_names:
        try:
            fda_results = await fda.search_approvals(drug)
            all_fda.extend(fda_results)
        except Exception as e:
            errors.append(f"FDA error for {drug}: {str(e)}")

        try:
            nmpa_results = await nmpa.search(drug)
            all_nmpa.extend(nmpa_results)
        except Exception as e:
            errors.append(f"NMPA error for {drug}: {str(e)}")

    if not all_nmpa:
        all_nmpa = await nmpa.get_all()

    result = {"fda_approvals": all_fda, "nmpa_approvals": all_nmpa}
    if errors:
        result["errors"] = errors

    cache_put("regulatory", cache_key, result)
    return result
