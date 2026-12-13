"""Python/JS literals, unquoted keys, numbers and bare words."""

from __future__ import annotations

import math

import pytest

import json_heal


def test_python_literals():
    result = json_heal.heal('{"a": True, "b": False, "c": None}')
    assert result.data == {"a": True, "b": False, "c": None}
    assert "normalized_literal" in result.repairs


def test_json_literals_need_no_repair():
    result = json_heal.heal('{"a": true, "b": false, "c": null}')
    assert result.data == {"a": True, "b": False, "c": None}
    assert result.repairs == []


def test_undefined_becomes_none():
    result = json_heal.heal('{"a": undefined}')
    assert result.data == {"a": None}
    assert "normalized_literal" in result.repairs


def test_nan_and_infinity():
    data = json_heal.loads('{"nan": NaN, "inf": Infinity, "ninf": -Infinity}')
    assert math.isnan(data["nan"])
    assert data["inf"] == math.inf
    assert data["ninf"] == -math.inf


def test_unquoted_keys():
    result = json_heal.heal('{name: "alice", age_1: 30}')
    assert result.data == {"name": "alice", "age_1": 30}
    assert "unquoted_key" in result.repairs


def test_unquoted_keys_at_every_level():
    text = "{outer: {inner: [1, {deep: ok}]}}"
    assert json_heal.loads(text) == {"outer": {"inner": [1, {"deep": "ok"}]}}


def test_unquoted_key_with_dots_and_dashes():
    assert json_heal.loads("{a.b: 1, c-d: 2}") == {"a.b": 1, "c-d": 2}


def test_quoted_keys_are_untouched():
    result = json_heal.heal('{"user name": 1}')
    assert result.data == {"user name": 1}
    assert result.repairs == []


def test_bare_word_value_becomes_a_string():
    result = json_heal.heal('{status: ok}')
    assert result.data == {"status": "ok"}
    assert "unquoted_string" in result.repairs


@pytest.mark.parametrize(
    "text,expected",
    [
        ("[0, -0, 12, -3]", [0, 0, 12, -3]),
        ("[1.5, -2.25, 1e3, 2E-2]", [1.5, -2.25, 1000.0, 0.02]),
    ],
)
def test_numbers(text, expected):
    assert json_heal.loads(text) == expected


@pytest.mark.parametrize("text,expected", [("01", 1), (".5", 0.5), ("+3", 3), ("1.", 1.0)])
def test_non_json_numbers_are_normalized(text, expected):
    result = json_heal.heal("[%s]" % text)
    assert result.data == [expected]


def test_underscored_numbers_are_normalized():
    result = json_heal.heal('{"budget": 1_000_000}')
    assert result.data == {"budget": 1000000}
    assert "normalized_literal" in result.repairs


@pytest.mark.parametrize(
    "text,expected",
    [
        ("[0x10, 0X20, -0x1a, +0xFF]", [16, 32, -26, 255]),
        ("[0b101, 0B1110, -0b11]", [5, 14, -3]),
        ("[0o77, 0O12, -0o7]", [63, 10, -7]),
        ("[0xdead_beef, 0b1010_0101]", [3735928559, 165]),
        ('{"mask": 0x0F, "flags": 0b101}', {"mask": 15, "flags": 5}),
    ],
)
def test_non_decimal_integer_literals_are_normalized(text, expected):
    result = json_heal.heal(text)
    assert result.data == expected
    assert "normalized_literal" in result.repairs


def test_literal_after_unquoted_key_without_comma():
    assert json_heal.loads("{a: True b: None}") == {"a": True, "b": None}


def test_upper_case_literals_inside_arrays():
    assert json_heal.loads("[True, False, None, undefined]") == [True, False, None, None]


def test_key_without_a_value_is_dropped():
    result = json_heal.heal('{"a": 1, "b"}')
    assert result.data == {"a": 1}
    assert "dropped_incomplete_key" in result.repairs


def test_key_with_empty_value_gets_null():
    result = json_heal.heal('{"a": 1, "b": }')
    assert result.data == {"a": 1, "b": None}
    assert "inserted_null" in result.repairs
