"""Reporter node - generates final report and chart configurations."""

from langchain_core.messages import AIMessage

from agent.nodes._base import node_safe
from agent.state import AgentState
from services.report_builder import (
    generate_chart_configs,
    generate_report_payload,
    render_report_markdown,
)


def _error_banner(errors: list[str]) -> str:
    """把节点错误汇总成报告头部 banner，避免 silently 出空报告。"""
    if not errors:
        return ""
    lines = ["> ⚠️ **本次运行存在数据源失败**，以下结论仅基于成功部分："]
    for err in errors[:8]:
        lines.append(f"> - {err}")
    if len(errors) > 8:
        lines.append(f"> - …(+{len(errors) - 8} 条)")
    return "\n".join(lines) + "\n\n"


@node_safe("reporter", defaults={"report_markdown": "", "report_payload": {}, "report_charts": []})
async def run(state: AgentState) -> dict:
    """生成最终报告和图表配置，并把回复写入 messages 以便多轮会话引用。"""
    payload = await generate_report_payload(state)
    body = render_report_markdown(payload, language="zh")
    banner = _error_banner(state.get("errors", []))
    report = banner + body

    charts = generate_chart_configs(state)

    return {
        "report_markdown": report,
        "report_payload": payload,
        "report_charts": charts,
        "messages": [AIMessage(content=report)],
    }
