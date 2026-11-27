"""The living weave: woven charts whose threads move continuously (the Selvedge prototype's silk).

A ``Weave`` widget draws threads (``Fiber``) given as path strings in a view box, plus static marks
(text, dots, rules). Threads with curves ripple like the prototype's ``setLivingWeave``: 24 frames
per thread from ``svgpath.wave``, interpolated on one shared clock (36 frames a second at most), each
colour group with its own period, both endpoints fixed so labels never move. The motion runs only
while the weave is on screen and Settings > Interaction motion is Full; Reduced and Off draw it still.

Hover targets (``Probe``) are tested against the resting geometry, so they stay put while the
threads move; the keyboard reaches the same targets (Tab into the chart, arrows, Enter to pin,
Escape to close). What a target says comes from the screen that built the chart, from real data.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QFont,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from hrflow.ui import motion, svgpath, theme

FPS = 36  # silkTick paints at most 36 times a second
FRAMES = 24


class _Clock:
    """One timer for every living drawing; it stops when nothing visible needs it."""

    def __init__(self) -> None:
        self.timer: QTimer | None = None
        self.clients: set[QWidget] = set()
        self.origin = time.monotonic()
        self.cost_ms = 0.0  # moving average of the paint time of one tick (all visible weaves)
        self._tick_cost = 0.0

    def note_paint(self, ms: float) -> None:
        self._tick_cost += ms

    def interval(self) -> int:
        """36 fps at most (silkTick); when frames are dear (a slow CPU, a large scaled window), slow the
        ripple down rather than the window: the loop always keeps at least 40 % of the time."""
        return int(min(250, max(1000 / FPS, self.cost_ms * 1.7)))

    def now(self) -> float:
        return time.monotonic() - self.origin

    def add(self, w: QWidget) -> None:
        self.clients.add(w)
        self._ensure()

    def remove(self, w: QWidget) -> None:
        self.clients.discard(w)

    def _ensure(self) -> None:
        if self.timer is None:
            self.timer = QTimer()
            self.timer.setTimerType(Qt.TimerType.PreciseTimer)
            self.timer.timeout.connect(self._tick)
        if not self.timer.isActive() and self.clients and motion.living():
            self.timer.start(self.interval())

    def _tick(self) -> None:
        if self._tick_cost:
            self.cost_ms = self.cost_ms * 0.8 + self._tick_cost * 0.2 if self.cost_ms else self._tick_cost
            self._tick_cost = 0.0
            if self.timer is not None and abs(self.timer.interval() - self.interval()) > 3:
                self.timer.setInterval(self.interval())
        alive = False
        for w in list(self.clients):
            try:
                if w.wants_frame():  # type: ignore[attr-defined]
                    w.update()
                    alive = True
            except RuntimeError:  # deleted underneath us
                self.clients.discard(w)
        if (not alive or not motion.living()) and self.timer is not None:
            self.timer.stop()

    def wake(self) -> None:
        self._ensure()


CLOCK = _Clock()
motion.on_change(CLOCK.wake)


def on_screen(w: QWidget) -> bool:
    """Visible, in a shown window, and not scrolled out of view."""
    if not w.isVisible():
        return False
    win = w.window()
    if win is None or win.isMinimized():
        return False
    return not w.visibleRegion().isEmpty()


@dataclass
class Fiber:
    d: str
    tone: str  # a theme token ("sec", "iris", "gold", "key", ...) or "#rrggbb"
    width: float = 1.2
    opacity: float = 1.0
    living: bool = True  # ripples when the weave lives
    tracer: bool = False  # a short travelling light along it (silk-light / shuttle)
    dash: tuple[float, float] | None = None
    order: int = 0  # reveal stagger index (--j)
    key_thread: bool = False  # re-enters alone when the data changes (delta-chart)
    cycle: float | None = None  # seconds per pass of the travelling light (a tool plate's tempo)
    # filled in by the weave
    path: svgpath.Path | None = None
    frames: list[list[float]] = field(default_factory=list)
    group: int = 0
    strand: int = 0
    period: float = 7.6
    morph_from: list[float] | None = None  # resting numbers this thread morphs away from
    morph_alpha: float | None = None


@dataclass
class Mark:
    """Static drawing: ``kind`` is "text", "dot", "rule", "rect", "knot" (filled, ringed in the
    surface colour) or "hollow" (surface filled, ringed in the tone): the prototype's .knot / .hollow."""

    kind: str
    x: float
    y: float
    text: str = ""
    tone: str = "muted"
    size: float = 13.0
    anchor: str = "middle"  # start | middle | end (in view-box direction)
    x2: float = 0.0
    y2: float = 0.0
    weight: int = 400
    opacity: float = 1.0
    dash: tuple[float, float] | None = None
    radius: float = 0.8
    mono: bool = False


