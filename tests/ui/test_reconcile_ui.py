"""Data Reconciliation and the Operations Inbox through the real application window (pytest-qt, off-screen).

The reconciliation vertical slice: create it, import three files through the source cards, see the
suggested columns and confirm them, run the matching, review differences in the comparison panel with
the real buttons, prepare an interim and then a final package, restart, reopen, and find the cases in
the shared inbox.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QDate, QRect, Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QPushButton, QWidget

from hrflow.app.history import History
from hrflow.i18n import set_language, tr
from hrflow.operations.model import Action, CaseState, ClosingState
from hrflow.operations.store import OperationStore
from hrflow.profiles.store import ProfileStore
from hrflow.ui import motion
from hrflow.ui.main_window import MainWindow
from hrflow.ui.theme import apply_theme
from hrflow.utils.settings import Settings
from tests.reconcile.helpers import AS_OF, NAME, SYSTEM, write_files
from tests.reconcile.test_service import EXPECTED

pytestmark = pytest.mark.timeout(240)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    motion.set_reduce_motion(True)
    yield
    motion.set_reduce_motion(False)
    set_language("en")
    app = QApplication.instance()
    if app is not None:
        app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def _window(qtbot, tmp_path: Path, store: OperationStore, lang: str = "en") -> MainWindow:
    set_language(lang)
    app = QApplication.instance()
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang == "ar" else Qt.LayoutDirection.LeftToRight)
    apply_theme(app, "dark", lang)
    settings = Settings(language=lang, reviewer_label="QA Reviewer")
    w = MainWindow(settings, ProfileStore(tmp_path / "profiles"), History(tmp_path / "h.json"))
    w.operations._store = store
    qtbot.addWidget(w)
    w.resize(1440, 900)
    w.show()
    return w


def _idle(qtbot, page) -> None:
    qtbot.waitUntil(lambda: not page.busy(), timeout=60000)


def _press(widget, action: str) -> None:
    QApplication.processEvents()
    b = next(
        b for b in widget.findChildren(QPushButton) if b.property("ops_action") == action and b.isVisible()
    )
    b.click()


def _select(page, case_id: str) -> None:
    QApplication.processEvents()
    page.review.set_mode("list")  # the table view; the one-at-a-time view has its own test below
    page.review.show_only([case_id])
    assert page.review.details.case is not None and page.review.details.case.id == case_id


def _case(ctl, code: str, key: str):
    return next(c for c in ctl.recon.cases_for(ctl.op) if c.code == code and c.employee_key == key)


def _setup(qtbot, tmp_path: Path, monkeypatch, lang: str = "en"):
    """Create a reconciliation and import the three files with the page's own controls."""
    files = write_files(tmp_path / "inputs")
    store = OperationStore(tmp_path / "state" / "ops.db")
    w = _window(qtbot, tmp_path, store, lang)
    w.navigate("reconcile")
    page = w.reconcile
    assert w.sidebar.buttons["reconcile"].isChecked()
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(tmp_path / "workspace"))
    form.name.setText("October 2026 — Employee Records Reconciliation")
    form.saudi.setChecked(False)  # the cases expected below are those without the wage rule
    form.create_btn.click()
    ctl = page.ctl
    assert ctl is not None and ctl.op is not None and page.current_stage == "sources"
    for role in ("s1", "s2", "s3"):
        if role == "s3":
            page.sources.add_btn.click()  # a third source slot
        card = page.sources.cards[role]
        card.name.setText(NAME[role])
        card.name.editingFinished.emit()
        card.system.setCurrentIndex(card.system.findData(SYSTEM[role]))
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, r=role, **k: (str(files[r]), ""))
        _idle(qtbot, page)
        page.sources.choose(role)
        _idle(qtbot, page)
        card.as_of.set_value(AS_OF[role])
        QApplication.processEvents()
    return w, page, ctl, files


