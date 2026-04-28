"""Page 2: Competitive Pipeline Analysis."""

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from services.i18n import t
from services.query_mapper import map_query_sync

st.set_page_config(page_title="Pipeline Analysis", page_icon="\U0001f3ed", layout="wide")

st.title(f"\U0001f3ed {t('pipeline_title')}")


@st.cache_data
def load_seed_drugs():
    path = Path("data/seed/glp1_drugs.json")
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def _render_seed_overview(drugs: list[dict]) -> None:
    ui_lang = st.session_state.get("ui_lang", "zh")
    st.subheader(f"\U0001f4ca {t('pipeline_seed_overview')}")
    st.caption(t("seed_source"))
    df = pd.DataFrame([
        {
            t("col_drug"): d["generic_name"],
            t("col_company"): d["company"],
            t("col_mechanism"): d["mechanism"],
            t("col_targets"): ", ".join(d.get("targets", [])),
            t("col_route"): ", ".join(d.get("route", [])),
            t("col_phase"): d["phase"],
            t("col_status"): d["status"],
        }
        for d in drugs
    ])
    st.dataframe(df, width="stretch", hide_index=True)

    col1, col2 = st.columns(2)
    with col1:
        phase_counts = df[t("col_phase")].value_counts()
        fig = go.Figure(go.Funnel(
            y=phase_counts.index.tolist(),
            x=phase_counts.values.tolist(),
            textinfo="value+percent initial",
        ))
        fig.update_layout(title=t("pipeline_phase_chart"), height=400)
        st.plotly_chart(fig, width="stretch")

    with col2:
        company_counts = df[t("col_company")].value_counts()
        fig = px.pie(values=company_counts.values, names=company_counts.index, title=t("pipeline_company_chart"), hole=0.4)
        fig.update_layout(height=400)
        st.plotly_chart(fig, width="stretch")

    st.subheader(f"\U0001f3af {t('target_coverage')}")
    target_data = []
    for d in drugs:
        for target_name in d.get("targets", []):
            target_data.append({
                t("col_drug"): d["generic_name"],
                t("col_targets"): target_name,
                t("col_phase"): d["phase"],
                t("col_company"): d["company"],
            })
    if target_data:
        target_df = pd.DataFrame(target_data)
        fig = px.treemap(
            target_df,
            path=[t("col_targets"), t("col_company"), t("col_drug")],
            title=t("target_company_drug"),
            color=t("col_targets"),
        )
        fig.update_layout(height=500)
        st.plotly_chart(fig, width="stretch")

    st.subheader(f"\U0001f4c8 {t('drug_comparison')}")
    categories = {
        "zh": ["HbA1c 降幅", "减重效果", "心血管获益", "口服可及性", "给药便利性", "安全性"],
        "en": ["HbA1c Reduction", "Weight Loss", "CV Benefit", "Oral Availability", "Dosing Convenience", "Safety"],
    }[ui_lang]
    drug_scores = {
        "semaglutide": [9, 9, 8, 7, 8, 7],
        "tirzepatide": [10, 10, 7, 3, 8, 7],
        "liraglutide": [7, 6, 8, 3, 5, 8],
        "dulaglutide": [7, 5, 7, 3, 9, 8],
        "exenatide": [6, 4, 5, 3, 7, 7],
    }
    selected = st.multiselect(t("select_drugs"), list(drug_scores.keys()), default=["semaglutide", "tirzepatide"])
    if selected:
        fig = go.Figure()
        cats_closed = categories + [categories[0]]
        for drug in selected:
            vals = drug_scores[drug] + [drug_scores[drug][0]]
            fig.add_trace(go.Scatterpolar(r=vals, theta=cats_closed, fill="toself", name=drug))
        fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 10])), title=t("drug_profile_comparison"), height=500)
        st.plotly_chart(fig, width="stretch")


agent_data = st.session_state.get("agent_data", {})
has_searched = bool(agent_data)
current_query = agent_data.get("query", st.session_state.get("global_query", ""))

if has_searched:
    st.info(t("showing_results_for", query=current_query))

