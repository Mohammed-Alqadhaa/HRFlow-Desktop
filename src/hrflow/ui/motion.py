"""Short, interruptible UI animations (Fluent-like timings) with a global reduce-motion switch.

Animations only interpolate presentation properties (width, opacity, progress value);
the state they lead to is applied immediately in logic, so motion never delays input.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

FAST = 120  # hover/press, chip state
NORMAL = 170  # fades, notifications
SLOW = 220  # panels and page transitions

_reduce = False
_mode = "full"  # Settings > Interaction motion: "full" | "reduced" | "off"


def set_mode(mode: str) -> None:
    """Full: transitions and the living weave and stars; reduced: no travelling motion, instant
    changes; off: nothing moves at all (the prototype's three interaction-motion modes)."""
    global _mode, _reduce
    _mode = mode if mode in ("full", "reduced", "off") else "full"
    _reduce = _mode != "full"
    _notify()


def mode() -> str:
    return _mode


def living() -> bool:
    """True when continuous motion (weave threads, drifting stars) may run."""
    return _mode == "full"


_listeners: list[Callable[[], None]] = []


def on_change(fn: Callable[[], None]) -> None:
    """Call ``fn`` whenever the motion mode changes (living widgets start or stop)."""
    _listeners.append(fn)


def _notify() -> None:
    for fn in list(_listeners):
        try:
            fn()
        except RuntimeError:  # a deleted widget
            _listeners.remove(fn)


def set_reduce_motion(on: bool) -> None:
    set_mode("reduced" if on else "full")


def reduced() -> bool:
    return _reduce


def _keep(owner: QObject, anim: QObject | None, key: str) -> None:
    """Stop a previous animation of the same kind and keep a reference to the new one.

    Called with ``None`` when the new state is applied at once (reduced motion), so an
    animation already under way cannot overwrite it on its next frame."""
    old = getattr(owner, key, None)
    if old is not None:
        with contextlib.suppress(RuntimeError):  # already finished and deleted
            old.stop()
    setattr(owner, key, anim)


def tween(
    owner: QObject,
    start: Any,
    end: Any,
    ms: int,
    on_value: Callable[[Any], None],
    on_done: Callable[[], None] | None = None,
    key: str = "_hrflow_tween",
    easing: QEasingCurve.Type = QEasingCurve.Type.OutCubic,
) -> QVariantAnimation | None:
    """Animate a value from ``start`` to ``end`` calling ``on_value`` on every frame."""
    if _reduce or ms <= 0:
        _keep(owner, None, key)
        on_value(end)
        if on_done:
            on_done()
        return None
    anim = QVariantAnimation(owner)
    anim.setStartValue(start)
    anim.setEndValue(end)
    anim.setDuration(ms)
    anim.setEasingCurve(easing)
    anim.valueChanged.connect(on_value)
    if on_done:
        anim.finished.connect(on_done)
    _keep(owner, anim, key)
    anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)
    return anim


def animate_width(
    widget: QWidget, end: int, ms: int = SLOW, on_done: Callable[[], None] | None = None
) -> None:
    start = widget.width() if widget.isVisible() else widget.maximumWidth()

    def apply(v: Any) -> None:
        widget.setFixedWidth(int(v))

    tween(widget, int(start), int(end), ms, apply, on_done, key="_hrflow_width")


def fade_in(widget: QWidget, ms: int = NORMAL) -> None:
    """Fade a widget in; the opacity effect is removed afterwards (no lasting render cost)."""
    if _reduce:
        _keep(widget, None, "_hrflow_fade")
        widget.setGraphicsEffect(None)  # type: ignore[arg-type]
        return
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setDuration(ms)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def done() -> None:
        if widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)  # type: ignore[arg-type]

    anim.finished.connect(done)
    _keep(widget, anim, "_hrflow_fade")
    anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)


def fade_out(widget: QWidget, ms: int = NORMAL, on_done: Callable[[], None] | None = None) -> None:
    if _reduce:
        _keep(widget, None, "_hrflow_fade")
        widget.setGraphicsEffect(None)  # type: ignore[arg-type]
        widget.hide()
        if on_done:
            on_done()
        return
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(1.0)
    widget.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setStartValue(1.0)
    anim.setEndValue(0.0)
    anim.setDuration(ms)

    def done() -> None:
        widget.hide()
        widget.setGraphicsEffect(None)  # type: ignore[arg-type]
        if on_done:
            on_done()

    anim.finished.connect(done)
    _keep(widget, anim, "_hrflow_fade")
    anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)


