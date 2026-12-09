"""Structural repairs: commas, brackets, empty containers."""

from __future__ import annotations

import json

import pytest

import json_heal


@pytest.mark.parametrize(
    "text,expected",
    [
        ('{"a": 1,}', {"a": 1}),
        ('{"a": 1, "b": 2  ,  }', {"a": 1, "b": 2}),
        ("[1, 2,]", [1, 2]),
        ("[[1,],]", [[1]]),
        ('{"a": [1, 2,], "b": {"c": 3,},}', {"a": [1, 2], "b": {"c": 3}}),
        ('{"a": {"b": [1,],},}', {"a": {"b": [1]}}),
    ],
)
def test_trailing_commas(text, expected):
    result = json_heal.heal(text)
    assert result.data == expected
    assert "trailing_comma" in result.repairs


@pytest.mark.parametrize(
    "text,expected",
    [
        ('{"a": 1 "b": 2}', {"a": 1, "b": 2}),
        ('{"a": 1 "b": 2 "c": 3}', {"a": 1, "b": 2, "c": 3}),
        ('{"a": 1\n"b": 2}', {"a": 1, "b": 2}),
        ("[1 2 3]", [1, 2, 3]),
        ('[{"a": 1} {"b": 2}]', [{"a": 1}, {"b": 2}]),
        ('{"a": [1 2], "b": {"c": 1 "d": 2}}', {"a": [1, 2], "b": {"c": 1, "d": 2}}),
    ],
)
def test_missing_commas(text, expected):
    result = json_heal.heal(text)
    assert result.data == expected
    assert "missing_comma" in result.repairs


@pytest.mark.parametrize(
    "text,expected",
    [
        ("[,1,2]", [1, 2]),
        ("[1,,2]", [1, 2]),
        ("[1,2,,]", [1, 2]),
        ("{,}", {}),
        ('{,"a": 1}', {"a": 1}),
        ('{"a": 1,,"b": 2}', {"a": 1, "b": 2}),
    ],
)
def test_stray_commas(text, expected):
    result = json_heal.heal(text)
    assert result.data == expected
    assert "stray_comma" in result.repairs


def test_empty_containers_are_valid():
    assert json_heal.loads("{}") == {}
    assert json_heal.loads("[]") == []
    assert json_heal.loads('{"a": {}, "b": []}') == {"a": {}, "b": []}


def test_extra_closing_bracket_is_ignored():
    result = json_heal.heal("[1, 2]]")
    assert result.data == [1, 2]
    assert result.repairs  # something was noted


def test_two_objects_in_a_row_returns_the_first():
    result = json_heal.heal('{"a": 1} {"b": 2}')
    assert result.data == {"a": 1}
    assert "stripped_wrapping_text" in result.repairs


def test_repairs_are_unique_and_ordered():
    result = json_heal.heal("{'a': 1, 'b': 2,}")
    assert result.repairs == ["single_quoted_string", "trailing_comma"]


def test_fixed_json_is_always_valid_json():
    sources = [
        '{"a": 1,}',
        "[1, 2,]",
        "{'a': 'b'}",
        "{a: 1}",
        '{"a": 1 "b": 2}',
        '{"a": [1, 2',
        '{name: "alice"}',
    ]
    for source in sources:
        fixed = json_heal.heal(source).fixed_json
        assert json.loads(fixed) == json_heal.loads(source)


def test_whitespace_only_lines_between_items():
    text = '{\n  "a": 1\n\n  ,\n\n  "b": 2\n}'
    assert json_heal.loads(text) == {"a": 1, "b": 2}
