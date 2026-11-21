"""Output stage: the proposed output, HRFlow Bridge (destination layout) and its validation.

Source preview → Destination preview → Validation → Export. The preview shows exactly the rows the
destination file will contain; export is possible only when validation has no blocking problem and
every money-role question has been confirmed.
"""

from __future__ import annotations

import json
from functools import partial
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hrflow.core.models import ROW_COL
from hrflow.i18n import tr
from hrflow.operations.bridge import (
    DATE_FORMATS,
    TIME_FORMATS,
    TYPES,
    BridgeProfile,
    BridgeResult,
    DestColumn,
    transform,
    write_output,
)
from hrflow.operations.closing import active_profile, output_role
from hrflow.operations.output import ProposedOutput
from hrflow.ui import dialogs, motion
from hrflow.ui.components import Badge, Card, Segmented, Stepper, button, label, toast
from hrflow.ui.guards import RingCheckBox, SafeComboBox
from hrflow.ui.models import FrameModel
from hrflow.ui.ops_common import OpsController, clear_layout, error_text
from hrflow.ui.tables import DataTable
from hrflow.utils.paths import sanitize_filename

SOURCE_LAYOUT = "__source__"
SPECIAL = {"constant": "ops.br.src_constant", "blank": "ops.br.src_blank", "concat": "ops.br.src_concat"}
EDIT_COLS = ("name", "source", "type", "format", "required", "default", "value", "map", "pad")


def _formats(type_: str) -> list[str]:
    if type_ == "date":
        return list(DATE_FORMATS)
    if type_ == "time":
        return list(TIME_FORMATS)
    if type_ == "decimal":
        return ["0", "1", "2", "3", "4", "5", "6"]
    return [""]


