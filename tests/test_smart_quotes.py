"""Curly (“smart”) quotation marks read as the string delimiters they mean."""

from __future__ import annotations

import json

import pytest

import json_heal
from json_heal import RepairCode


def test_curly_double_quotes_delimit_keys_and_values():
    result = json_heal.heal('{\u201cname\u201d: \u201cAlice\u201d, \u201cage\u201d: 30}')
    assert result.data == {"name": "Alice", "age": 30}
    assert result.repairs == [RepairCode.SMART_QUOTES]


def test_curly_single_quotes_delimit_keys_and_values():
    result = json_heal.heal("{\u2018a\u2019: \u2018b\u2019}")
    assert result.data == {"a": "b"}
    assert RepairCode.SMART_QUOTES in result.repairs


def test_german_low_open_quote_is_recognised():
    result = json_heal.heal("{\u201ea\u201c: 1}")
    assert result.data == {"a": 1}
    assert RepairCode.SMART_QUOTES in result.repairs


@pytest.mark.parametrize(
    "text,expected",
    [
        # A curly string keeps structural characters as content.
        ("{\u201ca\u201d: \u201c[1] {x: 2}\u201d}", {"a": "[1] {x: 2}"}),
        # Straight quotes inside a curly string are just characters.
        ('{\u201ca\u201d: \u201che said "hi"\u201d}', {"a": 'he said "hi"'}),
        # A nested curly quote of the same width does not end the string.
        (
            "{\u201cq\u201d: \u201cHe said \u201chello\u201d to me\u201d}",
            {"q": "He said \u201chello\u201d to me"},
        ),
        # Curly strings come from prose: backslashes stay backslashes.
        (
            "{\u201cpath\u201d: \u201cC:\\temp\\new\u201d}",
            {"path": "C:\\temp\\new"},
        ),
        # A curly apostrophe inside a bare word is not a quote.
        ("{note: it\u2019s fine}", {"note": "it\u2019s"}),
    ],
)
def test_curly_content_is_preserved(text, expected):
    result = json_heal.heal(text)
    assert result.data == expected
    assert json.loads(result.fixed_json) == expected


def test_curly_quotes_inside_a_fence_are_extracted():
    text = "Answer:\n```json\n{\u201ca\u201d: [1, 2,], \u201cb\u201d: \u201cx\u201d}\n```\n"
    assert json_heal.extract_all(text) == [{"a": [1, 2], "b": "x"}]


def test_curly_quoted_scalar_at_top_level():
    result = json_heal.heal("\u201chi\u201d")
    assert result.data == "hi"
    assert RepairCode.SMART_QUOTES in result.repairs


def test_unterminated_curly_string_is_closed():
    result = json_heal.heal("{\u201ca\u201d: \u201cnever ends")
    assert result.data["a"].startswith("never ends")
    assert "unterminated_string" in result.repairs


def test_opening_mark_also_closes_when_no_real_closer_exists():
    # “a“ has no ” at all: any mark of the same width ends the string.
    result = json_heal.heal("{\u201ca\u201c: 1}")
    assert result.data == {"a": 1}


def test_prose_apostrophe_does_not_hide_the_document():
    result = json_heal.heal("It\u2019s ready: {\u201ca\u201d: 1}")
    assert result.data == {"a": 1}
    assert "stripped_wrapping_text" in result.repairs


def test_straight_quoted_json_is_untouched():
    text = '{"a": "b", "c": [1, 2]}'
    result = json_heal.heal(text)
    assert result.repairs == []
    assert result.fixed_json == text


def test_curly_quotes_round_trip_through_the_report():
    result = json_heal.heal("{\u201ck\u201d: \u201cv\u201d}")
    assert result.was_repaired is True
    assert json.loads(result.fixed_json) == {"k": "v"}
