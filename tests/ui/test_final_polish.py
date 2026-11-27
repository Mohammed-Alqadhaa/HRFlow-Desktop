"""Defects found in the live hands-on test of the Calm Ledger build (2026-11-23), each pinned by a test.

The review card opens every case at its name, its critical tag and its values; a proposed correction
says "Save proposal"; a follow-up keeps the case on screen; a name finds its cases in the list; pages
never scroll sideways; the exports keep the proposal's reason and use the review screen's words;
counted nouns instead of "(s)"; the calendar's weekend is Friday and Saturday.
"""

from __future__ import annotations

import datetime as dt

import pytest
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QFileDialog, QFrame, QLabel, QMessageBox, QWidget

from hrflow.i18n import FINDINGS, UI, set_language, tr
from hrflow.operations.model import Action, CaseState
from hrflow.ui import motion

pytestmark = pytest.mark.timeout(240)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    motion.set_reduce_motion(True)
    yield
    motion.set_reduce_motion(False)
    set_language("en")


def _review(qtbot, tmp_path, monkeypatch):
    from tests.ui.test_review_card import _review as setup

    return setup(qtbot, tmp_path, monkeypatch)


def _proposing_case(page, ctl):
    """An open case whose answers include a proposed correction (for example a missing number)."""
    focus = page.review.focus
    for c in ctl.recon.cases_for(ctl.op):
        if not c.outstanding:
            continue
        page.review.show_only([c.id])
        QApplication.processEvents()
        if any(o["action"] == Action.PROPOSE for o in focus.details.options):
            return c
    raise AssertionError("no case with a proposed correction in the test data")


def test_every_case_opens_at_its_name_and_values(qtbot, tmp_path, monkeypatch) -> None:
    w, page, ctl = _review(qtbot, tmp_path, monkeypatch)
    w.resize(1280, 720)
    focus = page.review.focus
    d = focus.details
    crit = [c for c in ctl.recon.cases_for(ctl.op) if c.critical and c.outstanding]
    page.review.show_only([crit[0].id])
    QApplication.processEvents()
    bar = d.verticalScrollBar()
    bar.setValue(bar.maximum())  # the reviewer scrolled to the bottom of this case
    focus.skip()
    QApplication.processEvents()
    QApplication.processEvents()
    assert d.case is not None and d.case.id != crit[0].id
    assert bar.value() == 0  # the next case starts at the top, not where the last one was scrolled
    # who the decision is about and whether it is critical stay in sight next to the buttons
    if d.case.critical and d.case.outstanding:
        assert focus.context_chip.isVisibleTo(focus)
    assert d.case.employee_key and d.case.employee_key in focus.context_text.text()
    w.close()


def test_a_proposed_correction_says_save_proposal(qtbot, tmp_path, monkeypatch) -> None:
    w, page, ctl = _review(qtbot, tmp_path, monkeypatch)
    focus = page.review.focus
    _proposing_case(page, ctl)
    d = focus.details
    propose = next(o for o in d.options if o["action"] == Action.PROPOSE)
    d.cards[propose["key"]].radio.setChecked(True)
    QApplication.processEvents()
    assert focus.save_btn.text() == tr("focus.save_proposal")  # not "go to next": it stays for acceptance
    other = next((o for o in d.options if o["action"] != Action.PROPOSE), None)
    if other is not None:
        d.cards[other["key"]].radio.setChecked(True)
        QApplication.processEvents()
        assert focus.save_btn.text() == tr("focus.save_next")
    w.close()


def test_saving_a_follow_up_keeps_the_case_on_screen(qtbot, tmp_path, monkeypatch) -> None:
    w, page, ctl = _review(qtbot, tmp_path, monkeypatch)
    focus = page.review.focus
    d = focus.details
    case = next(c for c in ctl.recon.cases_for(ctl.op) if c.outstanding)
    page.review.show_only([case.id])
    d.details_box.set_expanded(True)
    QApplication.processEvents()
    d.assignee.setText("Payroll team")
    d._assign()
    QApplication.processEvents()
    QApplication.processEvents()
    assert d.case is not None and d.case.id == case.id  # it used to jump to the next case
    assert d.details_box.is_expanded()  # and Details stay open where the follow-up was typed
    assert ctl.store.case(case.id).assignee == "Payroll team"
    w.close()


