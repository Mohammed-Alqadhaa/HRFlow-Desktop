"""Reusable UI components shared by every screen."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from hrflow.i18n import is_rtl, tr
from hrflow.ui import icons, motion, theme
from hrflow.ui.theme import set_props
from hrflow.utils.text import rtl_paragraph


def label(text: str = "", role: str | None = None, tone: str | None = None, wrap: bool = False) -> QLabel:
    if text and is_rtl():
        text = rtl_paragraph(text)
    lab = QLabel(text)
    if role:
        lab.setProperty("role", role)
    if tone:
        lab.setProperty("tone", tone)
    lab.setWordWrap(wrap)
    return lab


class ElideLabel(QLabel):
    """Single-line label that shrinks with an ellipsis (full text in its tooltip).

    Used for file names, paths and long captions so they never force a minimum width.
    """

    def __init__(
        self,
        text: str = "",
        role: str | None = None,
        tone: str | None = None,
        mode: Qt.TextElideMode = Qt.TextElideMode.ElideRight,
    ) -> None:
        super().__init__(text)
        if role:
            self.setProperty("role", role)
        if tone:
            self.setProperty("tone", tone)
        self.mode = mode
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(24)

    def minimumSizeHint(self) -> QSize:
        return QSize(24, super().minimumSizeHint().height())

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        fm = self.fontMetrics()
        cr = self.contentsRect()
        text = fm.elidedText(self.text(), self.mode, cr.width())
        self.setToolTip(
            self.text() if text != self.text() else self.toolTip() if self.property("tip_fixed") else ""
        )
        align = self.alignment()
        self.style().drawItemText(
            p, cr, int(align), self.palette(), self.isEnabled(), text, self.foregroundRole()
        )
        p.end()


def elide(text: str, role: str | None = "caption", tone: str | None = None) -> ElideLabel:
    return ElideLabel(text, role, tone)


def button(
    text: str = "",
    variant: str | None = None,
    icon_name: str | None = None,
    tooltip: str = "",
    on_click: Callable[[], None] | None = None,
    icon_tone: str | None = None,
) -> QPushButton:
    b = QPushButton(text.replace("&", "&&"))
    if variant:
        b.setProperty("variant", variant)
    if icon_name:
        tone = icon_tone or ("accent_text" if variant == "primary" else "text")
        b.setIcon(icons.icon(icon_name, tone, 16))
        b.setIconSize(QSize(16, 16))
    if tooltip:
        b.setToolTip(tooltip)
    if on_click:
        b.clicked.connect(lambda _c=False: on_click())
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def icon_button(
    name: str, tooltip: str, on_click: Callable[[], None] | None = None, size: int = 32
) -> QPushButton:
    b = button("", "subtle", name, tooltip, on_click)
    b.setFixedSize(size, size)
    b.setAccessibleName(tooltip)
    b.setStyleSheet("padding: 0;")
    return b


def icon_label(name: str, tone: str = "text2", size: int = 18) -> QLabel:
    lab = QLabel()
    lab.setPixmap(icons.pixmap(name, tone, size))
    lab.setFixedSize(size, size)
    return lab


def divider() -> QFrame:
    d = QFrame()
    d.setProperty("surface", "divider")
    d.setFixedHeight(1)
    return d


def hbox(
    *widgets: QWidget | None,
    spacing: int = 8,
    margins: tuple[int, int, int, int] = (0, 0, 0, 0),
    stretch_at: int | None = None,
) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for i, w in enumerate(widgets):
        if stretch_at == i:
            lay.addStretch(1)
        if w is not None:
            lay.addWidget(w)
    if stretch_at is not None and stretch_at >= len(widgets):
        lay.addStretch(1)
    return lay


def section_head(
    title: str, scope: str = "", icon_name: str | None = None, tone: str = "accent"
) -> QHBoxLayout:
    """Card heading: tinted icon chip, title and an optional one-line scope."""
    from hrflow.ui.paint import IconChip

    row = QHBoxLayout()
    row.setSpacing(10)
    if icon_name:
        row.addWidget(IconChip(icon_name, tone, 28, 15))
    col = QVBoxLayout()
    col.setSpacing(0)
    col.addWidget(label(title, "subtitle"))
    if scope:
        col.addWidget(label(scope, "caption"))
    row.addLayout(col, 1)
    return row


class Card(QFrame):
    clicked = Signal()

    def __init__(self, clickable: bool = False, padding: int = 16, spacing: int = 10) -> None:
        super().__init__()
        self.setProperty("surface", "card")
        if clickable:
            self.setProperty("clickable", True)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(padding, padding, padding, padding)
        self.lay.setSpacing(spacing)
        self._clickable = clickable

    def mouseReleaseEvent(self, e) -> None:
        if (
            self._clickable
            and e.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(e.position().toPoint())
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class SectionHeader(QWidget):
    def __init__(
        self,
        title: str,
        action: str = "",
        on_action: Callable[[], None] | None = None,
        icon_name: str | None = None,
    ) -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        if icon_name:
            lay.addWidget(icon_label(icon_name, "text2", 18))
        self.title = label(title, "subtitle")
        lay.addWidget(self.title)
        lay.addStretch(1)
        self.action: QPushButton | None = None
        if action:
            self.action = button(action, "link", on_click=on_action)
            lay.addWidget(self.action)


class InfoTip(QLabel):
    """Small info icon; the explanation is available on hover instead of as a paragraph."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.setPixmap(icons.pixmap("info", "text3", 15))
        self.setToolTip(text)
        self.setAccessibleDescription(text)
        self.setFixedSize(16, 16)
        self.setCursor(Qt.CursorShape.WhatsThisCursor)


