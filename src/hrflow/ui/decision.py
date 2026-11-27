"""The woven decision preview and the confirmation seal (the prototype's ``decisionPath`` / ``decisionSeal``).

Employee review shows, under the source values, one bundle of five threads per source in that source's
colour. They cross in the middle; the bundle of the value the reviewer's answer would carry glides on to
that value (580 ms, smoothstep, then it keeps rippling), the others fall away and fade. Nothing is chosen
in advance: until an answer is picked every bundle rests on its own side and the value side says so.

The preview only ever shows what the chosen answer means. Its heading says "Pending confirmation" until
the store has recorded the decision; only then does the box show "Recorded" and the seal draw itself
(a diamond, then the tick). The seal is never shown for a decision that was not saved.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from hrflow.i18n import is_rtl, tr
from hrflow.ui import motion, probe, theme
from hrflow.ui.weave import CLOCK, Fiber, Probe, Weave

VIEW = (510.0, 100.0)
STRANDS = 5


@dataclass
class Source:
    role: str
    name: str
    tone: str
    value: str  # as recorded (compared with typed corrections)
    shown: str = ""  # as written on screen (2,400 SAR); the recorded value when empty

    @property
    def text(self) -> str:
        return self.shown or self.value


def _lanes(n: int) -> list[float]:
    """Where each source's bundle starts (prototype: 27 and 62 for two sources)."""
    if n <= 1:
        return [44.0]
    if n == 2:
        return [27.0, 62.0]
    step = 50.0 / (n - 1)
    return [19.0 + j * step for j in range(n)]


def fibers_for(sources: list[Source], chosen: set[int]) -> list[Fiber]:
    """Five threads per source; chosen bundles run on to the value, the others fall away.

    With nothing chosen each bundle settles on its own side (above or below the value line), so the
    drawing never suggests an answer the reviewer has not given.
    """
    out: list[Fiber] = []
    lanes = _lanes(len(sources))
    for j, src in enumerate(sources):
        for z in range(STRANDS):
            y = lanes[j] + z * 2
            mid = 44 + z * 2
            if j in chosen:
                end = 44.0 + z * 2
                alpha = 0.85
            elif chosen:
                end = 84.0 + z
                alpha = 0.28
            else:  # undecided: each bundle rests on its own side of the value line
                end = (12.0 + z) if lanes[j] < 44 else (84.0 + z)
                alpha = 0.5
            d = f"M10 {y:.1f} C130 {y:.1f} 120 {75 - y + z * 2:.1f} 230 {mid:.1f} S335 {end:.1f} 405 {end:.1f}"
            out.append(Fiber(d, src.tone, 1.6, alpha, living=True, order=j * STRANDS + z))
    return out


