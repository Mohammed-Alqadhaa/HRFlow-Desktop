"""Workspace stars: small crystalline points that appear, drift a little and fade (the prototype's
``airspace``). They sit only in empty bands (the chrome bar, chart header strips, theme previews),
never over figures, tables or controls, and they ignore the mouse.

Settings > Workspace stars: "soft" (drifting), "static" (still points) or "off". Interaction motion
Reduced or Off also keeps them still. Each star lives 3.2-8.7 s, peaks at 28-63 % opacity, then a
new one is born somewhere else: the field never repeats and never resets visibly.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from hrflow.ui import motion, theme
from hrflow.ui.weave import CLOCK, on_screen

_mode = "soft"


def set_mode(mode: str) -> None:
    global _mode
    _mode = mode if mode in ("soft", "static", "off") else "soft"
    CLOCK.wake()


def mode() -> str:
    return _mode


@dataclass
class _Star:
    x: float  # 0-0.98 of the width
    y: float  # 0.08-0.84 of the height
    size: float
    alpha: float
    dx: float
    dy: float
    born: float
    duration: float


def _ease(t: float) -> float:
    """CSS ease-in-out, close enough for a fading point."""
    return t * t * (3 - 2 * t)


class StarField(QWidget):
    def __init__(
        self, count: int = 4, ink: str = "text", parent: QWidget | None = None, ground: str | None = None
    ) -> None:
        super().__init__(parent)
        self.count = count
        self.ink = ink
        self.ground = ground  # the band's own colour: painted here so twinkling never repaints the band
        self.rng = random.Random()
        self.stars: list[_Star] = []
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if ground:
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        else:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(24)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        now = CLOCK.now()
        for _ in range(count):
            self.stars.append(self._spawn(now, stagger=True))

    def _spawn(self, now: float, stagger: bool) -> _Star:
        r = self.rng
        delay = r.random() * 1.8 if stagger else 0.2 + r.random() * 1.5
        return _Star(
            x=r.random() * 0.98,
            y=0.08 + r.random() * 0.76,
            size=1.1 + r.random() * 2.4,
            alpha=0.28 + r.random() * 0.35,
            dx=(r.random() - 0.5) * 9,
            dy=(r.random() - 0.5) * 4,
            born=now + delay,
            duration=3.2 + r.random() * 5.5,
        )

    def set_count(self, n: int) -> None:
        """Change how many stars live here (0 = an empty band that still keeps its place)."""
        now = CLOCK.now()
        self.count = max(0, n)
        self.stars = self.stars[: self.count]
        while len(self.stars) < self.count:
            self.stars.append(self._spawn(now, stagger=True))
        self.update()

    def wants_frame(self) -> bool:
        return bool(self.stars) and _mode == "soft" and motion.living() and on_screen(self)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        CLOCK.add(self)

    def hideEvent(self, e) -> None:
        super().hideEvent(e)
        CLOCK.remove(self)

    def paintEvent(self, e: QPaintEvent) -> None:
        if self.ground:
            q = QPainter(self)
            q.fillRect(self.rect(), theme.qcolor(self.ground))
            q.end()
        if _mode == "off" or self.width() < 4:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        base = theme.qcolor(self.ink)
        still = _mode == "static" or not motion.living()
        now = CLOCK.now()
        w, h = self.width(), self.height()
        for i, s in enumerate(self.stars):
            if still:
                a, ox, oy, sc = s.alpha * 0.62, 0.0, 0.0, 1.0
            else:
                t = (now - s.born) / s.duration
                if t >= 1:
                    self.stars[i] = s = self._spawn(now, stagger=False)
                    continue
                if t < 0:
                    continue
                if t < 0.45:
                    k = _ease(t / 0.45)
                    a, ox, oy, sc = s.alpha * k, s.dx * 0.45 * k, s.dy * 0.45 * k, 0.6 + 0.4 * k
                else:
                    k = _ease((t - 0.45) / 0.55)
                    a = s.alpha * (1 - k)
                    ox = s.dx * (0.45 + 0.55 * k)
                    oy = s.dy * (0.45 + 0.55 * k)
                    sc = 1.0 - 0.28 * k
            c = base
            c.setAlphaF(max(0.0, min(1.0, a)))
            p.setBrush(c)
            size = s.size * sc
            cx = s.x * w + ox + size / 2
            cy = s.y * h + oy + size / 2
            p.save()
            p.translate(QPointF(cx, cy))
            p.rotate(45)
            p.drawRect(QRectF(-size / 2, -size / 2, size, size))
            p.restore()
        p.end()
