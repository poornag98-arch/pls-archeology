# pls-archeology

**Legacy PL/SQL Documentation & Migration Assistant**

Undocumented Oracle PL/SQL codebases are one of the most common blockers to a PostgreSQL
migration: nobody knows what calls what, business logic is buried in procedural code, and
the stored procedures are the only spec. `pls-archeology` ingests raw PL/SQL source, builds
a static object inventory and dependency graph, then uses Claude to explain, score, and
draft PostgreSQL equivalents — always grounded in what the parser extracted, never in
what the LLM imagines.

The pipeline runs in five layers, each built on the previous one:

1. **Static extraction** — parse every `.sql`, `.pks`, `.pkb` file into a typed object
   inventory. This layer is the *single source of truth*: LLM steps never fabricate
   structure that the parser did not first find.
2. **Knowledge graph** — build a networkx `MultiDiGraph` where objects are nodes and
   call / table-access relationships are typed edges.
3. **LLM analysis** — send each object its source, its static facts, and its resolved
   dependency signatures (nothing more) to `claude-sonnet-4-6`. Hallucinated table
   names are cross-checked against the parser and surfaced as explicit flags.
4. **Migration scorecard + transpilation** — detect Oracle-specific constructs by regex,
   assign effort weights, auto-transpile portable SQL portions to PostgreSQL via
   `sqlglot`, and list every gap that requires manual rewriting.
5. **PL/pgSQL draft** — the LLM drafts a PostgreSQL equivalent, grounded in steps 1–4.
   Every draft carries a mandatory disclaimer and an effort estimate calculated
   purely from static data.

---

## Demo in two commands

```bash
pip install -e .
pls-arch analyze tests/fixtures --out demo.html --mock
# then open demo.html in any browser
```

No API key needed. The `--mock` flag uses canned structured responses so the full
pipeline runs instantly, offline, and reproducibly. The bundled fixtures cover a
standalone procedure, a package spec + body with four subprograms, and a trigger —
all with intentionally injected Oracle-specific constructs.

To run with a real key:

```bash
export ANTHROPIC_API_KEY=sk-ant-...     # or set in .env
pls-arch analyze tests/fixtures --out demo.html
```

[![Sample report — real output from claude-sonnet-4-6 on the bundled fixtures](examples/sample-report.jpg)](examples/sample-report.html)
*Real (non-mock) output, top of report — [view full HTML report](examples/sample-report.html)*

---

## Architecture

```mermaid
flowchart TD
    SRC["📁 Legacy PL/SQL source\n.sql · .pks · .pkb"]

    subgraph P1 ["Layer 1 — Static Parser  (authoritative, no LLM)"]
        EXT["sqlglot + regex extractor\nobject inventory · param types · table refs · oracle flags"]
    end

    subgraph P2 ["Layer 2 — Knowledge Graph"]
        GRP["networkx MultiDiGraph\ncall edges · reads/writes edges · topological queries"]
    end

    subgraph P3 ["Layer 3 — LLM Analysis  (grounded in layers 1-2)"]
        ANA["claude-sonnet-4-6  ·  tool_choice=required\npurpose · logic · risks · hallucination cross-check"]
        SCO["Migration scorecard\nOracle construct weights · complexity level · effort estimate"]
        TRP["sqlglot transpilation\nbefore/after SQL · gap list"]
        DRF["PL/pgSQL draft\nMOCK DISCLAIMER attached · untranslated items listed"]
    end

    subgraph P4 ["Layer 4 — Aggregation & UI"]
        REP["Standalone HTML report\nMermaid diagrams · inline CSS · complexity badges"]
        STR["Streamlit browser UI\nobject list · detail tabs · interactive graph"]
        CLI["pls-arch CLI\nanalyze · ui · --mock · --draft-target"]
    end

    SRC --> EXT --> GRP
    GRP --> ANA & SCO & TRP
    ANA & SCO & TRP --> DRF
    DRF --> REP & STR & CLI
```

**Grounding principle** — the static parser runs first and is the only component that
reads source files. The LLM receives dependency-resolved context assembled by the
parser; it does not invent table names, call chains, or parameter lists.  
Every LLM call uses enforced structured output (`tool_choice=required`) and is
independently testable with `MockLLMClient` — zero API calls in the normal test suite.

---

## What the report contains

The generated HTML report (95 KB for the bundled fixtures) includes:

| Section | Source | Content |
|---|---|---|
| Executive summary | 📊 Parser | Object counts, tables, fan-in ranking, Oracle construct inventory |
| Complexity scorecard | 📊 Parser | LOW / MEDIUM / HIGH distribution, effort estimates, hotspot list |
| Dependency diagrams | 📊 Parser | Mermaid call graph + table-access graph |
| Per-object docs | 🤖 LLM | Purpose, logic summary, side effects, candidate tests |
| Hallucination flags | Cross-check | Tables LLM cited that the parser did NOT find |
| Migration risks | 🤖 LLM | Oracle-specific patterns flagged with PostgreSQL guidance |
| SQL transpilation | 📊 sqlglot | Before/after pairs; gap list with reasons |
| PL/pgSQL draft | 🤖 LLM | Draft code marked `!! DRAFT !! requires human review` |

Facts from the static parser are badged **📊 Parser**; LLM-derived content is badged
**🤖 LLM** throughout, so the reader always knows the provenance of each claim.

---

## Full setup

