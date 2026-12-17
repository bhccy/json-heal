# Contributing to json-heal

Thanks for taking the time to help. This project stays small on purpose: one
dependency-free repair pipeline, a clear repair vocabulary, and a test suite that
pins down every behaviour.

## Quick start

```bash
git clone https://github.com/bhccy/json-heal.git
cd json-heal
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[test]"
pytest
```

Run a single file or test while you work:

```bash
pytest tests/test_strings.py -q
pytest tests -q -k trailing_comma
```

Three useful manual checks:

```bash
# the CLI against a broken document
printf '{"a": 1,}' | json-heal --report

# the API against a real model answer
python -c "import json_heal, pathlib; print(json_heal.extract_all(pathlib.Path('answer.md').read_text()))"

# make sure the package still builds
python -m build
```

## What to change

- **Bug reports.** The most useful report is a minimal input plus the value you
  expected. Include the exception or the wrong value you got, the Python version, and
  whether the input came from a model (which one) — that shapes how common the case is.
- **New repair cases.** Add the repair name to `src/json_heal/codes.py`, implement it in
  `src/json_heal/parser.py` (or `document.py` for extraction), and document it in the
  README table. A repair without a test will not be merged.
- **Tests.** `tests/` is organised by concern: `test_structural.py` (commas and
  brackets), `test_strings.py` (quotes, escapes, control characters),
  `test_smart_quotes.py` (curly quotation marks), `test_bare_tokens.py` (unquoted keys
  and values: apostrophes, URLs, times), `test_duplicates_and_closers.py`,
  `test_comments.py`, `test_truncation.py`, `test_extraction.py`,
  `test_literals_keys.py`, `test_api.py`, `test_cli.py`. Put a new case where a reader
  would look for it.
- **Docs.** README examples must actually run. If you change an API, update the README,
  the docstrings, and `__all__` together.

## Rules the parser must keep

1. **Strings are sacred.** Nothing inside a quoted string may be treated as syntax,
   a comment, or a delimiter. `"https://x.io/#a"` and `"// not a comment"` are content.
2. **No `eval`, no `exec`, no network.** The input is untrusted text.
3. **No invented data.** Prefer dropping an incomplete key over making up a value.
   `null` is only inserted for an explicit `"key": ` with nothing after it.
4. **Deterministic.** The same input always produces the same repairs in the same order.
5. **A silent overwrite is a defect.** A repeated key keeps the last value (JSON's own
   rule) but must be reported as `duplicate_key`.
5. **Never crash.** Malformed content either heals or raises `JSONHealError`. A
   `RecursionError`, `KeyError`, or `TypeError` from an input is a bug.
6. **Stdlib only.** No runtime dependencies; the package must import on a bare
   Python 3.9 interpreter.
7. **Public behaviour is tested.** Every repair name in the README has a test.

## Style

- 4-space indentation, ~100 character lines, `from __future__ import annotations`.
- Type hints on public functions; keep them accurate for the `py.typed` marker.
- Errors: raise `JSONHealError` with a short message that names what failed.
- Commit messages: `type: summary` (`fix:`, `feat:`, `test:`, `docs:`, `chore:`).

## Pull requests

1. Fork, branch from `main`, and keep one topic per branch.
2. Add tests first; make them fail; then make them pass.
3. `pytest` must be green and `python -m build` must succeed.
4. Describe the change, the input that motivated it, and any trade-off you weighed.

By contributing you agree that your work is released under the MIT licence of this
repository.
