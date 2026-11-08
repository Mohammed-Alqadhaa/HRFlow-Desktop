"""Universal file comparison (Feature 6).

Records are matched on user-selected key columns (composite keys supported).
Rows with a missing key or a key that appears more than once in the same file
cannot be matched reliably; they are reported and excluded from matching rather
than guessed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import polars as pl

from hrflow.core.errors import ConfigError
from hrflow.core.helpers import findings_from_rows, key_expr, key_missing_expr
from hrflow.core.models import (
    ROW_COL,
    Dataset,
    Finding,
    InputSummary,
    OutputTable,
    Severity,
    TaskResult,
)
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.core.roles import auto_map, match_score
from hrflow.validation.values import parse_decimal

O, N = "o::", "n::"


@dataclass
class CompareConfig:
    key_columns: list[str]
    compare_columns: list[str] | None = None
    trim: bool = True
    ignore_case: bool = False
    numeric_tolerant: bool = True
    column_map: dict[str, str] = field(default_factory=dict)
    """Optional mapping new-file column -> old-file column when headers differ."""


def _norm(col: str, cfg: CompareConfig) -> pl.Expr:
    e = pl.col(col).cast(pl.String)
    if cfg.trim:
        e = e.str.strip_chars().str.replace_all(r"\s+", " ")
        e = pl.when(e == "").then(None).otherwise(e)
    if cfg.ignore_case:
        e = e.str.to_lowercase()
    return e


def _prepare(
    ds: Dataset,
    keys: list[str],
    prefix: str,
    label: str,
    F: list[Finding],
    rename: dict[str, str] | None = None,
) -> tuple[pl.DataFrame, set[str]]:
    """Key the rows; report missing and duplicated keys. Returns the uniquely keyed rows and the
    set of duplicated keys (which the caller excludes from matching in *both* files)."""
    df = ds.df
    if rename:
        df = df.rename({k: v for k, v in rename.items() if k in df.columns and k != v})
    df = df.with_columns(key_expr(keys))
    miss = df.filter(key_missing_expr(keys))
    F += findings_from_rows(
        miss,
        "MISSING_KEY",
        Severity.ERROR,
        label,
        ", ".join(keys),
        "__key__",
        params={"columns": ", ".join(keys)},
    )
    df = df.filter(~key_missing_expr(keys))
    df = df.with_columns(pl.len().over("__key__").alias("__n"))
    dup = df.filter(pl.col("__n") > 1).sort(["__key__", ROW_COL])
    F += findings_from_rows(
        dup,
        "DUPLICATE_KEY",
        Severity.REVIEW,
        label,
        ", ".join(keys),
        "__key__",
        params={"columns": ", ".join(keys)},
        param_cols={"count": "__n"},
    )
    dup_keys = set(dup["__key__"].to_list())
    df = df.filter(pl.col("__n") == 1).drop("__n")
    return df.rename({c: prefix + c for c in df.columns if c != "__key__"}), dup_keys


def compare_datasets(
    old: Dataset, new: Dataset, cfg: CompareConfig, progress: Progress = NULL_PROGRESS
) -> TaskResult:
    if not cfg.key_columns:
        raise ConfigError("err.no_key")
    new_cols = [cfg.column_map.get(c, c) for c in new.columns]
    missing_old = [k for k in cfg.key_columns if k not in old.columns]
    missing_new = [k for k in cfg.key_columns if k not in new_cols]
    if missing_old or missing_new:
        raise ConfigError("err.key_missing_in_file", columns=", ".join(missing_old + missing_new))

    res = TaskResult("compare", inputs=[InputSummary.of(old, "old"), InputSummary.of(new, "new")])
    F = res.findings
    common = [c for c in old.columns if c in new_cols]
    compare_cols = [c for c in (cfg.compare_columns or common) if c in common and c not in cfg.key_columns]
    for c in old.columns:
        if c not in new_cols:
            F.append(Finding("COLUMN_ONLY_IN_OLD", Severity.INFO, {"column": c}, old.label, column=c))
    for c in new_cols:
        if c not in old.columns:
            F.append(Finding("COLUMN_ONLY_IN_NEW", Severity.INFO, {"column": c}, new.label, column=c))

    id_col = auto_map(common, ["employee_id"]).get("employee_id")
    if (
        id_col
        and id_col not in cfg.key_columns
        and all(match_score("name", k) >= 90 for k in cfg.key_columns)
    ):
        F.append(Finding("KEY_IS_NAME", Severity.WARNING, {"id_column": id_col}, ""))

    o, dup_old = _prepare(old, cfg.key_columns, O, old.label, F)
    n, dup_new = _prepare(new, cfg.key_columns, N, new.label, F, cfg.column_map)
    # A key duplicated in either file cannot be matched: leave it out of both files. Otherwise the
    # single record on the other side would be reported as added or removed (e.g. an employee
    # listed twice this month would appear "missing" from this month).
    ambiguous = dup_old | dup_new
    if ambiguous:
        o = o.filter(~pl.col("__key__").is_in(list(ambiguous)))
        n = n.filter(~pl.col("__key__").is_in(list(ambiguous)))
    progress.update(0.2, "stage.comparing")

    j = o.join(n, on="__key__", how="full", coalesce=True)
    added = j.filter(pl.col(O + ROW_COL).is_null())
    removed = j.filter(pl.col(N + ROW_COL).is_null())
    both = j.filter(pl.col(O + ROW_COL).is_not_null() & pl.col(N + ROW_COL).is_not_null())
    progress.update(0.35, "stage.comparing")

    parts: list[pl.DataFrame] = []
    for i, c in enumerate(compare_cols):
        diff = both.filter(_norm(O + c, cfg).ne_missing(_norm(N + c, cfg)))
        if cfg.numeric_tolerant and diff.height:
            keep = [
                not (
                    a is not None
                    and b is not None
                    and (da := parse_decimal(a)) is not None
                    and (db := parse_decimal(b)) is not None
                    and da == db
                )
                for a, b in zip(diff[O + c].to_list(), diff[N + c].to_list(), strict=True)
            ]
            diff = diff.filter(pl.Series(keep, dtype=pl.Boolean))
        if diff.height:
            parts.append(
                diff.select(
                    pl.col("__key__").alias("key"),
                    pl.lit(c).alias("column"),
                    pl.col(O + c).alias("old_value"),
                    pl.col(N + c).alias("new_value"),
                    pl.col(O + ROW_COL).alias("old_row"),
                    pl.col(N + ROW_COL).alias("new_row"),
                )
            )
        progress.update(0.35 + 0.55 * (i + 1) / max(len(compare_cols), 1), "stage.comparing")

    schema = {
        "key": pl.String,
        "column": pl.String,
        "old_value": pl.String,
        "new_value": pl.String,
        "old_row": pl.Int64,
        "new_row": pl.Int64,
    }
    cells = pl.concat(parts) if parts else pl.DataFrame(schema=schema)
    cells = cells.sort(["old_row", "column"])
    modified = cells.group_by("key", maintain_order=True).agg(
        pl.col("column").str.join(", ").alias("changed_columns"),
        pl.len().alias("changes"),
        pl.col("old_row").first(),
        pl.col("new_row").first(),
    )
    unchanged = both.height - modified.height

    key_label = " + ".join(cfg.key_columns)
    added_out = added.select(
        pl.col("__key__").alias(key_label),
        pl.col(N + ROW_COL).alias("new_row"),
        *[pl.col(N + c).alias(c) for c in new_cols if c not in cfg.key_columns],
    )
    removed_out = removed.select(
        pl.col("__key__").alias(key_label),
        pl.col(O + ROW_COL).alias("old_row"),
        *[pl.col(O + c).alias(c) for c in old.columns if c not in cfg.key_columns],
    )
    cells_out = cells.rename({"key": key_label})
    modified_out = modified.rename({"key": key_label})

    res.outputs = [
        OutputTable("out.cell_changes", cells_out, primary=True),
        OutputTable("out.modified_records", modified_out),
        OutputTable("out.added_records", added_out, user_data=True),
        OutputTable("out.removed_records", removed_out, user_data=True),
    ]
    dup_n = sum(1 for f in F if f.code == "DUPLICATE_KEY")
    miss_n = sum(1 for f in F if f.code == "MISSING_KEY")
    res.stats = {
        "input_records": old.height + new.height,
        "output_records": added.height + removed.height + modified.height,
        "valid_records": both.height + added.height + removed.height,
        "invalid_records": dup_n + miss_n,
        "duplicate_candidates": dup_n,
        "missing_values": miss_n,
        "proposed_changes": cells.height,
        "unresolved": sum(1 for f in F if f.severity in (Severity.ERROR, Severity.REVIEW)),
    }
    res.extra_stats = [
        ("stat.added", added.height),
        ("stat.removed", removed.height),
        ("stat.modified", modified.height),
        ("stat.unchanged", unchanged),
        ("stat.changed_cells", cells.height),
    ]
    res.rules = [
        ("rule.key_columns", ", ".join(cfg.key_columns)),
        ("rule.compared_columns", ", ".join(compare_cols) or "-"),
        ("rule.trim", cfg.trim),
        ("rule.ignore_case", cfg.ignore_case),
        ("rule.numeric_tolerant", cfg.numeric_tolerant),
    ]
    progress.update(1.0, "stage.comparing", force=True)
    return res
