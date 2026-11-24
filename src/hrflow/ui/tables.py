"""Table view configured for large read-only data (uniform rows, copy support, sensible widths)."""

from __future__ import annotations

from PySide6.QtCore import QAbstractItemModel, QItemSelectionModel, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView


class DataTable(QTableView):
    def __init__(self, model: QAbstractItemModel | None = None) -> None:
        super().__init__()
        if model is not None:
            self.setModel(model)
        self.setAlternatingRowColors(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        h = self.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        h.setDefaultSectionSize(150)
        h.setMinimumSectionSize(48)
        h.setHighlightSections(False)
        h.setStretchLastSection(True)
        h.setDefaultAlignment(Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter)
        v = self.verticalHeader()
        v.setVisible(False)
        v.setDefaultSectionSize(32)
        v.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def fit_columns(self, widths: dict[str, int] | None = None, sample: int = 60, max_w: int = 320) -> None:
        """Size columns from header text and a small sample of rows (never every cell)."""
        model = self.model()
        if model is None:
            return
        fm = self.fontMetrics()
        rows = min(model.rowCount(), sample)
        for c in range(model.columnCount()):
            title = str(model.headerData(c, Qt.Orientation.Horizontal) or "")
            if widths and title in widths:
                self.setColumnWidth(c, widths[title])
                continue
            w = fm.horizontalAdvance(title) + 34
            for r in range(rows):
                index = model.index(r, c)
                text = str(index.data() or "")
                icon = 24 if index.data(Qt.ItemDataRole.DecorationRole) is not None else 0  # "Needs revi..."
                w = max(w, fm.horizontalAdvance(text[:60]) + 28 + icon)
            self.setColumnWidth(c, min(max(w, 64), max_w))

    def selectRow(self, row: int) -> None:
        """Select a whole row through the selection model.

        ``QTableView.selectRow`` locates the row at the viewport edge, which in right-to-left layouts
        can fall just outside the last column and then selects nothing (OPS-D04, Arabic).
        """
        model = self.model()
        sm = self.selectionModel()
        if model is None or sm is None or not 0 <= row < model.rowCount():
            return
        index = model.index(row, 0)
        flags = QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows
        sm.setCurrentIndex(index, flags)

    def keyPressEvent(self, e) -> None:
        if e.matches(QKeySequence.StandardKey.Copy):
            self.copy_selection()
            return
        super().keyPressEvent(e)

    def copy_selection(self) -> None:
        idx = sorted(self.selectedIndexes(), key=lambda i: (i.row(), i.column()))
        if not idx:
            return
        rows: dict[int, list[str]] = {}
        for i in idx:
            rows.setdefault(i.row(), []).append(str(i.data() or ""))
        QGuiApplication.clipboard().setText("\n".join("\t".join(v) for v in rows.values()))
