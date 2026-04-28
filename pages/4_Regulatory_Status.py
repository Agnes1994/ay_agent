"""Page 4: Regulatory Status (FDA & NMPA)."""

import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from services.i18n import t

st.set_page_config(page_title="Regulatory Status", page_icon="\U0001f4cb", layout="wide")

st.title(f"\U0001f4cb {t('reg_title')}")
st.caption(t("reg_caption"))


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


# --- Determine data source ---
agent_data = st.session_state.get("agent_data", {})
has_searched = bool(agent_data)

if has_searched:
    st.info(t("showing_results_for", query=agent_data.get("query", "")))
    nmpa_data = agent_data.get("nmpa_approvals", [])
    fda_data = agent_data.get("fda_approvals", [])
else:
    nmpa_data = load_nmpa_data()
    fda_data = []
    drug_data = load_drug_data()
    # Build FDA-like data from seed
    for d in drug_data:
        if d.get("status") == "approved":
            fda_data.append({
                "drug_name": d["generic_name"],
                "brand_names": ", ".join(d.get("brand_names", [])),
                "sponsor": d["company"],
                "approval_date": d.get("first_approval_date", ""),
                "route": ", ".join(d.get("route", [])),
                "indications": ", ".join(d.get("indications", [])),
            })

st.subheader(f"\U0001f1e8\U0001f1f3 {t('nmpa_title')}")
if nmpa_data:
    nmpa_display = []
    for n in nmpa_data:
        nmpa_display.append({
            t("col_drug"): n.get("drug_name", ""),
            t("col_brand"): n.get("brand_name", ""),
            t("col_generic_en"): n.get("generic_name_en", n.get("generic_name", "")),
            t("col_company"): n.get("company", ""),
            t("col_approval_date"): n.get("approval_date", ""),
            t("col_indication"): n.get("indication", ""),
            t("col_status"): n.get("status", ""),
        })
    st.dataframe(pd.DataFrame(nmpa_display), width='stretch', hide_index=True)
else:
    st.info(t("no_nmpa"))

st.subheader(f"\U0001f1fa\U0001f1f8 {t('fda_title')}")
if fda_data:
    fda_display = []
    for f_ in fda_data:
        fda_display.append({
            t("col_drug"): f_.get("drug_name", f_.get("generic_name", "")),
            t("col_brand"): f_.get("brand_names", f_.get("brand_name", "")),
            t("col_sponsor"): f_.get("sponsor", f_.get("company", "")),
            t("col_approval_date"): f_.get("approval_date", f_.get("first_approval_date", "")),
            t("col_indications"): f_.get("indications", ""),
        })
    st.dataframe(pd.DataFrame(fda_display), width='stretch', hide_index=True)
else:
    st.info(t("no_fda"))

# Live FDA search
st.divider()
global_q = st.session_state.get("global_query", "")
fda_drug = st.text_input(t("search_fda"), value=global_q if global_q else "")
if st.button(t("search_fda_button"), type="primary"):
    with st.spinner(t("querying_fda")):
        try:
            from tools import fda
            from tools.async_helper import run_async
            results = run_async(fda.search_approvals(fda_drug))
            if results:
                st.dataframe(pd.DataFrame(results), width='stretch', hide_index=True)
            else:
                st.info(t("no_fda_results"))
        except Exception as e:
            st.error(t("fda_search_error", e=e))

# Timeline
st.divider()
st.subheader(f"\U0001f4c5 {t('approval_timeline')}")

timeline_data = []
for f_ in fda_data:
    date = f_.get("approval_date", f_.get("first_approval_date", ""))
    name = f_.get("drug_name", f_.get("generic_name", ""))
    if date and name:
        timeline_data.append({t("col_drug"): name, "Date": date, "Market": t("market_fda_us")})
for n in nmpa_data:
    if n.get("approval_date"):
        timeline_data.append({t("col_drug"): n.get("generic_name_en", n.get("drug_name", "")), "Date": n["approval_date"], "Market": t("market_nmpa_cn")})

if timeline_data:
    tl_df = pd.DataFrame(timeline_data).sort_values("Date")
    fig = go.Figure()
    colors = {t("market_fda_us"): "#1a73e8", t("market_nmpa_cn"): "#ea4335"}
    for market in [t("market_fda_us"), t("market_nmpa_cn")]:
        market_data = tl_df[tl_df["Market"] == market]
        if not market_data.empty:
            fig.add_trace(go.Scatter(x=market_data["Date"], y=market_data[t("col_drug")], mode="markers+text", name=market, marker=dict(size=12, color=colors.get(market)), text=market_data[t("col_drug")], textposition="top center"))
    fig.update_layout(title=t("approval_timeline_chart"), xaxis_title=t("approval_date"), height=500, showlegend=True)
    st.plotly_chart(fig, width='stretch')
elif has_searched:
    st.info(t("no_timeline"))
