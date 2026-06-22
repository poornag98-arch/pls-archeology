"""
pls-arch CLI
  pls-arch analyze <dir> [--out report.html] [--format html|md|both] [--mock]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def _progress(msg: str, end: str = "\n") -> None:
    print(msg, end=end, flush=True)


def _run_analyze(args: argparse.Namespace) -> None:
    from pls_archeology.analysis.analyzer import analyze_inventory
    from pls_archeology.analysis.client import AnthropicLLMClient, MockLLMClient
    from pls_archeology.aggregation.report_html import build_html
    from pls_archeology.aggregation.report_md import build_markdown
    from pls_archeology.graph.builder import build_graph
    from pls_archeology.parser.extractor import extract_inventory
    from pls_archeology.parser.scorecard import build_scorecard
    from pls_archeology.parser.transpiler import transpile_inventory
    from pls_archeology.analysis.pg_drafter import MockDraftClient, AnthropicDraftClient, draft_inventory

    source_dir = Path(args.dir).resolve()
    if not source_dir.is_dir():
        print(f"ERROR: {source_dir} is not a directory", file=sys.stderr)
        sys.exit(1)

    out_path = Path(args.out)
    fmt: str = args.format

    # Determine output format from extension if not specified
    if fmt == "auto":
        fmt = "md" if out_path.suffix.lower() == ".md" else "html"

    _progress(f"[1/4] Extracting objects from {source_dir} …", end=" ")
    inventory = extract_inventory(source_dir)
    _progress(f"{len(inventory.objects)} objects found")

    _progress("[2/4] Building knowledge graph …", end=" ")
    G = build_graph(inventory)
    plsql_nodes = sum(1 for _, d in G.nodes(data=True) if d.get("node_type") == "plsql_object")
    table_nodes = sum(1 for _, d in G.nodes(data=True) if d.get("node_type") == "table")
    _progress(f"{plsql_nodes} object nodes, {table_nodes} table nodes")

    _progress("[3/5] Static analysis (scorecard + transpilation) …", end=" ")
    scorecard = build_scorecard(inventory)
    transpilations = transpile_inventory(inventory)
    r = scorecard.rollup
    total_changed = sum(ot.statements_changed for ot in transpilations.values())
    total_gaps = sum(len(ot.gaps) for ot in transpilations.values())
    _progress(
        f"low={r.by_complexity.get('low', 0)} "
        f"medium={r.by_complexity.get('medium', 0)} "
        f"high={r.by_complexity.get('high', 0)} | "
        f"{total_changed} SQL changes, {total_gaps} gaps"
    )

    if args.mock:
        client = MockLLMClient()
        model_label = "mock"
        _progress("[4/5] Analyzing with mock LLM client …", end=" ")
    else:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            print(
                "ERROR: ANTHROPIC_API_KEY not set. "
                "Use --mock to run without an API key.",
                file=sys.stderr,
            )
            sys.exit(1)
        client = AnthropicLLMClient(api_key=api_key)
        model_label = "claude-sonnet-4-6"
        _progress("[4/5] Analyzing with Anthropic claude-sonnet-4-6 …")

    run = analyze_inventory(inventory, G, client, model_used=model_label)

    # Draft generation — uses same client (mock or real)
    if args.mock:
        draft_client = MockDraftClient()
    else:
        draft_client = AnthropicDraftClient(api_key=os.environ.get("ANTHROPIC_API_KEY"))

    from pls_archeology.analysis.pg_drafter import DraftTarget
    target_str = getattr(args, "draft_target", "plpgsql")
    draft_target = DraftTarget.DBT if target_str == "dbt" else DraftTarget.PLPGSQL
    drafts = draft_inventory(inventory, G, draft_client, scorecard, transpilations, draft_target)

    ok = len(run.results)
    err = len(run.errors)
    _progress(f"    {ok} objects analyzed, {len(drafts)} drafts generated, {err} error(s)")
    if run.errors:
        for key, msg in run.errors.items():
            _progress(f"    [!] {key}: {msg}")

    _progress("[5/5] Generating report …", end=" ")

    if fmt in ("html", "both"):
        html_path = out_path if fmt == "html" else out_path.with_suffix(".html")
        html_path.write_text(
            build_html(inventory, G, run, scorecard, transpilations, drafts), encoding="utf-8"
        )
        _progress(f"[ok] HTML -> {html_path}")

    if fmt in ("md", "both"):
        md_path = out_path if fmt == "md" else out_path.with_suffix(".md")
        md_path.write_text(
            build_markdown(inventory, G, run, scorecard, transpilations, drafts), encoding="utf-8"
        )
        _progress(f"[ok] Markdown -> {md_path}")

    if fmt == "html":
        _progress("")
        _progress(f"Open in browser: file:///{out_path.resolve()}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="pls-arch",
        description="pls-archeology — Legacy PL/SQL Documentation & Migration Assistant",
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    analyze = sub.add_parser("analyze", help="Analyze a directory of PL/SQL source files")
    analyze.add_argument("dir", help="Directory containing .sql / .pks / .pkb files")
    analyze.add_argument(
        "--out", default="report.html",
        help="Output file path (default: report.html)",
    )
    analyze.add_argument(
        "--format", choices=["html", "md", "both", "auto"], default="auto",
        help="Output format (default: auto-detect from --out extension)",
    )
    analyze.add_argument(
        "--mock", action="store_true",
        help="Use mock LLM client — no API calls, instant, for CI / testing",
    )
    analyze.add_argument(
        "--draft-target", choices=["plpgsql", "dbt"], default="plpgsql",
        help="Target for migration draft code (default: plpgsql)",
    )

    ui_parser = sub.add_parser("ui", help="Launch the Streamlit browser UI")
    ui_parser.add_argument(
        "--port", type=int, default=8501, help="Port to listen on (default 8501)"
    )

    args = parser.parse_args()
    if args.command == "analyze":
        _run_analyze(args)
    elif args.command == "ui":
        _run_ui(args)
    else:
        parser.print_help()
        sys.exit(0)


def _run_ui(args: argparse.Namespace) -> None:
    import subprocess
    ui_app = Path(__file__).parent.parent.parent / "ui" / "app.py"
    if not ui_app.exists():
        print(f"ERROR: UI app not found at {ui_app}", file=sys.stderr)
        sys.exit(1)
    cmd = [sys.executable, "-m", "streamlit", "run", str(ui_app), "--server.port", str(args.port)]
    _progress(f"Launching UI at http://localhost:{args.port}")
    subprocess.run(cmd)


if __name__ == "__main__":
    main()
