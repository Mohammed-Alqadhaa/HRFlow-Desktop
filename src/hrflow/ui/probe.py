"""Contextual evidence popovers (the prototype's ``#selEvidence``).

Hovering a meaningful element (a thread, a value, a table row, a closing step) shows a compact
popover; clicking or Enter pins it, Escape or a click elsewhere closes it. It sits below its anchor,
flips above when there is no room, and never leaves the window.

What it says is an ``Evidence`` built by the screen from real results: facts are facts (labelled
values from the engine), and a suggested next step is shown apart and labelled as a suggestion. No
popover invents a reason, an approval or an employee detail.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    QTimer,
)
from PySide6.QtGui import QFont, QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hrflow.i18n import is_rtl, tr
from hrflow.ui import motion, theme


@dataclass
class Evidence:
    title: str
    lead: str
    facts: list[tuple[str, str]] = field(default_factory=list)
    suggestion: str = ""
    action: tuple[str, Callable[[], None]] | None = None
    lead_tone: str = ""


class EvidencePopover(QFrame):
    def __init__(self, host: QWidget) -> None:
        super().__init__(host)
        self.setObjectName("Evidence")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMaximumWidth(330)
        self.setMinimumWidth(200)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 12)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(12)
        self.title = QLabel()
        self.title.setProperty("role", "small")
        self.title.setWordWrap(True)
        top.addWidget(self.title, 1)
        self.close_btn = QPushButton("×")
        self.close_btn.setProperty("variant", "quiet")
        self.close_btn.setFixedWidth(28)
        self.close_btn.setAccessibleName(tr("probe.close"))
        self.close_btn.setToolTip(tr("probe.close"))
        top.addWidget(self.close_btn)
        lay.addLayout(top)
        self.lead = QLabel()
        self.lead.setWordWrap(True)
        self.lead.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.lead)
        self.facts = QVBoxLayout()
        self.facts.setSpacing(0)
        lay.addLayout(self.facts)
        self.hint_head = QLabel(tr("probe.suggestion"))
        self.hint_head.setProperty("role", "small")
        lay.addWidget(self.hint_head)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setProperty("role", "caption")
        lay.addWidget(self.hint)
        self.action = QPushButton()
        self.action.setProperty("variant", "link")
        lay.addWidget(self.action, 0, Qt.AlignmentFlag.AlignLeading)
        self._action_fn: Callable[[], None] | None = None
        self.action.clicked.connect(self._run_action)
        self.effect = QGraphicsOpacityEffect(self)
        self.effect.setOpacity(1.0)
        self.setGraphicsEffect(self.effect)
        self._anim: QPropertyAnimation | None = None
        self.hide()

    def restyle(self) -> None:
        t = theme.TOKENS[theme.current()]
        lead = "right" if is_rtl() else "left"
        self.setStyleSheet(
            f"QFrame#Evidence {{ background: {t['surface']}; border: 1px solid {t['line']};"
            f" border-{lead}: 3px solid {t['key']}; border-radius: 4px; }}"
        )

    def fill(self, ev: Evidence, pinned: bool) -> None:
        self.restyle()
        self.title.setText(ev.title)
        self.close_btn.setVisible(pinned)
        self.lead.setText(ev.lead)
        f = theme.ui_font(16 * 1.23, QFont.Weight.DemiBold)
        self.lead.setFont(f)
        if ev.lead_tone:
            self.lead.setStyleSheet(f"color: {theme.color(ev.lead_tone)};")
        else:
            self.lead.setStyleSheet("")
        while self.facts.count():
            item = self.facts.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()
        t = theme.TOKENS[theme.current()]
        for label, value in ev.facts:
            row = QFrame()
            row.setStyleSheet(f"QFrame {{ border: none; border-top: 1px solid {t['line']}; }}")
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 4, 0, 4)
            h.setSpacing(16)
            dt = QLabel(label)
            dt.setProperty("role", "caption")
            dt.setStyleSheet(f"color: {t['muted']}; border: none;")
            dd = QLabel(value)
            dd.setAlignment(Qt.AlignmentFlag.AlignTrailing | Qt.AlignmentFlag.AlignVCenter)
            dd.setStyleSheet("border: none;")
            dd.setWordWrap(True)
            h.addWidget(dt, 1)
            h.addWidget(dd, 1)
            self.facts.addWidget(row)
        self.hint_head.setVisible(bool(ev.suggestion))
        self.hint.setVisible(bool(ev.suggestion))
        self.hint.setText(ev.suggestion)
        self._action_fn = ev.action[1] if ev.action else None
        self.action.setVisible(ev.action is not None)
        if ev.action:
            self.action.setText(ev.action[0])
        self.setRole(pinned)
        self.adjustSize()

    def setRole(self, pinned: bool) -> None:
        self.setAccessibleName(self.title.text())
        self.setAccessibleDescription(self.lead.text())

    def _run_action(self) -> None:
        fn = self._action_fn
        CONTROLLER.dismiss()
        if fn:
            fn()

    def enter(self) -> None:
        if motion.mode() != "full":
            self.effect.setOpacity(1.0)
            return
        self.effect.setOpacity(0.3)
        a = QPropertyAnimation(self.effect, b"opacity", self)
        a.setDuration(140)
        a.setStartValue(0.3)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.Type.OutCubic)
        a.start()
        self._anim = a


class ProbeController(QObject):
    """One popover per window; anchors are widgets plus a rectangle inside them."""

    def __init__(self) -> None:
        super().__init__()
        self.popover: EvidencePopover | None = None
        self.anchor: QWidget | None = None
        self.anchor_rect = QRectF()
        self.pinned = False
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(170)
        self._timer.timeout.connect(self.hide)
        self._app_filter = False

    def _live(self) -> EvidencePopover | None:
        """The popover, or None when its window was closed and Qt deleted it underneath us."""
        pop = self.popover
        if pop is None:
            return None
        try:
            pop.objectName()
        except RuntimeError:
            self.popover = None
            self._drop_filter()
            return None
        return pop

    def _alive(self) -> bool:
        return self._live() is not None

    def _drop_filter(self) -> None:
        if self._app_filter:
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self)
            self._app_filter = False

    def _ensure(self, anchor: QWidget) -> EvidencePopover:
        host = anchor.window()
        pop = self._live()
        if pop is not None and pop.parent() is host:
            return pop
        if pop is not None:
            pop.deleteLater()
        pop = EvidencePopover(host)
        pop.close_btn.clicked.connect(self.dismiss)
        pop.installEventFilter(self)
        self.popover = pop
        return pop

    def show(self, anchor: QWidget, rect: QRectF | None, ev: Evidence, pin: bool = False) -> None:
        if self.pinned and not pin and anchor is not self.anchor:
            return
        self._timer.stop()
        pop = self._ensure(anchor)
        fresh = pop.isHidden() or anchor is not self.anchor
        self.anchor = anchor
        self.anchor_rect = rect if rect is not None else QRectF(anchor.rect())
        self.pinned = pin or (self.pinned and anchor is self.anchor)
        pop.fill(ev, self.pinned)
        pop.show()
        pop.raise_()
        self.position()
        if fresh:
            pop.enter()
        # only while pinned: an application-wide filter slows every event, so it is never permanent
        if self.pinned and not self._app_filter:
            app = QApplication.instance()
            if app is not None:
                app.installEventFilter(self)
                self._app_filter = True

    def position(self) -> None:
        pop, anchor = self._live(), self.anchor
        if pop is None or anchor is None:
            return
        host = pop.parentWidget()
        if host is None:
            return
        try:
            r = self.anchor_rect.toAlignedRect()
            a = QRect(anchor.mapTo(host, r.topLeft()), r.size())
        except RuntimeError:
            self.hide()
            return
        gap = 9
        pop.adjustSize()
        w, h = pop.width(), pop.height()
        x = a.right() - w if is_rtl() else a.left()
        y = a.bottom() + gap
        if y + h > host.height() - gap:
            y = a.top() - h - gap
        x = max(gap, min(host.width() - w - gap, x))
        y = max(gap, min(host.height() - h - gap, y))
        pop.move(QPoint(int(x), int(y)))

    def schedule_hide(self) -> None:
        if not self.pinned:
            self._timer.start()

    def hide(self) -> None:
        self._timer.stop()
        self.pinned = False
        self._drop_filter()
        pop = self._live()
        if pop is not None:
            pop.hide()
        self.anchor = None

    def dismiss(self) -> None:
        anchor = self.anchor
        self.hide()
        if anchor is not None:
            unpin = getattr(anchor, "unpin", None)
            if callable(unpin):
                unpin()
            with contextlib.suppress(RuntimeError):
                anchor.setFocus(Qt.FocusReason.OtherFocusReason)

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        pop = self._live()
        if pop is None or pop.isHidden():
            return False
        et = e.type()
        if obj is pop:
            if et == QEvent.Type.Enter:
                self._timer.stop()
            elif et == QEvent.Type.Leave:
                self.schedule_hide()
            return False
        if et == QEvent.Type.KeyPress and isinstance(e, QKeyEvent) and e.key() == Qt.Key.Key_Escape:
            self.dismiss()
            return True
        outside = isinstance(obj, QWidget) and not (pop.isAncestorOf(obj) or obj is pop or obj is self.anchor)
        if et == QEvent.Type.MouseButtonPress and self.pinned and outside:
            self.dismiss()
        if et in (QEvent.Type.Resize, QEvent.Type.Move) and obj is pop.parentWidget():
            self.position()
        return False


CONTROLLER = ProbeController()


class _WidgetProbe(QObject):
    """Makes an ordinary widget (a row, a value, a step) show evidence on hover, focus and click."""

    def __init__(self, widget: QWidget, provider: Callable[[], Evidence | None]) -> None:
        super().__init__(widget)
        self.widget = widget
        self.provider = provider
        widget.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if widget.focusPolicy() == Qt.FocusPolicy.NoFocus:
            widget.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        widget.setCursor(Qt.CursorShape.PointingHandCursor)
        widget.installEventFilter(self)

    def _show(self, pin: bool) -> None:
        ev = self.provider()
        if ev is not None:
            CONTROLLER.show(self.widget, None, ev, pin)

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        et = e.type()
        if et == QEvent.Type.Enter:
            self._show(False)
        elif et == QEvent.Type.Leave:
            if CONTROLLER.anchor is self.widget:
                CONTROLLER.schedule_hide()
        elif et == QEvent.Type.FocusIn:
            self._show(False)
        elif et == QEvent.Type.FocusOut:
            if CONTROLLER.anchor is self.widget and not CONTROLLER.pinned:
                CONTROLLER.schedule_hide()
        elif et == QEvent.Type.MouseButtonRelease:
            self._show(True)
        elif et == QEvent.Type.KeyPress and isinstance(e, QKeyEvent):
            if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._show(True)
                return True
            if e.key() == Qt.Key.Key_Escape and CONTROLLER.anchor is self.widget:
                CONTROLLER.dismiss()
                return True
        return False


def attach(widget: QWidget, provider: Callable[[], Evidence | None]) -> None:
    """Give ``widget`` an evidence popover built by ``provider`` when it is needed."""
    _WidgetProbe(widget, provider)


def wire_weave(weave, provider: Callable[[object], Evidence | None]) -> None:
    """Connect a ``Weave``'s hover targets to the popover."""

    def hovered(pr, rect) -> None:
        ev = provider(pr)
        if ev is not None:
            CONTROLLER.show(weave, rect, ev, False)

    def pinned(pr, rect) -> None:
        ev = provider(pr)
        if ev is not None:
            CONTROLLER.show(weave, rect, ev, True)

    def left() -> None:
        if CONTROLLER.anchor is weave:
            CONTROLLER.schedule_hide()

    weave.probe_hovered.connect(hovered)
    weave.probe_pinned.connect(pinned)
    weave.probe_left.connect(left)
