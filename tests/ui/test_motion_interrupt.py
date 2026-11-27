"""Motion that is interrupted never leaves a stale result behind (motion on, the default).

A glide that brings the reason into view must not keep scrolling the next case away from its name
and values; a page shown again during its entrance must land where its layout puts it; a reset
progress bar must not be pushed back up by the tween of the previous value.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressBar, QVBoxLayout, QWidget

from hrflow.i18n import set_language
from hrflow.ui import motion

pytestmark = pytest.mark.timeout(240)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    motion.set_reduce_motion(True)  # the review is built without motion, then motion is switched on
    yield
    motion.set_reduce_motion(False)
    set_language("en")


def test_a_glide_to_the_reason_does_not_scroll_the_next_case(qtbot, tmp_path, monkeypatch) -> None:
    from tests.ui.test_review_card import _review

    w, page, ctl = _review(qtbot, tmp_path, monkeypatch)
    w.resize(1100, 560)  # small enough that the case scrolls (the decision box sits beside the values)
    focus = page.review.focus
    d = focus.details
    case = next(c for c in ctl.recon.cases_for(ctl.op) if c.outstanding)
    page.review.show_only([case.id])
    QApplication.processEvents()
    bar = d.verticalScrollBar()
    assert bar.maximum() > 100, "the case must be taller than the window for this test"
    motion.set_reduce_motion(False)
    motion.scroll_to(d, bar.maximum())  # choosing an answer glides down to its reason
    qtbot.wait(30)  # the reviewer skips while the glide is still moving
    focus.skip()
    qtbot.wait(motion.SLOW + 200)
    assert d.case is not None and d.case.id != case.id
    assert bar.value() == 0  # the next case starts at its name and values
    w.close()


def test_a_page_shown_again_during_its_entrance_lands_in_place(qtbot) -> None:
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.resize(400, 300)
    lay = QVBoxLayout(parent)
    child = QWidget()
    lay.addWidget(child)
    parent.show()
    QApplication.processEvents()
    home = QPoint(child.pos())
    motion.set_reduce_motion(False)
    motion.slide_fade_in(child, 0, 6, motion.SLOW)
    qtbot.wait(40)
    assert child.pos() != home  # still rising
    motion.slide_fade_in(child, 0, 6, motion.SLOW)  # shown again (a quick page switch)
    group = child._hrflow_enter
    rise = next(
        group.animationAt(i)
        for i in range(group.animationCount())
        if group.animationAt(i).propertyName() == b"pos"
    )
    assert rise.endValue() == home  # it rises to where the layout puts it, not to the interrupted offset
    motion.set_reduce_motion(True)
    motion.slide_fade_in(child, 0, 6, motion.SLOW)  # motion switched off meanwhile: it lands at once
    QApplication.processEvents()
    assert child.pos() == home and child.graphicsEffect() is None
    qtbot.wait(motion.SLOW + 100)
    assert child.pos() == home


def test_a_reset_progress_bar_stays_reset(qtbot) -> None:
    bar = QProgressBar()
    qtbot.addWidget(bar)
    bar.setRange(0, 100)
    motion.set_reduce_motion(False)
    motion.progress_to(bar, 90, motion.NORMAL)
    qtbot.wait(20)
    motion.progress_to(bar, 0)  # a new run starts at 0
    qtbot.wait(motion.NORMAL + 100)
    assert bar.value() == 0


def test_the_sidebar_marker_stays_on_its_item_when_the_menu_folds_mid_glide(qtbot, tmp_path) -> None:
    from hrflow.app.history import History
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.main_window import MainWindow
    from hrflow.utils.settings import Settings

    w = MainWindow(Settings(reduce_motion=False), ProfileStore(tmp_path / "p"), History(tmp_path / "h.json"))
    qtbot.addWidget(w)
    w.resize(1440, 900)
    w.show()
    qtbot.waitUntil(lambda: w.sidebar.indicator.isVisible(), timeout=3000)
    assert not motion.reduced()
    w.navigate("payroll")  # the thread glides to Tools
    qtbot.wait(30)
    w.sidebar.set_collapsed(True, animate=False)  # the menu folds while it is still gliding
    qtbot.wait(600)
    b, t = w.sidebar.buttons["tools"].geometry(), w.sidebar.indicator.geometry()
    assert abs(b.center().y() - t.center().y()) <= 2
