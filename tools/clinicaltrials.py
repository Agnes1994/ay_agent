"""ClinicalTrials.gov v2 API tool for clinical trial search."""

from config.settings import settings
from tools.http_client import fetch_json

BASE_URL = "https://clinicaltrials.gov/api/v2"


async def search_studies(
    query: str,
    condition: str = "",
    phase: str = "",
    status: str = "",
    max_results: int | None = None,
) -> list[dict]:
    max_results = max_results or settings.clinicaltrials_max_results
    params = {
        "query.term": query,
        "pageSize": min(max_results, 100),
        "format": "json",
        "fields": (
            "NCTId,BriefTitle,OverallStatus,Phase,LeadSponsorName,"
            "StartDate,PrimaryCompletionDate,Condition,InterventionName,"
            "EnrollmentCount,StudyType,BriefSummary"
        ),
    }
    if condition:
        params["query.cond"] = condition
    if phase:
        params["filter.advanced"] = f"AREA[Phase]{phase}"
    if status:
        params["filter.overallStatus"] = status

    data = await fetch_json(f"{BASE_URL}/studies", params=params)
    studies = data.get("studies", [])
    return [_parse_study(s) for s in studies]


def _parse_study(study: dict) -> dict:
    proto = study.get("protocolSection", {})
    ident = proto.get("identificationModule", {})
    status_mod = proto.get("statusModule", {})
    sponsor_mod = proto.get("sponsorCollaboratorsModule", {})
    design_mod = proto.get("designModule", {})
    conditions_mod = proto.get("conditionsModule", {})
    interventions_mod = proto.get("armsInterventionsModule", {})
    desc_mod = proto.get("descriptionModule", {})

    lead_sponsor = sponsor_mod.get("leadSponsor", {})
    interventions = []
    for inv in interventions_mod.get("interventions", []):
        interventions.append({"name": inv.get("name", ""), "type": inv.get("type", "")})

    phases = design_mod.get("phases", [])

    return {
        "nct_id": ident.get("nctId", ""),
        "title": ident.get("briefTitle", ""),
        "status": status_mod.get("overallStatus", ""),
        "phase": ", ".join(phases) if phases else "N/A",
        "sponsor": lead_sponsor.get("name", ""),
        "conditions": conditions_mod.get("conditions", []),
        "interventions": interventions,
        "enrollment": design_mod.get("enrollmentInfo", {}).get("count"),
        "start_date": status_mod.get("startDateStruct", {}).get("date", ""),
        "completion_date": status_mod.get("primaryCompletionDateStruct", {}).get("date", ""),
        "summary": desc_mod.get("briefSummary", ""),
        "url": f"https://clinicaltrials.gov/study/{ident.get('nctId', '')}",
    }


async def get_study(nct_id: str) -> dict:
    data = await fetch_json(f"{BASE_URL}/studies/{nct_id}", params={"format": "json"})
    return _parse_study(data)
