"""Page 3: Knowledge Graph Visualization."""

import json
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from services.i18n import t

st.set_page_config(page_title="Knowledge Graph", page_icon="\U0001f9ec", layout="wide")

st.title(f"\U0001f9ec {t('kg_title')}")
st.caption(t("kg_caption"))

# Color scheme for node types
NODE_COLORS = {
    "Drug": "#1a73e8",
    "Target": "#ea4335",
    "Disease": "#fbbc04",
    "Company": "#34a853",
    "ClinicalTrial": "#9c27b0",
    "Patent": "#ff6d00",
    "Publication": "#00bcd4",
}

TYPE_LABELS = {
    "Drug": "type_drug",
    "Target": "type_target",
    "Disease": "type_disease",
    "Company": "type_company",
    "ClinicalTrial": "type_clinical_trial",
    "Patent": "type_patent",
    "Publication": "type_publication",
}


def _label_type(node_type: str) -> str:
    key = TYPE_LABELS.get(node_type)
    return t(key) if key else node_type


def build_graph_from_seed() -> dict:
    """Build graph data from seed files."""
    nodes = {}
    edges = []

    drugs_path = Path("data/seed/glp1_drugs.json")
    if drugs_path.exists():
        with open(drugs_path, "r", encoding="utf-8") as f:
            drugs = json.load(f)

        for drug in drugs:
            name = drug["generic_name"]
            nodes[name] = {"name": name, "type": "Drug", "size": 30}

            company = drug["company"]
            if company not in nodes:
                nodes[company] = {"name": company, "type": "Company", "size": 25}
            edges.append({"source": name, "target": company, "relation": "DEVELOPED_BY"})

            for target in drug.get("targets", []):
                if target not in nodes:
                    nodes[target] = {"name": target, "type": "Target", "size": 28}
                edges.append({"source": name, "target": target, "relation": "TARGETS"})

            for indication in drug.get("indications", []):
                if indication not in nodes:
                    nodes[indication] = {"name": indication, "type": "Disease", "size": 22}
                edges.append({"source": name, "target": indication, "relation": "TREATS"})

    targets_path = Path("data/seed/glp1_targets.json")
    if targets_path.exists():
        with open(targets_path, "r", encoding="utf-8") as f:
            targets = json.load(f)

        for target in targets:
            tname = target["name"]
            if tname not in nodes:
                nodes[tname] = {"name": tname, "type": "Target", "size": 28}

            for disease in target.get("associated_diseases", []):
                dname = disease["name"]
                if dname not in nodes:
                    nodes[dname] = {"name": dname, "type": "Disease", "size": 22}
                edges.append({"source": tname, "target": dname, "relation": "ASSOCIATED_WITH"})

    return {"nodes": list(nodes.values()), "edges": edges}


def build_graph_from_agent(agent_data: dict) -> dict:
    """Build graph data from agent extraction results."""
    nodes = {}
    edges = []

    # From extracted entities
    for entity in agent_data.get("entities", []):
        name = entity.get("name", "")
        etype = entity.get("type", "Unknown")
        if name and name not in nodes:
            size = {"Drug": 30, "Target": 28, "Company": 25, "Disease": 22}.get(etype, 20)
            nodes[name] = {"name": name, "type": etype, "size": size}

    # From extracted relations
    for rel in agent_data.get("relations", []):
        src = rel.get("source", "")
        tgt = rel.get("target", "")
        rtype = rel.get("relation_type", "RELATED")
        if src and tgt:
            if src not in nodes:
                nodes[src] = {"name": src, "type": "Drug", "size": 20}
            if tgt not in nodes:
                nodes[tgt] = {"name": tgt, "type": "Target", "size": 20}
            edges.append({"source": src, "target": tgt, "relation": rtype})

    # From drug_names and targets
    for drug in agent_data.get("drug_names", []):
        if drug not in nodes:
            nodes[drug] = {"name": drug, "type": "Drug", "size": 30}
        for target in agent_data.get("targets", []):
            if target not in nodes:
                nodes[target] = {"name": target, "type": "Target", "size": 28}
            edges.append({"source": drug, "target": target, "relation": "TARGETS"})

    # From clinical trials
    for trial in agent_data.get("clinical_trials", [])[:20]:
        nct = trial.get("nct_id", "")
        sponsor = trial.get("sponsor", "")
        if nct:
            nodes[nct] = {"name": nct, "type": "ClinicalTrial", "size": 18}
            if sponsor and sponsor not in nodes:
                nodes[sponsor] = {"name": sponsor, "type": "Company", "size": 25}
            if sponsor:
                edges.append({"source": nct, "target": sponsor, "relation": "SPONSORED_BY"})
            # Link trial to drugs
            for drug in agent_data.get("drug_names", []):
                if drug in nodes:
                    edges.append({"source": drug, "target": nct, "relation": "TESTED_IN"})

    return {"nodes": list(nodes.values()), "edges": edges}


