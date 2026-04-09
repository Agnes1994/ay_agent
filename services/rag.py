"""Hybrid RAG pipeline: Vector (ChromaDB) + Knowledge Graph (Neo4j) retrieval."""

import anthropic

from config.settings import settings
from services import vectorstore
from services import knowledge_graph as kg
from services import target_kb

RAG_SYSTEM_PROMPT = """You are a biomedical research assistant specializing in drug development and competitive intelligence, with deep expertise in the GLP-1 receptor agonist landscape.

Answer the user's question based on the provided context from literature and knowledge graph data. Follow these rules:
1. Be accurate and cite your sources (include PMID, NCT ID, or patent numbers when available)
2. If the context doesn't contain enough information, say so clearly
3. Use structured formatting (bullet points, tables) for clarity
4. Provide both English terminology and Chinese translations for key terms
5. Distinguish between established facts and emerging/preliminary evidence"""


async def query(
    question: str,
    use_vector: bool = True,
    use_graph: bool = True,
    n_vector_results: int = 5,
) -> dict:
    """
    Hybrid RAG query combining vector search and knowledge graph.

    Returns:
        {"answer": str, "sources": list, "graph_context": dict}
    """
    context_parts = []
    sources = []
    graph_context = {}

    # 1. Vector retrieval from ChromaDB
    if use_vector:
        try:
            vector_results = vectorstore.query(question, n_results=n_vector_results)
            if vector_results and vector_results.get("documents") and vector_results["documents"][0]:
                context_parts.append("## Retrieved Literature\n")
                for i, (doc, meta) in enumerate(zip(
                    vector_results["documents"][0],
                    vector_results["metadatas"][0],
                )):
                    pmid = meta.get("pmid", "")
                    title = meta.get("title", "")
                    source_ref = f"[PMID:{pmid}]" if pmid else f"[Source {i+1}]"
                    context_parts.append(f"### {source_ref} {title}\n{doc}\n")
                    sources.append({"type": "literature", "pmid": pmid, "title": title})
        except Exception:
            pass

    # 2. Knowledge Graph retrieval
    if use_graph:
        try:
            # Extract key drug/target names from the question for graph lookup
            graph_data = _graph_search(question)
            if graph_data:
                context_parts.append("## Knowledge Graph Context\n")
                context_parts.append(graph_data["text"])
                graph_context = graph_data.get("data", {})
                sources.extend(graph_data.get("sources", []))
        except Exception:
            pass

    # 3. Generate answer with Claude
    context = "\n".join(context_parts) if context_parts else "No relevant context found in the knowledge base."

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    response = await client.messages.create(
        model=settings.claude_model,
        max_tokens=3000,
        system=RAG_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"## Context\n{context}\n\n## Question\n{question}",
            }
        ],
    )

    answer = response.content[0].text

    return {
        "answer": answer,
        "sources": sources,
        "graph_context": graph_context,
    }


def _graph_search(question: str) -> dict | None:
    """Search the knowledge graph for entities mentioned in the question."""
    # Known GLP-1 drugs for matching (seed list; optional for other targets)
    known_drugs = [
        "semaglutide", "tirzepatide", "liraglutide", "dulaglutide",
        "exenatide", "orforglipron", "retatrutide", "survodutide",
        "cagrilintide", "pemvidutide", "danuglipron", "mazdutide", "ecnoglutide",
    ]

    question_lower = question.lower()
    text_parts = []
    sources = []
    all_data = {"nodes": [], "edges": []}

    # Search for drug mentions
    for drug in known_drugs:
        if drug in question_lower:
            try:
                network = kg.get_drug_network(drug)
                if network["nodes"]:
                    text_parts.append(f"### Drug: {drug}")
                    for edge in network["edges"]:
                        text_parts.append(f"- {drug} --[{edge['relation']}]--> {edge['target']}")
                    all_data["nodes"].extend(network["nodes"])
                    all_data["edges"].extend(network["edges"])
                    sources.append({"type": "knowledge_graph", "entity": drug})
            except Exception:
                pass

    # Search for target mentions using local Target KB (no hardcoded list).
    try:
        targets = target_kb.extract_targets_from_text(question)
    except Exception:
        targets = []

    for target in targets:
        try:
            cypher = """
            MATCH (t:Target)
            WHERE toLower(t.name) = toLower($q) OR toLower(coalesce(t.gene_symbol, '')) = toLower($q)
            MATCH (t)-[r]-(n)
            RETURN t.name as target, type(r) as rel, labels(n)[0] as label, properties(n) as props
            LIMIT 80
            """
            results = kg.run_cypher(cypher, {"q": target})
            if results:
                text_parts.append(f"### Target: {target}")
                for rec in results[:40]:
                    node_name = (
                        rec["props"].get("name")
                        or rec["props"].get("nct_id")
                        or rec["props"].get("pmid")
                        or rec["props"].get("patent_id")
                        or "unknown"
                    )
                    text_parts.append(f"- {target} --[{rec['rel']}]--> {node_name} ({rec['label']})")
                sources.append({"type": "knowledge_graph", "entity": target})
        except Exception:
            pass

    if not text_parts:
        # Fallback: try general graph stats
        try:
            stats = kg.get_graph_stats()
            if sum(stats.values()) > 0:
                text_parts.append("### Knowledge Graph Overview")
                for label, count in stats.items():
                    if count > 0:
                        text_parts.append(f"- {label}: {count}")
        except Exception:
            return None

    if not text_parts:
        return None

    return {
        "text": "\n".join(text_parts),
        "data": all_data,
        "sources": sources,
    }


async def index_pubmed_articles(articles: list[dict]) -> int:
    """Index PubMed articles into ChromaDB for RAG retrieval."""
    documents = []
    metadatas = []
    ids = []

    for article in articles:
        if not article.get("abstract"):
            continue
        text = f"{article['title']}\n\n{article['abstract']}"
        documents.append(text)
        metadatas.append({
            "pmid": article.get("pmid", ""),
            "title": article.get("title", ""),
            "journal": article.get("journal", ""),
            "date": article.get("date", ""),
        })
        ids.append(f"pmid_{article['pmid']}")

    if documents:
        vectorstore.add_documents(documents, metadatas, ids)

    return len(documents)
