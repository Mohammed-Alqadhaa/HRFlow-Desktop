"""Background execution so the window stays responsive during long operations."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from hrflow.core.progress import Cancelled, Progress
from hrflow.ui import gc_guard

log = logging.getLogger(__name__)


class WorkerSignals(QObject):
    progress = Signal(float, str)
    done = Signal(object)
    failed = Signal(object)
    cancelled = Signal()


class Worker(QRunnable):
    """Runs ``fn(progress, *args)`` on the thread pool and reports back through signals."""

    def __init__(self, fn: Callable[..., Any], *args: Any) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.signals = WorkerSignals()
        self.cancel_event = threading.Event()
        self.setAutoDelete(True)

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        progress = Progress(
            lambda f, s: self.signals.progress.emit(f, s), self.cancel_event, min_interval=0.08
        )
        try:
            result = self.fn(progress, *self.args)
        except Cancelled:
            self.signals.cancelled.emit()
            return
        except Exception as exc:
            log.exception("worker failed: %s", type(exc).__name__)
            self.signals.failed.emit(exc)
            return
        if self.cancel_event.is_set():
            self.signals.cancelled.emit()
        else:
            self.signals.done.emit(result)


_active: set[Worker] = set()


def start(worker: Worker) -> Worker:
    gc_guard.install()  # a worker thread must never free Qt objects (see gc_guard)
    _active.add(worker)
    for sig in (worker.signals.done, worker.signals.failed, worker.signals.cancelled):
        sig.connect(lambda *_a, w=worker: _active.discard(w))
    QThreadPool.globalInstance().start(worker)
    return worker
