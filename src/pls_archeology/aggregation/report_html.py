"""
Generate a standalone HTML report.
All CSS is inline. Mermaid diagrams use cdn.jsdelivr.net/npm/mermaid@10 for rendering.
"""

from __future__ import annotations

import html
from pathlib import Path

import networkx as nx

from pls_archeology.analysis.analyzer import _label as obj_label
from pls_archeology.analysis.models import AnalysisRun, ObjectAnalysis
from pls_archeology.graph.mermaid import export_call_graph, export_table_graph
from pls_archeology.parser.models import ObjectInventory, PlsqlObject
from pls_archeology.parser.scorecard import ComplexityLevel, MigrationScore, Scorecard
from pls_archeology.parser.transpiler import ObjectTranspilation
from pls_archeology.analysis.pg_drafter import EffortLevel, MigrationDraft
from .stats import compute

# ── CSS ───────────────────────────────────────────────────────────────────────

_CSS = """
:root{--nav:#0f172a;--nav-hover:#1e293b;--nav-txt:#94a3b8;--nav-active:#f8fafc;
--bg:#f1f5f9;--surface:#fff;--border:#e2e8f0;--txt:#1e293b;--muted:#64748b;
--accent:#6366f1;
--p-bg:#eff6ff;--p-txt:#1d4ed8;--p-bdr:#bfdbfe;
--l-bg:#f5f3ff;--l-txt:#7c3aed;--l-bdr:#ddd6fe;
--r-bg:#fff7ed;--r-txt:#c2410c;--r-bdr:#fed7aa;
--h-bg:#fef2f2;--h-txt:#b91c1c;--h-bdr:#fecaca;
--ok-bg:#f0fdf4;--ok-txt:#15803d;--ok-bdr:#bbf7d0;
--code-bg:#f8fafc;}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;
background:var(--bg);color:var(--txt);font-size:14px;line-height:1.6}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}

/* ── sidebar ── */
.sidebar{position:fixed;left:0;top:0;bottom:0;width:248px;background:var(--nav);
overflow-y:auto;z-index:100;display:flex;flex-direction:column}
.sidebar-logo{padding:20px 16px 12px;border-bottom:1px solid #1e293b}
.sidebar-logo h1{font-size:16px;font-weight:700;color:#f8fafc;letter-spacing:.5px}
.sidebar-logo p{font-size:11px;color:var(--nav-txt);margin-top:2px;
overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sidebar-section{padding:12px 8px 4px 16px;font-size:10px;font-weight:600;
color:#475569;text-transform:uppercase;letter-spacing:1px}
.sidebar a{display:block;padding:6px 16px;color:var(--nav-txt);font-size:12px;
border-left:3px solid transparent;transition:all .15s}
.sidebar a:hover,.sidebar a.active{background:var(--nav-hover);
color:var(--nav-active);border-left-color:var(--accent);text-decoration:none}
.type-badge-nav{display:inline-block;padding:1px 5px;border-radius:3px;
font-size:9px;font-weight:600;margin-left:4px;vertical-align:middle}

/* ── main ── */
.main{margin-left:248px;padding:28px 32px;max-width:960px}
@media(max-width:900px){.sidebar{display:none}.main{margin-left:0}}

/* ── sections ── */
section{margin-bottom:40px}
h2{font-size:20px;font-weight:700;color:var(--txt);margin-bottom:16px;
padding-bottom:8px;border-bottom:2px solid var(--border)}
h3{font-size:15px;font-weight:600;color:var(--txt);margin-bottom:8px}

/* ── cards ── */
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;
padding:20px;margin-bottom:16px;box-shadow:0 1px 3px rgba(0,0,0,.06)}
.card-header{display:flex;align-items:center;gap:10px;margin-bottom:14px;
padding-bottom:12px;border-bottom:1px solid var(--border)}
.card-header h3{margin:0;font-size:16px}
.card-meta{font-size:11px;color:var(--muted);margin-top:2px}

/* ── stat grid ── */
.stat-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:20px}
.stat-box{background:var(--surface);border:1px solid var(--border);border-radius:8px;
padding:16px;text-align:center}
.stat-box .num{font-size:28px;font-weight:700;color:var(--accent)}
.stat-box .lbl{font-size:12px;color:var(--muted);margin-top:2px}

/* ── badges ── */
.badge{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;
border-radius:100px;font-size:11px;font-weight:600;white-space:nowrap}
.badge-parser{background:var(--p-bg);color:var(--p-txt);border:1px solid var(--p-bdr)}
.badge-llm{background:var(--l-bg);color:var(--l-txt);border:1px solid var(--l-bdr)}
.badge-risk{background:var(--r-bg);color:var(--r-txt);border:1px solid var(--r-bdr)}
.badge-halluc{background:var(--h-bg);color:var(--h-txt);border:1px solid var(--h-bdr)}
.badge-ok{background:var(--ok-bg);color:var(--ok-txt);border:1px solid var(--ok-bdr)}
.badge-proc{background:#e0f2fe;color:#0369a1;border:1px solid #bae6fd}
.badge-func{background:#faf5ff;color:#7e22ce;border:1px solid #e9d5ff}
.badge-trig{background:#fef9c3;color:#854d0e;border:1px solid #fde68a}
.badge-pkg{background:#f0fdf4;color:#166534;border:1px solid #bbf7d0}
.badge-unknown{background:#f1f5f9;color:#475569;border:1px solid #e2e8f0}

/* ── sub-sections ── */
.sub-section{margin-top:14px}
.sub-section-header{display:flex;align-items:center;gap:8px;margin-bottom:8px}
.sub-section-header h4{font-size:13px;font-weight:600;color:var(--muted)}
.sub-list{list-style:none;padding-left:0}
.sub-list li{padding:5px 0;border-bottom:1px solid var(--border);font-size:13px}
.sub-list li:last-child{border-bottom:none}
.sub-list li::before{content:"›";color:var(--muted);margin-right:8px}

/* ── table refs ── */
.table-ref{display:inline-flex;align-items:center;gap:6px;padding:3px 8px;
margin:3px;border-radius:6px;font-size:12px;font-weight:500;
background:var(--p-bg);border:1px solid var(--p-bdr);color:var(--p-txt)}
.table-ref .access{font-size:10px;padding:1px 5px;border-radius:4px;
background:rgba(0,0,0,.07)}
.table-ref.hallucinated{background:var(--h-bg);border-color:var(--h-bdr);color:var(--h-txt)}

/* ── risk flags ── */
.risk-item{display:flex;gap:8px;padding:8px 10px;background:var(--r-bg);
border-left:3px solid var(--r-txt);border-radius:0 6px 6px 0;
margin-bottom:6px;font-size:13px;color:var(--r-txt)}

/* ── hallucination banner ── */
.halluc-banner{background:var(--h-bg);border:1px solid var(--h-bdr);
border-radius:8px;padding:12px 16px;margin-top:12px}
.halluc-banner h4{color:var(--h-txt);font-size:13px;margin-bottom:6px}

/* ── oracle flags ── */
.oracle-flag{display:inline-block;padding:2px 7px;margin:2px;border-radius:4px;
font-size:11px;font-family:'SF Mono',Consolas,Monaco,monospace;
background:#fdf4ff;color:#7e22ce;border:1px solid #e9d5ff}

/* ── code ── */
code{font-family:'SF Mono',Consolas,Monaco,monospace;font-size:12px;
background:var(--code-bg);padding:1px 5px;border-radius:4px;color:#be185d}

/* ── mermaid ── */
.mermaid-wrap{background:var(--surface);border:1px solid var(--border);
border-radius:10px;padding:24px;overflow-x:auto;margin-bottom:20px;
box-shadow:0 1px 3px rgba(0,0,0,.06)}
.mermaid-label{font-size:12px;color:var(--muted);margin-bottom:12px;
font-weight:500;text-transform:uppercase;letter-spacing:.5px}

/* ── purpose box ── */
.purpose-box{background:var(--l-bg);border-left:3px solid var(--l-txt);
border-radius:0 8px 8px 0;padding:12px 16px;margin-bottom:14px;
font-size:14px;color:#3b0764;line-height:1.5}

/* ── logic steps ── */
.logic-step{display:flex;gap:10px;padding:6px 0;font-size:13px;
border-bottom:1px solid var(--border)}
.logic-step:last-child{border-bottom:none}
.logic-num{font-weight:700;color:var(--accent);min-width:20px}

/* ── test items ── */
.test-item{padding:6px 0 6px 12px;border-left:3px solid var(--ok-bdr);
margin-bottom:4px;font-size:13px;color:var(--ok-txt)}

/* ── error notice ── */
.error-notice{background:#fef2f2;border:1px solid #fecaca;border-radius:8px;
padding:12px 16px;color:#b91c1c;font-size:13px}

/* ── transpilation ── */
.transpil-pair{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px}
@media(max-width:720px){.transpil-pair{grid-template-columns:1fr}}
.code-block{border-radius:6px;overflow:hidden;border:1px solid var(--border)}
.code-label{padding:4px 10px;font-size:10px;font-weight:700;letter-spacing:.5px;text-transform:uppercase}
.oracle-label{background:#fef3c7;color:#92400e}
.postgres-label{background:#dcfce7;color:#166534}
.code-block pre{margin:0;padding:10px;font-size:11px;
font-family:'SF Mono',Consolas,Monaco,monospace;
background:var(--code-bg);overflow-x:auto;white-space:pre-wrap;
word-break:break-word;line-height:1.5}
.gap-item{display:flex;flex-direction:column;gap:3px;
padding:8px 0;border-bottom:1px solid var(--border);font-size:13px}
.gap-item:last-child{border-bottom:none}
.gap-row1{display:flex;align-items:baseline;gap:8px}
.gap-id{display:inline-block;padding:1px 7px;border-radius:4px;
font-size:10px;font-weight:700;font-family:monospace;
background:var(--h-bg);color:var(--h-txt);border:1px solid var(--h-bdr);white-space:nowrap}
.gap-label{font-weight:600;color:var(--txt)}
.gap-reason{color:var(--muted);font-size:12px;padding-left:2px}
.gap-frag{font-family:monospace;font-size:10px;background:var(--code-bg);
padding:2px 6px;border-radius:3px;color:var(--txt);margin-left:2px}

/* ── effort bar ── */
.effort-bar{display:flex;align-items:center;gap:12px;padding:10px 14px;
border-radius:8px;margin-bottom:10px;border:1px solid var(--border)}
.effort-trivial{background:#f0fdf4;border-color:#86efac}
.effort-low{background:#eff6ff;border-color:#93c5fd}
.effort-medium{background:#fef9c3;border-color:#fde68a}
.effort-high{background:#fff7ed;border-color:#fed7aa}
.effort-very_high{background:#fef2f2;border-color:#fca5a5}
.effort-level-label{font-weight:700;font-size:13px;text-transform:uppercase}
.effort-days{font-size:12px;opacity:.85}

/* ── draft section ── */
.draft-banner{background:#fef9c3;border:2px solid #f59e0b;border-radius:6px;
padding:8px 14px;margin-bottom:8px;font-size:12px;font-weight:700;color:#92400e;
letter-spacing:.3px}
.draft-pre{margin:0;padding:12px;font-size:11px;
font-family:'SF Mono',Consolas,Monaco,monospace;
background:#0f172a;color:#e2e8f0;
overflow-x:auto;white-space:pre;line-height:1.5;border-radius:6px}
"""

