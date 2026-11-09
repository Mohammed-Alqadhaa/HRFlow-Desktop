"""Attendance & leave monthly operation (scenario C and the shared framework). Expected values by hand."""

from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import load_workbook

from hrflow.importers.loader import ImportRequest
from hrflow.operations import cases as C
from hrflow.operations.closing import evaluate, generate_package
from hrflow.operations.model import Action, CaseState, Correction
from hrflow.operations.service import OperationService, fingerprint, import_file
from hrflow.operations.store import OperationStore
from tests.conftest import write_xlsx

PUNCH_HEAD = ["Employee ID", "Employee Name", "Date", "Time", "Direction"]
# 2026-10-04 is a Sunday (a working day in the company calendar Sun-Thu)
PUNCHES = [
    ["E10", "Rana Aziz", "2026-10-04", "08:00", "IN"],  # no check-out
    ["E11", "Kareem Odeh", "2026-10-04", "08:25", "IN"],  # late (grace 10 min)
    ["E11", "Kareem Odeh", "2026-10-04", "17:00", "OUT"],
    ["E12", "Maha Saad", "2026-10-06", "08:00", "IN"],  # works on a day of approved leave
    ["E12", "Maha Saad", "2026-10-06", "17:00", "OUT"],
]
LEAVE_HEAD = ["Employee ID", "Leave Type", "Start Date", "End Date", "Status"]
LEAVE = [["E12", "Annual", "2026-10-06", "2026-10-06", "Approved"]]
OPTIONS = {
    "report_missing_days": False,
    "working_days": [6, 0, 1, 2, 3],
    "shift_start": "08:00",
    "shift_end": "17:00",
    "grace_late": 10,
    "grace_early": 10,
}


def _in(tmp: Path) -> Path:
    d = tmp / "in"
    d.mkdir(exist_ok=True)
    return d


def _op(tmp: Path, files: dict[str, Path]):
    store = OperationStore(tmp / "state" / "ops.db")
    svc = OperationService(store)
    op = svc.create("attendance", "2026-10", str(tmp / "ws"), "October 2026 — Attendance", OPTIONS)
    ds = {}
    for role, path in files.items():
        req = ImportRequest(str(path))
        d, size, sha = import_file(req)
        svc.register(op, role, req, d, size, sha, "Tester")
        ds[role] = d
        store.save_mapping(op.id, role, svc.suggest(op, role, d), None, "Tester")
    op = store.operation(op.id)
    res = svc.compute_all(op, ds)
    svc.record_run(op, ds, res, svc.stamp())
    return svc, store.operation(op.id), ds, res


def _find(svc, op, code, key):
    return next(c for c in svc.cases_for(op) if c.code == code and c.employee_key == key)


def _decide(svc, case, action, reason="", value=None):
    return C.decide(svc.store, case.id, action, case.version, reason, "Tester", value=value)


def test_scenario_c_missing_checkout_in_a_punch_log(tmp_path: Path) -> None:
    files = {
        "attendance": write_xlsx(_in(tmp_path) / "punches.xlsx", {"Punches": (PUNCH_HEAD, PUNCHES)}),
        "leave": write_xlsx(_in(tmp_path) / "leave.xlsx", {"Leave": (LEAVE_HEAD, LEAVE)}),
    }
    before = fingerprint(files["attendance"])
    svc, op, ds, res = _op(tmp_path, files)
    assert set(res) == {"attendance", "leave"}  # leave reconciliation runs in the same operation
    miss = _find(svc, op, "MISSING_CHECK_OUT", "E10")
    assert miss.correction == Correction.TIME and miss.date == "2026-10-04" and miss.row == 2
    late = _find(svc, op, "LATE_ARRIVAL", "E11")
    assert late.correction == Correction.NONE
    with pytest.raises(C.DecisionError):  # lateness is never "corrected" or forgiven automatically
        _decide(svc, late, Action.PROPOSE, "x", value="08:00")
    assert any(c.task == "leave" for c in svc.cases_for(op))

    with pytest.raises(C.DecisionError):
        _decide(svc, miss, Action.PROPOSE, "badge reader fault", value="25:00")
    miss = _decide(svc, miss, Action.PROPOSE, "badge reader fault, supervisor note #14", value="5:00 PM")
    assert miss.proposed_value == "17:00"
    miss = _decide(svc, miss, Action.ACCEPT)
    out = svc.proposed_output(op, ds)
    assert out.output_rows == 6 and out.added_rows() == 1 and out.reconciled
    added = out.df.filter(out.df["__row__"] < 0).rows(named=True)[0]
    assert (added["Employee ID"], added["Date"], added["Time"], added["Direction"]) == (
        "E10",
        "2026-10-04",
        "17:00",
        "OUT",
    )
    # recalculated with the same engine: the missing check-out is gone, the worked day is 08:00-17:00
    re = svc.recheck(op, ds, out)
    assert not [f for f in re.findings if f.code == "MISSING_CHECK_OUT" and f.key == "E10"]
    _decide(svc, late, Action.CONFIRM, "authorised: medical appointment (HR note 2026-10-03)")
    for c in svc.cases_for(op):
        if not c.resolved and c.state != CaseState.PROPOSED:
            _decide(svc, c, Action.CONFIRM if c.critical else Action.EXCEPTION, "reviewed with the manager")
    rep = evaluate(svc, op, ds)
    assert rep.ready, [
        (c.id, c.status, c.blockers) for c in rep.checks if c.status not in ("pass", "exception")
    ]
    pkg = generate_package(svc, op, ds, "en", "Tester")
    assert pkg.status == "valid"
    folder = Path(pkg.folder)
    names = {p.name for p in folder.iterdir()}
    assert {"Attendance_Proposed_For_Import.xlsx", "Attendance_Corrections.xlsx"} <= names
    wb = load_workbook(folder / "Attendance_Corrections.xlsx", read_only=True)
    rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)][1:]
    wb.close()
    assert [(r[2], r[3], r[5], r[7]) for r in rows] == [("E10", "2026-10-04", "Time", "17:00")]
    wb = load_workbook(folder / "Attendance_Proposed_For_Import.xlsx", read_only=True)
    body = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)][1:]
    wb.close()
    assert len(body) == 6 and ["E10", "Rana Aziz", "2026-10-04", "17:00", "OUT"] in body
    assert fingerprint(files["attendance"]) == before  # the punch log itself is untouched


