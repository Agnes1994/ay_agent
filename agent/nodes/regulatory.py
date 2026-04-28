"""Regulatory status node - checks FDA and NMPA approvals."""

from agent.nodes._base import node_safe
from agent.state import AgentState
from services.cache import get as cache_get, put as cache_put
from tools import fda, nmpa


@node_safe("regulatory", defaults={"fda_approvals": [], "nmpa_approvals": []})
async def run(state: AgentState) -> dict:
    """同时查询 FDA 与 NMPA 批准状态。单个药物失败不会拖垮整批。"""
    drug_names = list(state.get("drug_names", []))
    targets = state.get("targets", [])

    if not drug_names and targets:
        from services.target_kb import get_drugs_for_target
        seen: set[str] = set()
        for tgt in targets:
            for d in get_drugs_for_target(tgt):
                if d not in seen:
                    seen.add(d)
                    drug_names.append(d)

    cache_key = f"regulatory|{'|'.join(sorted(drug_names + targets))}"
    cached = None if state.get("force_refresh") else cache_get("regulatory", cache_key)
    if cached is not None:
        return cached

    all_fda: list[dict] = []
    all_nmpa: list[dict] = []
    sub_errors: list[str] = []

    for drug in drug_names:
        try:
            all_fda.extend(await fda.search_approvals(drug))
        except Exception as exc:  # noqa: BLE001 - 单药失败不阻断整批
            sub_errors.append(f"[regulatory.fda] {drug}: {exc}")

        try:
            all_nmpa.extend(await nmpa.search(drug))
        except Exception as exc:  # noqa: BLE001
            sub_errors.append(f"[regulatory.nmpa] {drug}: {exc}")

    result: dict = {"fda_approvals": all_fda, "nmpa_approvals": all_nmpa}
    if sub_errors:
        result["errors"] = sub_errors

    # 缓存的是成功部分，errors 不入盘
    cache_put("regulatory", cache_key, {"fda_approvals": all_fda, "nmpa_approvals": all_nmpa})
    return result
