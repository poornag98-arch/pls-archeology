"""Object detail — docs, migration risks, transpilation, dependencies."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

import streamlit as st

st.set_page_config(page_title="Detail — pls-archeology", layout="wide")

# ── Guard ─────────────────────────────────────────────────────────────────────

if "inventory" not in st.session_state:
    st.warning("No analysis results. Run analysis from the **Home** page.")
    st.stop()

inv    = st.session_state["inventory"]
sc     = st.session_state.get("scorecard")
run    = st.session_state.get("analysis_run")
tp     = st.session_state.get("transpilations", {})
G      = st.session_state.get("graph")
drafts = st.session_state.get("drafts", {})

# ── Object picker ─────────────────────────────────────────────────────────────

all_labels = sorted(
    (f"{o.parent_package}.{o.name}" if o.parent_package else o.name)
    for o in inv.objects
)

current = st.session_state.get("selected_object", all_labels[0] if all_labels else "")

label = st.selectbox("Select object", options=all_labels, index=all_labels.index(current) if current in all_labels else 0)
st.session_state["selected_object"] = label

obj = next(
    (o for o in inv.objects
     if (f"{o.parent_package}.{o.name}" if o.parent_package else o.name) == label),
    None,
)
if obj is None:
    st.error(f"Object not found: {label}")
    st.stop()

ms    = sc.scores.get(label) if sc else None
ana   = run.results.get(label) if run else None
ot    = tp.get(label)
draft = drafts.get(label)

# ── Header ────────────────────────────────────────────────────────────────────

cx_icon = {"low": "🟢", "medium": "🟡", "high": "🔴"}.get(
    ms.complexity.value if ms else "", "⚪"
)
cx_label = ms.complexity.value.upper() if ms else "—"
cx_score = f"score {ms.raw_score}" if ms else ""

st.title(f"{label}")
col_a, col_b, col_c = st.columns([2, 2, 4])
col_a.markdown(f"**Type:** `{obj.object_type.value}`")
col_b.markdown(f"**Complexity:** {cx_icon} {cx_label} {cx_score}")
col_c.caption(f"📁 `{obj.location.file_path}` · lines {obj.location.start_line}–{obj.location.end_line}")

st.divider()

# ── Tabs ──────────────────────────────────────────────────────────────────────

tab_docs, tab_migration, tab_draft, tab_deps = st.tabs(
    ["📄 Documentation", "⚠️ Migration & Transpilation", "📝 PL/pgSQL Draft", "🔗 Dependencies"]
)

# ── Tab 1 — Documentation ────────────────────────────────────────────────────

with tab_docs:
    if ana and ana.purpose:
        st.markdown(f'<div style="background:#f5f3ff;border-left:4px solid #8b5cf6;'
                    f'padding:12px 16px;border-radius:0 8px 8px 0;margin-bottom:16px">'
                    f'<span style="font-size:10px;color:#7c3aed;font-weight:700;letter-spacing:.5px">🤖 LLM · PURPOSE</span>'
                    f'<br><span style="font-size:14px">{ana.purpose}</span></div>',
                    unsafe_allow_html=True)
    else:
        st.info("No LLM analysis available — run with a real API key or review the parser data below.")

    c1, c2 = st.columns(2)

    with c1:
        if obj.parameters:
            st.markdown("**Parameters** <span class='source-tag'>parser</span>", unsafe_allow_html=True)
            for p in obj.parameters:
                dflt = f" = {p.default}" if p.default else ""
                st.code(f"{p.name:20s} {p.direction.value:6s} {p.data_type}{dflt}", language=None)
            if obj.return_type:
                st.code(f"RETURN {obj.return_type}", language=None)

        if obj.table_refs:
            st.markdown("**Tables accessed** <span class='source-tag'>parser</span>", unsafe_allow_html=True)
            for ref in obj.table_refs:
                icon = {"read": "📖", "write": "✏️", "read_write": "📖✏️"}.get(ref.access.value, "•")
                st.write(f"{icon} `{ref.table_name}` — {ref.access.value}")

        if obj.oracle_flags:
            st.markdown("**Oracle constructs** <span class='source-tag'>parser</span>", unsafe_allow_html=True)
            st.write("  ".join(f"`{f}`" for f in obj.oracle_flags))

    with c2:
        if ana:
            if ana.inputs or ana.outputs:
                st.markdown("**Inputs / Outputs** <span class='source-tag'>llm</span>", unsafe_allow_html=True)
                for i in ana.inputs:
                    st.write(f"→ {i}")
                for o_item in ana.outputs:
                    st.write(f"← {o_item}")

            if ana.side_effects:
                st.markdown("**Side effects** <span class='source-tag'>llm</span>", unsafe_allow_html=True)
                for s in ana.side_effects:
                    st.write(f"• {s}")

            if ana.logic_summary:
                st.markdown("**Logic summary** <span class='source-tag'>llm</span>", unsafe_allow_html=True)
                for step in ana.logic_summary:
                    st.write(f"{step}")

            if ana.candidate_tests:
                st.markdown("**Candidate tests** <span class='source-tag'>llm</span>", unsafe_allow_html=True)
                for t in ana.candidate_tests:
                    st.write(f"✓ {t}")

    with st.expander("Raw source (PL/SQL)"):
        st.code(obj.raw_source, language="sql")

# ── Tab 2 — Migration & Transpilation ────────────────────────────────────────

with tab_migration:
    # Scorecard hits
    if ms and ms.construct_hits:
        st.markdown(f"**Oracle constructs detected** <span class='source-tag'>parser</span> — {len(ms.construct_hits)} item(s)", unsafe_allow_html=True)
        for hit in sorted(ms.construct_hits, key=lambda h: -h.weight):
            col_x, col_y = st.columns([3, 1])
            col_x.write(f"• `{hit.construct_id}` — {hit.label}")
            col_y.write(f"weight {hit.weight}")
        st.caption(ms.rationale)
    else:
        st.success("No Oracle-specific constructs detected — this object is straightforward to migrate.")

    st.divider()

    # LLM risk flags
    if ana and ana.migration_risk_flags:
        st.markdown("**Migration risk flags** <span class='source-tag'>llm</span>", unsafe_allow_html=True)
        for flag in ana.migration_risk_flags:
            st.warning(flag, icon="⚠️")
    elif ana:
        st.success("No migration risk flags raised by LLM.")

    if ana and ana.hallucinated_tables:
        st.error(
            "🚨 **Hallucination alert** — LLM cited tables not found by the static parser: "
            + ", ".join(f"`{t}`" for t in ana.hallucinated_tables)
        )

    st.divider()

    # Transpilation
    st.markdown("**SQL transpilation (Oracle → PostgreSQL)** <span class='source-tag'>parser + sqlglot</span>", unsafe_allow_html=True)

    if ot:
        if ot.transpiled:
            st.caption(f"{ot.statements_changed} of {ot.statements_attempted} SQL statements changed during transpilation.")
            for r in ot.transpiled[:5]:
                col_before, col_after = st.columns(2)
                with col_before:
                    st.caption("Before — Oracle")
                    st.code(r.original_sql.strip(), language="sql")
                with col_after:
                    st.caption("After — PostgreSQL")
                    st.code(r.postgres_sql.strip(), language="sql")
                if r.note:
                    st.caption(f"⚠ {r.note}")
        else:
            st.info("No portable SQL statements changed during transpilation for this object.")

        if ot.gaps:
            st.markdown(f"**Cannot auto-transpile — {len(ot.gaps)} item(s) require manual rewrite**")
            for gap in ot.gaps:
                with st.expander(f"`{gap.construct_id}` — {gap.label}"):
                    st.write(gap.reason)
                    if gap.fragment and not gap.fragment.startswith("[object"):
                        st.code(gap.fragment, language="sql")
    else:
        st.info("Transpilation data not available.")

# ── Tab 3 — PL/pgSQL Draft ───────────────────────────────────────────────────

with tab_draft:
    if not draft:
        st.info("No draft available. Run analysis from the Home page (drafts are generated automatically).")
    else:
        # Effort estimate
        effort = draft.effort
        effort_icons = {"trivial": "🟢", "low": "🔵", "medium": "🟡", "high": "🟠", "very_high": "🔴"}
        icon = effort_icons.get(effort.level.value, "⚪")

        col_lvl, col_days, col_score = st.columns(3)
        col_lvl.metric("Effort level", f"{icon} {effort.level.value.upper()}")
        col_days.metric("Estimated time", effort.person_days)
        col_score.metric("Combined score", effort.combined_score,
                         help="static_score + gap_count × 0.5")
        st.caption(effort.rationale)

        st.divider()

        # Disclaimer — always visible, always prominent
        st.warning(
            "⚠ **DRAFT — auto-generated by pls-archeology.**  "
            "Requires human review before use in production.  "
            "Verify business logic, types, and constraints against the target schema.",
            icon=None,
        )

        # Draft code
        st.code(draft.draft_code, language="sql")

        # Notes
        if draft.notes:
            with st.expander("Migration notes"):
                for n in draft.notes:
                    st.write(f"• {n}")

        # Untranslated items
        if draft.untranslated_items:
            st.error("Still requires manual attention:")
            for item in draft.untranslated_items:
                st.write(f"  ✗ {item}")


# ── Tab 4 — Dependencies ─────────────────────────────────────────────────────

with tab_deps:
    if G is None:
        st.warning("Graph not available.")
    else:
        from pls_archeology.graph.queries import callers_of, callees_of, tables_touched_by

        col_callers, col_callees, col_tables = st.columns(3)

        with col_callers:
            st.markdown("**Callers** (objects that call this)")
            callers = callers_of(G, label)
            if callers:
                for c in callers:
                    c_short = c.split(".")[-1]
                    if st.button(f"← {c_short}", key=f"caller_{c}"):
                        st.session_state["selected_object"] = c
                        st.rerun()
            else:
                st.caption("No callers found")

        with col_callees:
            st.markdown("**Callees** (objects this calls)")
            callees = callees_of(G, label)
            if callees:
                for c in callees:
                    c_short = c.split(".")[-1]
                    if st.button(f"→ {c_short}", key=f"callee_{c}"):
                        st.session_state["selected_object"] = c
                        st.rerun()
            else:
                st.caption("No callees found")

        with col_tables:
            st.markdown("**Tables**")
            tables = tables_touched_by(G, label)
            if tables:
                for t in tables:
                    icon = "📖" if t["relation"] == "reads" else "✏️"
                    st.write(f"{icon} `{t['table']}`  ({t['relation']})")
            else:
                st.caption("No table access found")

        # Downstream impact
        from pls_archeology.graph.queries import downstream_of
        ds = downstream_of(G, label)
        if ds:
            st.divider()
            st.markdown("**Downstream impact** — objects affected if this one changes")
            ds_names = sorted(n.split(".")[-1] for n in ds)
            st.write(", ".join(f"`{n}`" for n in ds_names))
