"""Page 2: Competitive Pipeline Analysis."""

import asyncio
import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Pipeline Analysis", page_icon="\U0001f3ed", layout="wide")

st.title("\U0001f3ed GLP-1 Competitive Pipeline Analysis")

# Load seed data for immediate display
@st.cache_data
def load_seed_drugs():
    path = Path("data/seed/glp1_drugs.json")
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

drugs = load_seed_drugs()

if drugs:
    # Pipeline overview table
    st.subheader("\U0001f4ca Pipeline Overview")

    df = pd.DataFrame([
        {
            "Drug": d["generic_name"],
            "Company": d["company"],
            "Mechanism": d["mechanism"],
            "Targets": ", ".join(d.get("targets", [])),
            "Route": ", ".join(d.get("route", [])),
            "Phase": d["phase"],
            "Status": d["status"],
        }
        for d in drugs
    ])

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Drug": st.column_config.TextColumn("Drug", width="medium"),
            "Phase": st.column_config.TextColumn("Phase", width="small"),
        },
    )

    # Charts
    col1, col2 = st.columns(2)

    with col1:
        # Phase distribution
        phase_counts = df["Phase"].value_counts()
        fig = go.Figure(go.Funnel(
            y=phase_counts.index.tolist(),
            x=phase_counts.values.tolist(),
            textinfo="value+percent initial",
            marker=dict(color=["#1a73e8", "#34a853", "#fbbc04", "#ea4335", "#9c27b0"]),
        ))
        fig.update_layout(title="Pipeline by Development Phase", height=400)
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        # Company distribution
        company_counts = df["Company"].value_counts()
        fig = px.pie(
            values=company_counts.values,
            names=company_counts.index,
            title="Pipeline Distribution by Company",
            hole=0.4,
        )
        fig.update_layout(height=400)
        st.plotly_chart(fig, use_container_width=True)

    # Target coverage
    st.subheader("\U0001f3af Target Coverage Analysis")
    target_data = []
    for d in drugs:
        for t in d.get("targets", []):
            target_data.append({"Drug": d["generic_name"], "Target": t, "Phase": d["phase"], "Company": d["company"]})

    if target_data:
        target_df = pd.DataFrame(target_data)
        fig = px.treemap(
            target_df,
            path=["Target", "Company", "Drug"],
            title="Target-Company-Drug Landscape",
            color="Target",
            color_discrete_map={"GLP-1R": "#1a73e8", "GIPR": "#34a853", "GCGR": "#fbbc04", "Amylin receptor": "#ea4335"},
        )
        fig.update_layout(height=500)
        st.plotly_chart(fig, use_container_width=True)

    # Drug comparison radar
    st.subheader("\U0001f4c8 Drug Comparison")
    categories = ["HbA1c Reduction", "Weight Loss", "CV Benefit", "Oral Available", "Dosing Convenience", "Safety"]
    drug_scores = {
        "semaglutide": [9, 9, 8, 7, 8, 7],
        "tirzepatide": [10, 10, 7, 3, 8, 7],
        "liraglutide": [7, 6, 8, 3, 5, 8],
        "dulaglutide": [7, 5, 7, 3, 9, 8],
        "exenatide": [6, 4, 5, 3, 7, 7],
    }

    selected = st.multiselect("Select drugs to compare", list(drug_scores.keys()), default=["semaglutide", "tirzepatide"])

    if selected:
        fig = go.Figure()
        cats_closed = categories + [categories[0]]
        for drug in selected:
            values = drug_scores[drug] + [drug_scores[drug][0]]
            fig.add_trace(go.Scatterpolar(r=values, theta=cats_closed, fill="toself", name=drug))
        fig.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 10])),
            title="Drug Profile Comparison",
            height=500,
        )
        st.plotly_chart(fig, use_container_width=True)

# Live search
st.divider()
st.subheader("\U0001f50d Live Clinical Trial Search")
trial_query = st.text_input("Search ClinicalTrials.gov", value="GLP-1 receptor agonist")

if st.button("Search Trials", type="primary"):
    with st.spinner("Searching ClinicalTrials.gov..."):
        try:
            from tools import clinicaltrials

            trials = asyncio.run(clinicaltrials.search_studies(trial_query))
            if trials:
                trial_df = pd.DataFrame([
                    {
                        "NCT ID": t["nct_id"],
                        "Title": t["title"][:80],
                        "Phase": t["phase"],
                        "Status": t["status"],
                        "Sponsor": t["sponsor"],
                        "Start": t["start_date"],
                    }
                    for t in trials
                ])
                st.dataframe(trial_df, use_container_width=True, hide_index=True)
                st.info(f"Found {len(trials)} clinical trials")
            else:
                st.warning("No trials found.")
        except Exception as e:
            st.error(f"Search failed: {e}")
