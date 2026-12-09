"""Token-limit truncation: the document stops in the middle and must be closed."""

from __future__ import annotations

import json

import pytest

import json_heal


def test_truncated_string_in_object():
    result = json_heal.heal('{"name": "alice", "bio": "hello wor')
    assert result.data == {"name": "alice", "bio": "hello wor"}
    assert "unterminated_string" in result.repairs
    assert "closed_truncated_json" in result.repairs


def test_truncated_array():
    result = json_heal.heal("[1, 2, 3")
    assert result.data == [1, 2, 3]
    assert "closed_truncated_json" in result.repairs


def test_truncated_object():
    result = json_heal.heal('{"a": 1, "b": 2')
    assert result.data == {"a": 1, "b": 2}


def test_truncated_after_colon_drops_the_key():
    result = json_heal.heal('{"a": 1, "b":')
    assert result.data == {"a": 1}
    assert "dropped_incomplete_key" in result.repairs


def test_truncated_after_comma():
    result = json_heal.heal('{"a": 1,')
    assert result.data == {"a": 1}


def test_truncated_list_after_comma():
    result = json_heal.heal("[1, 2,")
    assert result.data == [1, 2]


def test_truncated_in_nested_structures():
    text = '{"a": [1, {"b": [2, 3, {"c": "x'
    result = json_heal.heal(text)
    assert result.data == {"a": [1, {"b": [2, 3, {"c": "x"}]}]}


def test_truncated_number_is_kept():
    assert json_heal.loads('{"a": 12') == {"a": 12}


def test_truncated_literal_becomes_a_string():
    result = json_heal.heal('{"a": tru')
    assert result.data == {"a": "tru"}
    assert "unquoted_string" in result.repairs


def test_truncated_unicode_escape():
    result = json_heal.heal('{"a": "caf\\u00e9')
    assert result.data == {"a": "café"}


def test_truncated_fence_body():
    text = 'Output:\n```json\n{"a": [1, 2'
    assert json_heal.loads(text) == {"a": [1, 2]}


@pytest.mark.parametrize(
    "text,expected",
    [
        ("{", {}),
        ("[", []),
        ('{"a"', {}),
        ('{"a":', {}),
        ('{"a": [', {"a": []}),
        ("[[[", [[[]]]),
    ],
)
def test_bare_openers_are_closed(text, expected):
    assert json_heal.loads(text) == expected


def test_truncated_realistic_llm_answer():
    text = (
        "Here is the analysis you asked for:\n\n"
        "```json\n"
        "{\n"
        '  "summary": "The market grew 12% year over year",\n'
        '  "risks": ["supply chain", "regulation"],\n'
        '  "scores": {"growth": 8, "risk": 3\n'
    )
    result = json_heal.heal(text)
    assert result.data["summary"].startswith("The market grew")
    assert result.data["risks"] == ["supply chain", "regulation"]
    assert result.data["scores"] == {"growth": 8, "risk": 3}
    assert "extracted_code_fence" in result.repairs


@pytest.mark.parametrize(
    "text",
    [
        '{a: 1, b: [2, 3, {c: "x',
        "[1,2,3,",
        '{"k": "v"',
        "{'a': 'b',",
    ],
)
def test_fixed_json_round_trips_after_truncation(text):
    result = json_heal.heal(text)
    assert json.loads(result.fixed_json) == result.data


def test_deep_nesting_does_not_crash():
    depth = 60
    text = "[" * depth + "1" + "]" * depth
    data = json_heal.loads(text)
    for _ in range(depth):
        data = data[0]
    assert data == 1


def test_absurd_nesting_raises_cleanly():
    # Unbalanced so that the tolerant parser (not json.loads) handles it.
    text = "[" * 500 + "1" + "]" * 499
    with pytest.raises(json_heal.JSONHealError):
        json_heal.loads(text)
