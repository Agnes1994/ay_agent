"""GLP-1 Drug Intelligence Agent - Streamlit Main Page."""

import streamlit as st

st.set_page_config(
    page_title="GLP-1 Drug Intelligence Agent",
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
    st.markdown("## \U0001f48a GLP-1 Intelligence")
    st.caption("Drug Literature Mining + Competitive Analysis Agent")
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
st.markdown('<div class="main-header">GLP-1 Drug Intelligence Agent</div>', unsafe_allow_html=True)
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

prompt = st.chat_input("Ask a question about GLP-1 drugs...")

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                import anthropic
                from config.settings import settings

                client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
                resp = client.messages.create(
                    model=settings.claude_model,
                    max_tokens=2000,
                    system="You are a GLP-1 drug expert assistant. Answer questions about GLP-1 receptor agonists, their clinical data, competitive landscape, and market trends. Be concise and use structured formatting.",
                    messages=[{"role": m["role"], "content": m["content"]} for m in st.session_state.messages],
                )
                answer = resp.content[0].text
                st.markdown(answer)
                st.session_state.messages.append({"role": "assistant", "content": answer})
            except Exception as e:
                error_msg = f"Error: {str(e)}"
                st.error(error_msg)
                st.session_state.messages.append({"role": "assistant", "content": error_msg})
