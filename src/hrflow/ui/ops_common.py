"""Shared state for the Monthly Operations screens: the open operation, its loaded files and background jobs."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

from hrflow.core.models import Dataset
from hrflow.i18n import tr
from hrflow.operations.model import ROLES, Operation
from hrflow.operations.service import OperationService
from hrflow.operations.store import OperationStore
from hrflow.ui.workers import Worker, start


class OpsController(QObject):
    """One per Operations page. Every write goes through the store; heavy work runs on a worker."""

    changed = Signal()  # cases, files, runs or packages changed
    busy_changed = Signal(bool)
    progress = Signal(float, str)
    error = Signal(object)

    def __init__(self, store: OperationStore, max_bytes: int, reviewer: Callable[[], str]) -> None:
        super().__init__()
        self.store = store
        self.service = OperationService(store, max_bytes)
        self.reviewer = reviewer
        self.op: Operation | None = None
        self.datasets: dict[str, Dataset] = {}
        self.load_errors: dict[str, BaseException] = {}
        self._worker: Worker | None = None
        self.remember_names: Callable[[], bool] = lambda: True  # Settings > Privacy

    def refresh_names(self) -> None:
        """Keep the names of the employees in this operation's cases (approved; see operations.names)."""
        from hrflow.operations.names import collect

        op = self.op
        if op is None:
            return
        if not self.remember_names():
            self.store.clear_names(op.id)
            return
        if not self.datasets:
            return  # files not loaded: keep what is there
        keys = {c.employee_key for c in self.store.cases(op.id) if c.employee_key}
        names = collect(keys, self.datasets, {r: self.store.mapping(op.id, r) for r in self.datasets})
        if names:
            self.store.set_names(op.id, names)

    # ------------------------------------------------------------------ state
    @property
    def busy(self) -> bool:
        return self._worker is not None

    def open(self, op_id: str) -> None:
        self.op = self.store.operation(op_id)
        self.datasets = {}
        self.load_errors = {}

    def reload_op(self) -> Operation:
        assert self.op is not None
        self.op = self.store.operation(self.op.id)
        return self.op

    def notify(self) -> None:
        if self.op is not None:
            self.reload_op()
        self.changed.emit()

    def role_label(self, role: str) -> str:
        if self.op is None:
            return role
        return next((tr(lbl) for r, lbl, _q in ROLES[self.op.kind] if r == role), role)

    # ------------------------------------------------------------------ jobs
    def run(
        self,
        fn: Callable[..., Any],
        on_done: Callable[[Any], None],
        *args: Any,
        on_failed: Callable[[BaseException], None] | None = None,
    ) -> bool:
        """Run ``fn(progress, *args)`` on the thread pool; one job at a time."""
        if self._worker is not None:
            return False
        w = Worker(fn, *args)
        w.signals.progress.connect(self.progress)

        def finish() -> None:
            self._worker = None
            self.busy_changed.emit(False)

        def done(result: Any) -> None:
            finish()
            on_done(result)

        def failed(exc: BaseException) -> None:
            finish()
            if on_failed is not None:
                on_failed(exc)
            else:
                self.error.emit(exc)

        w.signals.done.connect(done)
        w.signals.failed.connect(failed)
        w.signals.cancelled.connect(finish)
        self._worker = start(w)
        self.busy_changed.emit(True)
        return True

    def cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel()

    def load_files(self, on_done: Callable[[], None] | None = None) -> None:
        """Load every registered file in the background, refusing changed or missing ones."""
        if self.op is None:
            return
        files = self.store.active_files(self.op.id)

        def job(progress: Any, files: dict) -> tuple[dict[str, Dataset], dict[str, BaseException]]:
            loaded: dict[str, Dataset] = {}
            errors: dict[str, BaseException] = {}
            n = max(len(files), 1)
            for i, (role, sf) in enumerate(files.items()):
                try:
                    loaded[role] = self.service.load_registered(sf, progress.sub(i / n, (i + 1) / n))
                except Exception as exc:  # each file reports its own problem
                    errors[role] = exc
            return loaded, errors

        def done(result: tuple[dict[str, Dataset], dict[str, BaseException]]) -> None:
            self.datasets, self.load_errors = result
            self.changed.emit()
            if on_done is not None:
                on_done()

        self.run(job, done, files)


def error_text(exc: BaseException) -> str:
    from hrflow.core.errors import HRFlowError

    if isinstance(exc, HRFlowError):
        return exc.user_message()
    return tr("err.unexpected", kind=type(exc).__name__)


def empty_card(title: str, text: str, action: str, on_action: Any) -> Any:
    """An empty list: title, one sentence and the one action, kept at the top (review finding UX-36)."""
    from PySide6.QtCore import Qt

    from hrflow.ui.components import Card, button, label

    card = Card(padding=28, spacing=10)
    card.setProperty("empty_card", True)
    card.lay.addWidget(label(title, "title"))
    card.lay.addWidget(label(text, "muted", wrap=True))
    card.lay.addSpacing(6)
    card.action = button(action, "primary", "plus", on_click=on_action)  # type: ignore[attr-defined]
    card.lay.addWidget(card.action, 0, Qt.AlignmentFlag.AlignLeading)  # type: ignore[attr-defined]
    card.lay.addStretch(1)
    return card


def clear_layout(lay: Any) -> None:
    while lay.count():
        item = lay.takeAt(0)
        w: QWidget | None = item.widget() if item is not None else None
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item is not None and item.layout() is not None:
            clear_layout(item.layout())
