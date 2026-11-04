"""Qt item models over Polars frames and findings (lazy, cached row access)."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

import polars as pl
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtGui import QColor

from hrflow.core.models import ROW_COL, SEVERITY_ORDER, Finding, Severity
from hrflow.i18n import tr
from hrflow.reports.localize import localize_value
from hrflow.ui.theme import severity_color

_Index = QModelIndex | QPersistentModelIndex


class FrameModel(QAbstractTableModel):
    """Read-only view of a DataFrame. Rows are fetched on demand and cached."""

    CACHE = 2000

    def __init__(self, df: pl.DataFrame | None = None, localize: bool = False, show_row: bool = True) -> None:
        super().__init__()
        self._cache: OrderedDict[int, tuple] = OrderedDict()
        self._localize = localize
        self._show_row = show_row
        self.set_frame(df if df is not None else pl.DataFrame())

    def set_frame(self, df: pl.DataFrame) -> None:
        self.beginResetModel()
        if not self._show_row and ROW_COL in df.columns:
            df = df.drop(ROW_COL)
        if ROW_COL in df.columns:
            df = df.rename({ROW_COL: "#"}).select(["#", *[c for c in df.columns if c != ROW_COL]])
        self._df = df
        self._cache.clear()
        self.endResetModel()

    @property
    def frame(self) -> pl.DataFrame:
        return self._df

    def rowCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else self._df.height

    def columnCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else self._df.width

    def _row(self, r: int) -> tuple:
        row = self._cache.get(r)
        if row is None:
            # fetch a block to keep scrolling fast
            start = (r // 200) * 200
            block = self._df.slice(start, 200).rows()
            for i, b in enumerate(block):
                self._cache[start + i] = b
            while len(self._cache) > self.CACHE:
                self._cache.popitem(last=False)
            row = self._cache[r]
        return row

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            v = self._row(index.row())[index.column()]
            if v is None:
                return "" if role == Qt.ItemDataRole.DisplayRole else None
            s = str(v)
            if self._localize and isinstance(v, str):
                s = localize_value(s) or s
            return s
        if role == Qt.ItemDataRole.ForegroundRole:
            v = self._row(index.row())[index.column()]
            if v is None:
                return None
        return None

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            name = self._df.columns[section]
            if self._localize:
                from hrflow.reports.localize import column_title

                return column_title(name)
            return name
        return str(section + 1)


class FindingsModel(QAbstractTableModel):
    COLUMNS = (
        "col.severity",
        "col.finding",
        "col.explanation",
        "col.file",
        "col.source_row",
        "col.column",
        "col.record",
        "col.value",
    )

    def __init__(self) -> None:
        super().__init__()
        self._all: list[Finding] = []
        self._rows: list[Finding] = []
        self._sev: set[Severity] = set(Severity)
        self._text = ""

    def set_findings(self, findings: list[Finding]) -> None:
        self.beginResetModel()
        self._all = sorted(findings, key=lambda f: (SEVERITY_ORDER[f.severity], f.source, f.row or 0))
        self._apply()
        self.endResetModel()

    def set_filter(self, severities: set[Severity], text: str) -> None:
        self.beginResetModel()
        self._sev = severities
        self._text = text.strip().casefold()
        self._apply()
        self.endResetModel()

    def _apply(self) -> None:
        rows = [f for f in self._all if f.severity in self._sev]
        if self._text:
            t = self._text
            rows = [
                f
                for f in rows
                if t
                in (
                    f.message()
                    + " "
                    + (f.key or "")
                    + " "
                    + (f.column or "")
                    + " "
                    + (f.value or "")
                    + " "
                    + f.code
                ).casefold()
            ]
        self._rows = rows

    def finding(self, row: int) -> Finding:
        return self._rows[row]

    def rowCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.COLUMNS)

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        f = self._rows[index.row()]
        c = index.column()
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            vals = [
                tr("sev." + f.severity.value),
                tr("code." + f.code),
                f.message(),
                f.source,
                "" if f.row is None else str(f.row),
                f.column or "",
                f.key or "",
                f.value or "",
            ]
            return vals[c]
        if role == Qt.ItemDataRole.ForegroundRole and c == 0:
            return QColor(severity_color(f.severity.value))
        return None

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return tr(self.COLUMNS[section])
        if role == Qt.ItemDataRole.DisplayRole:
            return str(section + 1)
        return None
