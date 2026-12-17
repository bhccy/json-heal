"""A tolerant JSON parser.

The parser walks the input once, rebuilding a clean Python object.  Anything it
has to skip, insert, or interpret is recorded in :attr:`Parser.repairs` using
the names from :mod:`json_heal.codes`.  It never mutates the input and it never
raises for malformed *content*: only for input that holds no value at all, or
for pathologically deep nesting.

Strings are parsed by a dedicated reader, so characters that look like
structural syntax inside a string (``https://...``, ``#tag``, quotes,
backslashes, braces) are kept as string content.  Single quotes, curly
("smart") quotation marks, and a value that is a bare word are all read as the
string they were meant to be.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from .codes import (
    CLOSED_TRUNCATED_JSON,
    DROPPED_INCOMPLETE_KEY,
    DUPLICATE_KEY,
    ESCAPED_CONTROL_CHARACTER,
    IGNORED_TRAILING_CONTENT,
    INSERTED_NULL,
    INVALID_ESCAPE,
    MISMATCHED_CLOSER,
    MISSING_COMMA,
    NORMALIZED_LITERAL,
    REMOVED_COMMENT,
    SINGLE_QUOTED_STRING,
    SKIPPED_CHARACTER,
    SMART_QUOTES,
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
_URL_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*$")

# Curly ("smart") quotation marks, as word processors, rich-text editors and
# some chat interfaces produce them.  A mark opens a string when it starts one,
# and the text after it says what closes it: usually the matching mark of the
# same width (“...”, „...“, ‘...’, ‚...‘), so a nested quote inside the string
# does not end it early.
SMART_DOUBLE_QUOTES = "\u201c\u201d\u201e\u201f\u2033"  # “ ” „ ‟ ″
SMART_SINGLE_QUOTES = "\u2018\u2019\u201a\u201b\u2032"  # ‘ ’ ‚ ‛ ′
SMART_QUOTE_CLOSERS = {
    "\u201c": "\u201d",
    "\u201d": "\u201d",
    "\u201e": "\u201c\u201d",
    "\u201f": "\u201d",
    "\u2033": "\u2033\u201d",
    "\u2018": "\u2019",
    "\u2019": "\u2019",
    "\u201a": "\u2019\u2018",
    "\u201b": "\u2019",
    "\u2032": "\u2032\u2019",
}
# Fallback when the text holds no matching closing mark at all (“a“): any mark
# of the same width ends the string.
SMART_QUOTE_LOOSE = {
    mark: (SMART_DOUBLE_QUOTES if mark in SMART_DOUBLE_QUOTES else SMART_SINGLE_QUOTES)
    for mark in SMART_QUOTE_CLOSERS
}
# Marks that can only open a curly string; `”` and `’` are also used as
# apostrophes and closing marks inside bare words, so they stay token text.
SMART_QUOTE_OPENERS = "\u201c\u201e\u201f\u2033\u2018\u201a\u201b\u2032"
_QUOTE_OPENERS = set("\"'") | set(SMART_QUOTE_CLOSERS)

# Characters that end a bare (unquoted) token.  Straight quotes are handled
# separately (`_scalar` only stops at one that really closes a string), and `:`
# stays a token character so `12:30` and `https://...` survive.
_SCALAR_STOP = set(_WHITESPACE) | set(",]}[(") | set(SMART_QUOTE_OPENERS)
_KEY_STOP = set(_WHITESPACE) | set(":,{}[]\"'") | set(SMART_QUOTE_OPENERS)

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

    __slots__ = (
        "s",
        "n",
        "i",
        "repairs",
        "duplicate_keys",
        "depth",
        "_steps",
        "_limit",
        "_closers",
    )

    def __init__(self, text: str) -> None:
        self.s = text
        self.n = len(text)
        self.i = 0
        self.repairs: List[str] = []
        self.duplicate_keys: List[str] = []
        self.depth = 0
        self._steps = 0
        self._limit = max(10_000, self.n * 20)
        self._closers: Dict[str, str] = {}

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
        if c in _QUOTE_OPENERS:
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
                if c == "]":
                    # `{"a": 1]` — the object ends, just with the wrong mark.
                    self.i += 1
                    self._add(MISMATCHED_CLOSER)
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
                if key in result:
                    # JSON keeps the last value and drops the earlier one; say so
                    # instead of losing it silently.
                    if key not in self.duplicate_keys:
                        self.duplicate_keys.append(key)
                    self._add(DUPLICATE_KEY)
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
                if c == "}":
                    # `[1, 2}` — the array ends, just with the wrong mark.
                    self.i += 1
                    self._add(MISMATCHED_CLOSER)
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
        if c in _QUOTE_OPENERS:
            return self._string()
        start = self.i
        while self.i < self.n:
            c = self.s[self.i]
            if c in _KEY_STOP:
                if c not in _WHITESPACE:
                    break
                # A bare key may hold a space (`{first name: "Kim"}`): keep
                # reading while what follows the gap belongs to the same key.
                j = self.i
                while j < self.n and self.s[j] in _WHITESPACE:
                    j += 1
                gap = self.s[self.i:j]
                if (
                    j >= self.n
                    or "\n" in gap
                    or "\r" in gap
                    or self.s[j] in _KEY_STOP
                ):
                    break
                self.i = j
                continue
            self.i += 1
        token = self.s[start:self.i].strip()
        if not token:
            self._add(SKIPPED_CHARACTER)
            self.i += 1
            return _MISSING
        self._add(UNQUOTED_KEY)
        return token

    # ---------------------------------------------------------------- strings

    def _string(self) -> str:
        quote = self.s[self.i]
        self.i += 1
        smart = quote in SMART_QUOTE_CLOSERS
        if quote == "'":
            self._add(SINGLE_QUOTED_STRING)
        elif smart:
            # A curly string comes from prose, so it is read verbatim: no escape
            # processing, and any mark of the same width closes it.
            self._add(SMART_QUOTES)
        closers = quote if quote not in SMART_QUOTE_CLOSERS else self._closers_for(quote)
        openers = ""
        if smart:
            openers = SMART_DOUBLE_QUOTES if quote in SMART_DOUBLE_QUOTES else SMART_SINGLE_QUOTES
        nest = 0
        buf: List[str] = []
        closed = False
        while self.i < self.n:
            c = self.s[self.i]
            if smart:
                if c in closers and not nest:
                    self.i += 1
                    closed = True
                    break
                if c in closers:
                    nest -= 1
                elif c in openers:
                    # A quote of the same width nested inside the string.
                    nest += 1
                buf.append(c)
                self.i += 1
                continue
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

    def _closers_for(self, quote: str) -> str:
        """The marks that end a curly string opened by ``quote``."""
        cached = self._closers.get(quote)
        if cached is None:
            strict = SMART_QUOTE_CLOSERS[quote]
            cached = strict if any(ch in self.s for ch in strict) else SMART_QUOTE_LOOSE[quote]
            self._closers[quote] = cached
        return cached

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
        in_url = False
        while self.i < self.n:
            c = self.s[self.i]
            if c in _SCALAR_STOP:
                break
            if c in "\"'":
                # Only a quote that really ends a string ends the token; an
                # apostrophe inside a word (`it's`, `O'Brien`) does not.
                if self._quote_closes_later(self.i):
                    break
                self.i += 1
                continue
            if not in_url and c == ":" and self.s.startswith("//", self.i + 1):
                if _URL_SCHEME.match(self.s[start:self.i]):
                    in_url = True
                    self.i += 3
                    continue
            if (
                not in_url
                and c == "/"
                and self.i + 1 < self.n
                and self.s[self.i + 1] in "/*"
            ):
                break
            self.i += 1
        token = self.s[start : self.i]
        if not token:
            self._add(SKIPPED_CHARACTER)
            self.i += 1
            return _MISSING
        return self._convert(token)

    def _quote_closes_later(self, pos: int) -> bool:
        """Does the quote at ``pos`` open a string that ends on this line?"""
        quote = self.s[pos]
        i = pos + 1
        # A real opening quote is closed within a word or two; the cap keeps a
        # long run of apostrophes from making the scan quadratic.
        limit = min(self.n, pos + 257)
        while i < limit:
            c = self.s[i]
            if c == "\\":
                i += 2
                continue
            if c == quote:
                return True
            if c in "\n\r,]}:":
                return False
            i += 1
        return False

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
