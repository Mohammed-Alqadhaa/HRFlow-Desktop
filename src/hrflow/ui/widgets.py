"""Form widgets: file cards, column mapping, and task options with progressive disclosure."""

from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path
from typing import Any, ClassVar

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QDragEnterEvent, QDropEvent, QMouseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from hrflow.app.tasks import OptionSpec, RoleSpec, SlotSpec, is_essential
from hrflow.core.errors import EncodingConfirmationRequired, HRFlowError
from hrflow.core.models import Dataset
from hrflow.i18n import tr
from hrflow.importers.loader import ImportRequest, file_sheets, load
from hrflow.ui import dialogs, icons, motion
from hrflow.ui.components import Expander, InfoTip, button, icon_button, label
from hrflow.ui.guards import RingCheckBox, SafeComboBox, SafeSpinBox
from hrflow.ui.theme import set_props
from hrflow.ui.workers import Worker, start
from hrflow.utils.text import isolate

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
    c = SafeComboBox()
    c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    c.setMinimumContentsLength(12)
    c.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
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
        self.setMinimumWidth(600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        lay.addWidget(label(tr("enc.title"), "title"))
        lay.addWidget(label(tr("enc.text", file=isolate(Path(exc.path).name)), "muted", wrap=True))
        self.combo = SafeComboBox()
        for enc in exc.candidates:
            name = tr("enc." + enc)
            self.combo.addItem(name if name != "enc." + enc else enc, enc)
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
        bb.button(QDialogButtonBox.StandardButton.Ok).setProperty("variant", "primary")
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
        lay.setContentsMargins(20, 18, 20, 18)
        lay.addWidget(label(tr("sheet.pick_text", file=isolate(Path(file).name)), wrap=True))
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


class DropFrame(QFrame):
    """A frame accepting dropped files (used by file cards and the empty workspace)."""

    files_dropped = Signal(list)

    def __init__(self, surface: str = "drop") -> None:
        super().__init__()
        self.setProperty("surface", surface)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, e: QDragEnterEvent) -> None:
        if e.mimeData().hasUrls():
            set_props(self, active=True)
            e.acceptProposedAction()

    def dragLeaveEvent(self, e) -> None:
        set_props(self, active=False)

    def dropEvent(self, e: QDropEvent) -> None:
        set_props(self, active=False)
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)


