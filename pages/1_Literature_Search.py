"""Page 1: Literature Search + RAG Q&A."""

import streamlit as st

from services.i18n import t

st.set_page_config(page_title="Literature Search", page_icon="\U0001f4da", layout="wide")

st.title(f"\U0001f4da {t('literature_title')}")
st.caption(t("literature_caption"))

# Search section
col1, col2 = st.columns([3, 1])
with col1:
    global_q = st.session_state.get("global_query", "")
    search_query = st.text_input(
        t("search_query"),
        value=global_q if global_q else "",
        placeholder=t("search_query_placeholder"),
    )
with col2:
    max_results = st.number_input(t("max_results"), min_value=5, max_value=50, value=10)

if st.button(f"\U0001f50d {t('search_pubmed')}", type="primary"):
    with st.spinner(t("searching_pubmed")):
        try:
            from tools import pubmed
            from tools.async_helper import run_async

            articles = run_async(pubmed.search_and_fetch(search_query, max_results))

            if articles:
                st.session_state["literature_results"] = articles
                st.success(t("found_articles", n=len(articles)))
            else:
                st.warning(t("no_articles"))
        except Exception as e:
            st.error(t("search_failed", e=e))

# Display results: prefer page-local search, then agent data
articles = st.session_state.get("literature_results", [])
agent_data = st.session_state.get("agent_data", {})
if not articles and agent_data.get("pubmed_results"):
    articles = agent_data["pubmed_results"]
    st.info(t("showing_global_results", n=len(articles), query=agent_data.get("query", "")))
elif not articles and agent_data:
    st.info(t("no_literature_for", query=agent_data.get("query", "")))
if articles:
    st.subheader(f"\U0001f4c4 {t('results_count', n=len(articles))}")

    for i, article in enumerate(articles):
        with st.expander(f"**{article.get('title', 'Untitled')}**", expanded=(i < 3)):
            col_a, col_b = st.columns([3, 1])
            with col_a:
                st.markdown(f"**{t('journal')}**: {article.get('journal', 'N/A')}")
                st.markdown(f"**{t('date')}**: {article.get('date', 'N/A')}")
                st.markdown(f"**{t('authors')}**: {', '.join(article.get('authors', []))}")
            with col_b:
                pmid = article.get("pmid", "")
                st.markdown(f"**PMID**: [{pmid}]({article.get('url', '')})")

            if article.get("abstract"):
                st.markdown("---")
                st.markdown(article["abstract"][:800] + ("..." if len(article.get("abstract", "")) > 800 else ""))

            if article.get("mesh_terms"):
                st.markdown(f"**{t('mesh_terms')}**: " + ", ".join(article["mesh_terms"][:5]))

st.divider()

# RAG Q&A section
st.subheader(f"\U0001f916 {t('rag_qa_title')}")
st.caption(t("literature_caption"))

rag_question = st.text_input(
    t("ask_question"),
    placeholder=t("ask_question_placeholder"),
)

if st.button(f"\U0001f4ac {t('ask_button')}", type="primary"):
    if not rag_question:
        st.warning(t("enter_question"))
    else:
        with st.spinner(t("querying_ai")):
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
                from services.llm import generate_text_sync

                context = ""
                try:
                    results = vectorstore.query(rag_question, n_results=5)
                    if results and results.get("documents") and results["documents"][0]:
                        for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
                            context += f"\n[PMID:{meta.get('pmid','')}] {doc[:500]}\n"
                except Exception:
                    pass

                answer = generate_text_sync(
                    max_tokens=2000,
                    system="You are a biomedical research assistant. Answer based on the provided literature context. Cite PMIDs when possible.",
                    user=f"Context:\n{context}\n\nQuestion: {rag_question}",
                )

                st.markdown(f"### {t('answer')}")
                st.markdown(answer)

            except Exception as e:
                st.error(t("rag_failed", e=e))
