"""NMPA data tool - uses seed data."""

import json
from pathlib import Path

_SEED_PATH = Path("data/seed/glp1_nmpa.json")
_cache: list[dict] | None = None


def _load_seed() -> list[dict]:
    global _cache
    if _cache is not None:
        return _cache
    if _SEED_PATH.exists():
        with open(_SEED_PATH, "r", encoding="utf-8") as f:
            _cache = json.load(f)
    else:
        _cache = []
    return _cache


async def search(drug_name: str) -> list[dict]:
    data = _load_seed()
    drug_lower = drug_name.lower()
    return [
        item for item in data
        if drug_lower in item.get("drug_name", "").lower()
        or drug_lower in item.get("generic_name_en", "").lower()
        or drug_lower in item.get("brand_name", "").lower()
        or drug_lower in item.get("company", "").lower()
    ]


async def get_all() -> list[dict]:
    return _load_seed()
