"""Attendance auditing (Feature 3).

Supported layouts
* ``punch_log`` - one row per clock event (employee, date + time or a timestamp,
  optional IN/OUT direction). Multiple punches per day are allowed.
* ``daily``     - one row per employee per day with check-in and check-out columns.

How punches are assigned to a work day
    A punch belongs to the work day that starts ``day_boundary`` minutes before the
    employee's shift start. Example: shift 22:00-06:00, boundary 4 h -> the work day
    of 5 Jan runs from 5 Jan 18:00 to 6 Jan 18:00, so a 05:58 punch on 6 Jan is the
    check-out of the 5 Jan night shift.

Classification
* ``WARNING`` (confirmed, policy based): late arrival, early departure, overtime
  candidate, work on a weekend/holiday, duplicate punches.
* ``REVIEW`` (unresolved exception): missing check-in/check-out, single punch,
  no punches on a working day (never classified as absence), attendance during
  approved leave, unusually long shift.
* ``ERROR``: unreadable punch data, missing employee ID, check-out before check-in.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field

import polars as pl

from hrflow.core.errors import ConfigError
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
from hrflow.leave.periods import LeaveRecord, find_leave
from hrflow.validation import values as V

WEEKDAY_KEYS = ["day.mon", "day.tue", "day.wed", "day.thu", "day.fri", "day.sat", "day.sun"]
DEFAULT_IN = ("in", "check in", "check-in", "checkin", "c/in", "clock in", "i", "دخول", "حضور", "0")
DEFAULT_OUT = ("out", "check out", "check-out", "checkout", "c/out", "clock out", "o", "خروج", "انصراف", "1")


@dataclass(frozen=True)
class Shift:
    start: int  # minutes after midnight
    end: int

    @property
    def overnight(self) -> bool:
        return self.end <= self.start

    @property
    def duration(self) -> int:
        return (self.end - self.start) % 1440 or 1440

    def label(self) -> str:
        return f"{V.format_minutes(self.start)}-{V.format_minutes(self.end)}"

    @staticmethod
    def parse(start: str, end: str) -> Shift:
        s, e = V.parse_time_value(start), V.parse_time_value(end)
        if s is None or e is None:
            raise ConfigError("err.shift_time", start=start, end=end)
        return Shift(s, e)


@dataclass
class AttendanceConfig:
    id_column: str
    layout: str = "punch_log"  # "punch_log" | "daily"
    date_column: str | None = None
    time_column: str | None = None
    direction_column: str | None = None
    check_in_column: str | None = None
    check_out_column: str | None = None
    name_column: str | None = None
    department_column: str | None = None
    in_values: list[str] = field(default_factory=lambda: list(DEFAULT_IN))
    out_values: list[str] = field(default_factory=lambda: list(DEFAULT_OUT))
    date_format: str = "auto"
    working_days: set[int] = field(default_factory=lambda: {6, 0, 1, 2, 3})  # Sun-Thu
    shift: Shift = field(default_factory=lambda: Shift(8 * 60, 17 * 60))
    grace_late: int = 0
    grace_early: int = 0
    overtime_threshold: int = 30
    duplicate_window: int = 2
    day_boundary: int = 240
    long_shift_minutes: int = 16 * 60
    holidays: set[dt.date] = field(default_factory=set)
    period_start: dt.date | None = None
    period_end: dt.date | None = None
    schedule: dict[str, Shift] = field(default_factory=dict)
    leave: dict[str, list[LeaveRecord]] = field(default_factory=dict)
    expected_employees: list[str] | None = None
    """Employee list (e.g. from the master file): employees without any punch are still audited."""
    employment: dict[str, tuple[dt.date | None, dt.date | None]] = field(default_factory=dict)
    """Employee -> (hire date, termination date). Days outside it are not expected working days."""
    report_missing_days: bool = True


@dataclass
class Punch:
    when: dt.datetime
    direction: str | None  # "in" | "out" | None
    row: int
    day: dt.date | None = None  # pre-assigned (daily layout)


def _combine(day: dt.date, minutes: int) -> dt.datetime:
    return dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=minutes)


def _minutes_between(a: dt.datetime, b: dt.datetime) -> int:
    return int((b - a).total_seconds() // 60)


def load_schedule(
    ds: Dataset, id_col: str, start_col: str, end_col: str
) -> tuple[dict[str, Shift], list[Finding]]:
    sched: dict[str, Shift] = {}
    findings: list[Finding] = []
    for rec in ds.df.select(ROW_COL, id_col, start_col, end_col).iter_rows():
        row, emp, s, e = rec
        emp = (emp or "").strip()
        if not emp:
            findings.append(Finding("SCHEDULE_MISSING_ID", Severity.ERROR, {}, ds.label, row, id_col))
            continue
        sm = V.parse_time_value(s or "")
        em = V.parse_time_value(e or "")
        if sm is None or em is None:
            findings.append(
                Finding(
                    "SCHEDULE_INVALID_TIME", Severity.ERROR, {}, ds.label, row, start_col, emp, f"{s} - {e}"
                )
            )
            continue
        if emp in sched and sched[emp] != Shift(sm, em):
            findings.append(Finding("SCHEDULE_CONFLICT", Severity.REVIEW, {}, ds.label, row, id_col, emp))
            continue
        sched[emp] = Shift(sm, em)
    return sched, findings


def _read_punches(ds: Dataset, cfg: AttendanceConfig, F: list[Finding]) -> dict[str, list[Punch]]:
    label = ds.label
    df = ds.df
    by_emp: dict[str, list[Punch]] = defaultdict(list)
    in_set = {v.casefold() for v in cfg.in_values}
    out_set = {v.casefold() for v in cfg.out_values}

    if cfg.layout == "daily":
        if not (cfg.date_column and cfg.check_in_column and cfg.check_out_column):
            raise ConfigError("err.attendance_daily_columns")
        dates = V.parse_dates(df[cfg.date_column], cfg.date_format)
        tin = V.parse_times(df[cfg.check_in_column])
        tout = V.parse_times(df[cfg.check_out_column])
        frame = pl.DataFrame(
            {
                "row": df[ROW_COL],
                "emp": df[cfg.id_column].str.strip_chars(),
                "d": dates.dates,
                "ds": dates.status,
                "i": tin.minutes,
                "is": tin.status,
                "o": tout.minutes,
                "os": tout.status,
                "ri": df[cfg.check_in_column],
                "ro": df[cfg.check_out_column],
                "rd": df[cfg.date_column],
            }
        )
        seen: dict[tuple[str, dt.date], int] = {}
        for r in frame.iter_rows(named=True):
            emp = r["emp"]
            if not emp:
                F.append(
                    Finding(
                        "MISSING_ID",
                        Severity.ERROR,
                        {"column": cfg.id_column},
                        label,
                        r["row"],
                        cfg.id_column,
                    )
                )
                continue
            if r["ds"] != V.OK:
                code = "AMBIGUOUS_DATE" if r["ds"] == V.AMBIGUOUS else "INVALID_PUNCH_DATE"
                F.append(
                    Finding(
                        code,
                        Severity.REVIEW if r["ds"] == V.AMBIGUOUS else Severity.ERROR,
                        {"column": cfg.date_column},
                        label,
                        r["row"],
                        cfg.date_column,
                        emp,
                        r["rd"],
                    )
                )
                continue
            day = r["d"]
            if (emp, day) in seen:
                F.append(
                    Finding(
                        "DUPLICATE_DAY_RECORD",
                        Severity.REVIEW,
                        {"first_row": seen[(emp, day)]},
                        label,
                        r["row"],
                        cfg.date_column,
                        emp,
                        day.isoformat(),
                    )
                )
            else:
                seen[(emp, day)] = r["row"]
            for st, raw, col in (
                (r["is"], r["ri"], cfg.check_in_column),
                (r["os"], r["ro"], cfg.check_out_column),
            ):
                if st == V.INVALID:
                    F.append(
                        Finding(
                            "INVALID_PUNCH_TIME",
                            Severity.ERROR,
                            {"column": col},
                            label,
                            r["row"],
                            col,
                            emp,
                            raw,
                        )
                    )
            shift = cfg.schedule.get(emp, cfg.shift)
            if r["i"] is not None and r["is"] == V.OK:
                by_emp[emp].append(Punch(_combine(day, r["i"]), "in", r["row"], day))
            if r["o"] is not None and r["os"] == V.OK:
                out_day = day
                # Overnight: an out time earlier than the in time (or than the shift start) is next day.
                if (r["i"] is not None and r["o"] < r["i"]) or (
                    r["i"] is None and shift.overnight and r["o"] < shift.start
                ):
                    out_day = day + dt.timedelta(days=1)
                by_emp[emp].append(Punch(_combine(out_day, r["o"]), "out", r["row"], day))
            if r["i"] is None and r["o"] is None and r["is"] == V.EMPTY and r["os"] == V.EMPTY:
                by_emp.setdefault(emp, [])
                F.append(
                    Finding(
                        "NO_PUNCHES_IN_ROW", Severity.REVIEW, {}, label, r["row"], None, emp, day.isoformat()
                    )
                )
        return by_emp

    # punch log
    if not cfg.time_column:
        raise ConfigError("err.attendance_punch_columns")
    times = V.parse_times(df[cfg.time_column])
    if cfg.date_column:
        dates = V.parse_dates(df[cfg.date_column], cfg.date_format)
    else:
        dates = V.parse_dates(df[cfg.time_column], cfg.date_format)  # timestamp column holds the date
    frame = pl.DataFrame(
        {
            "row": df[ROW_COL],
            "emp": df[cfg.id_column].str.strip_chars(),
            "d": dates.dates,
            "ds": dates.status,
            "t": times.minutes,
            "ts": times.status,
            "dir": df[cfg.direction_column].str.strip_chars().str.to_lowercase()
            if cfg.direction_column
            else pl.Series([None] * df.height, dtype=pl.String),
            "raw": df[cfg.time_column],
        }
    )
    for r in frame.iter_rows(named=True):
        emp = r["emp"]
        if not emp:
            F.append(
                Finding(
                    "MISSING_ID", Severity.ERROR, {"column": cfg.id_column}, label, r["row"], cfg.id_column
                )
            )
            continue
        if r["ds"] != V.OK or r["ts"] != V.OK:
            col = cfg.date_column if r["ds"] != V.OK and cfg.date_column else cfg.time_column
            code = "AMBIGUOUS_DATE" if r["ds"] == V.AMBIGUOUS else "INVALID_PUNCH"
            F.append(
                Finding(
                    code,
                    Severity.REVIEW if code == "AMBIGUOUS_DATE" else Severity.ERROR,
                    {"column": col},
                    label,
                    r["row"],
                    col,
                    emp,
                    r["raw"],
                )
            )
            continue
        direction = None
        if r["dir"]:
            if r["dir"] in in_set:
                direction = "in"
            elif r["dir"] in out_set:
                direction = "out"
            else:
                F.append(
                    Finding(
                        "UNKNOWN_DIRECTION",
                        Severity.REVIEW,
                        {"value": r["dir"]},
                        label,
                        r["row"],
                        cfg.direction_column,
                        emp,
                        r["dir"],
                    )
                )
        by_emp[emp].append(Punch(_combine(r["d"], r["t"]), direction, r["row"]))
    return by_emp


def audit_attendance(
    ds: Dataset,
    cfg: AttendanceConfig,
    progress: Progress = NULL_PROGRESS,
    extra_inputs: list[InputSummary] | None = None,
) -> TaskResult:
    for c in [
        cfg.id_column,
        cfg.date_column,
        cfg.time_column,
        cfg.direction_column,
        cfg.check_in_column,
        cfg.check_out_column,
        cfg.name_column,
        cfg.department_column,
    ]:
        if c and c not in ds.columns:
            raise ConfigError("err.columns_missing", columns=c)
    if not cfg.working_days:
        raise ConfigError("err.no_working_days")

    res = TaskResult("attendance", inputs=[InputSummary.of(ds, "attendance"), *(extra_inputs or [])])
    F = res.findings
    label = ds.label
    punches = _read_punches(ds, cfg, F)
    progress.update(0.3, "stage.auditing")

    names: dict[str, str] = {}
    depts: dict[str, str] = {}
    if cfg.name_column or cfg.department_column:
        for rec in ds.df.iter_rows(named=True):
            emp = (rec[cfg.id_column] or "").strip()
            if cfg.name_column and rec.get(cfg.name_column):
                names.setdefault(emp, rec[cfg.name_column])
            if cfg.department_column and rec.get(cfg.department_column):
                depts.setdefault(emp, rec[cfg.department_column])

    # Assign punches to work days and de-duplicate.
    days: dict[tuple[str, dt.date], list[Punch]] = defaultdict(list)
    for emp, plist in punches.items():
        shift = cfg.schedule.get(emp, cfg.shift)
        offset = dt.timedelta(minutes=shift.start - cfg.day_boundary)
        for p in plist:
            day = p.day if p.day is not None else (p.when - offset).date()
            days[(emp, day)].append(p)

    all_days = [d for (_e, d) in days]
    period_start = cfg.period_start or (min(all_days) if all_days else None)
    period_end = cfg.period_end or (max(all_days) if all_days else None)
    employees = sorted(set(cfg.expected_employees or []) | set(punches))
    if cfg.expected_employees is not None:
        known = set(cfg.expected_employees)
        for emp in sorted(set(punches) - known):
            first = min((p.row for p in punches[emp]), default=None)
            F.append(
                Finding(
                    "ATTENDANCE_UNKNOWN_EMPLOYEE", Severity.REVIEW, {}, label, first, cfg.id_column, emp, emp
                )
            )

    summary_rows: list[list] = []
    total = max(len(employees), 1)
    for ei, emp in enumerate(employees):
        if ei % 50 == 0:
            progress.update(0.3 + 0.65 * ei / total, "stage.auditing")
        shift = cfg.schedule.get(emp, cfg.shift)
        if period_start is None or period_end is None:
            break
        d = period_start
        while d <= period_end:
            row = _evaluate_day(emp, d, days.get((emp, d)) or [], shift, cfg, label, F, names, depts)
            if row is not None:
                summary_rows.append(row)
            d += dt.timedelta(days=1)
    # Punches outside the requested period are reported, not silently ignored.
    out_of_period = [
        (e, d, p)
        for (e, d), p in days.items()
        if period_start and period_end and not (period_start <= d <= period_end)
    ]
    for e, d, plist in out_of_period:
        F.append(
            Finding(
                "PUNCH_OUTSIDE_PERIOD", Severity.INFO, {"date": d.isoformat()}, label, plist[0].row, key=e
            )
        )

    schema = {
        "employee_id": pl.String,
        "name": pl.String,
        "department": pl.String,
        "date": pl.String,
        "weekday": pl.String,
        "day_type": pl.String,
        "shift": pl.String,
        "first_in": pl.String,
        "last_out": pl.String,
        "worked": pl.String,
        "late_min": pl.Int64,
        "early_min": pl.Int64,
        "overtime_min": pl.Int64,
        "punches": pl.Int64,
        "status": pl.String,
    }
    summary = pl.DataFrame(summary_rows, schema=schema, orient="row")
    if not cfg.name_column:
        summary = summary.drop("name")
    if not cfg.department_column:
        summary = summary.drop("department")
    summary = summary.filter(~((pl.col("punches") == 0) & (pl.col("status") == "status.off_day")))
    res.outputs.append(OutputTable("out.daily_summary", summary, primary=True))

    if cfg.department_column and F:
        # same label for a missing department as the department report uses
        rows = [
            [depts.get(f.key or "") or "(blank)", f.code] for f in F if f.key and f.severity != Severity.INFO
        ]
        if rows:
            by_dept = (
                pl.DataFrame(rows, schema={"department": pl.String, "code": pl.String}, orient="row")
                .group_by(["department", "code"])
                .len()
                .sort(["department", "code"])
            )
            res.outputs.append(OutputTable("out.exceptions_by_department", by_dept))

    _stats(res, ds, summary, cfg, period_start, period_end, len(employees))
    progress.update(1.0, "stage.auditing", force=True)
    return res


def _evaluate_day(
    emp: str,
    day: dt.date,
    plist: list[Punch],
    shift: Shift,
    cfg: AttendanceConfig,
    label: str,
    F: list[Finding],
    names: dict[str, str],
    depts: dict[str, str],
) -> list | None:
    hire, term = cfg.employment.get(emp, (None, None))
    employed = (hire is None or day >= hire) and (term is None or day <= term)
    if not employed and not plist:
        return None  # not employed that day: nothing is expected
    weekday = day.weekday()
    is_holiday = day in cfg.holidays
    is_workday = weekday in cfg.working_days and not is_holiday
    leave = find_leave(cfg.leave, emp, day)
    day_type = (
        "type.leave"
        if leave
        else ("type.holiday" if is_holiday else ("type.workday" if is_workday else "type.weekend"))
    )
    sched_start = _combine(day, shift.start)
    sched_end = _combine(day + dt.timedelta(days=1 if shift.overnight else 0), shift.end)
    first_row = plist[0].row if plist else None
    statuses: list[str] = []

    def add(code: str, sev: Severity, params: dict | None = None, row: int | None = None) -> None:
        F.append(
            Finding(
                code,
                sev,
                {"date": day.isoformat(), **(params or {})},
                label,
                row if row is not None else first_row,
                None,
                emp,
                day.isoformat(),
            )
        )
        statuses.append(code)

    if not employed:
        add(
            "ATTENDANCE_OUTSIDE_EMPLOYMENT",
            Severity.REVIEW,
            {"hire": hire.isoformat() if hire else "-", "termination": term.isoformat() if term else "-"},
        )
    plist = sorted(plist, key=lambda p: p.when)
    # duplicates: same direction (or unknown) within the window
    kept: list[Punch] = []
    for p in plist:
        if (
            kept
            and (p.when - kept[-1].when) <= dt.timedelta(minutes=cfg.duplicate_window)
            and (p.direction == kept[-1].direction or p.direction is None or kept[-1].direction is None)
        ):
            add("DUPLICATE_PUNCH", Severity.WARNING, {"time": p.when.strftime("%H:%M")}, p.row)
            continue
        kept.append(p)
    plist = kept

    first_in: dt.datetime | None = None
    last_out: dt.datetime | None = None
    if not plist:
        if leave:
            if is_workday:
                add("ABSENCE_COVERED_BY_LEAVE", Severity.INFO, {"leave_row": leave.row})
        elif is_workday and cfg.report_missing_days:
            add("NO_PUNCHES", Severity.REVIEW)
    else:
        has_dir = any(p.direction for p in plist)
        if has_dir:
            ins = [p.when for p in plist if p.direction == "in"]
            outs = [p.when for p in plist if p.direction == "out"]
            first_in = min(ins) if ins else None
            last_out = max(outs) if outs else None
            if first_in is None:
                add("MISSING_CHECK_IN", Severity.REVIEW)
            if last_out is None:
                add("MISSING_CHECK_OUT", Severity.REVIEW)
            if first_in and last_out and last_out < first_in:
                add(
                    "OUT_BEFORE_IN",
                    Severity.ERROR,
                    {"in": first_in.strftime("%H:%M"), "out": last_out.strftime("%H:%M")},
                )
                first_in = last_out = None
        elif len(plist) == 1:
            only = plist[0].when
            closer_start = abs((only - sched_start).total_seconds()) <= abs(
                (only - sched_end).total_seconds()
            )
            add(
                "SINGLE_PUNCH",
                Severity.REVIEW,
                {
                    "time": only.strftime("%H:%M"),
                    "hint": "hint.missing_out" if closer_start else "hint.missing_in",
                },
            )
        else:
            first_in, last_out = plist[0].when, plist[-1].when

        if leave:
            add("ATTENDANCE_ON_LEAVE", Severity.REVIEW, {"leave_row": leave.row})
        if not is_workday and not leave:
            worked = _minutes_between(first_in, last_out) if first_in and last_out else 0
            add(
                "WORK_ON_OFF_DAY",
                Severity.WARNING,
                {
                    "worked": V.format_minutes(worked),
                    "kind": "type.holiday" if is_holiday else "type.weekend",
                },
            )

    late = early = overtime = None
    worked_min = None
    if first_in and last_out:
        worked_min = _minutes_between(first_in, last_out)
        if worked_min > cfg.long_shift_minutes:
            add("LONG_SHIFT", Severity.REVIEW, {"worked": V.format_minutes(worked_min)})
    if is_workday and not leave:
        if first_in:
            late = max(0, _minutes_between(sched_start, first_in))
            if late > cfg.grace_late:
                add(
                    "LATE_ARRIVAL",
                    Severity.WARNING,
                    {"minutes": late, "time": first_in.strftime("%H:%M"), "shift": shift.label()},
                )
        if last_out:
            early = max(0, _minutes_between(last_out, sched_end))
            if early > cfg.grace_early:
                add(
                    "EARLY_DEPARTURE",
                    Severity.WARNING,
                    {"minutes": early, "time": last_out.strftime("%H:%M"), "shift": shift.label()},
                )
            overtime = max(0, _minutes_between(sched_end, last_out))
            if overtime >= cfg.overtime_threshold and overtime > 0:
                add(
                    "OVERTIME_CANDIDATE",
                    Severity.WARNING,
                    {"minutes": overtime, "time": last_out.strftime("%H:%M")},
                )
            else:
                overtime = 0 if overtime is not None else None

    if statuses:
        status = ", ".join(dict.fromkeys(statuses))
    elif not plist and not is_workday:
        status = "status.off_day"
    else:
        status = "status.ok"
    return [
        emp,
        names.get(emp),
        depts.get(emp),
        day.isoformat(),
        WEEKDAY_KEYS[weekday],
        day_type,
        shift.label(),
        first_in.strftime("%Y-%m-%d %H:%M") if first_in else None,
        last_out.strftime("%Y-%m-%d %H:%M") if last_out else None,
        V.format_minutes(worked_min) if worked_min is not None else None,
        late,
        early,
        overtime,
        len(plist),
        status,
    ]


def _stats(
    res: TaskResult,
    ds: Dataset,
    summary: pl.DataFrame,
    cfg: AttendanceConfig,
    start: dt.date | None,
    end: dt.date | None,
    n_emp: int,
) -> None:
    F = res.findings
    err_rows = {f.row for f in F if f.severity == Severity.ERROR and f.row is not None}
    res.stats = {
        "input_records": ds.height,
        "output_records": summary.height,
        "valid_records": ds.height - len(err_rows),
        "invalid_records": len(err_rows),
        "duplicate_candidates": sum(1 for f in F if f.code in ("DUPLICATE_PUNCH", "DUPLICATE_DAY_RECORD")),
        "missing_values": sum(
            1 for f in F if f.code in ("MISSING_CHECK_IN", "MISSING_CHECK_OUT", "SINGLE_PUNCH")
        ),
        "proposed_changes": 0,
        "unresolved": sum(1 for f in F if f.severity in (Severity.ERROR, Severity.REVIEW)),
    }
    counts: dict[str, int] = defaultdict(int)
    for f in F:
        counts[f.code] += 1
    # employees with at least one evaluated day (an employee list may include people not employed
    # during the period, who are not audited)
    n_emp = summary["employee_id"].n_unique() if summary.height else n_emp
    res.extra_stats = [("stat.employees", n_emp), ("stat.days_evaluated", summary.height)]
    for code in (
        "LATE_ARRIVAL",
        "EARLY_DEPARTURE",
        "OVERTIME_CANDIDATE",
        "MISSING_CHECK_IN",
        "MISSING_CHECK_OUT",
        "SINGLE_PUNCH",
        "NO_PUNCHES",
        "DUPLICATE_PUNCH",
        "WORK_ON_OFF_DAY",
        "ATTENDANCE_ON_LEAVE",
        "ABSENCE_COVERED_BY_LEAVE",
    ):
        if counts.get(code):
            res.extra_stats.append(("code." + code, counts[code]))
    days_label = ", ".join(sorted((WEEKDAY_KEYS[d] for d in cfg.working_days), key=WEEKDAY_KEYS.index))
    res.rules = [
        ("rule.layout", "layout." + cfg.layout),  # localized in reports
        ("rule.period", f"{start} .. {end}" if start else "-"),
        ("rule.working_days", days_label),
        ("rule.default_shift", cfg.shift.label()),
        ("rule.custom_schedules", len(cfg.schedule)),
        (
            "rule.expected_employees",
            len(cfg.expected_employees) if cfg.expected_employees is not None else "-",
        ),
        ("rule.grace_late", cfg.grace_late),
        ("rule.grace_early", cfg.grace_early),
        ("rule.overtime_threshold", cfg.overtime_threshold),
        ("rule.duplicate_window", cfg.duplicate_window),
        ("rule.day_boundary", cfg.day_boundary),
        ("rule.holidays", len(cfg.holidays)),
        ("rule.approved_leave_records", sum(len(v) for v in cfg.leave.values())),
    ]
