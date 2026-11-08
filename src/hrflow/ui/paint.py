"""Painted surfaces: soft shadows, layered fills, inner highlights and hover lift.

Style sheets cannot draw shadows or animate, so the dashboard and other "hero" components
paint themselves here. Everything is cheap vector painting (no blur, no offscreen effects)
and only repaints the widget being hovered.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QEnterEvent,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from hrflow.ui import motion, theme

SHADOW_MARGIN = 6  # space reserved around a surface for its shadow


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


def draw_shadow(p: QPainter, rect: QRectF, radius: float, strength: float, dy: float = 3.0) -> None:
    """A soft drop shadow made of a few expanding translucent rounded rects."""
    if strength <= 0:
        return
    base = theme.qcolor("shadow")
    dark = theme.current() == "dark"
    peak = (60 if dark else 22) * strength
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(5, 0, -1):
        grow = i * 1.6
        r = rect.adjusted(-grow * 0.6, -grow * 0.3 + dy, grow * 0.6, grow * 0.8 + dy)
        p.setBrush(with_alpha(base, int(peak / (i + 1.5))))
        p.drawRoundedRect(r, radius + grow * 0.6, radius + grow * 0.6)


def glow(p: QPainter, center: QPointF, radius: float, color: QColor, alpha: int) -> None:
    g = QRadialGradient(center, radius)
    g.setColorAt(0.0, with_alpha(color, alpha))
    g.setColorAt(0.55, with_alpha(color, alpha // 3))
    g.setColorAt(1.0, with_alpha(color, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(center, radius, radius)


def draw_surface(
    p: QPainter,
    rect: QRectF,
    radius: float = 14,
    top: QColor | None = None,
    bottom: QColor | None = None,
    stroke: QColor | None = None,
    shadow: float = 0.6,
    highlight: bool = True,
) -> None:
    """Layered card: shadow, vertical gradient fill, hairline border and a top inner highlight."""
    draw_shadow(p, rect, radius, shadow)
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0.0, top or theme.qcolor("card"))
    g.setColorAt(1.0, bottom or theme.qcolor("card2"))
    p.setBrush(g)
    p.setPen(QPen(stroke or theme.qcolor("stroke"), 1))
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    if highlight:
        hl = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.top() + 24))
        a = 22 if theme.current() == "dark" else 160
        hl.setColorAt(0.0, with_alpha(theme.qcolor("highlight"), a))
        hl.setColorAt(1.0, with_alpha(theme.qcolor("highlight"), 0))
        p.setPen(QPen(hl, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), radius - 1, radius - 1)


class Surface(QFrame):
    """A painted card container with optional click behaviour and animated hover lift.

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
        radius: int = 14,
        tone: str | None = None,
        shadow: float = 0.55,
    ) -> None:
        super().__init__(parent)
        self.setProperty("surface", "painted")
        self.radius = radius
        self.tone = tone
        self.shadow = shadow
        self.clickable = clickable
        self.hover = motion.HoverProgress(self)
        self._kb_focus = False
        m = SHADOW_MARGIN
        self.lay: QVBoxLayout | QHBoxLayout = QHBoxLayout(self) if horizontal else QVBoxLayout(self)
        self.lay.setContentsMargins(padding + m, padding + m - 2, padding + m, padding + m + 2)
        self.lay.setSpacing(spacing)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def card_rect(self) -> QRectF:
        m = SHADOW_MARGIN
        return QRectF(self.rect()).adjusted(m, m - 2, -m, -m - 2)

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self.hover.value
        rect = self.card_rect().translated(0, -1.5 * h)
        top, bottom = theme.qcolor("card"), theme.qcolor("card2")
        stroke = theme.qcolor("stroke")
        if self.tone:
            tint = theme.qcolor(self.tone)
            top = mix(top, tint, 0.10 if theme.current() == "dark" else 0.05)
            stroke = mix(stroke, tint, 0.35)
        if h:
            top = mix(top, theme.qcolor("card_hover"), h)
            stroke = mix(stroke, theme.qcolor("accent"), 0.55 * h)
        draw_surface(p, rect, self.radius, top, bottom, stroke, self.shadow + 0.5 * h)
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
    """A rounded tinted square holding a line icon (task and metric identity)."""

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
        c = theme.qcolor(self.tone)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        dark = theme.current() == "dark"
        g.setColorAt(0.0, with_alpha(c, 58 if dark else 40))
        g.setColorAt(1.0, with_alpha(c, 22 if dark else 16))
        p.setBrush(g)
        p.setPen(QPen(with_alpha(c, 70 if dark else 55), 1))
        p.drawRoundedRect(r, r.width() * 0.3, r.width() * 0.3)
        fg = (
            self.tone
            if self.tone in ("teal", "violet")
            else ("accent_fg" if self.tone == "accent" else self.tone)
        )
        pm = icons.pixmap(self.icon_name, fg, self.icon_size)
        x = (self.width() - self.icon_size) / 2
        p.drawPixmap(QPointF(x, x), pm)
        p.end()


class EmptyArt(QWidget):
    """Empty-state illustration: soft glow, two concentric rings and a gradient icon tile."""

    def __init__(self, icon_name: str, size: int = 132) -> None:
        super().__init__()
        self.icon_name = icon_name
        self.setFixedSize(size, size)

    def paintEvent(self, e: QPaintEvent) -> None:
        from hrflow.ui import icons

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        dark = theme.current() == "dark"
        glow(p, c, self.width() / 2, theme.qcolor("glow_a"), 70 if dark else 55)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k, a in ((0.46, 60), (0.36, 90)):
            pen = QPen(with_alpha(theme.qcolor("accent"), a if dark else a - 20), 1, Qt.PenStyle.DashLine)
            p.setPen(pen)
            r = self.width() * k
            p.drawEllipse(c, r, r)
        tile = self.width() * 0.36
        rect = QRectF(c.x() - tile / 2, c.y() - tile / 2, tile, tile)
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        g.setColorAt(0.0, theme.qcolor("violet"))
        g.setColorAt(0.55, theme.qcolor("accent"))
        g.setColorAt(1.0, theme.qcolor("teal"))
        draw_shadow(p, rect, tile * 0.28, 0.8, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(rect, tile * 0.28, tile * 0.28)
        isz = int(tile * 0.5)
        p.drawPixmap(QPointF(c.x() - isz / 2, c.y() - isz / 2), icons.pixmap(self.icon_name, "#FFFFFF", isz))
        p.end()