# ── helpers ──────────────────────────────────────────────────────────────────

def _h(text: str) -> str:
    return html.escape(str(text))


def _none_em() -> str:
    return '<em style="color:var(--muted)">none detected</em>'


_COMPLEXITY_STYLE = {
    ComplexityLevel.LOW:    ("background:#dcfce7;color:#166534;border:1px solid #86efac", "LOW"),
    ComplexityLevel.MEDIUM: ("background:#fef9c3;color:#854d0e;border:1px solid #fde68a", "MEDIUM"),
    ComplexityLevel.HIGH:   ("background:#fee2e2;color:#991b1b;border:1px solid #fca5a5", "HIGH"),
}


def _complexity_badge(level: ComplexityLevel) -> str:
    style, label = _COMPLEXITY_STYLE[level]
    return (
        f'<span style="display:inline-block;padding:2px 10px;border-radius:100px;'
        f'font-size:11px;font-weight:700;{style}">{label}</span>'
    )


def _scorecard_section(scorecard: Scorecard) -> str:
    r = scorecard.rollup
    total = r.total_scored or 1

    def _bar(level: str, emoji: str) -> str:
        count = r.by_complexity.get(level, 0)
        pct = r.by_complexity_pct.get(level, 0.0)
        colors = {"low": "#16a34a", "medium": "#ca8a04", "high": "#dc2626"}
        color = colors.get(level, "#6366f1")
        bar_w = max(int(pct), 2)
        return (
            f'<div style="margin-bottom:10px">'
            f'<div style="display:flex;justify-content:space-between;margin-bottom:3px;font-size:13px">'
            f'<span>{emoji} {level.upper()}</span>'
            f'<span style="font-weight:600">{count} object{"s" if count != 1 else ""} ({pct}%)</span>'
            f'</div>'
            f'<div style="background:#e2e8f0;border-radius:4px;height:8px">'
            f'<div style="background:{color};width:{bar_w}%;height:100%;border-radius:4px"></div>'
            f'</div></div>'
        )

    bars = _bar("low", "🟢") + _bar("medium", "🟡") + _bar("high", "🔴")

    top_rows = "".join(
        f'<tr><td style="padding:4px 8px;font-size:12px;font-family:monospace">{_h(c["id"])}</td>'
        f'<td style="padding:4px 8px;font-size:12px;color:var(--muted)">{_h(c["label"])}</td>'
        f'<td style="padding:4px 8px;font-size:12px;font-weight:600;text-align:right">{c["count"]}</td></tr>'
        for c in r.top_constructs[:8]
    )
    top_table = (
        f'<table style="width:100%;border-collapse:collapse;margin-top:8px">'
        f'<thead><tr style="border-bottom:1px solid var(--border)">'
        f'<th style="padding:4px 8px;text-align:left;font-size:11px;color:var(--muted)">Construct</th>'
        f'<th style="padding:4px 8px;text-align:left;font-size:11px;color:var(--muted)">Description</th>'
        f'<th style="padding:4px 8px;text-align:right;font-size:11px;color:var(--muted)">Objects</th>'
        f'</tr></thead><tbody>{top_rows}</tbody></table>'
    ) if top_rows else "<em>none detected</em>"

    hotspot_chips = " ".join(
        f'<code style="background:var(--r-bg);color:var(--r-txt);padding:2px 8px;border-radius:4px;font-size:12px">{_h(h)}</code>'
        for h in r.hotspots
    ) or "<em>none</em>"

    return (
        f'<section id="scorecard">'
        f'<h2>Migration Complexity Scorecard <span class="badge badge-parser" style="font-size:12px">📊 Parser</span></h2>'
        f'<p style="color:var(--muted);font-size:13px;margin-bottom:16px">'
        f'Scores are derived purely from static analysis — no LLM involved.</p>'
        f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">'
        f'<div class="card"><h3>Complexity distribution</h3><div style="margin-top:12px">{bars}</div></div>'
        f'<div class="card"><h3>Most-common constructs</h3>{top_table}</div>'
        f'</div>'
        f'<div class="card" style="margin-top:12px"><h3>Hotspot objects (highest score)</h3>'
        f'<div style="margin-top:8px">{hotspot_chips}</div></div>'
        f'</section>'
    )


