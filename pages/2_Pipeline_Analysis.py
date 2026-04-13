"""Page 2: Competitive Pipeline Analysis."""

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Pipeline Analysis", page_icon="\U0001f3ed", layout="wide")

st.title("\U0001f3ed GLP-1 Competitive Pipeline Analysis")


@st.cache_data
def load_seed_drugs():
    path = Path("data/seed/glp1_drugs.json")
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


drugs = load_seed_drugs()

if drugs:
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
    st.dataframe(df, width='stretch', hide_index=True)

    col1, col2 = st.columns(2)
    with col1:
        phase_counts = df["Phase"].value_counts()
        fig = go.Figure(go.Funnel(
            y=phase_counts.index.tolist(),
            x=phase_counts.values.tolist(),
            textinfo="value+percent initial",
        ))
        fig.update_layout(title="Pipeline by Development Phase", height=400)
        st.plotly_chart(fig, width='stretch')

    with col2:
        company_counts = df["Company"].value_counts()
        fig = px.pie(values=company_counts.values, names=company_counts.index, title="Distribution by Company", hole=0.4)
        fig.update_layout(height=400)
        st.plotly_chart(fig, width='stretch')

    # Target coverage
    st.subheader("\U0001f3af Target Coverage")
    target_data = []
    for d in drugs:
        for t in d.get("targets", []):
            target_data.append({"Drug": d["generic_name"], "Target": t, "Phase": d["phase"], "Company": d["company"]})
    if target_data:
        target_df = pd.DataFrame(target_data)
        fig = px.treemap(target_df, path=["Target", "Company", "Drug"], title="Target-Company-Drug Landscape", color="Target")
        fig.update_layout(height=500)
        st.plotly_chart(fig, width='stretch')

    # Radar
    st.subheader("\U0001f4c8 Drug Comparison")
    categories = ["HbA1c Reduction", "Weight Loss", "CV Benefit", "Oral Available", "Dosing Convenience", "Safety"]
    drug_scores = {
        "semaglutide": [9, 9, 8, 7, 8, 7],
        "tirzepatide": [10, 10, 7, 3, 8, 7],
        "liraglutide": [7, 6, 8, 3, 5, 8],
        "dulaglutide": [7, 5, 7, 3, 9, 8],
        "exenatide": [6, 4, 5, 3, 7, 7],
    }
    selected = st.multiselect("Select drugs", list(drug_scores.keys()), default=["semaglutide", "tirzepatide"])
    if selected:
        fig = go.Figure()
        cats_closed = categories + [categories[0]]
        for drug in selected:
            vals = drug_scores[drug] + [drug_scores[drug][0]]
            fig.add_trace(go.Scatterpolar(r=vals, theta=cats_closed, fill="toself", name=drug))
        fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 10])), title="Drug Profile Comparison", height=500)
        st.plotly_chart(fig, width='stretch')

# Live search
st.divider()
st.subheader("\U0001f50d Live Clinical Trial Search")
trial_query = st.text_input("Search ClinicalTrials.gov", value="GLP-1 receptor agonist")

if st.button("Search Trials", type="primary"):
    with st.spinner("Searching ClinicalTrials.gov..."):
        try:
            from tools import clinicaltrials
            from tools.async_helper import run_async
            trials = run_async(clinicaltrials.search_studies(trial_query))
            if trials:
                trial_df = pd.DataFrame([
                    {"NCT ID": t["nct_id"], "Title": t["title"][:80], "Phase": t["phase"], "Status": t["status"], "Sponsor": t["sponsor"], "Start": t["start_date"]}
                    for t in trials
                ])
                st.dataframe(trial_df, width='stretch', hide_index=True)
                st.info(f"Found {len(trials)} clinical trials")
            else:
                st.warning("No trials found.")
        except Exception as e:
            st.error(f"Search failed: {e}")
