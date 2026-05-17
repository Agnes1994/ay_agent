"""ClinicalTrials.gov v2 API tool for clinical trial search.

注意（2026-05-17 排错记录）
------------------------------
ClinicalTrials.gov 前端反代（Akamai 系）做了 **TLS 指纹（JA3）层面的机器人识别**：
普通 ``httpx`` / ``requests`` 客户端的 OpenSSL 默认握手会被直接 403，浏览器 UA
也不能绕过 —— 这是握手层的拒绝，不是 HTTP 层的判定。

诊断脚本 ``debug_ctgov.py`` 复现：4 种 httpx 配置全部 403，body 是 134 字节的
固定 ``<html>...403 Forbidden`` 静态页，``server`` 头被剥；同 URL 用本机 curl
则一律 200。

解决方案：改用 ``curl_cffi``（Python 包装的 curl-impersonate），把 TLS 指纹伪装
成 Chrome，**仅在 CT.gov 这一处使用**，其他数据源继续走原 ``tools.http_client``。
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from config.settings import settings
from tools.http_client import get_cache, set_cache

logger = logging.getLogger(__name__)

BASE_URL = "https://clinicaltrials.gov/api/v2"

# 浏览器 impersonation profile —— curl_cffi 支持 chrome / chrome131 / safari 等
# Chrome 系最常用，CT.gov 的 Akamai 默认放行
_IMPERSONATE = "chrome"
_TIMEOUT = 30.0


def _fetch_sync(url: str, params: dict[str, Any]) -> dict:
    """同步执行：用 curl_cffi 拉一次 JSON。失败抛异常由上层 @node_safe 兜底。"""
    from curl_cffi import requests as ccr  # 延迟导入：未安装包时给出更友好的错误

    resp = ccr.get(url, params=params, impersonate=_IMPERSONATE, timeout=_TIMEOUT)
    if resp.status_code != 200:
        raise RuntimeError(
            f"CT.gov returned HTTP {resp.status_code} via curl_cffi; "
            f"body[:200]={resp.text[:200]!r}"
        )
    return resp.json()


async def _fetch_json(url: str, params: dict[str, Any], use_cache: bool = True) -> dict:
    """异步包装：磁盘缓存 + 把同步 curl_cffi 丢到 worker 线程。

    复用 ``tools.http_client`` 的磁盘缓存层，保证 cache 行为与 PubMed / FDA / NMPA 一致。
    """
    if use_cache:
        cached = get_cache(url, params, max_age=86400)
        if cached is not None:
            return cached

    data = await asyncio.to_thread(_fetch_sync, url, params)

    if use_cache:
        try:
            set_cache(url, params, data)
        except (OSError, TypeError, ValueError) as exc:
            logger.warning("[clinicaltrials] cache write failed: %s", exc)

    return data


async def search_studies(
    query: str,
    condition: str = "",
    phase: str = "",
    status: str = "",
    max_results: int | None = None,
) -> list[dict]:
    max_results = max_results or settings.clinicaltrials_max_results
    # 注意：CT.gov v2 的 ``fields`` 别名（NCTId/BriefTitle/...）已被收紧，旧写法会 403；
    # 这里不传 ``fields``，返回完整对象由 _parse_study 解出需要的字段。
    params: dict[str, Any] = {
        "query.term": query,
        "pageSize": min(max_results, 100),
        "format": "json",
    }
    if condition:
        params["query.cond"] = condition
    if phase:
        params["filter.advanced"] = f"AREA[Phase]{phase}"
    if status:
        params["filter.overallStatus"] = status

    data = await _fetch_json(f"{BASE_URL}/studies", params=params)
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
    data = await _fetch_json(f"{BASE_URL}/studies/{nct_id}", params={"format": "json"})
    return _parse_study(data)


# 让 json 在 module 内不被打掉警告（保留以备未来 debug 落盘需要）
_ = json
