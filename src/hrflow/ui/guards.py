"""Input controls that never change a value by accident, and show where the keyboard is.

Review finding D-01: the mouse wheel over a drop-down list, a spin box or a date field changed its value
while the user only meant to scroll the page; that silently rewrote a column mapping. These controls
react to the wheel only while they have keyboard focus (after a click or Tab); otherwise the page scrolls.

Review finding CODE-48: keyboard focus was invisible on buttons and check boxes. These controls carry a
``kbfocus`` property while they have focus from the keyboard (Tab), which the style sheet draws as a ring;
a mouse click shows no ring.

They are subclasses, so the cost is only on the wheel and focus events of these controls.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QFocusEvent, QWheelEvent
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QWidget,
)

from hrflow.ui.theme import set_props

KEYBOARD_REASONS = (
    Qt.FocusReason.TabFocusReason,
    Qt.FocusReason.BacktabFocusReason,
    Qt.FocusReason.ShortcutFocusReason,
)


# ---------------------------------------------------------------------------- wheel
def _scroll_area_of(w: QWidget) -> QAbstractScrollArea | None:
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QAbstractScrollArea) and p.viewport().isAncestorOf(w):
            return p
        p = p.parentWidget()
    return None


def guarded_has_focus(w: QWidget) -> bool:
    if w.hasFocus():
        return True
    if isinstance(w, QComboBox) and w.view().isVisible():
        return True  # the open list scrolls normally
    focus = QApplication.focusWidget()
    return focus is not None and w.isAncestorOf(focus)


def pass_wheel_on(w: QWidget, event: QWheelEvent) -> None:
    """Give a wheel event to the page that holds ``w`` (so the page scrolls instead of ``w``)."""
    area = _scroll_area_of(w)
    if area is None:
        event.ignore()  # Qt offers an ignored wheel event to the parent widgets
        return
    vp = area.viewport()
    fwd = QWheelEvent(
        QPointF(vp.mapFromGlobal(event.globalPosition().toPoint())),
        event.globalPosition(),
        event.pixelDelta(),
        event.angleDelta(),
        event.buttons(),
        event.modifiers(),
        event.phase(),
        event.inverted(),
        event.source(),
    )
    QApplication.sendEvent(vp, fwd)
    event.accept()


class _WheelSafe:
    def _init_safe(self: Any) -> None:
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # the wheel does not take focus either

    def wheelEvent(self: Any, event: QWheelEvent) -> None:
        if guarded_has_focus(self):
            super().wheelEvent(event)  # type: ignore[misc]
        else:
            pass_wheel_on(self, event)


class SafeComboBox(_WheelSafe, QComboBox):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._init_safe()

    def showPopup(self) -> None:
        # the open list is as wide as its longest entry: entries are never cut in the middle
        # ("Labour platform…, work permits)" in the source types, hands-on test)
        fm = self.view().fontMetrics()
        widest = max((fm.horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=0)
        self.view().setMinimumWidth(min(widest + 56, 640))
        super().showPopup()


class SafeSpinBox(_WheelSafe, QSpinBox):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._init_safe()
        # the style sheet's padding never reaches a spin box's own text field: the number sat
        # against the left border (Settings, tool options); the field gets the same inset itself
        self.lineEdit().setTextMargins(10, 0, 4, 0)


class SafeDateEdit(_WheelSafe, QDateEdit):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._init_safe()


# ---------------------------------------------------------------------------- focus ring
class _Ringed:
    def focusInEvent(self: Any, event: QFocusEvent) -> None:
        keyboard = event.reason() in KEYBOARD_REASONS
        if keyboard != bool(self.property("kbfocus")):
            set_props(self, kbfocus=keyboard)
        super().focusInEvent(event)  # type: ignore[misc]

    def focusOutEvent(self: Any, event: QFocusEvent) -> None:
        if self.property("kbfocus"):
            set_props(self, kbfocus=False)
        super().focusOutEvent(event)  # type: ignore[misc]


class RingButton(_Ringed, QPushButton):
    pass


class RingCheckBox(_Ringed, QCheckBox):
    pass


class RingRadio(_Ringed, QRadioButton):
    pass
