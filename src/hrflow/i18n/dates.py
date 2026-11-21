"""Dates in words, in the interface language (review finding D-20: "2026 October" in the Arabic screens).

Gregorian months with the Arabic names used in Saudi workplaces. Digits stay Western (0-9), as in the
rest of HRFlow and in the source spreadsheets.
"""

from __future__ import annotations

import datetime as dt
import re

from hrflow.i18n import language

MONTHS_EN = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
MONTHS_AR = (
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
)
ARABIC_INDIC = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def month_name(month: int, lang: str | None = None) -> str:
    names = MONTHS_AR if (lang or language()) == "ar" else MONTHS_EN
    return names[month - 1]


def month_year(d: dt.date, lang: str | None = None) -> str:
    """ "أكتوبر 2026" / "October 2026"."""
    return f"{month_name(d.month, lang)} {d.year}"


def long_date(d: dt.date, lang: str | None = None) -> str:
    """ "31 أكتوبر 2026" / "31 October 2026"."""
    return f"{d.day} {month_name(d.month, lang)} {d.year}"


def parse_date(text: str) -> dt.date | None:
    """Read a typed date: 31/10/2026, 31-10-2026, 31.10.2026, 2026-10-31 (Arabic-Indic digits too).

    Day first, as written in Saudi Arabia, unless the year comes first. Returns ``None`` when the text
    is not a real date.
    """
    t = (text or "").strip().translate(ARABIC_INDIC)
    t = t.replace("‏", "").replace("‎", "").replace("؜", "")
    m = re.fullmatch(r"(\d{4})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})", t)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.fullmatch(r"(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{2}|\d{4})", t)
        if not m:
            return None
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
    try:
        return dt.date(y, mo, d)
    except ValueError:
        return None


def short_date(d: dt.date) -> str:
    """The typed form shown in date fields: 31/10/2026."""
    return f"{d.day:02d}/{d.month:02d}/{d.year}"