def test_a_name_finds_its_cases_in_the_list(qtbot, tmp_path, monkeypatch) -> None:
    w, page, ctl = _review(qtbot, tmp_path, monkeypatch)
    keyed = next(c for c in ctl.recon.cases_for(ctl.op) if c.employee_key)
    ctl.store.set_names(ctl.op.id, {keyed.employee_key: "Huda Testname"})
    page.review.set_mode("list")
    lst = page.review.list
    lst.search.setText("testname")
    QApplication.processEvents()
    assert lst.model.rows and all(c.employee_key == keyed.employee_key for c in lst.model.rows)
    w.close()


def test_name_differences_never_show_name_fingerprints() -> None:
    from hrflow.reconcile.package import values_text

    case = _case("RECON_NAME_MISMATCH", {"roles": ["s1", "s2"]}, "s1=#085f69|s2=#0a1b2c")
    text = values_text(case, {})
    assert "#" not in text and "s1, s2" in text


def _case(code: str, params: dict, original: str = "") -> object:
    from types import SimpleNamespace

    return SimpleNamespace(code=code, params=params, original_value=original)


def test_the_page_never_scrolls_sideways_after_matching(qtbot, tmp_path, monkeypatch) -> None:
    from qa.ux.layout_audit import audit

    w, page, _ctl = _review(qtbot, tmp_path, monkeypatch)
    for size in ((1500, 920), (1280, 720)):
        w.resize(*size)
        page.show_stage("matching")
        QApplication.processEvents()
        QApplication.processEvents()
        bar = page.matching.horizontalScrollBar()
        assert bar.maximum() == 0, size  # the result tiles reflow instead of widening the page
        assert [p for p in audit(w) if "sideways" in p] == [], size
    page.show_stage("review")
    page.review.set_mode("list")
    QApplication.processEvents()
    QApplication.processEvents()
    lst = page.review.list
    lst.table.selectRow(0)
    QApplication.processEvents()
    QApplication.processEvents()
    d = lst.details
    assert d.host.width() <= d.viewport().width()  # the details panel is never cut off on the right
    w.close()


def test_the_queue_filters_keep_room_for_their_text(qtbot, tmp_path, monkeypatch) -> None:
    w, page, _ctl = _review(qtbot, tmp_path, monkeypatch)
    focus = page.review.focus
    focus.toggle_queue()
    QApplication.processEvents()
    for b in focus.filter.buttons.values():
        assert b.width() >= b.sizeHint().width(), b.text()  # "Critical 104" was cut to "ritical 10"
    w.close()


def test_exports_keep_the_proposal_reason_and_the_review_words(tmp_path) -> None:
    from hrflow.operations import cases as C
    from hrflow.operations.closing import _last_reason
    from hrflow.reconcile.package import conclusion_label
    from tests.reconcile.helpers import make_recon
    from tests.reconcile.test_service import run

    set_language("en")
    svc, op, ds = make_recon(tmp_path)
    run(svc, op, ds)
    cases = svc.cases_for(op)
    missing = next((c for c in cases if c.code == "RECON_MISSING_IDENTIFIER"), None)
    if missing is not None:
        after = svc.decide(
            missing.id,
            Action.PROPOSE,
            missing.version,
            "Number confirmed with HR",
            "QA",
            value="009999",
            datasets=ds,
        )
        after = svc.decide(after.id, Action.ACCEPT, after.version, "", "QA", datasets=ds)
        reason, _by, _at = _last_reason(svc.store.decisions(after.id))
        assert reason == "Number confirmed with HR"  # the acceptance needed no note; the reason stays
    plain = [c for c in cases if c.outstanding and not c.critical][:2]
    changed, _refused = C.batch_decide(svc.store, [c.id for c in plain], Action.CONFIRM, "Checked", "QA")
    assert changed == len(plain)
    for c in plain:
        assert conclusion_label(svc.store.case(c.id)) == tr("rec.res.no_change")  # same as one by one
    assert tr(f"focus.state.{CaseState.CONFIRMED}") == "Decided"


