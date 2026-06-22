"""Interactive dependency graph using streamlit-agraph (with Mermaid text fallback)."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

import streamlit as st

st.set_page_config(page_title="Graph — pls-archeology", layout="wide")

if "graph" not in st.session_state:
    st.warning("No graph available. Run analysis from the **Home** page.")
    st.stop()

G   = st.session_state["graph"]
inv = st.session_state.get("inventory")

from pls_archeology.graph.builder import PLSQL_NODE, TABLE_NODE, REL_CALLS, REL_READS, REL_WRITES
from pls_archeology.graph.mermaid import export_call_graph, export_table_graph

st.title("Dependency Graph")

view = st.radio("Graph type", ["Call Graph", "Table Access Graph"], horizontal=True)

# ── Try interactive graph (streamlit-agraph) ──────────────────────────────────

try:
    from streamlit_agraph import agraph, Node, Edge, Config  # type: ignore

    TYPE_COLORS = {
        "procedure":    "#3b82f6",
        "function":     "#8b5cf6",
        "trigger":      "#f59e0b",
        "package":      "#10b981",
        "package_body": "#6b7280",
        "unknown":      "#9ca3af",
    }
    TABLE_COLOR = "#f97316"

    nodes: list[Node] = []
    edges: list[Edge] = []

    if view == "Call Graph":
        for nid, data in G.nodes(data=True):
            if data.get("node_type") != PLSQL_NODE:
                continue
            color = TYPE_COLORS.get(data.get("object_type", ""), "#9ca3af")
            pkg = data.get("parent_package")
            raw_name = data.get("name", nid)
            display = f"{pkg}.{raw_name}" if pkg else raw_name
            nodes.append(Node(id=nid, label=display[:28], color=color, size=16, shape="dot"))

        for u, v, d in G.edges(data=True):
            if d.get("relation") == REL_CALLS and u in G and v in G:
                if (G.nodes[u].get("node_type") == PLSQL_NODE and
                        G.nodes[v].get("node_type") == PLSQL_NODE):
                    edges.append(Edge(source=u, target=v, label="calls", color="#94a3b8"))

    else:  # Table Access
        for nid, data in G.nodes(data=True):
            nt = data.get("node_type")
            if nt == PLSQL_NODE:
                color = TYPE_COLORS.get(data.get("object_type", ""), "#9ca3af")
                pkg = data.get("parent_package")
                raw_name = data.get("name", nid)
                display = f"{pkg}.{raw_name}" if pkg else raw_name
                nodes.append(Node(id=nid, label=display[:28], color=color, size=14, shape="dot"))
            elif nt == TABLE_NODE:
                nodes.append(Node(
                    id=nid,
                    label=data.get("name", nid),
                    color=TABLE_COLOR,
                    size=20,
                    shape="database",
                ))

        for u, v, d in G.edges(data=True):
            rel = d.get("relation")
            if rel == REL_READS:
                edges.append(Edge(source=u, target=v, label="reads", color="#3b82f6"))
            elif rel == REL_WRITES:
                edges.append(Edge(source=u, target=v, label="writes", color="#ef4444"))

    if not nodes:
        st.info("No nodes to display for this graph type.")
    else:
        cfg = Config(
            width="100%",
            height=520,
            directed=True,
            physics=True,
            hierarchical=False,
            nodeHighlightBehavior=True,
        )
        st.caption(f"{len(nodes)} nodes · {len(edges)} edges")

        # Legend
        if view == "Call Graph":
            legend_items = [
                ("🔵", "Procedure"), ("🟣", "Function"),
                ("🟡", "Trigger"), ("🟢", "Package"),
            ]
        else:
            legend_items = [
                ("🔵", "PL/SQL object"), ("🟠", "Table"),
                ("— blue →", "reads"), ("— red →", "writes"),
            ]
        st.caption("  ·  ".join(f"{ico} {lbl}" for ico, lbl in legend_items))

        clicked = agraph(nodes=nodes, edges=edges, config=cfg)
        if clicked:
            st.session_state["selected_object"] = clicked
            st.info(f"Selected: **{clicked}** — navigate to **Object Detail** to view.")

except ImportError:
    st.info("Install `streamlit-agraph` for the interactive graph: `pip install streamlit-agraph`")

# ── Mermaid text fallback ─────────────────────────────────────────────────────

with st.expander("📋 Mermaid diagram source (copy to mermaid.live for interactive view)"):
    if view == "Call Graph":
        mermaid_text = export_call_graph(G)
    else:
        mermaid_text = export_table_graph(G)
    st.code(mermaid_text, language="text")

# ── Object quick-jump ─────────────────────────────────────────────────────────

if inv:
    st.divider()
    st.markdown("**Jump to object detail**")
    all_labels = sorted(
        (f"{o.parent_package}.{o.name}" if o.parent_package else o.name)
        for o in inv.objects
    )
    jump = st.selectbox("", options=[""] + all_labels, label_visibility="collapsed")
    if jump:
        st.session_state["selected_object"] = jump
        if st.button("Open →"):
            st.switch_page("pages/2_Detail.py")