_TYPE_BADGE = {
    "procedure":    ("badge-proc",    "PROC"),
    "function":     ("badge-func",    "FN"),
    "trigger":      ("badge-trig",    "TRIG"),
    "package":      ("badge-pkg",     "PKG"),
    "package_body": ("badge-pkg",     "PKG BODY"),
    "view":         ("badge-unknown", "VIEW"),
}


def _type_badge(obj_type: str) -> str:
    cls, label = _TYPE_BADGE.get(obj_type, ("badge-unknown", obj_type.upper()))
    return f'<span class="badge {cls}">{label}</span>'


def _nav_type_badge(obj_type: str) -> str:
    cls, label = _TYPE_BADGE.get(obj_type, ("badge-unknown", obj_type.upper()))
    return f'<span class="type-badge-nav" style="background:var(--bg);color:var(--muted)">{label}</span>'


def _anchor(obj: PlsqlObject) -> str:
    label = obj_label(obj).replace(".", "_")
    return f"obj-{label}"


# ── per-object card ───────────────────────────────────────────────────────────

_EFFORT_ICONS = {
    "trivial":   "🟢",
    "low":       "🔵",
    "medium":    "🟡",
    "high":      "🟠",
    "very_high": "🔴",
}


def _effort_bar(effort) -> str:
    icon = _EFFORT_ICONS.get(effort.level.value, "⚪")
    color_cls = f"effort-{effort.level.value.replace('_', '_')}"
    return (
        f'<div class="effort-bar {color_cls}">'
        f'<span style="font-size:18px">{icon}</span>'
        f'<span class="effort-level-label">{effort.level.value.replace("_", " ")}</span>'
        f'<span class="effort-days">~{_h(effort.person_days)}</span>'
        f'<span style="flex:1"></span>'
        f'<span style="font-size:11px;color:var(--muted)">score {effort.combined_score}</span>'
        f'</div>'
        f'<div style="font-size:12px;color:var(--muted);margin-bottom:8px">{_h(effort.rationale)}</div>'
    )


