"""Department / group reports (Feature 10).

Pay and identity columns are excluded by default: a column whose name suggests
salary, bank or ID data is only exported when the user explicitly allows
sensitive columns. Every exclusion is listed in the findings.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import polars as pl

from hrflow.core.errors import ConfigError
from hrflow.core.helpers import blank
from hrflow.core.models import ROW_COL, Dataset, Finding, InputSummary, OutputTable, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.core.roles import is_sensitive_column

MAX_GROUP_SHEETS = 200


@dataclass
class DepartmentReportConfig:
    group_by: list[str]
    columns: list[str] = field(default_factory=list)  # empty = all columns
    allow_sensitive: bool = False
    sheet_per_group: bool = True
    missing_data_summary: bool = True
    blank_label: str = "(blank)"


def department_report(
    ds: Dataset, cfg: DepartmentReportConfig, progress: Progress = NULL_PROGRESS
) -> TaskResult:
    if not cfg.group_by:
        raise ConfigError("err.no_group_column")
    missing = [c for c in [*cfg.group_by, *cfg.columns] if c not in ds.columns]
    if missing:
        raise ConfigError("err.columns_missing", columns=", ".join(missing))
    res = TaskResult("department", inputs=[InputSummary.of(ds)])
    F = res.findings

    selected = cfg.columns or ds.columns
    included: list[str] = []
    for c in selected:
        if c in cfg.group_by:
            continue
        if is_sensitive_column(c) and not cfg.allow_sensitive:
            F.append(
                Finding("SENSITIVE_COLUMN_EXCLUDED", Severity.WARNING, {"column": c}, ds.label, column=c)
            )
            continue
        if is_sensitive_column(c):
            F.append(
                Finding("SENSITIVE_COLUMN_INCLUDED", Severity.WARNING, {"column": c}, ds.label, column=c)
            )
        included.append(c)

    df = ds.df.with_columns(
        [
            pl.col(g).str.strip_chars().fill_null(cfg.blank_label).replace("", cfg.blank_label).alias(g)
            for g in cfg.group_by
        ]
    )
    group_label = pl.concat_str([pl.col(g) for g in cfg.group_by], separator=" / ").alias("__group")
    df = df.with_columns(group_label)

    summary = df.group_by(cfg.group_by).agg(pl.len().alias("records")).sort(cfg.group_by)
    if cfg.missing_data_summary and included:
        miss = df.group_by(cfg.group_by).agg([blank(c).sum().alias(c) for c in included]).sort(cfg.group_by)
        miss = miss.with_columns(pl.sum_horizontal(included).alias("total_missing"))
        res.outputs.append(OutputTable("out.missing_by_group", miss, user_data=True))
    res.outputs.insert(0, OutputTable("out.group_summary", summary, user_data=True))
    progress.update(0.3, "stage.grouping")

    out_cols = [*cfg.group_by, *included]
    combined = df.select(pl.col(ROW_COL).alias("Source row"), *out_cols).sort([*cfg.group_by, "Source row"])
    res.outputs.insert(0, OutputTable("out.combined_report", combined, primary=True, user_data=True))

    groups = df["__group"].unique().sort().to_list()
    if cfg.sheet_per_group:
        if len(groups) > MAX_GROUP_SHEETS:
            F.append(
                Finding(
                    "TOO_MANY_GROUPS",
                    Severity.WARNING,
                    {"count": len(groups), "max": MAX_GROUP_SHEETS},
                    ds.label,
                )
            )
        else:
            for i, g in enumerate(groups):
                part = df.filter(pl.col("__group") == g).select(
                    pl.col(ROW_COL).alias("Source row"), *out_cols
                )
                res.outputs.append(OutputTable("group:" + g, part, user_data=True))
                progress.update(0.3 + 0.6 * (i + 1) / len(groups), "stage.grouping")

    res.stats = {
        "input_records": ds.height,
        "output_records": combined.height,
        "valid_records": combined.height,
        "invalid_records": 0,
        "duplicate_candidates": 0,
        "missing_values": int(df.select(sum(blank(c).sum() for c in included)).item()) if included else 0,
        "proposed_changes": 0,
        "unresolved": 0,
    }
    res.extra_stats = [
        ("stat.groups", len(groups)),
        ("stat.columns", len(out_cols)),
        ("stat.excluded_columns", sum(1 for f in F if f.code == "SENSITIVE_COLUMN_EXCLUDED")),
    ]
    res.rules = [
        ("rule.group_by", ", ".join(cfg.group_by)),
        ("rule.included_columns", ", ".join(included) or "-"),
        ("rule.allow_sensitive", cfg.allow_sensitive),
        ("rule.sheet_per_group", cfg.sheet_per_group),
    ]
    progress.update(1.0, "stage.grouping", force=True)
    return res
