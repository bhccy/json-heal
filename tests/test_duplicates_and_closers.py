"""Repeated object keys and mismatched closing marks."""

from __future__ import annotations

import json

import pytest

import json_heal
from json_heal import RepairCode


# ---------------------------------------------------------------- duplicate keys


def test_duplicate_key_in_valid_json_is_reported():
    result = json_heal.heal('{"a": 1, "a": 2}')
    assert result.data == {"a": 2}
    assert result.repairs == [RepairCode.DUPLICATE_KEY]
    assert result.duplicate_keys == ["a"]
    assert result.was_repaired is True


def test_duplicate_key_keeps_the_last_value():
    assert json_heal.loads('{"a": 1, "b": 0, "a": 2}') == {"a": 2, "b": 0}


def test_nested_duplicate_key_is_reported():
    result = json_heal.heal('{"outer": {"b": 1, "b": 2}, "c": 3}')
    assert result.data == {"outer": {"b": 2}, "c": 3}
    assert result.duplicate_keys == ["b"]
    assert json.loads(result.fixed_json) == result.data


def test_duplicate_key_is_listed_once_for_three_values():
    result = json_heal.heal('{"a": 1, "a": 2, "a": 3}')
    assert result.data == {"a": 3}
    assert result.duplicate_keys == ["a"]


def test_several_duplicate_keys_keep_their_order():
    result = json_heal.heal('{"a": 1, "a": 2, "b": 1, "b": 2}')
    assert result.duplicate_keys == ["a", "b"]


def test_clean_document_has_no_duplicate_keys():
    result = json_heal.heal('{"a": 1, "b": {"c": 2}}')
    assert result.duplicate_keys == []
    assert result.repairs == []


def test_duplicate_key_is_reported_in_a_tolerant_parse_too():
    result = json_heal.heal("{'a': 1, 'a': 2}")
    assert result.data == {"a": 2}
    assert RepairCode.SINGLE_QUOTED_STRING in result.repairs
    assert RepairCode.DUPLICATE_KEY in result.repairs
    assert result.duplicate_keys == ["a"]


def test_heal_all_reports_duplicates_per_document():
    results = json_heal.heal_all('{"x": {"k": 1, "k": 2}} and {"y": 1, "y": 2}')
    assert [r.duplicate_keys for r in results] == [["k"], ["y"]]


def test_duplicate_key_repair_code_is_exported():
    assert RepairCode.DUPLICATE_KEY == "duplicate_key"


# ------------------------------------------------------------- mismatched closers


@pytest.mark.parametrize(
    "text,expected",
    [
        ('{"a": 1]', {"a": 1}),
        ("[1, 2}", [1, 2]),
        ('{"a": [1, 2}]', {"a": [1, 2]}),
        ('{"a": 1, "b": 2]', {"a": 1, "b": 2}),
    ],
)
def test_wrong_closing_mark_ends_the_container(text, expected):
    result = json_heal.heal(text)
    assert result.data == expected
    assert result.repairs == [RepairCode.MISMATCHED_CLOSER]


def test_wrong_closing_mark_is_not_reported_as_a_missing_comma():
    result = json_heal.heal('{"a": 1]')
    assert "missing_comma" not in result.repairs
    assert "closed_truncated_json" not in result.repairs


def test_wrong_closing_mark_keeps_the_rest_of_the_document():
    result = json_heal.heal('{"a": 1] and then {"b": 2}')
    assert result.data == {"a": 1}
    assert RepairCode.MISMATCHED_CLOSER in result.repairs


def test_mismatched_closer_repair_code_is_exported():
    assert RepairCode.MISMATCHED_CLOSER == "mismatched_closer"
