"""Reusable UI components shared by every screen."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from hrflow.i18n import is_rtl, tr
from hrflow.ui import icons, motion, theme
from hrflow.ui.guards import RingButton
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


def elide(
    text: str,
    role: str | None = "caption",
    tone: str | None = None,
    mode: Qt.TextElideMode = Qt.TextElideMode.ElideRight,
) -> ElideLabel:
    return ElideLabel(text, role, tone, mode)


def button(
    text: str = "",
    variant: str | None = None,
    icon_name: str | None = None,
    tooltip: str = "",
    on_click: Callable[[], None] | None = None,
    icon_tone: str | None = None,
) -> QPushButton:
    b = RingButton(text.replace("&", "&&"))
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
    """Card heading: title and an optional one-line scope (plain, like the dashboard cards).

    ``icon_name`` and ``tone`` are accepted for compatibility; headings no longer show an icon.
    """
    del icon_name, tone
    row = QHBoxLayout()
    row.setSpacing(10)
    col = QVBoxLayout()
    col.setSpacing(0)
    col.addWidget(label(title, "subtitle"))
    if scope:
        col.addWidget(label(scope, "caption"))
    row.addLayout(col, 1)
    return row


def page_header(title: str, subtitle: str = "") -> tuple[QHBoxLayout, QLabel, QLabel]:
    """Page heading shared by every page: large title and a short muted line under it.

    Returns the row (add actions to its end), the title label and the subtitle label.
    """
    row = QHBoxLayout()
    row.setSpacing(10)
    col = QVBoxLayout()
    col.setSpacing(2)
    side = Qt.AlignmentFlag.AlignRight if is_rtl() else Qt.AlignmentFlag.AlignLeft
    t = label(title, "display")
    t.setAlignment(Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter)
    sub = label(subtitle, "muted")
    sub.setAlignment(Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter)
    col.addWidget(t)
    col.addWidget(sub)
    row.addLayout(col, 1)
    return row, t, sub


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
        # a tag, never a bar: it keeps the width of its words in any layout (review finding UX-30)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        fg = theme.color(tone if tone in theme.TOKENS["dark"] else "info")
        bg = (
            theme.color(f"{tone}_tint")
            if f"{tone}_tint" in theme.TOKENS["dark"]
            else theme.color("info_tint")
        )
        self.setStyleSheet(
            f"background: {bg}; color: {fg}; border-radius: 8px; padding: 4px 10px;"
            f" font-size: {theme.pt(10)}pt; font-weight: 500;"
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
        from hrflow.ui.paint import IconChip

        self.art = IconChip(icon_name, "accent", 44 if compact else 56, 22 if compact else 26)
        lay.addWidget(self.art, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addSpacing(4)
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
        self.header = RingButton()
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


# ---------------------------------------------------------------------------- design reset (concept A)
PAGE_WIDTH = 960  # one calm column of content


def page_column(
    max_width: int = PAGE_WIDTH, top: int = 44, side: int = 48, spacing: int = 26
) -> tuple[QScrollArea, QVBoxLayout]:
    """A scrolling page whose content sits in one centred column. Returns (scroll area, column layout)."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    body = QWidget()
    body.setObjectName("Transparent")
    outer = QHBoxLayout(body)
    outer.setContentsMargins(side, top, side, 28)
    outer.addStretch(1)
    inner = QWidget()
    inner.setObjectName("Transparent")
    inner.setMaximumWidth(max_width)
    inner.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    outer.addWidget(inner, 100)
    outer.addStretch(1)
    col = QVBoxLayout(inner)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(spacing)
    area.setWidget(body)
    return area, col


def start_aligned(lab: QLabel) -> QLabel:
    """Pin a label to the reading-start edge even when its text is digits or Latin."""
    side = Qt.AlignmentFlag.AlignRight if is_rtl() else Qt.AlignmentFlag.AlignLeft
    lab.setAlignment(Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter)
    return lab


CHIP_ICON = {"error": "review", "review": "info", "success": "check", "info": "info", "accent": "info"}


