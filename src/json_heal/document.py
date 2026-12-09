"""Finding the JSON inside a larger text and decoding it.

An LLM answer rarely *is* JSON: it arrives inside prose, inside a Markdown code
fence, or as several snippets one after another.  This module locates those
spans and hands each one to :class:`json_heal.parser.Parser`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterator, List

from .codes import (
    EXTRACTED_CODE_FENCE,
    IGNORED_TRAILING_CONTENT,
    REMOVED_BOM,
    STRIPPED_WRAPPING_TEXT,
)
from .errors import JSONHealError
from .parser import Parser


@dataclass
class Located:
    """One decoded JSON span."""

    text: str
    data: Any
    kind: str
    repairs: List[str] = field(default_factory=list)


@dataclass
class _Candidate:
    kind: str  # "whole" | "fence" | "span" | "truncated"
    start: int
    end: int
    text: str


_FENCE_OPEN = re.compile(r"```[ \t]*(?P<lang>[A-Za-z0-9_+.#-]*)[ \t]*\r?\n?")
_WHITESPACE = " \t\r\n\f\v"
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
    body_start = match.end()
    close = text.find("```", body_start)
    if close < 0:
        return text[body_start:], body_start, len(text), match.group("lang"), False
    return text[body_start:close], body_start, close + 3, match.group("lang"), True


def _balanced_end(text: str, start: int):
    """End index (exclusive) of the balanced value starting at ``start``.

    Returns ``None`` when the value never closes (truncated output).  Strings
    and comments are skipped so brackets inside them do not count.
    """
    depth = 0
    i = start
    n = len(text)
    quote = None
    while i < n:
        c = text[i]
        if quote is not None:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in "\"'":
            quote = c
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
        if c == "#":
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


def _iter_candidates(text: str) -> Iterator[_Candidate]:
    """Yield JSON-ish spans in document order."""
    n = len(text)
    i = 0
    while i < n:
        if text.startswith("```", i):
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


def _parse_span(text: str) -> Any:
    parser = Parser(text)
    data = parser.parse()
    if IGNORED_TRAILING_CONTENT in parser.repairs:
        raise JSONHealError("text is not a single JSON value")
    return data, parser.repairs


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
    try:
        json.loads(stripped)
    except ValueError:
        pass
    else:
        return Located(stripped, json.loads(stripped), "whole", repairs)

    first_error = None
    for candidate in _iter_candidates(s):
        try:
            data, inner = _parse_span(candidate.text)
        except JSONHealError as exc:
            if first_error is None:
                first_error = exc
            continue
        extra: List[str] = []
        if candidate.kind == "fence":
            extra.append(EXTRACTED_CODE_FENCE)
        if candidate.kind in ("span", "truncated") and (
            candidate.start > 0 or candidate.end < len(s)
        ):
            extra.append(STRIPPED_WRAPPING_TEXT)
        return Located(candidate.text, data, candidate.kind, repairs + extra + inner)

    # Last resort: a bare scalar such as `True`, `'hi'`, `42`, or a string
    # that was cut off before its closing quote.
    if _SCALAR_TEXT.match(stripped) or stripped[0] in "\"'":
        data, inner = _parse_span(stripped)
        return Located(stripped, data, "whole", repairs + inner)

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
        if s.startswith("```", i):
            fence = _fence_at(s, i)
            if fence is not None:
                body, body_start, end, _lang, _closed = fence
                try:
                    data, inner = _parse_span(body)
                except JSONHealError:
                    # Not JSON as a whole: keep scanning inside the fence.
                    i = body_start
                    continue
                offsets = [EXTRACTED_CODE_FENCE]
                results.append(Located(body, data, "fence", offsets + inner))
                i = end
                continue
        c = s[i]
        if c in "{[":
            end = _balanced_end(s, i)
            if end is None:
                try:
                    data, inner = _parse_span(s[i:])
                except JSONHealError:
                    break
                results.append(Located(s[i:], data, "truncated", inner))
                break
            try:
                data, inner = _parse_span(s[i:end])
            except JSONHealError:
                i += 1
                continue
            repairs: List[str] = []
            if i > 0 or end < n:
                repairs.append(STRIPPED_WRAPPING_TEXT)
            results.append(Located(s[i:end], data, "span", repairs + inner))
            i = end
            continue
        i += 1
    return results
