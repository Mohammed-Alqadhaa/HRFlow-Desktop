"""UI regression tests for defects found by the 1.1 QA campaign (docs/qa/DEFECT_LOG.md)."""

from __future__ import annotations

import polars as pl
import pytest
from PySide6.QtCore import Qt

from hrflow.app.history import History, InputRef, RunRecord
from hrflow.core.models import Finding, Severity
from hrflow.i18n import set_language
from hrflow.profiles.store import ProfileStore
from hrflow.reports.localize import localize_value
from hrflow.ui import motion
from hrflow.ui.dashboard import Dashboard
from hrflow.ui.models import FindingsModel, FrameModel

pytestmark = pytest.mark.timeout(120)


@pytest.fixture(autouse=True)
def _reduce_motion():
    motion.set_reduce_motion(True)
    yield
    motion.set_reduce_motion(False)
    set_language("en")


# QA-D10: searching a result table for what it displays
def test_qa_d10_search_matches_the_displayed_status_text(qtbot):
    df = pl.DataFrame({"employee_id": ["1", "2", "3"], "status": ["LATE_ARRIVAL", "status.ok", "NO_PUNCHES"]})
    m = FrameModel(df, localize=True)
    assert m.data(m.index(0, 1), Qt.ItemDataRole.DisplayRole) == "Late arrival"
    m.set_search("late arrival")
    assert m.rowCount() == 1
    m.set_search("LATE_ARRIVAL")  # the stored value still matches
    assert m.rowCount() == 1
    m.set_search("ok")
    assert m.rowCount() == 1
    m.set_search("")
    assert m.rowCount() == 3


# QA-D11: file names keep their order in right-to-left tables
def test_qa_d11_file_names_are_direction_isolated_in_arabic(qtbot):
    f = Finding(
        "LATE_ARRIVAL",
        Severity.WARNING,
        {"date": "2026-10-01", "minutes": 11, "time": "08:11", "shift": "08:00-17:00"},
        "02_attendance.xlsx [Punches]",
        5,
        None,
        "000020",
        "2026-10-01",
    )
    g = Finding("NO_PUNCHES", Severity.REVIEW, {"date": "2026-10-02"}, "03_other.xlsx", 6, None, "000021")
    set_language("ar")
    m = FindingsModel()
    m.set_findings([f, g])
    col = m.columns.index("col.file")
    row = m.visible().index(f)  # rows are sorted by severity
    shown = m.data(m.index(row, col), Qt.ItemDataRole.DisplayRole)
    assert shown.startswith("⁨") and shown.endswith("⁩") and "02_attendance.xlsx" in shown
    set_language("en")
    assert m.data(m.index(row, col), Qt.ItemDataRole.DisplayRole) == "02_attendance.xlsx [Punches]"


# QA-D12: layout rules are shown as words, not internal values
def test_qa_d12_layout_rule_is_localized(ds_factory):
    from hrflow.attendance.auditor import AttendanceConfig, audit_attendance

    ds = ds_factory(["ID", "Date", "Time"], [["1", "2026-10-04", "08:00"], ["1", "2026-10-04", "17:00"]])
    res = audit_attendance(ds, AttendanceConfig("ID", date_column="Date", time_column="Time"))
    value = dict(res.rules)["rule.layout"]
    assert localize_value(value, "en").startswith("Punch log")
    assert "punch_log" not in localize_value(value, "ar")


# QA-D09: dashboard totals say which runs they include
def test_qa_d09_open_items_tooltip_lists_contributing_runs(qtbot, tmp_path):
    h = History(tmp_path / "h.json")
    h.add(
        RunRecord(
            "payroll",
            [InputRef("current", str(tmp_path / "pay.xlsx"), label="pay.xlsx")],
            {"error": 3, "review": 4, "warning": 0, "info": 0},
        )
    )
    h.add(
        RunRecord(
            "inspect",
            [InputRef("data", str(tmp_path / "staff.xlsx"), label="staff.xlsx")],
            {"error": 1, "review": 0, "warning": 2, "info": 0},
        )
    )
    d = Dashboard(h, ProfileStore(tmp_path / "p"))
    qtbot.addWidget(d)
    d.refresh()
    tip = d.kpis["open"].toolTip()
    assert d.kpis["open"].value.text() == "8"
    assert "pay.xlsx" in tip and "3 errors, 4 to review" in tip and "staff.xlsx" in tip
    assert "staff.xlsx" in d.kpis["errors"].toolTip()


# ---------------------------------------------------------------- release gate 2: payroll column check
def _payroll_panel(qtbot, tmp_path, profiles=None):
    from hrflow.app.history import History
    from hrflow.ui.task_panel import TaskPanel
    from hrflow.utils.settings import Settings

    p = TaskPanel(
        "payroll",
        Settings(),
        profiles or ProfileStore(tmp_path / "profiles"),
        history=History(tmp_path / "h.json"),
    )
    qtbot.addWidget(p)
    p.resize(1400, 820)
    p.show()
    return p


def _load(qtbot, p, slot, path):
    with qtbot.waitSignal(p.slots[slot].changed, timeout=30000):
        p.slots[slot].add_files([str(path)])


def _payroll_csv(path, headers, rows):
    import csv

    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerows(rows)
    return path