def test_reconciliation_through_the_window(qtbot, tmp_path: Path, monkeypatch) -> None:
    w, page, ctl, files = _setup(qtbot, tmp_path, monkeypatch)
    op_id = ctl.op.id
    before = {r: p.read_bytes() for r, p in files.items()}

    # sources: described, columns suggested, nothing confirmed yet -> matching is refused
    s3 = page.sources.cards["s3"]
    assert s3.isVisible() and s3.owner.currentData() == "external"  # follows the kind of system
    assert s3.spec().amounts == {"registered_wage": "Contribution Wage"} and s3.spec().as_of == "2026-10-15"
    assert s3.confirmed.text() == tr("recon.map.st.unconfirmed") and not page.sources.next_btn.isEnabled()
    page.show_stage("matching")
    page.matching.run()
    _idle(qtbot, page)
    assert page.current_stage == "sources" and ctl.store.last_run(op_id, "reconcile") is None

    # a wrong column choice is shown as a warning before anything is compared
    s2 = page.sources.cards["s2"]
    combo = s2.amount_map.widgets["basic"]
    combo.setCurrentIndex(combo.findData("Net Pay"))
    net = s2.amount_map.widgets["net"]
    net.setCurrentIndex(0)
    QApplication.processEvents()
    texts = [lab.text() for lab in s2.findChildren(QLabel)]
    assert any("Net Pay" in t and "looks like" in t for t in texts)
    combo.setCurrentIndex(combo.findData("Basic"))
    net.setCurrentIndex(net.findData("Net Pay"))
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    QApplication.processEvents()
    assert page.sources.next_btn.isEnabled() and s2.confirmed.text() == tr("recon.map.st.confirmed")

    # matching
    page.sources.next_btn.click()
    assert page.current_stage == "matching"
    page.matching.run_btn.click()
    _idle(qtbot, page)
    assert ctl.result is not None and ctl.result.stats["entities"] == 9
    got = sorted((c.code, c.employee_key, c.role) for c in ctl.recon.cases_for(ctl.op))
    assert got == EXPECTED
    assert page.matching.model.rowCount() == 9
    page.matching.mode.set_current("gaps", emit=True)
    assert page.matching.model.rowCount() == 4  # 000105, 000106, 000108, 000109

    # review: the comparison panel shows each source's value and what happens next
    page.show_stage("review")
    pay = _case(ctl, "RECON_AMOUNT_MISMATCH", "000102")
    _select(page, pay.id)
    d = page.review.details
    chips = {
        lab.property("recon_value"): lab.text()
        for lab in d.findChildren(QLabel)
        if lab.property("recon_value")
    }
    assert chips == {"s1": "12000", "s2": "12500"}
    d.target.setCurrentIndex(d.target.findData("s1"))
    assert "corrected copy" in d.next_note.text() and "HR master" in d.next_note.text()
    d.value.setText("12500")
    _press(d, "propose_correction")  # no reason yet
    assert ctl.store.case(pay.id).state == CaseState.OPEN
    d.reason.setText("Raise approved from 1 October")
    _press(d, "propose_correction")
    assert ctl.store.case(pay.id).state == CaseState.PROPOSED
    _select(page, pay.id)
    _press(page.review.details, "accept_for_output")
    accepted = ctl.store.case(pay.id)
    assert accepted.state == CaseState.ACCEPTED and accepted.target_role == "s1"

    # an external source: the proposal becomes an action item, and the panel says so beforehand
    status = _case(ctl, "RECON_STATUS_CONFLICT", "000104")
    _select(page, status.id)
    d = page.review.details
    d.target.setCurrentIndex(d.target.findData("s3"))
    assert "action list" in d.next_note.text() and "sends nothing" in d.next_note.text()

    # follow-up label and date
    d.assignee.setText("Payroll team")
    d.due.set_value("2026-11-20")
    _press(d, "assign")
    assert ctl.store.case(status.id).assignee == "Payroll team"

    # deliverables: interim while critical cases are open
    page.show_stage("deliverables")
    rep = page.deliverables.report
    assert rep is not None and rep.hard_ok and not rep.complete
    assert page.deliverables.prepare_btn.text() == tr("recon.del.prepare_interim")
    page.deliverables.prepare_btn.click()
    _idle(qtbot, page)
    _idle(qtbot, page)
    pkg = ctl.store.packages(op_id)[0]
    assert pkg.status == "valid" and Path(pkg.folder).name.endswith("_Interim")
    assert (Path(pkg.folder) / "Corrected_1_HR master.xlsx").is_file()

    # "Show N" pins the open critical cases in the review list
    crit = rep.check("critical_reviewed")
    page._show_cases(list(crit.blockers))
    qtbot.waitUntil(lambda: page.review.model.rowCount() == len(crit.blockers) == 4, timeout=5000)
    assert page.review.pin_bar.isVisible()

    # conclude everything else with the same calls the buttons make, then the package is final
    for c in ctl.recon.cases_for(ctl.op):
        if not c.resolved:
            ctl.recon.decide(
                c.id, Action.CONFIRM, c.version, "checked with the branch", "QA", resolution="both_valid"
            )
    page.show_stage("deliverables")
    assert page.deliverables.report.complete
    assert page.deliverables.prepare_btn.text() == tr("recon.del.prepare")
    page.deliverables.prepare_btn.click()
    _idle(qtbot, page)
    _idle(qtbot, page)
    final = ctl.store.packages(op_id)[0]
    man = json.loads((Path(final.folder) / "Package_Manifest.json").read_text("utf-8"))
    assert man["completeness"] == "final" and all(v["passed"] for v in man["verification"])
    assert ctl.store.operation(op_id).closing_state == ClosingState.PREPARED
    assert {r: p.read_bytes() for r, p in files.items()} == before
    w.close()

    # restart: the reconciliation, its sources, cases, decisions and packages are still there
    store2 = OperationStore(tmp_path / "state" / "ops.db")
    w2 = _window(qtbot, tmp_path, store2)
    w2.navigate("reconcile")
    page2 = w2.reconcile
    QApplication.processEvents()
    assert page2.cards.count() == 1
    page2.open_operation(op_id)
    _idle(qtbot, page2)
    assert page2.w_state.text() == tr("ops.state.package_prepared")
    assert page2.ctl.store.case(pay.id).state == CaseState.ACCEPTED
    assert len(page2.ctl.datasets) == 3 and not page2.ctl.load_errors
    page2.show_stage("review")
    _select(page2, pay.id)
    assert len(page2.ctl.store.decisions(pay.id)) == 2
    w2.close()


