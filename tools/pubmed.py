"""PubMed E-utilities tool for literature search and abstract retrieval."""

import xml.etree.ElementTree as ET

from config.settings import settings
from tools.http_client import fetch_json, fetch_xml

BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def _base_params() -> dict:
    params = {}
    if settings.ncbi_api_key:
        params["api_key"] = settings.ncbi_api_key
    return params


async def search(query: str, max_results: int | None = None) -> list[str]:
    """Search PubMed and return a list of PMIDs."""
    max_results = max_results or settings.pubmed_max_results
    params = {
        **_base_params(),
        "db": "pubmed",
        "term": query,
        "retmax": max_results,
        "retmode": "json",
        "sort": "date",
    }
    data = await fetch_json(f"{BASE_URL}/esearch.fcgi", params=params)
    return data.get("esearchresult", {}).get("idlist", [])


async def fetch_abstracts(pmids: list[str]) -> list[dict]:
    """Fetch article details for a list of PMIDs."""
    if not pmids:
        return []

    params = {
        **_base_params(),
        "db": "pubmed",
        "id": ",".join(pmids),
        "rettype": "abstract",
        "retmode": "xml",
    }
    xml_text = await fetch_xml(f"{BASE_URL}/efetch.fcgi", params=params)
    return _parse_pubmed_xml(xml_text)


def _parse_pubmed_xml(xml_text: str) -> list[dict]:
    """Parse PubMed XML into structured dicts."""
    results = []
    root = ET.fromstring(xml_text)

    for article in root.findall(".//PubmedArticle"):
        try:
            medline = article.find("MedlineCitation")
            pmid = medline.findtext("PMID", "")
            art = medline.find("Article")

            title = art.findtext("ArticleTitle", "")
            journal = art.findtext("Journal/Title", "")

            # Abstract
            abstract_parts = []
            abstract_elem = art.find("Abstract")
            if abstract_elem is not None:
                for text in abstract_elem.findall("AbstractText"):
                    label = text.get("Label", "")
                    content = text.text or ""
                    if label:
                        abstract_parts.append(f"{label}: {content}")
                    else:
                        abstract_parts.append(content)
            abstract = " ".join(abstract_parts)

            # Authors
            authors = []
            for author in art.findall("AuthorList/Author"):
                last = author.findtext("LastName", "")
                first = author.findtext("ForeName", "")
                if last:
                    authors.append(f"{last} {first}".strip())

            # Date
            pub_date = art.find("Journal/JournalIssue/PubDate")
            year = pub_date.findtext("Year", "") if pub_date is not None else ""
            month = pub_date.findtext("Month", "") if pub_date is not None else ""
            date_str = f"{year}-{month}" if month else year

            # Keywords / MeSH
            mesh_terms = [
                mh.findtext("DescriptorName", "")
                for mh in medline.findall("MeshHeadingList/MeshHeading")
            ]

            results.append({
                "pmid": pmid,
                "title": title,
                "abstract": abstract,
                "authors": authors[:5],  # first 5
                "journal": journal,
                "date": date_str,
                "mesh_terms": mesh_terms[:10],
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            })
        except Exception:
            continue

    return results


async def search_and_fetch(query: str, max_results: int | None = None) -> list[dict]:
    """Search PubMed and fetch abstracts in one call."""
    pmids = await search(query, max_results)
    return await fetch_abstracts(pmids)
