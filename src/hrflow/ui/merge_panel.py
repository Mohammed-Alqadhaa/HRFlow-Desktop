"""Column alignment editor for the file merger."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hrflow.core.models import Dataset
from hrflow.core.roles import auto_map
from hrflow.i18n import tr
from hrflow.merging.merge import Alignment, auto_align
from hrflow.ui.components import InfoTip, button, label
from hrflow.ui.widgets import MultiPicker, compact_combo
from hrflow.utils.text import isolate


class MergePanel(QWidget):
    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.datasets: list[Dataset] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(label(tr("merge.alignment_short"), "muted"))
        head.addWidget(InfoTip(tr("merge.alignment_help")))
        head.addStretch(1)
        self.auto_btn = button(
            tr("merge.auto_align"), "link", on_click=lambda: self.set_datasets(self.datasets, force_auto=True)
        )
        head.addWidget(self.auto_btn)
        lay.addLayout(head)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            [tr("col.file"), tr("merge.source_column"), tr("merge.target_column")]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(180)
        self.table.setShowGrid(False)
        lay.addWidget(self.table)
        keys = QHBoxLayout()
        keys.addWidget(label(tr("merge.key_columns_short"), "muted"))
        keys.addWidget(InfoTip(tr("merge.key_columns")))
        self.keys = MultiPicker()
        self.keys.changed.connect(self.changed)
        keys.addWidget(self.keys, 1)
        lay.addLayout(keys)
        self._combos: list[tuple[int, str, QComboBox]] = []

    def set_datasets(
        self, datasets: list[Dataset], force_auto: bool = False, alignment: Alignment | None = None
    ) -> None:
        previous = None if force_auto else self.alignment()
        self.datasets = datasets
        proposal = auto_align(datasets) if datasets else {}
        if alignment:
            proposal.update({k: v for k, v in alignment.items() if k in proposal})
        elif previous:
            proposal.update({k: v for k, v in previous.items() if k in proposal})
        targets = list(dict.fromkeys(v for v in proposal.values() if v))
        self.table.setRowCount(0)
        self._combos = []
        for (i, col), target in proposal.items():
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(isolate(datasets[i].label)))
            self.table.setItem(r, 1, QTableWidgetItem(col))
            cmb = compact_combo()
            cmb.setEditable(True)
            cmb.addItem(tr("merge.exclude"), "")
            for t in targets:
                cmb.addItem(t, t)
            cmb.setCurrentIndex(max(cmb.findData(target), 0) if target else 0)
            cmb.currentTextChanged.connect(lambda _t: self._refresh_keys())
            self.table.setCellWidget(r, 2, cmb)
            self._combos.append((i, col, cmb))
        self._refresh_keys()

    def _refresh_keys(self) -> None:
        targets = list(dict.fromkeys(t for t in self.alignment().values() if t))
        current = self.keys.checked()
        if not current:
            guess = auto_map(targets, ["employee_id"]).get("employee_id")
            current = [guess] if guess else []
        self.keys.set_items(targets, [c for c in current if c in targets])
        self.changed.emit()

    def alignment(self) -> Alignment:
        out: Alignment = {}
        for i, col, cmb in self._combos:
            text = cmb.currentText().strip()
            out[(i, col)] = None if (not text or text == tr("merge.exclude")) else text
        return out

    def key_columns(self) -> list[str]:
        return self.keys.checked()
