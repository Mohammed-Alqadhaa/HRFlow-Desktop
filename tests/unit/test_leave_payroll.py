from decimal import Decimal

from hrflow.core.models import Severity
from hrflow.leave.periods import LeaveColumns
from hrflow.leave.reconcile import AttendanceColumns, LeaveReconConfig, MasterColumns, reconcile_leave
from hrflow.payroll.precheck import MasterColumns as PMaster
from hrflow.payroll.precheck import OvertimeColumns, PayrollConfig, precheck_payroll

LEAVE = ["Emp", "Type", "From", "To", "Status"]


def leave_cfg(**kw):
    base = dict(leave=LeaveColumns("Emp", "From", "To", "Type", "Status"))
    base.update(kw)
    return LeaveReconConfig(**base)


def codes(res):
    return [(f.code, f.row) for f in res.findings]


def test_leave_duplicates_overlaps_and_status(ds_factory):
    rows = [
        ["1", "Annual", "2026-10-04", "2026-10-08", "Approved"],
        ["1", "Annual", "2026-10-04", "2026-10-08", "Approved"],
        ["1", "Sick", "2026-10-07", "2026-10-09", "Approved"],
        ["2", "Annual", "2026-10-10", "2026-10-05", "Approved"],
        ["3", "Annual", "2026-10-01", "2026-10-02", "Maybe"],
        ["4", "Annual", "2026-10-01", "2026-10-02", "Rejected"],
        ["4", "Annual", "2026-10-01", "2026-10-02", "Approved"],
    ]
    res = reconcile_leave(ds_factory(LEAVE, rows), leave_cfg())
    c = codes(res)
    assert ("LEAVE_DUPLICATE", 3) in c
    assert ("LEAVE_OVERLAP", 4) in c
    assert ("LEAVE_END_BEFORE_START", 5) in c
    assert ("LEAVE_STATUS_UNKNOWN", 6) in c
    assert ("LEAVE_STATUS_CONFLICT", 8) in c
    table = res.output("out.leave_records")
    approvals = dict(zip(table["source_row"].to_list(), table["approval"].to_list(), strict=True))
    assert approvals[6] == "status.unknown" and approvals[7] == "status.not_approved"


def test_no_status_column_never_invents_approval(ds_factory):
    ds = ds_factory(["Emp", "From", "To"], [["1", "2026-10-04", "2026-10-05"]])
    att = ds_factory(["Emp", "Date"], [["1", "2026-10-04"]], label="att.xlsx")
    res = reconcile_leave(
        ds, LeaveReconConfig(LeaveColumns("Emp", "From", "To"), AttendanceColumns("Emp", "Date")), att
    )
    assert ("LEAVE_NO_STATUS_COLUMN", None) in codes(res)
    assert not [f for f in res.findings if f.code == "ATTENDANCE_DURING_LEAVE"]
    res2 = reconcile_leave(
        ds,
        LeaveReconConfig(
            LeaveColumns("Emp", "From", "To"), AttendanceColumns("Emp", "Date"), all_approved=True
        ),
        att,
    )
    assert [f for f in res2.findings if f.code == "ATTENDANCE_DURING_LEAVE"]


def test_leave_against_master_and_attendance(ds_factory):
    leave = ds_factory(
        LEAVE,
        [
            ["1", "Annual", "2019-12-30", "2020-01-02", "Approved"],
            ["2", "Annual", "2026-10-04", "2026-10-06", "Approved"],
            ["9", "Annual", "2026-10-04", "2026-10-04", "Approved"],
        ],
    )
    master = ds_factory(
        ["ID", "Hire", "Term"],
        [["1", "2020-01-01", None], ["2", "2015-01-01", "2026-10-05"]],
        label="master.xlsx",
    )
    att = ds_factory(
        ["ID", "Date"], [["2", "2026-10-05"], ["2", "2026-10-05"], ["7", "2026-10-05"]], label="att.xlsx"
    )
    res = reconcile_leave(
        leave,
        leave_cfg(attendance=AttendanceColumns("ID", "Date"), master=MasterColumns("ID", "Hire", "Term")),
        att,
        master,
    )
    c = codes(res)
    assert ("LEAVE_BEFORE_HIRE", 2) in c
    assert ("LEAVE_AFTER_TERMINATION", 3) in c
    assert ("LEAVE_UNKNOWN_EMPLOYEE", 4) in c
    during = [f for f in res.findings if f.code == "ATTENDANCE_DURING_LEAVE"]
    assert len(during) == 1 and during[0].params["leave_row"] == 3 and during[0].source.startswith("att.xlsx")
    assert ("ATTENDANCE_UNKNOWN_EMPLOYEE", 4) in c


PAY = ["ID", "Name", "Basic", "Housing", "Gross", "OT Hours", "Status"]


def pay_cfg(**kw):
    base = dict(
        id_column="ID",
        amount_columns=["Basic", "Housing", "Gross"],
        name_column="Name",
        required_columns=["Name"],
        total_column="Gross",
        component_columns=["Basic", "Housing"],
        overtime_hours_column="OT Hours",
        status_column="Status",
    )
    base.update(kw)
    return PayrollConfig(**base)