class StatusChip(QFrame):
    """A state said twice: an icon and a word on a quiet tint. Never colour alone."""

    def __init__(self, text: str, tone: str = "info", icon_name: str | None = None) -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.setSpacing(6)
        self.icon = QLabel()
        self.icon.setFixedSize(16, 16)
        self.text = QLabel(text)
        lay.addWidget(self.icon)
        lay.addWidget(self.text)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self._icon_name = icon_name
        self.set_tone(tone)

    def setText(self, text: str) -> None:
        self.text.setText(text)

    def set_tone(self, tone: str) -> None:
        known = tone in theme.TOKENS["dark"] and f"{tone}_tint" in theme.TOKENS["dark"]
        fg = theme.color(tone) if known else theme.color("text2")
        bg = theme.color(f"{tone}_tint") if known else theme.color("nav_selected")
        self.setStyleSheet(
            f"StatusChip {{ background: {bg}; border-radius: 8px; }}"
            f" QLabel {{ color: {fg}; font-size: {theme.pt(10)}pt; font-weight: 500; background: transparent; }}"
        )
        name = self._icon_name or CHIP_ICON.get(tone, "info")
        self.icon.setPixmap(icons.pixmap(name, fg, 16))


class HairRow(QFrame):
    """A list row separated from its neighbours by a hairline, not a box. Optionally the whole row is a button."""

    clicked = Signal()

    def __init__(self, clickable: bool = False, min_height: int = 68) -> None:
        super().__init__()
        self.setProperty("surface", "hairrow")
        self._clickable = clickable
        if clickable:
            self.setProperty("clickable", True)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMinimumHeight(min_height)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(4, 10, 4, 10)
        self.lay.setSpacing(16)

    def add_text(self, title: str, sub: str = "") -> tuple[QLabel, QLabel | None]:
        col = QVBoxLayout()
        col.setSpacing(0)
        t = start_aligned(label(title, "rowtitle"))
        col.addWidget(t)
        s_lab = None
        if sub:
            s_lab = start_aligned(label(sub, "caption", wrap=True))
            col.addWidget(s_lab)
        self.lay.addLayout(col, 1)
        return t, s_lab

    def add_chevron(self) -> None:
        self.lay.addWidget(icon_label("chevron_right", "text2", 20))

    def click(self) -> None:
        self.clicked.emit()

    def mouseReleaseEvent(self, e) -> None:
        if (
            self._clickable
            and e.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(e.position().toPoint())
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e) -> None:
        if self._clickable and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(e)


def hair_list(rows: list[QWidget]) -> QWidget:
    """Stack rows with a closing hairline under the last one."""
    w = QWidget()
    w.setObjectName("Transparent")
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    for r in rows:
        lay.addWidget(r)
    lay.addWidget(divider())
    return w


class ActionBar(QFrame):
    """The bottom bar that never moves: a hint at the start, the one primary button at the far end."""

    def __init__(self, hint: str = "") -> None:
        super().__init__()
        self.setProperty("surface", "actionbar")
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(48, 14, 48, 14)
        self.lay.setSpacing(12)
        self.hint = start_aligned(label(hint, "muted", wrap=True))
        self.lay.addWidget(self.hint, 1)

    def set_hint(self, text: str) -> None:
        self.hint.setText(text)

    def add(self, w: QWidget) -> QWidget:
        self.lay.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
        return w


