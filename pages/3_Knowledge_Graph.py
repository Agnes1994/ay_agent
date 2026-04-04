"""Page 3: Knowledge Graph Visualization."""

import json
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="Knowledge Graph", page_icon="\U0001f9ec", layout="wide")

st.title("\U0001f9ec Biomedical Knowledge Graph")
st.caption("Interactive visualization of drug-target-disease relationships")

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


def build_graph_from_seed() -> dict:
    """Build graph data from seed files."""
    nodes = {}
    edges = []

    # Load drugs
    drugs_path = Path("data/seed/glp1_drugs.json")
    if drugs_path.exists():
        with open(drugs_path, "r", encoding="utf-8") as f:
            drugs = json.load(f)

        for drug in drugs:
            name = drug["generic_name"]
            nodes[name] = {"name": name, "type": "Drug", "size": 30}

            # Company
            company = drug["company"]
            if company not in nodes:
                nodes[company] = {"name": company, "type": "Company", "size": 25}
            edges.append({"source": name, "target": company, "relation": "DEVELOPED_BY"})

            # Targets
            for target in drug.get("targets", []):
                if target not in nodes:
                    nodes[target] = {"name": target, "type": "Target", "size": 28}
                edges.append({"source": name, "target": target, "relation": "TARGETS"})

            # Indications
            for indication in drug.get("indications", []):
                if indication not in nodes:
                    nodes[indication] = {"name": indication, "type": "Disease", "size": 22}
                edges.append({"source": name, "target": indication, "relation": "TREATS"})

    # Load targets with disease associations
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


def render_pyvis_graph(graph_data: dict, height: int = 600) -> str:
    """Render an interactive graph using pyvis-style HTML."""
    nodes = graph_data["nodes"]
    edges = graph_data["edges"]

    # Build vis.js compatible data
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


# Build and display graph
graph_data = build_graph_from_seed()

# Stats
col1, col2, col3 = st.columns(3)
node_types = {}
for n in graph_data["nodes"]:
    t = n["type"]
    node_types[t] = node_types.get(t, 0) + 1

with col1:
    st.metric("Total Nodes", len(graph_data["nodes"]))
with col2:
    st.metric("Total Edges", len(graph_data["edges"]))
with col3:
    st.metric("Node Types", len(node_types))

# Legend
st.markdown("### Node Types")
legend_cols = st.columns(len(NODE_COLORS))
for i, (label, color) in enumerate(NODE_COLORS.items()):
    count = node_types.get(label, 0)
    with legend_cols[i]:
        st.markdown(f'<span style="color:{color}; font-size:1.2rem;">\u25cf</span> **{label}** ({count})', unsafe_allow_html=True)

# Render graph
st.markdown("### Interactive Graph")
html = render_pyvis_graph(graph_data, height=650)
components.html(html, height=670, scrolling=False)

# Node details
st.divider()
st.subheader("\U0001f50d Explore Entities")

entity_type_filter = st.selectbox("Filter by type", ["All"] + list(NODE_COLORS.keys()))
filtered_nodes = graph_data["nodes"]
if entity_type_filter != "All":
    filtered_nodes = [n for n in graph_data["nodes"] if n["type"] == entity_type_filter]

for node in filtered_nodes:
    related_edges = [e for e in graph_data["edges"] if e["source"] == node["name"] or e["target"] == node["name"]]
    with st.expander(f"{node['type']}: **{node['name']}** ({len(related_edges)} connections)"):
        for edge in related_edges:
            if edge["source"] == node["name"]:
                st.markdown(f"  \u2192 {edge['relation']} \u2192 **{edge['target']}**")
            else:
                st.markdown(f"  \u2190 {edge['relation']} \u2190 **{edge['source']}**")

# Try Neo4j
st.divider()
st.subheader("\U0001f5c4\ufe0f Neo4j Knowledge Graph")

col_a, col_b = st.columns(2)
with col_a:
    if st.button("\U0001f504 Load Seed Data into Neo4j"):
        try:
            from services import knowledge_graph as kg
            kg.init_schema()
            kg.load_seed_data()
            st.success("Seed data loaded into Neo4j!")
        except Exception as e:
            st.warning(f"Neo4j not available: {e}")
            st.info("The visualization above uses local seed data and works without Neo4j.")

with col_b:
    if st.button("\U0001f4ca Show Neo4j Stats"):
        try:
            from services import knowledge_graph as kg
            stats = kg.get_graph_stats()
            st.json(stats)
        except Exception as e:
            st.warning(f"Neo4j not available: {e}")
