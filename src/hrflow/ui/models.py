"""Qt models over Polars frames and findings.

Rows are fetched lazily in blocks, so tables with 100,000 rows stay responsive.
Filtering and search are computed with Polars and stored as a row-index list.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

import polars as pl
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtGui import QColor, QFont

from hrflow.core.models import ROW_COL, SEVERITY_ORDER, Finding, Severity
from hrflow.i18n import is_rtl, tr
from hrflow.reports.localize import column_title, localize_value
from hrflow.ui import icons, theme
from hrflow.utils.text import isolate

_ISOLATED_COLUMNS = ("col.file", "col.column", "col.record", "col.value")

_Index = QModelIndex | QPersistentModelIndex
ROW_HEADER = "#"
_RANK = {s.value: SEVERITY_ORDER[s] for s in Severity}


def _tint(sev: str) -> QColor:
    return QColor(theme.color(f"{sev}_tint"))


class FrameModel(QAbstractTableModel):
    """Read-only DataFrame view with issue highlighting, row filter and search."""

    BLOCK = 200
    CACHE = 3000

    def __init__(self, df: pl.DataFrame | None = None, localize: bool = False, show_row: bool = True) -> None:
        super().__init__()
        self._cache: OrderedDict[int, tuple] = OrderedDict()
        self._localize = localize
        self._show_row = show_row
        self._marks: dict[int, dict[str, str]] = {}
        self._tips: dict[tuple[int, str], str] = {}
        self._issue_rows: list[int] | None = None
        self._search: list[int] | None = None
        self._rows: list[int] | None = None
        self._bold = QFont()
        self._bold.setBold(True)
        self.set_frame(df if df is not None else pl.DataFrame())

    # ------------------------------------------------------------------ data
    def set_frame(self, df: pl.DataFrame, localize: bool | None = None) -> None:
        self.beginResetModel()
        if localize is not None:
            self._localize = localize
        if not self._show_row and ROW_COL in df.columns:
            df = df.drop(ROW_COL)
        if ROW_COL in df.columns:
            df = df.rename({ROW_COL: ROW_HEADER}).select(
                [ROW_HEADER, *[c for c in df.columns if c != ROW_COL]]
            )
        self._df = df
        self._has_row = ROW_HEADER in df.columns
        self._marks, self._tips = {}, {}
        self._issue_rows = self._search = self._rows = None
        self._cache.clear()
        self.endResetModel()

    @property
    def frame(self) -> pl.DataFrame:
        return self._df

    def set_marks(
        self, marks: dict[int, dict[str, str]], tips: dict[tuple[int, str], str] | None = None
    ) -> None:
        """``marks``: source row -> {column or '*': severity}. Highlights cells with findings."""
        self.beginResetModel()
        self._marks = marks
        self._tips = tips or {}
        self.endResetModel()

    def issue_row_count(self) -> int:
        if not self._has_row or not self._marks:
            return 0
        return int(self._df[ROW_HEADER].is_in(list(self._marks)).sum())

    def set_issue_filter(self, on: bool) -> None:
        if on and self._has_row:
            idx = self._df.with_row_index("__i").filter(pl.col(ROW_HEADER).is_in(list(self._marks)))["__i"]
            self._issue_rows = idx.to_list()
        else:
            self._issue_rows = None
        self._recompute()

    def set_search(self, text: str) -> None:
        text = text.strip().lower()
        if not text or self._df.width == 0:
            self._search = None
        else:
            # Search what the user sees: localized cells (e.g. "Late arrival") as well as the stored value.
            frame = self._df.select(pl.col(c).cast(pl.String) for c in self._df.columns)
            if self._localize:
                frame = frame.with_columns(self._display_column(frame[c]) for c in frame.columns)
            exprs = [
                pl.col(c).str.to_lowercase().str.contains(text, literal=True).fill_null(False)
                for c in frame.columns
            ]
            idx = frame.with_row_index("__i").filter(pl.any_horizontal(exprs))["__i"]
            self._search = idx.to_list()
        self._recompute()

    @staticmethod
    def _display_column(s: pl.Series, max_unique: int = 50_000) -> pl.Series:
        """The column as displayed (stored value plus its localized text, so both match a search)."""
        uniq = s.drop_nulls().unique()
        if uniq.len() == 0 or uniq.len() > max_unique:
            return s
        mapping = {}
        for u in uniq.to_list():
            shown = localize_value(u) or u
            mapping[u] = u if shown == u else f"{u}\n{shown}"
        return s.replace_strict(mapping, default=s, return_dtype=pl.String)

    def _recompute(self) -> None:
        self.beginResetModel()
        if self._issue_rows is None and self._search is None:
            self._rows = None
        elif self._issue_rows is None:
            self._rows = self._search
        elif self._search is None:
            self._rows = self._issue_rows
        else:
            keep = set(self._search)
            self._rows = [i for i in self._issue_rows if i in keep]
        self._cache.clear()
        self.endResetModel()

    def total_rows(self) -> int:
        return self._df.height

    def rowCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0
        return len(self._rows) if self._rows is not None else self._df.height

    def columnCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else self._df.width

    def _row(self, r: int) -> tuple:
        row = self._cache.get(r)
        if row is not None:
            return row
        if self._rows is not None:
            row = self._df.row(self._rows[r])
            self._cache[r] = row
        else:
            start = (r // self.BLOCK) * self.BLOCK
            for i, b in enumerate(self._df.slice(start, self.BLOCK).rows()):
                self._cache[start + i] = b
            row = self._cache[r]
        while len(self._cache) > self.CACHE:
            self._cache.popitem(last=False)
        return row

    def row_dict(self, r: int) -> dict[str, Any]:
        return dict(zip(self._df.columns, self._row(r), strict=True))

    def source_row(self, r: int) -> int | None:
        if not self._has_row or r < 0 or r >= self.rowCount():
            return None
        v = self._row(r)[0]
        return int(v) if v is not None else None

    def view_row_of_source(self, source_row: int) -> int | None:
        if not self._has_row:
            return None
        hits = self._df.with_row_index("__i").filter(pl.col(ROW_HEADER) == source_row)["__i"].to_list()
        if not hits:
            return None
        if self._rows is None:
            return hits[0]
        return self._rows.index(hits[0]) if hits[0] in self._rows else None

    def column_name(self, c: int) -> str:
        return self._df.columns[c]

    def _severity(self, r: int, col: str) -> str | None:
        if not self._marks:
            return None
        src = self.source_row(r)
        cols = self._marks.get(src) if src is not None else None
        if not cols:
            return None
        return cols.get(col) or cols.get("*")

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            v = self._row(r)[c]
            if v is None:
                return ""
            s = str(v)
            if self._localize and isinstance(v, str):
                s = localize_value(s) or s
            return s
        if role == Qt.ItemDataRole.ToolTipRole:
            col = self._df.columns[c]
            src = self.source_row(r)
            tip = self._tips.get((src, col)) if src is not None else None
            v = self._row(r)[c]
            return tip or (None if v is None else str(v))
        if role == Qt.ItemDataRole.BackgroundRole:
            sev = self._severity(r, self._df.columns[c])
            return _tint(sev) if sev else None
        if role == Qt.ItemDataRole.ForegroundRole:
            col = self._df.columns[c]
            if col == ROW_HEADER:
                return QColor(theme.color("text3"))
            sev = self._severity(r, col)
            if sev and sev in ("error", "review"):
                return QColor(theme.color(sev))
        if role == Qt.ItemDataRole.DecorationRole and c == 0 and self._marks:
            src = self.source_row(r)
            cols = self._marks.get(src) if src is not None else None
            if cols:
                worst = min(cols.values(), key=lambda s: _RANK.get(s, 9))
                return icons.icon(icons.SEVERITY_ICON[worst], worst, 14)
        return None

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation != Qt.Orientation.Horizontal:
            return str(section + 1) if role == Qt.ItemDataRole.DisplayRole else None
        if role == Qt.ItemDataRole.DisplayRole:
            name = self._df.columns[section]
            return column_title(name) if self._localize else name
        if role == Qt.ItemDataRole.ToolTipRole:
            return self._df.columns[section]
        return None


class FindingsModel(QAbstractTableModel):
    BASE_COLUMNS = (
        "col.severity",
        "col.finding",
        "col.source_row",
        "col.column",
        "col.record",
        "col.value",
        "col.explanation",
    )

    def __init__(self) -> None:
        super().__init__()
        self._all: list[Finding] = []
        self._rows: list[Finding] = []
        self._key = "all"
        self._text = ""
        self._show_file = False
        self.columns: tuple[str, ...] = self.BASE_COLUMNS

    def set_findings(self, findings: list[Finding]) -> None:
        self.beginResetModel()
        self._all = sorted(findings, key=lambda f: (SEVERITY_ORDER[f.severity], f.source, f.row or 0))
        self._show_file = len({f.source for f in findings if f.source}) > 1
        self.columns = (
            (*self.BASE_COLUMNS[:2], "col.file", *self.BASE_COLUMNS[2:])
            if self._show_file
            else self.BASE_COLUMNS
        )
        self._apply()
        self.endResetModel()

    def set_filter(self, key: str = "all", text: str | None = None) -> None:
        self.beginResetModel()
        self._key = key
        if text is not None:
            self._text = text.strip().casefold()
        self._apply()
        self.endResetModel()

    def _apply(self) -> None:
        rows = self._all
        if self._key == "attention":
            rows = [f for f in rows if f.severity.value != "info"]
        elif self._key.startswith("sev:"):
            sev = self._key[4:]
            rows = [f for f in rows if f.severity.value == sev]
        elif self._key.startswith("code:"):
            code = self._key[5:]
            rows = [f for f in rows if f.code == code]
        if self._text:
            t = self._text
            rows = [
                f
                for f in rows
                if t
                in " ".join(
                    (f.message(), tr("code." + f.code), f.key or "", f.column or "", f.value or "", f.source)
                ).casefold()
            ]
        self._rows = rows

    def finding(self, row: int) -> Finding:
        return self._rows[row]

    def visible(self) -> list[Finding]:
        return self._rows

    def rowCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.columns)

    def _value(self, f: Finding, col: str) -> str:
        return {
            "col.severity": tr("sev." + f.severity.value),
            "col.finding": tr("code." + f.code),
            "col.explanation": f.message(),
            "col.file": f.source,
            "col.source_row": "" if f.row is None else str(f.row),
            "col.column": f.column or "",
            "col.record": f.key or "",
            "col.value": f.value or "",
        }[col]

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        f = self._rows[index.row()]
        col = self.columns[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            text = self._value(f, col)
            # File names, column names, IDs and values keep their own (left-to-right) order inside
            # the right-to-left Arabic table: "02_attendance.xlsx" must not become "attendance.xlsx_02".
            if text and col in _ISOLATED_COLUMNS and is_rtl():
                return isolate(text)
            return text
        if role == Qt.ItemDataRole.ToolTipRole:
            return f.message() if col in ("col.explanation", "col.finding") else self._value(f, col)
        if role == Qt.ItemDataRole.DecorationRole and col == "col.severity":
            return icons.icon(icons.SEVERITY_ICON[f.severity.value], f.severity.value, 16)
        if role == Qt.ItemDataRole.ForegroundRole and col == "col.severity":
            return QColor(theme.severity_color(f.severity.value))
        return None

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return tr(self.columns[section])
        return None
