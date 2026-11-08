"""Contract and document expiration checks (Features 8 and 9).

Days remaining are counted against an explicit *reference date* (by default the
local system date) that is printed on every report. Nothing is renewed,
terminated or verified against government systems: only the supplied data is
analysed. Hijri dates are converted with the Umm al-Qura calendar only when the
user selects a Hijri format explicitly; ambiguous formats are never guessed.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import polars as pl

from hrflow.core.errors import ConfigError
from hrflow.core.models import ROW_COL, Dataset, Finding, InputSummary, OutputTable, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.validation import values as V

EXPIRED, MISSING, INVALID, AMBIGUOUS, OK, OPEN = (
    "expiry.expired",
    "expiry.missing",
    "expiry.invalid",
    "expiry.ambiguous",
    "expiry.ok",
    "expiry.open_ended",
)


def parse_periods(text: str | list[int] | None, default: tuple[int, ...] = (30, 60, 90)) -> list[int]:
    if text is None or text == "":
        return list(default)
    if isinstance(text, list):
        vals = text
    else:
        try:
            vals = [int(x.strip()) for x in str(text).replace(";", ",").split(",") if x.strip()]
        except ValueError as exc:
            raise ConfigError("err.periods_syntax", text=str(text)) from exc
    if not vals or any(v <= 0 or v > 3650 for v in vals):
        raise ConfigError("err.periods_syntax", text=str(text))
    return sorted(set(vals))


def parse_type_periods(text: str | None) -> dict[str, list[int]]:
    """Lines like ``Iqama: 30, 60, 90`` -> {"iqama": [30, 60, 90]}."""
    out: dict[str, list[int]] = {}
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            raise ConfigError("err.periods_syntax", text=line)
        name, vals = line.rsplit(":", 1)
        out[name.strip().casefold()] = parse_periods(vals)
    return out


def classify(expiry: dt.date | None, status: str, ref: dt.date, periods: list[int]) -> tuple[str, int | None]:
    if status == V.EMPTY:
        return MISSING, None
    if status == V.AMBIGUOUS or status == V.HIJRI_SUSPECT:
        return AMBIGUOUS, None
    if expiry is None:
        return INVALID, None
    days = (expiry - ref).days
    if days < 0:
        return EXPIRED, days
    for p in periods:
        if days <= p:
            return f"expiry.within:{p}", days
    return OK, days


def _review(status: str) -> str:
    return "review.none" if status in (OK, OPEN) else "review.required"


@dataclass
class ContractConfig:
    end_column: str
    id_column: str | None = None
    name_column: str | None = None
    department_column: str | None = None
    start_column: str | None = None
    reference_date: dt.date = field(default_factory=dt.date.today)
    periods: list[int] = field(default_factory=lambda: [30, 60, 90])
    date_format: str = "auto"
    blank_is_open_ended: bool = False


def _finding_for(status: str, days: int | None, kind: str) -> tuple[str, Severity, dict] | None:
    if status == EXPIRED:
        return f"{kind}_EXPIRED", Severity.WARNING, {"days": -(days or 0)}
    if status.startswith("expiry.within:"):
        return f"{kind}_EXPIRING", Severity.WARNING, {"days": days, "period": status.split(":")[1]}
    if status == MISSING:
        return f"{kind}_MISSING_DATE", Severity.REVIEW, {}
    if status == AMBIGUOUS:
        return "AMBIGUOUS_DATE", Severity.REVIEW, {}
    if status == INVALID:
        return "INVALID_DATE", Severity.ERROR, {}
    return None


def check_contracts(ds: Dataset, cfg: ContractConfig, progress: Progress = NULL_PROGRESS) -> TaskResult:
    for c in [cfg.end_column, cfg.id_column, cfg.name_column, cfg.department_column, cfg.start_column]:
        if c and c not in ds.columns:
            raise ConfigError("err.columns_missing", columns=c)
    res = TaskResult("contracts", inputs=[InputSummary.of(ds)])
    F = res.findings
    df = ds.df
    end = V.parse_dates(df[cfg.end_column], cfg.date_format)
    start = V.parse_dates(df[cfg.start_column], cfg.date_format) if cfg.start_column else None
    progress.update(0.3, "stage.checking")

    def col(c: str | None) -> list:
        return df[c].to_list() if c else [None] * df.height

    rows: list[list] = []
    for i, (row, emp, name, dept, raw) in enumerate(
        zip(
            df[ROW_COL].to_list(),
            col(cfg.id_column),
            col(cfg.name_column),
            col(cfg.department_column),
            df[cfg.end_column].to_list(),
            strict=True,
        )
    ):
        if all(v is None for v in (emp, name, dept, raw)):
            continue
        d, st = end.dates[i], end.status[i]
        status, days = classify(d, st, cfg.reference_date, cfg.periods)
        if status == MISSING and cfg.blank_is_open_ended:
            status = OPEN
        found = _finding_for(status, days, "CONTRACT")
        if found:
            code, sev, params = found
            F.append(
                Finding(
                    code, sev, {"column": cfg.end_column, **params}, ds.label, row, cfg.end_column, emp, raw
                )
            )
        sd = start.dates[i] if start is not None else None
        if sd is not None and d is not None and d < sd:
            F.append(
                Finding(
                    "END_BEFORE_START",
                    Severity.ERROR,
                    {
                        "start_col": cfg.start_column,
                        "end_col": cfg.end_column,
                        "start": sd.isoformat(),
                        "end": d.isoformat(),
                    },
                    ds.label,
                    row,
                    cfg.end_column,
                    emp,
                )
            )
        rows.append(
            [
                emp,
                name,
                dept,
                sd.isoformat() if sd else None,
                d.isoformat() if d else raw,
                days,
                status,
                _review(status),
                row,
            ]
        )
    progress.update(0.8, "stage.checking")
    report = pl.DataFrame(
        rows,
        schema={
            "employee_id": pl.String,
            "name": pl.String,
            "department": pl.String,
            "contract_start": pl.String,
            "contract_end": pl.String,
            "days_remaining": pl.Int64,
            "expiry_status": pl.String,
            "review_status": pl.String,
            "source_row": pl.Int64,
        },
        orient="row",
    )
    for c, keep in (
        ("employee_id", cfg.id_column),
        ("name", cfg.name_column),
        ("department", cfg.department_column),
        ("contract_start", cfg.start_column),
    ):
        if not keep:
            report = report.drop(c)
    report = report.sort("days_remaining", nulls_last=False)
    res.outputs.append(OutputTable("out.contract_expiry", report, primary=True))
    _summary(res, report, cfg.department_column is not None)
    _stats(res, ds, report)
    res.rules = [
        ("rule.reference_date", cfg.reference_date.isoformat()),
        ("rule.warning_periods", ", ".join(str(p) for p in cfg.periods)),
        ("rule.date_format", cfg.date_format),
        ("rule.blank_is_open_ended", cfg.blank_is_open_ended),
    ]
    progress.update(1.0, "stage.checking", force=True)
    return res


@dataclass
class DocumentConfig:
    id_column: str
    layout: str = "long"  # "long" (one row per document) | "wide" (one expiry column per document type)
    name_column: str | None = None
    department_column: str | None = None
    type_column: str | None = None
    number_column: str | None = None
    expiry_column: str | None = None
    expiry_columns: list[str] = field(default_factory=list)
    reference_date: dt.date = field(default_factory=dt.date.today)
    periods: list[int] = field(default_factory=lambda: [30, 60, 90])
    type_periods: dict[str, list[int]] = field(default_factory=dict)
    date_format: str = "auto"


def check_documents(ds: Dataset, cfg: DocumentConfig, progress: Progress = NULL_PROGRESS) -> TaskResult:
    cols = [
        cfg.id_column,
        cfg.name_column,
        cfg.department_column,
        cfg.type_column,
        cfg.number_column,
        cfg.expiry_column,
        *cfg.expiry_columns,
    ]
    missing = [c for c in cols if c and c not in ds.columns]
    if missing:
        raise ConfigError("err.columns_missing", columns=", ".join(missing))
    if cfg.layout == "long" and not (cfg.type_column and cfg.expiry_column):
        raise ConfigError("err.documents_long_columns")
    if cfg.layout == "wide" and not cfg.expiry_columns:
        raise ConfigError("err.documents_wide_columns")

    res = TaskResult("documents", inputs=[InputSummary.of(ds)])
    F = res.findings
    df = ds.df
    hijri = cfg.date_format.startswith("hijri")

    # Normalise to (row, emp, name, dept, doc_type, number, raw expiry, parsed, status)
    items: list[tuple] = []
    if cfg.layout == "long":
        assert cfg.expiry_column and cfg.type_column
        p = V.parse_dates(df[cfg.expiry_column], cfg.date_format)
        for i, rec in enumerate(df.iter_rows(named=True)):
            items.append(
                (
                    rec[ROW_COL],
                    rec[cfg.id_column],
                    rec.get(cfg.name_column or ""),
                    rec.get(cfg.department_column or ""),
                    rec[cfg.type_column],
                    rec.get(cfg.number_column or "") if cfg.number_column else None,
                    rec[cfg.expiry_column],
                    p.dates[i],
                    p.status[i],
                    cfg.expiry_column,
                )
            )
    else:
        parsed = {c: V.parse_dates(df[c], cfg.date_format) for c in cfg.expiry_columns}
        for i, rec in enumerate(df.iter_rows(named=True)):
            for c in cfg.expiry_columns:
                items.append(
                    (
                        rec[ROW_COL],
                        rec[cfg.id_column],
                        rec.get(cfg.name_column or ""),
                        rec.get(cfg.department_column or ""),
                        c,
                        None,
                        rec[c],
                        parsed[c].dates[i],
                        parsed[c].status[i],
                        c,
                    )
                )
    progress.update(0.4, "stage.checking")

    seen: dict[tuple[str, str, str], int] = {}
    rows: list[list] = []
    for row, emp, name, dept, dtype, number, raw, d, st, col in items:
        if emp is None and raw is None and dtype is None:
            continue
        dtype_s = (dtype or "").strip()
        emp_s = (emp or "").strip()
        if not emp_s:
            F.append(
                Finding("MISSING_ID", Severity.ERROR, {"column": cfg.id_column}, ds.label, row, cfg.id_column)
            )
        key = (emp_s, dtype_s.casefold(), (number or "").strip())
        if emp_s and dtype_s and key in seen and cfg.layout == "long":
            F.append(
                Finding(
                    "DOC_DUPLICATE",
                    Severity.REVIEW,
                    {"doc_type": dtype_s, "first_row": seen[key]},
                    ds.label,
                    row,
                    cfg.type_column,
                    emp_s,
                )
            )
        else:
            seen.setdefault(key, row)
        periods = cfg.type_periods.get(dtype_s.casefold(), cfg.periods)
        status, days = classify(d, st, cfg.reference_date, periods)
        found = _finding_for(status, days, "DOC")
        if found:
            code, sev, params = found
            F.append(
                Finding(
                    code,
                    sev,
                    {"doc_type": dtype_s, "column": col, **params},
                    ds.label,
                    row,
                    col,
                    emp_s or None,
                    raw,
                )
            )
        rows.append(
            [
                emp_s or None,
                name,
                dept,
                dtype_s or None,
                number,
                raw if hijri else None,
                d.isoformat() if d else (raw if not hijri else None),
                days,
                status,
                _review(status),
                row,
            ]
        )
    progress.update(0.8, "stage.checking")
    report = pl.DataFrame(
        rows,
        schema={
            "employee_id": pl.String,
            "name": pl.String,
            "department": pl.String,
            "document_type": pl.String,
            "document_number": pl.String,
            "expiry_hijri": pl.String,
            "expiry_date": pl.String,
            "days_remaining": pl.Int64,
            "expiry_status": pl.String,
            "review_status": pl.String,
            "source_row": pl.Int64,
        },
        orient="row",
    )
    for c, keep in (
        ("name", cfg.name_column),
        ("department", cfg.department_column),
        ("document_number", cfg.number_column),
        ("expiry_hijri", hijri),
    ):
        if not keep:
            report = report.drop(c)
    report = report.sort("days_remaining", nulls_last=False)
    res.outputs.append(OutputTable("out.document_expiry", report, primary=True))
    _summary(res, report, cfg.department_column is not None, by_type=True)
    _stats(res, ds, report)
    res.rules = [
        ("rule.reference_date", cfg.reference_date.isoformat()),
        ("rule.warning_periods", ", ".join(str(p) for p in cfg.periods)),
        (
            "rule.type_periods",
            "; ".join(f"{k}: {','.join(map(str, v))}" for k, v in cfg.type_periods.items()) or "-",
        ),
        ("rule.layout", "layout." + cfg.layout),  # localized in reports
        ("rule.date_format", cfg.date_format + (" (Umm al-Qura)" if hijri else "")),
    ]
    res.notes.append("note.documents_not_verified")
    progress.update(1.0, "stage.checking", force=True)
    return res


def _summary(res: TaskResult, report: pl.DataFrame, by_dept: bool, by_type: bool = False) -> None:
    if report.height == 0:
        return
    groups = ["expiry_status"]
    if by_type:
        groups = ["document_type", "expiry_status"]
    if by_dept:
        groups = ["department", *groups]
    summary = report.group_by(groups).len().sort(groups)
    res.outputs.append(OutputTable("out.expiry_summary", summary))


def _stats(res: TaskResult, ds: Dataset, report: pl.DataFrame) -> None:
    F = res.findings
    counts = dict(report.group_by("expiry_status").len().iter_rows()) if report.height else {}
    err_rows = {f.row for f in F if f.severity == Severity.ERROR}
    res.stats = {
        "input_records": ds.height,
        "output_records": report.height,
        "valid_records": report.height - len(err_rows),
        "invalid_records": len(err_rows),
        "duplicate_candidates": sum(1 for f in F if f.code == "DOC_DUPLICATE"),
        "missing_values": counts.get(MISSING, 0),
        "proposed_changes": 0,
        "unresolved": sum(1 for f in F if f.severity in (Severity.ERROR, Severity.REVIEW)),
    }
    res.extra_stats = [(k, v) for k, v in sorted(counts.items())]
