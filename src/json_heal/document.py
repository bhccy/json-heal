"""Finding the JSON inside a larger text and decoding it.

An LLM answer rarely *is* JSON: it arrives inside prose, inside a Markdown code
fence, or as several snippets one after another.  This module locates those
spans and hands each one to :class:`json_heal.parser.Parser`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterator, List

from .codes import (
    DROPPED_INCOMPLETE_KEY,
    DUPLICATE_KEY,
    EXTRACTED_CODE_FENCE,
    IGNORED_TRAILING_CONTENT,
    REMOVED_BOM,
    STRIPPED_WRAPPING_TEXT,
)
from .errors import JSONHealError
from .parser import (
    SMART_DOUBLE_QUOTES,
    SMART_QUOTE_CLOSERS,
    SMART_QUOTE_LOOSE,
    SMART_SINGLE_QUOTES,
    Parser,
)


@dataclass
class Located:
    """One decoded JSON span."""

    text: str
    data: Any
    kind: str
    repairs: List[str] = field(default_factory=list)
    duplicate_keys: List[str] = field(default_factory=list)


@dataclass
class _Candidate:
    kind: str  # "whole" | "fence" | "span" | "truncated"
    start: int
    end: int
    text: str


_FENCE_OPEN = re.compile(
    r"(?P<mark>```|~~~)[ \t]*(?P<lang>[A-Za-z0-9_+.#-]*)[ \t]*\r?\n?"
)
_WHITESPACE = " \t\r\n\f\v"
# A quote or a `#` only starts something at a token boundary; inside a bare
# word the same character is an apostrophe (`it's`) or part of a URL (`/#top`).
_BOUNDARY_BEFORE = set(_WHITESPACE) | set("{[,:")
_SCALAR_TEXT = re.compile(
    r"""(?xs)^[ \t\r\n\f\v]*(?:
        '(?:[^'\\]|\\.)*'                                  # 'abc'
      | -?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?  # 42 / -1.5e3
      | (?:true|false|null|none|undefined|nan|infinity|-infinity)
    )[ \t\r\n\f\v]*$""",
    re.IGNORECASE,
)


def _fence_at(text: str, index: int):
    """Return ``(body, body_start, end, lang)`` if a fence opens here."""
    match = _FENCE_OPEN.match(text, index)
    if match is None:
        return None
    mark = match.group("mark")
    body_start = match.end()
    close = text.find(mark, body_start)
    if close < 0:
        return text[body_start:], body_start, len(text), match.group("lang"), False
    return text[body_start:close], body_start, close + 3, match.group("lang"), True


def _at_boundary(text: str, i: int, start: int) -> bool:
    """True when position ``i`` starts a token rather than continuing one."""
    if i <= start:
        return True
    return text[i - 1] in _BOUNDARY_BEFORE


def _smart_closers(text: str, quote: str) -> str:
    strict = SMART_QUOTE_CLOSERS[quote]
    return strict if any(ch in text for ch in strict) else SMART_QUOTE_LOOSE[quote]


def _balanced_end(text: str, start: int):
    """End index (exclusive) of the balanced value starting at ``start``.

    Returns ``None`` when the value never closes (truncated output).  Strings
    and comments are skipped so brackets inside them do not count.
    """
    depth = 0
    i = start
    n = len(text)
    closers = None
    openers = ""
    nest = 0
    while i < n:
        c = text[i]
        if closers is not None:
            if closers in ('"', "'"):
                if c == "\\":
                    i += 2
                    continue
                if c == closers:
                    closers = None
                i += 1
                continue
            if c in closers and not nest:
                closers = None
            elif c in closers:
                nest -= 1
            elif c in openers:
                nest += 1
            i += 1
            continue
        if c == '"':
            closers = '"'
            i += 1
            continue
        if c == "'" or c in SMART_QUOTE_CLOSERS:
            # An apostrophe inside a word does not open a string.
            if _at_boundary(text, i, start):
                if c == "'":
                    closers = "'"
                else:
                    closers = _smart_closers(text, c)
                    openers = (
                        SMART_DOUBLE_QUOTES if c in SMART_DOUBLE_QUOTES else SMART_SINGLE_QUOTES
                    )
                    nest = 0
            i += 1
            continue
        if c == "/" and i + 1 < n:
            if text[i + 1] == "/":
                end = text.find("\n", i + 2)
                i = n if end < 0 else end + 1
                continue
            if text[i + 1] == "*":
                end = text.find("*/", i + 2)
                i = n if end < 0 else end + 2
                continue
        if c == "#" and _at_boundary(text, i, start):
            end = text.find("\n", i + 1)
            i = n if end < 0 else end + 1
            continue
        if c in "{[":
            depth += 1
        elif c in "}]":
            depth -= 1
            if depth == 0:
                return i + 1
            if depth < 0:
                return None
        i += 1
    return None


def _is_fence(text: str, i: int) -> bool:
    return text.startswith("```", i) or text.startswith("~~~", i)


def _iter_candidates(text: str) -> Iterator[_Candidate]:
    """Yield JSON-ish spans in document order."""
    n = len(text)
    i = 0
    while i < n:
        if _is_fence(text, i):
            fence = _fence_at(text, i)
            if fence is not None:
                body, body_start, end, _lang, _closed = fence
                yield _Candidate("fence", body_start, end, body)
                i = end
                continue
        c = text[i]
        if c in "{[":
            end = _balanced_end(text, i)
            if end is None:
                yield _Candidate("truncated", i, n, text[i:])
                return
            yield _Candidate("span", i, end, text[i:end])
            i = end
            continue
        i += 1


def _pairs_hook(duplicates: List[str]) -> Callable[[List[Any]], Dict[str, Any]]:
    """Build an ``object_pairs_hook`` that records repeated keys."""

    def hook(pairs):
        obj: Dict[str, Any] = {}
        for key, value in pairs:
            if key in obj and key not in duplicates:
                duplicates.append(key)
            obj[key] = value
        return obj

    return hook


def _parse_span(text: str):
    parser = Parser(text)
    data = parser.parse()
    if IGNORED_TRAILING_CONTENT in parser.repairs:
        raise JSONHealError("text is not a single JSON value")
    return data, parser.repairs, parser.duplicate_keys


def _is_prose_braces(data: Any, repairs: List[str]) -> bool:
    """True for `{curly}` in prose: braces that never held a key and value."""
    return isinstance(data, dict) and not data and DROPPED_INCOMPLETE_KEY in repairs


def locate(text: str) -> Located:
    """Find the first decodable JSON value in ``text``."""
    repairs: List[str] = []
    s = text
    if s.startswith("\ufeff"):
        s = s[1:]
        repairs.append(REMOVED_BOM)
    stripped = s.strip()
    if not stripped:
        raise JSONHealError("no JSON value found: the input is empty")

    # Fast path: the whole input already is valid JSON.
    duplicates: List[str] = []
    try:
        data = json.loads(stripped, object_pairs_hook=_pairs_hook(duplicates))
    except ValueError:
        pass
    else:
        if duplicates:
            repairs.append(DUPLICATE_KEY)
        return Located(stripped, data, "whole", repairs, duplicates)

    first_error = None
    for candidate in _iter_candidates(s):
        try:
            data, inner, dup = _parse_span(candidate.text)
        except JSONHealError as exc:
            if first_error is None:
                first_error = exc
            continue
        extra: List[str] = []
        if candidate.kind != "truncated" and _is_prose_braces(data, inner):
            # `{curly}` in prose is not a JSON object; keep looking.
            if first_error is None:
                first_error = JSONHealError("text is not a single JSON value")
            continue
        if candidate.kind == "fence":
            extra.append(EXTRACTED_CODE_FENCE)
        if candidate.kind in ("span", "truncated") and (
            candidate.start > 0 or candidate.end < len(s)
        ):
            extra.append(STRIPPED_WRAPPING_TEXT)
        return Located(
            candidate.text, data, candidate.kind, repairs + extra + inner, dup
        )

    # Last resort: a bare scalar such as `True`, `'hi'`, `42`, `“hi”`, or a
    # string that was cut off before its closing quote.
    if (
        _SCALAR_TEXT.match(stripped)
        or stripped[0] in "\"'"
        or stripped[0] in SMART_QUOTE_CLOSERS
    ):
        data, inner, dup = _parse_span(stripped)
        return Located(stripped, data, "whole", repairs + inner, dup)

    if first_error is not None:
        raise first_error
    raise JSONHealError(
        "no JSON value found in the input: there is no object, array or scalar"
    )


def extract(text: str) -> List[Located]:
    """Decode every JSON value found in ``text``, in document order."""
    results: List[Located] = []
    s = text
    n = len(s)
    i = 0
    while i < n:
        if _is_fence(s, i):
            fence = _fence_at(s, i)
            if fence is not None:
                body, body_start, end, _lang, _closed = fence
                try:
                    data, inner, dup = _parse_span(body)
                except JSONHealError:
                    # Not JSON as a whole: keep scanning inside the fence.
                    i = body_start
                    continue
                offsets = [EXTRACTED_CODE_FENCE]
                results.append(Located(body, data, "fence", offsets + inner, dup))
                i = end
                continue
        c = s[i]
        if c in "{[":
            end = _balanced_end(s, i)
            if end is None:
                try:
                    data, inner, dup = _parse_span(s[i:])
                except JSONHealError:
                    break
                results.append(Located(s[i:], data, "truncated", inner, dup))
                break
            try:
                data, inner, dup = _parse_span(s[i:end])
            except JSONHealError:
                i += 1
                continue
            if _is_prose_braces(data, inner):
                i = end
                continue
            repairs: List[str] = []
            if i > 0 or end < n:
                repairs.append(STRIPPED_WRAPPING_TEXT)
            results.append(Located(s[i:end], data, "span", repairs + inner, dup))
            i = end
            continue
        i += 1
    return results
