"""Leave reconciliation (Feature 4).

Compares approved leave with attendance records and employee master data. The
module only reports; it never creates approvals and never changes leave balances.
Each finding names the source file and row of the record(s) involved.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field

import polars as pl

from hrflow.core.errors import ConfigError
from hrflow.core.models import ROW_COL, Dataset, Finding, InputSummary, OutputTable, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.leave.periods import LeaveColumns, LeaveRecord, parse_leave
from hrflow.validation import values as V


@dataclass
class AttendanceColumns:
    employee: str
    date: str  # date column, or a timestamp column containing the date


@dataclass
class MasterColumns:
    employee: str
    hire_date: str | None = None
    termination_date: str | None = None


@dataclass
class LeaveReconConfig:
    leave: LeaveColumns
    attendance: AttendanceColumns | None = None
    master: MasterColumns | None = None
    approved_values: list[str] | None = None
    rejected_values: list[str] | None = None
    pending_values: list[str] | None = None
    all_approved: bool = False
    date_format: str = "auto"
    extra: dict = field(default_factory=dict)


def reconcile_leave(
    leave_ds: Dataset,
    cfg: LeaveReconConfig,
    attendance_ds: Dataset | None = None,
    master_ds: Dataset | None = None,
    progress: Progress = NULL_PROGRESS,
) -> TaskResult:
    for c in [cfg.leave.employee, cfg.leave.start, cfg.leave.end, cfg.leave.leave_type, cfg.leave.status]:
        if c and c not in leave_ds.columns:
            raise ConfigError("err.columns_missing", columns=c)
    inputs = [InputSummary.of(leave_ds, "leave")]
    if attendance_ds is not None:
        inputs.append(InputSummary.of(attendance_ds, "attendance"))
    if master_ds is not None:
        inputs.append(InputSummary.of(master_ds, "master"))
    res = TaskResult("leave", inputs=inputs)
    F = res.findings
    label = leave_ds.label

    records, pf = parse_leave(
        leave_ds,
        cfg.leave,
        cfg.approved_values,
        cfg.rejected_values,
        cfg.pending_values,
        cfg.all_approved,
        cfg.date_format,
    )
    F += pf
    if not cfg.leave.status and not cfg.all_approved:
        F.append(Finding("LEAVE_NO_STATUS_COLUMN", Severity.WARNING, {}, label))
    progress.update(0.2, "stage.reconciling")

    by_emp: dict[str, list[LeaveRecord]] = defaultdict(list)
    for r in records:
        by_emp[r.employee].append(r)

    # duplicates, overlaps, conflicting statuses
    for emp, recs in by_emp.items():
        recs.sort(key=lambda r: (r.start, r.end, r.row))
        for i, a in enumerate(recs):
            for b in recs[i + 1 :]:
                if b.start > a.end:
                    break
                same_period = a.start == b.start and a.end == b.end
                if (
                    same_period
                    and (a.leave_type or "").strip().casefold() == (b.leave_type or "").strip().casefold()
                ):
                    if a.approved != b.approved and a.approved is not None and b.approved is not None:
                        F.append(
                            Finding(
                                "LEAVE_STATUS_CONFLICT",
                                Severity.REVIEW,
                                {"first_row": a.row, "status_a": a.status or "", "status_b": b.status or ""},
                                label,
                                b.row,
                                cfg.leave.status,
                                emp,
                            )
                        )
                    else:
                        F.append(
                            Finding(
                                "LEAVE_DUPLICATE",
                                Severity.REVIEW,
                                {"first_row": a.row, "start": a.start.isoformat(), "end": a.end.isoformat()},
                                label,
                                b.row,
                                None,
                                emp,
                            )
                        )
                elif a.approved is not False and b.approved is not False:
                    F.append(
                        Finding(
                            "LEAVE_OVERLAP",
                            Severity.REVIEW,
                            {
                                "other_row": a.row,
                                "start": b.start.isoformat(),
                                "end": min(a.end, b.end).isoformat(),
                            },
                            label,
                            b.row,
                            None,
                            emp,
                        )
                    )
    progress.update(0.4, "stage.reconciling")

    # master data
    master_ids: set[str] = set()
    if master_ds is not None and cfg.master:
        mc = cfg.master
        for c in [mc.employee, mc.hire_date, mc.termination_date]:
            if c and c not in master_ds.columns:
                raise ConfigError("err.columns_missing", columns=c)
        mdf = master_ds.df
        hire = V.parse_dates(mdf[mc.hire_date], cfg.date_format).dates if mc.hire_date else None
        term = V.parse_dates(mdf[mc.termination_date], cfg.date_format).dates if mc.termination_date else None
        info: dict[str, tuple[dt.date | None, dt.date | None, int]] = {}
        for i, (row, emp) in enumerate(mdf.select(ROW_COL, mc.employee).iter_rows()):
            emp = (emp or "").strip()
            if not emp:
                continue
            master_ids.add(emp)
            info.setdefault(
                emp, (hire[i] if hire is not None else None, term[i] if term is not None else None, row)
            )
        for r in records:
            if r.employee not in master_ids:
                F.append(
                    Finding(
                        "LEAVE_UNKNOWN_EMPLOYEE",
                        Severity.REVIEW,
                        {},
                        label,
                        r.row,
                        cfg.leave.employee,
                        r.employee,
                    )
                )
                continue
            h, t, mrow = info[r.employee]
            if h and r.start < h:
                F.append(
                    Finding(
                        "LEAVE_BEFORE_HIRE",
                        Severity.ERROR,
                        {"hire": h.isoformat(), "start": r.start.isoformat(), "master_row": mrow},
                        label,
                        r.row,
                        cfg.leave.start,
                        r.employee,
                    )
                )
            if t and r.end > t:
                F.append(
                    Finding(
                        "LEAVE_AFTER_TERMINATION",
                        Severity.ERROR,
                        {"termination": t.isoformat(), "end": r.end.isoformat(), "master_row": mrow},
                        label,
                        r.row,
                        cfg.leave.end,
                        r.employee,
                    )
                )
    progress.update(0.6, "stage.reconciling")

    # attendance during approved leave
    during_rows: list[list] = []
    if attendance_ds is not None and cfg.attendance:
        ac = cfg.attendance
        for c in [ac.employee, ac.date]:
            if c not in attendance_ds.columns:
                raise ConfigError("err.columns_missing", columns=c)
        adf = attendance_ds.df
        ad = V.parse_dates(adf[ac.date], cfg.date_format)
        frame = pl.DataFrame({"row": adf[ROW_COL], "emp": adf[ac.employee].str.strip_chars(), "d": ad.dates})
        seen_unknown: set[str] = set()
        seen_day: set[tuple[str, dt.date]] = set()
        for row, emp, day in frame.iter_rows():
            if not emp or day is None:
                continue
            if master_ids and emp not in master_ids and emp not in seen_unknown:
                seen_unknown.add(emp)
                F.append(
                    Finding(
                        "ATTENDANCE_UNKNOWN_EMPLOYEE",
                        Severity.REVIEW,
                        {},
                        attendance_ds.label,
                        row,
                        ac.employee,
                        emp,
                    )
                )
            if (emp, day) in seen_day:
                continue
            for lr in by_emp.get(emp, ()):
                if lr.approved is True and lr.covers(day):
                    seen_day.add((emp, day))
                    F.append(
                        Finding(
                            "ATTENDANCE_DURING_LEAVE",
                            Severity.REVIEW,
                            {"date": day.isoformat(), "leave_row": lr.row, "leave_type": lr.leave_type or ""},
                            attendance_ds.label,
                            row,
                            ac.date,
                            emp,
                        )
                    )
                    during_rows.append(
                        [
                            emp,
                            day.isoformat(),
                            row,
                            lr.row,
                            lr.leave_type,
                            lr.start.isoformat(),
                            lr.end.isoformat(),
                        ]
                    )
                    break
    progress.update(0.85, "stage.reconciling")

    issues: dict[int, list[str]] = defaultdict(list)
    for f in F:
        if f.source == label and f.row is not None:
            issues[f.row].append(f.code)
    leave_rows = [
        [
            r.employee,
            r.start.isoformat(),
            r.end.isoformat(),
            r.days,
            r.leave_type,
            r.status,
            {True: "status.approved", False: "status.not_approved", None: "status.unknown"}[r.approved],
            r.row,
            ", ".join(dict.fromkeys(issues.get(r.row, []))) or "status.ok",
        ]
        for r in records
    ]
    leave_table = pl.DataFrame(
        leave_rows,
        schema={
            "employee_id": pl.String,
            "start": pl.String,
            "end": pl.String,
            "days": pl.Int64,
            "leave_type": pl.String,
            "status": pl.String,
            "approval": pl.String,
            "source_row": pl.Int64,
            "issues": pl.String,
        },
        orient="row",
    )
    res.outputs.append(OutputTable("out.leave_records", leave_table, primary=True))
    if during_rows:
        res.outputs.append(
            OutputTable(
                "out.attendance_during_leave",
                pl.DataFrame(
                    during_rows,
                    schema={
                        "employee_id": pl.String,
                        "date": pl.String,
                        "attendance_row": pl.Int64,
                        "leave_row": pl.Int64,
                        "leave_type": pl.String,
                        "leave_start": pl.String,
                        "leave_end": pl.String,
                    },
                    orient="row",
                ),
            )
        )

    err_rows = {f.row for f in F if f.severity == Severity.ERROR and f.source == label}
    res.stats = {
        "input_records": leave_ds.height,
        "output_records": len(records),
        "valid_records": len(records)
        - len(
            {
                f.row
                for f in F
                if f.severity == Severity.ERROR and f.source == label and f.row in {r.row for r in records}
            }
        ),
        "invalid_records": len(err_rows),
        "duplicate_candidates": sum(1 for f in F if f.code == "LEAVE_DUPLICATE"),
        "missing_values": sum(1 for f in F if f.code in ("LEAVE_MISSING_DATE", "LEAVE_MISSING_EMPLOYEE_ID")),
        "proposed_changes": 0,
        "unresolved": sum(1 for f in F if f.severity in (Severity.ERROR, Severity.REVIEW)),
    }
    res.extra_stats = [
        ("stat.approved_leave", sum(1 for r in records if r.approved is True)),
        ("stat.not_approved_leave", sum(1 for r in records if r.approved is False)),
        ("stat.unknown_status_leave", sum(1 for r in records if r.approved is None)),
        ("stat.attendance_during_leave", len(during_rows)),
    ]
    res.rules = [
        ("rule.all_approved", cfg.all_approved),
        ("rule.approved_values", ", ".join(cfg.approved_values or []) or "default"),
        ("rule.date_format", cfg.date_format),
        ("rule.master_file", master_ds is not None),
        ("rule.attendance_file", attendance_ds is not None),
    ]
    progress.update(1.0, "stage.reconciling", force=True)
    return res