def scroll_to(area: Any, value: int, ms: int = SLOW) -> None:
    """Glide a scroll area's vertical position to ``value`` (a jump when motion is reduced)."""
    bar = area.verticalScrollBar()
    end = max(bar.minimum(), min(int(value), bar.maximum()))
    if end == bar.value():
        stop_scroll(area)  # already there: a glide still under way would carry it off
        return
    tween(bar, bar.value(), end, ms, lambda v: bar.setValue(int(v)), key="_hrflow_scroll")


def stop_scroll(area: Any) -> None:
    """Stop a glide started by :func:`scroll_to` (an error must come into view at once)."""
    anim = getattr(area.verticalScrollBar(), "_hrflow_scroll", None)
    if anim is not None:
        with contextlib.suppress(RuntimeError):  # already finished and deleted
            anim.stop()


def progress_to(bar: QWidget, value: int, ms: int = FAST) -> None:
    """Smoothly move a QProgressBar to ``value`` (0-100)."""
    current = bar.value()  # type: ignore[attr-defined]
    if value < current or _reduce:
        _keep(bar, None, "_hrflow_progress")  # a reset must not be pushed back up by the last tween
        bar.setValue(value)  # type: ignore[attr-defined]
        return
    tween(bar, current, value, ms, lambda v: bar.setValue(int(v)), key="_hrflow_progress")  # type: ignore[attr-defined]


ENTRANCE = 250  # page content arriving (Fluent's ControlNormalAnimationDuration)


def slide_fade_in(widget: QWidget, delay: int = 0, dy: int = 6, ms: int = ENTRANCE) -> None:
    """Fade a widget in while it rises ``dy`` px into place (after an optional delay)."""
    if _reduce:
        _settle(widget)
        widget.setGraphicsEffect(None)  # type: ignore[arg-type]
        return
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)

    def start() -> None:
        with contextlib.suppress(RuntimeError):  # widget deleted before the delay elapsed
            _settle(widget)  # an entrance cut short would otherwise leave its offset as "in place"
            final = widget.pos()
            widget._hrflow_enter_to = final  # type: ignore[attr-defined]
            group = QParallelAnimationGroup(widget)
            fade = QPropertyAnimation(effect, b"opacity")
            fade.setStartValue(0.0)
            fade.setEndValue(1.0)
            fade.setDuration(ms)
            fade.setEasingCurve(QEasingCurve.Type.OutCubic)
            group.addAnimation(fade)
            if dy:
                rise = QPropertyAnimation(widget, b"pos")
                rise.setStartValue(QPoint(final.x(), final.y() + dy))
                rise.setEndValue(final)
                rise.setDuration(ms)
                rise.setEasingCurve(QEasingCurve.Type.OutCubic)
                group.addAnimation(rise)

            def done() -> None:
                with contextlib.suppress(RuntimeError):
                    widget._hrflow_enter_to = None  # type: ignore[attr-defined]
                    if widget.graphicsEffect() is effect:
                        widget.setGraphicsEffect(None)  # type: ignore[arg-type]
                    parent = widget.parentWidget()
                    parent_layout = parent.layout() if parent is not None else None
                    if parent_layout is not None:
                        parent_layout.invalidate()

            group.finished.connect(done)
            _keep(widget, group, "_hrflow_enter")
            group.start(QParallelAnimationGroup.DeletionPolicy.DeleteWhenStopped)

    if delay > 0:
        QTimer.singleShot(delay, widget, start)
    else:
        start()


def _settle(widget: QWidget) -> None:
    """Stop an entrance under way and put the widget back where it was rising to."""
    _keep(widget, None, "_hrflow_enter")
    final = getattr(widget, "_hrflow_enter_to", None)
    if final is not None:
        widget._hrflow_enter_to = None  # type: ignore[attr-defined]
        widget.move(final)


def enter(widgets: list[QWidget], dy: int = 6) -> None:
    """New content arrives as one piece: a short fade with a small rise, all at once.

    Not a cascade (each block a beat after the last) and no counting figures: those were
    presentation effects that made the reader wait. Fluent moves a page in as a unit."""
    for w in widgets:
        slide_fade_in(w, 0, dy)


class HoverProgress(QObject):
    """A 0..1 value that eases towards 1 on hover/press and back to 0, repainting its widget.

    Painted components use it for soft hover lighting and lift without style-sheet churn.
    """

    def __init__(self, widget: QWidget, ms: int = 140) -> None:
        super().__init__(widget)
        self.widget = widget
        self.ms = ms
        self.value = 0.0

    def _set(self, v: Any) -> None:
        self.value = float(v)
        self.widget.update()

    def to(self, target: float) -> None:
        tween(
            self,
            self.value,
            float(target),
            self.ms,
            self._set,
            key="_hrflow_hover",
            easing=QEasingCurve.Type.OutCubic,
        )
