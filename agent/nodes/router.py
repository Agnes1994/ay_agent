"""Router node - parses user intent and extracts drug names."""

import json

import anthropic

from agent.prompts.router import ROUTER_SYSTEM_PROMPT
from agent.state import AgentState
from config.settings import settings
from services.target_kb import extract_targets_from_text


async def run(state: AgentState) -> dict:
    """Parse the user query to determine intent and drug names."""
    query = state["query"]

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    response = await client.messages.create(
        model=settings.claude_model,
        max_tokens=500,
        system=ROUTER_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": query}],
    )

    content = response.content[0].text

    # Parse JSON
    if "```json" in content:
        content = content.split("```json")[1].split("```")[0]
    elif "```" in content:
        content = content.split("```")[1].split("```")[0]

    try:
        parsed = json.loads(content.strip())
    except json.JSONDecodeError:
        parsed = {"intent": "chat", "drug_names": [], "search_query": query}

    drug_names = parsed.get("drug_names", [])
    llm_targets = parsed.get("targets", [])
    targets = extract_targets_from_text(drug_names, llm_targets)

    return {
        "intent": parsed.get("intent", "chat"),
        "drug_names": drug_names,
        "targets": targets,
        "query": parsed.get("search_query", query),
    }
