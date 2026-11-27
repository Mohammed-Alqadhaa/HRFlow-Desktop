"""Evidence placement contract (Selvedge design handoff): safe places, compact hover, bottom details panel."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from hrflow.i18n import set_language
from hrflow.ui import motion
from hrflow.ui.probe import CONTROLLER, GAP, Evidence, EvidenceDock, place

pytestmark = pytest.mark.timeout(240)
AREA = QRect(0, 0, 1200, 800)
SIZE = QSize(300, 120)
EV = Evidence(
    "Amount comparison",
    "+500 SAR",
    [("Employee", "000014"), ("Previous", "8,000 SAR"), ("Current", "8,500 SAR"), ("Change", "+6.25%")],
    "Check the original entry.",
)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    motion.set_reduce_motion(True)
    yield
    CONTROLLER.hide()
    motion.set_reduce_motion(False)
    set_language("en")
    app = QApplication.instance()
    if app is not None:
        app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def _box(pos: QPoint) -> QRect:
    return QRect(pos, SIZE)


def test_below_first_then_above_then_the_sides() -> None:
    anchor = QRect(400, 300, 200, 40)
    safe, _ = place(anchor, SIZE, AREA, [], rtl=False)
    assert safe == QPoint(400, anchor.bottom() + GAP)  # below, aligned to the anchor's start
    under = QRect(395, 345, 200, 20)  # a table header just under the anchor
    safe, _ = place(anchor, SIZE, AREA, [under], rtl=False)
    assert safe == QPoint(400, anchor.top() - GAP - SIZE.height())  # above
    over = QRect(395, 270, 200, 20)  # a heading just above it
    safe, _ = place(anchor, SIZE, AREA, [under, over], rtl=False)
    assert safe is not None and _box(safe).right() < anchor.left()  # the leading side
    lead = QRect(50, 300, 340, 40)  # a control on the leading side
    safe, _ = place(anchor, SIZE, AREA, [under, over, lead], rtl=False)
    assert safe is not None and _box(safe).left() > anchor.right()  # the trailing side
    for g in (under, over, lead, anchor):
        assert not _box(safe).intersects(g)


def test_right_to_left_aligns_to_the_anchor_end() -> None:
    anchor = QRect(400, 300, 200, 40)
    safe, _ = place(anchor, SIZE, AREA, [], rtl=True)
    assert safe is not None and _box(safe).right() == anchor.right()


def test_no_safe_place_never_covers_the_anchor() -> None:
    anchor = QRect(400, 300, 200, 40)
    everything = [
        QRect(0, 0, 1200, 290),
        QRect(0, 350, 1200, 450),
        QRect(0, 290, 390, 60),
        QRect(610, 290, 590, 60),
    ]
    safe, fallback = place(anchor, SIZE, AREA, everything, rtl=False)
    assert safe is None
    assert not _box(fallback).intersects(anchor)


def test_hover_is_compact_and_pinning_shows_the_full_record(qtbot) -> None:
    from PySide6.QtWidgets import QWidget

    host = QWidget()
    qtbot.addWidget(host)
    host.resize(900, 700)
    anchor = QWidget(host)
    anchor.setGeometry(40, 40, 120, 30)
    host.show()
    CONTROLLER.show(anchor, None, EV, pin=False)
    pop = CONTROLLER.popover
    assert pop is not None and pop.facts.count() == 2 and not pop.hint.isVisibleTo(pop)
    CONTROLLER.show(anchor, None, EV, pin=True)
    assert pop.facts.count() == 4 and pop.hint.isVisibleTo(pop) and pop.close_btn.isVisibleTo(pop)


def test_pinned_record_with_no_safe_place_docks_at_the_bottom(qtbot, tmp_path) -> None:
    from hrflow.app.history import History
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.main_window import MainWindow
    from hrflow.utils.settings import Settings

    w = MainWindow(
        Settings(motion="reduced").validate(), ProfileStore(tmp_path / "p"), History(tmp_path / "h.json")
    )
    qtbot.addWidget(w)
    w.resize(1280, 760)
    w.show()
    QApplication.processEvents()
    dock = w.findChild(EvidenceDock)
    assert dock is not None and not dock.isVisible()
    # an anchor that fills the work area: no place beside it is free, so the record docks
    anchor = w.content
    CONTROLLER.show(anchor, QRectF(anchor.rect()), EV, pin=True)
    QApplication.processEvents()
    assert CONTROLLER.docked and dock.isVisible()
    assert CONTROLLER.popover is not None and CONTROLLER.popover.isHidden()
    assert dock.height() <= int(w.height() * 0.34) + 1  # the work area keeps two thirds
    host = dock.area.widget()
    need = host.layout().totalHeightForWidth(dock.area.viewport().width())
    assert dock.height() >= min(int(w.height() * 0.34), need)  # tall enough for what it holds
    texts = [lab.text() for lab in dock.body_host.findChildren(type(dock.title))]
    assert "+500 SAR" in texts and any("8,500 SAR" in t for t in texts)  # the full record
    # Escape closes it and gives the focus back to the anchor
    target = QApplication.focusWidget() or anchor  # a real key press goes to the focused widget
    qtbot.keyClick(target, Qt.Key.Key_Escape)
    QApplication.processEvents()
    assert not dock.isVisible() and not CONTROLLER.docked and anchor.hasFocus()
    # a hover summary never docks: it takes the least-covering place instead
    CONTROLLER.show(anchor, QRectF(anchor.rect()), EV, pin=False)
    QApplication.processEvents()
    assert not dock.isVisible() and CONTROLLER.popover is not None and CONTROLLER.popover.isVisible()
    w.close()
