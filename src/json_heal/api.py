"""Public API: :func:`loads`, :func:`heal`, :func:`extract_all`."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, List

from .document import extract, locate
from .errors import JSONHealError


@dataclass
class HealResult:
    """Everything :func:`heal` learned about one JSON document.

    Attributes:
        data: The decoded Python object.
        fixed_json: Valid JSON text for ``data``.  When any repair was applied
            this is a canonical, pretty-printed rendering; otherwise it is the
            input's own JSON text.
        repairs: Names of the repairs that were applied, in order of first use
            (see :class:`json_heal.codes.RepairCode`).  Empty means the input
            was already valid JSON.
        original: The text that was passed to :func:`heal`.
        duplicate_keys: Names of the object keys that occurred more than once,
            in the order they were first repeated.  JSON keeps the last value,
            so the earlier ones are lost; this tells you which.
    """

    data: Any
    fixed_json: str
    repairs: List[str] = field(default_factory=list)
    original: str = ""
    duplicate_keys: List[str] = field(default_factory=list)

    @property
    def was_repaired(self) -> bool:
        """True when at least one repair had to be applied."""
        return bool(self.repairs)

    def __repr__(self) -> str:  # keep huge documents out of tracebacks
        return (
            "HealResult(data={!r}, repairs={!r}, was_repaired={!r})".format(
                self.data, self.repairs, self.was_repaired
            )
        )


def _require_text(text: Any) -> str:
    if isinstance(text, (bytes, bytearray)):
        raise TypeError(
            "json_heal expects str; decode bytes first (e.g. data.decode('utf-8'))"
        )
    if not isinstance(text, str):
        raise TypeError("json_heal expects a str, got %r" % type(text).__name__)
    return text


def heal(text: str) -> HealResult:
    """Repair ``text`` and return the decoded value plus a repair report.

    Args:
        text: A JSON document, or text that contains one.

    Returns:
        A :class:`HealResult`.

    Raises:
        JSONHealError: If no JSON value could be recovered.
        TypeError: If ``text`` is not a :class:`str`.

    Example:
        >>> heal("{'a': 1,}")
        HealResult(data={'a': 1}, repairs=['single_quoted_string', 'trailing_comma'], was_repaired=True)
    """
    source = _require_text(text)
    located = locate(source)
    if located.repairs:
        fixed_json = json.dumps(located.data, ensure_ascii=False, indent=2)
    else:
        fixed_json = located.text
    return HealResult(
        data=located.data,
        fixed_json=fixed_json,
        repairs=list(located.repairs),
        original=source,
        duplicate_keys=list(located.duplicate_keys),
    )


def loads(text: str, *, strict: bool = False) -> Any:
    """Parse JSON that may be broken.

    Args:
        text: JSON text, possibly wrapped in prose or a code fence.
        strict: When true, behave exactly like :func:`json.loads` and raise
            :class:`json.JSONDecodeError` instead of repairing.

    Returns:
        The decoded Python object.

    Example:
        >>> loads('Here you go: {"a": 1,} Hope it helps!')
        {'a': 1}
    """
    if strict:
        return json.loads(text)
    return heal(text).data


def heal_all(text: str) -> List[HealResult]:
    """Repair every JSON document found in ``text``.

    Like :func:`extract_all`, but each item keeps its own repair report.
    """
    return [
        HealResult(
            data=item.data,
            fixed_json=(
                json.dumps(item.data, ensure_ascii=False, indent=2)
                if item.repairs
                else item.text
            ),
            repairs=list(item.repairs),
            original=item.text,
            duplicate_keys=list(item.duplicate_keys),
        )
        for item in extract(_require_text(text))
    ]


def extract_all(text: str) -> List[Any]:
    """Find and decode every JSON value in a long text.

    Code fences are handled first; plain objects and arrays outside fences are
    collected in document order.  Spans that cannot be decoded are skipped.

    Args:
        text: A long LLM answer, log line, or any text holding several values.

    Returns:
        A list of decoded Python objects (possibly empty).

    Example:
        >>> extract_all('A: ```json\\n{"a": 1}\\n``` and B: [2, 3,]')
        [{'a': 1}, [2, 3]]
    """
    return [item.data for item in extract(_require_text(text))]
