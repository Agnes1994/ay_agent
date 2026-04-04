"""Reporter node - generates final report and chart configurations."""

from agent.state import AgentState
from services.report_builder import generate_full_report, generate_chart_configs


async def run(state: AgentState) -> dict:
    """Generate the final report and chart configurations."""
    # Generate Markdown report
    report = await generate_full_report(state)

    # Generate chart configurations
    charts = generate_chart_configs(state)

    return {
        "report_markdown": report,
        "report_charts": charts,
    }