def test_payroll_record_checks(ds_factory):
    cur = ds_factory(
        PAY,
        [
            ["1", "A", "1000.10", "250.20", "1250.30", "0", "Active"],
            ["1", "A", "1000.10", "250.20", "1250.30", "0", "Active"],
            [None, "B", "100", "0", "100", "0", "Active"],
            ["3", None, "abc", "10", "10", "0", "Active"],
            ["4", "D", "-5", "0", "-5", "0", "Active"],
            ["5", "E", "100.123", "0", "100.123", "0", "Active"],
            ["6", "F", "1000", "200", "1300", "0", "Active"],
        ],
    )
    res = precheck_payroll(cur, pay_cfg())
    c = codes(res)
    assert ("PAYROLL_DUPLICATE", 2) in c and ("PAYROLL_DUPLICATE", 3) in c
    assert ("PAYROLL_MISSING_ID", 4) in c
    assert ("PAYROLL_MISSING_FIELD", 5) in c
    assert ("PAYROLL_INVALID_AMOUNT", 5) in c
    assert ("PAYROLL_NEGATIVE_AMOUNT", 6) in c
    assert ("PAYROLL_PRECISION", 7) in c
    mismatch = [f for f in res.findings if f.code == "PAYROLL_TOTAL_MISMATCH"]
    assert len(mismatch) == 1 and mismatch[0].key == "6" and mismatch[0].params["difference"] == "100"
    # 1000.10 + 250.20 == 1250.30 exactly (no floating point error)
    assert not [f for f in mismatch if f.key == "1"]


def test_payroll_period_changes(ds_factory):
    prev = ds_factory(
        PAY,
        [
            ["1", "A", "1000", "250", "1250", "0", "Active"],
            ["2", "B", "2000", "500", "2500", "0", "Active"],
            ["3", "C", "3000", "750", "3750", "0", "Active"],
        ],
        label="prev.xlsx",
    )
    cur = ds_factory(
        PAY,
        [
            ["1", "A", "1050", "250", "1300", "0", "Active"],
            ["2", "B", "2400", "500", "2900", "0", "Active"],
            ["4", "D", "900", "100", "1000", "0", "Active"],
        ],
        label="cur.xlsx",
    )
    res = precheck_payroll(cur, pay_cfg(change_threshold_pct=Decimal(10)), previous=prev)
    changes = [f for f in res.findings if f.code == "PAYROLL_UNEXPECTED_CHANGE"]
    assert {(f.key, f.column) for f in changes} == {("2", "Basic"), ("2", "Gross")}
    assert changes[0].params["pct"] == "20.00" and changes[0].params["difference"] == "400"
    assert ("PAYROLL_NEW_EMPLOYEE", 4) in codes(res)
    assert ("PAYROLL_MISSING_EMPLOYEE", 4) in codes(res)  # row 4 of the previous file
    totals = res.output("out.column_totals")
    assert totals.filter(totals["column"] == "Basic").row(0) == ("Basic", "6000", "4350", "-1650")
    res_abs = precheck_payroll(
        cur, pay_cfg(change_threshold_pct=Decimal(50), change_threshold_abs=Decimal(40)), previous=prev
    )
    assert ("1", "Basic") in {
        (f.key, f.column) for f in res_abs.findings if f.code == "PAYROLL_UNEXPECTED_CHANGE"
    }


def test_overtime_and_status_conflicts(ds_factory):
    cur = ds_factory(
        PAY,
        [
            ["1", "A", "1000", "0", "1000", "4", "Active"],
            ["2", "B", "1000", "0", "1000", "6", "Active"],
            ["3", "C", "1000", "0", "1000", "0", "Active"],
        ],
    )
    ot = ds_factory(["ID", "Hours"], [["1", "4"], ["3", "2"]], label="ot.xlsx")
    master = ds_factory(["ID", "Status"], [["1", "Active"], ["2", "Terminated"]], label="m.xlsx")
    res = precheck_payroll(
        cur,
        pay_cfg(overtime=OvertimeColumns("ID", hours="Hours"), master=PMaster("ID", status="Status")),
        overtime_ds=ot,
        master_ds=master,
    )
    c = {(f.code, f.key) for f in res.findings}
    assert ("OVERTIME_NOT_APPROVED", "2") in c
    assert ("OVERTIME_MISMATCH", "3") in c
    assert ("OVERTIME_MISMATCH", "1") not in c
    assert ("PAYROLL_TERMINATED_EMPLOYEE", "2") in c
    assert ("PAYROLL_STATUS_CONFLICT", "2") in c
    assert ("PAYROLL_NOT_IN_MASTER", "3") in c


def test_payroll_never_changes_amounts(ds_factory):
    cur = ds_factory(PAY, [["1", "A", "1000", "250", "999", "0", "Active"]])
    before = cur.df.clone()
    res = precheck_payroll(cur, pay_cfg())
    assert cur.df.equals(before)
    assert "note.payroll_readonly" in res.notes
    assert all(f.severity != Severity.INFO or f.code for f in res.findings)
