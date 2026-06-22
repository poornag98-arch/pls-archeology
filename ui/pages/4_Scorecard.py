"""Migration complexity scorecard — static analysis, no LLM."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

import streamlit as st
import pandas as pd

st.set_page_config(page_title="Scorecard — pls-archeology", layout="wide")

if "scorecard" not in st.session_state:
    st.warning("No scorecard available. Run analysis from the **Home** page.")
    st.stop()

sc  = st.session_state["scorecard"]
r   = sc.rollup

st.title("Migration Complexity Scorecard")
st.caption("Derived from static source analysis only — no LLM involved.")

# ── Rollup metrics ────────────────────────────────────────────────────────────

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total objects scored", r.total_scored)
c2.metric("🟢 Low complexity",
          f"{r.by_complexity.get('low', 0)}  ({r.by_complexity_pct.get('low', 0):.0f}%)")
c3.metric("🟡 Medium complexity",
          f"{r.by_complexity.get('medium', 0)}  ({r.by_complexity_pct.get('medium', 0):.0f}%)")
c4.metric("🔴 High complexity",
          f"{r.by_complexity.get('high', 0)}  ({r.by_complexity_pct.get('high', 0):.0f}%)")

# ── Distribution bar ──────────────────────────────────────────────────────────

dist_df = pd.DataFrame({
    "Complexity": ["LOW", "MEDIUM", "HIGH"],
    "Objects":    [
        r.by_complexity.get("low", 0),
        r.by_complexity.get("medium", 0),
        r.by_complexity.get("high", 0),
    ],
})
st.bar_chart(dist_df.set_index("Complexity"), color="#6366f1", height=180)

# ── Top constructs ────────────────────────────────────────────────────────────

st.subheader("Most common Oracle constructs")
if r.top_constructs:
    tc_df = pd.DataFrame(r.top_constructs)[["id", "label", "count"]]
    tc_df.columns = ["Construct ID", "Description", "Objects affected"]
    st.dataframe(tc_df, use_container_width=True, hide_index=True)

# ── Hotspots ──────────────────────────────────────────────────────────────────

if r.hotspots:
    st.subheader("Hotspot objects (highest migration effort)")
    for label in r.hotspots:
        ms = sc.scores.get(label)
        if ms:
            cx_icon = {"low": "🟢", "medium": "🟡", "high": "🔴"}.get(ms.complexity.value, "⚪")
            constructs = ", ".join(f"`{h.construct_id}`" for h in ms.construct_hits[:5])
            col_a, col_b = st.columns([3, 5])
            col_a.markdown(f"{cx_icon} **{label}** (score {ms.raw_score})")
            col_b.markdown(constructs)

# ── Per-object table ──────────────────────────────────────────────────────────

st.subheader("All objects")
rows = []
for label, ms in sorted(sc.scores.items(), key=lambda x: -x[1].raw_score):
    rows.append({
        "Object":      label,
        "Type":        ms.object_type,
        "Complexity":  ms.complexity.value.upper(),
        "Score":       ms.raw_score,
        "Constructs":  " · ".join(h.construct_id for h in ms.construct_hits[:6]),
        "Rationale":   ms.rationale[:80] + ("…" if len(ms.rationale) > 80 else ""),
    })

if rows:
    score_df = pd.DataFrame(rows)
    event = st.dataframe(
        score_df,
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        column_config={"Score": st.column_config.NumberColumn(format="%d")},
    )
    if event and event.selection and event.selection.rows:
        idx = event.selection.rows[0]
        label = rows[idx]["Object"]
        st.session_state["selected_object"] = label
        if st.button("Open detail →", type="primary"):
            st.switch_page("pages/2_Detail.py")