def test_missing_checkout_in_a_daily_layout(tmp_path: Path) -> None:
    head = ["Employee ID", "Date", "Check In", "Check Out"]
    rows = [["E20", "2026-10-04", "08:00", ""], ["E21", "2026-10-04", "08:00", "17:00"]]
    files = {"attendance": write_xlsx(_in(tmp_path) / "daily.xlsx", {"Daily": (head, rows)})}
    svc, op, ds, _res = _op(tmp_path, files)
    miss = _find(svc, op, "MISSING_CHECK_OUT", "E20")
    miss = _decide(svc, miss, Action.PROPOSE, "forgot to clock out", value="16:30")
    _decide(svc, miss, Action.ACCEPT)
    out = svc.proposed_output(op, ds)
    assert out.output_rows == 2 and out.reconciled
    assert out.df.filter(out.df["Employee ID"] == "E20")["Check Out"].to_list() == ["16:30"]
    re = svc.recheck(op, ds, out)
    assert not [f for f in re.findings if f.code == "MISSING_CHECK_OUT"]


def test_attendance_cases_survive_a_rerun(tmp_path: Path) -> None:
    files = {"attendance": write_xlsx(_in(tmp_path) / "punches.xlsx", {"Punches": (PUNCH_HEAD, PUNCHES)})}
    svc, op, ds, _res = _op(tmp_path, files)
    ids = sorted(c.id for c in svc.cases_for(op))
    res = svc.compute_all(op, ds)
    svc.record_run(op, ds, res, svc.stamp())
    assert sorted(c.id for c in svc.cases_for(op)) == ids


def test_ops_d02_correction_that_does_not_resolve_its_finding_blocks_closing(tmp_path: Path) -> None:
    """A check-out proposed before a night shift's check-in leaves the day incomplete: not resolved."""
    rows = [
        ["E30", "Night Guard", "2026-10-04", "21:56", "IN"],
        ["E31", "Day Clerk", "2026-10-04", "08:00", "IN"],
        ["E31", "Day Clerk", "2026-10-04", "17:00", "OUT"],
    ]
    files = {"attendance": write_xlsx(_in(tmp_path) / "punches.xlsx", {"Punches": (PUNCH_HEAD, rows)})}
    svc, op, ds, _res = _op(tmp_path, files)
    miss = _find(svc, op, "MISSING_CHECK_OUT", "E30")
    miss = _decide(svc, miss, Action.PROPOSE, "assumed end of day", value="17:00")
    _decide(svc, miss, Action.ACCEPT)
    for c in svc.cases_for(op):
        if not c.resolved and c.state != CaseState.PROPOSED:
            _decide(svc, c, Action.CONFIRM if c.critical else Action.EXCEPTION, "reviewed")
    rep = evaluate(svc, op, ds)
    gate = rep.check("output_recheck")
    # blocked: the punch creates a check-out before the check-in (introduced) or leaves the day incomplete
    assert gate.status == "fail" and gate.blockers and not rep.ready
    introduced = [svc.store.case(b) for b in gate.blockers if b != miss.id]
    assert all(c.task == "attendance.output" and c.employee_key == "E30" for c in introduced)
    again = svc.store.case(miss.id)
    again = _decide(svc, again, Action.REOPEN, "overnight shift")
    _decide(svc, again, Action.EXCEPTION, "check-out recorded next day in the time system")
    assert evaluate(svc, op, ds).ready
