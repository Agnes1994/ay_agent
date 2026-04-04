"""Page 4: Regulatory Status (FDA & NMPA)."""

import asyncio
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Regulatory Status", page_icon="\U0001f4cb", layout="wide")

st.title("\U0001f4cb Regulatory Approval Status")
st.caption("FDA & NMPA approval tracking for GLP-1 receptor agonists")


@st.cache_data
def load_nmpa_data():
    path = Path("data/seed/glp1_nmpa.json")
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


@st.cache_data
def load_drug_data():
    path = Path("data/seed/glp1_drugs.json")
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


# NMPA Data
nmpa_data = load_nmpa_data()
drug_data = load_drug_data()

# China (NMPA) Section
st.subheader("\U0001f1e8\U0001f1f3 NMPA Approvals (China)")

if nmpa_data:
    nmpa_df = pd.DataFrame([
        {
            "Drug (CN)": n.get("drug_name", ""),
            "Brand": n.get("brand_name", ""),
            "Generic (EN)": n.get("generic_name_en", ""),
            "Company": n.get("company", ""),
            "Approval Date": n.get("approval_date", ""),
            "Indication": n.get("indication", ""),
            "Status": n.get("status", ""),
        }
        for n in nmpa_data
    ])
    st.dataframe(nmpa_df, use_container_width=True, hide_index=True)

# US (FDA) Section
st.subheader("\U0001f1fa\U0001f1f8 FDA Approvals (US)")

approved_drugs = [d for d in drug_data if d.get("status") == "approved"]
if approved_drugs:
    fda_df = pd.DataFrame([
        {
            "Drug": d["generic_name"],
            "Brand Names": ", ".join(d.get("brand_names", [])),
            "Company": d["company"],
            "First Approval": d.get("first_approval_date", ""),
            "Route": ", ".join(d.get("route", [])),
            "Indications": ", ".join(d.get("indications", [])),
        }
        for d in approved_drugs
    ])
    st.dataframe(fda_df, use_container_width=True, hide_index=True)

# Live FDA search
st.divider()
fda_drug = st.text_input("Search FDA approvals", value="semaglutide")
if st.button("Search FDA", type="primary"):
    with st.spinner("Querying openFDA..."):
        try:
            from tools import fda

            results = asyncio.run(fda.search_approvals(fda_drug))
            if results:
                result_df = pd.DataFrame(results)
                st.dataframe(result_df, use_container_width=True, hide_index=True)
            else:
                st.info("No FDA results found.")
        except Exception as e:
            st.error(f"FDA search error: {e}")

# Timeline comparison
st.divider()
st.subheader("\U0001f4c5 Approval Timeline")

timeline_data = []
for d in approved_drugs:
    if d.get("first_approval_date"):
        timeline_data.append({
            "Drug": d["generic_name"],
            "Date": d["first_approval_date"],
            "Market": "FDA (US)",
        })
for n in nmpa_data:
    if n.get("approval_date"):
        timeline_data.append({
            "Drug": n.get("generic_name_en", n.get("drug_name", "")),
            "Date": n["approval_date"],
            "Market": "NMPA (China)",
        })

if timeline_data:
    tl_df = pd.DataFrame(timeline_data).sort_values("Date")

    fig = go.Figure()
    colors = {"FDA (US)": "#1a73e8", "NMPA (China)": "#ea4335"}
    for market in ["FDA (US)", "NMPA (China)"]:
        market_data = tl_df[tl_df["Market"] == market]
        fig.add_trace(go.Scatter(
            x=market_data["Date"],
            y=market_data["Drug"],
            mode="markers+text",
            name=market,
            marker=dict(size=12, color=colors.get(market)),
            text=market_data["Drug"],
            textposition="top center",
        ))

    fig.update_layout(
        title="GLP-1 Drug Approval Timeline: US vs China",
        xaxis_title="Approval Date",
        yaxis_title="Drug",
        height=500,
        showlegend=True,
    )
    st.plotly_chart(fig, use_container_width=True)