def _draft_subsection(draft: MigrationDraft) -> str:
    parts: list[str] = [
        '<div class="sub-section">'
        '<div class="sub-section-header">'
        f'<h4>Migration effort + PL/pgSQL draft ({draft.target.value})</h4>'
        '<span class="badge badge-parser" style="background:#fef9c3;color:#854d0e;border-color:#fde68a">&#128196; Draft</span>'
        '</div>',
        _effort_bar(draft.effort),
        f'<div class="draft-banner">&#9888; DRAFT — auto-generated by pls-archeology &nbsp;·&nbsp; '
        f'Requires human review before use in production.</div>',
    ]

    if draft.notes:
        notes_html = "".join(f'<li style="font-size:12px;color:var(--muted)">{_h(n)}</li>' for n in draft.notes)
        parts.append(f'<ul style="margin:0 0 10px 16px;padding:0">{notes_html}</ul>')

    parts.append(f'<pre class="draft-pre">{_h(draft.draft_code)}</pre>')

    if draft.untranslated_items:
        items_html = "".join(
            f'<li style="font-size:12px;color:var(--r-txt)">{_h(i)}</li>'
            for i in draft.untranslated_items
        )
        parts.append(
            f'<div style="margin-top:8px;padding:8px;background:var(--h-bg);'
            f'border-radius:6px;border:1px solid var(--h-bdr)">'
            f'<strong style="font-size:12px;color:var(--h-txt)">'
            f'&#128683; Still requires manual attention:</strong>'
            f'<ul style="margin:4px 0 0 16px;padding:0">{items_html}</ul>'
            f'</div>'
        )

    parts.append("</div>")
    return "".join(parts)


