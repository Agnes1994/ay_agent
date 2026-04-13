"""Page 1: Literature Search + RAG Q&A."""

import streamlit as st

st.set_page_config(page_title="Literature Search", page_icon="\U0001f4da", layout="wide")

st.title("\U0001f4da Literature Search & RAG Q&A")
st.caption("Search PubMed and ask questions with AI-powered retrieval-augmented generation")

# Search section
col1, col2 = st.columns([3, 1])
with col1:
    search_query = st.text_input(
        "Search query",
        value="GLP-1 receptor agonist clinical trial",
        placeholder="Enter drug name, mechanism, or research topic...",
    )
with col2:
    max_results = st.number_input("Max results", min_value=5, max_value=50, value=10)

if st.button("\U0001f50d Search PubMed", type="primary"):
    with st.spinner("Searching PubMed..."):
        try:
            from tools import pubmed
            from tools.async_helper import run_async

            articles = run_async(pubmed.search_and_fetch(search_query, max_results))

            if articles:
                st.session_state["literature_results"] = articles
                st.success(f"Found {len(articles)} articles")
            else:
                st.warning("No articles found. Try a different query.")
        except Exception as e:
            st.error(f"Search failed: {e}")

# Display results
articles = st.session_state.get("literature_results", [])
if articles:
    st.subheader(f"\U0001f4c4 Results ({len(articles)} articles)")

    for i, article in enumerate(articles):
        with st.expander(f"**{article.get('title', 'Untitled')}**", expanded=(i < 3)):
            col_a, col_b = st.columns([3, 1])
            with col_a:
                st.markdown(f"**Journal**: {article.get('journal', 'N/A')}")
                st.markdown(f"**Date**: {article.get('date', 'N/A')}")
                st.markdown(f"**Authors**: {', '.join(article.get('authors', []))}")
            with col_b:
                pmid = article.get("pmid", "")
                st.markdown(f"**PMID**: [{pmid}]({article.get('url', '')})")

            if article.get("abstract"):
                st.markdown("---")
                st.markdown(article["abstract"][:800] + ("..." if len(article.get("abstract", "")) > 800 else ""))

            if article.get("mesh_terms"):
                st.markdown("**MeSH Terms**: " + ", ".join(article["mesh_terms"][:5]))

st.divider()

# RAG Q&A section
st.subheader("\U0001f916 RAG Q&A")
st.caption("Ask questions based on indexed literature + knowledge graph")

rag_question = st.text_input(
    "Ask a question",
    placeholder="e.g., What are the cardiovascular benefits of semaglutide?",
)

if st.button("\U0001f4ac Ask", type="primary"):
    if not rag_question:
        st.warning("Please enter a question.")
    else:
        with st.spinner("Querying AI..."):
            try:
                # Index current articles first
                from services import vectorstore
                lit = st.session_state.get("literature_results", [])
                if lit:
                    docs, metas, ids = [], [], []
                    for a in lit:
                        if a.get("abstract"):
                            docs.append(f"{a['title']}\n\n{a['abstract']}")
                            metas.append({"pmid": a.get("pmid", ""), "title": a.get("title", "")})
                            ids.append(f"pmid_{a['pmid']}")
                    if docs:
                        vectorstore.add_documents(docs, metas, ids)

                # Simple RAG: retrieve + answer
                import anthropic
                from config.settings import settings

                context = ""
                try:
                    results = vectorstore.query(rag_question, n_results=5)
                    if results and results.get("documents") and results["documents"][0]:
                        for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
                            context += f"\n[PMID:{meta.get('pmid','')}] {doc[:500]}\n"
                except Exception:
                    pass

                client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
                resp = client.messages.create(
                    model=settings.claude_model,
                    max_tokens=2000,
                    system="You are a biomedical research assistant. Answer based on the provided literature context. Cite PMIDs when possible.",
                    messages=[{"role": "user", "content": f"Context:\n{context}\n\nQuestion: {rag_question}"}],
                )

                st.markdown("### Answer")
                st.markdown(resp.content[0].text)

            except Exception as e:
                st.error(f"RAG query failed: {e}")
