# json-heal

[![PyPI](https://img.shields.io/pypi/v/json-heal.svg)](https://pypi.org/project/json-heal/)
[![Python versions](https://img.shields.io/pypi/pyversions/json-heal.svg)](https://pypi.org/project/json-heal/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Zero dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)
[![Typed](https://img.shields.io/badge/typing-py.typed-blue.svg)](src/json_heal/py.typed)

**Repair malformed JSON from LLM output.** Trailing commas, single quotes, curly
quotes, comments, unquoted keys and values, Python literals, repeated keys, and
answers cut off by a token limit — `json-heal` turns almost-JSON into a real Python
object. Zero dependencies, pure standard library, typed, Python 3.9+.

```python
from json_heal import loads

data = loads('{"name": "alice", "age": 30,}')   # trailing comma
print(data)                                      # {'name': 'alice', 'age': 30}
```

That is the whole quickstart: import `loads`, hand it the messy text, get a value back.
It works for a bare value, a whole document, or a document buried in prose.

---

## Why

Structured output is the part of an LLM pipeline that breaks in production. A model
adds a comment, quotes a key with single quotes, ends with `,}`, or gets truncated
mid-string when it hits `max_tokens`. `json.loads` raises on all of it.

`json-heal` is a tolerant parser written for exactly those failures. It is not a
JSON5 library bolted onto `json`: strings are read by a dedicated reader, so a URL
like `https://example.com/#section`, a `#tag`, or a `//` inside a sentence is never
mistaken for a comment or a delimiter.

## Before / after

```text
Before (what the model sent)                     After json_heal.loads(...)
---------------------------------------------    --------------------------------
{                                                {'user': 'alice',
  user: 'alice',                                    'roles': ['admin', 'dev'],
  roles: ['admin', 'dev',],                         'active': True,
  active: True,   // signed up last week            'homepage': 'https://x.io/#top',
  homepage: 'https://x.io/#top',                    'score': None}
  score: None,
```

```text
Before (truncated at max_tokens)
---------------------------------------------
{"summary": "Revenue grew 12%", "risks": ["churn", "pricing
```

```python
>>> json_heal.loads(text)
{'summary': 'Revenue grew 12%', 'risks': ['churn', 'pricing']}
```

## Installation

```bash
pip install json-heal
```

No dependencies. Python 3.9 or newer. The package ships `py.typed`, so mypy and
pyright see the annotations.

## What it repairs

| # | Broken input | Repaired to | Repair name |
|---|--------------|-------------|-------------|
| 1 | `Here you go: ```json {"a": 1} ``` ` | `{"a": 1}` | `extracted_code_fence`, `stripped_wrapping_text` |
| 2 | `[1, 2,]` · `{"a": 1,}` | `[1, 2]` · `{"a": 1}` | `trailing_comma` |
| 3 | `{'a': 'it\'s ok'}` | `{"a": "it's ok"}` | `single_quoted_string` |
| 4 | `{“name”: “Alice”, ‘age’: 30}` | `{"name": "Alice", "age": 30}` | `smart_quotes` |
| 5 | `{name: "alice", age_1: 30}` · `{first name: "Kim"}` | `{"name": "alice", "age_1": 30}` · `{"first name": "Kim"}` | `unquoted_key` |
| 6 | `True` · `False` · `None` · `undefined` · `NaN` · `Infinity` · `0x1A` · `0b101` | `true` · `false` · `null` · `null` · `NaN` · `Infinity` · `26` · `5` | `normalized_literal` |
| 7 | `{"a": 1, // note}` · `# note` · `/* note */` | `{"a": 1}` | `removed_comment` |
| 8 | `{"a": [1, {"b": "trunc` | `{"a": [1, {"b": "trunc"}]}` | `unterminated_string`, `closed_truncated_json`, `dropped_incomplete_key` |
| 9 | `{"a": "line1<newline>line2"}` | `{"a": "line1\nline2"}` | `escaped_control_character` |
| 10 | `{"a": 1 "b": 2}` · `[1 2 3]` | `{"a": 1, "b": 2}` · `[1, 2, 3]` | `missing_comma` |
| 11 | `{"a": 1, "b"}` (key with no value) | `{"a": 1}` | `dropped_incomplete_key` |
| 12 | `{"a": 1]` · `[1, 2}` | `{"a": 1}` · `[1, 2]` | `mismatched_closer` |
| 13 | `{"a": 1, "a": 2}` | `{"a": 2}` (last value wins, reported) | `duplicate_key` |

Also handled: a BOM, `{,}` and `[1,,2]` (`stray_comma`), a key whose value is missing
(`inserted_null`), non-JSON numbers such as `.5`, `01`, `0x1A`, or `0b101` (`normalized_literal`), a
bare word used as a value (`unquoted_string`) — including an apostrophe (`{note: it's
fine}`), a URL with `//` and `#` (`{link: https://x.io/#top}`) and a time
(`{time: 12:30}`) — invalid escape sequences (`invalid_escape`), and a lone UTF-16
surrogate (`invalid_escape`).

Every name above appears in `HealResult.repairs`, in the order the repairs were first
applied, and is exported as a constant on `json_heal.RepairCode`.

## Usage

### `loads(text, *, strict=False)`

Drop-in replacement for `json.loads` on untrusted model output. With
`strict=True` it calls `json.loads` and raises `json.JSONDecodeError` instead of
repairing, which is handy for a `--strict` flag of your own.

```python
from json_heal import loads

loads('[1, 2,]')                    # [1, 2]
loads('Answer: {"ok": true} (end)') # {'ok': True}
loads('{"a": 1}', strict=True)      # strict behaviour, no repair
```

### `heal(text) -> HealResult`

When you want to know *what* was wrong:

```python
from json_heal import heal

result = heal("{'a': 1, 'b': [2, 3,],}")
result.data          # {'a': 1, 'b': [2, 3]}
result.fixed_json    # '{\n  "a": 1,\n  "b": [\n    2,\n    3\n  ]\n}'
result.repairs       # ['single_quoted_string', 'trailing_comma']
result.was_repaired  # True
result.original      # the input text, unchanged
```

`fixed_json` is valid JSON that parses back to `data`. When nothing had to be
changed it is the input's own JSON text, and `repairs` is empty.

#### Repeated keys

JSON keeps the last value of a repeated key and silently drops the earlier ones.
`json-heal` keeps the last value too — so the result matches `json.loads` — but it
says which keys were repeated, both in `repairs` (`duplicate_key`) and in
`duplicate_keys`:

```python
>>> result = heal('{"a": 1, "a": 2}')
>>> result.data
{'a': 2}
>>> result.duplicate_keys
['a']
```

That is what a pipeline wants to log: the model contradicted itself, and the value
that survived is not the one the caller may expect.

### `extract_all(text) -> list`

A long answer can hold several JSON snippets — a fenced block, another object further
down, an array in a table cell. `extract_all` returns each decoded value in document
order:

````python
from json_heal import extract_all

text = '''
Config:
```json
{"retries": 3, "timeout": 30,}
```
Fallbacks: [10, 20]
'''

extract_all(text)   # [{'retries': 3, 'timeout': 30}, [10, 20]]
````

`heal_all(text)` is the same walk, but returns one `HealResult` per document so you
keep the repair report of each snippet.

### Errors

`json_heal.JSONHealError` (a subclass of `ValueError`) is raised only when the text
holds no JSON value at all — plain prose, an empty string — or when nesting is deeper
than 200 levels.

## Command line

The `json-heal` command reads a file or standard input and writes repaired JSON.

```bash
# repair a file and print the result
json-heal response.json

# pipe from another tool
echo '{"a": 1,}' | json-heal

# show which repairs were applied (on stderr, so stdout stays pipeable)
json-heal answer.json --report

# write the repaired JSON to a file instead of stdout
json-heal answer.json --output fixed.json

# exit 1 if the document needs repair, 0 if it is already valid, 2 on error
json-heal --check answer.json

# pull every JSON snippet out of a long markdown answer
json-heal --extract-all answer.md

# compact output
json-heal --indent 0 response.json
```

| Option | Meaning |
|--------|---------|
| `[file]` | Path to read; omitted or `-` reads standard input |
| `--check` | Print nothing; exit 0 if valid, 1 if a repair is needed, 2 if unrecoverable |
| `--report` | Print the repair names to standard error |
| `--extract-all` | Extract every JSON value and print a JSON array of them |
| `--indent N` | Indentation of the output (default 2, `0` for compact) |
| `-o`, `--output PATH` | Write the result to `PATH` instead of standard output |
| `--version` | Print the version |

## How it works

1. **Locate** — the text is scanned for Markdown code fences (```` ``` ```` and `~~~`)
   and for balanced `{...}` / `[...]` spans, tracking string state so braces in a
   string do not count.
2. **Parse tolerantly** — a single-pass parser rebuilds the value: it reads strings with
   escape handling, skips comments only outside strings, quotes bare keys, normalises
   literals, and inserts or drops commas as needed.
3. **Close** — at end of input, open strings and containers are closed, and a key with
   no value is dropped instead of invented.

No `eval`, no regex over the whole document, no network access, no side effects. The
input string is never modified.

## Notes and limits

- Comments are recognised as `//`, `/* ... */` and `#` **outside** strings only, and a
  `#` starts a comment where a value or a key would start: inside a bare word it is
  text, so `{link: https://x.io/#top}` keeps its fragment.
- `NaN` and `Infinity` are kept because Python's `json` module reads them; pass the
  result through `json.dumps(..., allow_nan=False)` if you need strict JSON.
- Curly quotes are read as delimiters in both keys and values, and a curly string is
  taken verbatim: no escape processing, and a quote of the same width nested inside it
  (`“He said “hi””`) does not end it early. Inside a bare word, `’` and `”` stay text,
  so `it’s` survives.
- A bare (unquoted) value ends at a space, so `{note: it's fine}` keeps `it's` and
  drops `fine`; quote a value that holds spaces. A bare value with two apostrophes
  (`rock'n'roll`) is read as a quoted string starting at the first one.
- A repeated key keeps the last value, the way `json.loads` does, and is reported as
  `duplicate_key` with the key names in `HealResult.duplicate_keys`.
- When a document holds two top-level values, `loads` returns the first; use
  `extract_all` to get both.
- Braces in prose (`use {curly} braces`) are not mistaken for an empty object.
- Nesting deeper than 200 levels raises `JSONHealError` rather than risking a recursion
  crash.

## Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) for how to
run the tests and what kind of report helps most. If a model produced something that
`json-heal` gets wrong, a minimal failing input is the most useful thing you can send.

## License

[MIT](LICENSE) © 2026 bhccy
