"""Shared state of the Data Reconciliation screens: the open reconciliation, its sources and last result."""

from __future__ import annotations

from collections.abc import Callable

from hrflow.operations.store import OperationStore
from hrflow.reconcile.engine import ReconResult
from hrflow.reconcile.schema import SourceSpec
from hrflow.reconcile.service import ReconcileService
from hrflow.ui.ops_common import OpsController

# one tone per distinct value in a comparison (never "right" / "wrong" colours); the first group in the
# plain text colour, so a card shows colour only where its values part
VALUE_TONES = ("text", "accent", "review", "teal", "warning")


class ReconController(OpsController):
    def __init__(self, store: OperationStore, max_bytes: int, reviewer: Callable[[], str]) -> None:
        super().__init__(store, max_bytes, reviewer)
        self.recon = ReconcileService(store, max_bytes)
        self.service = self.recon  # the shared screens (case list, batch bar) talk to the same service
        self.result: ReconResult | None = None  # in memory only: the matrix of the latest run

    def open(self, op_id: str) -> None:
        super().open(op_id)
        self.result = None

    def specs(self) -> dict[str, SourceSpec]:
        return self.recon.specs(self.op) if self.op is not None else {}

    def role_label(self, role: str) -> str:
        if not role:
            return ""
        spec = self.specs().get(role)
        return spec.name if spec is not None else self.recon.spec(self.op.id, role).name if self.op else role
