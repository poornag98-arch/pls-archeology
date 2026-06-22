# pls-archeology — Claude Code Context

## What this project is

A Legacy PL/SQL Documentation & Migration Assistant. It ingests Oracle PL/SQL source files
(`.sql`, `.pks`, `.pkb`) and produces structured documentation, a dependency graph, an
LLM-powered analysis, and a migration scorecard to Postgres.

---

## Layered architecture

Build and test each layer before wiring up the next. The layers are:

### 1. Static parser / extractor (source of truth)
- Ingests raw PL/SQL source files.
- Produces a **structured object inventory**: packages, procedures, functions, triggers,
  types, tables referenced, constants, exceptions.
- Produces a **dependency graph** (who calls whom, who reads/writes which table).
- Tools: `sqlglot` for parsing and Oracle→Postgres transpilation.
- Output: typed Python dataclasses / Pydantic models; persisted to SQLite.

### 2. Knowledge graph
- Objects are **nodes**; call and table-access relationships are **edges**.
- Tool: `networkx`.
- Supports: topological ordering, cycle detection, subgraph extraction, impact analysis.

### 3. LLM analysis layer
- Sits **on top of** the static layer. Receives dependency-resolved context the parser
  already produced; never invents object names, parameters, or call chains.
- Uses the Anthropic SDK with **enforced structured JSON output** (tool use / JSON mode).
- Every LLM call is independently testable against a mock `anthropic.Client`.
- Produces: per-object explanations, migration complexity scores, risk flags.

### 4. Aggregation + UI
- Rolls object-level analysis into a **codebase report** (Markdown / JSON).
- Generates a **migration scorecard** (complexity by schema/package).
- Generates a **Mermaid dependency diagram**.
- FastAPI endpoints expose everything for a future front-end.

---

## Grounding principle

> **The static layer is authoritative. The LLM never fabricates structure.**

The parser runs first and is the only system that reads source files. The LLM receives
pre-validated, dependency-resolved context assembled by the parser and graph layers. If the
parser cannot extract a fact, the LLM does not guess it.

---

## Development conventions

- **Vertical slices with passing tests before moving on.** Each feature is complete (parse →
  model → persist → test) before the next begins.
- **Every LLM call uses enforced structured output.** Use `tool_choice="required"` with a
  typed JSON schema, or Pydantic model validation on the response. No free-text-only calls.
- **Every LLM call is independently testable with a mock client.** Functions that call the
  Anthropic API accept an injected `client` parameter; tests pass a mock that returns
  fixture JSON. No integration tests that hit the live API in the normal test suite.
- `src/` layout: all importable code lives under `src/pls_archeology/`.
- `tests/` mirrors `src/pls_archeology/` layer by layer.

---

## Stack

| Concern | Library |
|---|---|
| PL/SQL parsing & transpilation | `sqlglot` |
| Dependency graph | `networkx` |
| LLM analysis | `anthropic` SDK |
| Persistence | `SQLite` (via stdlib `sqlite3`) |
| Data models | `pydantic` v2 |
| API (later) | `fastapi` + `uvicorn` |
| Tests | `pytest` + `pytest-asyncio` |
| Lint / format | `ruff` |
| Type checking | `mypy --strict` |

---

## Environment

Copy `.env.example` to `.env` and fill in your key before running anything.

```
ANTHROPIC_API_KEY=sk-ant-...
```
