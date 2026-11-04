"""Short, interruptible UI animations (Fluent-like timings) with a global reduce-motion switch.

Animations only interpolate presentation properties (width, opacity, progress value);
the state they lead to is applied immediately in logic, so motion never delays input.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, QVariantAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

FAST = 100  # hover/press, chip state
NORMAL = 170  # fades, notifications
SLOW = 220  # panels and page transitions

_reduce = False


def set_reduce_motion(on: bool) -> None:
    global _reduce
    _reduce = bool(on)


def reduced() -> bool:
    return _reduce


def _keep(owner: QObject, anim: QObject, key: str) -> None:
    """Stop a previous animation of the same kind and keep a reference to the new one."""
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


def progress_to(bar: QWidget, value: int, ms: int = FAST) -> None:
    """Smoothly move a QProgressBar to ``value`` (0-100)."""
    current = bar.value()  # type: ignore[attr-defined]
    if value < current or _reduce:
        bar.setValue(value)  # type: ignore[attr-defined]
        return
    tween(bar, current, value, ms, lambda v: bar.setValue(int(v)), key="_hrflow_progress")  # type: ignore[attr-defined]
