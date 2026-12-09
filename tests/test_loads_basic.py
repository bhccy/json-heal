"""Basic parsing behaviour: valid input passes through untouched."""

from __future__ import annotations

import json

import pytest

import json_heal


def test_valid_object_has_no_repairs():
    result = json_heal.heal('{"a": 1, "b": [true, null]}')
    assert result.data == {"a": 1, "b": [True, None]}
    assert result.repairs == []
    assert result.was_repaired is False


def test_valid_array_is_unchanged():
    text = '[1, 2, {"k": "v"}]'
    result = json_heal.heal(text)
    assert result.data == [1, 2, {"k": "v"}]
    assert result.fixed_json == text
    assert result.was_repaired is False


def test_surrounding_whitespace_is_not_a_repair():
    result = json_heal.heal('\n\n  {"a": 1}\t\n')
    assert result.data == {"a": 1}
    assert result.repairs == []


def test_nested_valid_document():
    data = {"users": [{"id": 1, "tags": ["a", "b"]}, {"id": 2, "tags": []}]}
    assert json_heal.loads(json.dumps(data)) == data


def test_unicode_content_is_preserved():
    result = json_heal.heal('{"name": "홍길동", "emoji": "🐍"}')
    assert result.data == {"name": "홍길동", "emoji": "🐍"}
    assert result.repairs == []


def test_top_level_number():
    assert json_heal.loads("42") == 42
    assert json_heal.loads("-3.5e2") == -350.0


def test_top_level_string():
    assert json_heal.loads('"hello"') == "hello"


def test_top_level_literals():
    assert json_heal.loads("true") is True
    assert json_heal.loads("null") is None


def test_duplicate_keys_keep_the_last_value():
    assert json_heal.loads('{"a": 1, "a": 2}') == {"a": 2}


def test_large_integers_keep_precision():
    assert json_heal.loads('{"n": 123456789012345678901234567890}') == {
        "n": 123456789012345678901234567890
    }


def test_strict_mode_parses_valid_json():
    assert json_heal.loads('{"a": 1}', strict=True) == {"a": 1}


def test_strict_mode_raises_on_broken_json():
    with pytest.raises(json.JSONDecodeError):
        json_heal.loads("{'a': 1}", strict=True)


def test_strict_mode_raises_on_wrapped_json():
    with pytest.raises(json.JSONDecodeError):
        json_heal.loads('Here: {"a": 1}', strict=True)


def test_bytes_input_is_rejected():
    with pytest.raises(TypeError):
        json_heal.loads(b'{"a": 1}')


def test_non_text_input_is_rejected():
    with pytest.raises(TypeError):
        json_heal.heal(None)  # type: ignore[arg-type]


def test_empty_input_raises():
    with pytest.raises(json_heal.JSONHealError):
        json_heal.loads("   \n ")


def test_prose_without_json_raises():
    with pytest.raises(json_heal.JSONHealError):
        json_heal.loads("Sorry, I could not generate that for you.")


def test_error_is_a_value_error():
    assert issubclass(json_heal.JSONHealError, ValueError)
    with pytest.raises(ValueError):
        json_heal.heal("")
