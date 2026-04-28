"""ReAct 风格的工具调用循环节点（跨 provider 用 prompt-based JSON action）。

工作流：
  1. 给 LLM 一个系统 prompt，说明可用工具与输出协议
  2. LLM 输出 {"thought": "...", "action": {"tool": "...", "args": {...}}}
     或 {"final": "...", "evidence": [...]}
  3. 解析 → 执行 tool → 把结果喂回下一轮
  4. 直到拿到 final，或触达熔断（max_steps / 重复调用 / token 上限）
"""

from __future__ import annotations

import hashlib
import json
import logging

from langchain_core.messages import AIMessage

from agent.nodes._base import node_safe
from agent.state import AgentState
from agent.tools_spec import TOOL_SPEC_TEXT, dispatch
from services.llm import generate_json

logger = logging.getLogger(__name__)

MAX_STEPS = 8
MAX_TOOL_RESULT_CHARS = 4000

SYSTEM_PROMPT = f"""You are a biomedical competitive intelligence agent.
You answer the user's question by calling tools to gather evidence, then giving a grounded final answer.

{TOOL_SPEC_TEXT}

## Output protocol (STRICT JSON, no code fences)

Each turn, output exactly ONE of:

A) Call a tool:
{{"thought": "why I need this", "action": {{"tool": "<tool_name>", "args": {{...}}}}}}

B) Final answer (only when you have enough evidence):
{{"final": "markdown answer with citations", "evidence": [{{"source": "trial|pubmed|patent|fda|nmpa", "id": "..."}}]}}

## Rules
- You have at most {MAX_STEPS} tool calls. Plan accordingly.
- Do NOT call the same tool with the same args twice.
- Prefer specific queries over broad ones.
- In the final answer, cite IDs inline like [PMID:12345] or [NCT01234567]; every non-trivial claim needs at least one citation.
- If the available data is insufficient, say so honestly in the final answer rather than fabricating.
"""


def _truncate(value, limit: int = MAX_TOOL_RESULT_CHARS) -> str:
    """把 tool 返回值序列化成 string 喂回 LLM，避免上下文爆炸。"""
    try:
        text = json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        text = str(value)
    if len(text) > limit:
        return text[:limit] + f"\n... (truncated, total {len(text)} chars)"
    return text


def _call_signature(name: str, args: dict) -> str:
    raw = f"{name}|{json.dumps(args or {}, sort_keys=True, default=str)}"
    return hashlib.md5(raw.encode()).hexdigest()


@node_safe("agent_loop", defaults={"analysis": {}, "report_markdown": ""})
async def run(state: AgentState) -> dict:
    """跑 ReAct 循环；最终把 final answer 写入 report_markdown 与 messages。"""
    query = state.get("query", "")
    if not query:
        return {"report_markdown": "请输入有效的查询。"}

    transcript: list[str] = [f"User question: {query}"]
    seen_calls: set[str] = set()
    collected: dict[str, list] = {
        "pubmed_results": [],
        "clinical_trials": [],
        "patent_results": [],
        "fda_approvals": [],
        "nmpa_approvals": [],
    }

    final_text = ""
    final_evidence: list[dict] = []
    stop_reason = "max_steps"

    for step in range(1, MAX_STEPS + 1):
        user_prompt = "\n\n".join(transcript) + "\n\nWhat is your next action? Respond with JSON only."
        parsed = await generate_json(
            system=SYSTEM_PROMPT,
            user=user_prompt,
            max_tokens=1500,
        )

        if not isinstance(parsed, dict):
            transcript.append(f"[step {step}] LLM 未输出可解析 JSON，提前收尾。")
            stop_reason = "invalid_json"
            break

        # final answer
        if "final" in parsed and parsed.get("final"):
            final_text = str(parsed["final"])
            ev = parsed.get("evidence", [])
            if isinstance(ev, list):
                final_evidence = [e for e in ev if isinstance(e, dict)]
            stop_reason = "final"
            break

        action = parsed.get("action") or {}
        tool_name = action.get("tool", "")
        tool_args = action.get("args") or {}
        if not tool_name:
            transcript.append(f"[step {step}] LLM 既没给 final 也没给 action，提前收尾。")
            stop_reason = "no_action"
            break

        sig = _call_signature(tool_name, tool_args)
        if sig in seen_calls:
            transcript.append(f"[step {step}] 拒绝重复调用 {tool_name}({tool_args})。请换思路或给 final。")
            continue
        seen_calls.add(sig)

        thought = parsed.get("thought", "")
        logger.info("[agent_loop] step %d: %s args=%s thought=%s", step, tool_name, tool_args, thought)

        try:
            result = await dispatch(tool_name, tool_args)
        except Exception as exc:  # noqa: BLE001 - 工具失败不应终止循环，喂回 LLM 让它自行调整
            transcript.append(f"[step {step}] tool={tool_name} ERROR: {exc}")
            continue

        # 把结果累积到 state，便于后续节点 / 前端展示
        if tool_name == "search_pubmed" and isinstance(result, list):
            collected["pubmed_results"].extend(result)
        elif tool_name == "search_clinical_trials" and isinstance(result, list):
            collected["clinical_trials"].extend(result)
        elif tool_name == "search_patents" and isinstance(result, list):
            collected["patent_results"].extend(result)
        elif tool_name == "get_fda_approvals" and isinstance(result, list):
            collected["fda_approvals"].extend(result)
        elif tool_name == "get_nmpa_approvals" and isinstance(result, list):
            collected["nmpa_approvals"].extend(result)

        transcript.append(
            f"[step {step}] tool={tool_name} args={json.dumps(tool_args, ensure_ascii=False, default=str)}"
            f"\nresult: {_truncate(result)}"
        )

    if not final_text:
        final_text = (
            f"（已达到 stop_reason={stop_reason}，未收敛到最终答案。已收集到 "
            f"{len(collected['pubmed_results'])} 篇文献 / {len(collected['clinical_trials'])} 项试验 / "
            f"{len(collected['patent_results'])} 条专利。）"
        )

    return {
        "report_markdown": final_text,
        "analysis": {"summary": final_text, "evidence": final_evidence, "stop_reason": stop_reason},
        "pubmed_results": collected["pubmed_results"],
        "clinical_trials": collected["clinical_trials"],
        "patent_results": collected["patent_results"],
        "fda_approvals": collected["fda_approvals"],
        "nmpa_approvals": collected["nmpa_approvals"],
        "messages": [AIMessage(content=final_text)],
    }
