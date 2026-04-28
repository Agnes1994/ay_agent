"""Reporter node - generates final report and chart configurations."""

from langchain_core.messages import AIMessage

from agent.state import AgentState
from services.report_builder import (
    generate_chart_configs,
    generate_report_payload,
    render_report_markdown,
)


async def run(state: AgentState) -> dict:
    """生成最终报告和图表配置，并把回复写入 messages 以便多轮会话引用。"""
    payload = await generate_report_payload(state)
    report = render_report_markdown(payload, language="zh")

    charts = generate_chart_configs(state)

    return {
        "report_markdown": report,
        "report_payload": payload,
        "report_charts": charts,
        "messages": [AIMessage(content=report)],
    }