class Badge(QLabel):
    def __init__(self, text: str, tone: str = "info") -> None:
        super().__init__(text)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        fg = theme.color(tone if tone in theme.TOKENS["dark"] else "info")
        bg = (
            theme.color(f"{tone}_tint")
            if f"{tone}_tint" in theme.TOKENS["dark"]
            else theme.color("info_tint")
        )
        self.setStyleSheet(
            f"background: {bg}; color: {fg}; border-radius: 9px; padding: 1px 8px; font-size: 9pt; font-weight: 600;"
        )


class Banner(QFrame):
    """Inline message that stays visible (important warnings are never hidden in tooltips)."""

    closed = Signal()

    def __init__(
        self,
        tone: str = "info",
        text: str = "",
        action: str = "",
        on_action: Callable[[], None] | None = None,
        closable: bool = False,
    ) -> None:
        super().__init__()
        self.setProperty("surface", "banner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 10, 9)
        lay.setSpacing(10)
        self.icon = QLabel()
        self.icon.setFixedSize(18, 18)
        lay.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        self.text = label(text, wrap=True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.text, 1)
        self.action = button(action, "link", on_click=on_action) if action else None
        if self.action:
            lay.addWidget(self.action, 0, Qt.AlignmentFlag.AlignTop)
        if closable:
            close = icon_button("close", tr("common.close"), self._close, 24)
            lay.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        icon_name = {"error": "error", "review": "review", "success": "success"}.get(tone, "info")
        tone_color = {"info": "accent_fg"}.get(tone, tone)
        self.icon.setPixmap(icons.pixmap(icon_name, tone_color, 18))
        set_props(self, tone=tone)

    def set_text(self, text: str) -> None:
        self.text.setText(text)

    def _close(self) -> None:
        self.hide()
        self.closed.emit()


class EmptyState(QWidget):
    def __init__(
        self,
        icon_name: str,
        title: str,
        caption: str = "",
        action: str = "",
        on_action: Callable[[], None] | None = None,
        compact: bool = False,
    ) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 24 if not compact else 12, 16, 24 if not compact else 12)
        lay.setSpacing(8)
        lay.addStretch(1)
        from hrflow.ui.paint import EmptyArt

        self.art = EmptyArt(icon_name, 84 if compact else 132)
        lay.addWidget(self.art, 0, Qt.AlignmentFlag.AlignHCenter)
        t = label(title, "title" if not compact else "subtitle")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(t)
        if caption:
            c = label(caption, "caption", wrap=True)
            c.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(c)
        self.action: QPushButton | None = None
        if action:
            self.action = button(action, "primary", "upload", on_click=on_action)
            lay.addSpacing(4)
            lay.addWidget(self.action, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addStretch(1)


class Segmented(QFrame):
    """Exclusive segmented control (Fluent 'pivot' style)."""

    changed = Signal(str)

    def __init__(self, items: list[tuple[str, str]] | None = None) -> None:
        super().__init__()
        self.setProperty("surface", "segmented")
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(3, 3, 3, 3)
        self.lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        for key, text in items or []:
            self.add(key, text)

    def add(self, key: str, text: str, icon_name: str | None = None) -> QPushButton:
        b = button(text, "segment", icon_name)
        b.setCheckable(True)
        b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        b.setMinimumWidth(b.sizeHint().width() + 14)  # room for the bold "selected" state
        b.clicked.connect(lambda _c=False, k=key: self._clicked(k))
        self.group.addButton(b)
        self.buttons[key] = b
        self.lay.addWidget(b)
        if len(self.buttons) == 1:
            b.setChecked(True)
        return b

    def set_compact(self, compact: bool) -> None:
        """Icon-only buttons when space is short (full names stay available as tooltips)."""
        for b in self.buttons.values():
            full = b.property("full_text") or b.text()
            b.setProperty("full_text", full)
            b.setToolTip(full.replace("&&", "&"))
            b.setText("" if compact else full)
            b.setMinimumWidth(0)
            b.setMinimumWidth(b.sizeHint().width() + (0 if compact else 14))

    def remove_all(self) -> None:
        for b in self.buttons.values():
            self.group.removeButton(b)
            b.deleteLater()
        self.buttons.clear()

    def _clicked(self, key: str) -> None:
        self.changed.emit(key)

    def current(self) -> str | None:
        return next((k for k, b in self.buttons.items() if b.isChecked()), None)

    def set_current(self, key: str, emit: bool = False) -> None:
        if key in self.buttons:
            self.buttons[key].setChecked(True)
            if emit:
                self.changed.emit(key)


class ChipBar(QScrollArea):
    """One-click filters (issue categories) with counts; scrolls sideways when space is short."""

    changed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFixedHeight(40)
        inner = QWidget()
        self.setWidget(inner)
        self.lay = QHBoxLayout(inner)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.chips: dict[str, QPushButton] = {}
        self.lay.addStretch(1)

    def set_chips(self, chips: list[tuple[str, str, int, str | None]], current: str = "all") -> None:
        for b in self.chips.values():
            self.group.removeButton(b)
            self.lay.removeWidget(b)
            b.hide()
            b.deleteLater()
        self.chips.clear()
        for i, (key, text, count, tone) in enumerate(chips):
            b = button(
                f"{text}  {count:,}",
                "chip",
                icons.SEVERITY_ICON.get(tone or "", None),
                icon_tone=tone if tone else None,
            )
            b.setCheckable(True)
            b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            b.setMinimumWidth(b.sizeHint().width() + 14)
            b.setAccessibleName(f"{text} {count}")
            b.clicked.connect(lambda _c=False, k=key: self.changed.emit(k))
            self.group.addButton(b)
            self.chips[key] = b
            self.lay.insertWidget(i, b)
        if current in self.chips:
            self.chips[current].setChecked(True)

    def select(self, key: str) -> None:
        if key in self.chips:
            self.chips[key].setChecked(True)
            self.changed.emit(key)

    def current(self) -> str:
        return next((k for k, b in self.chips.items() if b.isChecked()), "all")


class Expander(QWidget):
    """Progressive disclosure: a header row that reveals its content with a short animation."""

    toggled = Signal(bool)

    def __init__(
        self,
        title: str,
        content: QWidget,
        expanded: bool = False,
        summary: str = "",
        icon_name: str | None = None,
    ) -> None:
        super().__init__()
        self.content = content
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.header = QPushButton()
        self.header.setProperty("variant", "subtle")
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header.setCheckable(True)
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(4, 0, 4, 0)
        hl.setSpacing(8)
        self.chev = QLabel()
        self.chev.setFixedSize(16, 16)
        hl.addWidget(self.chev)
        if icon_name:
            hl.addWidget(icon_label(icon_name, "text2", 16))
        self.title = label(title, "subtitle")
        hl.addWidget(self.title)
        hl.addStretch(1)
        self.summary = label(summary, "caption")
        hl.addWidget(self.summary)
        self.header.setMinimumHeight(34)
        self.header.clicked.connect(lambda: self.set_expanded(self.header.isChecked()))
        self.header.setAccessibleName(title)
        lay.addWidget(self.header)
        lay.addWidget(content)
        self._expanded = expanded
        self.header.setChecked(expanded)
        content.setVisible(expanded)
        self._update_chevron()

    def _update_chevron(self) -> None:
        self.chev.setPixmap(icons.pixmap("chevron_down" if self._expanded else "chevron_right", "text2", 16))

    def is_expanded(self) -> bool:
        return self._expanded

    def set_summary(self, text: str, tone: str | None = None) -> None:
        self.summary.setText(text)
        set_props(self.summary, tone=tone or "")

    def set_expanded(self, on: bool) -> None:
        if on == self._expanded and self.content.isVisible() == on:
            return
        self._expanded = on
        self.header.setChecked(on)
        self._update_chevron()
        if on:
            self.content.setVisible(True)
            target = self.content.sizeHint().height()
            self.content.setMaximumHeight(0)

            def grow(v) -> None:
                self.content.setMaximumHeight(int(v))

            motion.tween(
                self.content,
                0,
                max(target, 1),
                motion.NORMAL,
                grow,
                lambda: self.content.setMaximumHeight(16777215),
                key="_hrflow_expand",
            )
        else:
            self.content.setMaximumHeight(16777215)
            self.content.setVisible(False)
        self.toggled.emit(on)


class Stepper(QWidget):
    """Import → Configure → Run → Review → Export progress indicator."""

    def __init__(self, steps: list[str]) -> None:
        super().__init__()
        self.steps = steps
        self.done = -1
        self.active = 0
        self.setFixedHeight(28)
        self.setMinimumWidth(420)
        self.setAccessibleName(" → ".join(steps))

    def set_state(self, done: int, active: int) -> None:
        self.done, self.active = done, active
        self.setAccessibleDescription(tr("step.state", step=self.steps[min(active, len(self.steps) - 1)]))
        self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        n = len(self.steps)
        fm = p.fontMetrics()
        widths = [fm.horizontalAdvance(s) + 30 for s in self.steps]
        gap = max(18, (self.width() - sum(widths)) // max(n - 1, 1))
        gap = min(gap, 48)
        rtl = is_rtl()
        x = self.width() if rtl else 0
        cy = self.height() // 2
        for i, (text, w) in enumerate(zip(self.steps, widths, strict=True)):
            left = x - w if rtl else x
            done = i <= self.done
            active = i == self.active
            col = (
                theme.qcolor("success")
                if done
                else theme.qcolor("accent")
                if active
                else theme.qcolor("text3")
            )
            circle = QRect(left if not rtl else left + w - 20, cy - 10, 20, 20)
            p.setPen(QPen(col, 1.5))
            p.setBrush(col if (done or active) else QColor(0, 0, 0, 0))
            p.drawEllipse(circle.adjusted(1, 1, -1, -1))
            p.setPen(QColor(theme.color("accent_text") if (done or active) else theme.color("text3")))
            if done:
                pen = QPen(QColor(theme.color("accent_text")), 2)
                p.setPen(pen)
                c = circle.center()
                p.drawPolyline(
                    [QPoint(c.x() - 4, c.y()), QPoint(c.x() - 1, c.y() + 3), QPoint(c.x() + 4, c.y() - 3)]
                )
            else:
                p.drawText(circle, Qt.AlignmentFlag.AlignCenter, str(i + 1))
            p.setPen(QColor(theme.color("text") if (active or done) else theme.color("text3")))
            f = p.font()
            f.setBold(active)
            p.setFont(f)
            tr_rect = QRect(left + (0 if rtl else 26), 0, w - 26, self.height())
            p.drawText(
                tr_rect,
                Qt.AlignmentFlag.AlignVCenter
                | (Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft),
                text,
            )
            f.setBold(False)
            p.setFont(f)
            if i < n - 1:
                p.setPen(QPen(theme.qcolor("success" if i < self.done else "stroke_strong"), 1.5))
                if rtl:
                    p.drawLine(left - 6, cy, left - gap + 6, cy)
                    x = left - gap
                else:
                    p.drawLine(left + w + 6, cy, left + w + gap - 6, cy)
                    x = left + w + gap
        p.end()


class NavButton(QPushButton):
    """Sidebar entry: icon + label, accent indicator when selected, icon-only when collapsed."""

    def __init__(self, key: str, text: str, icon_name: str) -> None:
        text = text.replace("&", "&&")
        super().__init__(text)
        self.key = key
        self.full_text = text
        self.icon_name = icon_name
        self.setProperty("variant", "nav")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(38)
        self.setIconSize(QSize(18, 18))
        self.setAccessibleName(text)
        self.setToolTip(text)
        self.hover = motion.HoverProgress(self)
        self.refresh_icon()
        self.toggled.connect(lambda _on: self.refresh_icon())

    def refresh_icon(self) -> None:
        self.setIcon(icons.icon(self.icon_name, "accent_fg" if self.isChecked() else "text2", 18))

    def set_collapsed(self, collapsed: bool) -> None:
        self.setText("" if collapsed else self.full_text)
        self.setStyleSheet("padding: 8px 0; text-align: center;" if collapsed else "")

    def enterEvent(self, e) -> None:
        self.hover.to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        self.hover.to(0.0)
        super().leaveEvent(e)

    def paintEvent(self, e: QPaintEvent) -> None:
        h = self.hover.value
        if h > 0.01 and not self.isChecked():
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.qcolor("subtle_hover", int(255 * h)))
            p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 10, 10)
            p.end()
        super().paintEvent(e)