class DecisionPreview(QFrame):
    """.pathfolio: heading and state, then .pathpair (the woven paths and the value they lead to)."""

    def __init__(self, evidence: Callable[[int], probe.Evidence | None] | None = None) -> None:
        super().__init__()
        self.setObjectName("DecisionPreview")
        self.sources: list[Source] = []
        self.chosen: set[int] = set()
        self.state = "pending"
        self._evidence = evidence
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 14, 0, 0)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(12)
        self.title = QLabel(tr("decision.preview"))
        self.title.setFont(theme.ui_font(16, QFont.Weight.DemiBold))
        head.addWidget(self.title, 1)
        self.state_label = QLabel(tr("decision.pending"))
        self.state_label.setProperty("role", "small")
        head.addWidget(self.state_label, 0, Qt.AlignmentFlag.AlignBottom)
        lay.addLayout(head)
        self.pair = QFrame()
        self.pair.setObjectName("PathPair")
        self.pair.setProperty("protect", True)
        pl = QHBoxLayout(self.pair)
        pl.setContentsMargins(12, 8, 12, 8)
        pl.setSpacing(8)
        self.weave = Weave(VIEW, height=76, mirror=is_rtl(), background="surface")
        self.weave.setAccessibleName(tr("decision.preview"))
        pl.addWidget(self.weave, 1)
        side = QVBoxLayout()
        side.setSpacing(2)
        self.value_from = QLabel("")
        self.value_from.setProperty("role", "small")
        self.value_from.setWordWrap(True)
        self.value = QLabel("")
        self.value.setFont(theme.ui_font(21, QFont.Weight.Medium))
        self.value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.value.setProperty("decision_value", True)
        side.addStretch(1)
        side.addWidget(self.value_from)
        side.addWidget(self.value)
        side.addStretch(1)
        box = QWidget()
        box.setLayout(side)
        box.setMinimumWidth(110)
        box.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        pl.addWidget(box)
        lay.addWidget(self.pair)
        probe.wire_weave(self.weave, self._probe)
        self.restyle()

    def restyle(self) -> None:
        t = theme.TOKENS[theme.current()]
        end = "left" if is_rtl() else "right"
        self.setStyleSheet(
            f"QFrame#DecisionPreview {{ border: none; border-top: 1px solid {t['line']}; }}"
            f"QFrame#PathPair {{ background: {t['surface']}; border: none; border-{end}: 3px solid {t['key']}; }}"
        )

    def set_sources(self, sources: list[Source]) -> None:
        self.sources = sources
        self.chosen = set()
        self._draw(animate=False)

    def choose(self, chosen: set[int], value: str | None = None, value_from: str = "") -> None:
        """The answer now picked would carry ``chosen`` sources' value (``value`` when typed)."""
        if chosen == self.chosen and value is None:
            return
        self.chosen = set(chosen)
        self._draw(animate=True, value=value, value_from=value_from)

    def set_state(self, state: str) -> None:
        """ "pending" until saved; "recorded" or "proposed" only after the store recorded the decision."""
        self.state = state
        self.title.setText(tr("decision.preview") if state == "pending" else tr(f"decision.title.{state}"))
        self.state_label.setText(tr(f"decision.{state}"))

    def _draw(self, animate: bool, value: str | None = None, value_from: str = "") -> None:
        fibers = fibers_for(self.sources, self.chosen)
        probes = [
            Probe(f"source:{j}", s.name, d=fibers[j * STRANDS + 2].d, width=16)
            for j, s in enumerate(self.sources)
        ]
        if animate and self.weave.fibers:
            self.weave.morph_to(fibers, [], probes, ms=580)
        else:
            self.weave.set_content(fibers, [], probes)
            self.weave.reveal()
        if value is not None:
            self.value_from.setText(value_from)
            self.value.setText(value)
        elif self.chosen:
            first = min(self.chosen)
            self.value_from.setText(", ".join(self.sources[j].name for j in sorted(self.chosen)))
            self.value.setText(self.sources[first].text or "—")
        else:
            self.value_from.setText("")
            self.value.setText(tr("decision.no_value"))
        real = bool(self.chosen) or (value is not None and value_from == tr("decision.typed"))
        # a carried value reads at value size; "no value yet" stays quiet and muted
        self.value.setStyleSheet("" if real else f"color: {theme.color('muted')}; font-size: 15px;")
        if animate and not motion.reduced():
            motion.fade_in(self.value, motion.FAST)  # valueArrival

    def _probe(self, pr: object) -> probe.Evidence | None:
        key = getattr(pr, "key", "")
        if not key.startswith("source:") or self._evidence is None:
            return None
        return self._evidence(int(key.split(":")[1]))


class Seal(QWidget):
    """.motion-seal: a diamond drawn in the employee thread colour, then the tick in the key colour."""

    def __init__(self, size: int = 32) -> None:
        super().__init__()
        self.setFixedSize(size, size)
        self.setAccessibleName(tr("decision.sealed"))
        self._start = CLOCK.now()
        self._still = motion.reduced()
        self._timer: QTimer | None = None
        if not self._still:
            self._timer = QTimer(self)
            self._timer.setInterval(16)
            self._timer.timeout.connect(self._tick)
            self._timer.start()

    def _tick(self) -> None:
        if CLOCK.now() - self._start > 0.9 and self._timer is not None:
            self._timer.stop()
        self.update()

    def progress(self) -> tuple[float, float]:
        if self._still:
            return 1.0, 1.0
        t = CLOCK.now() - self._start

        def ease(x: float) -> float:  # cubic-bezier(.15,.7,.2,1), close enough
            x = max(0.0, min(1.0, x))
            return 1 - (1 - x) ** 3

        return ease(t / 0.62), ease((t - 0.2) / 0.62)

    def paintEvent(self, _e) -> None:
        a, b = self.progress()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width() / 32.0
        p.scale(s, s)
        diamond = QPainterPath(QPointF(16, 2))
        for x, y in ((30, 16), (16, 30), (2, 16), (16, 2)):
            diamond.lineTo(x, y)
        tick = QPainterPath(QPointF(9, 16))
        tick.lineTo(14, 21)
        tick.lineTo(24, 10)
        for path, frac, tone in ((diamond, a, "sec"), (tick, b, "key")):
            if frac <= 0:
                continue
            pen = QPen(theme.qcolor(tone), 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            length = path.length()
            if frac < 1:
                pen.setDashPattern([max(0.01, frac * length / 1.8), length])
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        p.end()


def seal_box(target: QWidget) -> None:
    """inkSet: the decision box settles after a recorded decision (a short fade, Full motion only)."""
    if not motion.reduced():
        motion.fade_in(target, motion.NORMAL)


_ = QRectF