def _transpil_subsection(ot: ObjectTranspilation) -> str:
    parts: list[str] = [
        '<div class="sub-section">'
        '<div class="sub-section-header"><h4>SQL transpilation (Oracle → PostgreSQL)</h4>'
        '<span class="badge badge-parser">📊 Parser + sqlglot</span></div>'
    ]

    # Before / after pairs (capped at 4 to keep cards readable)
    if ot.transpiled:
        parts.append(
            f'<p style="font-size:12px;color:var(--muted);margin-bottom:8px">'
            f'{ot.statements_changed} of {ot.statements_attempted} SQL '
            f'statement{"s" if ot.statements_attempted != 1 else ""} changed during transpilation.</p>'
        )
        for r in ot.transpiled[:4]:
            note_html = (
                f'<div style="font-size:11px;color:var(--r-txt);padding:4px 0">'
                f'&#9888; {_h(r.note)}</div>'
            ) if r.note else ""
            parts.append(
                f'<div class="transpil-pair">'
                f'<div class="code-block">'
                f'<div class="code-label oracle-label">Before — Oracle</div>'
                f'<pre>{_h(r.original_sql.strip())}</pre>'
                f'</div>'
                f'<div class="code-block">'
                f'<div class="code-label postgres-label">After — PostgreSQL</div>'
                f'<pre>{_h(r.postgres_sql.strip())}</pre>'
                f'</div>'
                f'</div>'
                f'{note_html}'
            )
        if len(ot.transpiled) > 4:
            parts.append(
                f'<p style="font-size:12px;color:var(--muted)">'
                f'… and {len(ot.transpiled) - 4} more changed statement(s).</p>'
            )
    else:
        parts.append(
            '<p style="font-size:12px;color:var(--muted)">'
            'No portable SQL statements found that differ after transpilation.</p>'
        )

    # Gaps
    if ot.gaps:
        parts.append(
            f'<div style="margin-top:12px;border-top:1px solid var(--border);padding-top:10px">'
            f'<div style="font-size:13px;font-weight:600;color:var(--h-txt);margin-bottom:8px">'
            f'&#128683; Cannot auto-transpile ({len(ot.gaps)} item{"s" if len(ot.gaps) != 1 else ""}) '
            f'— manual rewrite required</div>'
        )
        gap_rows = "".join(
            f'<div class="gap-item">'
            f'<div class="gap-row1">'
            f'<span class="gap-id">{_h(g.construct_id)}</span>'
            f'<span class="gap-label">{_h(g.label)}</span>'
            f'</div>'
            f'<div class="gap-reason">{_h(g.reason)}</div>'
            + (f'<div><code class="gap-frag">{_h(g.fragment)}</code></div>' if g.fragment and not g.fragment.startswith("[object") else "")
            + '</div>'
            for g in ot.gaps
        )
        parts.append(f'<div>{gap_rows}</div></div>')

    parts.append("</div>")
    return "".join(parts)