class BridgeEditor(Card):
    """Edit one destination profile: columns in order, their source, type, format and rules."""

    saved = Signal(str)
    cancelled = Signal()

    def __init__(self) -> None:
        super().__init__(padding=14, spacing=8)
        self.lay.addWidget(label(tr("ops.br.editor"), "subtitle"))
        form = QFormLayout()
        form.setHorizontalSpacing(12)
        self.name = QLineEdit()
        self.dest = QLineEdit()
        self.dest.setPlaceholderText(tr("ops.br.dest_placeholder"))
        self.fmt = SafeComboBox()
        self.fmt.addItem("Excel (.xlsx)", "xlsx")
        self.fmt.addItem("CSV (.csv)", "csv")
        self.keys = QLineEdit()
        self.keys.setPlaceholderText(tr("ops.br.keys_placeholder"))
        form.addRow(label(tr("ops.br.name"), "muted"), self.name)
        form.addRow(label(tr("ops.br.destination"), "muted"), self.dest)
        form.addRow(label(tr("ops.br.output"), "muted"), self.fmt)
        form.addRow(label(tr("ops.br.keys"), "muted"), self.keys)
        self.lay.addLayout(form)
        self.table = QTableWidget(0, len(EDIT_COLS))
        self.table.setHorizontalHeaderLabels([tr(f"ops.br.c.{c}") for c in EDIT_COLS])
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(260)
        for i, w in enumerate((150, 190, 160, 130, 80, 140, 180, 170, 90)):
            self.table.setColumnWidth(i, w)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.lay.addWidget(self.table)
        row = QHBoxLayout()
        for key, fn in (
            ("ops.br.add", self.add_row),
            ("ops.br.remove", self.remove_row),
            ("ops.br.up", lambda: self.move_row(-1)),
            ("ops.br.down", lambda: self.move_row(1)),
        ):
            row.addWidget(button(tr(key), "ghost", on_click=fn))
        row.addStretch(1)
        row.addWidget(button(tr("common.cancel"), "ghost", on_click=self.cancelled.emit))
        self.save_btn = button(tr("ops.br.save"), "primary", "check", on_click=self._save)
        row.addWidget(self.save_btn)
        self.lay.addLayout(row)
        self.lay.addWidget(label(tr("ops.br.help"), "caption", wrap=True))
        self.sources: list[str] = []
        self.profile: BridgeProfile | None = None

    def load(self, profile: BridgeProfile, sources: list[str]) -> None:
        self.profile = profile
        self.sources = sources
        self.name.setText(profile.name)
        self.dest.setText(profile.destination)
        self.fmt.setCurrentIndex(max(self.fmt.findData(profile.output), 0))
        self.keys.setText(", ".join(profile.key_columns))
        self.table.setRowCount(0)
        for c in profile.columns:
            self.add_row(c)

    def add_row(self, col: DestColumn | None = None) -> None:
        col = col if isinstance(col, DestColumn) else DestColumn(name="")
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(col.name))
        src = SafeComboBox()
        for s in self.sources:
            src.addItem(s, ("column", s))
        for kind, key in SPECIAL.items():
            src.addItem(tr(key), (kind, ""))
        if col.kind == "column":
            idx = src.findText(col.source)
            if idx < 0 and col.source:
                src.addItem(f"{col.source} ⚠", ("column", col.source))  # no longer in the file
                idx = src.count() - 1
            src.setCurrentIndex(max(idx, 0))
        else:
            src.setCurrentIndex(max(src.findData((col.kind, "")), 0))
        self.table.setCellWidget(r, 1, src)
        typ = SafeComboBox()
        for t in TYPES:
            typ.addItem(tr(f"ops.br.t.{t}"), t)
        typ.setCurrentIndex(max(typ.findData(col.type), 0))
        self.table.setCellWidget(r, 2, typ)
        fmt = SafeComboBox()
        fmt.setEditable(False)

        def fill_formats(
            _i: int = 0, fmt: QComboBox = fmt, typ: QComboBox = typ, current: str = col.fmt
        ) -> None:
            fmt.clear()
            for f in _formats(typ.currentData()):
                fmt.addItem(f or "—", f)
            fmt.setCurrentIndex(
                max(fmt.findData(current), 0) if current else (2 if typ.currentData() == "decimal" else 0)
            )

        fill_formats()
        typ.currentIndexChanged.connect(fill_formats)
        self.table.setCellWidget(r, 3, fmt)
        req = RingCheckBox()
        req.setChecked(col.required)
        self.table.setCellWidget(r, 4, req)
        self.table.setItem(r, 5, QTableWidgetItem(col.default or ""))
        value = (
            col.constant
            if col.kind == "constant"
            else (" + ".join(col.parts) if col.kind == "concat" else "")
        )
        self.table.setItem(r, 6, QTableWidgetItem(value))
        self.table.setItem(r, 7, QTableWidgetItem("; ".join(f"{k}={v}" for k, v in col.value_map.items())))
        self.table.setItem(r, 8, QTableWidgetItem(str(col.pad) if col.pad else ""))

    def remove_row(self) -> None:
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)

    def move_row(self, step: int) -> None:
        r = self.table.currentRow()
        t = r + step
        if r < 0 or not 0 <= t < self.table.rowCount():
            return
        cols = self.columns()
        cols[r], cols[t] = cols[t], cols[r]
        self.table.setRowCount(0)
        for c in cols:
            self.add_row(c)
        self.table.selectRow(t)

    def _text(self, r: int, c: int) -> str:
        item = self.table.item(r, c)
        return item.text() if item is not None else ""

    def columns(self) -> list[DestColumn]:
        out: list[DestColumn] = []
        for r in range(self.table.rowCount()):
            name = self._text(r, 0).strip()
            src = self.table.cellWidget(r, 1)
            kind, source = src.currentData() if isinstance(src, QComboBox) else ("blank", "")
            typ = self.table.cellWidget(r, 2)
            fmt = self.table.cellWidget(r, 3)
            req = self.table.cellWidget(r, 4)
            default = self._text(r, 5)
            value = self._text(r, 6)
            vmap_text = self._text(r, 7)
            pad_text = self._text(r, 8)
            vmap = {}
            for part in vmap_text.split(";"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    vmap[k.strip()] = v.strip()
            out.append(
                DestColumn(
                    name=name,
                    kind=kind,
                    source=source if kind == "column" else "",
                    parts=[p.strip() for p in value.split("+") if p.strip()] if kind == "concat" else [],
                    constant=value if kind == "constant" else "",
                    type=typ.currentData() if isinstance(typ, QComboBox) else "text",
                    fmt=(fmt.currentData() or "") if isinstance(fmt, QComboBox) else "",
                    required=req.isChecked() if isinstance(req, QCheckBox) else False,
                    default=default or None,
                    value_map=vmap,
                    map_strict=bool(vmap),
                    pad=int(pad_text) if pad_text.strip().isdigit() else 0,
                )
            )
        return out

    def result_profile(self) -> BridgeProfile:
        assert self.profile is not None
        cols = self.columns()
        used = sorted({s for c in cols for s in c.sources()})
        keys = [k.strip() for k in self.keys.text().split(",") if k.strip()]
        prev = self.profile
        return BridgeProfile(
            name=self.name.text().strip() or tr("ops.br.untitled"),
            destination=self.dest.text().strip(),
            columns=cols,
            key_columns=keys,
            source_columns=used,
            output=self.fmt.currentData(),
            confirmed_roles=[c for c in prev.confirmed_roles if any(col.name == c for col in cols)],
            id=prev.id,
            version=prev.version,
        )

    def _save(self) -> None:
        self.saved.emit(json.dumps(self.result_profile().to_dict()))


class OutputStage(QScrollArea):
    open_stage = Signal(str)

    def __init__(self, ctl: OpsController) -> None:
        super().__init__()
        self.ctl = ctl
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        host = QWidget()
        host.setObjectName("Transparent")
        self.setWidget(host)
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(12)

        # proposed output
        self.summary_card = Card(padding=14, spacing=6)
        head = QHBoxLayout()
        head.addWidget(label(tr("ops.out.title"), "subtitle"))
        head.addStretch(1)
        self.recheck_btn = button(tr("ops.out.recheck"), "primary", "refresh", on_click=self.recheck)
        head.addWidget(self.recheck_btn)
        self.summary_card.lay.addLayout(head)
        self.summary = label(tr("ops.out.not_built"), "body", wrap=True)
        self.summary_card.lay.addWidget(self.summary)
        self.recheck_note = label("", "caption", wrap=True)
        self.summary_card.lay.addWidget(self.recheck_note)
        self.goto_cases = button(
            tr("ops.out.review_new"), "link", on_click=lambda: self.open_stage.emit("resolve")
        )
        self.goto_cases.hide()
        self.summary_card.lay.addWidget(self.goto_cases, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(self.summary_card)

        # destination profile
        dest = Card(padding=14, spacing=8)
        drow = QHBoxLayout()
        drow.addWidget(label(tr("ops.br.profile"), "subtitle"))
        self.profile_combo = SafeComboBox()
        self.profile_combo.setMinimumWidth(260)
        self.profile_combo.currentIndexChanged.connect(self._profile_chosen)
        drow.addWidget(self.profile_combo, 1)
        drow.addWidget(button(tr("ops.br.new"), "ghost", "plus", on_click=self.new_profile))
        self.edit_btn = button(tr("ops.br.edit"), "ghost", "edit", on_click=self.edit_profile)
        drow.addWidget(self.edit_btn)
        self.delete_btn = button(tr("ops.br.delete"), "ghost", "trash", on_click=self.delete_profile)
        drow.addWidget(self.delete_btn)
        dest.lay.addLayout(drow)
        self.profile_info = label("", "caption", wrap=True)
        dest.lay.addWidget(self.profile_info)
        lay.addWidget(dest)
        self.editor = BridgeEditor()
        self.editor.saved.connect(self._editor_saved)
        self.editor.cancelled.connect(lambda: self.editor.hide())
        self.editor.hide()
        lay.addWidget(self.editor)

        # source → destination → validation → export
        flow = Card(padding=14, spacing=8)
        self.stepper = Stepper(
            [
                tr("ops.br.step_source"),
                tr("ops.br.step_dest"),
                tr("ops.br.step_valid"),
                tr("ops.br.step_export"),
            ]
        )
        flow.lay.addWidget(self.stepper)
        self.tabs = Segmented()
        self.tabs.add("source", tr("ops.br.step_source"), "table")
        self.tabs.add("dest", tr("ops.br.step_dest"), "columns")
        self.tabs.add("valid", tr("ops.br.step_valid"), "shield")
        self.tabs.changed.connect(self._tab)
        flow.lay.addWidget(self.tabs, 0, Qt.AlignmentFlag.AlignLeft)
        self.views = QStackedWidget()
        self.src_model = FrameModel(show_row=True)
        self.src_table = DataTable(self.src_model)
        self.dst_model = FrameModel(show_row=False)
        self.dst_table = DataTable(self.dst_model)
        self.valid_host = QWidget()
        self.valid_lay = QVBoxLayout(self.valid_host)
        self.valid_lay.setContentsMargins(0, 0, 0, 0)
        self.issues = QListWidget()
        self.issues.setProperty("surface", "plain")
        self.confirms = QVBoxLayout()
        self.valid_lay.addLayout(self.confirms)
        self.valid_lay.addWidget(self.issues, 1)
        for w in (self.src_table, self.dst_table, self.valid_host):
            w.setMinimumHeight(300)
            self.views.addWidget(w)
        flow.lay.addWidget(self.views)
        erow = QHBoxLayout()
        self.valid_badge = Badge("", "info")
        erow.addWidget(self.valid_badge)
        erow.addStretch(1)
        self.export_btn = button(tr("ops.br.export"), "primary", "export", on_click=self.export)
        erow.addWidget(self.export_btn)
        flow.lay.addLayout(erow)
        lay.addWidget(flow)
        lay.addStretch(1)

        self.output: ProposedOutput | None = None
        self.result: BridgeResult | None = None
        self.profile: BridgeProfile | None = None

    # ------------------------------------------------------------------ data
    def refresh(self) -> None:
        op = self.ctl.op
        if op is None:
            return
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItem(tr("ops.br.source_layout"), SOURCE_LAYOUT)
        for row in self.ctl.store.profile_rows():
            self.profile_combo.addItem(
                tr("ops.br.profile_item", name=row["name"], version=row["version"]), row["id"]
            )
        self.profile_combo.setCurrentIndex(
            max(self.profile_combo.findData(op.profile_id or SOURCE_LAYOUT), 0)
        )
        self.profile_combo.blockSignals(False)
        self.edit_btn.setEnabled(bool(op.profile_id))
        self.delete_btn.setEnabled(bool(op.profile_id))
        self.rebuild()

    def rebuild(self) -> None:
        """Build the proposed output from accepted decisions and transform it (quick, no engine run)."""
        op = self.ctl.op
        role = output_role(op) if op else ""
        if (
            op is None
            or role not in self.ctl.datasets
            or self.ctl.store.last_run(op.id, self.ctl.service.task(op)) is None
        ):
            self.summary.setText(tr("ops.out.not_built"))
            self.src_model.set_frame(__import__("polars").DataFrame())
            self.dst_model.set_frame(__import__("polars").DataFrame())
            self._set_valid(None)
            return
        try:
            out = self.ctl.service.proposed_output(op, self.ctl.datasets)
        except Exception as exc:
            self.summary.setText(error_text(exc))
            return
        self.output = out
        self.summary.setText(
            tr(
                "ops.out.summary",
                source=f"{out.source_rows:,}",
                output=f"{out.output_rows:,}",
                changed=len(out.changes),
                excluded=len({e.row for e in out.excluded}),
            )
            + ("" if out.reconciled else "  " + tr("ops.out.not_reconciled", n=len(out.problems)))
        )
        marks = {ch.row: {ch.column: "info"} for ch in out.changes}
        self.src_model.set_frame(out.df.head(500))
        self.src_model.set_marks(marks)
        self.src_table.fit_columns()
        mapping = self.ctl.store.mappings(op.id).get(role, {})
        self.profile = active_profile(
            self.ctl.service, op, [c for c in out.df.columns if c != ROW_COL], mapping
        )
        info = self.profile.destination or ""
        self.profile_info.setText(
            tr("ops.br.source_layout_info")
            if self.profile.id == "source-layout"
            else tr(
                "ops.br.profile_info",
                dest=info or "—",
                n=len(self.profile.columns),
                fmt=self.profile.output.upper(),
                version=self.profile.version,
            )
        )
        self.result = transform(out.df, self.profile)
        self.dst_model.set_frame(self.result.export_frame().head(500))
        self.dst_table.fit_columns()
        self._set_valid(self.result)
        motion.fade_in(self.views, motion.FAST)

    def _set_valid(self, res: BridgeResult | None) -> None:
        self.issues.clear()
        clear_layout(self.confirms)
        if res is None:
            self.valid_badge.setText(tr("ops.br.not_ready"))
            self.valid_badge.set_tone("info")
            self.export_btn.setEnabled(False)
            self.stepper.set_state(0, 0)
            return
        for i in res.issues[:400]:
            where = tr("ops.br.at_row", row=i.row) if i.row is not None else ""
            text = tr(
                i.code, column=i.column or "", **{k: v for k, v in i.params.items() if k != "value_present"}
            )
            prefix = {"block": "✕", "confirm": "!", "info": "i"}[i.level]
            it = QListWidgetItem(f"{prefix}  {i.column + ' · ' if i.column else ''}{text} {where}".strip())
            self.issues.addItem(it)
        for i in res.confirmations:
            cb = RingCheckBox(tr("ops.br.confirm_role", column=i.column or ""))
            cb.toggled.connect(partial(self._role_toggled, i.column))
            self.confirms.addWidget(cb)
        if res.ok:
            self.valid_badge.setText(tr("ops.br.valid", rows=f"{res.output_rows:,}"))
            self.valid_badge.set_tone("success")
            self.stepper.set_state(3, 3)
        else:
            self.valid_badge.setText(
                tr("ops.br.invalid", blocks=len(res.blocks), confirm=len(res.confirmations))
            )
            self.valid_badge.set_tone("error" if res.blocks else "review")
            self.stepper.set_state(2, 2)
        self.export_btn.setEnabled(res.ok)

    def _tab(self, key: str) -> None:
        self.views.setCurrentIndex({"source": 0, "dest": 1, "valid": 2}[key])
        current = self.views.currentWidget()
        if current is not None:
            motion.fade_in(current, motion.FAST)

    # ------------------------------------------------------------------ profiles
    def _profile_chosen(self, _i: int) -> None:
        op = self.ctl.op
        if op is None:
            return
        pid = self.profile_combo.currentData()
        self.ctl.store.set_profile(op.id, None if pid == SOURCE_LAYOUT else pid, self.ctl.reviewer())
        self.ctl.notify()
        self.edit_btn.setEnabled(pid != SOURCE_LAYOUT)
        self.delete_btn.setEnabled(pid != SOURCE_LAYOUT)
        self.editor.hide()
        self.rebuild()

    def _sources(self) -> list[str]:
        if self.output is not None:
            return [c for c in self.output.df.columns if c != ROW_COL]
        op = self.ctl.op
        ds = self.ctl.datasets.get(output_role(op)) if op else None
        return ds.columns if ds is not None else []

    def new_profile(self) -> None:
        sources = self._sources()
        prof = BridgeProfile(
            name=tr("ops.br.untitled"), columns=[DestColumn(name=c, source=c) for c in sources]
        )
        self.editor.load(prof, sources)
        self.editor.show()
        motion.slide_fade_in(self.editor, 0, 8, motion.NORMAL)

    def edit_profile(self) -> None:
        op = self.ctl.op
        if op is None or not op.profile_id:
            return
        row = self.ctl.store.profile_row(op.profile_id)
        if row is None:
            return
        self.editor.load(
            BridgeProfile.from_dict(json.loads(row["definition_json"]), row["version"]), self._sources()
        )
        self.editor.show()
        motion.slide_fade_in(self.editor, 0, 8, motion.NORMAL)

    def _editor_saved(self, payload: str) -> None:
        op = self.ctl.op
        if op is None:
            return
        prof = BridgeProfile.from_dict(json.loads(payload))
        if any(r["name"] == prof.name and r["id"] != prof.id for r in self.ctl.store.profile_rows()):
            toast(self, tr("ops.br.name_taken"), "error")
            return
        res = transform(self.output.df, prof) if self.output is not None else None
        status = "valid" if res is not None and res.ok else "needs_attention"
        version = self.ctl.store.save_profile(prof.id, prof.name, prof.to_dict(), status)
        self.ctl.store.set_profile(op.id, prof.id, self.ctl.reviewer())
        self.ctl.store.audit(
            op.id,
            "bridge.profile_saved",
            "bridge_profile",
            prof.id,
            after={"name": prof.name, "version": version, "columns": len(prof.columns)},
            entered_by=self.ctl.reviewer(),
        )
        self.editor.hide()
        toast(self, tr("ops.br.saved", name=prof.name, version=version), "success")
        self.ctl.notify()
        self.refresh()

    def delete_profile(self) -> None:
        op = self.ctl.op
        if op is None or not op.profile_id:
            return
        ans = QMessageBox.question(self, tr("ops.br.delete"), tr("ops.br.delete_confirm"))
        if ans != QMessageBox.StandardButton.Yes:
            return
        pid = op.profile_id
        self.ctl.store.set_profile(op.id, None, self.ctl.reviewer())
        self.ctl.store.delete_profile(pid)
        self.ctl.notify()
        self.refresh()

    def _role_toggled(self, column: str | None, on: bool) -> None:
        if on:
            self._confirm_role(column)

    def _confirm_role(self, column: str | None) -> None:
        op = self.ctl.op
        if op is None or not op.profile_id or column is None:
            return
        row = self.ctl.store.profile_row(op.profile_id)
        if row is None:
            return
        prof = BridgeProfile.from_dict(json.loads(row["definition_json"]), row["version"])
        if column not in prof.confirmed_roles:
            prof.confirmed_roles.append(column)
        self.ctl.store.save_profile(prof.id, prof.name, prof.to_dict(), row["last_status"])
        self.ctl.store.audit(
            op.id,
            "bridge.role_confirmed",
            "bridge_profile",
            prof.id,
            after={"column": column},
            entered_by=self.ctl.reviewer(),
        )
        self.ctl.notify()
        self.refresh()

    # ------------------------------------------------------------------ actions
    def recheck(self) -> None:
        op = self.ctl.op
        if op is None or output_role(op) not in self.ctl.datasets:
            toast(self, tr("ops.out.need_files"), "review")
            return

        def done(result: Any) -> None:
            _out, res = result
            introduced = self.ctl.service.unresolved_in_output(op, self.ctl.datasets, res)
            self.recheck_note.setText(
                tr("ops.out.recheck_result", findings=len(res.findings), introduced=len(introduced))
            )
            self.goto_cases.setVisible(bool(introduced))
            self.ctl.notify()
            self.rebuild()

        self.ctl.run(lambda _p: self.ctl.service.recheck_sync(op, self.ctl.datasets), done)

    def export(self) -> None:
        op = self.ctl.op
        if op is None or self.result is None or self.profile is None or not self.result.ok:
            return
        ext = self.profile.output
        name = (
            sanitize_filename(
                f"{self.profile.name if self.profile.id != 'source-layout' else op.name} {op.period} proposed"
            )
            + f".{ext}"
        )
        path = dialogs.save_file(
            self, tr("ops.br.export"), str(__import__("pathlib").Path(op.workspace) / name), f"*.{ext}"
        )
        if not path:
            return
        from pathlib import Path

        from hrflow.utils.paths import validate_output_path

        try:
            protected = [f.path for f in self.ctl.store.active_files(op.id).values()]
            target = validate_output_path(path, protected)
            write_output(Path(target), self.result, self.profile)
        except Exception as exc:
            toast(self, error_text(exc), "error")
            return
        self.ctl.store.audit(
            op.id,
            "bridge.exported",
            "bridge_profile",
            self.profile.id,
            after={
                "file": Path(path).name,
                "rows": self.result.output_rows,
                "profile_version": self.profile.version,
            },
            entered_by=self.ctl.reviewer(),
        )
        self.stepper.set_state(4, 3)
        toast(self, tr("ops.br.exported", file=Path(path).name), "success")
