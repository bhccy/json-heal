"""Comment removal without damaging URLs, tags or string content."""

from __future__ import annotations

import pytest

import json_heal


def test_line_comment():
    text = '{"a": 1, // a note\n "b": 2}'
    result = json_heal.heal(text)
    assert result.data == {"a": 1, "b": 2}
    assert "removed_comment" in result.repairs


def test_block_comment():
    text = '{"a": 1, /* block */ "b": 2}'
    result = json_heal.heal(text)
    assert result.data == {"a": 1, "b": 2}
    assert "removed_comment" in result.repairs


def test_hash_comment():
    text = '{\n  # config\n  "a": 1\n}'
    result = json_heal.heal(text)
    assert result.data == {"a": 1}
    assert "removed_comment" in result.repairs


def test_multiple_comments():
    text = """{
      // first
      "a": 1, /* second */
      "b": 2 # third
    }"""
    assert json_heal.loads(text) == {"a": 1, "b": 2}


def test_comment_containing_brackets():
    text = '{"a": 1 /* ] } [[ */, "b": 2}'
    assert json_heal.loads(text) == {"a": 1, "b": 2}


def test_comment_containing_quotes():
    text = "{\"a\": 1, // it's \"quoted\"\n \"b\": 2}"
    assert json_heal.loads(text) == {"a": 1, "b": 2}


def test_comment_between_array_items():
    text = "[1, // one\n 2, /* two */ 3]"
    assert json_heal.loads(text) == [1, 2, 3]


def test_comment_before_the_root_value():
    text = '// generated\n{"a": 1}'
    assert json_heal.loads(text) == {"a": 1}


def test_url_is_not_a_comment():
    text = '{"link": "https://example.com/path"}'
    result = json_heal.heal(text)
    assert result.data == {"link": "https://example.com/path"}
    assert result.repairs == []


def test_hash_inside_string_is_not_a_comment():
    text = '{"tag": "#news", "n": 1}'
    result = json_heal.heal(text)
    assert result.data == {"tag": "#news", "n": 1}
    assert result.repairs == []


def test_comment_at_the_end_of_a_truncated_object():
    text = '{"a": 1, // and then it stopped'
    assert json_heal.loads(text) == {"a": 1}


@pytest.mark.parametrize(
    "text",
    [
        '{"a": "http://x.y/z"}',
        '{"a": "a // b"}',
        '{"a": "#1"}',
        '{"a": "/* keep me */"}',
    ],
)
def test_strings_that_look_like_comments_are_kept(text):
    value = json_heal.loads(text)["a"]
    assert value in {"http://x.y/z", "a // b", "#1", "/* keep me */"}
