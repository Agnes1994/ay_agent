"""Query mapping helpers for drugs, targets, and search intent."""

from __future__ import annotations

import json

from agent.prompts.router import ROUTER_SYSTEM_PROMPT
from services.cache import get as cache_get, put as cache_put
from services.llm import generate_text, generate_text_sync
from services.target_kb import (
    extract_targets_from_text,
    normalize_target_alias,
    search_drugs_by_query,
)

MAPPING_VERSION = "v2"

QUERY_ALIASES = {
    "tnf-a": "TNF-alpha",
    "tnfa": "TNF-alpha",
    "tnf alpha": "TNF-alpha",
    "tnf-alpha": "TNF-alpha",
    "tnfα": "TNF-alpha",
    "tumor necrosis factor": "TNF-alpha",
    "glp1": "GLP-1 receptor agonist",
    "glp-1": "GLP-1 receptor agonist",
    "pd1": "PD-1",
    "pdl1": "PD-L1",
}

DISEASE_DRUG_MAP = {
    "rheumatoid arthritis": ["adalimumab", "etanercept", "infliximab"],
    "crohn": ["adalimumab", "infliximab", "certolizumab pegol"],
    "ulcerative colitis": ["adalimumab", "infliximab", "golimumab"],
    "psoriasis": ["adalimumab", "etanercept", "infliximab"],
    "nsclc": ["osimertinib", "erlotinib", "gefitinib"],
    "non-small cell lung cancer": ["osimertinib", "erlotinib", "gefitinib"],
    "her2-positive breast cancer": ["trastuzumab", "pertuzumab"],
    "breast cancer": ["trastuzumab", "pertuzumab"],
    "lymphoma": ["rituximab", "obinutuzumab"],
    "chronic myeloid leukemia": ["imatinib", "dasatinib"],
    "cml": ["imatinib", "dasatinib"],
    "type 2 diabetes": ["semaglutide", "tirzepatide", "liraglutide"],
    "obesity": ["semaglutide", "tirzepatide", "liraglutide"],
}


def _strip_json_fence(content: str) -> str:
    if "```json" in content:
        return content.split("```json", 1)[1].split("```", 1)[0]
    if "```" in content:
        return content.split("```", 1)[1].split("```", 1)[0]
    return content


def _dedupe(values: list[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        item = (value or "").strip()
        key = item.lower()
        if item and key not in seen:
            seen.add(key)
            result.append(item)
    return result


def _normalize_query_text(query: str) -> str:
    raw = (query or "").strip()
    lowered = raw.lower()
    for key, value in QUERY_ALIASES.items():
        if lowered == key:
            return value
    return raw


def _disease_drugs(query: str, query_type: str) -> list[str]:
    if query_type != "disease":
        return []
    lowered = query.lower()
    matched = []
    for disease, drugs in DISEASE_DRUG_MAP.items():
        if disease in lowered:
            matched.extend(drugs)
    return _dedupe(matched)


def _merge_with_kb(query: str, query_type: str, parsed: dict) -> dict:
    canonical_query = _normalize_query_text(query)
    drug_names = _dedupe(parsed.get("drug_names", []))
    llm_targets = _dedupe([normalize_target_alias(t) for t in parsed.get("targets", [])])
    kb_drugs = search_drugs_by_query(canonical_query)
    disease_drugs = _disease_drugs(canonical_query, query_type)

    if query_type == "drug" and canonical_query.strip():
        drug_names = _dedupe([canonical_query.strip(), *drug_names, *kb_drugs, *disease_drugs])
    else:
        drug_names = _dedupe([*drug_names, *kb_drugs, *disease_drugs])

    targets = extract_targets_from_text(drug_names, llm_targets)
    normalized_query_target = normalize_target_alias(canonical_query)
    if query_type == "target" and canonical_query.strip():
        targets = _dedupe([normalized_query_target, *targets])
    elif normalized_query_target != canonical_query:
        targets = _dedupe([normalized_query_target, *targets])

    return {
        "intent": parsed.get("intent", "chat"),
        "drug_names": drug_names,
        "targets": targets,
        "search_query": parsed.get("search_query", canonical_query) or canonical_query,
    }


async def map_query_async(query: str, query_type: str = "") -> dict:
    cache_key = f"{MAPPING_VERSION}|{query_type}|{query}".strip()
    cached = cache_get("query_map", cache_key, ttl=30 * 24 * 3600)
    if cached is not None:
        return cached

    normalized_query = _normalize_query_text(query)
    tagged_query = f"[type={query_type}] {normalized_query}" if query_type else normalized_query
    content = await generate_text(
        max_tokens=500,
        system=ROUTER_SYSTEM_PROMPT,
        user=tagged_query,
    )
    try:
        parsed = json.loads(_strip_json_fence(content).strip())
    except json.JSONDecodeError:
        parsed = {"intent": "chat", "drug_names": [], "targets": [], "search_query": normalized_query}

    result = _merge_with_kb(normalized_query, query_type, parsed)
    cache_put("query_map", cache_key, result)
    return result


def map_query_sync(query: str, query_type: str = "") -> dict:
    cache_key = f"{MAPPING_VERSION}|{query_type}|{query}".strip()
    cached = cache_get("query_map", cache_key, ttl=30 * 24 * 3600)
    if cached is not None:
        return cached

    normalized_query = _normalize_query_text(query)
    tagged_query = f"[type={query_type}] {normalized_query}" if query_type else normalized_query
    content = generate_text_sync(
        max_tokens=500,
        system=ROUTER_SYSTEM_PROMPT,
        user=tagged_query,
    )
    try:
        parsed = json.loads(_strip_json_fence(content).strip())
    except json.JSONDecodeError:
        parsed = {"intent": "chat", "drug_names": [], "targets": [], "search_query": normalized_query}

    result = _merge_with_kb(normalized_query, query_type, parsed)
    cache_put("query_map", cache_key, result)
    return result
