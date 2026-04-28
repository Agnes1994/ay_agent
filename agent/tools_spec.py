"""Agent loop 可调用工具的 schema 与 dispatch。

为了跨 LLM provider 通用，这里采用 prompt-based ReAct 协议（不依赖 native tool_use），
LLM 输出 JSON action，agent_loop 节点解析后调度到这里。
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from services import target_kb
from tools import clinicaltrials, fda, nmpa, patents, pubmed

logger = logging.getLogger(__name__)


async def _t_search_pubmed(query: str, max_results: int = 10) -> list[dict]:
    articles = await pubmed.search_and_fetch(query)
    return articles[: max(1, int(max_results))]


async def _t_search_clinical_trials(query: str) -> list[dict]:
    return await clinicaltrials.search_studies(query=query)


async def _t_search_patents(query: str) -> list[dict]:
    return await patents.search(query)


async def _t_get_fda_approvals(drug: str) -> list[dict]:
    return await fda.search_approvals(drug)


async def _t_get_nmpa_approvals(drug: str) -> list[dict]:
    return await nmpa.search(drug)


def _t_lookup_target_kb(target: str) -> list[str]:
    return target_kb.get_drugs_for_target(target)


# 工具注册表：name → (handler, is_async)
TOOLS: dict[str, tuple[Callable[..., Any], bool]] = {
    "search_pubmed": (_t_search_pubmed, True),
    "search_clinical_trials": (_t_search_clinical_trials, True),
    "search_patents": (_t_search_patents, True),
    "get_fda_approvals": (_t_get_fda_approvals, True),
    "get_nmpa_approvals": (_t_get_nmpa_approvals, True),
    "lookup_target_kb": (_t_lookup_target_kb, False),
}


# 给 LLM 看的 tool 说明，写进 system prompt
TOOL_SPEC_TEXT = """\
Available tools (call by emitting JSON action):

- search_pubmed(query: str, max_results: int = 10)
    Search PubMed; returns articles with PMID, title, journal, date.
- search_clinical_trials(query: str)
    Search ClinicalTrials.gov; returns studies with NCT ID, phase, status, sponsor.
- search_patents(query: str)
    Search patents; returns patent_id, title, assignee, expiry_estimate.
- get_fda_approvals(drug: str)
    Look up FDA approvals for a drug name.
- get_nmpa_approvals(drug: str)
    Look up NMPA (China) approvals for a drug name.
- lookup_target_kb(target: str)
    Local target knowledge base lookup; returns canonical drug names for a target.
"""


async def dispatch(name: str, args: dict) -> Any:
    """根据 LLM 给出的 tool name + args 执行对应 handler。

    返回值会被序列化进 LLM 下一步上下文，因此应避免过大对象。
    """
    if name not in TOOLS:
        raise ValueError(f"unknown tool: {name}")
    handler, is_async = TOOLS[name]
    safe_args = args or {}
    if is_async:
        return await handler(**safe_args)
    return handler(**safe_args)