def test_inbox_lists_reconciliation_cases_and_opens_them_in_place(qtbot, tmp_path: Path, monkeypatch) -> None:
    w, page, ctl, _files = _setup(qtbot, tmp_path, monkeypatch)
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.run_btn.click()
    _idle(qtbot, page)
    w.navigate("inbox")
    inbox = w.inbox
    QApplication.processEvents()
    assert inbox.model.rowCount() == len(EXPECTED) and inbox.table.isVisible()
    inbox.critical.setChecked(True)
    assert inbox.model.rowCount() == 5
    inbox.critical.setChecked(False)
    inbox.search.setText("000109")
    inbox.reload()
    assert inbox.model.rowCount() == 2
    inbox.search.setText("")
    inbox.reload()
    # safe batch: non-critical cases get the reason, critical ones are refused
    inbox.table.selectAll()
    inbox.batch_reason.setText("reviewed in the weekly meeting")
    inbox._batch(Action.CONFIRM)
    states = [c.state for c in ctl.recon.cases_for(ctl.op)]
    assert states.count(CaseState.CONFIRMED) == 3 and states.count(CaseState.OPEN) == 5
    assert inbox.model.rowCount() == 5  # "needs a decision" no longer lists the concluded ones
    # export what is listed
    out = tmp_path / "actions.xlsx"
    assert inbox.export_rows(out) == 5 and out.stat().st_size > 0
    # open a case where it can be worked on
    target = inbox.model.rows[0]["id"]
    inbox.table.selectRow(0)
    inbox.open_btn.click()
    _idle(qtbot, page)
    assert w.current == "reconcile" and page.current_stage == "review"
    qtbot.waitUntil(lambda: page.review.details.case is not None and page.review.details.case.id == target)
    w.close()


