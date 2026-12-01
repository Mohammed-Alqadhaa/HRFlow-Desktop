"""Monthly Operations through the real application window (pytest-qt, off-screen).

The payroll vertical slice: create the operation, import three files, confirm columns, run the checks,
decide cases in the Resolution Center (buttons in the details panel), see the proposed output and the
Bridge preview, pass the closing gates, prepare the package, restart, reopen and read the history.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QPushButton

from hrflow.app.history import History
from hrflow.i18n import set_language, tr
from hrflow.operations.model import CaseState, ClosingState
from hrflow.operations.store import OperationStore
from hrflow.profiles.store import ProfileStore
from hrflow.ui import motion
from hrflow.ui.main_window import MainWindow
from hrflow.utils.settings import Settings
from tests.operations.helpers import write_files

pytestmark = pytest.mark.timeout(240)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    motion.set_reduce_motion(True)
    yield
    motion.set_reduce_motion(False)
    set_language("en")


def _window(qtbot, tmp_path: Path, store: OperationStore) -> MainWindow:
    settings = Settings(reviewer_label="QA Reviewer")
    w = MainWindow(settings, ProfileStore(tmp_path / "profiles"), History(tmp_path / "h.json"))
    w.operations._store = store
    qtbot.addWidget(w)
    w.resize(1440, 900)
    w.show()
    return w


def _idle(qtbot, page) -> None:
    qtbot.waitUntil(lambda: not page.busy(), timeout=60000)


def _press(widget, action: str) -> None:
    QApplication.processEvents()  # newly added children are shown on the next event-loop pass
    b = next(
        b for b in widget.findChildren(QPushButton) if b.property("ops_action") == action and b.isVisible()
    )
    b.click()


def _select(page, case_id: str) -> None:
    QApplication.processEvents()  # let the refresh queued by the previous decision run first
    res = page.resolve
    res.refresh()
    res.show_only([case_id])
    assert res.details.case is not None and res.details.case.id == case_id


def test_payroll_closing_through_the_window(qtbot, tmp_path: Path, monkeypatch) -> None:
    files = write_files(tmp_path / "inputs")
    store = OperationStore(tmp_path / "state" / "ops.db")
    w = _window(qtbot, tmp_path, store)
    w.navigate("operations")
    page = w.operations
    assert w.sidebar.buttons["operations"].isChecked()

    # 1. create the monthly operation with the short form
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(tmp_path / "workspace"))
    form.name.setText("October 2026 — Payroll Closing")
    form.create_btn.click()
    ctl = page.ctl
    assert ctl is not None and ctl.op is not None
    op_id = ctl.op.id
    assert page.current_stage == "files"
    assert set(page.files.cards) == {"current", "previous", "master", "overtime"}

    # 2-5. import the files (the file dialog is replaced; the rest is the real code path)
    for role in ("current", "previous", "master"):
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, r=role, **k: (str(files[r]), ""))
        _idle(qtbot, page)
        page.files.choose(role)
        _idle(qtbot, page)
        assert role in ctl.datasets
    assert page.files.cards["current"].status.text() == "Verified"
    # 6. columns: the payroll column check is shown inline
    card = page.files.cards["current"]
    assert card.review_card is not None and not card.review_card.review.blocked
    if card.review_card.review.needs_confirmation:
        card.review_card.confirm.setChecked(True)

    # 7-8. run the existing payroll engine; cases are created from its findings
    page.show_stage("checks")
    page.checks.run()
    _idle(qtbot, page)
    cases = ctl.service.cases_for(ctl.reload_op())
    # the step buttons say where you are: done steps are ticked, Review says how many are left
    tabs = page.stage_tabs.buttons
    assert tabs["files"].property("stage_done") and tabs["checks"].property("stage_done")
    assert not tabs["resolve"].property("stage_done") and not tabs["closing"].property("stage_done")
    assert tabs["resolve"].text() == tr("recon.trail.review", n=len([c for c in cases if c.outstanding]))
    by = {(c.code, c.employee_key): c for c in cases}
    change = by[("PAYROLL_UNEXPECTED_CHANGE", "E002")]
    dup = by[("PAYROLL_DUPLICATE", "E003")]
    bad = by[("PAYROLL_INVALID_AMOUNT", "E004")]

    # 9-10. decide in the Resolution Center
    page.show_stage("resolve")
    details = page.resolve.details
    _select(page, change.id)
    details.value.setText("6600.00")
    details.reason.setText("Approved increase is 10 %")
    _press(details, "propose_correction")
    _select(page, change.id)
    assert store.case(change.id).state == CaseState.PROPOSED
    _press(details, "accept_for_output")
    assert store.case(change.id).state == CaseState.ACCEPTED
    _press_count = len(store.decisions(change.id))
    _select(page, dup.id)
    shown = " ".join(w.text() for w in details.findChildren(QLabel))
    assert "{first_row}" not in shown and "(first at row " in shown  # the first record is named
    rb = next(b for b in details.retain_group.buttons() if b.property("row") == 4)
    rb.setChecked(True)
    details.reason.setText("same record exported twice")
    _press(details, "propose_correction")
    _select(page, dup.id)
    _press(details, "accept_for_output")
    _select(page, bad.id)
    details.value.setText("1750.00")
    details.reason.setText("letter O typed instead of zero")
    _press(details, "propose_correction")
    _select(page, bad.id)
    _press(details, "accept_for_output")
    assert len(store.decisions(change.id)) == _press_count  # other cases did not touch this one

    # 11. proposed output preview + re-check: the salary fix breaks the gross total -> new case
    page.show_stage("output")
    page.output.recheck()
    _idle(qtbot, page)
    gross = next(
        c
        for c in ctl.service.cases_for(ctl.op)
        if c.code == "PAYROLL_TOTAL_MISMATCH" and c.employee_key == "E002"
    )
    assert gross.task == "payroll.output"
    page.show_stage("resolve")
    _select(page, gross.id)
    details.value.setText("8600.00")
    details.reason.setText("gross follows the corrected basic salary")
    _press(details, "propose_correction")
    _select(page, gross.id)
    _press(details, "accept_for_output")
    # remaining cases: critical ones are confirmed one by one, the others get a recorded exception
    for c in ctl.service.cases_for(ctl.op):
        if c.resolved:
            continue
        _select(page, c.id)
        details.reason.setText("checked against the signed payroll register")
        _press(details, "confirm_correct" if c.critical else "record_exception")

    # 12-13. destination preview and validation (source layout)
    page.show_stage("output")
    out = page.output
    assert out.output is not None and out.output.output_rows == 5 and out.output.reconciled
    assert out.result is not None and out.result.ok
    assert out.export_btn.isEnabled()
    e002 = next(r for r in out.result.export_frame().rows() if r[0] == "E002")
    assert Decimal(e002[2]) == Decimal("6600.00")

    # 14. closing gates and the package
    page.show_stage("closing")
    _idle(qtbot, page)
    assert page.closing.report is not None and page.closing.report.ready, [
        (c.id, c.status) for c in page.closing.report.checks
    ]
    assert page.closing.prepare_btn.isEnabled()
    page.closing.prepare_btn.click()
    _idle(qtbot, page)
    _idle(qtbot, page)  # the checklist is evaluated again after writing
    pkgs = store.packages(op_id)
    assert len(pkgs) == 1 and pkgs[0].status == "valid"
    folder = Path(pkgs[0].folder)
    assert {p.name for p in folder.iterdir()} == {
        "Payroll_Proposed_For_Import.xlsx",
        "Payroll_Changes.xlsx",
        "Exceptions_Resolved.xlsx",
        "Exceptions_Pending.xlsx",
        "Change_Audit_Log.csv",
        "Monthly_Closing_Summary.pdf",
        "Package_Manifest.json",
    }
    assert store.operation(op_id).closing_state == ClosingState.PREPARED
    w.close()
    store.close()

    # 15. restart: the operation, its decisions and its history are there
    store2 = OperationStore(tmp_path / "state" / "ops.db")
    w2 = _window(qtbot, tmp_path, store2)
    w2.navigate("operations")
    page2 = w2.operations
    assert any(
        c.property("operation_id") == op_id for c in page2.findChildren(type(page2.cards.itemAt(0).widget()))
    )
    page2.open_operation(op_id)
    _idle(qtbot, page2)
    assert page2.ctl is not None and set(page2.ctl.datasets) == {"current", "previous", "master"}
    _select(page2, change.id)
    hist = store2.decisions(change.id)
    assert [d.action for d in hist] == ["propose_correction", "accept_for_output"]
    assert hist[0].entered_by == "QA Reviewer"
    assert store2.operation(op_id).closing_state == ClosingState.PREPARED
    w2.close()
    store2.close()


def test_operations_page_in_arabic(qtbot, tmp_path: Path) -> None:
    set_language("ar")
    store = OperationStore(tmp_path / "ops.db")
    w = _window(qtbot, tmp_path, store)
    w.navigate("operations")
    page = w.operations
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.folder.setText(str(tmp_path / "ws"))
    form.create_btn.click()
    assert page.ctl is not None and page.ctl.op is not None
    for s in ("overview", "files", "checks", "resolve", "output", "closing"):
        page.show_stage(s)
        _idle(qtbot, page)
    assert page.stage_tabs.buttons["resolve"].text() == "المراجعة"
    w.close()
    store.close()


def test_attendance_missing_checkout_through_the_window(qtbot, tmp_path: Path, monkeypatch) -> None:
    from tests.conftest import write_xlsx
    from tests.operations.test_attendance_operation import LEAVE, LEAVE_HEAD, PUNCH_HEAD, PUNCHES

    inp = tmp_path / "in"
    inp.mkdir()
    files = {
        "attendance": write_xlsx(inp / "punches.xlsx", {"Punches": (PUNCH_HEAD, PUNCHES)}),
        "leave": write_xlsx(inp / "leave.xlsx", {"Leave": (LEAVE_HEAD, LEAVE)}),
    }
    store = OperationStore(tmp_path / "ops.db")
    w = _window(qtbot, tmp_path, store)
    w.navigate("operations")
    page = w.operations
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.kind.set_current("attendance", emit=True)
    form.folder.setText(str(tmp_path / "ws"))
    form.create_btn.click()
    ctl = page.ctl
    assert ctl is not None and ctl.op is not None and ctl.op.kind == "attendance"
    for role in ("attendance", "leave"):
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, r=role, **k: (str(files[r]), ""))
        _idle(qtbot, page)
        page.files.choose(role)
        _idle(qtbot, page)
    page.show_stage("checks")
    page.checks.form.set_values({"report_missing_days": False})  # not offered: keep the company default
    store.set_options(ctl.op.id, {**ctl.op.options, "report_missing_days": False})
    ctl.reload_op()
    page.checks.rebuild()
    page.checks.run()
    _idle(qtbot, page)
    miss = next(c for c in ctl.service.cases_for(ctl.reload_op()) if c.code == "MISSING_CHECK_OUT")
    page.show_stage("resolve")
    _select(page, miss.id)
    details = page.resolve.details
    details.value.setText("17:00")
    details.reason.setText("badge reader fault")
    _press(details, "propose_correction")
    _select(page, miss.id)
    _press(details, "accept_for_output")
    page.show_stage("output")
    out = page.output.output
    assert out is not None and out.added_rows() == 1 and out.reconciled
    assert page.output.result is not None and page.output.result.ok
    w.close()
    store.close()


def test_ops_d03_closing_blockers_stay_listed_until_show_all(qtbot, tmp_path: Path, monkeypatch) -> None:
    files = write_files(tmp_path / "inputs")
    store = OperationStore(tmp_path / "ops.db")
    w = _window(qtbot, tmp_path, store)
    w.navigate("operations")
    page = w.operations
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.folder.setText(str(tmp_path / "ws"))
    form.create_btn.click()
    for role in ("current", "previous", "master"):
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, r=role, **k: (str(files[r]), ""))
        _idle(qtbot, page)
        page.files.choose(role)
        _idle(qtbot, page)
    card = page.files.cards["current"]
    if card.review_card is not None and card.review_card.review.needs_confirmation:
        card.review_card.confirm.setChecked(True)
    page.show_stage("checks")
    page.checks.run()
    _idle(qtbot, page)
    ctl = page.ctl
    crit = [c.id for c in ctl.service.cases_for(ctl.reload_op()) if c.critical][:2]
    page._show_cases(crit)
    QApplication.processEvents()
    res = page.resolve
    assert [c.id for c in res.model.rows] == crit and res.pin_bar.isVisible()
    res.refresh()  # e.g. after a decision: the pinned cases stay listed
    assert [c.id for c in res.model.rows] == crit
    res.pin_clear.click()
    assert len(res.model.rows) > len(crit) and not res.pin_bar.isVisible()
    # finish: what still needs someone is listed first; passed checks fold into one line
    page.show_stage("closing")
    _idle(qtbot, page)
    rows = [page.closing.rows.itemAt(i).widget() for i in range(page.closing.rows.count())]
    assert rows[0].property("check_status") not in (None, "pass")
    assert rows[-1].property("check_id") == "passed" and not rows[-1].is_expanded()
    w.close()
    store.close()


def test_ops_d04_select_row_works_right_to_left(qtbot) -> None:
    import polars as pl
    from PySide6.QtCore import Qt

    from hrflow.ui.models import FrameModel
    from hrflow.ui.tables import DataTable

    t = DataTable(FrameModel(pl.DataFrame({"a": ["1", "2", "3"], "b": ["x", "y", "z"]}), show_row=False))
    t.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    qtbot.addWidget(t)
    t.resize(600, 300)
    t.show()
    t.selectRow(1)
    assert [i.row() for i in t.selectionModel().selectedRows()] == [1]
    t.selectRow(2)
    assert [i.row() for i in t.selectionModel().selectedRows()] == [2]
