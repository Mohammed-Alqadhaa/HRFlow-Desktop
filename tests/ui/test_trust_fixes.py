"""Regression tests for the Phase 0 trust fixes of the hands-on UX review (findings D-01 ... CODE-48)."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QDate, QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hrflow.i18n import set_language, tr
from hrflow.ui import guards, motion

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


def _wheel(target: QWidget, steps: int = -1) -> None:
    pos = QPointF(target.rect().center())
    ev = QWheelEvent(
        pos,
        QPointF(target.mapToGlobal(pos.toPoint())),
        QPoint(0, 0),
        QPoint(0, 120 * steps),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(target, ev)


def _scroll_page(qtbot):
    area = QScrollArea()
    area.setWidgetResizable(True)
    inner = QWidget()
    lay = QVBoxLayout(inner)
    combo = guards.SafeComboBox()
    combo.addItems(["— not used —", "Employee ID", "National ID", "Department"])
    spin = guards.SafeSpinBox()
    spin.setRange(0, 100)
    spin.setValue(5)
    date = guards.SafeDateEdit()
    date.setDate(QDate(2026, 10, 31))
    lay.addWidget(combo)
    lay.addWidget(spin)
    lay.addWidget(date)
    for _ in range(40):
        lay.addWidget(guards.SafeComboBox())
    area.setWidget(inner)
    area.resize(400, 300)
    qtbot.addWidget(area)
    area.show()
    qtbot.waitExposed(area)
    return area, combo, spin, date


def test_wheel_over_unfocused_controls_scrolls_the_page_instead_of_changing_them(qtbot) -> None:
    """D-01: the wheel silently changed "Contract end" to "Employee ID" while the user scrolled."""
    area, combo, spin, date = _scroll_page(qtbot)
    area.setFocus()
    QApplication.processEvents()
    bar = area.verticalScrollBar()
    assert bar.value() == 0
    _wheel(combo)
    _wheel(spin)
    _wheel(date)
    assert combo.currentIndex() == 0
    assert spin.value() == 5
    assert date.date() == QDate(2026, 10, 31)
    assert bar.value() > 0  # the page scrolled
    assert combo.focusPolicy() == Qt.FocusPolicy.StrongFocus  # the wheel does not take focus either


def test_wheel_still_works_on_a_control_the_user_focused(qtbot) -> None:
    _area, combo, spin, _date = _scroll_page(qtbot)
    combo.setFocus()
    QApplication.processEvents()
    if not combo.hasFocus():  # an offscreen window may refuse activation
        QApplication.setActiveWindow(combo.window())
        combo.setFocus()
    assert guards.guarded_has_focus(combo)
    _wheel(combo, -1)
    assert combo.currentIndex() == 1  # deliberate: the user clicked the list first
    spin.setFocus()
    _wheel(spin, 1)
    assert spin.value() == 6


# ---------------------------------------------------------------------------- the real window
def _reconciliation(qtbot, tmp_path, monkeypatch, lang: str = "en"):
    from tests.ui.test_reconcile_ui import _setup

    return _setup(qtbot, tmp_path, monkeypatch, lang)


def test_a_changed_confirmed_mapping_is_announced_and_can_be_undone(qtbot, tmp_path, monkeypatch) -> None:
    """D-01: a confirmed mapping that changes says so on its card and offers Undo."""
    w, page, ctl, _files = _reconciliation(qtbot, tmp_path, monkeypatch)
    stage = page.sources
    card = stage.cards["s1"]
    card.confirm.setChecked(True)
    QApplication.processEvents()
    op = ctl.op
    assert not ctl.recon.unconfirmed(op, ctl.datasets) or "s1" not in ctl.recon.unconfirmed(op, ctl.datasets)
    assert not card.change_notice.isVisibleTo(card)
    before = dict(ctl.recon.spec(op.id, "s1").fields)
    # pick a field that is not used and give it a column, as the wheel did in the recording
    key, combo = next(
        (k, c) for k, c in card.field_map.widgets.items() if not before.get(k) and c.count() > 1
    )
    combo.setCurrentIndex(1)
    QApplication.processEvents()
    assert "s1" in ctl.recon.unconfirmed(op, ctl.datasets)  # the confirmation was withdrawn
    assert card.change_notice.isVisibleTo(card)
    assert tr(f"rec.field.{key}") in card.change_notice.text.text()
    card.change_notice.action.click()  # Undo
    QApplication.processEvents()
    assert dict(ctl.recon.spec(op.id, "s1").fields) == before
    assert "s1" not in ctl.recon.unconfirmed(op, ctl.datasets)  # the same columns: confirmed again
    assert not card.change_notice.isVisibleTo(card)
    assert stage.cards["s1"].field_map.widgets[key].currentData() is None
    w.close()


def test_save_and_next_moves_on_after_keep_open(qtbot, tmp_path, monkeypatch) -> None:
    """D-02: "Save and go to next" after "Keep the case open" stayed on the same employee."""
    from hrflow.operations.model import CaseState

    w, page, ctl, _files = _reconciliation(qtbot, tmp_path, monkeypatch)
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.run_btn.click()
    qtbot.waitUntil(lambda: not page.busy(), timeout=60000)
    page.show_stage("review")
    focus = page.review.focus
    QApplication.processEvents()
    first = focus.details.case
    assert first is not None
    position_before = focus.position.text()
    d = focus.details
    d.cards["ask"].radio.setChecked(True)  # keep the case open
    QApplication.processEvents()
    d.reason.setText("Waiting for the payroll team")
    focus.save_btn.click()
    QApplication.processEvents()
    assert ctl.store.case(first.id).state == CaseState.UNDER_REVIEW
    shown = focus.details.case
    assert shown is not None and shown.id != first.id  # moved on
    assert not any(c.radio.isChecked() for c in focus.details.cards.values())
    # the kept-open case waits at the end of the queue instead of blocking the front
    ids = [focus.queue.item(i).data(Qt.ItemDataRole.UserRole) for i in range(focus.queue.count())]
    assert ids[-1] == first.id and ids[0] != first.id
    assert focus.position.text() != "" and position_before != ""
    # opening Review again starts at a case that still needs its first decision
    focus.details.case = None
    focus.refresh()
    assert focus.details.case is not None and focus.details.case.id != first.id
    w.close()


def test_a_proposal_still_stays_for_acceptance(qtbot, tmp_path, monkeypatch) -> None:
    """The one deliberate exception: a proposed correction asks to be accepted right away."""
    w, page, ctl, _files = _reconciliation(qtbot, tmp_path, monkeypatch)
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.run_btn.click()
    qtbot.waitUntil(lambda: not page.busy(), timeout=60000)
    page.show_stage("review")
    focus = page.review.focus
    pay = next(c for c in ctl.recon.cases_for(ctl.op) if c.code == "RECON_AMOUNT_MISMATCH")
    page.review.show_only([pay.id])
    d = focus.details
    d.cards["right:s2"].radio.setChecked(True)
    d.reason.setText("Raise approved")
    focus.save_btn.click()
    QApplication.processEvents()
    focus_case = focus.details.case
    assert (
        focus_case is not None
        and focus_case.id == pay.id
        and set(focus.details.cards) >= {"accept", "reject"}
    )
    w.close()


def test_monthly_closing_errors_stay_beside_their_field(qtbot, tmp_path, monkeypatch) -> None:
    """UX-04 in the Resolution Center: a missing reason or value is said under that field and stays."""
    from PySide6.QtWidgets import QFileDialog

    from hrflow.operations.model import CaseState
    from hrflow.operations.store import OperationStore
    from tests.operations.helpers import write_files
    from tests.ui.test_operations_ui import _idle, _press, _select, _window

    files = write_files(tmp_path / "inputs")
    store = OperationStore(tmp_path / "state" / "ops.db")
    w = _window(qtbot, tmp_path, store)
    w.navigate("operations")
    page = w.operations
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(tmp_path / "workspace"))
    form.create_btn.click()
    ctl = page.ctl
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
    change = next(c for c in ctl.service.cases_for(ctl.reload_op()) if c.code == "PAYROLL_UNEXPECTED_CHANGE")
    page.show_stage("resolve")
    details = page.resolve.details
    _select(page, change.id)
    details.value.setText("6600.00")
    _press(details, "propose_correction")  # no reason
    QApplication.processEvents()
    assert store.case(change.id).state == CaseState.OPEN
    assert details.reason_msg.isVisible() and details.reason.property("error") is True
    qtbot.wait(3500)
    assert details.reason_msg.isVisible()
    details.reason.setText("Approved increase")
    details.reason.textEdited.emit(details.reason.text())
    assert not details.reason_msg.isVisible()
    details.value.setText("")
    _press(details, "propose_correction")  # no value
    QApplication.processEvents()
    assert details.value_msg.isVisible() and details.value.property("error") is True
    assert store.case(change.id).state == CaseState.OPEN
    w.close()
