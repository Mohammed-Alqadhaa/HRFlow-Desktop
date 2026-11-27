"""The Review card of the Calm Ledger redesign (WP2), through the real window.

Critical said first, each value with its source colour and meaning, the difference in one plain sentence,
progress that moves, names in the list of employees, and the reviewer's own choice of the source that
needs correcting for a wage-rule difference (never chosen by HRFlow).
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QMessageBox

from hrflow.i18n import set_language, tr
from hrflow.operations.model import CaseState
from hrflow.ui import motion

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


def _review(qtbot, tmp_path, monkeypatch, wage_rule: bool = True):
    from tests.ui.test_reconcile_ui import _setup

    w, page, ctl, _files = _setup(qtbot, tmp_path, monkeypatch)
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.wage_rule.setChecked(wage_rule)
    QApplication.processEvents()
    page.matching.run_btn.click()
    qtbot.waitUntil(lambda: not page.busy(), timeout=60000)
    page.show_stage("review")
    QApplication.processEvents()
    return w, page, ctl


def _labels(widget, prop):
    return {lab.property(prop): lab.text() for lab in widget.findChildren(QLabel) if lab.property(prop)}


def test_the_card_says_what_matters_without_opening_details(qtbot, tmp_path, monkeypatch) -> None:
    w, page, ctl = _review(qtbot, tmp_path, monkeypatch)
    focus = page.review.focus
    pay = next(c for c in ctl.recon.cases_for(ctl.op) if c.code == "RECON_AMOUNT_MISMATCH")
    page.review.show_only([pay.id])
    d = focus.details
    QApplication.processEvents()
    assert not d.details_box.is_expanded()
    # each value: its source colour bar, the source name, the value and what it means
    from PySide6.QtWidgets import QWidget

    rules = [f for f in d.findChildren(QWidget) if f.property("source_rule")]  # the source's knot
    assert {f.property("source_rule") for f in rules} == {"s1", "s2"}
    meanings = _labels(d, "focus_meaning")
    assert meanings == {"s1": tr("rec.amount.basic"), "s2": tr("rec.amount.basic")}
    # the difference in one sentence, stating facts only
    diff = next(lab.text() for lab in d.findChildren(QLabel) if lab.property("focus_difference"))
    assert "Payroll workbook" in diff and "HR master" in diff and "500" in diff
    # critical: said first
    crit = next(c for c in ctl.recon.cases_for(ctl.op) if c.critical and c.outstanding)
    page.review.show_only([crit.id])
    chips = [c for c in focus.details.findChildren(QFrame) if c.property("focus_critical")]
    assert chips and chips[0].isVisibleTo(focus.details)
    # progress moves: decided out of all, and what is left
    assert focus.position.text() == tr(
        "focus.progress_line",
        done="0",
        total=f"{len(ctl.recon.cases_for(ctl.op)):,}",
        left=f"{len(ctl.recon.cases_for(ctl.op)):,}",
    )
    # the decision bar sits in the same column as the case, not at the window edge
    assert focus.foot.parentWidget().property("focus_column")
    w.close()


def test_employee_list_shows_names(qtbot, tmp_path, monkeypatch) -> None:
    w, page, _ctl = _review(qtbot, tmp_path, monkeypatch, wage_rule=False)
    focus = page.review.focus
    texts = [focus.queue.item(i).text() for i in range(focus.queue.count())]
    assert any("Omar Saleh" in t and "000102" in t for t in texts), texts[:4]
    w.close()


def test_wage_rule_reviewer_may_name_the_source_to_correct(qtbot, tmp_path, monkeypatch) -> None:
    w, page, ctl = _review(qtbot, tmp_path, monkeypatch)
    focus = page.review.focus
    case = next(
        c
        for c in ctl.recon.cases_for(ctl.op)
        if c.code == "RECON_AMOUNT_RULE_MISMATCH" and c.employee_key == "000107"
    )
    page.review.show_only([case.id])
    d = focus.details
    assert {"needs:s1", "needs:s2", "needs:s3", "fine", "ask"} == set(d.cards)
    assert not any(c.radio.isChecked() for c in d.cards.values())  # nothing chosen for the reviewer
    assert d.cards["needs:s3"].radio.text() == tr("focus.opt.needs_correction", source="Insurance export")
    d.cards["needs:s3"].radio.setChecked(True)
    QApplication.processEvents()
    assert d.reason_label.text() == tr("focus.reason_required")  # critical: the reason is required
    d.reason.setText("GOSI wage not updated after the raise")
    focus.save_btn.click()
    after = ctl.store.case(case.id)
    assert after.state == CaseState.CONFIRMED and after.target_role == "s3"
    assert after.resolution == "source_needs_correction"
    w.close()
