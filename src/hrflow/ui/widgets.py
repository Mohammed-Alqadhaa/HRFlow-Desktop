"""Reusable form widgets: file slots, column mapping and task options."""

from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from hrflow.app.tasks import OptionSpec, RoleSpec, SlotSpec
from hrflow.core.errors import EncodingConfirmationRequired, HRFlowError
from hrflow.core.models import Dataset
from hrflow.i18n import tr
from hrflow.importers.loader import ImportRequest, file_sheets, load
from hrflow.ui.workers import Worker, start

log = logging.getLogger(__name__)
FILE_FILTER = "Spreadsheets (*.xlsx *.xlsm *.xls *.csv *.txt)"
WEEKDAYS = [
    (6, "day.sun"),
    (0, "day.mon"),
    (1, "day.tue"),
    (2, "day.wed"),
    (3, "day.thu"),
    (4, "day.fri"),
    (5, "day.sat"),
]


def compact_combo() -> QComboBox:
    """A combo box whose minimum width does not grow with long column names."""
    c = QComboBox()
    c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    c.setMinimumContentsLength(14)
    return c


def show_error(parent: QWidget | None, exc: BaseException) -> None:
    msg = (
        exc.user_message() if isinstance(exc, HRFlowError) else tr("err.unexpected", kind=type(exc).__name__)
    )
    QMessageBox.warning(parent, tr("app.error_title"), msg)


class EncodingDialog(QDialog):
    """Asks the user to confirm the encoding of a CSV that is not UTF-8."""

    def __init__(self, exc: EncodingConfirmationRequired, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("enc.title"))
        self.setMinimumWidth(620)
        lay = QVBoxLayout(self)
        info = QLabel(tr("enc.text", file=Path(exc.path).name))
        info.setWordWrap(True)
        lay.addWidget(info)
        self.combo = QComboBox()
        for enc in exc.candidates:
            self.combo.addItem(tr("enc." + enc) if tr("enc." + enc) != "enc." + enc else enc, enc)
        if exc.suggested:
            self.combo.setCurrentIndex(max(0, self.combo.findData(exc.suggested)))
        lay.addWidget(self.combo)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        lay.addWidget(self.preview)
        self._candidates = exc.candidates
        self.combo.currentIndexChanged.connect(self._update)
        self._update()
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _update(self) -> None:
        self.preview.setPlainText(self._candidates.get(self.combo.currentData(), ""))

    def encoding(self) -> str:
        return str(self.combo.currentData())


class SheetPickDialog(QDialog):
    def __init__(self, file: str, sheets: list[tuple[str, bool]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("sheet.pick_title"))
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("sheet.pick_text", file=Path(file).name)))
        self.list = QListWidget()
        for name, visible in sheets:
            it = QListWidgetItem(name + ("" if visible else f" ({tr('sheet.hidden')})"))
            it.setData(Qt.ItemDataRole.UserRole, name)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if visible else Qt.CheckState.Unchecked)
            self.list.addItem(it)
        lay.addWidget(self.list)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def selected(self) -> list[str]:
        return [
            self.list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.list.count())
            if self.list.item(i).checkState() == Qt.CheckState.Checked
        ]


class DropZone(QFrame):
    files_dropped = Signal(list)

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        self.label = QLabel(text)
        self.label.setObjectName("Muted")
        self.label.setWordWrap(True)
        lay.addWidget(self.label, 1)
        self.button = QPushButton(tr("file.choose"))
        lay.addWidget(self.button)

    def dragEnterEvent(self, e: QDragEnterEvent) -> None:
        if e.mimeData().hasUrls():
            self.setProperty("active", True)
            self.style().polish(self)
            e.acceptProposedAction()

    def dragLeaveEvent(self, e) -> None:
        self.setProperty("active", False)
        self.style().polish(self)

    def dropEvent(self, e: QDropEvent) -> None:
        self.setProperty("active", False)
        self.style().polish(self)
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)


