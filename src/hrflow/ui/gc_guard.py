"""Python's garbage collector runs only on the GUI thread once background work starts.

Python collects reference cycles on whichever thread happens to allocate at the wrong moment. If
that is a worker thread and the cycle holds a closed window or another Qt object, Qt destroys the
object off the GUI thread and the process crashes ("Windows fatal exception: access violation",
seen in CI while a package was being written). So automatic collection is switched off and a timer
on the GUI thread collects with the same thresholds Python would use.
"""

from __future__ import annotations

import gc
import threading

from PySide6.QtCore import QCoreApplication, QObject, QTimer

INTERVAL_MS = 500


class _Collector(QObject):
    def __init__(self, app: QCoreApplication) -> None:
        super().__init__(app)
        self.thresholds = gc.get_threshold()
        gc.disable()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.collect_if_due)
        self.timer.start(INTERVAL_MS)
        app.aboutToQuit.connect(self.collect_if_due)

    def collect_if_due(self) -> int:
        """Collect the generations Python would have collected by now; returns objects freed."""
        t0, t1, t2 = self.thresholds
        c0, c1, c2 = gc.get_count()
        if c0 <= t0:
            return 0
        generation = 2 if (c1 > t1 and c2 > t2) else 1 if c1 > t1 else 0
        return gc.collect(generation)


_collector: _Collector | None = None


def install() -> bool:
    """Switch to GUI-thread collection; safe to call more than once. Returns True when active."""
    global _collector
    app = QCoreApplication.instance()
    if app is None or threading.current_thread() is not threading.main_thread():
        return False
    if _collector is None or _collector.parent() is not app:
        _collector = _Collector(app)
    return True


def collect_if_due() -> int:
    """Collect now (GUI thread only) if the guard is active and garbage has built up."""
    if _collector is None or threading.current_thread() is not threading.main_thread():
        return 0
    return _collector.collect_if_due()
