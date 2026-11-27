"""Contextual evidence popovers (the prototype's ``#selEvidence``).

Hovering a meaningful element (a thread, a value, a table row, a closing step) shows a compact
popover: the lead value and the first two facts. Clicking or Enter pins the full record (all facts,
the labelled suggestion, the action); Escape or a click elsewhere closes it and gives the focus back.

Placement follows the design handoff's evidence contract: below, above, leading and trailing are tried
with a 10 px gutter, and a place is refused if it would cover the anchor or anything protected (tables,
values, headings, warnings, navigation, controls, charts). When no place is safe, a pinned record goes
to the bottom details panel the window owns (at most 34 % of its height, scrolling inside), so the work
area above shrinks instead of being covered. A hover summary never moves the layout: with no safe place
it takes the place that covers the least, never the anchor.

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
    QSize,
    Qt,
    QTimer,
)
from PySide6.QtGui import QFont, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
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
        if not pinned:  # hover: the lead value and the first two facts only
            ev = Evidence(ev.title, ev.lead, ev.facts[:2], "", None, ev.lead_tone)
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


PROTECTED_ROLES = {"h1", "record", "stat", "serif", "deskh2", "section", "subtitle"}
PROTECTED_PROPS = ("protect", "focus_value_text", "plate_value", "decision_value", "focus_decision_box")
GAP = 10


def protected_rects(host: QWidget, skip: tuple[QWidget, ...]) -> list[QRect]:
    """What a popover must not cover, in ``host`` coordinates (the handoff's protected list)."""
    out: list[QRect] = []
    from hrflow.ui.weave import Weave

    for w in host.findChildren(QWidget):
        if any(w is s or s.isAncestorOf(w) for s in skip if s is not None):
            continue
        hit = isinstance(
            w, QAbstractItemView | QAbstractButton | QLineEdit | QComboBox | QAbstractSpinBox | Weave
        )
        if not hit and isinstance(w, QLabel):
            hit = w.property("role") in PROTECTED_ROLES
        if not hit:
            hit = any(bool(w.property(k)) for k in PROTECTED_PROPS)
        if not hit or not w.isVisible():
            continue
        vr = w.visibleRegion().boundingRect()
        if vr.isEmpty():
            continue
        out.append(QRect(w.mapTo(host, vr.topLeft()), vr.size()))
    return out


def place(
    anchor: QRect, size: QSize, area: QRect, guarded: list[QRect], rtl: bool
) -> tuple[QPoint | None, QPoint]:
    """(a safe position or None, the least-covering fallback): below, above, leading, trailing."""
    w, h = size.width(), size.height()
    x = anchor.right() - w + 1 if rtl else anchor.left()  # QRect.right() is inclusive
    lead_x = anchor.right() + GAP if rtl else anchor.left() - GAP - w
    trail_x = anchor.left() - GAP - w if rtl else anchor.right() + GAP
    cands = [
        QPoint(x, anchor.bottom() + GAP),
        QPoint(x, anchor.top() - GAP - h),
        QPoint(lead_x, anchor.top()),
        QPoint(trail_x, anchor.top()),
    ]
    best: tuple[int, QPoint] | None = None
    for c in cands:
        left = max(area.left() + GAP, min(area.right() - w - GAP, c.x()))
        r = QRect(left, c.y(), w, h)
        if r.top() < area.top() + GAP or r.bottom() > area.bottom() - GAP:
            continue
        if r.adjusted(-3, -3, 3, 3).intersects(anchor):
            continue
        cover = sum(
            (r.adjusted(-3, -3, 3, 3) & g).width() * (r.adjusted(-3, -3, 3, 3) & g).height() for g in guarded
        )
        if cover == 0:
            return QPoint(left, c.y()), QPoint(left, c.y())
        if best is None or cover < best[0]:
            best = (cover, QPoint(left, c.y()))
    if best is not None:
        return None, best[1]
    y = max(area.top() + GAP, min(area.bottom() - h - GAP, anchor.bottom() + GAP))
    return None, QPoint(max(area.left() + GAP, min(area.right() - w - GAP, x)), y)


class EvidenceDock(QFrame):
    """The bottom details panel: a pinned record with no safe place near its anchor (handoff dock)."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("EvidenceDock")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.area)
        host = QWidget()
        self.area.setWidget(host)
        lay = QVBoxLayout(host)
        lay.setContentsMargins(24, 10, 16, 12)
        lay.setSpacing(4)
        top = QHBoxLayout()
        self.title = QLabel()
        self.title.setProperty("role", "small")
        top.addWidget(self.title, 1)
        self.close_btn = QPushButton("×")
        self.close_btn.setProperty("variant", "quiet")
        self.close_btn.setFixedWidth(28)
        self.close_btn.setAccessibleName(tr("probe.close"))
        top.addWidget(self.close_btn)
        lay.addLayout(top)
        from hrflow.ui.components import FlowLayout

        self.body_host = QWidget()
        self.body = FlowLayout(self.body_host, spacing=24)
        lay.addWidget(self.body_host)
        self.action = QPushButton()
        self.action.setProperty("variant", "link")
        lay.addWidget(self.action, 0, Qt.AlignmentFlag.AlignLeading)
        self._action_fn: Callable[[], None] | None = None
        self.action.clicked.connect(self._run)
        self.hide()

    def fill(self, ev: Evidence) -> None:
        t = theme.TOKENS[theme.current()]
        self.setStyleSheet(
            f"QFrame#EvidenceDock {{ background: {t['surface']}; border: none; border-top: 2px solid {t['key']}; }}"
        )
        self.title.setText(ev.title)
        while self.body.count():
            item = self.body.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        def add(text: str, role: str | None = None, font: QFont | None = None, tone: str = "") -> None:
            lab = QLabel(text)
            lab.setParent(self.body_host)
            if role:
                lab.setProperty("role", role)
            if font is not None:
                lab.setFont(font)
            if tone:
                lab.setStyleSheet(f"color: {theme.color(tone)};")
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.body.addWidget(lab)
            lab.show()

        add(ev.lead, font=theme.ui_font(16 * 1.23, QFont.Weight.DemiBold), tone=ev.lead_tone)
        for k, v in ev.facts:
            add(f"{k}  <b>{v}</b>" if v else k, "caption")
        if ev.suggestion:
            add(f"{tr('probe.suggestion')}: {ev.suggestion}", "caption")
        self._action_fn = ev.action[1] if ev.action else None
        self.action.setVisible(ev.action is not None)
        if ev.action:
            self.action.setText(ev.action[0])
        self.setAccessibleName(ev.title)
        self.setAccessibleDescription(ev.lead)
        win = self.window()
        cap = max(90, int(win.height() * 0.34)) if win is not None else 300
        # a scroll area does not report its content's height: size the panel to what it holds, up to
        # a third of the window, and let it scroll inside beyond that
        host = self.area.widget()
        width = max(200, (win.width() if win is not None else 900) - 40)
        lay = host.layout() if host is not None else None
        need = lay.totalHeightForWidth(width) if lay is not None and lay.hasHeightForWidth() else 0
        need = max(need, host.sizeHint().height() if host is not None else 0)
        self.setFixedHeight(min(cap, need + 6))

    def _run(self) -> None:
        fn = self._action_fn
        CONTROLLER.dismiss()
        if fn:
            fn()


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
        self.docked = False
        self._ev: Evidence | None = None

    def dock(self) -> EvidenceDock | None:
        anchor = self.anchor
        try:
            host = anchor.window() if anchor is not None else None
        except RuntimeError:
            return None
        found = host.findChild(EvidenceDock) if host is not None else None
        return found if isinstance(found, EvidenceDock) else None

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
        if anchor is not self.anchor:
            self._undock()
        self.anchor = anchor
        self.anchor_rect = rect if rect is not None else QRectF(anchor.rect())
        self.pinned = pin or (self.pinned and anchor is self.anchor)
        self._ev = ev
        pop.fill(ev, self.pinned)
        pop.show()
        pop.raise_()
        self.position()
        if fresh and not self.docked:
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
        pop.adjustSize()
        dock = self.dock()
        area = host.rect()
        if self.docked and dock is not None and dock.isVisible():
            area = QRect(0, 0, host.width(), dock.mapTo(host, QPoint(0, 0)).y())
        guarded = protected_rects(host, (pop, dock) if dock is not None else (pop,))
        safe, fallback = place(a, pop.size(), area, guarded, is_rtl())
        if safe is not None:
            self._undock()
            pop.move(safe)
            return
        if self.pinned and dock is not None and self._ev is not None:
            # no safe place: the full record goes to the bottom details panel; the work area shrinks
            pop.hide()
            dock.fill(self._ev)
            if not dock.isVisible():
                dock.show()
            self.docked = True
            QTimer.singleShot(0, self._keep_anchor_visible)
            return
        pop.move(fallback)

    def _undock(self) -> None:
        if self.docked:
            self.docked = False
            dock = self.dock()
            if dock is not None:
                dock.hide()

    def _keep_anchor_visible(self) -> None:
        """The dock took the bottom of the window: scroll the anchor back into view if it is covered."""
        a = self.anchor
        if a is None:
            return
        try:
            w = a.parentWidget()
            while w is not None and not isinstance(w, QScrollArea):
                w = w.parentWidget()
            if isinstance(w, QScrollArea):
                w.ensureWidgetVisible(a, 0, 24)
        except RuntimeError:
            return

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
        self._undock()
        self.anchor = None
        self._ev = None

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
        dock = self.dock() if self.docked else None
        if pop is None or (pop.isHidden() and dock is None):
            return False
        et = e.type()
        if obj is pop:
            if et == QEvent.Type.Enter:
                self._timer.stop()
            elif et == QEvent.Type.Leave:
                self.schedule_hide()
            return False
        if et == QEvent.Type.ShortcutOverride and isinstance(e, QKeyEvent) and e.key() == Qt.Key.Key_Escape:
            # the window has Escape shortcuts of its own: open evidence claims the key first, so Escape
            # closes the record (and only the record) instead of being taken as a shortcut
            e.accept()
            return True
        if et == QEvent.Type.KeyPress and isinstance(e, QKeyEvent) and e.key() == Qt.Key.Key_Escape:
            self.dismiss()
            return True
        inside_dock = (
            dock is not None and isinstance(obj, QWidget) and (obj is dock or dock.isAncestorOf(obj))
        )
        outside = isinstance(obj, QWidget) and not (
            pop.isAncestorOf(obj) or obj is pop or obj is self.anchor or inside_dock
        )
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