class FileSlot(QWidget):
    """One input: drop/browse, sheet choice, progress with cancel, compact loaded summary."""

    changed = Signal()
    preview_requested = Signal(object)

    def __init__(self, spec: SlotSpec, max_bytes: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.spec = spec
        self.max_bytes = max_bytes
        self.datasets: list[Dataset] = []
        self._worker: Worker | None = None
        self._sheets: list[tuple[str, bool]] = []
        self._file: str | None = None
        self._encoding: str | None = None
        self._header: int | None = None
        self._pending: tuple[list[ImportRequest], bool] = ([], True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(6)
        self.title = label(tr(spec.label), "subtitle")
        head.addWidget(self.title)
        if not spec.required:
            head.addWidget(label(tr("common.optional"), "caption"))
        if spec.help:
            head.addWidget(InfoTip(tr(spec.help)))
        head.addStretch(1)
        outer.addLayout(head)

        # empty state: drop zone
        self.drop = DropFrame()
        self.drop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drop.files_dropped.connect(self.add_files)
        dl = QHBoxLayout(self.drop)
        dl.setContentsMargins(12, 10, 10, 10)
        dl.setSpacing(10)
        from hrflow.ui.paint import IconChip

        dl.addWidget(IconChip("upload", "accent", 32, 16))
        # the button keeps its width ("Choose file…" was clipped in a narrow column); in a narrow slot
        # the hint steps aside (it stays as the tooltip) instead of wrapping word by word
        hint = tr("file.drop_short_many" if spec.multiple else "file.drop_short")
        self.drop_hint = label(hint, "muted")
        self.drop_hint.setMinimumWidth(0)
        self.drop.setToolTip(hint)
        dl.addWidget(self.drop_hint, 1)
        self.browse = button(tr("file.browse"), None, on_click=self.choose)
        self.browse.setMinimumWidth(self.browse.sizeHint().width())
        self.browse.setAccessibleName(f"{tr('file.browse')} - {tr(spec.label)}")
        dl.addWidget(self.browse)
        self.drop.mouseReleaseEvent = self._drop_clicked  # type: ignore[method-assign]
        outer.addWidget(self.drop)

        # loaded state: compact card
        self.card = DropFrame("card")
        self.card.files_dropped.connect(self.add_files)
        cl = QVBoxLayout(self.card)
        cl.setContentsMargins(12, 10, 8, 10)
        cl.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(10)
        from hrflow.ui.components import ElideLabel
        from hrflow.ui.paint import IconChip

        row.addWidget(IconChip("table", "accent", 34, 17))
        names = QVBoxLayout()
        names.setSpacing(1)
        # long file names must not widen the setup rail: they elide (full text in the tooltip)
        self.name = ElideLabel("", "subtitle", mode=Qt.TextElideMode.ElideMiddle)
        self.info = ElideLabel("", "caption")
        names.addWidget(self.name)
        names.addWidget(self.info)
        row.addLayout(names, 1)
        self.notice_icon = QLabel()
        self.notice_icon.setVisible(False)
        row.addWidget(self.notice_icon)
        self.menu_btn = icon_button("more", tr("file.more"), self._show_menu, 28)
        row.addWidget(self.menu_btn)
        cl.addLayout(row)
        self.sheet_combo = compact_combo()
        self.sheet_combo.setAccessibleName(tr("file.sheet"))
        self.sheet_combo.currentIndexChanged.connect(self._sheet_changed)
        self.sheet_row = QWidget()
        sr = QHBoxLayout(self.sheet_row)
        sr.setContentsMargins(30, 0, 0, 0)
        sr.addWidget(label(tr("file.sheet"), "caption"))
        sr.addWidget(self.sheet_combo, 1)
        cl.addWidget(self.sheet_row)
        self.files_list = QListWidget()
        self.files_list.setProperty("surface", "plain")
        self.files_list.setMaximumHeight(120)
        self.files_list.itemClicked.connect(self._preview_item)
        cl.addWidget(self.files_list)
        outer.addWidget(self.card)

        prog = QHBoxLayout()
        prog.setSpacing(8)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.cancel_btn = icon_button("close", tr("common.cancel"), self.cancel, 24)
        prog.addWidget(self.progress, 1)
        prog.addWidget(self.cancel_btn)
        outer.addLayout(prog)
        self._set_busy(False)
        self._refresh()

    # ------------------------------------------------------------------ state

    def resizeEvent(self, e: Any) -> None:
        super().resizeEvent(e)
        hint = getattr(self, "drop_hint", None)
        if hint is not None:
            room = self.drop.width() - self.browse.sizeHint().width() - 80  # icon, spacing, margins
            hint.setVisible(room >= hint.sizeHint().width())

    def _drop_clicked(self, e: QMouseEvent) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self.choose()

    def _set_busy(self, busy: bool) -> None:
        self.progress.setVisible(busy)
        self.cancel_btn.setVisible(busy)
        self.drop.setEnabled(not busy)
        self.card.setEnabled(not busy)
        if busy:
            self.progress.setValue(0)
            self.info.setText(tr("file.loading"))

    def busy(self) -> bool:
        return self._worker is not None

    def _refresh(self) -> None:
        loaded = bool(self.datasets)
        self.drop.setVisible(not loaded)
        self.card.setVisible(loaded)
        single = not self.spec.multiple
        self.sheet_row.setVisible(single and len(self._sheets) > 1)
        self.files_list.setVisible(self.spec.multiple and loaded)
        if not loaded:
            self.info.setText("")
            return
        if single:
            ds = self.datasets[0]
            self.name.setText(isolate(ds.source.file_name))
            self.name.setToolTip(ds.source.path)
            parts = [tr("file.rows_cols", rows=f"{ds.height:,}", cols=len(ds.columns))]
            if ds.source.header_row > 1:
                parts.append(tr("file.header_at", row=ds.source.header_row))
            if ds.source.encoding and ds.source.encoding not in ("utf-8", "utf-8-sig"):
                parts.append(ds.source.encoding)
            self.info.setText(" · ".join(parts))
            notices = [n.message() for n in ds.notices]
            self.notice_icon.setVisible(bool(notices))
            if notices:
                self.notice_icon.setPixmap(icons.pixmap("info", "accent_fg", 16))
                self.notice_icon.setToolTip("\n".join(notices))
        else:
            self.name.setText(tr("file.loaded_many_short", count=len(self.datasets)))
            self.info.setText(tr("file.rows_total", rows=f"{sum(d.height for d in self.datasets):,}"))
            self.files_list.clear()
            for d in self.datasets:
                it = QListWidgetItem(icons.icon("table", "text2", 14), f"{isolate(d.label)}  ·  {d.height:,}")
                it.setToolTip(d.source.path)
                self.files_list.addItem(it)

    def clear(self) -> None:
        self.cancel()
        self.datasets = []
        self._file = None
        self._sheets = []
        self._encoding = None
        self._header = None
        self.sheet_combo.blockSignals(True)
        self.sheet_combo.clear()
        self.sheet_combo.blockSignals(False)
        self._refresh()
        self.changed.emit()

    def _show_menu(self) -> None:
        m = QMenu(self)
        add = QAction(
            icons.icon("plus" if self.spec.multiple else "refresh", "text", 16),
            tr("file.add_more" if self.spec.multiple else "file.replace"),
            m,
        )
        add.triggered.connect(self.choose)
        m.addAction(add)
        if not self.spec.multiple:
            hdr = QAction(icons.icon("table", "text", 16), tr("file.header_row_menu"), m)
            hdr.triggered.connect(self._ask_header)
            m.addAction(hdr)
        else:
            rem_sel = QAction(icons.icon("close", "text", 16), tr("file.remove_selected"), m)
            rem_sel.triggered.connect(self.remove_selected)
            m.addAction(rem_sel)
        m.addSeparator()
        rm = QAction(icons.icon("trash", "error", 16), tr("file.clear"), m)
        rm.triggered.connect(self.clear)
        m.addAction(rm)
        m.exec(self.menu_btn.mapToGlobal(self.menu_btn.rect().bottomLeft()))

    def _ask_header(self) -> None:
        value, ok = QInputDialog.getInt(
            self, tr("file.header_row_menu"), tr("file.header_help"), self._header or 0, 0, 100
        )
        if ok:
            self._header = value or None
            self._reload_single()

    # ------------------------------------------------------------------ input
    def choose(self) -> None:
        if self.busy():
            return
        if self.spec.multiple:
            paths = dialogs.open_files(self, tr(self.spec.label), "", FILE_FILTER)
        else:
            path = dialogs.open_file(self, tr(self.spec.label), "", FILE_FILTER)
            paths = [path] if path else []
        if paths:
            self.add_files(paths)

    def add_files(
        self,
        paths: list[str],
        sheet: str | None = None,
        encoding: str | None = None,
        header_row: int | None = None,
    ) -> None:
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
                if sheet is not None:
                    names = [sheet]
                elif len(sheets) > 1:
                    dlg = SheetPickDialog(p, sheets, self)
                    if dlg.exec() != QDialog.DialogCode.Accepted:
                        continue
                    names = dlg.selected()
                requests += [ImportRequest(p, sheet=n or None, encoding=encoding) for n in names]
            else:
                self._file = p
                self._encoding = encoding
                self._header = header_row
                self._sheets = sheets if kind != "csv" else []
                self.sheet_combo.blockSignals(True)
                self.sheet_combo.clear()
                for name, visible in self._sheets:
                    self.sheet_combo.addItem(name + ("" if visible else f" ({tr('sheet.hidden')})"), name)
                first_visible = next((i for i, (_n, v) in enumerate(self._sheets) if v), 0)
                idx = self.sheet_combo.findData(sheet) if sheet else first_visible
                self.sheet_combo.setCurrentIndex(max(idx, 0))
                self.sheet_combo.blockSignals(False)
                requests = [self._single_request()]
        if requests:
            self._run(requests, replace=not self.spec.multiple)

    def _single_request(self) -> ImportRequest:
        assert self._file is not None
        sheet = self.sheet_combo.currentData() if self._sheets else None
        return ImportRequest(self._file, sheet=sheet, encoding=self._encoding, header_row=self._header)

    def requests(self) -> list[ImportRequest]:
        """How the current datasets were imported (used to reopen recent work)."""
        return [
            ImportRequest(
                d.source.path,
                d.source.sheet if d.source.file_type != "csv" else None,
                d.source.encoding if d.source.file_type == "csv" else None,
            )
            for d in self.datasets
        ]

    def _sheet_changed(self) -> None:
        self._header = None
        self._reload_single()

    def _reload_single(self) -> None:
        if self.spec.multiple or self._file is None or self.busy():
            return
        self._run([self._single_request()], replace=True)

    # ------------------------------------------------------------------ worker
    def _run(self, requests: list[ImportRequest], replace: bool) -> None:
        max_bytes = self.max_bytes

        def job(progress, reqs):
            return [
                load(r, progress.sub(i / len(reqs), (i + 1) / len(reqs)), max_bytes)
                for i, r in enumerate(reqs)
            ]

        self._pending = (requests, replace)
        self._set_busy(True)
        if not self.datasets:
            self.drop.setVisible(False)
            self.card.setVisible(True)
            self.name.setText(isolate(Path(requests[0].path).name))
        w = Worker(job, requests)
        w.signals.progress.connect(lambda f, _s: motion.progress_to(self.progress, int(f * 100)))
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
        self.datasets = datasets if replace else [*self.datasets, *datasets]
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


class _StayOpenMenu(QMenu):
    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        action = self.activeAction()
        if action is not None and action.isCheckable():
            action.trigger()
            return
        super().mouseReleaseEvent(e)


class MultiPicker(QPushButton):
    """Compact multi-column chooser: a button summarising the choice, with a checkable menu."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setStyleSheet("text-align: left;")
        self._items: list[str] = []
        self._checked: list[str] = []
        self._menu = _StayOpenMenu(self)
        self.setMenu(self._menu)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(120)
        self._update_text()

    def set_items(self, items: list[str], checked: list[str]) -> None:
        self._items = list(items)
        self._checked = [c for c in items if c in checked]
        self._menu.clear()
        for c in items:
            act = QAction(c, self._menu)
            act.setCheckable(True)
            act.setChecked(c in self._checked)
            act.toggled.connect(lambda on, col=c: self._toggle(col, on))
            self._menu.addAction(act)
        self._update_text()

    def _toggle(self, col: str, on: bool) -> None:
        if on and col not in self._checked:
            self._checked = [c for c in self._items if c in {*self._checked, col}]
        elif not on and col in self._checked:
            self._checked.remove(col)
        self._update_text()
        self.changed.emit()

    def _update_text(self) -> None:
        if not self._checked:
            self.setText(tr("map.none_selected"))
        else:
            text = ", ".join(self._checked)
            self.setText(text if len(text) <= 34 else tr("map.n_selected", count=len(self._checked)))
        self.setToolTip("\n".join(self._checked))

    def checked(self) -> list[str]:
        return list(self._checked)

    def items(self) -> list[str]:
        return list(self._items)


class RoleMapper(QWidget):
    """Column mapping for one slot."""

    changed = Signal()

    def __init__(self, roles: tuple[RoleSpec, ...], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.roles = roles
        self.form = QFormLayout(self)
        self.form.setContentsMargins(4, 2, 4, 2)
        self.form.setHorizontalSpacing(12)
        self.form.setVerticalSpacing(8)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.widgets: dict[str, QComboBox | MultiPicker] = {}
        for r in roles:
            w: QComboBox | MultiPicker
            if r.multi:
                picker = MultiPicker()
                picker.changed.connect(self.changed)
                w = picker
            else:
                combo = compact_combo()
                combo.currentIndexChanged.connect(lambda _i: self.changed.emit())
                w = combo
            w.setAccessibleName(tr(r.label))
            self.widgets[r.id] = w
            lab = label(tr(r.label) + (" *" if r.required else ""), "muted")
            lab.setWordWrap(True)
            self.form.addRow(lab, w)

    def set_columns(self, columns: list[str], mapping: dict[str, Any]) -> None:
        for r in self.roles:
            w = self.widgets[r.id]
            value = mapping.get(r.id)
            if isinstance(w, MultiPicker):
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
        return {
            rid: (w.checked() if isinstance(w, MultiPicker) else w.currentData())
            for rid, w in self.widgets.items()
        }

    def missing_required(self) -> list[str]:
        m = self.mapping()
        return [tr(r.label) for r in self.roles if r.required and not m.get(r.id)]

    def matched(self) -> tuple[int, int]:
        m = self.mapping()
        return sum(1 for r in self.roles if m.get(r.id)), len(self.roles)


class DaysWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setHorizontalSpacing(6)
        self.boxes: dict[int, QPushButton] = {}
        lay.setVerticalSpacing(6)
        for i, (d, key) in enumerate(WEEKDAYS):
            # whole day names, three to a row: "الثلاثاء", not a cut-off "ثلا" (review finding UX-39)
            b = button(tr(key), "chip")
            b.setCheckable(True)
            b.setAccessibleName(tr(key))
            self.boxes[d] = b
            lay.addWidget(b, i // 3, i % 3)

    def set_value(self, days: list[int]) -> None:
        for d, b in self.boxes.items():
            b.setChecked(d in days)

    def value(self) -> list[int]:
        return [d for d, b in self.boxes.items() if b.isChecked()]


class OptDate(QWidget):
    """Optional date: a checkbox enables a date field that accepts typing (31/10/2026) or a calendar pick."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None, optional: bool = True) -> None:
        super().__init__(parent)
        from hrflow.ui.datefields import DateField

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.enabled = RingCheckBox()
        self.enabled.setToolTip(tr("opt.use_date"))
        self.edit = DateField()
        self._default = dt.date.today()
        self.edit.set_date(self._default)
        self.edit.changed.connect(self.changed)
        self.optional = optional
        if optional:
            lay.addWidget(self.enabled)
            self.enabled.toggled.connect(self.edit.setEnabled)
            self.edit.setEnabled(False)
        lay.addWidget(self.edit, 1)

    def set_default(self, d: dt.date) -> None:
        """The date offered when the user ticks the box (for example the end of the period)."""
        self._default = d
        if self.optional and not self.enabled.isChecked():
            self.edit.set_date(d)

    def set_value(self, v: Any) -> None:
        if v:
            d = v if isinstance(v, dt.date) else dt.date.fromisoformat(str(v))
            self.edit.set_date(d)
            self.enabled.setChecked(True)
        else:
            self.edit.set_date(self._default)
            self.enabled.setChecked(False)

    def value(self) -> str | None:
        if self.optional and not self.enabled.isChecked():
            return None
        return self.edit.value()


class OptionsForm(QWidget):
    """Common options first; the rest under an "Advanced options" expander."""

    def __init__(
        self, options: tuple[OptionSpec, ...], task_id: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.specs = options
        self.widgets: dict[str, QWidget] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        essential = [o for o in options if is_essential(task_id, o.id)]
        advanced = [o for o in options if not is_essential(task_id, o.id)]
        if essential:
            lay.addWidget(self._form(essential))
        self.advanced: Expander | None = None
        if advanced:
            box = self._form(advanced)
            self.advanced = Expander(
                tr("opt.advanced"), box, expanded=False, summary=tr("opt.n_settings", count=len(advanced))
            )
            lay.addWidget(self.advanced)
        self.reset()

    def _form(self, opts: list[OptionSpec]) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        form.setContentsMargins(4, 2, 4, 2)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for o in opts:
            widget = self._make(o)
            widget.setAccessibleName(tr(o.label))
            self.widgets[o.id] = widget
            if o.kind == "bool":
                row = QHBoxLayout()
                row.addWidget(widget, 1)
                if o.help:
                    row.addWidget(InfoTip(tr(o.help)))
                form.addRow(row)
                continue
            name_w = QWidget()
            name = QHBoxLayout(name_w)
            name.setContentsMargins(0, 0, 0, 0)
            name.setSpacing(4)
            lab = label(tr(o.label), "muted")
            lab.setWordWrap(True)
            name.addWidget(lab)
            if o.help:
                name.addWidget(InfoTip(tr(o.help)))
            name.addStretch(1)
            form.addRow(name_w, widget)
        return w

    def _make(self, o: OptionSpec) -> QWidget:
        if o.kind == "bool":
            cb = RingCheckBox(tr(o.label))
            if o.confirm:
                cb.toggled.connect(lambda on, c=cb, key=o.confirm: self._confirm(c, on, key))
            return cb
        if o.kind == "int":
            sp = SafeSpinBox()
            sp.setRange(o.minimum, o.maximum)
            sp.setMaximumWidth(120)
            return sp
        if o.kind == "choice":
            cmb = compact_combo()
            for value, lab in o.choices:
                cmb.addItem(tr(lab), value)
            return cmb
        if o.kind == "multiline":
            te = QPlainTextEdit()
            te.setMaximumHeight(80)
            te.setPlaceholderText(tr(o.help) if o.help else "")
            return te
        if o.kind in ("date", "optdate"):
            return OptDate(optional=o.kind == "optdate")
        if o.kind == "days":
            return DaysWidget()
        le = QLineEdit()
        if o.kind == "time":
            le.setMaximumWidth(120)
            le.setInputMask("99:99")
        return le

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
                w.setCurrentIndex(max(w.findData(v), 0))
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


__all__ = [
    "DropFrame",
    "FileSlot",
    "MultiPicker",
    "OptionsForm",
    "QFrame",
    "RoleMapper",
    "compact_combo",
    "show_error",
]


class MappingReviewCard(QFrame):
    """Inline payroll column check: what each column is used for, problems and one confirmation.

    No dialog: blocking problems and points to confirm are listed in place, and a single check box
    confirms the reviewed mapping for exactly these files (the task re-checks every new file).
    """

    confirmed_changed = Signal(bool)

    _MARK: ClassVar[dict[str, tuple[str, str | None]]] = {
        "block": ("✕", "error"),
        "confirm": ("!", "review"),
        "info": ("i", None),
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("surface", "banner")
        self.setProperty("tone", "info")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)
        lay.addWidget(label(tr("map.review_title"), "subtitle"))
        self.status = label("", "caption", wrap=True)
        lay.addWidget(self.status)
        self.lines = QVBoxLayout()
        self.lines.setSpacing(4)
        lay.addLayout(self.lines)
        self.confirm = RingCheckBox(tr("map.confirm_box"))
        self.confirm.setAccessibleName(tr("map.confirm_box"))
        self.confirm.toggled.connect(self.confirmed_changed)
        lay.addWidget(self.confirm)
        self.review: Any = None

    def set_review(self, review: Any, confirmed: bool) -> None:
        self.review = review
        while self.lines.count():
            item = self.lines.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.hide()  # deleteLater() alone leaves the old line drawn until the next event loop pass
                w.setParent(None)
                w.deleteLater()
        if review.blocked:
            tone, text = "error", tr("map.review_blocked")
        elif review.needs_confirmation:
            tone, text = (
                ("success", tr("map.confirmed")) if confirmed else ("review", tr("map.review_confirm"))
            )
        else:
            tone, text = "success", tr("map.review_ok")
        set_props(self, tone="error" if tone == "error" else ("review" if tone == "review" else "success"))
        set_props(self.status, tone=tone)
        self.status.setText(text)
        order = {"block": 0, "confirm": 1, "info": 2}
        for issue in sorted(review.issues, key=lambda i: order[i.level]):
            mark, mtone = self._MARK[issue.level]
            lab = label(f"{mark}  {issue.message()}", "caption", tone=mtone, wrap=True)
            lab.setProperty("mapping_issue", issue.level)
            self.lines.addWidget(lab)
        for key, value in review.summary:
            lab = label(f"{tr(key)}: {value}", "caption", wrap=True)
            lab.setProperty("mapping_summary", key)
            self.lines.addWidget(lab)
        self.confirm.blockSignals(True)
        self.confirm.setChecked(confirmed and review.needs_confirmation)
        self.confirm.blockSignals(False)
        self.confirm.setVisible(review.needs_confirmation and not review.blocked)
