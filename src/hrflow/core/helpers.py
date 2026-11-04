"""Small vectorised helpers shared by the processing modules."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

import polars as pl

from hrflow.core.models import ROW_COL, Dataset, Finding, Severity

KEY_SEP = " | "


def blank(col: str) -> pl.Expr:
    """True when a text cell is missing or only whitespace."""
    return pl.col(col).is_null() | (pl.col(col).str.strip_chars() == "")


def key_expr(cols: Sequence[str], alias: str = "__key__") -> pl.Expr:
    """Display/matching key built from one or more columns (trimmed)."""
    parts = [pl.col(c).cast(pl.String).str.strip_chars().fill_null("") for c in cols]
    if len(parts) == 1:
        return parts[0].alias(alias)
    return pl.concat_str(parts, separator=KEY_SEP).alias(alias)


def key_missing_expr(cols: Sequence[str]) -> pl.Expr:
    expr = pl.lit(False)
    for c in cols:
        expr = expr | blank(c)
    return expr


def findings_from_rows(
    df: pl.DataFrame,
    code: str,
    severity: Severity,
    source: str,
    column: str | None = None,
    key_col: str | None = None,
    value_col: str | None = None,
    params: dict[str, Any] | None = None,
    param_cols: dict[str, str] | None = None,
) -> list[Finding]:
    """One finding per row of ``df`` (which must contain ``ROW_COL``)."""
    out: list[Finding] = []
    cols = [ROW_COL]
    if key_col:
        cols.append(key_col)
    if value_col and value_col not in cols:
        cols.append(value_col)
    pcols = param_cols or {}
    cols += [c for c in pcols.values() if c not in cols]
    sub = df.select([c for c in cols if c in df.columns])
    for rec in sub.iter_rows(named=True):
        p = dict(params or {})
        for name, c in pcols.items():
            p[name] = rec.get(c)
        val = rec.get(value_col) if value_col else None
        out.append(
            Finding(
                code,
                severity,
                p,
                source,
                rec.get(ROW_COL),
                column,
                None if not key_col else (str(rec.get(key_col)) if rec.get(key_col) is not None else None),
                None if val is None else str(val),
            )
        )
    return out


def duplicate_groups(df: pl.DataFrame, cols: Sequence[str]) -> pl.DataFrame:
    """Rows whose (trimmed) key over ``cols`` occurs more than once; blank keys excluded.

    Adds ``__key__`` and ``__dup_count__`` columns.
    """
    tmp = df.with_columns(key_expr(cols)).filter(~key_missing_expr(cols))
    return (
        tmp.with_columns(pl.len().over("__key__").alias("__dup_count__"))
        .filter(pl.col("__dup_count__") > 1)
        .sort(["__key__", ROW_COL])
    )


def rows_of(df: pl.DataFrame, mask: pl.Expr) -> list[int]:
    return df.filter(mask)[ROW_COL].to_list()


def missing_counts(ds: Dataset, columns: Iterable[str] | None = None) -> dict[str, int]:
    cols = list(columns) if columns is not None else ds.columns
    if not cols or ds.height == 0:
        return dict.fromkeys(cols, 0)
    res = ds.df.select([blank(c).sum().alias(c) for c in cols]).row(0)
    return dict(zip(cols, (int(x) for x in res), strict=True))


def empty_row_mask(df: pl.DataFrame, columns: Sequence[str]) -> pl.Series:
    if not columns:
        return pl.Series([True] * df.height)
    expr = pl.lit(True)
    for c in columns:
        expr = expr & blank(c)
    return df.select(expr.alias("m")).to_series()


def first_rows_label(rows: list[int], limit: int = 5) -> str:
    shown = ", ".join(str(r) for r in rows[:limit])
    return shown + (f" (+{len(rows) - limit})" if len(rows) > limit else "")


def require_columns(ds: Dataset, cols: Iterable[str | None]) -> list[str]:
    """Return the requested column names that do not exist in the dataset."""
    return [c for c in cols if c and c not in ds.df.columns]