class NavIndicator(QWidget):
    """The selected-page pill behind the sidebar buttons; it glides to the new selection."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def glide_to(self, rect: QRect, animate: bool = True) -> None:
        if not animate or motion.reduced() or not self.isVisible() or self.geometry().isEmpty():
            self.setGeometry(rect)
            self.show()
            return
        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setStartValue(self.geometry())
        anim.setEndValue(rect)
        anim.setDuration(motion.SLOW)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        motion._keep(self, anim, "_glide")
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def paintEvent(self, e: QPaintEvent) -> None:
        from PySide6.QtGui import QLinearGradient

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect().adjusted(0, 0, -1, -1)
        rtl = is_rtl()
        g = QLinearGradient(r.topRight() if rtl else r.topLeft(), r.topLeft() if rtl else r.topRight())
        dark = theme.current() == "dark"
        g.setColorAt(0.0, theme.qcolor("accent", 70 if dark else 46))
        g.setColorAt(1.0, theme.qcolor("accent", 16 if dark else 12))
        p.setPen(QPen(theme.qcolor("accent", 46 if dark else 40), 1))
        p.setBrush(g)
        p.drawRoundedRect(r, 10, 10)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor("accent_hover"))
        h = 18
        x = r.right() - 3 if rtl else r.left() + 1
        p.drawRoundedRect(QRect(x, (self.height() - h) // 2, 3, h), 1.5, 1.5)
        p.end()


class MetricTile(Card):
    """Clickable key figure (only real values from the user's own recent work)."""

    def __init__(
        self, value: str, caption: str, icon_name: str, tone: str = "text2", clickable: bool = True
    ) -> None:
        super().__init__(clickable=clickable, padding=14, spacing=0)
        row = QHBoxLayout()
        row.setSpacing(12)
        ic = QLabel()
        ic.setFixedSize(38, 38)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setPixmap(icons.pixmap(icon_name, tone if tone != "text2" else "accent_fg", 20))
        tint = f"{tone}_tint" if f"{tone}_tint" in theme.TOKENS["dark"] else "accent_tint"
        ic.setStyleSheet(f"background: {theme.color(tint)}; border-radius: 8px;")
        row.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.value = label(value, "metric")
        self.caption = label(caption, "caption")
        col.addWidget(self.value)
        col.addWidget(self.caption)
        row.addLayout(col, 1)
        self.lay.addLayout(row)
        self.setAccessibleName(f"{caption}: {value}")
        if clickable:
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def keyPressEvent(self, e) -> None:
        if self._clickable and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(e)


class Toast(QFrame):
    """Lightweight notification that fades in and out without blocking the window."""

    def __init__(
        self,
        parent: QWidget,
        text: str,
        tone: str = "success",
        action: str = "",
        on_action: Callable[[], None] | None = None,
        ms: int = 3200,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 8, 10)
        lay.setSpacing(12)
        from hrflow.ui.paint import IconChip

        icon_name = {"error": "error", "review": "review", "success": "success"}.get(tone, "info")
        lay.addWidget(IconChip(icon_name, tone if tone != "info" else "accent", 30, 16))
        msg = label(text, wrap=len(text) > 70)
        msg.setMaximumWidth(440)
        lay.addWidget(msg, 1)
        if action and on_action:
            callback = on_action

            def run_action() -> None:
                callback()
                self._dismiss()

            lay.addWidget(button(action, "link", on_click=run_action))
        lay.addWidget(icon_button("close", tr("common.close"), self._dismiss, 26))
        self.adjustSize()
        self.setAccessibleName(text)
        self._place()
        self.show()
        self.raise_()
        motion.slide_fade_in(self, 0, 16, motion.SLOW)
        QTimer.singleShot(ms if not action else max(ms, 6000), self, self._dismiss)

    def _place(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        margin = 20
        x = margin if is_rtl() else parent.width() - self.width() - margin
        y = parent.height() - self.height() - margin - 26
        self.move(x, y)

    def _dismiss(self) -> None:
        try:
            if self.isVisible():
                motion.fade_out(self, motion.NORMAL, self.deleteLater)
        except RuntimeError:
            pass


def toast(
    parent: QWidget | None,
    text: str,
    tone: str = "success",
    action: str = "",
    on_action: Callable[[], None] | None = None,
) -> Toast | None:
    host = parent.window() if parent is not None else None
    if host is None:
        return None
    return Toast(host, text, tone, action, on_action)


_ = QEasingCurve