def test_an_accepted_closing_correction_keeps_the_proposal_reason(tmp_path) -> None:
    # the comparison test data has no proposal to accept, so the closing path pins the shared rule
    from hrflow.operations import cases as C
    from hrflow.operations.closing import _last_reason
    from tests.operations.helpers import case_of
    from tests.operations.test_payroll_operation import _ready_operation

    svc, op, _ds = _ready_operation(tmp_path)
    bad = case_of(svc, op, "PAYROLL_INVALID_AMOUNT", "E004")
    bad = C.decide(
        svc.store, bad.id, Action.PROPOSE, bad.version, "letter O typed for zero", "QA", value="1750.00"
    )
    bad = C.decide(svc.store, bad.id, Action.ACCEPT, bad.version, "", "QA")
    reason, by, _at = _last_reason(svc.store.decisions(bad.id))
    assert (reason, by) == ("letter O typed for zero", "QA")


def test_no_message_says_s_in_brackets() -> None:
    left = [k for k, v in {**UI, **FINDINGS}.items() if "(s)" in v[0]]
    assert left == []
    assert tr("dash.continue_none", "ar", files=2).startswith("أُضيف ملفان")
    assert tr("ops.res.batch_done", "en", n=1, refused=0).startswith("Applied to 1 case.")


def test_the_calendar_weekend_is_friday_and_saturday(qtbot) -> None:
    from hrflow.ui import theme
    from hrflow.ui.datefields import calendar

    cal = calendar(dt.date(2026, 10, 27))
    qtbot.addWidget(cal)
    accent = theme.qcolor(theme.INK["accent"]).name()  # the accent as text: its readable shade
    weekend = {d for d in Qt.DayOfWeek if cal.weekdayTextFormat(d).foreground().color().name() == accent}
    assert weekend == {Qt.DayOfWeek.Friday, Qt.DayOfWeek.Saturday}


def test_a_popup_stays_inside_the_window(qtbot) -> None:
    from hrflow.ui.datefields import popup_point

    win = QWidget()
    qtbot.addWidget(win)
    win.setGeometry(QRect(100, 100, 600, 400))
    anchor = QWidget(win)
    anchor.setGeometry(560, 40, 30, 30)  # near the right edge
    win.show()
    p = popup_point(anchor, QSize(400, 300))
    g = win.geometry()
    assert g.left() <= p.x() and p.x() + 400 <= g.right()


def test_all_tools_says_it_opens_a_list(qtbot) -> None:
    from hrflow.ui.nav import Sidebar

    bar = Sidebar(collapsed=False)
    qtbot.addWidget(bar)
    # Selvedge: Tools is one page (the directory of the twelve tools), not a folding list
    with qtbot.waitSignal(bar.navigate) as sig:
        bar.tools_btn.click()
    assert sig.args == ["tools"] and bar.tools_btn is bar.buttons["tools"]


def test_file_pickers_open_where_the_last_file_was_chosen(qtbot, monkeypatch, tmp_path) -> None:
    from hrflow.ui import dialogs

    seen: list[str] = []

    def fake(parent, title, directory, filters):
        seen.append(directory)
        return str(tmp_path / "data" / "payroll.xlsx"), ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(fake))
    monkeypatch.setattr(dialogs, "_last_folder", "")
    dialogs.open_file(None, "first")
    dialogs.open_file(None, "second")
    assert seen[0] == "" and seen[1].endswith("data")