def test_arabic_reconciliation_screens_build_right_to_left(qtbot, tmp_path: Path, monkeypatch) -> None:
    w, page, ctl, _files = _setup(qtbot, tmp_path, monkeypatch, lang="ar")
    assert w.layoutDirection() == Qt.LayoutDirection.RightToLeft
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.run_btn.click()
    _idle(qtbot, page)
    page.show_stage("review")
    case = _case(ctl, "RECON_STATUS_CONFLICT", "000104")
    _select(page, case.id)  # row selection works right-to-left
    d = page.review.details
    d.reason.setText("ترك العمل في 12 أكتوبر")
    _press(d, "confirm_correct:both_valid")
    assert ctl.store.case(case.id).resolution == "both_valid"
    page.show_stage("deliverables")
    page.deliverables.prepare_btn.click()
    _idle(qtbot, page)
    _idle(qtbot, page)
    pkg = ctl.store.packages(ctl.op.id)[0]
    assert pkg.status == "valid"
    for stage in ("overview", "sources", "matching", "review", "deliverables"):
        page.show_stage(stage)
        QApplication.processEvents()
    w.navigate("inbox")
    QApplication.processEvents()
    assert w.inbox.model.rowCount() > 0
    w.close()


def _choose(details, key: str) -> None:
    QApplication.processEvents()
    details.cards[key].radio.setChecked(True)


