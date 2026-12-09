"""json-heal — repair malformed JSON from LLM output.

Zero dependencies, Python 3.9+.

    >>> import json_heal
    >>> json_heal.loads("{name: 'alice', age: 30,}")
    {'name': 'alice', 'age': 30}
"""

from __future__ import annotations

from .api import HealResult, extract_all, heal, heal_all, loads
from .codes import RepairCode
from .errors import JSONHealError
from .parser import Parser

__version__ = "0.1.0"
__all__ = [
    "JSONHealError",
    "HealResult",
    "Parser",
    "RepairCode",
    "__version__",
    "extract_all",
    "heal",
    "heal_all",
    "loads",
]
