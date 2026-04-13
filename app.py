"""Drug Intelligence Agent - Streamlit Main Page."""

import streamlit as st

st.set_page_config(
    page_title="Drug Intelligence Agent",
    page_icon="\U0001f48a",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        background: linear-gradient(90deg, #1a73e8, #34a853);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        color: #5f6368;
        font-size: 1.1rem;
        margin-bottom: 2rem;
    }
</style>
""", unsafe_allow_html=True)

# Sidebar
with st.sidebar:
    st.markdown("## \U0001f48a Drug Intelligence")
    st.caption("AI-powered literature mining & competitive analysis")
    st.divider()

    st.markdown("### \u26a1 Quick Actions")
    quick_actions = {
        "\U0001f4da Literature Search": "1_Literature_Search",
        "\U0001f3ed Pipeline Analysis": "2_Pipeline_Analysis",
        "\U0001f9ec Knowledge Graph": "3_Knowledge_Graph",
        "\U0001f4cb Regulatory Status": "4_Regulatory_Status",
        "\U0001f4ca Full Report": "5_Full_Report",
    }
    for label, page in quick_actions.items():
        st.page_link(f"pages/{page}.py", label=label)

    st.divider()
    st.markdown("### \U0001f9e0 Tech Stack")
    st.caption("Claude AI + LangGraph + Neo4j + ChromaDB")

# Main content
st.markdown('<div class="main-header">Drug Intelligence Agent</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">AI-powered biomedical literature mining & competitive analysis</div>', unsafe_allow_html=True)

# Metrics
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("\U0001f48a Drugs Tracked", "14+")
col2.metric("\U0001f3af Targets", "4")
col3.metric("\U0001f4c4 Data Sources", "5")
col4.metric("\U0001f310 Markets", "US + CN")
col5.metric("\U0001f916 AI Engine", "Claude")

st.divider()

# Chat interface
if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("Ask a question about drugs (e.g. GLP-1 agonists, SGLT2 inhibitors...)")

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Agent running..."):
            try:
                from agent.graph import run_agent
                from tools.async_helper import run_async

                result = run_async(run_agent(prompt))

                # Display report if available, otherwise analysis summary
                answer = result.get("report_markdown", "")
                if not answer:
                    analysis = result.get("analysis", {})
                    answer = analysis.get("summary", "No results generated.")

                st.markdown(answer)
                st.session_state.messages.append({"role": "assistant", "content": answer})

                # Show metadata in expander
                targets = result.get("targets", [])
                drug_names = result.get("drug_names", [])
                intent = result.get("intent", "")
                errors = result.get("errors", [])
                if targets or drug_names or errors:
                    with st.expander("Agent details"):
                        if intent:
                            st.write(f"**Intent:** {intent}")
                        if drug_names:
                            st.write(f"**Drugs:** {', '.join(drug_names)}")
                        if targets:
                            st.write(f"**Targets:** {', '.join(targets)}")
                        if errors:
                            for e in errors:
                                st.warning(e)
            except Exception as e:
                error_msg = f"Error: {str(e)}"
                st.error(error_msg)
                st.session_state.messages.append({"role": "assistant", "content": error_msg})
