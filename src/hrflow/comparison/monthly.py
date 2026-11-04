"""Month-to-month HR comparison (Feature 11).

Built on :func:`compare_datasets`; changes are classified in HR terms. An employee
missing from the latest file is *not* assumed to be terminated: it is flagged for
review unless the data itself confirms the termination (a terminated status or a
termination date on or before the end of the current period).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

import polars as pl

from hrflow.comparison.compare import CompareConfig, compare_datasets
from hrflow.core.errors import ConfigError
from hrflow.core.models import Dataset, Finding, OutputTable, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.validation.rules import DEFAULT_TERMINATED
from hrflow.validation.values import parse_date_value, parse_decimal


@dataclass
class MonthlyConfig:
    id_column: str
    name_column: str | None = None
    department_column: str | None = None
    job_title_column: str | None = None
    status_column: str | None = None
    termination_date_column: str | None = None
    salary_columns: list[str] = field(default_factory=list)
    terminated_values: list[str] = field(default_factory=lambda: list(DEFAULT_TERMINATED))
    period_end: dt.date | None = None
    date_format: str = "auto"


def compare_months(
    previous: Dataset, current: Dataset, cfg: MonthlyConfig, progress: Progress = NULL_PROGRESS
) -> TaskResult:
    if not cfg.id_column:
        raise ConfigError("err.no_key")
    base = compare_datasets(previous, current, CompareConfig([cfg.id_column]), progress.sub(0, 0.7))
    res = TaskResult("monthly", inputs=[*base.inputs], findings=list(base.findings))
    cells = base.output("out.cell_changes")
    added = base.output("out.added_records")
    removed = base.output("out.removed_records")
    assert cells is not None and added is not None and removed is not None
    key = cfg.id_column

    term_values = {v.casefold() for v in cfg.terminated_values}
    period_end = cfg.period_end or dt.date.today()
    rows: list[list] = []

    def name_of(rec: dict) -> str | None:
        return rec.get(cfg.name_column) if cfg.name_column else None

    for rec in added.iter_rows(named=True):
        rows.append([rec[key], name_of(rec), "change.new_employee", None, None, None, None, "review.none"])
        res.findings.append(
            Finding("MONTHLY_NEW_EMPLOYEE", Severity.INFO, {}, current.label, rec["new_row"], key=rec[key])
        )

    for rec in removed.iter_rows(named=True):
        confirmed = False
        if cfg.status_column and (rec.get(cfg.status_column) or "").strip().casefold() in term_values:
            confirmed = True
        if cfg.termination_date_column and rec.get(cfg.termination_date_column):
            d = parse_date_value(rec[cfg.termination_date_column], cfg.date_format)
            if d is not None and d <= period_end:
                confirmed = True
        if confirmed:
            rows.append(
                [rec[key], name_of(rec), "change.left_confirmed", None, None, None, None, "review.none"]
            )
            res.findings.append(
                Finding(
                    "MONTHLY_TERMINATION_CONFIRMED",
                    Severity.INFO,
                    {},
                    previous.label,
                    rec["old_row"],
                    key=rec[key],
                )
            )
        else:
            rows.append([rec[key], name_of(rec), "change.missing", None, None, None, None, "review.required"])
            res.findings.append(
                Finding(
                    "MONTHLY_MISSING_EMPLOYEE",
                    Severity.REVIEW,
                    {},
                    previous.label,
                    rec["old_row"],
                    key=rec[key],
                )
            )

    cur_names: dict[str, str | None] = {}
    if cfg.name_column and cfg.name_column in current.columns:
        for k, v in current.df.select(pl.col(key).str.strip_chars(), cfg.name_column).iter_rows():
            cur_names.setdefault(k, v)

    kinds = {
        cfg.department_column: ("change.department", "MONTHLY_DEPARTMENT_CHANGE", Severity.INFO),
        cfg.job_title_column: ("change.job_title", "MONTHLY_TITLE_CHANGE", Severity.INFO),
        cfg.status_column: ("change.status", "MONTHLY_STATUS_CHANGE", Severity.REVIEW),
    }
    for rec in cells.iter_rows(named=True):
        col = rec["column"]
        diff = None
        if col in cfg.salary_columns:
            kind, code, sev = "change.salary", "MONTHLY_SALARY_CHANGE", Severity.REVIEW
            a, b = parse_decimal(rec["old_value"]), parse_decimal(rec["new_value"])
            if a is not None and b is not None:
                diff = str(b - a)
        elif col in kinds:
            kind, code, sev = kinds[col]
        else:
            kind, code, sev = "change.other", "MONTHLY_DETAIL_CHANGE", Severity.INFO
        rows.append(
            [
                rec[key],
                cur_names.get(rec[key]),
                kind,
                col,
                rec["old_value"],
                rec["new_value"],
                diff,
                "review.required" if sev == Severity.REVIEW else "review.none",
            ]
        )
        res.findings.append(
            Finding(
                code,
                sev,
                {"column": col, "old": rec["old_value"], "new": rec["new_value"], "difference": diff or ""},
                current.label,
                rec["new_row"],
                col,
                rec[key],
                rec["new_value"],
            )
        )

    report = pl.DataFrame(
        rows,
        schema={
            key: pl.String,
            "name": pl.String,
            "change_type": pl.String,
            "column": pl.String,
            "previous": pl.String,
            "current": pl.String,
            "difference": pl.String,
            "review_status": pl.String,
        },
        orient="row",
    )
    if not cfg.name_column:
        report = report.drop("name")
    res.outputs = [OutputTable("out.monthly_changes", report, primary=True), *base.outputs]

    salary_totals: list[tuple[str, str]] = []
    for c in cfg.salary_columns:
        for ds, tag in ((previous, "prev"), (current, "cur")):
            if c in ds.columns:
                total = sum((parse_decimal(v) or Decimal(0)) for v in ds.df[c].to_list())
                salary_totals.append((f"{c} ({tag})", str(total)))

    counts = report.group_by("change_type").len() if report.height else None
    res.extra_stats = [
        (k, v) for k, v in (counts.sort("change_type").iter_rows() if counts is not None else [])
    ]
    for name, total_text in salary_totals:
        res.extra_stats.append(("stat.salary_total", f"{name}: {total_text}"))
    res.stats = dict(base.stats)
    res.stats["unresolved"] = sum(1 for f in res.findings if f.severity in (Severity.ERROR, Severity.REVIEW))
    res.rules = [
        *base.rules,
        ("rule.period_end", period_end.isoformat()),
        ("rule.terminated_values", ", ".join(cfg.terminated_values)),
        ("rule.salary_columns", ", ".join(cfg.salary_columns) or "-"),
    ]
    progress.update(1.0, "stage.comparing", force=True)
    return res
