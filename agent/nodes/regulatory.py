"""Regulatory status node - checks FDA and NMPA approvals."""

from agent.state import AgentState
from tools import fda, nmpa


async def run(state: AgentState) -> dict:
    """Check FDA and NMPA approval status."""
    drug_names = state.get("drug_names", [])

    # Default GLP-1 drugs if none specified
    if not drug_names:
        drug_names = ["semaglutide", "tirzepatide", "liraglutide", "dulaglutide", "exenatide"]

    all_fda = []
    all_nmpa = []
    errors = []

    for drug in drug_names:
        # FDA
        try:
            fda_results = await fda.search_approvals(drug)
            all_fda.extend(fda_results)
        except Exception as e:
            errors.append(f"FDA error for {drug}: {str(e)}")

        # NMPA
        try:
            nmpa_results = await nmpa.search(drug)
            all_nmpa.extend(nmpa_results)
        except Exception as e:
            errors.append(f"NMPA error for {drug}: {str(e)}")

    # If no drug-specific results, get all NMPA data
    if not all_nmpa:
        all_nmpa = await nmpa.get_all()

    result = {"fda_approvals": all_fda, "nmpa_approvals": all_nmpa}
    if errors:
        result["errors"] = errors
    return result
