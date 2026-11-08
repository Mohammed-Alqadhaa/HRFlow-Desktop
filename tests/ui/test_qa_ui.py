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
