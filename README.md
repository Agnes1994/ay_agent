# GLP-1 Agent Demo

AI-powered biomedical literature mining & competitive analysis platform for GLP-1 receptor agonists.

基于 AI Agent 的 GLP-1 药物文献挖掘与竞品分析平台。

## Features

- **Literature Mining** — PubMed search + RAG-based Q&A with citation
- **Competitive Pipeline** — ClinicalTrials.gov integration, phase distribution, company landscape
- **Knowledge Graph** — Neo4j biomedical knowledge graph (Drug → Target → Disease)
- **Patent Analysis** — IP landscape, expiry timeline
- **Regulatory Tracking** — FDA + NMPA approval status comparison
- **Full Report Generation** — One-click comprehensive competitive intelligence report

## Architecture

```
User Query → [Router] → [Data Sources] → [KG Builder] → [Analyst] → [Reporter] → Report
                           ├─ PubMed
                           ├─ ClinicalTrials.gov
                           ├─ FDA (openFDA)
                           ├─ NMPA (seed data)
                           └─ Patents
```

## Tech Stack

| Component | Technology |
|-----------|-----------|
| LLM | Claude API (Anthropic) |
| Agent Framework | LangGraph (StateGraph) |
| Vector DB | ChromaDB |
| Knowledge Graph | Neo4j |
| Frontend | Streamlit |
| Visualization | Plotly + vis.js |

## Quick Start

```bash
# 1. Create virtual environment (Python 3.11/3.12 recommended)
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/Mac
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY

# 4. (Optional) Start Neo4j
# Download from https://neo4j.com/download/
# Or use Docker: docker run -p 7687:7687 -e NEO4J_AUTH=neo4j/password neo4j:community

# 5. Run
streamlit run app.py
```

## Project Structure

```
├── app.py                  # Streamlit entry point
├── pages/                  # Streamlit multi-page app
│   ├── 1_Literature_Search.py
│   ├── 2_Pipeline_Analysis.py
│   ├── 3_Knowledge_Graph.py
│   ├── 4_Regulatory_Status.py
│   └── 5_Full_Report.py
├── agent/                  # LangGraph Agent core
│   ├── state.py            # AgentState definition
│   ├── graph.py            # StateGraph construction
│   ├── nodes/              # Processing nodes
│   └── prompts/            # System prompts
├── tools/                  # Data source integrations
│   ├── pubmed.py
│   ├── clinicaltrials.py
│   ├── fda.py
│   ├── nmpa.py
│   └── patents.py
├── services/               # Business logic
│   ├── rag.py              # Hybrid RAG (vector + graph)
│   ├── knowledge_graph.py  # Neo4j operations
│   ├── entity_extraction.py
│   └── vectorstore.py      # ChromaDB wrapper
└── data/seed/              # Pre-curated GLP-1 data
```

## Key Design Decisions

1. **Hybrid RAG** — Combines ChromaDB vector search with Neo4j graph traversal for richer context retrieval
2. **Seed Data Strategy** — Pre-curated GLP-1 data ensures demo stability even without API keys
3. **LangGraph StateGraph** — Explicit state management with conditional routing and parallel node execution
4. **Entity Extraction** — Claude structured output for NER from literature/trials → knowledge graph

## License

MIT
