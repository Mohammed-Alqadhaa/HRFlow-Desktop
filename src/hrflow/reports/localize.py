"""Turn message keys stored in result tables into readable text for display and export."""

from __future__ import annotations

import polars as pl

from hrflow.i18n import has_key, tr

CODE_COLUMNS = {
    "status",
    "day_type",
    "weekday",
    "change_type",
    "review_status",
    "type",
    "rule",
    "validation",
    "approval",
    "issues",
    "expiry_status",
    "code",
    "flagged",
    "leading_zeros",
}


def localize_token(token: str, lang: str | None = None) -> str:
    token = token.strip()
    if ":" in token and not token.startswith("group:"):
        key, arg = token.split(":", 1)
        if has_key(key):
            return tr(key, lang, value=arg, days=arg)
    if has_key(token):
        return tr(token, lang)
    for prefix in ("code.", "dtype."):
        if has_key(prefix + token):
            return tr(prefix + token, lang)
    return token


def localize_value(value: str | None, lang: str | None = None) -> str | None:
    if value is None:
        return None
    if ", " in value:
        return ", ".join(localize_token(t, lang) for t in value.split(", "))
    return localize_token(value, lang)


def localize_frame(df: pl.DataFrame, lang: str | None = None) -> pl.DataFrame:
    exprs = []
    for c in df.columns:
        if c in CODE_COLUMNS and df.schema[c] == pl.String:
            uniques = df[c].drop_nulls().unique().to_list()
            mapping = {u: localize_value(u, lang) for u in uniques}
            exprs.append(pl.col(c).replace_strict(mapping, default=pl.col(c), return_dtype=pl.String))
    out = df.with_columns(exprs) if exprs else df
    return out.rename({c: column_title(c, lang) for c in out.columns})


def column_title(name: str, lang: str | None = None) -> str:
    key = "col." + name
    return tr(key, lang) if has_key(key) else name


def table_title(key: str, lang: str | None = None) -> str:
    if key.startswith("group:"):
        return key[len("group:") :]
    return tr(key, lang)
