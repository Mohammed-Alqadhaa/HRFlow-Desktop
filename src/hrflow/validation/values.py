"""Parsing of text cells into numbers, dates and times - explicit and explainable.

All parsers return the parsed values *and* a per-value status so that invalid or
ambiguous values are reported instead of being silently converted.

Value statuses:
``ok``, ``empty``, ``invalid``, ``ambiguous`` (e.g. 03/04/2024 could be 3 April or
March 4) and ``hijri_suspect`` (a year such as 1445 that looks like a Hijri year
while a Gregorian format was requested or detected).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

import polars as pl

from hrflow.utils.text import DIGIT_FROM, DIGIT_TO

OK, EMPTY, INVALID, AMBIGUOUS, HIJRI_SUSPECT = "ok", "empty", "invalid", "ambiguous", "hijri_suspect"

# ---------------------------------------------------------------- regexes
RE_INT = r"^[+-]?\d+$"
RE_DEC = r"^[+-]?(\d+\.\d*|\.\d+)$"
RE_THOUSANDS = r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$"
RE_ISO_DATE = r"^\d{4}-\d{1,2}-\d{1,2}$"
RE_ISO_DATETIME = r"^\d{4}-\d{1,2}-\d{1,2}[ T]\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?$"
RE_YMD_SLASH = r"^\d{4}/\d{1,2}/\d{1,2}$"
RE_DMY_ANY = r"^\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}$"
RE_TIME = r"^\d{1,2}:\d{2}(:\d{2})?\s*([AaPp]\.?[Mm]\.?|ص|م)?$"
RE_BOOL = r"(?i)^(true|false|yes|no|y|n|نعم|لا)$"

DATE_FORMATS: dict[str, str] = {
    "auto": "",
    "iso": "%Y-%m-%d",
    "ymd_slash": "%Y/%m/%d",
    "dmy": "%d/%m/%Y",
    "mdy": "%m/%d/%Y",
    "hijri_ymd": "",
    "hijri_dmy": "",
}
"""Supported explicit date formats. ``dmy``/``mdy`` accept ``/``, ``-`` and ``.`` separators."""

GREGORIAN_MIN_YEAR = 1700


def normalize_text(series: pl.Series) -> pl.Series:
    """Strip whitespace and convert Arabic-Indic digits to ASCII (for parsing only)."""
    return series.cast(pl.String).str.strip_chars().str.replace_many(DIGIT_FROM, DIGIT_TO)


# ---------------------------------------------------------------- numbers
@dataclass
class NumberParse:
    values: list[Decimal | None]
    status: list[str]


def parse_decimal(value: str | None) -> Decimal | None:
    """Exact decimal from text. Accepts ``1234.5``, ``1,234.50``, ``(150)``, Arabic digits.

    Returns None for anything that is not unambiguously a number.
    """
    if value is None:
        return None
    s = value.strip().translate(str.maketrans("".join(DIGIT_FROM), "".join(DIGIT_TO)))
    if not s:
        return None
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1].strip()
    if "," in s:
        import re

        if not re.match(RE_THOUSANDS, s):
            return None
        s = s.replace(",", "")
    if s.lower() in ("nan", "inf", "-inf", "+inf", "infinity", "-infinity"):
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    if not d.is_finite():
        return None
    return -d if neg else d


def parse_numbers(series: pl.Series) -> NumberParse:
    values: list[Decimal | None] = []
    status: list[str] = []
    for v in series.to_list():
        if v is None or (isinstance(v, str) and not v.strip()):
            values.append(None)
            status.append(EMPTY)
            continue
        d = parse_decimal(v)
        values.append(d)
        status.append(OK if d is not None else INVALID)
    return NumberParse(values, status)


def numeric_series(series: pl.Series) -> pl.Series:
    """Float view used for *statistics only* (outliers); money uses :func:`parse_decimal`."""
    s = normalize_text(series)
    s = pl.Series(
        s.name, [x.replace(",", "") if x is not None else None for x in s.to_list()], dtype=pl.String
    )
    return s.cast(pl.Float64, strict=False)


# ---------------------------------------------------------------- dates
@dataclass
class DateParse:
    dates: pl.Series  # pl.Date
    status: pl.Series  # pl.String
    format_used: str
    ambiguous: bool = False
    detected: list[str] = field(default_factory=list)

    def count(self, status: str) -> int:
        return int((self.status == status).sum())


def _hijri_to_greg(y: int, m: int, d: int) -> dt.date | None:
    try:
        from hijridate import Hijri

        return Hijri(y, m, d).to_gregorian()
    except (ValueError, OverflowError, ImportError):
        return None


def _parse_hijri(s: pl.Series, order: str) -> pl.Series:
    out: list[dt.date | None] = []
    import re

    pat = re.compile(r"^(\d{1,4})[/.\-](\d{1,2})[/.\-](\d{1,4})")
    for v in s.to_list():
        if v is None:
            out.append(None)
            continue
        m = pat.match(v)
        if not m:
            out.append(None)
            continue
        a, b, c = (int(x) for x in m.groups())
        y, mo, d = (a, b, c) if order == "ymd" else (c, b, a)
        out.append(_hijri_to_greg(y, mo, d) if 1300 <= y <= 1500 else None)
    return pl.Series(s.name, out, dtype=pl.Date)


def _date_part(s: pl.Series) -> pl.Series:
    """For ISO datetimes keep only the date part."""
    return s.str.split_exact(" ", 1).struct.field("field_0").str.split_exact("T", 1).struct.field("field_0")


def _to_date(s: pl.Series, fmt: str) -> pl.Series:
    return s.str.to_date(fmt, strict=False)


def parse_dates(series: pl.Series, fmt: str = "auto") -> DateParse:
    """Parse a text column into dates.

    ``fmt="auto"`` only accepts formats that are unambiguous for the column:
    ISO dates (also produced from real Excel date cells), ``YYYY/MM/DD`` and
    day/month order when at least one value proves the order (e.g. 25/03/2024).
    If the order cannot be proven, affected values get status ``ambiguous`` and
    the caller must ask the user for an explicit format.
    """
    name = series.name
    s = normalize_text(series)
    empty = s.is_null() | (s == "")
    s = s.set(empty, None) if empty.any() else s
    n = s.len()

    if fmt.startswith("hijri"):
        dates = _parse_hijri(s, "ymd" if fmt == "hijri_ymd" else "dmy")
        status = _status(empty, dates.is_not_null(), None, None)
        return DateParse(dates.alias(name), status, fmt)

    iso_like = s.str.contains(RE_ISO_DATE) | s.str.contains(RE_ISO_DATETIME)
    ymd_slash = s.str.contains(RE_YMD_SLASH)
    dmy_like = s.str.contains(RE_DMY_ANY)
    iso_d = _to_date(_date_part(s), "%Y-%m-%d")
    ymd_d = _to_date(s, "%Y/%m/%d")
    unified = s.str.replace_all(r"[.\-]", "/")
    dmy_d = _to_date(unified, "%d/%m/%Y").zip_with(
        dmy_like.fill_null(False), pl.Series([None] * n, dtype=pl.Date)
    )
    mdy_d = _to_date(unified, "%m/%d/%Y").zip_with(
        dmy_like.fill_null(False), pl.Series([None] * n, dtype=pl.Date)
    )

    detected: list[str] = []
    if bool(iso_like.fill_null(False).any()):
        detected.append("iso")
    if bool(ymd_slash.fill_null(False).any()):
        detected.append("ymd_slash")
    ambiguous_mask = None

    if fmt == "iso":
        dates = iso_d
    elif fmt == "ymd_slash":
        dates = ymd_d
    elif fmt == "dmy":
        dates = dmy_d
    elif fmt == "mdy":
        dates = mdy_d
    else:  # auto
        dmy_only = int((dmy_d.is_not_null() & mdy_d.is_null()).sum())
        mdy_only = int((mdy_d.is_not_null() & dmy_d.is_null()).sum())
        both = dmy_d.is_not_null() & mdy_d.is_not_null()
        same = both & (dmy_d == mdy_d)
        if dmy_only and not mdy_only:
            order_d = dmy_d
            if bool(dmy_like.fill_null(False).any()):
                detected.append("dmy")
            ambiguous_mask = None
        elif mdy_only and not dmy_only:
            order_d = mdy_d
            detected.append("mdy")
            ambiguous_mask = None
        else:
            # No proof of the day/month order, or contradictory proof (mixed orders).
            # Only values whose reading is identical either way (e.g. 05/05/2024) are accepted.
            same_mask = same.fill_null(False)
            order_d = dmy_d.zip_with(same_mask, pl.Series([None] * n, dtype=pl.Date))
            ambiguous_mask = (
                dmy_like.fill_null(False) & (dmy_d.is_not_null() | mdy_d.is_not_null()) & ~same_mask
            )
            if bool(dmy_like.fill_null(False).any()):
                detected.append("dmy_or_mdy")
        dates = iso_d.fill_null(ymd_d).fill_null(order_d)

    years = dates.dt.year()
    suspect = (years < GREGORIAN_MIN_YEAR).fill_null(False)
    dates = dates.zip_with(~suspect, pl.Series([None] * n, dtype=pl.Date))
    status = _status(empty, dates.is_not_null(), ambiguous_mask, suspect)
    return DateParse(
        dates.alias(name),
        status,
        fmt,
        ambiguous=ambiguous_mask is not None and bool(ambiguous_mask.any()),
        detected=detected,
    )


def _status(
    empty: pl.Series, ok: pl.Series, ambiguous: pl.Series | None, suspect: pl.Series | None
) -> pl.Series:
    df = pl.DataFrame(
        {
            "e": empty.fill_null(True),
            "o": ok.fill_null(False),
            "a": ambiguous if ambiguous is not None else pl.Series([False] * len(empty)),
            "h": suspect if suspect is not None else pl.Series([False] * len(empty)),
        }
    )
    return df.select(
        pl.when(pl.col("e"))
        .then(pl.lit(EMPTY))
        .when(pl.col("o"))
        .then(pl.lit(OK))
        .when(pl.col("h"))
        .then(pl.lit(HIJRI_SUSPECT))
        .when(pl.col("a"))
        .then(pl.lit(AMBIGUOUS))
        .otherwise(pl.lit(INVALID))
        .alias("status")
    ).to_series()


# ---------------------------------------------------------------- times
@dataclass
class TimeParse:
    minutes: pl.Series  # Int32 minutes since midnight
    status: pl.Series
    seconds: pl.Series | None = None  # seconds part (0-59)


_TIME_EXTRACT = r"^(?:\d{4}-\d{1,2}-\d{1,2}[ T])?(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*([AaPp])?\.?(?:[Mm]\.?)?\s*(ص|م)?$"


def parse_times(series: pl.Series) -> TimeParse:
    """Parse ``8:30``, ``08:30:00``, ``8:30 PM``, ``8:30 م`` or ISO datetimes into minutes."""
    s = normalize_text(series)
    empty = (s.is_null() | (s == "")).fill_null(True)
    g = s.str.extract_groups(_TIME_EXTRACT)
    df = g.struct.unnest()
    df.columns = ["h", "m", "s", "ap", "ar"]
    df = df.with_columns(
        pl.col("h").cast(pl.Int32, strict=False),
        pl.col("m").cast(pl.Int32, strict=False),
        pl.col("s").cast(pl.Int32, strict=False).fill_null(0),
        pl.when(pl.col("ap").str.to_lowercase() == "p")
        .then(pl.lit("pm"))
        .when(pl.col("ap").str.to_lowercase() == "a")
        .then(pl.lit("am"))
        .when(pl.col("ar") == "م")
        .then(pl.lit("pm"))
        .when(pl.col("ar") == "ص")
        .then(pl.lit("am"))
        .otherwise(pl.lit(None))
        .alias("mer"),
    )
    df = df.with_columns(
        pl.when(pl.col("mer").is_null())
        .then(pl.col("h"))
        .when((pl.col("mer") == "am") & (pl.col("h") == 12))
        .then(0)
        .when((pl.col("mer") == "pm") & (pl.col("h") < 12))
        .then(pl.col("h") + 12)
        .otherwise(pl.col("h"))
        .alias("h24"),
        (pl.col("mer").is_not_null() & ((pl.col("h") < 1) | (pl.col("h") > 12))).alias("bad_mer"),
    )
    valid = (
        pl.col("h24").is_not_null()
        & (pl.col("h24") >= 0)
        & (pl.col("h24") <= 23)
        & (pl.col("m") >= 0)
        & (pl.col("m") <= 59)
        & (pl.col("s") <= 59)
        & ~pl.col("bad_mer")
    )
    out = df.select(
        pl.when(valid)
        .then(pl.col("h24") * 60 + pl.col("m"))
        .otherwise(None)
        .cast(pl.Int32)
        .alias(series.name)
    ).to_series()
    secs = df.select(pl.when(valid).then(pl.col("s")).otherwise(None).cast(pl.Int32)).to_series()
    status = _status(empty, out.is_not_null(), None, None)
    return TimeParse(out, status, secs)


def format_minutes(minutes: int | None) -> str | None:
    if minutes is None:
        return None
    sign = "-" if minutes < 0 else ""
    minutes = abs(minutes)
    return f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"


def parse_time_value(value: str) -> int | None:
    r = parse_times(pl.Series("t", [value], dtype=pl.String))
    v = r.minutes[0]
    return None if v is None else int(v)


def parse_date_value(value: str, fmt: str = "auto") -> dt.date | None:
    r = parse_dates(pl.Series("d", [value], dtype=pl.String), fmt)
    return r.dates[0]