class FileSlot(QFrame):
    """Import area for one input: choose/drop file(s), sheet, header row, progress and cancel."""

    changed = Signal()
    preview_requested = Signal(object)

    def __init__(self, spec: SlotSpec, max_bytes: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.spec = spec
        self.max_bytes = max_bytes
        self.datasets: list[Dataset] = []
        self._requests: list[ImportRequest] = []
        self._worker: Worker | None = None
        self._sheets: list[tuple[str, bool]] = []
        self._file: str | None = None
        self._encoding: str | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        head = QHBoxLayout()
        title = QLabel(tr(spec.label) + ("" if spec.required else f"  ({tr('common.optional')})"))
        title.setObjectName("SectionTitle")
        head.addWidget(title, 1)
        self.clear_btn = QPushButton(tr("file.clear"))
        self.clear_btn.clicked.connect(self.clear)
        self.clear_btn.setVisible(False)
        head.addWidget(self.clear_btn)
        lay.addLayout(head)
        if spec.help:
            h = QLabel(tr(spec.help))
            h.setObjectName("Help")
            h.setWordWrap(True)
            lay.addWidget(h)

        self.drop = DropZone(tr("file.drop_many") if spec.multiple else tr("file.drop"))
        self.drop.button.clicked.connect(self.choose)
        self.drop.files_dropped.connect(self.add_files)
        lay.addWidget(self.drop)

        opts = QHBoxLayout()
        self.sheet_label = QLabel(tr("file.sheet"))
        self.sheet_combo = compact_combo()
        self.sheet_combo.currentIndexChanged.connect(self._sheet_changed)
        self.header_label = QLabel(tr("file.header_row"))
        self.header_spin = QSpinBox()
        self.header_spin.setRange(0, 100)
        self.header_spin.setSpecialValueText(tr("file.auto"))
        self.header_spin.setValue(0)
        self.header_spin.setToolTip(tr("file.header_help"))
        self.header_spin.editingFinished.connect(self._reload_single)
        for w in (self.sheet_label, self.sheet_combo, self.header_label, self.header_spin):
            opts.addWidget(w)
        opts.addStretch(1)
        lay.addLayout(opts)
        self.files_list = QListWidget()
        self.files_list.setMaximumHeight(110)
        self.files_list.itemDoubleClicked.connect(self._preview_item)
        lay.addWidget(self.files_list)

        prog = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.cancel_btn = QPushButton(tr("common.cancel"))
        self.cancel_btn.clicked.connect(self.cancel)
        prog.addWidget(self.progress, 1)
        prog.addWidget(self.cancel_btn)
        lay.addLayout(prog)
        self.info = QLabel("")
        self.info.setObjectName("Muted")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        self._set_busy(False)
        self._refresh()

    # ------------------------------------------------------------------ state
    def _set_busy(self, busy: bool) -> None:
        self.progress.setVisible(busy)
        self.cancel_btn.setVisible(busy)
        self.drop.setEnabled(not busy)
        self.sheet_combo.setEnabled(not busy)
        self.header_spin.setEnabled(not busy)
        if busy:
            self.progress.setValue(0)

    def busy(self) -> bool:
        return self._worker is not None

    def _refresh(self) -> None:
        single = not self.spec.multiple
        has_sheets = single and len(self._sheets) > 1
        self.sheet_label.setVisible(has_sheets)
        self.sheet_combo.setVisible(has_sheets)
        self.header_label.setVisible(single and self._file is not None)
        self.header_spin.setVisible(single and self._file is not None)
        self.files_list.setVisible(self.spec.multiple and bool(self.datasets))
        self.clear_btn.setVisible(bool(self.datasets) or self._file is not None)
        if single and self.datasets:
            ds = self.datasets[0]
            self.info.setText(
                tr(
                    "file.loaded",
                    file=ds.label,
                    rows=f"{ds.height:,}",
                    cols=len(ds.columns),
                    header=ds.source.header_row,
                )
                + (f"  ·  {tr('file.encoding')}: {ds.source.encoding}" if ds.source.encoding else "")
                + (f"  ·  {tr('file.notices', count=len(ds.notices))}" if ds.notices else "")
            )
            self.info.setToolTip("\n".join(n.message() for n in ds.notices))
        elif self.spec.multiple and self.datasets:
            self.info.setText(
                tr(
                    "file.loaded_many",
                    count=len(self.datasets),
                    rows=f"{sum(d.height for d in self.datasets):,}",
                )
            )
        else:
            self.info.setText(tr("file.none"))
        self.files_list.clear()
        if self.spec.multiple:
            for d in self.datasets:
                self.files_list.addItem(f"{d.label} — {d.height:,} × {len(d.columns)}")

    def clear(self) -> None:
        self.cancel()
        self.datasets = []
        self._file = None
        self._sheets = []
        self._encoding = None
        self.sheet_combo.blockSignals(True)
        self.sheet_combo.clear()
        self.sheet_combo.blockSignals(False)
        self._refresh()
        self.changed.emit()

    # ------------------------------------------------------------------ input
    def choose(self) -> None:
        start_dir = ""
        if self.spec.multiple:
            paths, _ = QFileDialog.getOpenFileNames(self, tr("file.choose"), start_dir, FILE_FILTER)
        else:
            path, _ = QFileDialog.getOpenFileName(self, tr("file.choose"), start_dir, FILE_FILTER)
            paths = [path] if path else []
        if paths:
            self.add_files(paths)

    def add_files(self, paths: list[str]) -> None:
        if self.busy():
            return
        if not self.spec.multiple:
            paths = paths[:1]
        requests: list[ImportRequest] = []
        for p in paths:
            try:
                kind, sheets = file_sheets(p, self.max_bytes)
            except Exception as exc:
                show_error(self, exc)
                return
            if self.spec.multiple:
                names = [s for s, _v in sheets]
                if len(sheets) > 1:
                    dlg = SheetPickDialog(p, sheets, self)
                    if dlg.exec() != QDialog.DialogCode.Accepted:
                        continue
                    names = dlg.selected()
                requests += [ImportRequest(p, sheet=n or None) for n in names]
            else:
                self._file = p
                self._encoding = None
                self._sheets = sheets if kind != "csv" else []
                self.sheet_combo.blockSignals(True)
                self.sheet_combo.clear()
                for name, visible in self._sheets:
                    self.sheet_combo.addItem(name + ("" if visible else f" ({tr('sheet.hidden')})"), name)
                first_visible = next((i for i, (_n, v) in enumerate(self._sheets) if v), 0)
                self.sheet_combo.setCurrentIndex(first_visible)
                self.sheet_combo.blockSignals(False)
                self.header_spin.setValue(0)
                requests = [self._single_request()]
        if requests:
            self._run(requests, replace=not self.spec.multiple)

    def _single_request(self) -> ImportRequest:
        assert self._file is not None
        sheet = self.sheet_combo.currentData() if self._sheets else None
        header = self.header_spin.value() or None
        return ImportRequest(self._file, sheet=sheet, encoding=self._encoding, header_row=header)

    def _sheet_changed(self) -> None:
        self.header_spin.setValue(0)
        self._reload_single()

    def _reload_single(self) -> None:
        if self.spec.multiple or self._file is None or self.busy():
            return
        self._run([self._single_request()], replace=True)

    # ------------------------------------------------------------------ worker
    def _run(self, requests: list[ImportRequest], replace: bool) -> None:
        max_bytes = self.max_bytes

        def job(progress, reqs):
            out = []
            for i, r in enumerate(reqs):
                out.append(load(r, progress.sub(i / len(reqs), (i + 1) / len(reqs)), max_bytes))
            return out

        self._pending = (requests, replace)
        self._set_busy(True)
        self.info.setText(tr("file.loading"))
        w = Worker(job, requests)
        w.signals.progress.connect(lambda f, _s: self.progress.setValue(int(f * 100)))
        w.signals.done.connect(self._loaded)
        w.signals.failed.connect(self._failed)
        w.signals.cancelled.connect(self._cancelled)
        self._worker = start(w)

    def cancel(self) -> None:
        if self._worker:
            self._worker.cancel()

    def _loaded(self, datasets: list[Dataset]) -> None:
        self._worker = None
        self._set_busy(False)
        _reqs, replace = self._pending
        if replace:
            self.datasets = datasets
        else:
            self.datasets = [*self.datasets, *datasets]
        self._refresh()
        self.changed.emit()
        if datasets:
            self.preview_requested.emit(datasets[-1])

    def _failed(self, exc: BaseException) -> None:
        self._worker = None
        self._set_busy(False)
        reqs, replace = self._pending
        if isinstance(exc, EncodingConfirmationRequired):
            dlg = EncodingDialog(exc, self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                enc = dlg.encoding()
                if not self.spec.multiple:
                    self._encoding = enc
                new = [
                    ImportRequest(r.path, r.sheet, enc, r.delimiter, r.header_row)
                    if Path(r.path) == Path(exc.path)
                    else r
                    for r in reqs
                ]
                self._run(new, replace)
                return
        else:
            show_error(self, exc)
        self._refresh()

    def _cancelled(self) -> None:
        self._worker = None
        self._set_busy(False)
        self._refresh()
        self.info.setText(tr("file.cancelled"))

    def _preview_item(self, item: QListWidgetItem) -> None:
        row = self.files_list.row(item)
        if 0 <= row < len(self.datasets):
            self.preview_requested.emit(self.datasets[row])

    def remove_selected(self) -> None:
        row = self.files_list.currentRow()
        if 0 <= row < len(self.datasets):
            del self.datasets[row]
            self._refresh()
            self.changed.emit()


class CheckList(QListWidget):
    """Multi-column picker (checkable list)."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMaximumHeight(130)
        self.itemChanged.connect(lambda _i: self.changed.emit())

    def set_items(self, items: list[str], checked: list[str]) -> None:
        self.blockSignals(True)
        self.clear()
        for c in items:
            it = QListWidgetItem(c)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if c in checked else Qt.CheckState.Unchecked)
            self.addItem(it)
        self.blockSignals(False)

    def checked(self) -> list[str]:
        return [
            self.item(i).text()
            for i in range(self.count())
            if self.item(i).checkState() == Qt.CheckState.Checked
        ]


class RoleMapper(QFrame):
    """Column mapping for one slot: one combo per single role, a check list per multi role."""

    changed = Signal()

    def __init__(self, roles: tuple[RoleSpec, ...], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.roles = roles
        self.form = QFormLayout(self)
        self.form.setContentsMargins(4, 4, 4, 4)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.widgets: dict[str, QComboBox | CheckList] = {}
        for r in roles:
            label = tr(r.label) + (" *" if r.required else "")
            w: QComboBox | CheckList
            if r.multi:
                checklist = CheckList()
                checklist.changed.connect(self.changed)
                w = checklist
            else:
                combo = compact_combo()
                combo.currentIndexChanged.connect(lambda _i: self.changed.emit())
                w = combo
            self.widgets[r.id] = w
            self.form.addRow(label, w)

    def set_columns(self, columns: list[str], mapping: dict[str, Any]) -> None:
        for r in self.roles:
            w = self.widgets[r.id]
            value = mapping.get(r.id)
            if isinstance(w, CheckList):
                w.set_items(columns, value if isinstance(value, list) else ([value] if value else []))
            else:
                w.blockSignals(True)
                w.clear()
                w.addItem(tr("map.not_used"), None)
                for c in columns:
                    w.addItem(c, c)
                idx = w.findData(value) if value else 0
                w.setCurrentIndex(max(idx, 0))
                w.blockSignals(False)
        self.changed.emit()

    def mapping(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for rid, w in self.widgets.items():
            out[rid] = w.checked() if isinstance(w, CheckList) else w.currentData()
        return out

    def missing_required(self) -> list[str]:
        m = self.mapping()
        return [tr(r.label) for r in self.roles if r.required and not m.get(r.id)]


class DaysWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.boxes: dict[int, QCheckBox] = {}
        for i, (d, key) in enumerate(WEEKDAYS):
            cb = QCheckBox(tr(key + ".short"))
            cb.setToolTip(tr(key))
            self.boxes[d] = cb
            lay.addWidget(cb, i // 4, i % 4)

    def set_value(self, days: list[int]) -> None:
        for d, cb in self.boxes.items():
            cb.setChecked(d in days)

    def value(self) -> list[int]:
        return [d for d, cb in self.boxes.items() if cb.isChecked()]


class OptDate(QWidget):
    """Optional date: a checkbox enables the date editor."""

    def __init__(self, parent: QWidget | None = None, optional: bool = True) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.enabled = QCheckBox(tr("opt.use_date"))
        self.edit = QDateEdit()
        self.edit.setCalendarPopup(True)
        self.edit.setDisplayFormat("yyyy-MM-dd")
        self.edit.setDate(QDate.currentDate())
        self.optional = optional
        if optional:
            lay.addWidget(self.enabled)
            self.enabled.toggled.connect(self.edit.setEnabled)
            self.edit.setEnabled(False)
        lay.addWidget(self.edit, 1)

    def set_value(self, v: Any) -> None:
        if v:
            d = v if isinstance(v, dt.date) else dt.date.fromisoformat(str(v))
            self.edit.setDate(QDate(d.year, d.month, d.day))
            self.enabled.setChecked(True)
        else:
            self.edit.setDate(QDate.currentDate())
            self.enabled.setChecked(False)

    def value(self) -> str | None:
        if self.optional and not self.enabled.isChecked():
            return None
        q = self.edit.date()
        return dt.date(q.year(), q.month(), q.day()).isoformat()


class OptionsForm(QFrame):
    def __init__(self, options: tuple[OptionSpec, ...], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.specs = options
        self.form = QFormLayout(self)
        self.form.setContentsMargins(4, 4, 4, 4)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.widgets: dict[str, QWidget] = {}
        for o in options:
            w = self._make(o)
            self.widgets[o.id] = w
            if o.help:
                w.setToolTip(tr(o.help))
            if o.kind == "bool":
                self.form.addRow(w)
            else:
                self.form.addRow(tr(o.label), w)
            if (o.help and o.kind in ("multiline", "choice")) or (o.help and o.kind == "bool"):
                h = QLabel(tr(o.help))
                h.setObjectName("Help")
                h.setWordWrap(True)
                self.form.addRow(h)
        self.reset()

    def _make(self, o: OptionSpec) -> QWidget:
        if o.kind == "bool":
            cb = QCheckBox(tr(o.label))
            if o.confirm:
                cb.toggled.connect(lambda on, c=cb, key=o.confirm: self._confirm(c, on, key))
            return cb
        if o.kind == "int":
            sp = QSpinBox()
            sp.setRange(o.minimum, o.maximum)
            return sp
        if o.kind == "choice":
            cmb = compact_combo()
            for value, label in o.choices:
                cmb.addItem(tr(label), value)
            return cmb
        if o.kind == "multiline":
            te = QPlainTextEdit()
            te.setMaximumHeight(90)
            return te
        if o.kind in ("date", "optdate"):
            return OptDate(optional=o.kind == "optdate")
        if o.kind == "days":
            return DaysWidget()
        return QLineEdit()

    def _confirm(self, cb: QCheckBox, on: bool, key: str) -> None:
        if not on:
            return
        ans = QMessageBox.question(self, tr("app.confirm_title"), tr(key))
        if ans != QMessageBox.StandardButton.Yes:
            cb.blockSignals(True)
            cb.setChecked(False)
            cb.blockSignals(False)

    def reset(self) -> None:
        self.set_values({o.id: o.default for o in self.specs})

    def set_values(self, values: dict[str, Any]) -> None:
        for o in self.specs:
            if o.id not in values:
                continue
            v = values[o.id]
            w = self.widgets[o.id]
            if isinstance(w, QCheckBox):
                w.blockSignals(True)
                w.setChecked(bool(v))
                w.blockSignals(False)
            elif isinstance(w, QSpinBox):
                w.setValue(int(v or 0))
            elif isinstance(w, QComboBox):
                i = w.findData(v)
                w.setCurrentIndex(max(i, 0))
            elif isinstance(w, QPlainTextEdit):
                w.setPlainText(str(v or ""))
            elif isinstance(w, OptDate):
                w.set_value(v)
            elif isinstance(w, DaysWidget):
                w.set_value(list(v or []))
            elif isinstance(w, QLineEdit):
                w.setText("" if v is None else str(v))

    def values(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for o in self.specs:
            w = self.widgets[o.id]
            if isinstance(w, QCheckBox):
                out[o.id] = w.isChecked()
            elif isinstance(w, QSpinBox):
                out[o.id] = w.value()
            elif isinstance(w, QComboBox):
                out[o.id] = w.currentData()
            elif isinstance(w, QPlainTextEdit):
                out[o.id] = w.toPlainText()
            elif isinstance(w, OptDate | DaysWidget):
                out[o.id] = w.value()
            elif isinstance(w, QLineEdit):
                out[o.id] = w.text()
        return out
