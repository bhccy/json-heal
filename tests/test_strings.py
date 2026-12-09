"""String handling: quotes, escapes, control characters, URLs and #tags."""

from __future__ import annotations

import json

import pytest

import json_heal


def test_single_quoted_strings():
    result = json_heal.heal("{'a': 'b'}")
    assert result.data == {"a": "b"}
    assert "single_quoted_string" in result.repairs


def test_escaped_apostrophe_inside_single_quotes():
    assert json_heal.loads(r"{'a': 'it\'s ok'}") == {"a": "it's ok"}


def test_apostrophe_inside_double_quotes_is_fine():
    assert json_heal.loads('{"a": "it\'s ok"}') == {"a": "it's ok"}


def test_double_quote_inside_single_quotes():
    text = "{'say': 'he said \"hi\"'}"
    assert json_heal.loads(text) == {"say": 'he said "hi"'}


def test_escaped_double_quote_inside_double_quotes():
    assert json_heal.loads(r'{"a": "say \"hi\""}') == {"a": 'say "hi"'}


@pytest.mark.parametrize(
    "text,expected",
    [
        ('{"url": "https://example.com/a/b?x=1&y=2"}', "https://example.com/a/b?x=1&y=2"),
        ('{"tag": "#hashtag"}', "#hashtag"),
        ("{'url': 'https://example.com/#anchor'}", "https://example.com/#anchor"),
        ("{url: 'http://x.io/#frag', n: 1}", "http://x.io/#frag"),
    ],
)
def test_urls_and_hash_tags_survive_comments_removal(text, expected):
    key = "url" if "url" in text else "tag"
    assert json_heal.loads(text)[key] == expected


def test_url_in_a_broken_document_is_not_treated_as_a_comment():
    text = "{name: 'daily', link: 'https://news.site/post/1#top',}"
    data = json_heal.loads(text)
    assert data["link"] == "https://news.site/post/1#top"


def test_raw_newline_inside_a_string_is_escaped():
    result = json_heal.heal('{"a": "line1\nline2"}')
    assert result.data == {"a": "line1\nline2"}
    assert "escaped_control_character" in result.repairs
    assert json.loads(result.fixed_json)["a"] == "line1\nline2"


def test_raw_tab_and_carriage_return_are_escaped():
    text = '{"a": "x\ty\rz"}'
    result = json_heal.heal(text)
    assert result.data == {"a": "x\ty\rz"}
    assert "escaped_control_character" in result.repairs


def test_unicode_escape_is_decoded():
    assert json_heal.loads(r'{"a": "\u0041\u00e9"}') == {"a": "Aé"}


def test_surrogate_pair_is_decoded():
    assert json_heal.loads(r'{"a": "\ud83d\ude00"}') == {"a": "😀"}


def test_lone_surrogate_is_replaced():
    # Single quotes keep this out of the strict json.loads fast path.
    result = json_heal.heal(r"{'a': '\ud83d',}")
    assert result.data["a"] == "\ufffd"
    assert "invalid_escape" in result.repairs


def test_unknown_escape_is_preserved_as_text():
    result = json_heal.heal(r'{"a": "50\% off"}')
    assert result.data == {"a": "50% off"}
    assert "invalid_escape" in result.repairs


def test_backslashes_round_trip():
    text = r'{"path": "C:\\temp\\new"}'
    assert json_heal.loads(text) == {"path": "C:\\temp\\new"}


def test_unterminated_string_is_closed():
    result = json_heal.heal('{"a": "never ends')
    assert result.data == {"a": "never ends"}
    assert "unterminated_string" in result.repairs


def test_unterminated_top_level_string_is_closed():
    result = json_heal.heal('"just text')
    assert result.data == "just text"
    assert "unterminated_string" in result.repairs


def test_brackets_inside_strings_do_not_close_containers():
    text = '{"a": "]}", "b": "[{"}'
    result = json_heal.heal(text)
    assert result.data == {"a": "]}", "b": "[{"}
    assert result.repairs == []


def test_comment_markers_inside_strings_are_kept():
    text = '{"a": "// not a comment", "b": "/* nope */", "c": "#1"}'
    assert json_heal.loads(text) == {
        "a": "// not a comment",
        "b": "/* nope */",
        "c": "#1",
    }


def test_empty_string_values():
    assert json_heal.loads('{"a": "", \'b\': \'\'}') == {"a": "", "b": ""}


def test_string_with_windows_path_after_single_quote_repair():
    text = r"{'path': 'C:\\Users\\me'}"
    assert json_heal.loads(text) == {"path": "C:\\Users\\me"}


@pytest.mark.parametrize(
    "value",
    ["a\tb", "line1\nline2", "quote \" inside", "back\\slash", "unicode é😀", ""],
)
def test_string_values_round_trip_through_fixed_json(value):
    result = json_heal.heal(json.dumps({"k": value}, ensure_ascii=True)[:-1] + ",}")
    assert json.loads(result.fixed_json) == {"k": value}
