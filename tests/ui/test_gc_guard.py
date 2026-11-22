"""Garbage is collected on the GUI thread only.

CI crashed with "Windows fatal exception: access violation": Python's collector ran on the worker
thread writing a package and freed Qt objects there. Once background work starts, automatic
collection is off and the GUI thread collects instead.
"""

from __future__ import annotations

import gc
import threading

from PySide6.QtWidgets import QApplication

from hrflow.ui import gc_guard, workers


class _Cycle:
    """Garbage that only a cycle collection can free; records which thread freed it."""

    def __init__(self, seen: list[bool]) -> None:
        self.seen = seen
        self.me = self

    def __del__(self) -> None:
        self.seen.append(threading.current_thread() is threading.main_thread())


def test_a_worker_never_collects_garbage_off_the_gui_thread(qtbot) -> None:
    seen: list[bool] = []
    finished = threading.Event()

    def churn(_progress) -> int:
        alive = [[] for _ in range(5000)]  # far past the threshold where Python starts a collection
        finished.set()
        return len(alive)

    worker = workers.Worker(churn)
    gc.collect()
    _Cycle(seen)
    with qtbot.waitSignal(worker.signals.done, timeout=20000):
        workers.start(worker)
        assert finished.wait(20)  # the GUI thread is blocked here, so only the worker allocates
        assert seen == []  # nothing was collected on the worker thread
    assert not gc.isenabled()
    keep = [[] for _ in range(5000)]  # garbage builds up on the GUI thread
    assert gc_guard.collect_if_due() > 0
    assert seen == [True]  # freed on the GUI thread
    del keep


def test_the_guard_runs_on_its_own_and_only_from_the_gui_thread(qtbot) -> None:
    assert gc_guard.install()
    assert gc_guard.install()  # a second call changes nothing
    collector = gc_guard._collector
    assert collector is not None and collector.timer.isActive()
    assert collector.parent() is QApplication.instance()
    results: list[bool] = []
    t = threading.Thread(target=lambda: results.extend([gc_guard.install(), gc_guard.collect_if_due() == 0]))
    t.start()
    t.join()
    assert results == [False, True]
    assert gc_guard._collector is collector
