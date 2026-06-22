# pls-archeology

Legacy PL/SQL Documentation & Migration Assistant.

Ingests Oracle PL/SQL source files, builds a structured object inventory and dependency graph,
then uses Claude to explain each object, score migration complexity, and generate a Postgres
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
# edit .env — add your ANTHROPIC_API_KEY

pytest
```

---

## Architecture

See [CLAUDE.md](CLAUDE.md) for the full layered architecture and development conventions.

| Layer | Status |
|---|---|
| Static parser / extractor | 🔲 planned |
| Knowledge graph | 🔲 planned |
| LLM analysis layer | 🔲 planned |
| Aggregation + reporting | 🔲 planned |
| FastAPI endpoints | 🔲 planned |

---

## Project layout

```
src/
  pls_archeology/
    parser/       # PL/SQL ingestion → object inventory + dependency edges
    graph/        # networkx knowledge graph
    analysis/     # Anthropic-backed LLM analysis (structured output)
    aggregation/  # reports, scorecards, Mermaid diagrams
    api/          # FastAPI app (later)
tests/
  test_parser/
  test_graph/
  test_analysis/
  test_aggregation/
```
