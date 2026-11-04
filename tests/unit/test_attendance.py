import datetime as dt

import pytest

from hrflow.attendance.auditor import AttendanceConfig, Shift, audit_attendance, load_schedule
from hrflow.core.errors import ConfigError
from hrflow.core.models import Severity
from hrflow.leave.periods import LeaveRecord, parse_date_list

# 2026-10-04 is a Sunday; Sun-Thu working week.
SUN, MON, TUE, FRI = dt.date(2026, 10, 4), dt.date(2026, 10, 5), dt.date(2026, 10, 6), dt.date(2026, 10, 9)
LOG = ["Employee ID", "Date", "Time", "Direction"]


def cfg(**kw):
    base = dict(
        id_column="Employee ID",
        date_column="Date",
        time_column="Time",
        direction_column="Direction",
        shift=Shift(8 * 60, 17 * 60),
        grace_late=10,
        grace_early=10,
        overtime_threshold=30,
        period_start=SUN,
        period_end=SUN,
    )
    base.update(kw)
    return AttendanceConfig(**base)


def find(res, code):
    return [f for f in res.findings if f.code == code]


def run(ds_factory, rows, **kw):
    return audit_attendance(ds_factory(LOG, rows), cfg(**kw))


def test_on_time_day_has_no_exceptions(ds_factory):
    res = run(ds_factory, [["1", "2026-10-04", "08:05", "IN"], ["1", "2026-10-04", "17:02", "OUT"]])
    assert [f for f in res.findings if f.severity != Severity.INFO] == []
    row = res.output("out.daily_summary").row(0, named=True)
    assert row["worked"] == "08:57" and row["status"] == "status.ok"


def test_late_early_and_overtime(ds_factory):
    res = run(
        ds_factory,
        [
            ["1", "2026-10-04", "08:25", "IN"],
            ["1", "2026-10-04", "16:40", "OUT"],
            ["2", "2026-10-04", "07:55", "IN"],
            ["2", "2026-10-04", "18:00", "OUT"],
        ],
    )
    late = find(res, "LATE_ARRIVAL")
    assert len(late) == 1 and late[0].key == "1" and late[0].params["minutes"] == 25
    early = find(res, "EARLY_DEPARTURE")
    assert len(early) == 1 and early[0].params["minutes"] == 20
    ot = find(res, "OVERTIME_CANDIDATE")
    assert len(ot) == 1 and ot[0].key == "2" and ot[0].params["minutes"] == 60
    assert all(f.severity == Severity.WARNING for f in late + early + ot)


def test_grace_period_respected(ds_factory):
    res = run(ds_factory, [["1", "2026-10-04", "08:10", "IN"], ["1", "2026-10-04", "16:50", "OUT"]])
    assert not find(res, "LATE_ARRIVAL") and not find(res, "EARLY_DEPARTURE")


def test_missing_clock_in_and_out(ds_factory):
    res = run(ds_factory, [["1", "2026-10-04", "17:00", "OUT"], ["2", "2026-10-04", "08:00", "IN"]])
    assert find(res, "MISSING_CHECK_IN")[0].key == "1"
    assert find(res, "MISSING_CHECK_OUT")[0].key == "2"
    assert all(
        f.severity == Severity.REVIEW for f in find(res, "MISSING_CHECK_IN") + find(res, "MISSING_CHECK_OUT")
    )


def test_single_punch_without_direction(ds_factory):
    res = run(ds_factory, [["1", "2026-10-04", "08:01", None]])
    f = find(res, "SINGLE_PUNCH")[0]
    assert f.params["hint"] == "hint.missing_out"
    assert "check-out probably missing" in f.message("en")


def test_duplicate_punches(ds_factory):
    res = run(
        ds_factory,
        [
            ["1", "2026-10-04", "08:00", "IN"],
            ["1", "2026-10-04", "08:01", "IN"],
            ["1", "2026-10-04", "17:00", "OUT"],
        ],
    )
    dups = find(res, "DUPLICATE_PUNCH")
    assert len(dups) == 1 and dups[0].row == 3
    assert res.output("out.daily_summary")["punches"][0] == 2


def test_multiple_punches_per_day_first_in_last_out(ds_factory):
    res = run(
        ds_factory,
        [
            ["1", "2026-10-04", "08:00", "IN"],
            ["1", "2026-10-04", "12:00", "OUT"],
            ["1", "2026-10-04", "13:00", "IN"],
            ["1", "2026-10-04", "17:00", "OUT"],
        ],
    )
    row = res.output("out.daily_summary").row(0, named=True)
    assert row["first_in"].endswith("08:00") and row["last_out"].endswith("17:00") and row["punches"] == 4


