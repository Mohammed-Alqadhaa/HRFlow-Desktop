"""Progress reporting and cooperative cancellation for long-running operations."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable


class Cancelled(Exception):
    """Raised inside a worker when the user cancelled the operation."""


class Progress:
    """Passed into engine functions. Engines call :meth:`update` periodically.

    ``update`` raises :class:`Cancelled` when cancellation was requested, so an
    engine never needs to check a flag explicitly between steps.
    """

    def __init__(
        self,
        callback: Callable[[float, str], None] | None = None,
        cancel_event: threading.Event | None = None,
        min_interval: float = 0.05,
    ) -> None:
        self._callback = callback
        self._cancel = cancel_event or threading.Event()
        self._min_interval = min_interval
        self._last = 0.0
        self._lo = 0.0
        self._hi = 1.0

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def check(self) -> None:
        if self._cancel.is_set():
            raise Cancelled()

    def update(self, fraction: float, stage: str = "", force: bool = False) -> None:
        self.check()
        if self._callback is None:
            return
        now = time.monotonic()
        if not force and now - self._last < self._min_interval and fraction < 1.0:
            return
        self._last = now
        fraction = min(max(fraction, 0.0), 1.0)
        self._callback(self._lo + (self._hi - self._lo) * fraction, stage)

    def sub(self, lo: float, hi: float) -> Progress:
        """A child reporter mapping 0..1 onto ``lo..hi`` of this reporter's range."""
        child = Progress(self._callback, self._cancel, self._min_interval)
        span = self._hi - self._lo
        child._lo = self._lo + span * lo
        child._hi = self._lo + span * hi
        return child


NULL_PROGRESS = Progress()
