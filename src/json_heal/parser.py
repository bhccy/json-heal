"""A tolerant JSON parser.

The parser walks the input once, rebuilding a clean Python object.  Anything it
has to skip, insert, or interpret is recorded in :attr:`Parser.repairs` using
the names from :mod:`json_heal.codes`.  It never mutates the input and it never
raises for malformed *content*: only for input that holds no value at all, or
for pathologically deep nesting.

Strings are parsed by a dedicated reader, so characters that look like
structural syntax inside a string (``https://...``, ``#tag``, quotes,
backslashes, braces) are kept as string content.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from .codes import (
    CLOSED_TRUNCATED_JSON,
    DROPPED_INCOMPLETE_KEY,
    ESCAPED_CONTROL_CHARACTER,
    IGNORED_TRAILING_CONTENT,
    INSERTED_NULL,
    INVALID_ESCAPE,
    MISSING_COMMA,
    NORMALIZED_LITERAL,
    REMOVED_COMMENT,
    SINGLE_QUOTED_STRING,
    SKIPPED_CHARACTER,
    STRAY_COMMA,
    TRAILING_COMMA,
    UNQUOTED_KEY,
    UNQUOTED_STRING,
    UNTERMINATED_STRING,
)
from .errors import JSONHealError

_MAX_DEPTH = 200
_MISSING = object()

_WHITESPACE = " \t\r\n\f\v"
_HEX_DIGITS = set("0123456789abcdefABCDEF")
_JSON_NUMBER = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$")

# Characters that end a bare (unquoted) token.
_SCALAR_STOP = set(_WHITESPACE) | set(",]}:\"'{[(")
_KEY_STOP = set(_WHITESPACE) | set(":,{}[]\"'")

_ESCAPES = {
    '"': '"',
    "'": "'",
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}

_LITERALS = {
    "true": True,
    "false": False,
    "null": None,
    "none": None,
    "nil": None,
    "undefined": None,
}


class Parser:
    """Turn one JSON-ish text span into a Python object."""

    __slots__ = ("s", "n", "i", "repairs", "depth", "_steps", "_limit")

    def __init__(self, text: str) -> None:
        self.s = text
        self.n = len(text)
        self.i = 0
        self.repairs: List[str] = []
        self.depth = 0
        self._steps = 0
        self._limit = max(10_000, self.n * 20)

    # ------------------------------------------------------------------ utils

    def _add(self, code: str) -> None:
        if code not in self.repairs:
            self.repairs.append(code)

    def _tick(self) -> None:
        self._steps += 1
        if self._steps > self._limit:
            raise JSONHealError("could not parse input: the text never settles")

    def _skip(self) -> None:
        """Skip whitespace, comments and a stray BOM between tokens."""
        while self.i < self.n:
            c = self.s[self.i]
            if c == "\ufeff" or c in _WHITESPACE:
                self.i += 1
                continue
            if c == "/" and self.i + 1 < self.n:
                nxt = self.s[self.i + 1]
                if nxt == "/":
                    self._add(REMOVED_COMMENT)
                    end = self.s.find("\n", self.i + 2)
                    self.i = self.n if end < 0 else end + 1
                    continue
                if nxt == "*":
                    self._add(REMOVED_COMMENT)
                    end = self.s.find("*/", self.i + 2)
                    self.i = self.n if end < 0 else end + 2
                    continue
            if c == "#":
                self._add(REMOVED_COMMENT)
                end = self.s.find("\n", self.i + 1)
                self.i = self.n if end < 0 else end + 1
                continue
            break

    # ------------------------------------------------------------------ entry

    def parse(self) -> Any:
        self._skip()
        if self.i >= self.n:
            raise JSONHealError("no JSON value found in the input")
        value = self._value()
        if value is _MISSING:
            raise JSONHealError("no JSON value found in the input")
        self._skip()
        if self.i < self.n:
            self._add(IGNORED_TRAILING_CONTENT)
        return value

    # ----------------------------------------------------------------- values

    def _value(self) -> Any:
        self._tick()
        self._skip()
        if self.i >= self.n:
            return _MISSING
        c = self.s[self.i]
        if c == "{":
            return self._object()
        if c == "[":
            return self._array()
        if c in "\"'":
            return self._string()
        if c in "}]":
            # No value here: the container closes (or mismatches) instead.
            return _MISSING
        return self._scalar()

    def _object(self) -> Dict[str, Any]:
        self.depth += 1
        if self.depth > _MAX_DEPTH:
            raise JSONHealError(
                "could not parse input: nesting is deeper than %d levels" % _MAX_DEPTH
            )
        self.i += 1  # consume '{'
        result: Dict[str, Any] = {}
        first = True
        saw_comma = False
        try:
            while True:
                self._tick()
                self._skip()
                if self.i >= self.n:
                    self._add(CLOSED_TRUNCATED_JSON)
                    return result
                c = self.s[self.i]
                if c == "}":
                    self.i += 1
                    if saw_comma:
                        self._add(TRAILING_COMMA)
                    return result
                if c == ",":
                    if first or saw_comma:
                        self._add(STRAY_COMMA)
                    else:
                        saw_comma = True
                    self.i += 1
                    continue
                if not first and not saw_comma:
                    self._add(MISSING_COMMA)
                key = self._key()
                if key is _MISSING:
                    continue
                self._skip()
                if self.i >= self.n:
                    self._add(CLOSED_TRUNCATED_JSON)
                    self._add(DROPPED_INCOMPLETE_KEY)
                    return result
                if self.s[self.i] != ":":
                    # `{"a", ...}` or `{"a"` — there is no value to attach.
                    self._add(DROPPED_INCOMPLETE_KEY)
                    continue
                self.i += 1  # consume ':'
                value = self._value()
                if value is _MISSING:
                    if self.i >= self.n:
                        self._add(CLOSED_TRUNCATED_JSON)
                        self._add(DROPPED_INCOMPLETE_KEY)
                        return result
                    self._add(INSERTED_NULL)
                    value = None
                result[key] = value
                first = False
                saw_comma = False
        finally:
            self.depth -= 1

    def _array(self) -> List[Any]:
        self.depth += 1
        if self.depth > _MAX_DEPTH:
            raise JSONHealError(
                "could not parse input: nesting is deeper than %d levels" % _MAX_DEPTH
            )
        self.i += 1  # consume '['
        items: List[Any] = []
        first = True
        saw_comma = False
        try:
            while True:
                self._tick()
                self._skip()
                if self.i >= self.n:
                    self._add(CLOSED_TRUNCATED_JSON)
                    return items
                c = self.s[self.i]
                if c == "]":
                    self.i += 1
                    if saw_comma:
                        self._add(TRAILING_COMMA)
                    return items
                if c == ",":
                    if first or saw_comma:
                        self._add(STRAY_COMMA)
                    else:
                        saw_comma = True
                    self.i += 1
                    continue
                if not first and not saw_comma:
                    self._add(MISSING_COMMA)
                value = self._value()
                if value is _MISSING:
                    if self.i >= self.n:
                        self._add(CLOSED_TRUNCATED_JSON)
                        return items
                    # A mismatched closer such as `[1, 2}` — drop it.
                    self._add(SKIPPED_CHARACTER)
                    self.i += 1
                    continue
                items.append(value)
                first = False
                saw_comma = False
        finally:
            self.depth -= 1

    # ------------------------------------------------------------------- keys

    def _key(self) -> Any:
        self._tick()
        self._skip()
        if self.i >= self.n:
            return _MISSING
        c = self.s[self.i]
        if c in "\"'":
            return self._string()
        start = self.i
        while self.i < self.n and self.s[self.i] not in _KEY_STOP:
            self.i += 1
        token = self.s[start:self.i]
        if not token:
            self._add(SKIPPED_CHARACTER)
            self.i += 1
            return _MISSING
        self._add(UNQUOTED_KEY)
        return token.strip()

    # ---------------------------------------------------------------- strings

    def _string(self) -> str:
        quote = self.s[self.i]
        self.i += 1
        if quote == "'":
            self._add(SINGLE_QUOTED_STRING)
        buf: List[str] = []
        closed = False
        while self.i < self.n:
            c = self.s[self.i]
            if c == "\\":
                if self.i + 1 >= self.n:
                    self._add(INVALID_ESCAPE)
                    self.i += 1
                    continue
                nxt = self.s[self.i + 1]
                if nxt == quote:
                    buf.append(quote)
                    self.i += 2
                    continue
                if nxt == "u":
                    self.i = self._unicode_escape(buf)
                    continue
                mapped = _ESCAPES.get(nxt)
                if mapped is not None:
                    buf.append(mapped)
                    self.i += 2
                    continue
                self._add(INVALID_ESCAPE)
                buf.append(nxt)
                self.i += 2
                continue
            if c == quote:
                self.i += 1
                closed = True
                break
            if c == '"' and quote == "'":
                buf.append('"')
                self.i += 1
                continue
            if c in "\n\r\t\b\f\v" or ord(c) < 0x20 or ord(c) == 0x7F:
                # A raw control character inside a string is not legal JSON;
                # keep the character and let json.dumps escape it on output.
                self._add(ESCAPED_CONTROL_CHARACTER)
                buf.append(c)
                self.i += 1
                continue
            buf.append(c)
            self.i += 1
        if not closed:
            self._add(UNTERMINATED_STRING)
        return "".join(buf)

    def _unicode_escape(self, buf: List[str]) -> int:
        """Decode ``\\uXXXX`` (including surrogate pairs); return new index."""
        hex4 = self.s[self.i + 2 : self.i + 6]
        if len(hex4) != 4 or any(ch not in _HEX_DIGITS for ch in hex4):
            self._add(INVALID_ESCAPE)
            buf.append("u")
            return self.i + 2
        code = int(hex4, 16)
        end = self.i + 6
        if 0xD800 <= code <= 0xDBFF:
            low_hex = self.s[end + 2 : end + 6]
            if (
                self.s[end : end + 2] == "\\u"
                and len(low_hex) == 4
                and all(ch in _HEX_DIGITS for ch in low_hex)
            ):
                low = int(low_hex, 16)
                if 0xDC00 <= low <= 0xDFFF:
                    buf.append(
                        chr(0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00))
                    )
                    return end + 6
            self._add(INVALID_ESCAPE)
            buf.append("\ufffd")
            return end
        if 0xDC00 <= code <= 0xDFFF:
            self._add(INVALID_ESCAPE)
            buf.append("\ufffd")
            return end
        buf.append(chr(code))
        return end

    # --------------------------------------------------------------- scalars

    def _scalar(self) -> Any:
        start = self.i
        while self.i < self.n:
            c = self.s[self.i]
            if c in _SCALAR_STOP:
                break
            if c == "/" and self.i + 1 < self.n and self.s[self.i + 1] in "/*":
                break
            self.i += 1
        token = self.s[start : self.i]
        if not token:
            self._add(SKIPPED_CHARACTER)
            self.i += 1
            return _MISSING
        return self._convert(token)

    def _convert(self, token: str) -> Any:
        if token in ("true", "false", "null"):
            return _LITERALS[token]
        low = token.lower()
        if low in _LITERALS:
            self._add(NORMALIZED_LITERAL)
            return _LITERALS[low]
        if low in ("nan", "+nan"):
            self._add(NORMALIZED_LITERAL)
            return float("nan")
        if low in ("infinity", "+infinity", "inf"):
            self._add(NORMALIZED_LITERAL)
            return float("inf")
        if low in ("-infinity", "-inf"):
            self._add(NORMALIZED_LITERAL)
            return float("-inf")
        if "_" in token and token.replace("_", "").lstrip("+-").isdigit():
            self._add(NORMALIZED_LITERAL)
            return int(token.replace("_", ""))
        # Hexadecimal (0x...), binary (0b...), octal (0o...) integer literals
        clean_int = token.replace("_", "")
        sign = -1 if clean_int.startswith("-") else 1
        raw_int = clean_int.lstrip("+-")
        if len(raw_int) > 2 and raw_int[0] == "0" and raw_int[1] in "xXbBoO":
            base = 16 if raw_int[1] in "xX" else (2 if raw_int[1] in "bB" else 8)
            try:
                val = int(raw_int[2:], base)
                self._add(NORMALIZED_LITERAL)
                return sign * val
            except ValueError:
                pass
        try:
            if any(ch in token for ch in ".eE"):
                number = float(token)
            else:
                number = int(token)
        except ValueError:
            pass
        else:
            if not _JSON_NUMBER.match(token):
                # `.5`, `01`, `1.`, `+3` — a number JSON itself would reject.
                self._add(NORMALIZED_LITERAL)
            return number
        self._add(UNQUOTED_STRING)
        return token