def test_review_one_case_at_a_time(qtbot, tmp_path: Path, monkeypatch) -> None:
    """The default Review view: queue, large values, an answer in words, one button, next case."""
    w, page, ctl, _files = _setup(qtbot, tmp_path, monkeypatch)
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.run_btn.click()
    _idle(qtbot, page)
    page.show_stage("review")
    focus = page.review.focus
    assert page.review.current_mode() == "focus" and focus.isVisible()
    assert focus.queue.count() == len(EXPECTED)  # everything needs a decision at first
    focus.filter.set_current("critical", emit=True)
    assert focus.queue.count() == 5
    focus.filter.set_current("open", emit=True)

    # open the pay difference: each file's value is shown large, with its column and row
    pay = _case(ctl, "RECON_AMOUNT_MISMATCH", "000102")
    page.review.show_only([pay.id])
    d = page.review.details
    assert page.review.current_mode() == "focus" and d.case.id == pay.id
    values = {
        lab.property("focus_value_text"): lab.text()
        for lab in d.findChildren(QLabel)
        if lab.property("focus_value_text")
    }
    assert values == {
        "s1": f"12,000 {tr('unit.sar')}",
        "s2": f"12,500 {tr('unit.sar')}",
    }  # as the design writes it
    raw = {lab.property("focus_value_text"): lab.property("focus_value_raw") for lab in d.findChildren(QLabel)
           if lab.property("focus_value_text")}  # fmt: skip
    assert raw == {"s1": "12000", "s2": "12500"}  # the recorded values themselves, never rounded
    assert set(d.cards) == {"right:s1", "right:s2", "both", "ask"}
    # short answers that say what gets corrected: payroll right means the master file is corrected
    assert d.cards["right:s2"].radio.text() == tr("focus.opt.fix", source=ctl.role_label("s1"))
    assert d.cards["ask"].radio.text() == tr("focus.opt.ask")

    # no answer is chosen in advance, the save button is off until one is, and the queue stays out of the way
    assert not any(c.radio.isChecked() for c in d.cards.values())
    assert not focus.save_btn.isEnabled() and not focus.rail.isVisible()
    # one Details fold, closed: sources, follow-up and history are inside it
    QApplication.processEvents()  # Qt shows newly built widgets on the next event loop pass
    assert not d.details_box.is_expanded()
    assert all(not lab.isVisibleTo(d) for lab in d.findChildren(QLabel) if lab.property("focus_detail"))
    # the reason is not hidden in Details: it appears under the answers once one is chosen (UX-05)
    assert not d.reason.isVisibleTo(d)
    assert focus.queue_btn.text() == tr("focus.queue_btn")
    focus.save_btn.click()
    assert ctl.store.case(pay.id).state == CaseState.OPEN
    # the consequence appears under the chosen answer, before anything is saved
    _choose(d, "right:s2")
    assert d.cards["right:s2"].caption.isVisible() and "corrected copy" in d.cards["right:s2"].caption.text()
    assert not d.cards["both"].caption.isVisible()
    assert d.reason.isVisibleTo(d) and not d.details_box.is_expanded()
    assert d.reason_label.text() == tr("focus.reason_required")  # said before saving, not after
    assert focus.save_btn.isEnabled()
    focus.save_btn.click()  # a reason is required for a pay change
    assert ctl.store.case(pay.id).state == CaseState.OPEN
    # the message stays under the reason field, outlines it, and does not cover the buttons (UX-04)
    QApplication.processEvents()
    assert d.reason_msg.isVisible() and d.reason_msg.text.text() == tr("err.ops_reason_required")
    assert d.reason.property("error") is True
    qtbot.wait(50)  # the page scrolls to the field once laid out
    top_left = d.reason.mapTo(d.viewport(), d.reason.rect().topLeft())
    assert d.viewport().rect().intersects(QRect(top_left, d.reason.size()))  # the field is on screen
    qtbot.wait(3500)  # the old toast was gone after about two seconds
    assert d.reason_msg.isVisible()
    d.reason.setText("Raise approved from 1 October")
    d.reason.textEdited.emit(d.reason.text())
    assert not d.reason_msg.isVisible() and d.reason.property("error") is False
    focus.save_btn.click()
    saved = ctl.store.case(pay.id)
    assert saved.state == CaseState.PROPOSED and saved.target_role == "s1" and saved.proposed_value == "12500"

    # the proposal stays in the queue, first, waiting for acceptance
    QApplication.processEvents()
    d = page.review.details
    assert d.case.id == pay.id and set(d.cards) == {"accept", "reject", "ask"}
    # opening another state of the case does not choose for the reviewer either
    assert not any(c.radio.isChecked() for c in d.cards.values()) and not focus.save_btn.isEnabled()
    _choose(d, "accept")
    focus.save_btn.click()
    assert ctl.store.case(pay.id).state == CaseState.ACCEPTED
    QApplication.processEvents()
    assert page.review.details.case.id != pay.id  # moved on to the next case
    assert focus.queue.count() == len(EXPECTED) - 1

    # a missing employee: the answer is a sentence, the action list gets the item
    missing = _case(ctl, "RECON_NOT_IN_SOURCE", "000105")
    page.review.show_only([missing.id])
    d = page.review.details
    assert set(d.cards) == {"add", "remove", "expected", "ask"}
    _choose(d, "add")
    d.reason.setText("Never registered")
    focus.save_btn.click()
    after = ctl.store.case(missing.id)
    assert (
        after.state == CaseState.PROPOSED
        and after.resolution == "add_to_source"
        and after.target_role == "s3"
    )

    # skip moves on without recording; "both are right" concludes a case
    before = page.review.details.case.id
    focus.skip_btn.click()
    assert page.review.details.case.id != before
    status = _case(ctl, "RECON_STATUS_CONFLICT", "000104")
    page.review.show_only([status.id])
    d = page.review.details
    _choose(d, "both")
    d.reason.setText("Left on 12 October; master not yet updated")
    focus.save_btn.click()
    done = ctl.store.case(status.id)
    assert done.state == CaseState.CONFIRMED and done.resolution == "both_valid"

    # the table view is one click away and shows the same cases
    page.review.mode.set_current("list", emit=True)
    assert page.review.current_mode() == "list" and page.review.model.rowCount() > 0
    page.review.mode.set_current("focus", emit=True)
    assert page.review.current_mode() == "focus"
    w.close()


