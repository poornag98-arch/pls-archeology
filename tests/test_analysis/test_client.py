"""Tests for the LLM client interface."""

import json
import pytest
from pls_archeology.analysis.client import MockLLMClient


def test_mock_returns_canned_for_known_object(mock_client):
    user = "OBJECT: archive_old_orders (PROCEDURE)\nFILE: foo.sql\n─── SOURCE ───\nCREATE PROCEDURE..."
    result = mock_client.complete("sys", user)
    data = json.loads(result)
    assert "purpose" in data
    assert "archive" in data["purpose"].lower()


def test_mock_returns_generic_for_unknown_object(mock_client):
    user = "OBJECT: totally_unknown_proc (PROCEDURE)\n─── SOURCE ───\n..."
    result = mock_client.complete("sys", user)
    data = json.loads(result)
    assert "purpose" in data
    assert isinstance(data["logic_summary"], list)


def test_mock_inject_bad_json_first_call():
    client = MockLLMClient(inject_bad_json={"archive_old_orders"})
    user = "OBJECT: archive_old_orders (PROCEDURE)\n─── SOURCE ───\n..."
    result = client.complete("sys", user)
    assert not _is_valid_json(result)


def test_mock_inject_bad_json_second_call_succeeds():
    client = MockLLMClient(inject_bad_json={"archive_old_orders"})
    user = "OBJECT: archive_old_orders (PROCEDURE)\n─── SOURCE ───\n..."
    client.complete("sys", user)  # first: bad
    result = client.complete("sys", user)  # second: valid
    assert _is_valid_json(result)


def test_mock_always_fail():
    client = MockLLMClient(always_fail={"archive_old_orders"})
    user = "OBJECT: archive_old_orders (PROCEDURE)\n─── SOURCE ───\n..."
    result = client.complete("sys", user)
    assert not _is_valid_json(result)
    result2 = client.complete("sys", user)
    assert not _is_valid_json(result2)


def test_mock_client_is_llm_client_protocol():
    from pls_archeology.analysis.client import LLMClient
    client = MockLLMClient()
    assert isinstance(client, LLMClient)


def _is_valid_json(text: str) -> bool:
    try:
        json.loads(text)
        return True
    except Exception:
        return False