def _obj_card(
    obj: PlsqlObject,
    analysis: ObjectAnalysis | None,
    errors: dict[str, str],
    score: MigrationScore | None = None,
    transpilation: ObjectTranspilation | None = None,
    draft: MigrationDraft | None = None,
) -> str:
    label = obj_label(obj)
    anchor = _anchor(obj)
    parts: list[str] = []

    # Card header
    complexity_badge = _complexity_badge(score.complexity) if score else ""
    parts.append(
        f'<div class="card" id="{anchor}">'
        f'<div class="card-header">'
        f'{_type_badge(obj.object_type.value)}'
        f'<h3><code>{_h(label)}</code></h3>'
        f'<span style="margin-left:auto">{complexity_badge}</span>'
        f'</div>'
        f'<div class="card-meta">📁 <code>{_h(obj.location.file_path)}</code>'
        f' &nbsp;·&nbsp; lines {obj.location.start_line}–{obj.location.end_line}'
        + (f' &nbsp;·&nbsp; score {score.raw_score}' if score else "")
        + '</div>'
    )

    # Migration constructs (scorecard — static)
    if score and score.construct_hits:
        chips = "".join(
            f'<span style="display:inline-block;padding:2px 8px;margin:2px;border-radius:4px;'
            f'font-size:11px;font-family:monospace;background:var(--r-bg);'
            f'color:var(--r-txt);border:1px solid var(--r-bdr)">'
            f'{_h(h.construct_id)} <span style="opacity:.7">×{h.weight}</span></span>'
            for h in sorted(score.construct_hits, key=lambda h: -h.weight)
        )
        parts.append(
            f'<div class="sub-section">'
            f'<div class="sub-section-header"><h4>Oracle constructs (migration targets)</h4>'
            f'<span class="badge badge-parser">📊 Parser</span></div>'
            f'<div style="margin-top:4px">{chips}</div>'
            f'<div style="font-size:12px;color:var(--muted);margin-top:6px;font-style:italic">'
            f'{_h(score.rationale)}</div></div>'
        )

    # Error notice
    if label in errors:
        parts.append(
            f'<div class="error-notice" style="margin-top:12px">'
            f'⚠ Analysis error: {_h(errors[label])}</div>'
        )

    # Purpose (LLM)
    if analysis and analysis.purpose:
        parts.append(
            f'<div class="purpose-box" style="margin-top:14px">'
            f'<span class="badge badge-llm" style="margin-bottom:6px">🤖 LLM · Purpose</span><br>'
            f'{_h(analysis.purpose)}</div>'
        )

    # Parameters (Parser)
    if obj.parameters:
        rows = "".join(
            f'<li><code>{_h(p.name)}</code>'
            f' <span style="color:var(--muted)">{_h(p.direction.value)}</span>'
            f' <code>{_h(p.data_type)}</code>'
            + (f' <span style="color:var(--muted)">= {_h(p.default)}</span>' if p.default else "")
            + "</li>"
            for p in obj.parameters
        )
        ret = (
            f'<li><strong>RETURN</strong> <code>{_h(obj.return_type)}</code></li>'
            if obj.return_type else ""
        )
        parts.append(
            f'<div class="sub-section">'
            f'<div class="sub-section-header"><h4>Parameters</h4>'
            f'<span class="badge badge-parser">📊 Parser</span></div>'
            f'<ul class="sub-list">{rows}{ret}</ul></div>'
        )

    # Tables (Parser + hallucination check)
    if obj.table_refs or (analysis and analysis.tables_touched):
        hallucinated = set(analysis.hallucinated_tables) if analysis else set()
        static_refs_html = "".join(
            f'<span class="table-ref">{_h(r.table_name)}'
            f'<span class="access">{_h(r.access.value)}</span></span>'
            for r in obj.table_refs
        )
        parts.append(
            f'<div class="sub-section">'
            f'<div class="sub-section-header"><h4>Tables</h4>'
            f'<span class="badge badge-parser">📊 Parser</span></div>'
            f'<div>{static_refs_html or _none_em()}</div>'
            f'</div>'
        )
        if hallucinated:
            hall_html = "".join(
                f'<span class="table-ref hallucinated">{_h(t)}'
                f'<span class="access">LLM only</span></span>'
                for t in sorted(hallucinated)
            )
            parts.append(
                f'<div class="halluc-banner">'
                f'<h4>🚨 Hallucination — LLM cited tables not found by parser</h4>'
                f'<div>{hall_html}</div>'
                f'<p style="font-size:12px;color:var(--h-txt);margin-top:6px">'
                f'These may be incorrect. Trust the static parser, not the LLM.</p>'
                f'</div>'
            )

    # Oracle flags (Parser)
    if obj.oracle_flags:
        flags_html = "".join(f'<span class="oracle-flag">{_h(f)}</span>' for f in obj.oracle_flags)
        parts.append(
            f'<div class="sub-section">'
            f'<div class="sub-section-header"><h4>Oracle constructs</h4>'
            f'<span class="badge badge-parser">📊 Parser</span></div>'
            f'<div>{flags_html}</div></div>'
        )

    # Inputs / Outputs (LLM)
    if analysis and (analysis.inputs or analysis.outputs):
        io_rows = "".join(f'<li>{_h(i)}</li>' for i in analysis.inputs)
        out_rows = "".join(f'<li>{_h(o)}</li>' for o in analysis.outputs)
        parts.append(
            f'<div class="sub-section">'
            f'<div class="sub-section-header"><h4>Inputs / Outputs</h4>'
            f'<span class="badge badge-llm">🤖 LLM</span></div>'
            f'<strong>In:</strong><ul class="sub-list">{io_rows}</ul>'
            f'<strong>Out:</strong><ul class="sub-list">{out_rows}</ul>'
            f'</div>'
        )

    # Side effects (LLM)
    if analysis and analysis.side_effects:
        se_rows = "".join(f'<li>{_h(s)}</li>' for s in analysis.side_effects)
        parts.append(
            f'<div class="sub-section">'
            f'<div class="sub-section-header"><h4>Side effects</h4>'
            f'<span class="badge badge-llm">🤖 LLM</span></div>'
            f'<ul class="sub-list">{se_rows}</ul></div>'
        )

    # Logic summary (LLM)
    if analysis and analysis.logic_summary:
        steps = "".join(
            f'<div class="logic-step"><span class="logic-num">{i + 1}</span>'
            f'<span>{_h(step.lstrip("0123456789. "))}</span></div>'
            for i, step in enumerate(analysis.logic_summary)
        )
        parts.append(
            f'<div class="sub-section">'
            f'<div class="sub-section-header"><h4>Logic summary</h4>'
            f'<span class="badge badge-llm">🤖 LLM</span></div>'
            f'<div>{steps}</div></div>'
        )

    # Migration risks (LLM)
    if analysis and analysis.migration_risk_flags:
        risks = "".join(
            f'<div class="risk-item">⚠ {_h(r)}</div>'
            for r in analysis.migration_risk_flags
        )
        parts.append(
            f'<div class="sub-section">'
            f'<div class="sub-section-header"><h4>Migration risks</h4>'
            f'<span class="badge badge-risk">🤖 LLM</span></div>'
            f'<div>{risks}</div></div>'
        )

    # Candidate tests (LLM)
    if analysis and analysis.candidate_tests:
        tests = "".join(
            f'<div class="test-item">&#10003; {_h(t)}</div>'
            for t in analysis.candidate_tests
        )
        parts.append(
            f'<div class="sub-section">'
            f'<div class="sub-section-header"><h4>Candidate tests</h4>'
            f'<span class="badge badge-llm">&#129302; LLM</span></div>'
            f'<div>{tests}</div></div>'
        )

    # Transpilation (static — sqlglot)
    if transpilation:
        parts.append(_transpil_subsection(transpilation))

    # PL/pgSQL draft + effort estimate
    if draft:
        parts.append(_draft_subsection(draft))

    parts.append("</div>")  # close .card
    return "".join(parts)


