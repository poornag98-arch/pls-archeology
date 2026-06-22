"""
LLMClient Protocol + two implementations.

AnthropicLLMClient — real SDK calls with tool_choice=required (enforced JSON).
MockLLMClient      — canned responses; zero API calls; safe for CI.
"""

from __future__ import annotations

import json
import re
import time
from typing import Protocol, runtime_checkable

from .models import AnalysisError

# ── Tool definition (enforces structured output) ──────────────────────────────

ANALYSIS_TOOL: dict = {
    "name": "analyze_plsql_object",
    "description": "Produce structured documentation for a PL/SQL object.",
    "input_schema": {
        "type": "object",
        "required": [
            "purpose", "inputs", "outputs", "side_effects",
            "tables_touched", "logic_summary",
            "migration_risk_flags", "candidate_tests",
        ],
        "properties": {
            "purpose": {"type": "string"},
            "inputs":  {"type": "array", "items": {"type": "string"}},
            "outputs": {"type": "array", "items": {"type": "string"}},
            "side_effects": {"type": "array", "items": {"type": "string"}},
            "tables_touched": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["table_name", "access"],
                    "properties": {
                        "table_name": {"type": "string"},
                        "access": {
                            "type": "string",
                            "enum": ["read", "write", "read_write"],
                        },
                    },
                },
            },
            "logic_summary":        {"type": "array", "items": {"type": "string"}},
            "migration_risk_flags": {"type": "array", "items": {"type": "string"}},
            "candidate_tests":      {"type": "array", "items": {"type": "string"}},
        },
    },
}


# ── Protocol ──────────────────────────────────────────────────────────────────

@runtime_checkable
class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str:
        """Return a JSON string conforming to the analysis tool schema."""
        ...


# ── Real client ───────────────────────────────────────────────────────────────

class AnthropicLLMClient:
    def __init__(self, api_key: str | None = None, model: str = "claude-sonnet-4-6"):
        import anthropic  # lazy import so tests never need the real SDK installed
        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model

    def complete(self, system: str, user: str) -> str:
        delays = [1, 4]
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                response = self._client.messages.create(
                    model=self._model,
                    max_tokens=4096,
                    system=system,
                    messages=[{"role": "user", "content": user}],
                    tools=[ANALYSIS_TOOL],
                    tool_choice={"type": "tool", "name": "analyze_plsql_object"},
                )
                for block in response.content:
                    if block.type == "tool_use" and block.name == "analyze_plsql_object":
                        return json.dumps(block.input)
                raise AnalysisError("No tool_use block in response", str(response))
            except (
                self._anthropic.RateLimitError,
                self._anthropic.InternalServerError,
            ) as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(delays[attempt])
            except self._anthropic.APIError as exc:
                raise AnalysisError(f"Anthropic API error: {exc}") from exc
        raise AnalysisError("Max retries exceeded") from last_exc


# ── Mock client ───────────────────────────────────────────────────────────────

_GENERIC_RESPONSE = json.dumps({
    "purpose": "Implements business logic as part of the order management system.",
    "inputs": ["See parameter list in source."],
    "outputs": ["See return type or OUT parameters."],
    "side_effects": ["May perform DML on related tables."],
    "tables_touched": [],
    "logic_summary": [
        "1. Validate inputs.",
        "2. Execute core business logic.",
        "3. Return result or raise application error.",
    ],
    "migration_risk_flags": [
        "Review Oracle-specific constructs before migrating to PostgreSQL.",
    ],
    "candidate_tests": [
        "Test with valid inputs.",
        "Test edge cases and error paths.",
    ],
})

_OBJECT_RE = re.compile(r"OBJECT:\s+([\w.]+)", re.IGNORECASE)


class MockLLMClient:
    """
    Returns canned JSON responses keyed by object label.

    Parameters
    ----------
    responses : dict mapping object label → JSON string
    inject_bad_json : set of object labels for which the FIRST call returns
        invalid JSON (simulating a parse failure); the second call (retry)
        returns the valid canned response so the retry path is exercised.
    always_fail : set of object labels that return bad JSON on every call,
        driving the AnalysisError path.
    """

    def __init__(
        self,
        responses: dict[str, str] | None = None,
        inject_bad_json: set[str] | None = None,
        always_fail: set[str] | None = None,
    ) -> None:
        self._responses = responses or {}
        self._inject_bad_json = inject_bad_json or set()
        self._always_fail = always_fail or set()
        self._call_counts: dict[str, int] = {}

    def complete(self, system: str, user: str) -> str:
        label = self._extract_label(user)
        count = self._call_counts.get(label, 0) + 1
        self._call_counts[label] = count

        if label in self._always_fail:
            return "NOT_VALID_JSON {{{"

        if label in self._inject_bad_json and count == 1:
            return "NOT_VALID_JSON {{{"

        return self._responses.get(label, _GENERIC_RESPONSE)

    @staticmethod
    def _extract_label(user: str) -> str:
        m = _OBJECT_RE.search(user)
        return m.group(1).lower() if m else "unknown"
