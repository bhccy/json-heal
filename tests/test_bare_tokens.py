"""Bare (unquoted) keys and values: apostrophes, URLs, times, multi-word keys."""

from __future__ import annotations

import pytest

import json_heal


@pytest.mark.parametrize(
    "text,expected",
    [
        ("{note: it's fine}", {"note": "it's"}),
        ("{msg: don't panic}", {"msg": "don't"}),
        ("{name: O'Brien}", {"name": "O'Brien"}),
    ],
)
def test_apostrophe_inside_a_bare_value(text, expected):
    result = json_heal.heal(text)
    assert result.data == expected
    assert "unquoted_string" in result.repairs


@pytest.mark.parametrize(
    "text,expected",
    [
        ("{link: http://example.com}", {"link": "http://example.com"}),
        (
            "{link: http://example.com/a?b=1#top}",
            {"link": "http://example.com/a?b=1#top"},
        ),
        ("{link: https://x.io/#frag, n: 1}", {"link": "https://x.io/#frag", "n": 1}),
    ],
)
def test_bare_url_is_not_cut_at_the_slashes(text, expected):
    result = json_heal.heal(text)
    assert result.data == expected


def test_comment_after_a_bare_value_is_still_removed():
    result = json_heal.heal("{a: 1 // note\n}")
    assert result.data == {"a": 1}
    assert "removed_comment" in result.repairs


def test_colon_inside_a_bare_value_is_kept():
    assert json_heal.loads("{time: 12:30}") == {"time": "12:30"}


def test_multi_word_bare_key():
    result = json_heal.heal('{first name: "Kim", age: 3}')
    assert result.data == {"first name": "Kim", "age": 3}
    assert result.repairs == ["unquoted_key"]


def test_multi_word_bare_key_with_colon_glued():
    assert json_heal.loads("{user name:kim, id: 7}") == {"user name": "kim", "id": 7}


def test_multi_word_bare_key_does_not_join_across_lines():
    # A newline between two bare words is a missing comma, not one long key.
    result = json_heal.heal('{a: 1\n"b": 2}')
    assert result.data == {"a": 1, "b": 2}
    assert "missing_comma" in result.repairs


def test_bare_key_with_trailing_space_before_colon():
    assert json_heal.loads("{name : 1}") == {"name": 1}


def test_quoted_string_after_a_bare_word_still_ends_the_token():
    result = json_heal.heal("{a: b 'c'}")
    assert result.data["a"] == "b"
    assert result.data != {"a": "b 'c'"}


def test_dash_and_dot_keys_are_unchanged():
    assert json_heal.loads("{a.b: 1, c-d: 2}") == {"a.b": 1, "c-d": 2}
