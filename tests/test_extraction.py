"""Finding one or many JSON documents inside a longer text."""

from __future__ import annotations

import pytest

import json_heal
from json_heal import heal_all


def test_json_code_fence():
    text = 'Sure! Here you go:\n```json\n{"a": 1,}\n```\nLet me know.'
    result = json_heal.heal(text)
    assert result.data == {"a": 1}
    assert "extracted_code_fence" in result.repairs


def test_fence_without_a_language():
    text = "```\n[1, 2]\n```"
    assert json_heal.loads(text) == [1, 2]


def test_fence_with_another_language_tag():
    text = '```javascript\n{"a": true}\n```'
    assert json_heal.loads(text) == {"a": True}


def test_inline_backtick_value():
    text = 'The answer is `{"a": 1}` — anything else?'
    assert json_heal.loads(text) == {"a": 1}


def test_prose_around_a_bare_object():
    text = 'Result: {"ok": true, "n": 3} (end of message)'
    result = json_heal.heal(text)
    assert result.data == {"ok": True, "n": 3}
    assert "stripped_wrapping_text" in result.repairs


def test_braces_inside_prose_strings_do_not_confuse_the_scan():
    text = 'He said {"note": "use {curly} braces"} and left.'
    assert json_heal.loads(text) == {"note": "use {curly} braces"}


def test_extract_all_returns_every_value():
    text = 'First ```json\n{"a": 1}\n``` then {"b": [2, 3,]} and [4].'
    values = json_heal.extract_all(text)
    assert values == [{"a": 1}, {"b": [2, 3]}, [4]]


def test_extract_all_on_multiple_fences():
    text = '```json\n{"a": 1}\n```\ntext\n```json\n[2, 3]\n```'
    assert json_heal.extract_all(text) == [{"a": 1}, [2, 3]]


def test_extract_all_keeps_nested_values_together():
    text = 'Config: {"a": [{"b": 1}, {"c": 2}]}'
    assert json_heal.extract_all(text) == [{"a": [{"b": 1}, {"c": 2}]}]


def test_extract_all_skips_unrecoverable_snippets():
    text = 'Use {placeholder} for now. Config: {"a": 1}'
    values = json_heal.extract_all(text)
    assert {"a": 1} in values


def test_extract_all_returns_empty_list_for_plain_prose():
    assert json_heal.extract_all("No data here, sorry.") == []


def test_extract_all_handles_a_truncated_final_document():
    text = 'One: {"a": 1}\nTwo: {"b": [1, 2'
    assert json_heal.extract_all(text) == [{"a": 1}, {"b": [1, 2]}]


def test_extract_all_on_a_single_document():
    assert json_heal.extract_all('{"a": 1}') == [{"a": 1}]


def test_extract_all_of_a_top_level_list_is_one_value():
    assert json_heal.extract_all("[1, 2, 3]") == [[1, 2, 3]]


def test_extract_all_keeps_document_order():
    text = '{"i": 1} text {"i": 2} text {"i": 3}'
    assert json_heal.extract_all(text) == [{"i": 1}, {"i": 2}, {"i": 3}]


def test_extract_all_ignores_unbalanced_noise():
    text = "noise ] noise } noise [1, 2]"
    assert json_heal.extract_all(text) == [[1, 2]]


def test_heal_all_reports_repairs_per_item():

    text = '```json\n{"a": 1,}\n```\n```json\n{"b": 2}\n```'
    results = heal_all(text)
    assert [r.data for r in results] == [{"a": 1}, {"b": 2}]
    assert results[0].was_repaired is True
    assert results[1].repairs == ["extracted_code_fence"]


def test_broken_fence_is_scanned_internally():
    text = '```json\nNote: {"a": 1}\n```'
    assert json_heal.extract_all(text) == [{"a": 1}]


def test_fence_with_trailing_prose_on_the_same_line():
    text = '```json {"a": 1} ```'
    assert json_heal.extract_all(text) == [{"a": 1}]


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Here:\n```json\n{\n  \"a\": [1,\n    2\n  ]\n}\n```", {"a": [1, 2]}),
        ("```JSON\n{\"a\": 1}\n```", {"a": 1}),
        ("text `[1, 2]` text", [1, 2]),
    ],
)
def test_common_llm_wrappers(text, expected):
    assert json_heal.loads(text) == expected


def test_tilde_code_fence():
    text = 'Here:\n~~~json\n{"a": 1,}\n~~~\nDone [2].'
    result = json_heal.heal(text)
    assert result.data == {"a": 1}
    assert "extracted_code_fence" in result.repairs


def test_tilde_fence_closes_at_its_own_marker():
    text = '~~~\n{"a": 1}\n~~~\nafter [2]'
    assert json_heal.extract_all(text) == [{"a": 1}, [2]]


def test_fence_with_braces_in_prose_before_it():
    text = 'Use {curly} braces:\n```json\n{"a": "{x}"}\n```'
    assert json_heal.extract_all(text) == [{"a": "{x}"}]
