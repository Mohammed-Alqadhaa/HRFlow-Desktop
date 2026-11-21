"""Files stage: one guided card per input role with status, preview and column mapping."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from hrflow.app.tasks import TASKS
from hrflow.core.errors import EncodingConfirmationRequired
from hrflow.i18n import tr
from hrflow.importers.loader import ImportRequest, file_sheets
from hrflow.operations.model import ROLES
from hrflow.operations.service import FileState, import_file
from hrflow.ui import dialogs, motion
from hrflow.ui.components import Badge, Card, Expander, button, elide, label, toast
from hrflow.ui.models import FrameModel
from hrflow.ui.ops_common import OpsController, error_text
from hrflow.ui.tables import DataTable
from hrflow.ui.widgets import FILE_FILTER, EncodingDialog, MappingReviewCard, RoleMapper, SheetPickDialog
from hrflow.utils.text import isolate

STATUS_TONE = {"ok": "success", "changed": "error", "missing": "error", "none": "text3"}


class FileCard(Card):
    choose = Signal(str)
    accept_new = Signal(str)
    remove = Signal(str)
    mapping_changed = Signal(str)

    def __init__(self, ctl: OpsController, role: str, label_key: str, required: bool) -> None:
        super().__init__(padding=14, spacing=8)
        self.ctl = ctl
        self.role = role
        self.setProperty("ops_role", role)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(label(tr(label_key), "subtitle"))
        head.addWidget(
            Badge(
                tr("ops.files.required" if required else "ops.files.optional"),
                "accent" if required else "info",
            )
        )
        head.addStretch(1)
        self.status = Badge("", "info")
        head.addWidget(self.status)
        self.lay.addLayout(head)
        self.info = elide("", "caption")
        self.lay.addWidget(self.info)
        self.problem = label("", "caption", tone="error", wrap=True)
        self.problem.hide()
        self.lay.addWidget(self.problem)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.choose_btn = button(
            tr("ops.files.choose"), "primary", "upload", on_click=lambda: self.choose.emit(role)
        )
        self.accept_btn = button(
            tr("ops.files.use_new"), "ghost", "refresh", on_click=lambda: self.accept_new.emit(role)
        )
        self.remove_btn = button(
            tr("ops.files.remove"), "ghost", "trash", on_click=lambda: self.remove.emit(role)
        )
        for b in (self.choose_btn, self.accept_btn, self.remove_btn):
            row.addWidget(b)
        row.addStretch(1)
        self.lay.addLayout(row)
        # preview and mapping are progressive disclosure: closed until wanted
        self.preview_model = FrameModel(show_row=True)
        self.preview = DataTable(self.preview_model)
        self.preview.setMinimumHeight(180)
        self.preview_exp = Expander(tr("ops.files.preview"), self.preview, expanded=False)
        self.lay.addWidget(self.preview_exp)
        spec = TASKS[ctl.service.task(ctl.op)] if ctl.op else None
        slot = next((s for s in spec.slots if s.id == role), None) if spec else None
        self.mapper: RoleMapper | None = None
        self.review_card: MappingReviewCard | None = None
        if slot is not None and slot.roles:
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            self.mapper = RoleMapper(slot.roles)
            self.mapper.changed.connect(lambda: self.mapping_changed.emit(role))
            bl.addWidget(self.mapper)
            if role == "current" and ctl.op is not None and ctl.op.kind == "payroll":
                self.review_card = MappingReviewCard()
                bl.addWidget(self.review_card)
            self.map_exp = Expander(tr("ops.files.columns"), box, expanded=False)
            self.lay.addWidget(self.map_exp)

    def set_state(self, state: FileState, ds: Any, error: BaseException | None) -> None:
        sf = state.file
        self.status.setText(tr(f"ops.files.st.{state.status}"))
        self.status.set_tone(STATUS_TONE[state.status])
        if sf is None:
            self.info.setText(tr("ops.files.none"))
        else:
            sheet = f" [{sf.sheet}]" if sf.sheet else ""
            # name and size in view; the fingerprint, time and path are on the tooltip
            self.info.setText(
                tr("files.info_short", file=isolate(sf.file_name + sheet), rows=sf.rows, cols=len(sf.columns))
            )
            full = tr(
                "ops.files.info",
                file=isolate(sf.file_name + sheet),
                rows=f"{sf.rows:,}",
                cols=len(sf.columns),
                sha=sf.sha256[:12],
                when=sf.registered_at.replace("T", " "),
            )
            self.info.setToolTip(full + chr(10) + sf.path)
        self.choose_btn.setText(tr("ops.files.replace") if sf else tr("ops.files.choose"))
        self.accept_btn.setVisible(state.status == "changed")
        self.remove_btn.setVisible(sf is not None)
        text = ""
        if state.status == "changed":
            text = tr("ops.files.changed_note")
        elif state.status == "missing":
            text = tr("ops.files.missing_note")
        elif error is not None:
            text = error_text(error)
        self.problem.setText(text)
        self.problem.setVisible(bool(text))
        if ds is not None:
            self.preview_model.set_frame(ds.df.head(200))
            self.preview.fit_columns()
        self.preview_exp.setVisible(ds is not None)
        if self.mapper is not None:
            self.map_exp.setVisible(ds is not None)


class FilesStage(QScrollArea):
    files_changed = Signal()

    def __init__(self, ctl: OpsController) -> None:
        super().__init__()
        self.ctl = ctl
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.host = QWidget()
        self.host.setObjectName("Transparent")
        self.setWidget(self.host)
        self.lay = QVBoxLayout(self.host)
        self.lay.setContentsMargins(0, 0, 6, 0)
        self.lay.setSpacing(12)
        self.cards: dict[str, FileCard] = {}
        self._loading_mapping = False
        self._review: Any = None

    def rebuild(self) -> None:
        for c in self.cards.values():
            c.hide()
            c.setParent(None)
            c.deleteLater()
        self.cards = {}
        while self.lay.count():
            self.lay.takeAt(0)
        op = self.ctl.op
        if op is None:
            return
        self.lay.addWidget(label(tr("ops.files.intro"), "muted", wrap=True))
        for role, lbl, req in ROLES[op.kind]:
            card = FileCard(self.ctl, role, lbl, req)
            card.choose.connect(self.choose)
            card.accept_new.connect(self.accept_new)
            card.remove.connect(self.remove)
            card.mapping_changed.connect(self.mapping_changed)
            if card.review_card is not None:
                card.review_card.confirmed_changed.connect(self._confirm)
            self.cards[role] = card
            self.lay.addWidget(card)
        self.lay.addStretch(1)
        self.refresh()
        motion.stagger_in(list(self.cards.values()), 40)

    def refresh(self) -> None:
        op = self.ctl.op
        if op is None or not self.cards:
            return
        states = self.ctl.service.file_states(op)
        self._loading_mapping = True
        try:
            for role, card in self.cards.items():
                ds = self.ctl.datasets.get(role)
                card.set_state(states[role], ds, self.ctl.load_errors.get(role))
                if card.mapper is not None and ds is not None:
                    saved = self.ctl.store.mapping(op.id, role)
                    card.mapper.set_columns(
                        ds.columns, saved if saved is not None else self.ctl.service.suggest(op, role, ds)
                    )
                    if saved is None:
                        self.ctl.store.save_mapping(
                            op.id, role, card.mapper.mapping(), None, self.ctl.reviewer()
                        )
            self._refresh_review()
        finally:
            self._loading_mapping = False

    def _refresh_review(self) -> None:
        op = self.ctl.op
        card = self.cards.get("current")
        if op is None or card is None or card.review_card is None or "current" not in self.ctl.datasets:
            return
        review = self.ctl.service.mapping_review(op, self.ctl.datasets, self.ctl.store.mappings(op.id))
        token = self.ctl.store.confirmed_fp(op.id, "current")
        card.review_card.set_review(review, review.confirmed_by(token) and review.needs_confirmation)
        self._review = review
        if review.blocked or (review.needs_confirmation and not review.confirmed_by(token)):
            card.map_exp.set_expanded(True)

    def _confirm(self, on: bool) -> None:
        op = self.ctl.op
        review = self._review
        if op is None or review is None:
            return
        m = self.ctl.store.mapping(op.id, "current") or {}
        self.ctl.store.save_mapping(
            op.id, "current", m, review.fingerprint if on else None, self.ctl.reviewer()
        )
        self.ctl.service.refresh_state(op.id, self.ctl.datasets)
        self.ctl.notify()

    def mapping_changed(self, role: str) -> None:
        if self._loading_mapping or self.ctl.op is None:
            return
        card = self.cards[role]
        assert card.mapper is not None
        op = self.ctl.op
        old = self.ctl.store.mapping(op.id, role)
        new = card.mapper.mapping()
        if old == new:
            return
        # any change of the mapping is reviewed again
        self.ctl.store.save_mapping(op.id, role, new, None, self.ctl.reviewer())
        self._refresh_review()
        self.ctl.notify()

    # ------------------------------------------------------------------ actions
    def choose(self, role: str) -> None:
        if self.ctl.op is None:
            return
        if self.ctl.busy:
            toast(self, tr("ops.busy"), "review")
            return
        path = dialogs.open_file(self, self.ctl.role_label(role), "", FILE_FILTER)
        if not path:
            return
        try:
            kind, sheets = file_sheets(path, self.ctl.service.max_bytes)
        except Exception as exc:
            toast(self, error_text(exc), "error")
            return
        sheet = None
        data_sheets = [s for s, has in sheets if has] if kind != "csv" else []
        if len(data_sheets) > 1:
            dlg = SheetPickDialog(path, sheets, self)
            if not dlg.exec():
                return
            picked = dlg.selected()
            sheet = picked[0] if picked else None
        elif data_sheets:
            sheet = data_sheets[0]
        self._import(role, ImportRequest(path, sheet))

    def _import(self, role: str, req: ImportRequest) -> None:
        op = self.ctl.op
        assert op is not None

        def done(result: Any) -> None:
            ds, size, sha = result
            self.ctl.service.register(op, role, req, ds, size, sha, self.ctl.reviewer())
            self.ctl.datasets[role] = ds
            self.ctl.load_errors.pop(role, None)
            toast(self, tr("ops.files.imported", file=ds.label, rows=f"{ds.height:,}"), "success")
            self.ctl.notify()
            self.refresh()
            card = self.cards.get(role)
            if card is not None and card.mapper is not None:
                card.map_exp.set_expanded(True)
            self.files_changed.emit()

        def failed(exc: BaseException) -> None:
            if isinstance(exc, EncodingConfirmationRequired):
                dlg = EncodingDialog(exc, self)
                if dlg.exec():
                    self._import(role, ImportRequest(req.path, req.sheet, dlg.encoding()))
                return
            toast(self, error_text(exc), "error")

        self.ctl.run(
            lambda progress, r: import_file(r, progress, self.ctl.service.max_bytes),
            done,
            req,
            on_failed=failed,
        )

    def accept_new(self, role: str) -> None:
        """Explicitly accept a changed file: it is imported again and becomes the new version."""
        op = self.ctl.op
        if op is None:
            return
        sf = self.ctl.store.active_file(op.id, role)
        if sf is not None:
            self._import(role, self.ctl.service.request_of(sf))

    def remove(self, role: str) -> None:
        op = self.ctl.op
        if op is None:
            return
        self.ctl.store.remove_file(op.id, role, self.ctl.reviewer())
        self.ctl.datasets.pop(role, None)
        self.ctl.service.refresh_state(op.id)
        self.ctl.notify()
        self.refresh()
        self.files_changed.emit()


_ = Qt
