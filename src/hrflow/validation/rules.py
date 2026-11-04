"""Logical data validation (Feature 12).

Findings are split into three groups:
* ``ERROR``   - definite validation errors (impossible values),
* ``REVIEW``  - possible anomalies (unusual but possibly legitimate),
* ``WARNING`` - violations of business rules configured by the user.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

import polars as pl

from hrflow.core.errors import ConfigError
from hrflow.core.helpers import blank, duplicate_groups, empty_row_mask, findings_from_rows
from hrflow.core.models import ROW_COL, Dataset, Finding, InputSummary, OutputTable, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.validation import values as V

DEFAULT_ACTIVE = ("active", "نشط", "على رأس العمل", "فعال")
DEFAULT_TERMINATED = (
    "terminated",
    "resigned",
    "inactive",
    "left",
    "منتهي",
    "مستقيل",
    "منتهية خدماته",
    "غير نشط",
)


def parse_list(text: str | None) -> list[str]:
    if not text:
        return []
    parts = [p.strip() for chunk in text.splitlines() for p in chunk.split(",")]
    return [p for p in parts if p]


def parse_ranges(text: str | None) -> dict[str, tuple[Decimal | None, Decimal | None]]:
    """Parse lines like ``Basic Salary: 3000..60000`` (either bound may be empty)."""
    result: dict[str, tuple[Decimal | None, Decimal | None]] = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if ":" not in line or ".." not in line:
            raise ConfigError("err.range_syntax", line=line)
        col, rng = line.rsplit(":", 1)
        lo_s, hi_s = rng.split("..", 1)
        lo = V.parse_decimal(lo_s) if lo_s.strip() else None
        hi = V.parse_decimal(hi_s) if hi_s.strip() else None
        if (lo_s.strip() and lo is None) or (hi_s.strip() and hi is None):
            raise ConfigError("err.range_syntax", line=line)
        result[col.strip()] = (lo, hi)
    return result


@dataclass
class ValidationConfig:
    id_column: str | None = None
    mandatory: list[str] = field(default_factory=list)
    hire_date: str | None = None
    termination_date: str | None = None
    contract_start: str | None = None
    contract_end: str | None = None
    date_of_birth: str | None = None
    status: str | None = None
    salary_columns: list[str] = field(default_factory=list)
    hours_columns: list[str] = field(default_factory=list)
    active_values: list[str] = field(default_factory=lambda: list(DEFAULT_ACTIVE))
    terminated_values: list[str] = field(default_factory=lambda: list(DEFAULT_TERMINATED))
    max_daily_hours: Decimal = Decimal(24)
    ranges: dict[str, tuple[Decimal | None, Decimal | None]] = field(default_factory=dict)
    outliers: bool = True
    outlier_factor: float = 3.0
    min_age: int = 15
    max_age: int = 80
    date_format: str = "auto"
    reference_date: dt.date = field(default_factory=dt.date.today)


def _date_col(df: pl.DataFrame, col: str, fmt: str) -> tuple[pl.Series, pl.Series]:
    p = V.parse_dates(df[col], fmt)
    return p.dates, p.status


def validate(ds: Dataset, cfg: ValidationConfig, progress: Progress = NULL_PROGRESS) -> TaskResult:
    res = TaskResult("validate", inputs=[InputSummary.of(ds)])
    label = ds.label
    cols = ds.columns
    missing_cfg = [
        c
        for c in [
            cfg.id_column,
            cfg.hire_date,
            cfg.termination_date,
            cfg.contract_start,
            cfg.contract_end,
            cfg.date_of_birth,
            cfg.status,
            *cfg.mandatory,
            *cfg.salary_columns,
            *cfg.hours_columns,
            *cfg.ranges,
        ]
        if c and c not in cols
    ]
    if missing_cfg:
        raise ConfigError("err.columns_missing", columns=", ".join(missing_cfg))
    df = ds.df.filter(~empty_row_mask(ds.df, cols))
    F = res.findings

    # --- duplicate / missing identifiers
    if cfg.id_column:
        dups = duplicate_groups(df, [cfg.id_column])
        dups = dups.with_columns(pl.col(ROW_COL).min().over("__key__").alias("__first__"))
        F += findings_from_rows(
            dups,
            "DUPLICATE_ID",
            Severity.ERROR,
            label,
            cfg.id_column,
            "__key__",
            params={"column": cfg.id_column},
            param_cols={"count": "__dup_count__", "first_row": "__first__"},
        )
    progress.update(0.1, "stage.validating")

    # --- mandatory fields
    for c in dict.fromkeys(([cfg.id_column] if cfg.id_column else []) + cfg.mandatory):
        miss = df.filter(blank(c))
        F += findings_from_rows(
            miss,
            "MISSING_MANDATORY",
            Severity.ERROR,
            label,
            c,
            cfg.id_column if cfg.id_column and cfg.id_column != c else None,
            params={"column": c},
        )
    progress.update(0.2, "stage.validating")

    # --- dates
    dates: dict[str, pl.Series] = {}
    for c in dict.fromkeys(
        x
        for x in [
            cfg.hire_date,
            cfg.termination_date,
            cfg.contract_start,
            cfg.contract_end,
            cfg.date_of_birth,
        ]
        if x
    ):
        d, st = _date_col(df, c, cfg.date_format)
        dates[c] = d
        for status, code, sev in (
            (V.INVALID, "INVALID_DATE", Severity.ERROR),
            (V.AMBIGUOUS, "AMBIGUOUS_DATE", Severity.REVIEW),
            (V.HIJRI_SUSPECT, "HIJRI_SUSPECT_VALUE", Severity.REVIEW),
        ):
            bad = df.filter(st == status)
            F += findings_from_rows(bad, code, sev, label, c, cfg.id_column, c, params={"column": c})
    progress.update(0.4, "stage.validating")

    def pair(start: str | None, end: str | None, code: str) -> None:
        if not (start and end):
            return
        tmp = df.with_columns(dates[start].alias("__s"), dates[end].alias("__e"))
        bad = tmp.filter(pl.col("__e") < pl.col("__s"))
        F.extend(
            findings_from_rows(
                bad,
                code,
                Severity.ERROR,
                label,
                end,
                cfg.id_column,
                None,
                params={"start_col": start, "end_col": end},
                param_cols={"start": start, "end": end},
            )
        )

    pair(cfg.contract_start, cfg.contract_end, "END_BEFORE_START")
    pair(cfg.hire_date, cfg.termination_date, "TERMINATION_BEFORE_HIRE")

    ref = cfg.reference_date
    if cfg.hire_date:
        tmp = df.with_columns(dates[cfg.hire_date].alias("__h"))
        fut = tmp.filter(pl.col("__h") > pl.lit(ref + dt.timedelta(days=365)))
        F += findings_from_rows(
            fut, "HIRE_DATE_FAR_FUTURE", Severity.REVIEW, label, cfg.hire_date, cfg.id_column, cfg.hire_date
        )
    if cfg.date_of_birth:
        tmp = df.with_columns(dates[cfg.date_of_birth].alias("__b"))
        tmp = tmp.with_columns(
            ((pl.lit(ref) - pl.col("__b")).dt.total_days() / 365.25).floor().cast(pl.Int64).alias("__age")
        )
        odd = tmp.filter((pl.col("__age") < cfg.min_age) | (pl.col("__age") > cfg.max_age))
        F += findings_from_rows(
            odd,
            "AGE_UNUSUAL",
            Severity.REVIEW,
            label,
            cfg.date_of_birth,
            cfg.id_column,
            cfg.date_of_birth,
            params={"min": cfg.min_age, "max": cfg.max_age},
            param_cols={"age": "__age"},
        )
    progress.update(0.55, "stage.validating")

    # --- status consistency
    if cfg.status:
        act = {v.casefold() for v in cfg.active_values}
        term = {v.casefold() for v in cfg.terminated_values}
        st = df[cfg.status].str.strip_chars().str.to_lowercase()
        known = st.is_in(list(act | term)).fill_null(False)
        filled = df.select(~blank(cfg.status)).to_series()
        unknown = df.filter(~known & filled)
        F += findings_from_rows(
            unknown,
            "STATUS_UNKNOWN",
            Severity.REVIEW,
            label,
            cfg.status,
            cfg.id_column,
            cfg.status,
            params={"column": cfg.status},
        )
        if cfg.termination_date:
            is_term = st.is_in(list(term)).fill_null(False)
            is_act = st.is_in(list(act)).fill_null(False)
            td = dates[cfg.termination_date]
            no_date = df.filter(is_term & td.is_null() & df.select(blank(cfg.termination_date)).to_series())
            F += findings_from_rows(
                no_date,
                "TERMINATED_WITHOUT_DATE",
                Severity.REVIEW,
                label,
                cfg.status,
                cfg.id_column,
                cfg.status,
            )
            act_term = df.filter(is_act & (td <= ref).fill_null(False))
            F += findings_from_rows(
                act_term,
                "ACTIVE_WITH_PAST_TERMINATION",
                Severity.REVIEW,
                label,
                cfg.termination_date,
                cfg.id_column,
                cfg.termination_date,
            )
    progress.update(0.65, "stage.validating")

    # --- numeric checks
    def numeric(c: str, kind: str) -> None:
        parsed = V.parse_numbers(df[c])
        rows = df[ROW_COL].to_list()
        keys = df[cfg.id_column].to_list() if cfg.id_column else [None] * len(rows)
        raw = df[c].to_list()
        lo, hi = cfg.ranges.get(c, (None, None))
        for r, k, v, d, s in zip(rows, keys, raw, parsed.values, parsed.status, strict=True):
            if s == V.INVALID:
                F.append(Finding("INVALID_NUMBER", Severity.ERROR, {"column": c}, label, r, c, k, v))
                continue
            if d is None:
                continue
            if d < 0:
                F.append(Finding("NEGATIVE_VALUE", Severity.ERROR, {"column": c}, label, r, c, k, v))
            elif kind == "salary" and d == 0:
                F.append(Finding("ZERO_AMOUNT", Severity.REVIEW, {"column": c}, label, r, c, k, v))
            if kind == "hours" and d > cfg.max_daily_hours:
                F.append(
                    Finding(
                        "HOURS_EXCEED",
                        Severity.ERROR,
                        {"column": c, "max": str(cfg.max_daily_hours)},
                        label,
                        r,
                        c,
                        k,
                        v,
                    )
                )
            if (lo is not None and d < lo) or (hi is not None and d > hi):
                F.append(
                    Finding(
                        "OUT_OF_RANGE",
                        Severity.WARNING,
                        {
                            "column": c,
                            "min": "" if lo is None else str(lo),
                            "max": "" if hi is None else str(hi),
                        },
                        label,
                        r,
                        c,
                        k,
                        v,
                    )
                )
        if cfg.outliers:
            _outliers(df, c, cfg, label, F)

    for c in cfg.salary_columns:
        numeric(c, "salary")
    for c in cfg.hours_columns:
        numeric(c, "hours")
    for c in cfg.ranges:
        if c not in cfg.salary_columns and c not in cfg.hours_columns:
            numeric(c, "range")
    progress.update(0.95, "stage.validating")

    _finish(res, ds, df)
    res.rules = [
        ("rule.id_column", cfg.id_column or "-"),
        ("rule.mandatory", ", ".join(cfg.mandatory) or "-"),
        ("rule.date_format", cfg.date_format),
        ("rule.reference_date", cfg.reference_date.isoformat()),
        ("rule.max_daily_hours", str(cfg.max_daily_hours)),
        ("rule.outliers", f"IQR x {cfg.outlier_factor}" if cfg.outliers else "off"),
        ("rule.age_range", f"{cfg.min_age}-{cfg.max_age}"),
    ]
    for c, (lo, hi) in cfg.ranges.items():
        res.rules.append(
            ("rule.range", f"{c}: {lo if lo is not None else ''}..{hi if hi is not None else ''}")
        )
    progress.update(1.0, "stage.validating", force=True)
    return res


def _outliers(df: pl.DataFrame, c: str, cfg: ValidationConfig, label: str, F: list[Finding]) -> None:
    """Tukey fences on the column distribution: values far outside the typical range.

    Only applied with at least 20 numeric values; such values are flagged for review,
    never treated as errors.
    """
    num = V.numeric_series(df[c])
    valid = num.drop_nulls()
    if valid.len() < 20:
        return
    q1 = valid.quantile(0.25, "linear")
    q3 = valid.quantile(0.75, "linear")
    if q1 is None or q3 is None:
        return
    iqr = q3 - q1
    if iqr <= 0:
        return
    lo, hi = q1 - cfg.outlier_factor * iqr, q3 + cfg.outlier_factor * iqr
    tmp = df.with_columns(num.alias("__v"))
    out = tmp.filter((pl.col("__v") < lo) | (pl.col("__v") > hi))
    F += findings_from_rows(
        out,
        "OUTLIER",
        Severity.REVIEW,
        label,
        c,
        cfg.id_column,
        c,
        params={"column": c, "low": f"{lo:,.2f}", "high": f"{hi:,.2f}"},
    )


def _finish(res: TaskResult, ds: Dataset, df: pl.DataFrame) -> None:
    err_rows = {f.row for f in res.findings if f.severity == Severity.ERROR and f.row is not None}
    empty_rows = ds.height - df.height
    if empty_rows:
        res.extra_stats.append(("stat.empty_rows", empty_rows))
    res.stats = {
        "input_records": ds.height,
        "output_records": ds.height,
        "valid_records": df.height - len(err_rows),
        "invalid_records": len(err_rows),
        "duplicate_candidates": sum(1 for f in res.findings if f.code == "DUPLICATE_ID"),
        "missing_values": sum(1 for f in res.findings if f.code == "MISSING_MANDATORY"),
        "proposed_changes": 0,
        "unresolved": sum(1 for f in res.findings if f.severity in (Severity.ERROR, Severity.REVIEW)),
    }
    review_rows = {f.row for f in res.findings if f.severity == Severity.REVIEW and f.row is not None}
    non_empty_rows = set(df[ROW_COL].to_list())
    status = ds.df.select(
        pl.col(ROW_COL).alias("source_row"),
        pl.when(pl.col(ROW_COL).is_in(list(err_rows)))
        .then(pl.lit("error"))
        .when(pl.col(ROW_COL).is_in(list(review_rows)))
        .then(pl.lit("review"))
        .when(~pl.col(ROW_COL).is_in(list(non_empty_rows)))
        .then(pl.lit("empty row"))
        .otherwise(pl.lit("ok"))
        .alias("validation"),
        *[pl.col(c) for c in ds.columns],
    )
    res.outputs.append(OutputTable("out.validated_data", status, primary=True, user_data=True))
