"""Page 1: Literature Search + RAG Q&A."""

import asyncio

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
            from services import rag as rag_service

            articles = asyncio.run(pubmed.search_and_fetch(search_query, max_results))

            if articles:
                # Index for RAG
                asyncio.run(rag_service.index_pubmed_articles(articles))
                st.session_state["literature_results"] = articles
                st.success(f"Found {len(articles)} articles, indexed for RAG")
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
        with st.spinner("Searching knowledge base..."):
            try:
                from services import rag

                result = asyncio.run(rag.query(rag_question))

                st.markdown("### Answer")
                st.markdown(result.get("answer", "No answer generated."))

                # Sources
                sources = result.get("sources", [])
                if sources:
                    st.markdown("### Sources")
                    for src in sources:
                        if src.get("type") == "literature":
                            st.markdown(f"- \U0001f4d6 PMID: {src.get('pmid', '')} - {src.get('title', '')}")
                        elif src.get("type") == "knowledge_graph":
                            st.markdown(f"- \U0001f310 Knowledge Graph: {src.get('entity', '')}")

            except Exception as e:
                st.error(f"RAG query failed: {e}")
