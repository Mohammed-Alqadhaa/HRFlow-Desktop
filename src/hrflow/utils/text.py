"""Text normalisation helpers (digits, whitespace, header names)."""

from __future__ import annotations

import re
import unicodedata

ARABIC_INDIC = "٠١٢٣٤٥٦٧٨٩"
PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
DIGIT_FROM = [*list(ARABIC_INDIC + PERSIAN_DIGITS), "٫", "٬"]
DIGIT_TO = [*list("0123456789" * 2), ".", ","]
_DIGIT_TABLE = str.maketrans("".join(DIGIT_FROM), "".join(DIGIT_TO))

_WS_RE = re.compile(r"\s+")
_HEADER_STRIP = re.compile(r"[\s_\-./\\()\[\]:#]+")


def to_ascii_digits(value: str) -> str:
    """Convert Arabic-Indic / Persian digits and separators to ASCII."""
    return value.translate(_DIGIT_TABLE)


def has_non_ascii_digits(value: str) -> bool:
    return any(ch in DIGIT_FROM for ch in value)


def collapse_ws(value: str) -> str:
    """Trim and collapse internal runs of whitespace (incl. non-breaking spaces)."""
    return _WS_RE.sub(" ", value.replace(" ", " ")).strip()


def normalize_header(name: str) -> str:
    """Normalised key for matching column headers ("Employee_ID " == "employee id").

    Arabic letter variants that are commonly typed interchangeably are unified
    (alef forms, taa marbuta / haa, alef maqsura / yaa) and tatweel is removed.
    """
    s = unicodedata.normalize("NFKC", name).casefold()
    s = s.replace("ـ", "")  # tatweel
    s = re.sub("[إأآٱ]", "ا", s)
    s = s.replace("ة", "ه").replace("ى", "ي")
    s = _HEADER_STRIP.sub("", s)
    return s


def excel_column_letter(index: int) -> str:
    """0-based column index -> Excel letters (0 -> A, 26 -> AA)."""
    letters = ""
    n = index + 1
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def safe_sheet_name(name: str, used: set[str] | None = None) -> str:
    """Excel worksheet names: max 31 chars, no []:*?/\\ and unique (case-insensitive)."""
    cleaned = re.sub(r"[\[\]:*?/\\]", "_", name).strip("'").strip() or "Sheet"
    cleaned = cleaned[:31]
    if used is None:
        return cleaned
    base = cleaned
    i = 2
    while cleaned.casefold() in {u.casefold() for u in used}:
        suffix = f" ({i})"
        cleaned = base[: 31 - len(suffix)] + suffix
        i += 1
    used.add(cleaned)
    return cleaned


_LRM = "\u200e"


def ltr(text: str) -> str:
    """A number, date or identifier that must read left to right inside a right-to-left cell.

    "-1250.00" otherwise shows as "1250.00-" and "-79" as "79-" in Arabic tables (finding D-21).
    Left-to-right marks are used rather than isolates because every Qt widget lays them out the same way.
    """
    return f"{_LRM}{text}{_LRM}" if text and any(ch.isdigit() for ch in text) else text


def isolate(text: str) -> str:
    """Wrap text in Unicode first-strong isolates so file names, IDs and numbers keep
    their own direction inside Arabic (right-to-left) sentences."""
    return f"⁨{text}⁩" if text else text


_RLM = "‏"


def rtl_paragraph(text: str) -> str:
    """Make an Arabic UI sentence that starts with a Latin word (e.g. "Excel أو CSV…") lay out
    right-to-left: Qt picks the paragraph direction from the first strong character."""
    for ch in text:
        bidi = unicodedata.bidirectional(ch)
        if bidi in ("R", "AL"):
            return text
        if bidi == "L":
            return _RLM + text if any(unicodedata.bidirectional(c) in ("R", "AL") for c in text) else text
    return text
