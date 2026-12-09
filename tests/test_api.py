"""Public API surface: HealResult, repair codes, versions, helpers."""

from __future__ import annotations

import json

import pytest

import json_heal
from json_heal import HealResult, RepairCode


def test_heal_returns_a_heal_result():
    result = json_heal.heal('{"a": 1}')
    assert isinstance(result, HealResult)
    assert result.data == {"a": 1}
    assert isinstance(result.fixed_json, str)
    assert isinstance(result.repairs, list)


def test_heal_result_keeps_the_original_text():
    source = 'oops {"a": 1,}'
    assert json_heal.heal(source).original == source


def test_was_repaired_flag():
    assert json_heal.heal('{"a": 1}').was_repaired is False
    assert json_heal.heal('{"a": 1,}').was_repaired is True


def test_repr_is_compact():
    text = repr(json_heal.heal('{"a": 1,}'))
    assert "HealResult" in text
    assert "trailing_comma" in text


def test_fixed_json_parses_back_to_the_same_data():
    samples = [
        '{"a": 1, "b": [2, 3,]}',
        "{a: 'b'}",
        '{"text": "line\\nbreak"}',
        "[1 2 3]",
        '{"n": None}',
    ]
    for sample in samples:
        result = json_heal.heal(sample)
        assert json.loads(result.fixed_json) == result.data


def test_version_is_exposed():
    assert json_heal.__version__ == "0.1.0"


def test_all_starts_with_the_version():
    assert "__version__" in json_heal.__all__
    for name in json_heal.__all__:
        assert hasattr(json_heal, name)


def test_repair_codes_are_unique_strings():
    codes = [
        value
        for name, value in vars(RepairCode).items()
        if not name.startswith("_")
    ]
    assert len(codes) == len(set(codes))
    assert all(isinstance(code, str) for code in codes)


def test_repair_codes_match_what_heal_reports():
    result = json_heal.heal("{'a': 1,}")
    assert RepairCode.SINGLE_QUOTED_STRING in result.repairs
    assert RepairCode.TRAILING_COMMA in result.repairs


def test_strict_is_keyword_only():
    with pytest.raises(TypeError):
        json_heal.loads('{"a": 1}', True)  # type: ignore[misc]


def test_loads_matches_heal_data():
    text = '```json\n{"a": [1, 2,]}\n```'
    assert json_heal.loads(text) == json_heal.heal(text).data


def test_heal_all_on_a_single_document():
    results = json_heal.heal_all('{"a": 1}')
    assert len(results) == 1
    assert results[0].data == {"a": 1}
    assert results[0].was_repaired is False


def test_extract_all_rejects_bytes():
    with pytest.raises(TypeError):
        json_heal.extract_all(b'{"a": 1}')  # type: ignore[arg-type]


def test_parser_is_exported_for_advanced_use():
    parser = json_heal.Parser('{"a": 1,}')
    assert parser.parse() == {"a": 1}
    assert "trailing_comma" in parser.repairs


def test_module_can_be_run_as_script():
    import runpy

    with pytest.raises(SystemExit):
        runpy.run_module("json_heal", run_name="__main__")