# ── sidebar ───────────────────────────────────────────────────────────────────

def _sidebar(inventory: ObjectInventory, stats: dict) -> str:
    nav_lines: list[str] = [
        f'<div class="sidebar-logo">'
        f'<h1>pls-archeology</h1>'
        f'<p title="{_h(inventory.source_dir)}">{_h(inventory.source_dir)}</p>'
        f'</div>',
        '<a href="#summary">Executive Summary</a>',
        '<a href="#scorecard">Migration Scorecard</a>',
        '<a href="#diagrams">Dependency Diagrams</a>',
        '<a href="#objects">Object Analysis + Drafts</a>',
        '<div class="sidebar-section">Objects</div>',
    ]
    sorted_objs = sorted(inventory.objects, key=lambda o: (o.object_type.value, o.name))
    for obj in sorted_objs:
        label = obj_label(obj)
        anchor = _anchor(obj)
        badge = _nav_type_badge(obj.object_type.value)
        nav_lines.append(f'<a href="#{anchor}">{_h(label)}{badge}</a>')
    return '<nav class="sidebar">' + "".join(nav_lines) + "</nav>"


# ── main builder ──────────────────────────────────────────────────────────────

def build_html(
    inventory: ObjectInventory,
    G: nx.MultiDiGraph,
    run: AnalysisRun,
    scorecard: Scorecard | None = None,
    transpilations: dict[str, ObjectTranspilation] | None = None,
    drafts: dict[str, MigrationDraft] | None = None,
) -> str:
    stats = compute(inventory, G, run)
    by_label = dict(run.results)

    sidebar_html = _sidebar(inventory, stats)

    # Executive summary
    summary_cards = (
        f'<div class="stat-grid">'
        f'<div class="stat-box"><div class="num">{stats["analyzed_objects"]}</div>'
        f'<div class="lbl">Objects analyzed</div></div>'
        f'<div class="stat-box"><div class="num">{stats["total_tables"]}</div>'
        f'<div class="lbl">Tables referenced</div></div>'
        f'<div class="stat-box"><div class="num">{stats["total_risks"]}</div>'
        f'<div class="lbl">Migration risk flags</div></div>'
        f'<div class="stat-box"><div class="num" '
        f'style="color:{"var(--h-txt)" if stats["total_hallucinations"] else "inherit"}">'
        f'{stats["total_hallucinations"]}</div>'
        f'<div class="lbl">Hallucination alerts</div></div>'
        f'</div>'
    )

    type_rows = "".join(
        f'<li>{_type_badge(t)} × {cnt}</li>'
        for t, cnt in sorted(stats["type_counts"].items())
    )

    fan_in_rows = "".join(
        f'<li><code>{_h(name)}</code> — {cnt} caller{"s" if cnt > 1 else ""}</li>'
        for name, cnt in stats["top_fan_in"]
    ) or "<li><em>none</em></li>"

    construct_rows = "".join(
        f'<span class="oracle-flag">{_h(f)} ×{cnt}</span>'
        for f, cnt in sorted(stats["construct_counts"].items(), key=lambda x: -x[1])
    ) or "none"

    legend = (
        '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:18px">'
        '<span class="badge badge-parser">📊 Parser — static fact</span>'
        '<span class="badge badge-llm">🤖 LLM — model output</span>'
        '<span class="badge badge-risk">⚠ Migration risk</span>'
        '<span class="badge badge-halluc">🚨 Hallucination flag</span>'
        '</div>'
    )

    summary_html = (
        f'<section id="summary">'
        f'<h2>Executive Summary</h2>'
        f'{legend}'
        f'{summary_cards}'
        f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:8px">'
        f'<div class="card"><h3>Object types</h3><ul class="sub-list">{type_rows}</ul></div>'
        f'<div class="card"><h3>Top fan-in</h3><ul class="sub-list">{fan_in_rows}</ul></div>'
        f'</div>'
        f'<div class="card" style="margin-top:16px"><h3>Oracle constructs detected</h3>'
        f'<div style="margin-top:8px">{construct_rows}</div></div>'
        f'</section>'
    )

    # Diagrams
    call_mermaid = _h(export_call_graph(G))
    table_mermaid = _h(export_table_graph(G))
    diagrams_html = (
        f'<section id="diagrams">'
        f'<h2>Dependency Diagrams</h2>'
        f'<div class="mermaid-wrap">'
        f'<div class="mermaid-label">Call Graph — who calls whom</div>'
        f'<div class="mermaid">{call_mermaid}</div>'
        f'</div>'
        f'<div class="mermaid-wrap">'
        f'<div class="mermaid-label">Object → Table Access</div>'
        f'<div class="mermaid">{table_mermaid}</div>'
        f'</div>'
        f'</section>'
    )

    # Scorecard section
    scorecard_html = _scorecard_section(scorecard) if scorecard else ""

    # Objects
    sorted_objs = sorted(inventory.objects, key=lambda o: (o.object_type.value, o.name))
    obj_cards = "".join(
        _obj_card(
            obj,
            by_label.get(obj_label(obj)),
            run.errors,
            scorecard.scores.get(obj_label(obj)) if scorecard else None,
            transpilations.get(obj_label(obj)) if transpilations else None,
            drafts.get(obj_label(obj)) if drafts else None,
        )
        for obj in sorted_objs
    )
    objects_html = f'<section id="objects"><h2>Object Analysis</h2>{obj_cards}</section>'

    meta = (
        f'Generated {stats["analyzed_at"]} &nbsp;·&nbsp; '
        f'Model: <code>{_h(stats["model_used"])}</code> &nbsp;·&nbsp; '
        f'pls-archeology v0.1'
    )
    footer = f'<footer style="padding:24px 0;color:var(--muted);font-size:12px">{meta}</footer>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PL/SQL Report — {_h(Path(inventory.source_dir).name)}</title>
<style>{_CSS}</style>
</head>
<body>
{sidebar_html}
<main class="main">
{summary_html}
{scorecard_html}
{diagrams_html}
{objects_html}
{footer}
</main>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
<script>mermaid.initialize({{startOnLoad:true,theme:'neutral',securityLevel:'loose'}});</script>
<script>
// Highlight active sidebar link on scroll
const cards=document.querySelectorAll('.card[id]');
const links=document.querySelectorAll('.sidebar a[href^="#obj-"]');
window.addEventListener('scroll',()=>{{
  let cur='';
  cards.forEach(c=>{{if(c.getBoundingClientRect().top<200)cur=c.id}});
  links.forEach(l=>{{
    l.classList.toggle('active',l.getAttribute('href')==='#'+cur);
  }});
}},{{passive:true}});
</script>
</body>
</html>"""
