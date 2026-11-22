"""Small windows and the keyboard (Calm Ledger WP9, review §7 and UX-42).

A 1280x720 window (or 1080p at 150 % scaling) never cuts off a decision; the collapsed menu shows
counts inside its items; Enter saves a decision only when it is valid; Arabic words in the English
interface use an Arabic face.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QWidget

from hrflow.i18n import set_language
from hrflow.operations.model import CaseState
from hrflow.ui import motion, theme
from hrflow.ui.components import FlowLayout
from hrflow.ui.nav import NavItem, NavStatus, Sidebar

pytestmark = pytest.mark.timeout(240)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    motion.set_reduce_motion(True)
    yield
    motion.set_reduce_motion(False)
    set_language("en")


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_collapsed_menu_items_fit_the_rail_and_show_the_count(qtbot, lang) -> None:
    set_language(lang)
    bar = Sidebar(collapsed=True)
    bar.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang == "ar" else Qt.LayoutDirection.LeftToRight)
    qtbot.addWidget(bar)
    bar.resize(bar.width(), 720)
    bar.show()
    QApplication.processEvents()
    items = [it for it in bar.findChildren(NavItem) if it.isVisible()]
    assert items
    for it in items:
        # the item was 40 px in a 32 px rail: cut off on the right in English, on the left in Arabic
        assert it.visibleRegion().boundingRect() == it.rect(), it.key
    item = items[1]
    for count in (9, 1500):  # a number, not an unlabelled dot; "999+" for a large one
        item.set_status(NavStatus("waiting", "info", count))
        item.grab()
        assert item.badge_rect is not None
        assert QRectF(item.rect()).contains(item.badge_rect), (lang, count, item.badge_rect)


@pytest.mark.parametrize("rtl", [False, True])
def test_buttons_wrap_instead_of_being_cut_off(qtbot, rtl) -> None:
    host = QWidget()
    qtbot.addWidget(host)
    host.setLayoutDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight)
    flow = FlowLayout(host)
    texts = ("Correct the value", "The value is right — no change", "Keep it open", "Defer")
    buttons = [QPushButton(t) for t in texts]
    for b in buttons:
        flow.addWidget(b)
    width = max(b.sizeHint().width() for b in buttons) + 10  # room for the widest, not for all of them
    host.resize(width, flow.heightForWidth(width))
    host.show()
    QApplication.processEvents()
    for b in buttons:
        g = b.geometry()
        assert g.left() >= 0 and g.right() < width, (b.text(), g)
    assert len({b.geometry().top() for b in buttons}) > 1  # more than one line
    assert flow.heightForWidth(width) > flow.heightForWidth(2000)
    first = buttons[0].geometry()
    assert (first.right() == width - 1) if rtl else (first.left() == 0)  # starts at the reading edge


def test_closing_review_fits_a_small_laptop(qtbot, tmp_path, monkeypatch) -> None:
    from tests.ui.test_closing_review import _closing

    w, page, _store = _closing(qtbot, tmp_path, monkeypatch)
    w.resize(1280, 720)
    page.show_stage("resolve")
    rc = page.resolve
    QApplication.processEvents()
    assert rc.left.isHidden()  # the filters fold away so the decision has the room
    rc.table.selectRow(0)
    qtbot.waitUntil(lambda: rc.details.case is not None, timeout=10000)
    d = rc.details
    QApplication.processEvents()
    vp = d.viewport()
    assert d.host.width() <= vp.width()  # nothing makes the panel wider than its space
    shown = [b for b in d.findChildren(QPushButton) if b.isVisibleTo(d)]
    assert shown
    for b in shown:
        left = b.mapTo(vp, b.rect().topLeft()).x()
        assert left >= 0 and left + b.width() <= vp.width(), b.text()
    main = next(b for b in shown if b.property("variant") == "primary")
    assert main.mapTo(vp, main.rect().bottomLeft()).y() <= vp.height()  # in view without scrolling
    # the reviewer's own choice to show the filters wins over the automatic fold
    rc._toggle_filters()
    w.resize(1270, 720)
    QApplication.processEvents()
    assert not rc.left.isHidden()
    w.close()


def test_enter_in_the_closing_review_saves_only_a_valid_decision(qtbot, tmp_path, monkeypatch) -> None:
    from tests.ui.test_closing_review import _closing
    from tests.ui.test_operations_ui import _select

    w, page, store = _closing(qtbot, tmp_path, monkeypatch)
    ctl = page.ctl
    change = next(c for c in ctl.service.cases_for(ctl.reload_op()) if c.code == "PAYROLL_UNEXPECTED_CHANGE")
    page.show_stage("resolve")
    d = page.resolve.details
    _select(page, change.id)
    assert d.value is not None
    d.value.setText("6600.00")
    qtbot.keyClick(d.value, Qt.Key.Key_Return)  # no reason yet
    QApplication.processEvents()
    assert store.case(change.id).state == CaseState.OPEN
    assert d.reason_msg.isVisible()  # said under the field, as for a click
    d.reason.setText("Approved increase")
    qtbot.keyClick(d.reason, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert store.case(change.id).state == CaseState.PROPOSED
    w.close()


def test_enter_in_the_review_card_saves_only_a_valid_decision(qtbot, tmp_path, monkeypatch) -> None:
    from tests.ui.test_review_card import _review

    w, page, ctl = _review(qtbot, tmp_path, monkeypatch)
    focus = page.review.focus
    case = next(
        c
        for c in ctl.recon.cases_for(ctl.op)
        if c.code == "RECON_AMOUNT_RULE_MISMATCH" and c.employee_key == "000107"
    )
    page.review.show_only([case.id])
    d = focus.details
    d.cards["needs:s3"].radio.setChecked(True)
    QApplication.processEvents()
    before = ctl.store.case(case.id).state
    qtbot.keyClick(d.reason, Qt.Key.Key_Return)  # critical: a reason is required
    QApplication.processEvents()
    assert ctl.store.case(case.id).state == before
    assert d.reason_msg.isVisible()
    d.reason.setText("GOSI wage not updated after the raise")
    qtbot.keyClick(d.reason, Qt.Key.Key_Return)
    QApplication.processEvents()
    after = ctl.store.case(case.id)
    assert after.state == CaseState.CONFIRMED and after.target_role == "s3"
    w.close()


def test_arabic_words_in_the_english_interface_use_an_arabic_face() -> None:
    chain = theme.ui_font_families("en")
    assert chain[0] == theme.ui_font_family("en")
    if "IBM Plex Sans Arabic" in QFontDatabase.families():
        assert "IBM Plex Sans Arabic" in chain[1:]  # not whatever font happens to come first
    assert theme.ui_font_families("ar")[0] == theme.ui_font_family("ar")