@dataclass
class Probe:
    """A hover target: a thread (``d`` with ``width``) or a box, and what it says."""

    key: str
    label: str
    d: str = ""
    width: float = 12.0
    rect: tuple[float, float, float, float] | None = None
    shape: QPainterPath | None = None


class Weave(QWidget):
    """Draws fibers and marks inside a view box (preserveAspectRatio "xMidYMid meet")."""

    probe_hovered = Signal(object, QRectF)  # Probe or None, rect in widget coordinates
    probe_pinned = Signal(object, QRectF)
    probe_left = Signal()

    def __init__(
        self,
        view: tuple[float, float],
        height: int | None = None,
        mirror: bool = False,
        parent: QWidget | None = None,
        background: str | None = None,
        amplitude: float | None = None,
        aspect: str = "meet",
    ) -> None:
        super().__init__(parent)
        self.vw, self.vh = view
        self.mirror = mirror  # right-to-left: x -> vw - x (labels stay readable)
        self.background = background
        self.aspect = aspect
        self.fibers: list[Fiber] = []
        self.marks: list[Mark] = []
        self.probes: list[Probe] = []
        self.amplitude = amplitude if amplitude is not None else min(11.0, max(3.2, self.vw * 0.011))
        self._born = 0.0
        self._reveal_start: float | None = None
        self._reveal_keys_only = False
        self._reveal_ms = 1450.0
        self._morph_start: float | None = None
        self._morph_ms = 580.0
        self._active: Probe | None = None
        self._pinned = False
        self._kb_index = -1
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if background:  # it paints its own ground: Qt need not repaint the page behind every frame
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self._layers: tuple[tuple, QPixmap, QPixmap] | None = None
        self._version = 0
        # on a slow machine (frames above 45 ms) the background threads rest in the cached layer and only
        # the exception threads keep rippling, so the window stays responsive; back to all at 18 ms
        self._lite = False
        if height:
            self.setFixedHeight(height)

    # -------------------------------------------------------------------------------- content
    def set_content(self, fibers: list[Fiber], marks: list[Mark], probes: list[Probe] | None = None) -> None:
        self.fibers = fibers
        self.marks = marks
        self.probes = probes or []
        groups: dict[str, list[int]] = {}
        for f in self.fibers:
            if self.mirror:
                f.d = _mirror_d(f.d, self.vw)
            f.path = svgpath.parse(f.d)
            if f.living and "C" in f.d.upper() and f.path.pairs_only:
                lane = groups.setdefault(f.tone, [len(groups), 0])
                f.group, f.strand = lane[0], lane[1]
                lane[1] += 1
                f.period = 7.6 + f.group * 1.31
                f.frames = [
                    svgpath.wave(f.path, j * 2 * math.pi / FRAMES, f.group, f.strand, self.amplitude)
                    for j in range(FRAMES)
                ]
            else:
                f.frames = []
        if self.mirror:
            for m in self.marks:
                m.x = self.vw - m.x
                if m.kind == "rule":
                    m.x2 = self.vw - m.x2
                if m.kind == "rect":
                    m.x = m.x - m.x2
                m.anchor = {"start": "end", "end": "start"}.get(m.anchor, m.anchor)
            for p in self.probes:
                if p.d:
                    p.d = _mirror_d(p.d, self.vw)
                if p.rect:
                    x, y, w, h = p.rect
                    p.rect = (self.vw - x - w, y, w, h)
        for p in self.probes:
            if p.d:
                stroker = QPainterPathStroker()
                stroker.setWidth(p.width)
                stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.shape = stroker.createStroke(svgpath.to_qpath(svgpath.parse(p.d)))
            elif p.rect:
                s = QPainterPath()
                s.addRect(QRectF(*p.rect))
                p.shape = s
        self._born = CLOCK.now()
        self._active = None
        self._pinned = False
        self._kb_index = -1
        self._version += 1
        self._layers = None
        CLOCK.add(self)
        self.update()

    def reveal(self, keys_only: bool = False, ms: float | None = None) -> None:
        """Draw the threads in (loomArrival), or only the exception threads (delta-chart).

        ``ms`` sets the length (a tool plate's threadTrace is 0.64 s)."""
        if motion.reduced():
            self._reveal_start = None
            return
        self._reveal_start = CLOCK.now()
        self._reveal_keys_only = keys_only
        self._reveal_ms = ms if ms is not None else 480.0 if keys_only else 1450.0
        CLOCK.add(self)

    def morph_to(
        self, fibers: list[Fiber], marks: list[Mark], probes: list[Probe] | None = None, ms: float = 580.0
    ) -> None:
        """Replace the drawing, each thread gliding from where it rests now to its new course.

        The prototype's chooseSource: 580 ms with smoothstep easing, opacity blended too, then the
        threads go on rippling. Threads are matched by position and must share their path commands;
        any that do not simply appear in their new place. Reduced and Off motion jump straight there.
        """
        before = [(f.path.nums if f.path is not None else None, f.opacity) for f in self.fibers]
        self.set_content(fibers, marks, probes)
        if motion.reduced():
            return
        for f, (nums, alpha) in zip(self.fibers, before, strict=False):
            if nums is not None and f.path is not None and len(nums) == len(f.path.nums):
                f.morph_from = list(nums)
                f.morph_alpha = alpha
        self._morph_start = CLOCK.now()
        self._morph_ms = ms
        CLOCK.add(self)

    def _morph_u(self, now: float) -> float | None:
        if self._morph_start is None:
            return None
        t = (now - self._morph_start) * 1000.0 / self._morph_ms
        if t >= 1.0:
            self._morph_start = None
            self._born = now  # the ripple blends in from the settled course (380 ms)
            for f in self.fibers:
                f.morph_from = None
                f.morph_alpha = None
            return None
        t = max(0.0, t)
        return t * t * (3 - 2 * t)

    # -------------------------------------------------------------------------------- clock
    def wants_frame(self) -> bool:
        if not on_screen(self):
            return False
        if self._reveal_start is not None or self._morph_start is not None:
            return True
        return motion.living() and any(f.frames or f.tracer for f in self.fibers)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        CLOCK.add(self)

    def hideEvent(self, e) -> None:
        super().hideEvent(e)
        CLOCK.remove(self)

    # -------------------------------------------------------------------------------- geometry
    def _box(self) -> tuple[float, float, float]:
        """Scale and offsets that fit the view box in the widget."""
        w, h = self.width(), self.height()
        if self.aspect == "stretch":
            return (w / self.vw, 0.0, 0.0)
        s = min(w / self.vw, h / self.vh) if self.vw and self.vh else 1.0
        return (s, (w - self.vw * s) / 2, (h - self.vh * s) / 2)

    def map_rect(self, r: QRectF) -> QRectF:
        s, ox, oy = self._box()
        sy = self.height() / self.vh if self.aspect == "stretch" else s
        return QRectF(ox + r.x() * s, oy + r.y() * sy, r.width() * s, r.height() * sy)

    def _to_view(self, p: QPointF) -> QPointF:
        s, ox, oy = self._box()
        sy = self.height() / self.vh if self.aspect == "stretch" else s
        return QPointF((p.x() - ox) / s, (p.y() - oy) / sy)

    # -------------------------------------------------------------------------------- painting
    def _nums(self, f: Fiber, now: float) -> list[float]:
        assert f.path is not None
        u = self._morph_u(now) if f.morph_from is not None else None
        if u is not None and f.morph_from is not None:
            return [a + (b - a) * u for a, b in zip(f.morph_from, f.path.nums, strict=False)]
        if not f.frames or not motion.living():
            return f.path.nums
        pos = ((now / f.period) % 1.0) * FRAMES
        k = int(pos) % FRAMES
        w = pos - math.floor(pos)
        a, b = f.frames[k], f.frames[(k + 1) % FRAMES]
        mix = min(1.0, max(0.0, (now - self._born) / 0.38))
        rest = f.path.nums
        return [r + (ai + (bi - ai) * w - r) * mix for r, ai, bi in zip(rest, a, b, strict=False)]

    def _static(self, f: Fiber) -> bool:
        """A thread that does not move between frames (no ripple, no light, not gliding)."""
        if f.morph_from is not None:
            return False
        if self._lite and not f.key_thread and any(x.key_thread for x in self.fibers):
            return True  # slow machine: the background weave rests, the exceptions keep moving
        return not f.frames and not f.tracer

    def _layer_pixmaps(self, s: float, sy: float, ox: float, oy: float) -> tuple[QPixmap, QPixmap]:
        """The ground, rules, dots and still threads (below) and the labels (above), drawn once."""
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr, theme.current(), theme.finish(), self._version, self._lite)
        if self._layers is not None and self._layers[0] == key:
            return self._layers[1], self._layers[2]
        size = self.size() * dpr
        below, above = QPixmap(size), QPixmap(size)
        for pm in (below, above):
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(below)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.background:
            p.fillRect(self.rect(), theme.qcolor(self.background))
        p.translate(ox, oy)
        p.scale(s, sy)
        for m in self.marks:
            if m.kind != "text":
                self._paint_mark(p, m)
        for f in self.fibers:
            if self._static(f):
                self._paint_fiber(p, f, 0.0, None)
        p.end()
        p = QPainter(above)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(ox, oy)
        p.scale(s, sy)
        for m in self.marks:
            if m.kind == "text":
                self._paint_mark(p, m)
        p.end()
        self._layers = (key, below, above)
        return below, above

    def paintEvent(self, e: QPaintEvent) -> None:
        started = time.perf_counter()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s, ox, oy = self._box()
        sy = self.height() / self.vh if self.aspect == "stretch" else s
        now = CLOCK.now()
        reveal = None
        if self._reveal_start is not None:
            reveal = (now - self._reveal_start) * 1000.0
            if reveal > self._reveal_ms + 600:
                self._reveal_start = None
                reveal = None
        if reveal is None and self._morph_start is None:
            # steady state: the still layers come from the cache, only moving threads are drawn
            below, above = self._layer_pixmaps(s, sy, ox, oy)
            p.drawPixmap(0, 0, below)
            p.translate(ox, oy)
            p.scale(s, sy)
            for f in self.fibers:
                if not self._static(f):
                    self._paint_fiber(p, f, now, None)
            p.resetTransform()
            p.drawPixmap(0, 0, above)
            p.translate(ox, oy)
            p.scale(s, sy)
        else:
            if self.background:
                p.fillRect(self.rect(), theme.qcolor(self.background))
            p.translate(ox, oy)
            p.scale(s, sy)
            for m in self.marks:
                if m.kind != "text":
                    self._paint_mark(p, m)
            for f in self.fibers:
                self._paint_fiber(p, f, now, reveal)
            for m in self.marks:
                if m.kind == "text":
                    self._paint_mark(p, m)
        if self._active is not None and self._active.shape is not None:
            p.setPen(Qt.PenStyle.NoPen)
            c = theme.qcolor("key")
            c.setAlphaF(0.22)
            p.setBrush(c)
            p.drawPath(self._active.shape)
        if self.hasFocus() and self._kb_index < 0:
            pen = QPen(theme.qcolor("key"), 1.5 / max(s, 0.01))
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(1, 1, self.vw - 2, self.vh - 2))
        p.end()
        CLOCK.note_paint((time.perf_counter() - started) * 1000.0)
        lite = self._lite
        if not lite and CLOCK.cost_ms > 45:
            lite = True
        elif lite and CLOCK.cost_ms < 18:
            lite = False
        if lite != self._lite:
            self._lite = lite
            self._layers = None

    def _paint_fiber(self, p: QPainter, f: Fiber, now: float, reveal: float | None) -> None:
        nums = self._nums(f, now)
        path = svgpath.to_qpath(f.path.with_nums(nums))  # type: ignore[union-attr]
        c = theme.qcolor(f.tone)
        alpha = f.opacity
        if f.morph_alpha is not None and self._morph_start is not None:
            t = max(0.0, min(1.0, (now - self._morph_start) * 1000.0 / self._morph_ms))
            alpha = f.morph_alpha + (f.opacity - f.morph_alpha) * t * t * (3 - 2 * t)
        clip = None
        if reveal is not None and (not self._reveal_keys_only or f.key_thread):
            delay = f.order * (4.0 if self._reveal_keys_only else 9.0)
            t = max(0.0, min(1.0, (reveal - delay) / self._reveal_ms))
            eased = 1 - (1 - t) ** 3
            if t <= 0:
                return
            if not self._reveal_keys_only:
                alpha *= min(1.0, t / 0.35 * 0.65) if t < 0.35 else 0.65 + 0.35 * (t - 0.35) / 0.65
            box = path.boundingRect()
            if self.mirror:
                clip = QRectF(
                    box.right() - box.width() * eased - 2, -50, box.width() * eased + 4, self.vh + 100
                )
            else:
                clip = QRectF(box.left() - 2, -50, box.width() * eased + 4, self.vh + 100)
        c.setAlphaF(max(0.0, min(1.0, alpha)))
        pen = QPen(c, f.width)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        if f.dash:
            pen.setDashPattern([f.dash[0] / f.width, f.dash[1] / f.width])
        p.save()
        if clip is not None:
            p.setClipRect(clip)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        if f.tracer and motion.living():
            length = path.length()
            if length > 1:
                travel = f.cycle if f.cycle else 5.0 + f.order * 0.37
                prog = ((now / travel) + f.order * 0.11) % 1.0
                lc = theme.qcolor("text")
                lc.setAlphaF(0.55)
                lpen = QPen(lc, f.width * 1.25)
                lpen.setCapStyle(Qt.PenCapStyle.RoundCap)
                seg = 0.065 * length
                lpen.setDashPattern([seg / lpen.widthF(), (length - seg) / lpen.widthF()])
                lpen.setDashOffset(-(prog * length) / lpen.widthF())
                p.setPen(lpen)
                p.drawPath(path)
        p.restore()

    def _paint_mark(self, p: QPainter, m: Mark) -> None:
        c = theme.qcolor(m.tone)
        c.setAlphaF(m.opacity)
        if m.kind == "dot":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(m.x, m.y), m.radius, m.radius)
        elif m.kind in ("knot", "hollow"):
            ground = theme.qcolor(self.background or "surface")
            ring = QPen(ground if m.kind == "knot" else c, 1.35)
            p.setPen(ring)
            p.setBrush(c if m.kind == "knot" else ground)
            p.drawEllipse(QPointF(m.x, m.y), m.radius, m.radius)
        elif m.kind == "rule":
            pen = QPen(c, 1.0)
            if m.dash:
                pen.setDashPattern(list(m.dash))
            p.setPen(pen)
            p.drawLine(QPointF(m.x, m.y), QPointF(m.x2, m.y2))
        elif m.kind == "rect":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRect(QRectF(m.x, m.y, m.x2, m.y2))
        elif m.kind == "text":
            f = theme.mono_font(m.size) if m.mono else theme.ui_font(m.size)
            f.setPointSizeF(m.size * 0.75)  # view-box units; the painter scale does the rest
            f.setWeight(QFont.Weight(m.weight))
            p.setFont(f)
            p.setPen(c)
            fm = p.fontMetrics()
            w = fm.horizontalAdvance(m.text)
            x = m.x - (w / 2 if m.anchor == "middle" else w if m.anchor == "end" else 0)
            p.drawText(QPointF(x, m.y), m.text)

    # -------------------------------------------------------------------------------- probes
    def _probe_at(self, pos: QPointF) -> Probe | None:
        v = self._to_view(pos)
        for pr in reversed(self.probes):  # later targets sit on top
            if pr.shape is not None and pr.shape.contains(v):
                return pr
        return None

    def probe_rect(self, pr: Probe) -> QRectF:
        if pr.shape is None:
            return QRectF(self.rect())
        return self.map_rect(pr.shape.boundingRect())

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        pr = self._probe_at(e.position())
        self.setCursor(Qt.CursorShape.PointingHandCursor if pr else Qt.CursorShape.ArrowCursor)
        if self._pinned:
            return
        if pr is not self._active:
            self._active = pr
            self.update()
            if pr is None:
                self.probe_left.emit()
            else:
                self.probe_hovered.emit(pr, self.probe_rect(pr))

    def leaveEvent(self, e) -> None:
        if not self._pinned and self._active is not None:
            self._active = None
            self.update()
            self.probe_left.emit()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        pr = self._probe_at(e.position())
        if pr is not None:
            self._active = pr
            self._pinned = True
            self.update()
            self.probe_pinned.emit(pr, self.probe_rect(pr))
        elif self._pinned:
            self.unpin()
            self.probe_left.emit()

    def unpin(self) -> None:
        self._pinned = False
        self._active = None
        self.update()

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if not self.probes:
            super().keyPressEvent(e)
            return
        k = e.key()
        forward = (Qt.Key.Key_Right, Qt.Key.Key_Down)
        back = (Qt.Key.Key_Left, Qt.Key.Key_Up)
        if k in forward + back:
            step = 1 if k in forward else -1
            if self.mirror and k in (Qt.Key.Key_Right, Qt.Key.Key_Left):
                step = -step
            self._kb_index = (self._kb_index + step) % len(self.probes)
            pr = self.probes[self._kb_index]
            self._active = pr
            self._pinned = False
            self.update()
            self.probe_hovered.emit(pr, self.probe_rect(pr))
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self._active is not None:
            self._pinned = True
            self.probe_pinned.emit(self._active, self.probe_rect(self._active))
        elif k == Qt.Key.Key_Escape and self._active is not None:
            self.unpin()
            self._kb_index = -1
            self.probe_left.emit()
        else:
            super().keyPressEvent(e)

    def focusOutEvent(self, e: QFocusEvent) -> None:
        super().focusOutEvent(e)
        if not self._pinned:
            self._kb_index = -1
            if self._active is not None:
                self._active = None
                self.probe_left.emit()
        self.update()

    def focusInEvent(self, e: QFocusEvent) -> None:
        super().focusInEvent(e)
        self.update()


def _mirror_d(d: str, vw: float) -> str:
    """Mirror a path horizontally: absolute x -> vw - x, relative dx -> -dx."""
    path = svgpath.parse(d)
    nums = list(path.nums)
    k = 0
    for _c, n in path.cmds:
        for j in range(0, n, 2):
            nums[k + j] = vw - nums[k + j]
        k += n
    return _serialise(path.with_nums(nums))


def _serialise(path: svgpath.Path) -> str:
    out = []
    k = 0
    for c, n in path.cmds:
        out.append(c + " ".join(f"{v:.2f}" for v in path.nums[k : k + n]))
        k += n
    return " ".join(out)


def color_of(tone: str) -> QColor:
    return theme.qcolor(tone)


Builder = Callable[[], tuple[list[Fiber], list[Mark], list[Probe]]]
