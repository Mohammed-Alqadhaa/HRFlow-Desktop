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

# Categorical order: violet, teal, amber, rose, lilac, blue — distinct in lightness too.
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
    """Vertical bars (e.g. runs per day) with value guides and a hover card.

    ``items`` are ``(axis label, value, tooltip)``. A tooltip may hold several lines
    (``"title\\nName\\tvalue"``); it is painted as a small card beside the hovered bar.
    """

    def __init__(self, compact: bool = False) -> None:
        super().__init__()
        self.compact = compact
        self.items: list[tuple[str, float, str]] = []  # (axis label, value, tooltip)
        self.highlight = -1
        self.setMouseTracking(True)
        self.hovered = -1
        self.empty_text = ""  # shown when every value is zero
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(34 if compact else 190)

    def sizeHint(self) -> QSize:
        return QSize(120, 40) if self.compact else QSize(460, 230)

    def set_data(self, items: list[tuple[str, float, str]], highlight: int = -1) -> None:
        self.items = items
        self.highlight = highlight if highlight >= 0 else len(items) - 1
        self.hovered = -1
        self.animate_in()

    def ticks(self) -> list[int]:
        """Whole-number guide values from 0 up to at least the peak (at most five guides)."""
        peak = max((v for _l, v, _t in self.items), default=0)
        if peak <= 4:
            return list(range(0, max(math.ceil(peak), 1) + 1))
        step = math.ceil(peak / 4)
        return [step * k for k in range(5)]

    def _geometry(self) -> tuple[QRectF, float, float]:
        if self.compact:
            area = QRectF(self.rect()).adjusted(2, 2, -2, -4)
        else:
            axis = 30
            area = QRectF(self.rect()).adjusted(2, 12, -2, -26)
            area = area.adjusted(0, 0, -axis, 0) if is_rtl() else area.adjusted(axis, 0, 0, 0)
        n = max(len(self.items), 1)
        slot = area.width() / n
        bar_w = max(3.0, min(slot * (0.62 if self.compact else 0.56), 40.0))
        return area, slot, bar_w

    def _index_at(self, x: float) -> int:
        area, slot, _ = self._geometry()
        if not self.items or not area.left() <= x <= area.right():
            return -1
        i = min(int((x - area.left()) // slot), len(self.items) - 1)
        return len(self.items) - 1 - i if is_rtl() else i

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        i = self._index_at(e.position().x())
        if i != self.hovered:
            self.hovered = i
            self.update()
        if not self.compact:
            return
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
        rtl = is_rtl()
        dark = theme.current() == "dark"
        font = QFont(self.font())
        font.setPointSizeF(8)
        p.setFont(font)
        peak = max((v for _l, v, _t in self.items), default=0)
        ticks = self.ticks() if not self.compact else [0, max(int(peak), 1)]
        top = ticks[-1] or 1
        if not self.compact:  # value guides, labelled on the reading-start side
            for t in ticks:
                y = area.bottom() - area.height() * t / top
                p.setPen(QPen(with_alpha(theme.qcolor("stroke"), 220), 1, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
                p.setPen(theme.qcolor("text3"))
                lab_r = (
                    QRectF(area.right() + 6, y - 8, 26, 16)
                    if rtl
                    else QRectF(area.left() - 32, y - 8, 26, 16)
                )
                align = Qt.AlignmentFlag.AlignLeft if rtl else Qt.AlignmentFlag.AlignRight
                p.drawText(lab_r, align | Qt.AlignmentFlag.AlignVCenter, str(t))
        n = len(self.items)
        hover_rect: QRectF | None = None
        for i, (lab, v, _tip) in enumerate(self.items):
            col = n - 1 - i if rtl else i
            cx = area.left() + slot * (col + 0.5)
            stagger = max(0.0, min(1.0, self.progress * 1.35 - col / max(n, 1) * 0.35))
            ease = 1 - (1 - stagger) ** 3
            h = area.height() * (v / top) * ease
            r = QRectF(cx - bar_w / 2, area.bottom() - max(h, 2.5), bar_w, max(h, 2.5))
            radius = min(bar_w / 2, 5.0)
            active = i == self.hovered or (self.hovered < 0 and i == self.highlight)
            if i == self.hovered:
                hover_rect = r
            if v <= 0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(with_alpha(theme.qcolor("stroke_strong"), 150))
                p.drawRoundedRect(QRectF(cx - bar_w / 2, area.bottom() - 2.5, bar_w, 2.5), 1.2, 1.2)
            else:
                g = QLinearGradient(r.topLeft(), r.bottomLeft())
                a = theme.qcolor("accent")
                if active:
                    g.setColorAt(0.0, theme.qcolor("accent_hover"))
                    g.setColorAt(1.0, with_alpha(a, 80 if dark else 100))
                else:
                    g.setColorAt(0.0, with_alpha(a, 190 if dark else 160))
                    g.setColorAt(1.0, with_alpha(a, 25 if dark else 30))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(g)
                p.drawRoundedRect(r, radius, radius)
            if not self.compact and lab:
                p.setPen(theme.qcolor("text" if active else "text3"))
                p.drawText(
                    QRectF(cx - slot, area.bottom() + 6, slot * 2, 16), Qt.AlignmentFlag.AlignCenter, lab
                )
        if not self.compact and peak <= 0 and self.empty_text:
            p.setPen(theme.qcolor("text3"))
            f2 = QFont(self.font())
            f2.setPointSizeF(9)
            p.setFont(f2)
            p.drawText(area.adjusted(0, -10, 0, -10), Qt.AlignmentFlag.AlignCenter, self.empty_text)
        if not self.compact and hover_rect is not None and 0 <= self.hovered < n:
            self._paint_card(p, area, hover_rect, self.items[self.hovered][2])
        p.end()

    def _paint_card(self, p: QPainter, area: QRectF, bar: QRectF, text: str) -> None:
        if not text:
            return
        cx = bar.center().x()
        p.setPen(QPen(theme.qcolor("text3"), 1, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(cx, area.top()), QPointF(cx, area.bottom()))
        f = QFont(self.font())
        f.setPointSizeF(8.4)
        p.setFont(f)
        fm = p.fontMetrics()
        rows = [ln.split("\t") for ln in text.split("\n")]
        w = 24 + max(
            fm.horizontalAdvance(r[0]) + (fm.horizontalAdvance(r[1]) + 28 if len(r) > 1 else 0) for r in rows
        )
        lh = fm.height() + 4
        h = lh * len(rows) + 14
        x = cx + 12
        if x + w > self.width() - 2:
            x = cx - 12 - w
        card = QRectF(max(2.0, x), area.top() + 4, w, h)
        p.setPen(QPen(theme.qcolor("stroke_strong"), 1))
        p.setBrush(theme.qcolor("tooltip"))
        p.drawRoundedRect(card, 9, 9)
        rtl = is_rtl()
        first = Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft
        second = Qt.AlignmentFlag.AlignLeft if rtl else Qt.AlignmentFlag.AlignRight
        for k, r in enumerate(rows):
            line = QRectF(card.left() + 12, card.top() + 7 + k * lh, w - 24, lh)
            p.setPen(theme.qcolor("text" if k == 0 else "text2"))
            p.drawText(line, first | Qt.AlignmentFlag.AlignVCenter, r[0])
            if len(r) > 1:
                p.setPen(theme.qcolor("text"))
                p.drawText(line, second | Qt.AlignmentFlag.AlignVCenter, r[1])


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
        big = max(13.0, self.width() / 9.5)
        f.setPointSizeF(big)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        inner = QRectF(self.rect())
        shift = big * 0.75
        p.drawText(inner.adjusted(0, -shift, 0, -shift), Qt.AlignmentFlag.AlignCenter, self.center_text)
        f.setPointSizeF(8.2)
        f.setWeight(QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(theme.qcolor("text3"))
        p.drawText(
            inner.adjusted(0, shift + 6, 0, shift + 6), Qt.AlignmentFlag.AlignCenter, self.center_caption
        )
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
