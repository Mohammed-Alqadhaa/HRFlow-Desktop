"""Payroll pre-check (Feature 5).

A validation tool for payroll *inputs* - not a payroll engine. It never changes
amounts, never computes deductions and never submits payments. All money values
are handled as exact decimals (``decimal.Decimal``); no floating point is used.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

import polars as pl

from hrflow.core.errors import ConfigError
from hrflow.core.helpers import blank, duplicate_groups, findings_from_rows
from hrflow.core.models import ROW_COL, Dataset, Finding, InputSummary, OutputTable, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.validation import values as V
from hrflow.validation.rules import DEFAULT_TERMINATED

D0 = Decimal(0)


@dataclass
class OvertimeColumns:
    employee: str
    hours: str | None = None
    amount: str | None = None


@dataclass
class MasterColumns:
    employee: str
    status: str | None = None
    termination_date: str | None = None


@dataclass
class PayrollConfig:
    id_column: str
    amount_columns: list[str]
    name_column: str | None = None
    required_columns: list[str] = field(default_factory=list)
    status_column: str | None = None
    overtime_hours_column: str | None = None
    overtime_amount_column: str | None = None
    total_column: str | None = None
    component_columns: list[str] = field(default_factory=list)
    change_threshold_pct: Decimal = Decimal(10)
    change_threshold_abs: Decimal | None = None
    max_decimals: int = 2
    overtime: OvertimeColumns | None = None
    overtime_tolerance: Decimal = D0
    master: MasterColumns | None = None
    terminated_values: list[str] = field(default_factory=lambda: list(DEFAULT_TERMINATED))
    period_start: dt.date | None = None
    date_format: str = "auto"


def _amounts(
    ds: Dataset, cfg: PayrollConfig, cols: list[str], F: list[Finding] | None, check: bool
) -> dict[str, dict[str, Decimal | None]]:
    """emp -> column -> Decimal (first record per employee; duplicates reported separately)."""
    out: dict[str, dict[str, Decimal | None]] = {}
    sel = ds.df.select(ROW_COL, cfg.id_column, *cols)
    q = Decimal(1).scaleb(-cfg.max_decimals)
    for rec in sel.iter_rows(named=True):
        emp = (rec[cfg.id_column] or "").strip()
        vals: dict[str, Decimal | None] = {}
        for c in cols:
            raw = rec[c]
            d = V.parse_decimal(raw)
            vals[c] = d
            if not check or F is None:
                continue
            if raw is not None and str(raw).strip() and d is None:
                F.append(
                    Finding(
                        "PAYROLL_INVALID_AMOUNT",
                        Severity.ERROR,
                        {"column": c},
                        ds.label,
                        rec[ROW_COL],
                        c,
                        emp or None,
                        raw,
                    )
                )
            elif d is not None and d < 0:
                F.append(
                    Finding(
                        "PAYROLL_NEGATIVE_AMOUNT",
                        Severity.REVIEW,
                        {"column": c},
                        ds.label,
                        rec[ROW_COL],
                        c,
                        emp or None,
                        raw,
                    )
                )
            elif d is not None and d != d.quantize(q, rounding=ROUND_HALF_UP):
                F.append(
                    Finding(
                        "PAYROLL_PRECISION",
                        Severity.REVIEW,
                        {"column": c, "decimals": cfg.max_decimals},
                        ds.label,
                        rec[ROW_COL],
                        c,
                        emp or None,
                        raw,
                    )
                )
        if emp and emp not in out:
            out[emp] = vals
    return out


def _rows_by_emp(ds: Dataset, id_col: str) -> dict[str, int]:
    rows: dict[str, int] = {}
    for row, emp in ds.df.select(ROW_COL, id_col).iter_rows():
        emp = (emp or "").strip()
        if emp:
            rows.setdefault(emp, row)
    return rows


def precheck_payroll(
    current: Dataset,
    cfg: PayrollConfig,
    previous: Dataset | None = None,
    overtime_ds: Dataset | None = None,
    master_ds: Dataset | None = None,
    progress: Progress = NULL_PROGRESS,
) -> TaskResult:
    need = [
        cfg.id_column,
        *cfg.amount_columns,
        *cfg.required_columns,
        cfg.status_column,
        cfg.name_column,
        cfg.overtime_hours_column,
        cfg.overtime_amount_column,
        cfg.total_column,
        *cfg.component_columns,
    ]
    miss = [c for c in need if c and c not in current.columns]
    if miss:
        raise ConfigError("err.columns_missing", columns=", ".join(miss))
    if not cfg.amount_columns:
        raise ConfigError("err.no_amount_columns")

    inputs = [InputSummary.of(current, "current")]
    for ds, role in ((previous, "previous"), (overtime_ds, "overtime"), (master_ds, "master")):
        if ds is not None:
            inputs.append(InputSummary.of(ds, role))
    res = TaskResult("payroll", inputs=inputs)
    F = res.findings
    label = current.label
    df = current.df
    idc = cfg.id_column

    # identifiers
    F += findings_from_rows(df.filter(blank(idc)), "PAYROLL_MISSING_ID", Severity.ERROR, label, idc)
    dups = duplicate_groups(df, [idc]).with_columns(pl.col(ROW_COL).min().over("__key__").alias("__first__"))
    F += findings_from_rows(
        dups,
        "PAYROLL_DUPLICATE",
        Severity.ERROR,
        label,
        idc,
        "__key__",
        param_cols={"count": "__dup_count__", "first_row": "__first__"},
    )
    # required fields
    for c in cfg.required_columns:
        if c == idc:
            continue
        F += findings_from_rows(
            df.filter(blank(c) & ~blank(idc)),
            "PAYROLL_MISSING_FIELD",
            Severity.ERROR,
            label,
            c,
            idc,
            params={"column": c},
        )
    progress.update(0.15, "stage.payroll")

    money_cols = list(
        dict.fromkeys(
            [
                *cfg.amount_columns,
                *cfg.component_columns,
                *([cfg.total_column] if cfg.total_column else []),
                *([cfg.overtime_amount_column] if cfg.overtime_amount_column else []),
            ]
        )
    )
    cur = _amounts(current, cfg, money_cols, F, check=True)
    cur_rows = _rows_by_emp(current, idc)
    progress.update(0.35, "stage.payroll")

    # total = sum(components)
    if cfg.total_column and cfg.component_columns:
        for emp, vals in cur.items():
            total = vals.get(cfg.total_column)
            parts = [vals.get(c) for c in cfg.component_columns]
            if total is None or any(p is None for p in parts):
                continue
            s = sum((p for p in parts if p is not None), D0)
            if s != total:
                F.append(
                    Finding(
                        "PAYROLL_TOTAL_MISMATCH",
                        Severity.ERROR,
                        {
                            "column": cfg.total_column,
                            "expected": str(s),
                            "actual": str(total),
                            "difference": str(total - s),
                            "components": ", ".join(cfg.component_columns),
                        },
                        label,
                        cur_rows.get(emp),
                        cfg.total_column,
                        emp,
                        str(total),
                    )
                )

    # period comparison
    comp_rows: list[list] = []
    totals_rows: list[list] = []
    if previous is not None:
        if idc not in previous.columns:
            raise ConfigError("err.key_missing_in_file", columns=idc)
        common = [c for c in cfg.amount_columns if c in previous.columns]
        for c in cfg.amount_columns:
            if c not in previous.columns:
                F.append(
                    Finding(
                        "PAYROLL_COLUMN_NOT_IN_PREVIOUS",
                        Severity.INFO,
                        {"column": c},
                        previous.label,
                        column=c,
                    )
                )
        prev = _amounts(previous, cfg, common, None, check=False)
        prev_rows = _rows_by_emp(previous, idc)
        for emp in cur:
            if emp not in prev:
                F.append(
                    Finding("PAYROLL_NEW_EMPLOYEE", Severity.REVIEW, {}, label, cur_rows.get(emp), idc, emp)
                )
        for emp in prev:
            if emp not in cur:
                F.append(
                    Finding(
                        "PAYROLL_MISSING_EMPLOYEE",
                        Severity.REVIEW,
                        {},
                        previous.label,
                        prev_rows.get(emp),
                        idc,
                        emp,
                    )
                )
        for emp, vals in cur.items():
            if emp not in prev:
                continue
            for c in common:
                a, b = prev[emp].get(c), vals.get(c)
                if a is None or b is None or a == b:
                    continue
                diff = b - a
                pct = (diff / a * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if a != 0 else None
                # Compare the exact change with the threshold. The rounded percentage is for display
                # only: +9.995 % shows as 10.00 % but is below a 10 % threshold.
                flagged = (a == 0 or abs(diff) * 100 >= cfg.change_threshold_pct * abs(a)) or (
                    cfg.change_threshold_abs is not None and abs(diff) >= cfg.change_threshold_abs
                )
                comp_rows.append(
                    [
                        emp,
                        c,
                        str(a),
                        str(b),
                        str(diff),
                        None if pct is None else str(pct),
                        "common.yes" if flagged else "common.no",
                        prev_rows.get(emp),
                        cur_rows.get(emp),
                    ]
                )
                if flagged:
                    F.append(
                        Finding(
                            "PAYROLL_UNEXPECTED_CHANGE",
                            Severity.REVIEW,
                            {
                                "column": c,
                                "previous": str(a),
                                "current": str(b),
                                "difference": str(diff),
                                "pct": "n/a" if pct is None else str(pct),
                                "threshold": str(cfg.change_threshold_pct),
                            },
                            label,
                            cur_rows.get(emp),
                            c,
                            emp,
                            str(b),
                        )
                    )
        for c in common:
            tc = sum((v.get(c) or D0 for v in cur.values()), D0)
            tp = sum((v.get(c) or D0 for v in prev.values()), D0)
            totals_rows.append([c, str(tp), str(tc), str(tc - tp)])
    else:
        for c in cfg.amount_columns:
            tc = sum((v.get(c) or D0 for v in cur.values()), D0)
            totals_rows.append([c, None, str(tc), None])
    progress.update(0.6, "stage.payroll")

    # approved overtime vs payroll
    if overtime_ds is not None and cfg.overtime:
        oc = cfg.overtime
        for needed in [oc.employee, oc.hours, oc.amount]:
            if needed and needed not in overtime_ds.columns:
                raise ConfigError("err.columns_missing", columns=needed)
        approved: dict[str, dict[str, Decimal]] = {}
        for rec in overtime_ds.df.iter_rows(named=True):
            emp = (rec[oc.employee] or "").strip()
            if not emp:
                continue
            slot = approved.setdefault(emp, {"hours": D0, "amount": D0})
            for kind, col in (("hours", oc.hours), ("amount", oc.amount)):
                if col:
                    d = V.parse_decimal(rec[col])
                    if d is None and rec[col]:
                        F.append(
                            Finding(
                                "OVERTIME_INVALID_VALUE",
                                Severity.ERROR,
                                {"column": col},
                                overtime_ds.label,
                                rec[ROW_COL],
                                col,
                                emp,
                                rec[col],
                            )
                        )
                    slot[kind] += d or D0
        pairs = [
            ("hours", oc.hours, cfg.overtime_hours_column),
            ("amount", oc.amount, cfg.overtime_amount_column),
        ]
        cur_ot = (
            _amounts(current, cfg, [c for _k, _a, c in pairs if c], None, check=False)
            if any(c for _k, _a, c in pairs)
            else {}
        )
        for kind, appr_col, pay_col in pairs:
            if not (appr_col and pay_col):
                continue
            for emp in sorted(set(approved) | set(cur_ot)):
                paid = (cur_ot.get(emp) or {}).get(pay_col) or D0
                ok = approved.get(emp, {}).get(kind, D0)
                if abs(paid - ok) > cfg.overtime_tolerance:
                    code = (
                        "OVERTIME_NOT_APPROVED" if emp not in approved and paid > 0 else "OVERTIME_MISMATCH"
                    )
                    F.append(
                        Finding(
                            code,
                            Severity.REVIEW,
                            {
                                "kind": f"kind.{kind}",
                                "approved": str(ok),
                                "paid": str(paid),
                                "difference": str(paid - ok),
                                "column": pay_col,
                            },
                            label,
                            cur_rows.get(emp),
                            pay_col,
                            emp,
                            str(paid),
                        )
                    )
    progress.update(0.8, "stage.payroll")

    # employment status
    if master_ds is not None and cfg.master:
        mc = cfg.master
        for needed in [mc.employee, mc.status, mc.termination_date]:
            if needed and needed not in master_ds.columns:
                raise ConfigError("err.columns_missing", columns=needed)
        term_values = {v.casefold() for v in cfg.terminated_values}
        mdf = master_ds.df
        tdates = (
            V.parse_dates(mdf[mc.termination_date], cfg.date_format).dates if mc.termination_date else None
        )
        master: dict[str, tuple[str | None, dt.date | None, int]] = {}
        for i, rec in enumerate(mdf.iter_rows(named=True)):
            emp = (rec[mc.employee] or "").strip()
            if emp:
                master.setdefault(
                    emp,
                    (
                        rec[mc.status] if mc.status else None,
                        tdates[i] if tdates is not None else None,
                        rec[ROW_COL],
                    ),
                )
        pay_status: dict[str, str | None] = {}
        if cfg.status_column:
            for emp, st in df.select(pl.col(idc).str.strip_chars(), cfg.status_column).iter_rows():
                if emp:
                    pay_status.setdefault(emp, st)
        for emp in cur:
            if emp not in master:
                F.append(
                    Finding("PAYROLL_NOT_IN_MASTER", Severity.REVIEW, {}, label, cur_rows.get(emp), idc, emp)
                )
                continue
            mstatus, mterm, mrow = master[emp]
            terminated = (mstatus or "").strip().casefold() in term_values
            if mterm is not None and cfg.period_start is not None and mterm < cfg.period_start:
                terminated = True
            if terminated:
                F.append(
                    Finding(
                        "PAYROLL_TERMINATED_EMPLOYEE",
                        Severity.REVIEW,
                        {
                            "status": mstatus or "",
                            "termination": mterm.isoformat() if mterm else "",
                            "master_row": mrow,
                        },
                        label,
                        cur_rows.get(emp),
                        idc,
                        emp,
                    )
                )
            ps = pay_status.get(emp)
            if cfg.status_column and mstatus and ps and ps.strip().casefold() != mstatus.strip().casefold():
                F.append(
                    Finding(
                        "PAYROLL_STATUS_CONFLICT",
                        Severity.REVIEW,
                        {"payroll_status": ps, "master_status": mstatus, "master_row": mrow},
                        label,
                        cur_rows.get(emp),
                        cfg.status_column,
                        emp,
                        ps,
                    )
                )
    progress.update(0.9, "stage.payroll")

    res.outputs.append(
        OutputTable(
            "out.column_totals",
            pl.DataFrame(
                totals_rows,
                schema={
                    "column": pl.String,
                    "previous_total": pl.String,
                    "current_total": pl.String,
                    "difference": pl.String,
                },
                orient="row",
            ),
        )
    )
    if comp_rows:
        res.outputs.insert(
            0,
            OutputTable(
                "out.period_changes",
                pl.DataFrame(
                    comp_rows,
                    schema={
                        "employee_id": pl.String,
                        "column": pl.String,
                        "previous": pl.String,
                        "current": pl.String,
                        "difference": pl.String,
                        "change_pct": pl.String,
                        "flagged": pl.String,
                        "previous_row": pl.Int64,
                        "current_row": pl.Int64,
                    },
                    orient="row",
                ),
                primary=True,
            ),
        )
    err_rows = {f.row for f in F if f.severity == Severity.ERROR and f.source == label and f.row is not None}
    res.stats = {
        "input_records": current.height,
        "output_records": current.height,
        "valid_records": current.height - len(err_rows),
        "invalid_records": len(err_rows),
        "duplicate_candidates": sum(1 for f in F if f.code == "PAYROLL_DUPLICATE"),
        "missing_values": sum(1 for f in F if f.code in ("PAYROLL_MISSING_FIELD", "PAYROLL_MISSING_ID")),
        "proposed_changes": 0,
        "unresolved": sum(1 for f in F if f.severity in (Severity.ERROR, Severity.REVIEW)),
    }
    res.extra_stats = [("stat.employees", len(cur))]
    for c, _p, t, _d in totals_rows:
        res.extra_stats.append(("stat.column_total", f"{c}: {t}"))
    res.rules = [
        ("rule.amount_columns", ", ".join(cfg.amount_columns)),
        ("rule.required_columns", ", ".join(cfg.required_columns) or "-"),
        ("rule.change_threshold_pct", f"{cfg.change_threshold_pct}%"),
        (
            "rule.change_threshold_abs",
            str(cfg.change_threshold_abs) if cfg.change_threshold_abs is not None else "-",
        ),
        ("rule.max_decimals", cfg.max_decimals),
        (
            "rule.total_check",
            f"{cfg.total_column} = {' + '.join(cfg.component_columns)}"
            if cfg.total_column and cfg.component_columns
            else "-",
        ),
        ("rule.overtime_tolerance", str(cfg.overtime_tolerance)),
        ("rule.arithmetic", "decimal"),
        ("rule.totals_scope", "rule.totals_scope_value"),
    ]
    res.notes.append("note.payroll_readonly")
    progress.update(1.0, "stage.payroll", force=True)
    return res