def test_menus_and_tables_use_the_interface_font() -> None:
    from hrflow.ui import theme

    app = QApplication.instance()
    theme.apply_theme(app, "dark", "en")
    body = app.font().pointSizeF()
    assert QApplication.font("QMenu").pointSizeF() == pytest.approx(body)  # not the 9 pt system font
    assert QApplication.font("QTableView").pointSizeF() >= body - 1.5
    assert isinstance(QApplication.font("QAbstractItemView"), QFont)


def test_a_card_without_values_says_what_was_noticed(qtbot, tmp_path, monkeypatch) -> None:
    w, page, ctl = _review(qtbot, tmp_path, monkeypatch)
    focus = page.review.focus
    for c in ctl.recon.cases_for(ctl.op):
        page.review.show_only([c.id])
        QApplication.processEvents()
        d = focus.details
        has_values = bool([f for f in d.findChildren(QFrame) if f.property("focus_value")])
        if not has_values and c.code not in ("RECON_NOT_IN_SOURCE",) and c.outstanding:
            said = [lab for lab in d.findChildren(QLabel) if lab.property("focus_message")]
            assert said and said[0].isVisibleTo(d), c.code
            break
    w.close()


def test_popup_point_in_arabic_aligns_to_the_right(qtbot) -> None:
    from hrflow.ui.datefields import popup_point

    win = QWidget()
    qtbot.addWidget(win)
    win.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    win.setGeometry(QRect(100, 100, 600, 400))
    anchor = QWidget(win)
    anchor.setGeometry(10, 40, 30, 30)  # near the left edge in Arabic
    win.show()
    p = popup_point(anchor, QSize(300, 200))
    assert p.x() >= win.geometry().left() and isinstance(p, QPoint)


def test_no_answer_looks_chosen_when_the_next_case_opens(qtbot, tmp_path, monkeypatch) -> None:
    w, page, _ctl = _review(qtbot, tmp_path, monkeypatch)
    w.show()
    w.activateWindow()
    focus = page.review.focus
    d = focus.details
    plain = next(o for o in d.options if o["action"] != Action.PROPOSE)
    d.cards[plain["key"]].radio.setChecked(True)
    d.reason.setText("Checked with the source (test)")
    focus.save_btn.setFocus(Qt.FocusReason.TabFocusReason)
    focus.save_btn.click()  # saved: the next case opens and the button is off until an answer is chosen
    for _ in range(3):
        QApplication.processEvents()
    rings = [k for k, c in d.cards.items() if c.radio.property("kbfocus")]
    assert rings == []  # no answer on the new case carries the ring as if it were chosen
    fw = QApplication.focusWidget()
    assert fw is None or not fw.property("kbfocus")  # nothing shows the keyboard ring after a mouse save
    assert all(not c.radio.isChecked() for c in d.cards.values())
    w.close()


@pytest.mark.parametrize("height", [700, 820])
def test_a_refused_save_shows_the_reason_field_in_a_small_window(
    qtbot, tmp_path, monkeypatch, height
) -> None:
    """CI's smaller window: the field with the error must come into view, not stay below the fold."""
    from PySide6.QtCore import QRect

    w, page, ctl = _review(qtbot, tmp_path, monkeypatch)
    w.resize(1400, height)
    focus = page.review.focus
    pay = next(c for c in ctl.recon.cases_for(ctl.op) if c.code == "RECON_AMOUNT_MISMATCH")
    page.review.show_only([pay.id])
    d = focus.details
    QApplication.processEvents()
    d.cards["right:s2"].radio.setChecked(True)  # a pay change: a reason is required
    focus.save_btn.click()
    qtbot.wait(50)
    assert ctl.store.case(pay.id).state == CaseState.OPEN and d.reason_msg.isVisible()
    top_left = d.reason.mapTo(d.viewport(), d.reason.rect().topLeft())
    assert d.viewport().rect().intersects(QRect(top_left, d.reason.size()))
    w.close()
