"""Command line interface tests (run in a child process)."""

from __future__ import annotations

import json

import pytest


def test_stdin_default(cli):
    proc = cli([], '{"a": 1,}')
    assert proc.returncode == 0
    assert json.loads(proc.stdout) == {"a": 1}


def test_file_argument(cli, tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{'a': 1,}", encoding="utf-8")
    proc = cli([str(path)])
    assert proc.returncode == 0
    assert json.loads(proc.stdout) == {"a": 1}


def test_dash_means_stdin(cli):
    proc = cli(["-"], "[1, 2,]")
    assert proc.returncode == 0
    assert json.loads(proc.stdout) == [1, 2]


def test_missing_file_exits_2(cli):
    proc = cli(["/nonexistent/definitely/missing.json"])
    assert proc.returncode == 2
    assert "cannot read" in proc.stderr


def test_empty_stdin_exits_2(cli):
    proc = cli([], "   \n")
    assert proc.returncode == 2
    assert "empty" in proc.stderr


def test_check_accepts_valid_json(cli):
    proc = cli(["--check"], '{"a": 1}')
    assert proc.returncode == 0
    assert "ok" in proc.stderr
    assert proc.stdout == ""


def test_check_flags_repairable_json(cli):
    proc = cli(["--check"], '{"a": 1,}')
    assert proc.returncode == 1
    assert "needs repair" in proc.stderr


def test_check_flags_unrecoverable_input(cli):
    proc = cli(["--check"], "nothing here")
    assert proc.returncode == 2


def test_check_report_lists_repairs(cli):
    proc = cli(["--check", "--report"], "{'a': 1,}")
    assert proc.returncode == 1
    assert "single_quoted_string" in proc.stderr


def test_report_prints_repairs_to_stderr(cli):
    proc = cli(["--report"], '{"a": 1,}')
    assert proc.returncode == 0
    assert "trailing_comma" in proc.stderr
    assert json.loads(proc.stdout) == {"a": 1}


def test_report_says_no_repairs_for_valid_json(cli):
    proc = cli(["--report"], '{"a": 1}')
    assert "no repairs needed" in proc.stderr


def test_extract_all(cli):
    text = 'Here: ```json\n{"a": 1}\n``` and [2, 3,]'
    proc = cli(["--extract-all"], text)
    assert proc.returncode == 0
    assert json.loads(proc.stdout) == [{"a": 1}, [2, 3]]


def test_extract_all_with_nothing_found(cli):
    proc = cli(["--extract-all"], "just words")
    assert proc.returncode == 2
    assert "no JSON value found" in proc.stderr


def test_indent_zero_is_compact(cli):
    proc = cli(["--indent", "0"], '{"a": [1, 2]}')
    assert proc.stdout.strip() == '{"a":[1,2]}'


def test_invalid_input_exits_2(cli):
    proc = cli([], "plain prose only")
    assert proc.returncode == 2
    assert "json-heal:" in proc.stderr


def test_version(cli):
    import json_heal

    proc = cli(["--version"])
    assert proc.returncode == 0
    assert json_heal.__version__ in proc.stdout


def test_help_mentions_options(cli):
    proc = cli(["--help"])
    assert proc.returncode == 0
    for flag in ("--check", "--report", "--extract-all"):
        assert flag in proc.stdout


def test_unicode_round_trip_through_cli(cli):
    proc = cli([], '{"name": "김철수", "tag": "#한국"}')
    assert proc.returncode == 0
    assert json.loads(proc.stdout) == {"name": "김철수", "tag": "#한국"}


def test_output_writes_a_file(cli, tmp_path):
    target = tmp_path / "fixed.json"
    proc = cli(["-o", str(target)], "{'a': 1,}")
    assert proc.returncode == 0
    assert proc.stdout == ""
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}


def test_output_with_extract_all(cli, tmp_path):
    target = tmp_path / "many.json"
    proc = cli(["--extract-all", "--indent", "0", "-o", str(target)], 'A {"a": 1} B [2]')
    assert proc.returncode == 0
    assert json.loads(target.read_text(encoding="utf-8")) == [{"a": 1}, [2]]


def test_output_to_an_unwritable_path_exits_2(cli, tmp_path):
    proc = cli(["-o", str(tmp_path / "missing-dir" / "out.json")], '{"a": 1}')
    assert proc.returncode == 2
    assert "cannot write" in proc.stderr


def test_check_refuses_to_write_output(cli, tmp_path):
    proc = cli([case for case in ("--check", "-o", str(tmp_path / "x.json"))], '{"a": 1}')
    assert proc.returncode == 2
    assert "--check does not write output" in proc.stderr


def test_check_flags_duplicate_keys(cli):
    proc = cli(["--check", "--report"], '{"a": 1, "a": 2}')
    assert proc.returncode == 1
    assert "duplicate_key" in proc.stderr
    assert "duplicate keys: a" in proc.stderr


def test_report_mentions_duplicate_keys(cli):
    proc = cli(["--report"], '{"a": 1, "a": 2}')
    assert proc.returncode == 0
    assert "duplicate keys (last value kept): a" in proc.stderr
    assert json.loads(proc.stdout) == {"a": 2}


def test_report_mentions_smart_quotes(cli):
    proc = cli(["--report"], "{\u201ca\u201d: 1}")
    assert proc.returncode == 0
    assert "smart_quotes" in proc.stderr
    assert json.loads(proc.stdout) == {"a": 1}


def test_help_mentions_output(cli):
    proc = cli(["--help"])
    assert "--output" in proc.stdout