def render_pyvis_graph(graph_data: dict, height: int = 600) -> str:
    """Render an interactive graph using pyvis-style HTML."""
    nodes = graph_data["nodes"]
    edges = graph_data["edges"]

    vis_nodes = []
    for node in nodes:
        color = NODE_COLORS.get(node["type"], "#999")
        vis_nodes.append({
            "id": node["name"],
            "label": node["name"],
            "color": color,
            "size": node.get("size", 20),
            "title": f"{node['type']}: {node['name']}",
            "font": {"size": 12},
        })

    vis_edges = []
    for edge in edges:
        vis_edges.append({
            "from": edge["source"],
            "to": edge["target"],
            "label": edge["relation"],
            "font": {"size": 8, "align": "middle"},
            "arrows": "to",
            "color": {"color": "#aaa", "opacity": 0.6},
        })

    html = f"""
    <html>
    <head>
        <script src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>
        <style>
            #graph {{ width: 100%; height: {height}px; border: 1px solid #e0e0e0; border-radius: 8px; }}
        </style>
    </head>
    <body>
        <div id="graph"></div>
        <script>
            var nodes = new vis.DataSet({json.dumps(vis_nodes)});
            var edges = new vis.DataSet({json.dumps(vis_edges)});
            var container = document.getElementById('graph');
            var data = {{ nodes: nodes, edges: edges }};
            var options = {{
                physics: {{
                    enabled: true,
                    barnesHut: {{ gravitationalConstant: -3000, centralGravity: 0.3, springLength: 150 }},
                    stabilization: {{ iterations: 200 }}
                }},
                interaction: {{ hover: true, tooltipDelay: 200, zoomView: true }},
                nodes: {{ shape: 'dot', borderWidth: 2 }},
                edges: {{ smooth: {{ type: 'continuous' }} }}
            }};
            var network = new vis.Network(container, data, options);
        </script>
    </body>
    </html>
    """
    return html


# --- Choose data source ---
agent_data = st.session_state.get("agent_data", {})
has_searched = bool(agent_data)

if has_searched:
    st.info(t("showing_kg_for", query=agent_data.get("query", "")))
    graph_data = build_graph_from_agent(agent_data)
    if not graph_data["nodes"]:
        st.warning(t("no_entities_for", query=agent_data.get("query", "")))
        graph_data = {"nodes": [], "edges": []}
else:
    graph_data = build_graph_from_seed()
    st.caption(t("seed_graph_caption"))

# Stats
col1, col2, col3 = st.columns(3)
node_types = {}
for n in graph_data["nodes"]:
    node_type = n["type"]
    node_types[node_type] = node_types.get(node_type, 0) + 1

with col1:
    st.metric(t("total_nodes"), len(graph_data["nodes"]))
with col2:
    st.metric(t("total_edges"), len(graph_data["edges"]))
with col3:
    st.metric(t("node_types"), len(node_types))

# Legend
st.markdown(f"### {t('node_types_header')}")
active_types = {k: v for k, v in NODE_COLORS.items() if node_types.get(k, 0) > 0}
if active_types:
    legend_cols = st.columns(len(active_types))
    for i, (label, color) in enumerate(active_types.items()):
        count = node_types.get(label, 0)
        with legend_cols[i]:
            st.markdown(f'<span style="color:{color}; font-size:1.2rem;">\u25cf</span> **{_label_type(label)}** ({count})', unsafe_allow_html=True)

# Render graph
if graph_data["nodes"]:
    st.markdown(f"### {t('interactive_graph')}")
    html = render_pyvis_graph(graph_data, height=650)
    components.html(html, height=670, scrolling=False)
else:
    st.warning(t("no_graph"))

# Node details
st.divider()
st.subheader(f"\U0001f50d {t('explore_entities')}")

all_label = t("all")
type_options = [all_label] + [_label_type(node_type) for node_type in active_types.keys()] if active_types else [all_label]
entity_type_filter = st.selectbox(t("filter_type"), type_options)
filtered_nodes = graph_data["nodes"]
if entity_type_filter != all_label:
    filtered_nodes = [n for n in graph_data["nodes"] if _label_type(n["type"]) == entity_type_filter]

for node in filtered_nodes:
    related_edges = [e for e in graph_data["edges"] if e["source"] == node["name"] or e["target"] == node["name"]]
    with st.expander(f"{_label_type(node['type'])}: **{node['name']}** ({t('connections_count', n=len(related_edges))})"):
        for edge in related_edges:
            if edge["source"] == node["name"]:
                st.markdown(f"  \u2192 {edge['relation']} \u2192 **{edge['target']}**")
            else:
                st.markdown(f"  \u2190 {edge['relation']} \u2190 **{edge['source']}**")

# Try Neo4j
st.divider()
st.subheader(f"\U0001f5c4\ufe0f {t('neo4j_title')}")

col_a, col_b = st.columns(2)
with col_a:
    if st.button(f"\U0001f504 {t('load_seed')}"):
        try:
            from services import knowledge_graph as kg
            kg.init_schema()
            kg.load_seed_data()
            st.success(t("seed_loaded"))
        except Exception as e:
            st.warning(t("neo4j_unavailable", e=e))
            st.info(t("seed_visualization_note"))

with col_b:
    if st.button(f"\U0001f4ca {t('show_neo4j_stats')}"):
        try:
            from services import knowledge_graph as kg
            stats = kg.get_graph_stats()
            st.json(stats)
        except Exception as e:
            st.warning(t("neo4j_unavailable", e=e))
