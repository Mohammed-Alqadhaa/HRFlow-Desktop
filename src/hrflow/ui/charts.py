"""Lightweight animated charts painted with QPainter (no chart library, no web view).

Each chart animates its entrance and data changes with one short tween and repaints only
itself. Values always come from the caller (the user's own run history); the charts never
invent data and show nothing decorative when there is nothing to show.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from hrflow.i18n import is_rtl
from hrflow.ui import motion, theme
from hrflow.ui.paint import with_alpha

# Categorical order: indigo, teal, amber, rose, violet, blue — distinct in lightness too.
SERIES = ("accent", "teal", "review", "error", "violet", "warning")


@dataclass
class Segment:
    label: str
    value: float
    tone: str


class _Animated(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.progress = 1.0

    def animate_in(self, ms: int = 520) -> None:
        def step(v: object) -> None:
            self.progress = float(v)  # type: ignore[arg-type]
            self.update()

        self.progress = 0.0 if not motion.reduced() else 1.0
        motion.tween(self, 0.0, 1.0, ms, step, key="_chart_in")


class BarChart(_Animated):
    """Vertical bars (e.g. runs per day). The highlighted bar uses the accent gradient."""

    def __init__(self, compact: bool = False) -> None:
        super().__init__()
        self.compact = compact
        self.items: list[tuple[str, float, str]] = []  # (axis label, value, tooltip)
        self.highlight = -1
        self.setMouseTracking(True)
        self.hovered = -1
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(34 if compact else 150)

    def sizeHint(self) -> QSize:
        return QSize(120, 40) if self.compact else QSize(420, 190)

    def set_data(self, items: list[tuple[str, float, str]], highlight: int = -1) -> None:
        self.items = items
        self.highlight = highlight if highlight >= 0 else len(items) - 1
        self.animate_in()

    def _geometry(self) -> tuple[QRectF, float, float]:
        bottom_pad = 4 if self.compact else 22
        top_pad = 2 if self.compact else 10
        area = QRectF(self.rect()).adjusted(2, top_pad, -2, -bottom_pad)
        n = max(len(self.items), 1)
        slot = area.width() / n
        bar_w = max(3.0, min(slot * (0.62 if self.compact else 0.58), 34.0))
        return area, slot, bar_w

    def _index_at(self, x: float) -> int:
        area, slot, _ = self._geometry()
        if not self.items or not area.left() <= x <= area.right():
            return -1
        i = int((x - area.left()) // slot)
        return len(self.items) - 1 - i if is_rtl() else i

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        i = self._index_at(e.position().x())
        if i != self.hovered:
            self.hovered = i
            self.update()
        if 0 <= i < len(self.items) and self.items[i][2]:
            QToolTip.showText(e.globalPosition().toPoint(), self.items[i][2], self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, e) -> None:
        self.hovered = -1
        self.update()

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        area, slot, bar_w = self._geometry()
        peak = max((v for _l, v, _t in self.items), default=0) or 1
        dark = theme.current() == "dark"
        if not self.compact:  # faint guides
            p.setPen(QPen(with_alpha(theme.qcolor("stroke"), 160), 1, Qt.PenStyle.DashLine))
            for k in (1, 2, 3):
                y = area.bottom() - area.height() * k / 3
                p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(QPen(theme.qcolor("stroke"), 1))
            p.drawLine(QPointF(area.left(), area.bottom()), QPointF(area.right(), area.bottom()))
        font = QFont(self.font())
        font.setPointSizeF(7.6)
        p.setFont(font)
        n = len(self.items)
        for i, (lab, v, _tip) in enumerate(self.items):
            col = n - 1 - i if is_rtl() else i
            cx = area.left() + slot * (col + 0.5)
            stagger = max(0.0, min(1.0, self.progress * 1.35 - col / max(n, 1) * 0.35))
            ease = 1 - (1 - stagger) ** 3
            h = (area.height() - 2) * (v / peak) * ease
            r = QRectF(cx - bar_w / 2, area.bottom() - max(h, 2.5), bar_w, max(h, 2.5))
            radius = min(bar_w / 2, 6.0)
            if v <= 0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(with_alpha(theme.qcolor("stroke_strong"), 140))
                p.drawRoundedRect(QRectF(cx - bar_w / 2, area.bottom() - 2.5, bar_w, 2.5), 1.2, 1.2)
            else:
                g = QLinearGradient(r.topLeft(), r.bottomLeft())
                if i == self.highlight:
                    g.setColorAt(0.0, theme.qcolor("accent_hover"))
                    g.setColorAt(1.0, theme.qcolor("accent_pressed"))
                else:
                    a = theme.qcolor("accent")
                    g.setColorAt(0.0, with_alpha(a, 150 if dark else 120))
                    g.setColorAt(1.0, with_alpha(a, 60 if dark else 45))
                if i == self.hovered:
                    g.setColorAt(0.0, theme.qcolor("teal"))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(g)
                p.drawRoundedRect(r, radius, radius)
            if not self.compact and lab:
                p.setPen(theme.qcolor("text3") if i != self.highlight else theme.qcolor("text"))
                p.drawText(
                    QRectF(cx - slot / 2, area.bottom() + 4, slot, 16), Qt.AlignmentFlag.AlignCenter, lab
                )
        p.end()


class Donut(_Animated):
    """Ring chart with a total in the middle; segments sweep in clockwise."""

    def __init__(self, size: int = 132, thickness: float = 14) -> None:
        super().__init__()
        self.segments: list[Segment] = []
        self.thickness = thickness
        self.center_text = ""
        self.center_caption = ""
        self.setFixedSize(size, size)
        self.setMouseTracking(True)

    def set_data(self, segments: list[Segment], center_text: str, center_caption: str) -> None:
        self.segments = [s for s in segments if s.value > 0]
        self.center_text = center_text
        self.center_caption = center_caption
        self.animate_in(640)

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        c = QPointF(self.width() / 2, self.height() / 2)
        d = e.position() - c
        total = sum(s.value for s in self.segments)
        if not total or math.hypot(d.x(), d.y()) < self.width() / 2 - self.thickness - 4:
            QToolTip.hideText()
            return
        ang = (math.degrees(math.atan2(d.x(), -d.y())) + 360) % 360
        acc = 0.0
        for s in self.segments:
            acc += s.value / total * 360
            if ang <= acc:
                QToolTip.showText(e.globalPosition().toPoint(), f"{s.label}: {int(s.value):,}", self)
                return

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self.thickness
        r = QRectF(self.rect()).adjusted(t / 2 + 2, t / 2 + 2, -t / 2 - 2, -t / 2 - 2)
        p.setPen(QPen(theme.qcolor("stroke"), t, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        p.drawEllipse(r)
        total = sum(s.value for s in self.segments)
        if total:
            sweep_total = 360 * (1 - (1 - self.progress) ** 3)
            start = 90.0
            gap = 2.2 if len(self.segments) > 1 else 0
            drawn = 0.0
            for s in self.segments:
                span = s.value / total * 360
                visible = max(0.0, min(span, sweep_total - drawn))
                drawn += span
                if visible <= gap:
                    start -= span
                    continue
                pen = QPen(theme.qcolor(s.tone), t, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
                p.setPen(pen)
                p.drawArc(r, int((start - gap / 2) * 16), int(-(visible - gap) * 16))
                start -= span
        p.setPen(theme.qcolor("text"))
        f = QFont(self.font())
        f.setPointSizeF(15)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        inner = QRectF(self.rect())
        p.drawText(inner.adjusted(0, -10, 0, -10), Qt.AlignmentFlag.AlignCenter, self.center_text)
        f.setPointSizeF(7.8)
        f.setWeight(QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(theme.qcolor("text3"))
        p.drawText(inner.adjusted(0, 22, 0, 22), Qt.AlignmentFlag.AlignCenter, self.center_caption)
        p.end()


class StackBar(_Animated):
    """Horizontal proportion bar (e.g. severity mix or expiry windows)."""

    def __init__(self, height: int = 8) -> None:
        super().__init__()
        self.segments: list[Segment] = []
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_data(self, segments: list[Segment]) -> None:
        self.segments = [s for s in segments if s.value > 0]
        self.setToolTip("  ·  ".join(f"{s.label}: {int(s.value):,}" for s in self.segments))
        self.animate_in(600)

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        rad = r.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor("stroke"))
        p.drawRoundedRect(r, rad, rad)
        total = sum(s.value for s in self.segments)
        if total:
            ease = 1 - (1 - self.progress) ** 3
            width = r.width() * ease
            x = r.right() if is_rtl() else r.left()
            for s in self.segments:
                w = width * s.value / total
                seg = QRectF(x - w if is_rtl() else x, r.top(), max(w - 2, 1.0), r.height())
                p.setBrush(theme.qcolor(s.tone))
                p.drawRoundedRect(seg, rad, rad)
                x = x - w if is_rtl() else x + w
        p.end()


def tone_color(tone: str) -> QColor:
    return theme.qcolor(tone)
