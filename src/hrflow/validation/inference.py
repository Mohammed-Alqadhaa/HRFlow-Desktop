"""Column type inference.

Each non-empty value is classified with simple patterns (integer, decimal, date,
time, boolean, text). A column is given a type when at least ``THRESHOLD`` of its
non-empty values share it; the remaining values are reported as invalid for that
type. Integer columns where any value has a leading zero are classified as
*identifier* (kept as text, leading zeros preserved).
"""

from __future__ import annotations

from dataclasses import dataclass

import polars as pl

from hrflow.validation import values as V

THRESHOLD = 0.8
DATE_THRESHOLD = 0.6

TEXT, INTEGER, DECIMAL, DATE, DATETIME, TIME, BOOLEAN, IDENTIFIER, EMPTY = (
    "text",
    "integer",
    "decimal",
    "date",
    "datetime",
    "time",
    "boolean",
    "identifier",
    "empty",
)


@dataclass
class ColumnType:
    name: str
    type: str
    non_empty: int
    matching: int
    invalid_mask: pl.Series | None  # True where the value does not fit the inferred type
    leading_zeros: bool = False


def classify(series: pl.Series) -> pl.DataFrame:
    s = V.normalize_text(series)
    return pl.DataFrame(
        {
            "empty": (s.is_null() | (s == "")).fill_null(True),
            "int": s.str.contains(V.RE_INT).fill_null(False),
            "dec": (s.str.contains(V.RE_DEC) | s.str.contains(V.RE_THOUSANDS)).fill_null(False),
            "date": (
                s.str.contains(V.RE_ISO_DATE) | s.str.contains(V.RE_YMD_SLASH) | s.str.contains(V.RE_DMY_ANY)
            ).fill_null(False),
            "datetime": s.str.contains(V.RE_ISO_DATETIME).fill_null(False),
            "time": s.str.contains(V.RE_TIME).fill_null(False),
            "bool": s.str.contains(V.RE_BOOL).fill_null(False),
            "lz": s.str.contains(r"^0\d+$").fill_null(False),
        }
    )


def infer_column(series: pl.Series) -> ColumnType:
    c = classify(series)
    non_empty = int((~c["empty"]).sum())
    name = series.name
    if non_empty == 0:
        return ColumnType(name, EMPTY, 0, 0, None)

    def share(mask: pl.Series) -> int:
        return int((mask & ~c["empty"]).sum())

    n_int = share(c["int"])
    n_num = share(c["int"] | c["dec"])
    n_date = share(c["date"] | c["datetime"])
    n_dt = share(c["datetime"])
    n_time = share(c["time"])
    n_bool = share(c["bool"])
    lz = bool((c["lz"]).any())

    def result(typ: str, mask: pl.Series, matching: int) -> ColumnType:
        invalid = ~mask & ~c["empty"]
        return ColumnType(name, typ, non_empty, matching, invalid, lz)

    if n_int == non_empty and lz:
        return ColumnType(name, IDENTIFIER, non_empty, non_empty, None, True)
    if n_num / non_empty >= THRESHOLD:
        if lz and n_int == n_num:
            return result(IDENTIFIER, c["int"], n_int)
        return result(INTEGER if n_int == n_num else DECIMAL, c["int"] | c["dec"], n_num)
    if n_date / non_empty >= DATE_THRESHOLD:
        typ = DATETIME if n_dt / non_empty >= THRESHOLD else DATE
        return result(typ, c["date"] | c["datetime"], n_date)
    if n_time / non_empty >= DATE_THRESHOLD:
        return result(TIME, c["time"], n_time)
    if n_bool / non_empty >= THRESHOLD:
        return result(BOOLEAN, c["bool"], n_bool)
    return ColumnType(name, TEXT, non_empty, non_empty, None, lz)


def infer_types(df: pl.DataFrame, columns: list[str]) -> dict[str, ColumnType]:
    return {c: infer_column(df[c]) for c in columns}
