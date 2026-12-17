# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-17

### Added

- Curly ("smart") quotation marks are read as string delimiters in keys and values
  (`{“name”: “Alice”}`, `{‘a’: ‘b’}`, German `{„a“: 1}`), repaired via the new
  `smart_quotes` code. A curly string is read verbatim (no escape processing), a
  quote of the same width nested inside it does not end it early, and `’` / `”`
  inside a bare word stay text, so `it’s` survives.
- A repeated object key is reported: `duplicate_key` in `HealResult.repairs`, and the
  key names in the new `HealResult.duplicate_keys`. The last value is kept, the way
  `json.loads` does, so the decoded data is unchanged for existing callers.
- A wrong closing mark now ends its container and is reported as the new
  `mismatched_closer` code (`{"a": 1]`, `[1, 2}`, `{"a": [1, 2}]`).
- Multi-word bare keys: `{first name: "Kim"}` becomes `{"first name": "Kim"}`
  (`unquoted_key`) instead of keeping `name` and dropping the rest.
- CLI `-o` / `--output PATH` writes the repaired JSON to a file instead of standard
  output (works with `--extract-all` and `--indent`); `--check` refuses to combine
  with it. `--check` and `--report` now also name duplicate keys.
- Tilde code fences (`~~~json`) are located and extracted, like backtick fences.

### Fixed

- A bare value now keeps an apostrophe (`{note: it's fine}`, `{name: O'Brien}`),
  a URL (`{link: https://x.io/#top}` — previously read as `http` plus a comment) and a
  time (`{time: 12:30}`). A quote only ends a bare token when it really closes a
  string.
- `{"a": 1]` and `[1, 2}` no longer report a false `missing_comma` and
  `closed_truncated_json` before closing the container.
- Braces in prose (`use {curly} braces`) are no longer extracted as an empty object by
  `extract_all`, and `heal` keeps looking for the real document after them.

### Changed

- `--check` now judges the input the way `heal` does, so a BOM or wrapping prose counts
  as needing repair (exit 1) instead of exit 0.
- 246 tests (was 190).

## [0.1.1] - 2026-12-13

### Added

- Support for hexadecimal (`0x...`), binary (`0b...`), and octal (`0o...`) integer
  literals in JSON scalar positions, with optional sign (`+`/`-`) and digit-separating
  underscores (e.g. `0xdead_beef`, `0b1010_0101`, `-0x1a`).
- Repaired via `normalized_literal` repair code.
- 5 new tests in `tests/test_literals_keys.py`.

## [0.1.0] - 2026-12-09

First release.

### Added

- `loads(text, *, strict=False)` — repair and decode malformed JSON from LLM output.
- `heal(text)` — decode and report every repair that was applied, with the repaired
  document as `fixed_json`.
- `extract_all(text)` and `heal_all(text)` — find and decode every JSON value in a long
  text, in document order, including Markdown code fences.
- Repairs for: wrapping prose and code fences, trailing commas, stray commas, missing
  commas, single-quoted strings, unquoted object keys, Python/JavaScript literals
  (`True`, `False`, `None`, `undefined`, `NaN`, `Infinity`), `//`, `/* */` and `#`
  comments outside strings, unescaped control characters in strings, non-JSON numbers,
  bare-word values, invalid escapes, and documents truncated by a token limit (open
  strings and containers are closed, incomplete keys dropped).
- CLI entry point `json-heal` with `--check`, `--report`, `--extract-all`, `--indent`
  and `--version`; reads a file or standard input.
- `json_heal.RepairCode` with every repair name as a constant.
- `py.typed` marker; the package is typed and has no runtime dependencies.
- 185 unit, edge-case and CLI tests.
