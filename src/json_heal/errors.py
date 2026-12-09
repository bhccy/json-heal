"""Exceptions raised by ``json-heal``."""

from __future__ import annotations


class JSONHealError(ValueError):
    """Raised when the input cannot be healed into a JSON value.

    It subclasses :class:`ValueError`, so callers that already handle
    ``json.JSONDecodeError`` around a parse can catch this too.
    """

    def __init__(self, message: str, *, text: str = "", position: int = -1) -> None:
        super().__init__(message)
        self.text = text
        self.position = position

    def __reduce__(self):  # keep pickling simple
        return (self.__class__, (str(self),))