st.divider()
st.subheader(f"\U0001f50d {t('clinical_trial_search')}")
st.caption(t("ctgov_source"))

global_q = st.session_state.get("global_query", "")
trial_query = st.text_input(t("search_ctgov"), value=global_q if global_q else "")
query_type = st.session_state.get("query_type", "")

mapping = {"drug_names": [], "targets": [], "search_query": trial_query}
if trial_query.strip():
    try:
        mapping = map_query_sync(trial_query, query_type=query_type)
    except Exception as e:
        st.warning(t("query_mapping_unavailable", e=e))

mapped_drugs = mapping.get("drug_names", [])
mapped_targets = mapping.get("targets", [])
if trial_query.strip() and (mapped_drugs or mapped_targets):
    info_parts = []
    if mapped_drugs:
        info_parts.append(t("mapped_drugs", value=", ".join(f"`{d}`" for d in mapped_drugs)))
    if mapped_targets:
        info_parts.append(t("mapped_targets", value=", ".join(f"`{t}`" for t in mapped_targets)))
    st.info(t("mapped_query", query=trial_query, details=" | ".join(info_parts)))

trials = agent_data.get("clinical_trials", []) if has_searched else []

if st.button(t("search_trials"), type="primary"):
    with st.spinner(t("searching_trials")):
        try:
            from tools import clinicaltrials
            from tools.async_helper import run_async

            search_terms = mapped_drugs or ([mapping.get("search_query", trial_query)] if trial_query.strip() else [])
            seen_nct = set()
            trials = []
            for term in search_terms:
                for t in run_async(clinicaltrials.search_studies(term)):
                    if t["nct_id"] not in seen_nct:
                        seen_nct.add(t["nct_id"])
                        trials.append(t)

            if not trials and mapped_targets:
                target_query = " OR ".join(mapped_targets)
                for t in run_async(clinicaltrials.search_studies(target_query)):
                    if t["nct_id"] not in seen_nct:
                        seen_nct.add(t["nct_id"])
                        trials.append(t)
        except Exception as e:
            st.error(t("search_failed", e=e))
            trials = []

if trials:
    trial_df = pd.DataFrame([
        {
            t("col_nct_id"): trial["nct_id"],
            t("col_title"): trial["title"][:80],
            t("col_phase"): trial["phase"],
            t("col_status"): trial["status"],
            t("col_sponsor"): trial["sponsor"],
            t("col_start"): trial["start_date"],
        }
        for trial in trials
    ])
    st.dataframe(trial_df, width="stretch", hide_index=True)
    info_msg = t("found_trials", n=len(trials))
    if mapped_drugs or mapped_targets:
        mapped_summary = []
        if mapped_drugs:
            mapped_summary.append(", ".join(mapped_drugs))
        if mapped_targets:
            mapped_summary.append(", ".join(mapped_targets))
        info_msg += " " + t("mapped_via", value=" | ".join(mapped_summary))
    st.info(info_msg)

    col1, col2 = st.columns(2)
    with col1:
        phase_counts = trial_df[t("col_phase")].value_counts()
        fig = go.Figure(go.Funnel(
            y=phase_counts.index.tolist(),
            x=phase_counts.values.tolist(),
            textinfo="value+percent initial",
        ))
        fig.update_layout(title=t("trials_by_phase"), height=400)
        st.plotly_chart(fig, width="stretch")
    with col2:
        sponsor_counts = trial_df[t("col_sponsor")].value_counts().head(10)
        fig = go.Figure(go.Bar(x=sponsor_counts.values, y=sponsor_counts.index, orientation="h", marker_color="#1a73e8"))
        fig.update_layout(title=t("top_sponsors"), height=400, yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig, width="stretch")
elif has_searched:
    st.info(t("no_trials_for", query=current_query))
else:
    st.caption(t("pipeline_hint"))

with st.expander(t("show_seed_reference"), expanded=False):
    drugs = load_seed_drugs()
    if drugs:
        _render_seed_overview(drugs)
    else:
        st.info(t("no_seed_data"))
