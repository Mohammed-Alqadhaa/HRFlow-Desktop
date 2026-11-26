"""Painted surfaces: a flat fill, a hairline border and an eased hover.

Style sheets cannot animate, so cards that respond to the pointer paint themselves here.
Resting cards stay flat (no drop shadow, gradient or inner highlight), as in Linear and the
Windows settings pages. Everything is cheap vector painting and only repaints the widget
being hovered.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QEnterEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from hrflow.ui import motion, theme

OUTER = 6  # room kept around a painted card, so cards side by side keep a gap


def rounded(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def with_alpha(c: QColor, alpha: int) -> QColor:
    out = QColor(c)
    out.setAlpha(max(0, min(255, alpha)))
    return out


def mix(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
        round(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def draw_surface(
    p: QPainter, rect: QRectF, radius: float = 8, fill: QColor | None = None, stroke: QColor | None = None
) -> None:
    """A flat card: one fill and a hairline border."""
    p.setBrush(fill or theme.qcolor("card"))
    p.setPen(QPen(stroke or theme.qcolor("line"), 1))
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)


class Surface(QFrame):
    """A painted card container with optional click behaviour and an eased hover.

    ``lay`` is its layout (vertical by default). ``tone`` tints the fill and border
    (``accent``, ``error``, ``review``…) for emphasis.
    """

    clicked = Signal()

    def __init__(
        self,
        parent: QWidget | None = None,
        padding: int = 18,
        spacing: int = 10,
        clickable: bool = False,
        horizontal: bool = False,
        radius: int = 8,
        tone: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("surface", "painted")
        self.radius = radius
        self.tone = tone
        self.clickable = clickable
        self.hover = motion.HoverProgress(self)
        self._kb_focus = False
        m = OUTER
        self.lay: QVBoxLayout | QHBoxLayout = QHBoxLayout(self) if horizontal else QVBoxLayout(self)
        self.lay.setContentsMargins(padding + m, padding + m - 2, padding + m, padding + m + 2)
        self.lay.setSpacing(spacing)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def card_rect(self) -> QRectF:
        m = OUTER
        return QRectF(self.rect()).adjusted(m, m - 2, -m, -m - 2)

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self.hover.value
        rect = self.card_rect()  # no hover lift: a resting card stays where it is
        top = theme.qcolor("card")
        stroke = theme.qcolor("line")
        if self.tone:
            tint = theme.qcolor(self.tone)
            top = mix(top, tint, 0.06 if theme.current() == "dark" else 0.04)
        if h:
            top = mix(top, theme.qcolor("card_hover"), h)
            stroke = mix(stroke, theme.qcolor("stroke"), h)
        draw_surface(p, rect, self.radius, top, stroke)
        if self.hasFocus() and self.clickable and self._kb_focus:
            p.setPen(QPen(theme.qcolor("focus"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), self.radius + 2, self.radius + 2)
        p.end()

    # hover / click -------------------------------------------------------------
    def enterEvent(self, e: QEnterEvent) -> None:
        if self.clickable:
            self.hover.to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        if self.clickable:
            self.hover.to(0.0)
        super().leaveEvent(e)

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if self.clickable and e.button() == Qt.MouseButton.LeftButton:
            self.hover.to(0.4)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if self.clickable and e.button() == Qt.MouseButton.LeftButton:
            self.hover.to(1.0 if self.rect().contains(e.position().toPoint()) else 0.0)
            if self.rect().contains(e.position().toPoint()):
                self.clicked.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if self.clickable and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e) -> None:
        self._kb_focus = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        self.update()
        super().focusInEvent(e)

    def focusOutEvent(self, e) -> None:
        self.update()
        super().focusOutEvent(e)


class IconChip(QWidget):
    """A small square holding a line icon (task identity, empty states).

    Neutral, not a tinted gradient tile: the icon carries colour only when it states something
    (an error, something to review, success)."""

    def __init__(self, icon_name: str, tone: str = "accent", size: int = 36, icon_size: int = 18) -> None:
        super().__init__()
        self.icon_name = icon_name
        self.tone = tone
        self.icon_size = icon_size
        self.setFixedSize(size, size)

    def paintEvent(self, e: QPaintEvent) -> None:
        from hrflow.ui import icons

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setBrush(theme.qcolor("card"))
        p.setPen(QPen(theme.qcolor("line"), 1))
        p.drawRoundedRect(r, 6, 6)
        semantic = self.tone in ("error", "review", "success", "warning", "amber")
        fg = self.tone if semantic else "text2"
        pm = icons.pixmap(self.icon_name, fg, self.icon_size)
        x = (self.width() - self.icon_size) / 2
        p.drawPixmap(QPointF(x, x), pm)
        p.end()