class StepTrail(QWidget):
    """Numbered steps in a row. Done steps show a tick, the current one is filled; each has its word."""

    def __init__(self, steps: list[str]) -> None:
        super().__init__()
        self.steps = list(steps)
        self.done = 0
        self.active = 0
        self.notes: dict[int, str] = {}
        self.setMinimumHeight(30)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_state(self, done: int, active: int, notes: dict[int, str] | None = None) -> None:
        self.done, self.active, self.notes = done, active, dict(notes or {})
        self.setAccessibleDescription(
            ", ".join(
                f"{t}: {tr('recon.trail.done') if i < done else ''}".rstrip(": ")
                for i, t in enumerate(self.steps)
            )
        )
        self.update()

    def text_of(self, i: int) -> str:
        note = self.notes.get(i)
        return f"{self.steps[i]} · {note}" if note else self.steps[i]

    def paintEvent(self, e: QPaintEvent) -> None:
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QFont, QPen

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rtl = is_rtl()
        d = 26
        x = float(self.width()) if rtl else 0.0
        cy = self.height() / 2
        base = QFont(self.font())
        base.setPointSizeF(theme.pt(10.5))
        for i in range(len(self.steps)):
            is_done, is_now = i < self.done, i == self.active and i >= self.done
            f = QFont(base)
            f.setWeight(QFont.Weight.DemiBold if is_now else QFont.Weight.Normal)
            text = self.text_of(i)
            p.setFont(f)
            tw = p.fontMetrics().horizontalAdvance(text)
            circle = QRectF(x - d if rtl else x, cy - d / 2, d, d)
            if is_done:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.qcolor("success_tint"))
                p.drawEllipse(circle)
                p.drawPixmap(circle.adjusted(5, 5, -5, -5).toRect(), icons.pixmap("check", "success", 16))
            elif is_now:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.qcolor("accent"))
                p.drawEllipse(circle)
                p.setPen(theme.qcolor("accent_text"))
                p.drawText(circle, Qt.AlignmentFlag.AlignCenter, str(i + 1))
            else:
                p.setPen(QPen(theme.qcolor("stroke_strong"), 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(circle.adjusted(1, 1, -1, -1))
                p.setPen(theme.qcolor("text2"))
                p.drawText(circle, Qt.AlignmentFlag.AlignCenter, str(i + 1))
            p.setPen(theme.qcolor("text" if is_now else "text2"))
            tx = circle.left() - 8 - tw if rtl else circle.right() + 8
            p.drawText(
                QRectF(tx, 0, tw + 2, self.height()),
                Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                text,
            )
            step_w = d + 8 + tw + 22
            x = x - step_w if rtl else x + step_w
        p.end()


class FlowLayout(QLayout):
    """Widgets side by side that move to the next line when the room runs out (decision buttons).

    Nothing is cut off in a narrow panel: the row wraps instead of widening it. Right-to-left
    layouts start from the right edge.
    """

    def __init__(self, parent: QWidget | None = None, spacing: int = 6) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int) -> QLayoutItem | None:
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int) -> QLayoutItem | None:
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._place(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._place(rect, apply=True)

    def sizeHint(self) -> QSize:
        w = sum(i.sizeHint().width() for i in self._items) + self._gap * max(len(self._items) - 1, 0)
        h = max((i.sizeHint().height() for i in self._items), default=0)
        return QSize(w, h)

    def minimumSize(self) -> QSize:
        size = QSize()
        for i in self._items:
            size = size.expandedTo(i.minimumSize())
        return size

    def _place(self, rect: QRect, apply: bool) -> int:
        owner = self.parentWidget()
        rtl = owner is not None and owner.isRightToLeft()
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue
            hint = item.sizeHint()
            w = min(hint.width(), rect.width()) if rect.width() > 0 else hint.width()
            if x > rect.x() and x + w > rect.x() + rect.width():
                x, y, line = rect.x(), y + line + self._gap, 0
            if apply:
                left = rect.x() + rect.width() - (x - rect.x()) - w if rtl else x
                item.setGeometry(QRect(QPoint(left, y), QSize(w, hint.height())))
            x += w + self._gap
            line = max(line, hint.height())
        return y + line - rect.y()


class ChoiceRow(QFrame):
    """Two to four choices side by side (language, theme, text size): one click, no list to open.

    It answers the calls of a ``QComboBox`` used by the Settings page (``addItem``, ``findData``,
    ``currentData``, ``setCurrentIndex``, ``currentIndexChanged``), so it can replace one.
    """

    currentIndexChanged = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        from PySide6.QtWidgets import QButtonGroup

        self.setProperty("surface", "segmented")
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(3, 3, 3, 3)
        self._lay.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._data: list[object] = []
        self._group.idToggled.connect(self._toggled)

    def addItem(self, text: str, data: object = None) -> None:
        b = button(text, "segment")
        b.setCheckable(True)
        self._group.addButton(b, len(self._data))
        self._data.append(data)
        self._lay.addWidget(b)
        if len(self._data) == 1:
            b.setChecked(True)

    def count(self) -> int:
        return len(self._data)

    def findData(self, data: object) -> int:
        return self._data.index(data) if data in self._data else -1

    def currentIndex(self) -> int:
        return self._group.checkedId()

    def currentData(self) -> object:
        i = self.currentIndex()
        return self._data[i] if 0 <= i < len(self._data) else None

    def setCurrentIndex(self, i: int) -> None:
        b = self._group.button(i)
        if b is not None and not b.isChecked():
            b.setChecked(True)

    def buttons(self) -> list[QPushButton]:
        return [self._group.button(i) for i in range(len(self._data))]  # type: ignore[misc]

    def _toggled(self, i: int, on: bool) -> None:
        if on:
            self.currentIndexChanged.emit(i)


class FieldMessage(QFrame):
    """A message about one field, shown directly under it until the user changes the field.

    Review finding UX-04: an error that disappeared after two seconds over the Save button. This one
    stays, outlines the field, and puts the cursor in it.
    """

    def __init__(self, tone: str = "error") -> None:
        super().__init__()
        self.setProperty("surface", "fieldmsg")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 4, 2, 0)
        lay.setSpacing(8)
        self.icon = QLabel()
        self.icon.setFixedSize(18, 18)
        lay.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        self.text = label("", wrap=True)
        self.text.setProperty("fieldmsg_text", True)
        lay.addWidget(self.text, 1)
        self._field: QWidget | None = None
        self.tone = tone
        self.hide()

    def show_for(self, field: QWidget | None, text: str, tone: str = "error") -> None:
        self.tone = tone
        self.icon.setPixmap(icons.pixmap("error" if tone == "error" else "review", tone, 18))
        self.text.setText(text)
        self.text.setStyleSheet(f"color: {theme.color(tone)};")
        self.setAccessibleName(text)
        self.clear_field()
        self._field = field
        if field is not None:
            set_props(field, error=tone == "error")
            sig = getattr(field, "textEdited", None) or getattr(field, "textChanged", None)
            if sig is not None:
                sig.connect(self._edited)
            field.setFocus(Qt.FocusReason.OtherFocusReason)
        self.show()
        QTimer.singleShot(0, self._reveal)  # once laid out: scroll the page so field and message are seen

    def _reveal(self) -> None:
        from PySide6.QtWidgets import QScrollArea

        try:
            p = self.parentWidget()
            while p is not None and not isinstance(p, QScrollArea):
                p = p.parentWidget()
            if p is not None and self.isVisible():
                if self._field is not None:
                    p.ensureWidgetVisible(self._field, 40, 60)
                p.ensureWidgetVisible(self, 40, 60)
        except RuntimeError:  # the page was rebuilt meanwhile
            pass

    def _edited(self, *_a: object) -> None:
        self.hide_message()

    def clear_field(self) -> None:
        f = self._field
        self._field = None
        if f is None:
            return
        try:
            set_props(f, error=False)
            sig = getattr(f, "textEdited", None) or getattr(f, "textChanged", None)
            if sig is not None:
                sig.disconnect(self._edited)
        except (RuntimeError, TypeError):
            pass

    def hide_message(self) -> None:
        self.clear_field()
        self.hide()


