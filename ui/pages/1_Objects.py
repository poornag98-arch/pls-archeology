"""Object list — searchable, filterable, click to navigate to detail."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

import streamlit as st
import pandas as pd

st.set_page_config(page_title="Objects — pls-archeology", layout="wide")

if "inventory" not in st.session_state:
    st.warning("No analysis results yet. Run analysis from the **Home** page.")
    st.stop()

inv = st.session_state["inventory"]
sc  = st.session_state.get("scorecard")
run = st.session_state.get("analysis_run")

st.title("Objects")
st.caption(f"Source: `{st.session_state.get('last_dir', '?')}`")

# ── Build dataframe ───────────────────────────────────────────────────────────

rows = []
for obj in inv.objects:
    label = f"{obj.parent_package}.{obj.name}" if obj.parent_package else obj.name
    ms  = sc.scores.get(label) if sc else None
    ana = run.results.get(label) if run else None
    rows.append({
        "Label":       label,
        "Name":        obj.name,
        "Type":        obj.object_type.value,
        "Parent pkg":  obj.parent_package or "",
        "Complexity":  (ms.complexity.value.upper() if ms else "—"),
        "Score":       (ms.raw_score if ms else 0),
        "Risk flags":  (len(ana.migration_risk_flags) if ana else 0),
        "Tables":      len(obj.table_refs),
        "Calls":       len(obj.call_edges),
        "Oracle flags": len(obj.oracle_flags),
    })

df = pd.DataFrame(rows)

# ── Filters ───────────────────────────────────────────────────────────────────

col1, col2, col3 = st.columns([3, 2, 2])
with col1:
    search = st.text_input("🔍 Search by name", placeholder="type to filter…")
with col2:
    type_opts = sorted(df["Type"].unique().tolist())
    sel_types = st.multiselect("Object type", options=type_opts)
with col3:
    sel_cx = st.multiselect("Complexity", options=["LOW", "MEDIUM", "HIGH"])

filtered = df.copy()
if search:
    filtered = filtered[filtered["Name"].str.contains(search, case=False, na=False)]
if sel_types:
    filtered = filtered[filtered["Type"].isin(sel_types)]
if sel_cx:
    filtered = filtered[filtered["Complexity"].isin(sel_cx)]

st.caption(f"{len(filtered)} of {len(df)} objects shown")

# ── Table ─────────────────────────────────────────────────────────────────────

display = filtered.drop(columns=["Label"]).reset_index(drop=True)

event = st.dataframe(
    display,
    use_container_width=True,
    on_select="rerun",
    selection_mode="single-row",
    column_config={
        "Score": st.column_config.NumberColumn(format="%d"),
        "Complexity": st.column_config.TextColumn(width="small"),
    },
)

# ── Row selection → navigate ──────────────────────────────────────────────────

if event and event.selection and event.selection.rows:
    idx   = event.selection.rows[0]
    label = filtered.iloc[idx]["Label"]
    st.session_state["selected_object"] = label

    st.info(f"Selected: **{label}**")
    if st.button("Open detail →", type="primary"):
        st.switch_page("pages/2_Detail.py")
