# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