TOAST_MS = {"success": 6000, "info": 6000, "review": 9000, "error": 0}
"""How long a toast stays: 0 means until the user closes it. Errors never disappear on their own."""


class Toast(QFrame):
    """Notification at the top centre of the window, away from the action buttons.

    Success notes stay six seconds; errors stay until closed. Messages about one field are shown
    beside that field instead (:class:`FieldMessage`), never only here.
    """

    def __init__(
        self,
        parent: QWidget,
        text: str,
        tone: str = "success",
        action: str = "",
        on_action: Callable[[], None] | None = None,
        ms: int | None = None,
    ) -> None:
        super().__init__(parent)
        for old in parent.findChildren(Toast):
            if old is not self:
                old._dismiss()  # one note at a time
        self.setObjectName("Toast")
        self.tone = tone
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 8, 10)
        lay.setSpacing(12)
        from hrflow.ui.paint import IconChip

        icon_name = {"error": "error", "review": "review", "success": "success"}.get(tone, "info")
        lay.addWidget(IconChip(icon_name, tone if tone != "info" else "accent", 30, 16))
        msg = label(text, wrap=len(text) > 60)
        msg.setMaximumWidth(560)
        msg.setMinimumWidth(min(560, max(200, msg.fontMetrics().horizontalAdvance(text) + 8)))
        self.message = msg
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
        motion.slide_fade_in(self, 0, -16, motion.SLOW)
        stay = TOAST_MS.get(tone, 6000) if ms is None else ms
        if action:
            stay = 0 if stay == 0 else max(stay, 9000)
        self.persistent = stay == 0
        if stay:
            QTimer.singleShot(stay, self, self._dismiss)

    def _place(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        x = max(16, (parent.width() - self.width()) // 2)
        self.move(x, 18)  # top centre: never over the save and next buttons at the bottom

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