def test_overnight_shift_punch_log(ds_factory):
    rows = [["1", "2026-10-04", "21:55", "IN"], ["1", "2026-10-05", "06:03", "OUT"]]
    res = run(ds_factory, rows, shift=Shift(22 * 60, 6 * 60), period_end=SUN)
    summary = res.output("out.daily_summary")
    assert summary.height == 1
    row = summary.row(0, named=True)
    assert row["date"] == "2026-10-04" and row["worked"] == "08:08"
    assert not find(res, "MISSING_CHECK_OUT") and not find(res, "MISSING_CHECK_IN")


def test_overnight_shift_daily_layout(ds_factory):
    ds = ds_factory(["Employee ID", "Date", "Check In", "Check Out"], [["1", "2026-10-04", "22:00", "06:05"]])
    res = audit_attendance(
        ds,
        AttendanceConfig(
            id_column="Employee ID",
            layout="daily",
            date_column="Date",
            check_in_column="Check In",
            check_out_column="Check Out",
            shift=Shift(22 * 60, 6 * 60),
            period_start=SUN,
            period_end=SUN,
        ),
    )
    row = res.output("out.daily_summary").row(0, named=True)
    assert row["last_out"] == "2026-10-05 06:05" and row["worked"] == "08:05"


def test_schedule_file_overrides_default_shift(ds_factory):
    sched_ds = ds_factory(["Employee ID", "Start", "End"], [["1", "22:00", "06:00"], ["2", "bad", "x"]])
    sched, findings = load_schedule(sched_ds, "Employee ID", "Start", "End")
    assert sched == {"1": Shift(1320, 360)}
    assert findings[0].code == "SCHEDULE_INVALID_TIME"


def test_no_punches_is_not_absence(ds_factory):
    res = run(
        ds_factory,
        [["1", "2026-10-04", "08:00", "IN"], ["1", "2026-10-04", "17:00", "OUT"]],
        expected_employees=["1", "2"],
    )
    f = find(res, "NO_PUNCHES")
    assert len(f) == 1 and f[0].key == "2" and f[0].severity == Severity.REVIEW
    assert "not classified as absence" in f[0].message("en")


def test_leave_overlap_reclassifies_and_flags(ds_factory):
    leave = {
        "2": [LeaveRecord("2", SUN, MON, "Annual", "Approved", True, 9, "leave.xlsx")],
        "1": [LeaveRecord("1", SUN, SUN, "Sick", "Approved", True, 10, "leave.xlsx")],
    }
    res = run(
        ds_factory,
        [["1", "2026-10-04", "08:00", "IN"], ["1", "2026-10-04", "17:00", "OUT"]],
        expected_employees=["1", "2"],
        leave=leave,
    )
    assert find(res, "ABSENCE_COVERED_BY_LEAVE")[0].key == "2"
    assert not find(res, "NO_PUNCHES")
    on_leave = find(res, "ATTENDANCE_ON_LEAVE")
    assert on_leave[0].key == "1" and on_leave[0].params["leave_row"] == 10


def test_weekend_and_holiday_work(ds_factory):
    rows = [
        ["1", "2026-10-09", "09:00", "IN"],
        ["1", "2026-10-09", "13:00", "OUT"],
        ["1", "2026-10-05", "08:00", "IN"],
        ["1", "2026-10-05", "17:00", "OUT"],
    ]
    res = run(ds_factory, rows, period_start=MON, period_end=FRI, holidays={MON})
    kinds = sorted(f.params["kind"] for f in find(res, "WORK_ON_OFF_DAY"))
    assert kinds == ["type.holiday", "type.weekend"]
    assert not find(res, "LATE_ARRIVAL")


def test_working_days_are_configurable(ds_factory):
    res = run(
        ds_factory,
        [["1", "2026-10-09", "08:00", "IN"], ["1", "2026-10-09", "17:00", "OUT"]],
        period_start=FRI,
        period_end=FRI,
        working_days={0, 1, 2, 3, 4},
    )
    assert not find(res, "WORK_ON_OFF_DAY")
    with pytest.raises(ConfigError):
        run(ds_factory, [], working_days=set())


def test_invalid_punch_and_out_before_in(ds_factory):
    res = run(
        ds_factory,
        [
            ["1", "2026-10-04", "25:00", "IN"],
            ["2", "2026-10-04", "17:00", "IN"],
            ["2", "2026-10-04", "08:00", "OUT"],
            [None, "2026-10-04", "08:00", "IN"],
        ],
    )
    assert find(res, "INVALID_PUNCH")[0].row == 2
    assert find(res, "OUT_BEFORE_IN")[0].key == "2"
    assert find(res, "MISSING_ID")[0].row == 5


def test_holiday_parsing():
    assert parse_date_list("2026-03-30..2026-04-01, 2026-06-01") == {
        dt.date(2026, 3, 30),
        dt.date(2026, 3, 31),
        dt.date(2026, 4, 1),
        dt.date(2026, 6, 1),
    }
    with pytest.raises(ConfigError):
        parse_date_list("30/03/2026")
