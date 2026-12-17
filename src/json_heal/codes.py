"""Names of the repairs ``json-heal`` can apply.

Every repair name is a short, stable identifier.  ``HealResult.repairs`` holds
these names in the order the repairs were first applied, so a caller can log
them or show them to a user.  They are also documented in the README table.
"""

from __future__ import annotations


class RepairCode:
    """Stable identifiers used in :attr:`json_heal.HealResult.repairs`."""

    REMOVED_BOM = "removed_bom"
    EXTRACTED_CODE_FENCE = "extracted_code_fence"
    STRIPPED_WRAPPING_TEXT = "stripped_wrapping_text"
    IGNORED_TRAILING_CONTENT = "ignored_trailing_content"
    REMOVED_COMMENT = "removed_comment"
    TRAILING_COMMA = "trailing_comma"
    STRAY_COMMA = "stray_comma"
    MISSING_COMMA = "missing_comma"
    SINGLE_QUOTED_STRING = "single_quoted_string"
    SMART_QUOTES = "smart_quotes"
    DUPLICATE_KEY = "duplicate_key"
    MISMATCHED_CLOSER = "mismatched_closer"
    UNQUOTED_KEY = "unquoted_key"
    UNQUOTED_STRING = "unquoted_string"
    NORMALIZED_LITERAL = "normalized_literal"
    UNTERMINATED_STRING = "unterminated_string"
    ESCAPED_CONTROL_CHARACTER = "escaped_control_character"
    INVALID_ESCAPE = "invalid_escape"
    CLOSED_TRUNCATED_JSON = "closed_truncated_json"
    DROPPED_INCOMPLETE_KEY = "dropped_incomplete_key"
    INSERTED_NULL = "inserted_null"
    SKIPPED_CHARACTER = "skipped_character"


# Module-level aliases keep the parser readable.
REMOVED_BOM = RepairCode.REMOVED_BOM
EXTRACTED_CODE_FENCE = RepairCode.EXTRACTED_CODE_FENCE
STRIPPED_WRAPPING_TEXT = RepairCode.STRIPPED_WRAPPING_TEXT
IGNORED_TRAILING_CONTENT = RepairCode.IGNORED_TRAILING_CONTENT
REMOVED_COMMENT = RepairCode.REMOVED_COMMENT
TRAILING_COMMA = RepairCode.TRAILING_COMMA
STRAY_COMMA = RepairCode.STRAY_COMMA
MISSING_COMMA = RepairCode.MISSING_COMMA
SINGLE_QUOTED_STRING = RepairCode.SINGLE_QUOTED_STRING
SMART_QUOTES = RepairCode.SMART_QUOTES
DUPLICATE_KEY = RepairCode.DUPLICATE_KEY
MISMATCHED_CLOSER = RepairCode.MISMATCHED_CLOSER
UNQUOTED_KEY = RepairCode.UNQUOTED_KEY
UNQUOTED_STRING = RepairCode.UNQUOTED_STRING
NORMALIZED_LITERAL = RepairCode.NORMALIZED_LITERAL
UNTERMINATED_STRING = RepairCode.UNTERMINATED_STRING
ESCAPED_CONTROL_CHARACTER = RepairCode.ESCAPED_CONTROL_CHARACTER
INVALID_ESCAPE = RepairCode.INVALID_ESCAPE
CLOSED_TRUNCATED_JSON = RepairCode.CLOSED_TRUNCATED_JSON
DROPPED_INCOMPLETE_KEY = RepairCode.DROPPED_INCOMPLETE_KEY
INSERTED_NULL = RepairCode.INSERTED_NULL
SKIPPED_CHARACTER = RepairCode.SKIPPED_CHARACTER

ALL_CODES = [
    value
    for name, value in vars(RepairCode).items()
    if not name.startswith("_") and isinstance(value, str)
]
