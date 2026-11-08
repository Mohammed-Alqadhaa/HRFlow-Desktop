"""Contextual details panel: summary, selected issue, selected row or selected column."""

from __future__ import annotations

from functools import partial
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from hrflow.core.models import ROW_COL, Dataset, Finding, Severity, TaskResult
from hrflow.i18n import is_rtl, tr
from hrflow.ui import icons
from hrflow.ui.components import Badge, button, divider, icon_button, icon_label, label
from hrflow.utils.text import isolate

MAX_FIELDS = 40


class Inspector(QFrame):
    closed = Signal()
    jump_to_row = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("surface", "inspector")
        self.setMinimumWidth(0)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(16, 12, 8, 8)
        self.title = label(tr("insp.title"), "subtitle")
        head.addWidget(self.title, 1)
        head.addWidget(icon_button("close", tr("insp.close"), self.closed.emit, 28))
        outer.addLayout(head)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll_area, 1)
        self._body: QWidget | None = None
        self.mode = "empty"
        self._new_body()

    # ------------------------------------------------------------------ helpers
    def _new_body(self) -> QVBoxLayout:
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(16, 4, 16, 16)
        lay.setSpacing(10)
        self.scroll_area.setWidget(body)
        self._body = body
        return lay

    def _kv(self, lay: QVBoxLayout, rows: list[tuple[str, Any]], highlight: str | None = None) -> None:
        # Stacked caption/value pairs: no clipping of long column names in a narrow panel.
        for k, v in rows[:MAX_FIELDS]:
            pair = QVBoxLayout()
            pair.setSpacing(1)
            key = label(k, "caption", wrap=True)
            text = "—" if v is None or v == "" else str(v)
            val = label(isolate(text), "body", wrap=True)
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            # Align by the interface direction, not by the value's script (Arabic names in an English UI).
            val.setAlignment(
                Qt.AlignmentFlag.AlignAbsolute
                | (Qt.AlignmentFlag.AlignRight if is_rtl() else Qt.AlignmentFlag.AlignLeft)
            )
            if highlight and k == highlight:
                val.setProperty("tone", "error")
                key.setProperty("tone", "error")
            pair.addWidget(key)
            pair.addWidget(val)
            lay.addLayout(pair)
        if len(rows) > MAX_FIELDS:
            lay.addWidget(label(tr("insp.more_fields", count=len(rows) - MAX_FIELDS), "caption"))

    @staticmethod
    def record(ds: Dataset | None, source_row: int | None) -> dict[str, Any] | None:
        if ds is None or source_row is None or ROW_COL not in ds.df.columns:
            return None
        hit = ds.df.filter(ds.df[ROW_COL] == source_row)
        if hit.height == 0:
            return None
        row = hit.row(0, named=True)
        return {k: v for k, v in row.items() if k != ROW_COL}

    # ------------------------------------------------------------------ modes
    def show_summary(self, datasets: list[Dataset], result: TaskResult | None) -> None:
        self.mode = "summary"
        self.title.setText(tr("insp.summary"))
        lay = self._new_body()
        if not datasets:
            lay.addWidget(label(tr("insp.nothing"), "caption", wrap=True))
            lay.addStretch(1)
            return
        for ds in datasets:
            row = QHBoxLayout()
            row.addWidget(icon_label("file", "accent_fg", 18))
            row.addWidget(label(isolate(ds.label), "body", wrap=True), 1)
            lay.addLayout(row)
            self._kv(
                lay,
                [
                    (tr("insp.rows"), f"{ds.height:,}"),
                    (tr("insp.columns"), len(ds.columns)),
                    (tr("insp.header_row"), ds.source.header_row),
                    (tr("insp.encoding"), ds.source.encoding or "—"),
                ],
            )
            for n in ds.notices[:5]:
                lay.addWidget(label("• " + n.message(), "caption", wrap=True))
            lay.addWidget(divider())
        if result is not None:
            lay.addWidget(label(tr("insp.result"), "subtitle"))
            for sev in Severity:
                count = result.count(sev)
                row = QHBoxLayout()
                row.addWidget(icon_label(icons.SEVERITY_ICON[sev.value], sev.value, 16))
                row.addWidget(label(tr("sev." + sev.value), "body"), 1)
                row.addWidget(label(f"{count:,}", "subtitle"))
                lay.addLayout(row)
            lay.addWidget(label(tr("insp.hint_select"), "caption", wrap=True))
        lay.addStretch(1)

    def show_finding(self, f: Finding, rec: dict[str, Any] | None, related: list[Finding]) -> None:
        self.mode = "finding"
        self.title.setText(tr("code." + f.code))
        lay = self._new_body()
        row = QHBoxLayout()
        row.addWidget(icon_label(icons.SEVERITY_ICON[f.severity.value], f.severity.value, 18))
        row.addWidget(Badge(tr("sev." + f.severity.value), f.severity.value))
        row.addStretch(1)
        lay.addLayout(row)
        msg = label(f.message(), "body", wrap=True)
        msg.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(msg)
        self._kv(
            lay,
            [
                (tr("col.file"), f.source),
                (tr("col.source_row"), f.row),
                (tr("col.column"), f.column),
                (tr("col.record"), f.key),
                (tr("col.value"), f.value),
            ],
        )
        if f.row is not None:
            jump = button(
                tr("insp.show_in_data"), "link", "table", on_click=partial(self.jump_to_row.emit, f.row)
            )
            lay.addWidget(jump, 0, Qt.AlignmentFlag.AlignLeading)
        if rec:
            lay.addWidget(divider())
            lay.addWidget(label(tr("insp.source_record"), "subtitle"))
            self._kv(lay, list(rec.items()), highlight=f.column)
        others = [o for o in related if o is not f]
        if others:
            lay.addWidget(divider())
            lay.addWidget(label(tr("insp.same_row", count=len(others)), "subtitle"))
            for o in others[:8]:
                r = QHBoxLayout()
                r.addWidget(icon_label(icons.SEVERITY_ICON[o.severity.value], o.severity.value, 14))
                r.addWidget(label(tr("code." + o.code), "caption", wrap=True), 1)
                lay.addLayout(r)
        lay.addStretch(1)

    def show_row(self, rec: dict[str, Any], source_row: int | None, findings: list[Finding]) -> None:
        self.mode = "row"
        self.title.setText(tr("insp.row", row=source_row if source_row is not None else "—"))
        lay = self._new_body()
        if findings:
            for f in findings[:10]:
                r = QHBoxLayout()
                r.addWidget(
                    icon_label(icons.SEVERITY_ICON[f.severity.value], f.severity.value, 16),
                    0,
                    Qt.AlignmentFlag.AlignTop,
                )
                r.addWidget(label(f.message(), "body", wrap=True), 1)
                lay.addLayout(r)
            lay.addWidget(divider())
        else:
            ok = QHBoxLayout()
            ok.addWidget(icon_label("success", "success", 16))
            ok.addWidget(label(tr("insp.row_ok"), "caption"), 1)
            lay.addLayout(ok)
        flagged = {f.column for f in findings if f.column}
        self._kv(lay, [(k, v) for k, v in rec.items() if k != "#"], highlight=next(iter(flagged), None))
        lay.addStretch(1)

    def show_column(self, name: str, info: list[tuple[str, Any]]) -> None:
        self.mode = "column"
        self.title.setText(name)
        lay = self._new_body()
        self._kv(lay, info)
        lay.addStretch(1)


__all__ = ["Inspector", "QLabel"]
