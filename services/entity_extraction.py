"""Entity and relationship extraction from biomedical text using Claude."""

import json

import anthropic

from config.settings import settings

EXTRACTION_PROMPT = """You are a biomedical entity extraction system. From the given text, extract entities and relationships relevant to drug discovery and competitive analysis.

## Entity Types
- Drug: drug names (generic or brand)
- Target: molecular targets (receptors, enzymes, genes)
- Disease: diseases, conditions, indications
- Company: pharmaceutical companies
- ClinicalTrial: clinical trial identifiers (NCT numbers)

## Relationship Types
- TARGETS: Drug -> Target
- TREATS: Drug -> Disease
- DEVELOPED_BY: Drug -> Company
- TESTED_IN: Drug -> ClinicalTrial
- ASSOCIATED_WITH: Target -> Disease

## Output Format
Return a JSON object with exactly this structure:
{
  "entities": [
    {"name": "entity name", "type": "Drug|Target|Disease|Company|ClinicalTrial", "properties": {}}
  ],
  "relations": [
    {"source": "source entity name", "target": "target entity name", "relation_type": "RELATION_TYPE", "properties": {}}
  ]
}

Only extract entities and relationships that are explicitly stated or strongly implied in the text. Be precise with entity names - use standard scientific nomenclature."""


async def extract_entities(text: str, context: str = "") -> dict:
    """
    Extract biomedical entities and relationships from text.

    Args:
        text: The text to extract from (e.g., abstract, trial description)
        context: Optional context about what kind of text this is

    Returns:
        {"entities": [...], "relations": [...]}
    """
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    user_message = f"Extract entities and relationships from the following biomedical text."
    if context:
        user_message += f"\nContext: {context}"
    user_message += f"\n\nText:\n{text}"

    response = await client.messages.create(
        model=settings.claude_model,
        max_tokens=2000,
        system=EXTRACTION_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    # Parse the response
    content = response.content[0].text

    # Extract JSON from response (handle markdown code blocks)
    if "```json" in content:
        content = content.split("```json")[1].split("```")[0]
    elif "```" in content:
        content = content.split("```")[1].split("```")[0]

    try:
        result = json.loads(content.strip())
    except json.JSONDecodeError:
        result = {"entities": [], "relations": []}

    return result


async def extract_from_pubmed_results(articles: list[dict]) -> dict:
    """Extract entities from a batch of PubMed articles."""
    all_entities = []
    all_relations = []
    seen_entities = set()

    for article in articles[:10]:  # Limit to avoid excessive API calls
        text = f"Title: {article.get('title', '')}\nAbstract: {article.get('abstract', '')}"
        if not article.get("abstract"):
            continue

        result = await extract_entities(text, context="PubMed article abstract")

        for entity in result.get("entities", []):
            key = (entity["name"].lower(), entity["type"])
            if key not in seen_entities:
                seen_entities.add(key)
                all_entities.append(entity)

        all_relations.extend(result.get("relations", []))

    return {"entities": all_entities, "relations": all_relations}


async def extract_from_clinical_trials(trials: list[dict]) -> dict:
    """Extract entities from clinical trial data."""
    all_entities = []
    all_relations = []
    seen_entities = set()

    for trial in trials[:15]:
        text = f"Title: {trial.get('title', '')}\nSponsor: {trial.get('sponsor', '')}\nPhase: {trial.get('phase', '')}\nConditions: {', '.join(trial.get('conditions', []))}\nSummary: {trial.get('summary', '')}"

        result = await extract_entities(text, context="ClinicalTrials.gov study record")

        for entity in result.get("entities", []):
            key = (entity["name"].lower(), entity["type"])
            if key not in seen_entities:
                seen_entities.add(key)
                all_entities.append(entity)

        # Also add the trial itself as an entity
        if trial.get("nct_id"):
            trial_entity = {
                "name": trial["nct_id"],
                "type": "ClinicalTrial",
                "properties": {
                    "title": trial.get("title", ""),
                    "phase": trial.get("phase", ""),
                    "status": trial.get("status", ""),
                },
            }
            key = (trial["nct_id"].lower(), "ClinicalTrial")
            if key not in seen_entities:
                seen_entities.add(key)
                all_entities.append(trial_entity)

        all_relations.extend(result.get("relations", []))

    return {"entities": all_entities, "relations": all_relations}
