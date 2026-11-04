"""Protection against spreadsheet formula injection (CSV injection).

A cell such as ``=HYPERLINK("http://evil", "click")`` coming from an HR system
would be executed when an exported CSV is opened in Excel. HRFlow never writes
cell text as a formula:

* Excel exports write every text cell with ``write_string`` (never as a formula).
* CSV exports prefix dangerous text with an apostrophe, as recommended by OWASP.

Plain numbers such as ``-150`` or ``+966...`` phone numbers that are purely numeric
are left unchanged because they cannot be interpreted as formulas.
"""

from __future__ import annotations

import re

_DANGEROUS_START = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")
_PLAIN_NUMBER = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")


def is_formula_like(value: str) -> bool:
    if not value:
        return False
    if value.startswith(_DANGEROUS_START):
        return not _PLAIN_NUMBER.match(value)
    return False


def escape_formula(value: str | None) -> str | None:
    """Return the value made safe for CSV output (prefix ``'`` when formula-like)."""
    if value is None:
        return None
    if is_formula_like(value):
        return "'" + value
    return value
