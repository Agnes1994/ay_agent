"""openFDA API tool for drug approval and label search."""

from tools.http_client import fetch_json

BASE_URL = "https://api.fda.gov"


async def search_approvals(drug_name: str, limit: int = 10) -> list[dict]:
    """Search FDA drug approvals by generic name."""
    params = {
        "search": f'openfda.generic_name:"{drug_name}"',
        "limit": limit,
    }
    try:
        data = await fetch_json(f"{BASE_URL}/drug/drugsfda.json", params=params)
    except Exception:
        return []

    results = []
    for item in data.get("results", []):
        products = item.get("products", [])
        submissions = item.get("submissions", [])

        # Get the latest approval submission
        approval_date = ""
        for sub in submissions:
            if sub.get("submission_status") == "AP":
                approval_date = sub.get("submission_date", "")
                break

        for product in products:
            results.append({
                "drug_name": product.get("brand_name", ""),
                "generic_name": drug_name,
                "application_number": item.get("application_number", ""),
                "sponsor": item.get("sponsor_name", ""),
                "approval_date": approval_date,
                "dosage_form": product.get("dosage_form", ""),
                "route": product.get("route", ""),
                "active_ingredients": [
                    ai.get("name", "")
                    for ai in product.get("active_ingredients", [])
                ],
            })

    return results


async def search_labels(drug_name: str, limit: int = 3) -> list[dict]:
    """Search FDA drug labels for prescribing information."""
    params = {
        "search": f'openfda.generic_name:"{drug_name}"',
        "limit": limit,
    }
    try:
        data = await fetch_json(f"{BASE_URL}/drug/label.json", params=params)
    except Exception:
        return []

    results = []
    for item in data.get("results", []):
        openfda = item.get("openfda", {})
        results.append({
            "brand_name": openfda.get("brand_name", [""])[0] if openfda.get("brand_name") else "",
            "generic_name": openfda.get("generic_name", [""])[0] if openfda.get("generic_name") else drug_name,
            "indications": item.get("indications_and_usage", [""])[0][:500],
            "warnings": item.get("warnings", [""])[0][:300] if item.get("warnings") else "",
            "dosage": item.get("dosage_and_administration", [""])[0][:300] if item.get("dosage_and_administration") else "",
        })

    return results
