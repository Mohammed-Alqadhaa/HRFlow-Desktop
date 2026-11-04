"""Column alignment editor for the file merger."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hrflow.core.models import Dataset
from hrflow.i18n import tr
from hrflow.merging.merge import Alignment, auto_align
from hrflow.ui.widgets import CheckList


class MergePanel(QFrame):
    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.datasets: list[Dataset] = []
        lay = QVBoxLayout(self)
        title = QLabel(tr("merge.alignment"))
        title.setObjectName("SectionTitle")
        lay.addWidget(title)
        help_ = QLabel(tr("merge.alignment_help"))
        help_.setObjectName("Help")
        help_.setWordWrap(True)
        lay.addWidget(help_)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            [tr("col.file"), tr("merge.source_column"), tr("merge.target_column")]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(200)
        lay.addWidget(self.table)
        row = QHBoxLayout()
        self.auto_btn = QPushButton(tr("merge.auto_align"))
        self.auto_btn.clicked.connect(lambda: self.set_datasets(self.datasets, force_auto=True))
        row.addWidget(self.auto_btn)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(QLabel(tr("merge.key_columns")))
        self.keys = CheckList()
        lay.addWidget(self.keys)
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
            self.table.setItem(r, 0, QTableWidgetItem(datasets[i].label))
            self.table.setItem(r, 1, QTableWidgetItem(col))
            cmb = QComboBox()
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
            from hrflow.core.roles import auto_map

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
