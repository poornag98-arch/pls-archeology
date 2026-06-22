# pls-archeology

Legacy PL/SQL Documentation & Migration Assistant.

Ingests Oracle PL/SQL source files, builds a structured object inventory and dependency graph,
then uses Claude to explain each object, score migration complexity, and generate a PostgreSQL
migration plan — all grounded in statically-extracted structure, never hallucinated.

---

## Quick start

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -e ".[dev]"

cp .env.example .env
# edit .env and add your ANTHROPIC_API_KEY

pytest          # 107 tests, zero API calls (mock client)
```

---

## Browser UI (Streamlit)

```bash
pip install -e ".[ui]"        # adds streamlit + streamlit-agraph

pls-arch ui                   # opens http://localhost:8501
# or directly:
streamlit run ui/app.py
```

Point at a folder, click **Run Analysis**, then browse:

| Page | What you see |
|---|---|
| Home | Folder input, mock/real LLM toggle, progress bar, summary metrics |
| Objects | Searchable, filterable table — click a row to open detail |
| Detail | Tabs: Documentation (params, tables, logic) · Migration & Transpilation (risks, before/after SQL) · Dependencies (callers, callees, tables, downstream impact) |
| Graph | Interactive force graph (Call Graph or Table Access) via streamlit-agraph; Mermaid text fallback |
| Scorecard | Complexity distribution bar chart, top Oracle constructs, per-object table |

---

## CLI usage

### Generate a report (mock LLM — no API key needed)

```bash
pls-arch analyze path/to/plsql/ --out report.html --mock
```

### Generate a report with Claude

```bash
export ANTHROPIC_API_KEY=sk-ant-...
pls-arch analyze path/to/plsql/ --out report.html
```

### Markdown output

```bash
pls-arch analyze path/to/plsql/ --out report.md
```

### Both formats

```bash
pls-arch analyze path/to/plsql/ --out report --format both
# writes report.html and report.md
```

The HTML report is self-contained with inline CSS. Mermaid diagrams require
internet access for the rendering script (cdn.jsdelivr.net).

---

## What the report contains

- **Executive summary** — object counts by type, tables referenced, top fan-in objects,
  Oracle construct inventory, migration risk flag count
- **Dependency diagrams** — call graph and object→table access graph (Mermaid)
- **Per-object analysis** — for each procedure, function, trigger, and package:
  - Purpose (LLM, grounded in source)
  - Parameters, return type, tables touched (static parser — authoritative)
  - Logic summary, side effects, migration risks, candidate tests (LLM)
  - **Hallucination flag** — any table the LLM named that the parser did NOT find
    is highlighted prominently as an unverified claim

Facts from the static parser are marked **📊 Parser**; LLM-derived content is
marked **🤖 LLM** throughout the report.

---

## Screenshot

<!-- TODO: replace with actual screenshot after first real run -->
![Report screenshot placeholder](docs/screenshot-placeholder.png)

---

## Architecture

See [CLAUDE.md](CLAUDE.md) for the full layered design and development conventions.

| Layer | Status |
|---|---|
| Static parser / extractor | ✅ complete (`parser/`) |
| Knowledge graph | ✅ complete (`graph/`) |
| LLM analysis layer | ✅ complete (`analysis/`) |
| Aggregation + HTML/MD reporting | ✅ complete (`aggregation/`) |
| FastAPI endpoints | 🔲 planned (`api/`) |

---

## Project layout

```
src/pls_archeology/
  parser/        # splitter, header_parser, sql_parser, heuristic, extractor, store
  graph/         # builder (MultiDiGraph), queries, mermaid exporter
  analysis/      # models, client (Anthropic + Mock), context assembler, analyzer, store
  aggregation/   # stats, report_html, report_md
  cli.py         # pls-arch entry point
tests/
  fixtures/      # archive_old_orders.sql, pkg_order_mgmt.pks/.pkb, trg_orders_audit.sql
  test_parser/   test_graph/   test_analysis/   test_aggregation/
```

---

## Development

```bash
pytest                  # run all 107 tests
pytest tests/test_analysis/    # analysis layer only
pls-arch analyze tests/fixtures --out demo.html --mock
```

To test with a real API key:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
pls-arch analyze tests/fixtures --out demo.html
```
