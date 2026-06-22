"""
pls-archeology — Streamlit UI home / run page.
Run with:  streamlit run ui/app.py
"""

import os
import sys
from pathlib import Path

# Ensure the package is importable when running directly
_root = Path(__file__).parent.parent
if str(_root / "src") not in sys.path:
    sys.path.insert(0, str(_root / "src"))

import streamlit as st

st.set_page_config(
    page_title="pls-archeology",
    page_icon="🏺",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── shared CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
.badge {
    display:inline-block; padding:2px 9px; border-radius:100px;
    font-size:11px; font-weight:700; margin:2px;
}
.badge-low    { background:#dcfce7; color:#166534; }
.badge-medium { background:#fef9c3; color:#854d0e; }
.badge-high   { background:#fee2e2; color:#991b1b; }
.badge-proc   { background:#dbeafe; color:#1d4ed8; }
.badge-func   { background:#f5f3ff; color:#7c3aed; }
.badge-trig   { background:#fef9c3; color:#854d0e; }
.badge-pkg    { background:#f0fdf4; color:#166534; }
.source-tag   { font-size:10px; color:#64748b; font-weight:600;
                text-transform:uppercase; letter-spacing:.5px; }
</style>
""", unsafe_allow_html=True)

# ── helpers ───────────────────────────────────────────────────────────────────

def _type_badge(obj_type: str) -> str:
    cls = {"procedure": "proc", "function": "func", "trigger": "trig",
           "package": "pkg", "package_body": "pkg"}.get(obj_type, "proc")
    return f'<span class="badge badge-{cls}">{obj_type.upper()[:4]}</span>'


def _complexity_badge(level: str) -> str:
    return f'<span class="badge badge-{level}">{level.upper()}</span>'


# Store helpers on st (accessible across pages via import of app)
st.badge_type = _type_badge
st.badge_complexity = _complexity_badge


# ── main page ─────────────────────────────────────────────────────────────────

st.title("🏺 pls-archeology")
st.caption("Legacy PL/SQL Documentation & Migration Assistant")
st.divider()

col_left, col_right = st.columns([2, 1])

with col_left:
    st.subheader("Analyze a PL/SQL codebase")

    mode = st.radio(
        "Input method",
        ["Directory path", "Upload files"],
        horizontal=True,
        label_visibility="collapsed",
    )

    uploaded_files = None
    source_dir_input = ""

    if mode == "Directory path":
        source_dir_input = st.text_input(
            "Directory path",
            value=st.session_state.get("last_dir", ""),
            placeholder="C:/path/to/plsql/files  or  tests/fixtures",
        )
    else:
        uploaded_files = st.file_uploader(
            "Upload .sql / .pks / .pkb files",
            type=["sql", "pks", "pkb"],
            accept_multiple_files=True,
        )

    use_mock = st.checkbox(
        "Use mock LLM (instant, no API key needed)",
        value=True,
        help="Uncheck to use claude-sonnet-4-6 via ANTHROPIC_API_KEY",
    )

    run_btn = st.button("▶  Run Analysis", type="primary")

with col_right:
    st.subheader("What this does")
    st.markdown("""
1. **Extract** — parse every PL/SQL object
2. **Graph** — build a call + table-access graph
3. **Score** — flag Oracle-specific constructs
4. **Transpile** — Oracle SQL → PostgreSQL via sqlglot
5. **Analyse** — LLM explains and lists migration risks
    """)
    if "last_dir" in st.session_state:
        st.success(f"Last run: `{st.session_state.last_dir}`")

# ── run pipeline ──────────────────────────────────────────────────────────────

if run_btn:
    import tempfile, shutil

    # Resolve source directory
    if mode == "Upload files" and uploaded_files:
        tmp = tempfile.mkdtemp(prefix="plsarch_")
        for f in uploaded_files:
            (Path(tmp) / f.name).write_bytes(f.read())
        source_dir = tmp
        st.session_state["_tmp_dir"] = tmp
    elif mode == "Directory path" and source_dir_input:
        # Accept relative paths (resolved from project root)
        p = Path(source_dir_input)
        if not p.is_absolute():
            p = _root / p
        source_dir = str(p)
    else:
        st.error("Provide a directory path or upload files.")
        st.stop()

    if not Path(source_dir).is_dir():
        st.error(f"Not a directory: {source_dir}")
        st.stop()

    st.session_state["last_dir"] = source_dir_input or source_dir

    from pls_archeology.parser.extractor import extract_inventory
    from pls_archeology.graph.builder import build_graph
    from pls_archeology.parser.scorecard import build_scorecard
    from pls_archeology.parser.transpiler import transpile_inventory
    from pls_archeology.analysis.client import MockLLMClient, AnthropicLLMClient
    from pls_archeology.analysis.analyzer import analyze_inventory

    progress = st.progress(0, text="Starting…")

    progress.progress(10, text="Extracting objects…")
    inventory = extract_inventory(source_dir)
    st.session_state["inventory"] = inventory

    progress.progress(30, text=f"Building knowledge graph ({len(inventory.objects)} objects)…")
    G = build_graph(inventory)
    st.session_state["graph"] = G

    progress.progress(50, text="Scoring + transpiling…")
    scorecard = build_scorecard(inventory)
    transpilations = transpile_inventory(inventory)
    st.session_state["scorecard"] = scorecard
    st.session_state["transpilations"] = transpilations

    progress.progress(70, text="LLM analysis…")
    if use_mock:
        client = MockLLMClient()
        model_label = "mock"
    else:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            st.warning("ANTHROPIC_API_KEY not set — falling back to mock client.")
            client = MockLLMClient()
            model_label = "mock"
        else:
            client = AnthropicLLMClient(api_key=api_key)
            model_label = "claude-sonnet-4-6"

    run = analyze_inventory(inventory, G, client, model_used=model_label)
    st.session_state["analysis_run"] = run

    progress.progress(87, text="Generating PL/pgSQL drafts…")
    from pls_archeology.analysis.pg_drafter import MockDraftClient, AnthropicDraftClient, draft_inventory
    draft_client = MockDraftClient() if use_mock else AnthropicDraftClient(api_key=os.environ.get("ANTHROPIC_API_KEY"))
    drafts = draft_inventory(inventory, G, draft_client, scorecard, transpilations)
    st.session_state["drafts"] = drafts

    progress.progress(100, text="Done!")

    st.success(
        f"Analysis complete — {len(inventory.objects)} objects, "
        f"{len(run.results)} analysed, {len(run.errors)} error(s)."
    )

# ── summary if results exist ──────────────────────────────────────────────────

if "inventory" in st.session_state:
    st.divider()
    st.subheader("Current results")
    inv = st.session_state["inventory"]
    sc  = st.session_state.get("scorecard")
    run = st.session_state.get("analysis_run")
    tp  = st.session_state.get("transpilations", {})

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Objects", len(inv.objects))
    tables = {r.table_name for o in inv.objects for r in o.table_refs}
    c2.metric("Tables referenced", len(tables))
    if sc:
        risks = sum(len(a.migration_risk_flags) for a in run.results.values()) if run else 0
        c3.metric("Risk flags (LLM)", risks)
        total_gaps = sum(len(ot.gaps) for ot in tp.values())
        c4.metric("Transpilation gaps", total_gaps)

    if sc:
        r = sc.rollup
        low = r.by_complexity.get("low", 0)
        med = r.by_complexity.get("medium", 0)
        hi  = r.by_complexity.get("high", 0)
        st.markdown(
            f"**Complexity:** "
            f'<span class="badge badge-low">LOW {low}</span> '
            f'<span class="badge badge-medium">MEDIUM {med}</span> '
            f'<span class="badge badge-high">HIGH {hi}</span>',
            unsafe_allow_html=True,
        )

    st.markdown("**Browse:** use the sidebar pages → Objects · Detail · Graph · Scorecard")