PAY_HEAD = ["Employee ID", "Employee Name", "Basic Salary", "Housing Allowance", "Gross Pay"]
PAY_ROWS = [[f"{i:04d}", f"Emp {i}", "5000.50", "1000", "6000.50"] for i in range(30)]


def test_payroll_column_check_is_inline_and_gates_the_run(qtbot, tmp_path):
    p = _payroll_panel(qtbot, tmp_path)
    _load(qtbot, p, "current", _payroll_csv(tmp_path / "pay.csv", PAY_HEAD, PAY_ROWS))
    card = p.review_card
    assert card is not None and card.isVisible()
    m = p.mappers["current"].mapping()
    assert m["amount_columns"] == ["Basic Salary", "Housing Allowance"] and m["gross"] == "Gross Pay"
    assert not p._review.needs_confirmation and not p.missing_inputs()
    summary = [w.text() for w in card.findChildren(type(card.status)) if w.property("mapping_summary")]
    assert any("Gross Pay = Basic Salary + Housing Allowance" in s for s in summary)
    # the rc.4 combination (basic + gross compared together) needs an explicit confirmation
    _pick(p, "amount_columns", PAY_HEAD, ["Basic Salary", "Gross Pay"])
    assert p._review.needs_confirmation and card.confirm.isVisible()
    assert tr_needs(p) == "confirm the column check"
    p.run()
    assert p._worker is None  # refused, no dialog
    card.confirm.setChecked(True)
    assert not p.missing_inputs()
    p.run()
    qtbot.waitUntil(lambda: p.result is not None, timeout=60000)
    assert ("rule.mapping_check", "rule.mapping_check_confirmed") in p.result.rules
    # a conflicting assignment blocks the run and hides the confirmation
    _pick(p, "components", PAY_HEAD, ["Basic Salary", "Gross Pay"])
    assert p._review.blocked and not card.confirm.isVisible()
    assert "correct the column check" in p.missing_inputs()


def _pick(p, role, items, checked):
    """Tick columns in a multi-column picker as the user would (the picker then signals a change)."""
    w = p.mappers["current"].widgets[role]
    w.set_items(items, checked)
    w.changed.emit()


def tr_needs(p):
    return p.missing_inputs()[-1]


def test_saved_workflow_keeps_confirmation_and_rechecks_new_schemas(qtbot, tmp_path):
    p = _payroll_panel(qtbot, tmp_path)
    _load(qtbot, p, "current", _payroll_csv(tmp_path / "pay.csv", PAY_HEAD, PAY_ROWS))
    _pick(p, "amount_columns", PAY_HEAD, ["Basic Salary", "Gross Pay"])
    p.review_card.confirm.setChecked(True)
    from unittest import mock

    with mock.patch("hrflow.ui.task_panel.QInputDialog.getText", return_value=("Monthly payroll", True)):
        p.save_profile()
    prof = p.profiles.profiles("payroll")[0]
    assert prof.options["_mapping_confirmed"] == p._confirmed_fp
    # next month, same layout: the saved confirmation applies, nothing to click
    p2 = _payroll_panel(qtbot, tmp_path, p.profiles)
    _load(qtbot, p2, "current", _payroll_csv(tmp_path / "pay_nov.csv", PAY_HEAD, PAY_ROWS[:20]))
    p2.apply_profile(prof, confirm=False)
    assert not p2.missing_inputs()
    # renamed column: the saved "Gross Pay" is never dropped silently - the run is blocked
    renamed = [c if c != "Gross Pay" else "Total Pay" for c in PAY_HEAD]
    p3 = _payroll_panel(qtbot, tmp_path, p.profiles)
    _load(qtbot, p3, "current", _payroll_csv(tmp_path / "pay_dec.csv", renamed, PAY_ROWS))
    p3.apply_profile(prof, confirm=False)
    needs = p3.missing_inputs()
    assert any('"Gross Pay"' in n and "not in the new file" in n for n in needs)
    assert p3._review.blocked
    p3.run()
    assert p3._worker is None
    # choosing the role again clears the stale entry
    combo = p3.mappers["current"].widgets["gross"]
    combo.setCurrentIndex(combo.findData("Total Pay"))
    _pick(p3, "amount_columns", renamed, ["Basic Salary", "Housing Allowance"])
    assert not any("not in the new file" in n for n in p3.missing_inputs())
    assert not p3._review.blocked


def test_column_check_card_replaces_its_lines(qtbot, tmp_path):
    p = _payroll_panel(qtbot, tmp_path)
    _load(qtbot, p, "current", _payroll_csv(tmp_path / "pay.csv", PAY_HEAD, PAY_ROWS))
    for _ in range(3):  # several updates in one event-loop pass (e.g. ticking columns quickly)
        _pick(p, "amount_columns", PAY_HEAD, ["Basic Salary", "Gross Pay"])
        _pick(p, "amount_columns", PAY_HEAD, ["Basic Salary", "Housing Allowance"])
    card = p.review_card
    # before any event processing: replaced lines must already be gone (not merely scheduled for deletion)
    shown = [
        w
        for w in card.findChildren(type(card.status))
        if w.parent() is card and (w.property("mapping_issue") or w.property("mapping_summary"))
    ]
    assert len(shown) == len(p._review.issues) + len(p._review.summary)