def test_simplified_navigation_trail_and_start_screen(qtbot, tmp_path: Path, monkeypatch) -> None:
    """Work first in the sidebar, tools folded; the trail, file summary, inbox tabs and Continue card."""
    w, page, ctl, _files = _setup(qtbot, tmp_path, monkeypatch)
    side = w.sidebar
    assert side.buttons["reconcile"].text() == "Compare files" and side.buttons["home"].text() == "Dashboard"
    assert "payroll" not in side.buttons  # the tools live in one directory page
    w.navigate("payroll")  # reaching a tool desk keeps Tools selected
    assert side.buttons["tools"].isChecked()
    w.navigate("reconcile")

    # how the columns were read: meaning, column, first values — national IDs masked
    card = page.sources.cards["s1"]
    samples = {
        lab.property("recon_sample"): lab.text()
        for lab in card.findChildren(QLabel)
        if lab.property("recon_sample")
    }
    assert samples["Employee ID"].startswith("000101")
    assert samples["National ID"] and all(
        part.count("•") or "*" in part for part in samples["National ID"].split(" · ")
    )
    raw = str(ctl.datasets["s1"].df["National ID"][0])
    assert raw not in samples["National ID"]

    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.run_btn.click()
    _idle(qtbot, page)
    page.show_stage("review")
    tabs = page.stage_tabs.buttons
    assert tabs["sources"].property("stage_done") and tabs["matching"].property("stage_done")
    assert tabs["review"].text() == tr("recon.trail.review", n=len(EXPECTED))
    assert not tabs["deliverables"].property("stage_done") and not tabs["review"].property("stage_done")

    # finish: what is in order is one line; what needs someone is spelled out
    page.show_stage("deliverables")
    QApplication.processEvents()
    ids = {x.property("check_id") for x in page.deliverables.findChildren(QWidget) if x.property("check_id")}
    assert "in_order" in ids and "critical_reviewed" in ids and "sources_present" not in ids

    # inbox: tabs with counts, badge on the sidebar
    w.navigate("inbox")
    QApplication.processEvents()
    inbox = w.inbox
    assert inbox.tabs.buttons["needs_action"].text() == f"{tr('inbox.view.needs_action')} {len(EXPECTED)}"
    # the sidebar shows the same number as the tab and Today: everything waiting, not only the critical ones
    assert side.buttons["inbox"].status is not None and side.buttons["inbox"].status.count == len(EXPECTED)
    # search is in view from the start (UX-34); the case reference column stays hidden
    assert not inbox.filters_box.isHidden() and inbox.table.isColumnHidden(inbox.model.columnCount() - 1)
    inbox.tabs.buttons["resolved"].click()
    assert inbox.model.rowCount() == 0
    inbox.tabs.buttons["all"].click()
    assert inbox.model.rowCount() == len(EXPECTED)

    # start screen: continue where you stopped
    w.navigate("home")
    QApplication.processEvents()
    dash = w.dashboard
    assert dash.continue_card is not None
    texts = [lab.text() for lab in dash.continue_card.findChildren(QLabel)]
    # the row names the work and, in the line under it, how much is left; nothing more
    assert ctl.op.name in texts and any(tr("dash.left", n=len(EXPECTED)) in t for t in texts)
    assert len(dash.waiting_rows) == 3  # the first cases waiting; the Inbox has the rest
    go = next(
        b for b in dash.continue_card.findChildren(QPushButton) if b.property("dash_action") == "continue"
    )
    go.click()
    _idle(qtbot, page)
    assert w.current == "reconcile" and page.current_stage == "review"
    w.close()