```bash
# 1. Clone and install (core — no UI dependencies)
git clone <repo>
cd pls-archeology
pip install -e .

# 2. Run the test suite — no API key, no network, instant
pytest                    # 181 tests, all mock clients

# 3. Generate the demo report against bundled fixtures
pls-arch analyze tests/fixtures --out demo.html --mock

# 4. (Optional) Install UI extras and launch the browser app
pip install -e ".[ui]"
pls-arch ui               # opens http://localhost:8501
```

### With a real API key

```bash
export ANTHROPIC_API_KEY=sk-ant-...
pls-arch analyze path/to/your/plsql/ --out report.html
```

### dbt model target (experimental — for pure-query objects)

```bash
pls-arch analyze tests/fixtures --out report.html --draft-target dbt --mock
```

---

## Project layout

```
src/pls_archeology/
  parser/
    extractor.py        # orchestrator — scan → split → parse
    splitter.py         # regex block extraction; package-body sub-object depth counter
    header_parser.py    # heuristic param / return-type extraction
    sql_parser.py       # sqlglot table-ref extraction from embedded SQL
    heuristic.py        # call-edge + oracle-flag regex (strips literals/comments)
    scorecard.py        # 20 Oracle construct detectors, weighted effort scoring
    transpiler.py       # sqlglot Oracle→PG; 16 gap detectors with reasons
    store.py            # SQLite persistence (objects, parameters, table_refs, scorecard)
    models.py           # Pydantic data models with ExtractionConfidence per field

  graph/
    builder.py          # MultiDiGraph — two-pass (nodes then edges); callee resolution
    queries.py          # callers_of, callees_of, tables_touched_by, downstream_of
    mermaid.py          # export_call_graph, export_table_graph

  analysis/
    client.py           # LLMClient Protocol; AnthropicLLMClient; MockLLMClient
    context.py          # prompt assembly — source + static facts + callee signatures
    analyzer.py         # JSON parse + retry; hallucination cross-check
    pg_drafter.py       # PL/pgSQL draft; effort estimation (static-only); MockDraftClient
    store.py            # analysis SQLite persistence

  aggregation/
    stats.py            # executive-summary statistics
    report_html.py      # standalone HTML (inline CSS, Mermaid CDN)
    report_md.py        # Markdown with fenced Mermaid blocks

  cli.py                # pls-arch entry point (analyze + ui subcommands)

ui/
  app.py                # Streamlit home / run page
  pages/
    1_Objects.py        # searchable, filterable object table
    2_Detail.py         # 4-tab detail view (docs · migration · draft · deps)
    3_Graph.py          # streamlit-agraph interactive force graph
    4_Scorecard.py      # complexity distribution + per-object table

tests/
  fixtures/             # archive_old_orders.sql, pkg_order_mgmt.pks/.pkb, trg_orders_audit.sql
  conftest.py           # session-scoped fixtures exposing fixture SQL text
  test_parser/          # extractor, splitter, scorecard, transpiler, store (71 tests)
  test_graph/           # builder, queries, mermaid (38 tests)
  test_analysis/        # client, analyzer, pg_drafter (51 tests)
  test_aggregation/     # stats, report HTML + MD (21 tests)
```

---

## CI

Tests run on every push via GitHub Actions. No API key or network access is required —
the full suite uses `MockLLMClient` and `MockDraftClient`.

```
pip install -e ".[dev]"
pytest   # 181 tests, ~1.5 s, zero API calls
```

See [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

---

## Limitations

- **Partial PL/SQL parse coverage.** Sub-object extraction relies on a depth-counter
  heuristic; parameter types are regex-extracted rather than AST-parsed; deeply nested
  or unconventionally formatted code can confuse the splitter. Every extracted field
  carries an `ExtractionConfidence` flag (`PARSED` vs `HEURISTIC`) so callers always
  know the certainty level.
- **Generated target code is draft-for-review only.** The PL/pgSQL output is seeded
  by static analysis but written by an LLM. Treat it as a starting point: verify
  business logic, column types, and constraint semantics against the target schema
  before executing anything.
- **sqlglot transpilation coverage is incomplete.** Complex Oracle SQL — multi-level
  `CONNECT BY`, the `MODEL` clause, some window-function variants — may produce
  incorrect PostgreSQL or fall through to the gap list. The gap list is intentionally
  conservative: it flags constructs even when sqlglot attempted a conversion.
- **Fixtures are synthetic.** The bundled `.sql`/`.pks`/`.pkb` files were written to
  exercise the pipeline, not extracted from a real codebase. Scores and drafts in the
  sample report reflect these simplified objects.
- **Sample report reflects a single model run.** LLM output is non-deterministic;
  re-running with the same key may produce different phrasing, risk flags, or draft
  code. The static layers (parser, graph, scorecard, transpiler) are fully
  deterministic and produce identical output on every run.

---

## Design conventions (see also [CLAUDE.md](CLAUDE.md))

- **Static layer is authoritative.** The LLM never invents structure the parser did not find.
- **Every LLM call uses enforced structured output.** `tool_choice=required` with a typed JSON schema — no freeform parsing.
- **Every LLM call is testable offline.** Functions accept an injected client; `MockLLMClient` / `MockDraftClient` return fixture JSON.
- **Vertical slices with passing tests.** Each layer was complete and tested before the next began.
- **`ExtractionConfidence` on every field.** `PARSED` (sqlglot AST) vs `HEURISTIC` (regex) — the data model never overstates certainty.
