"""Sources stage: say what each file is, check its columns, confirm them.

Each card describes one dataset: a name, the kind of system it came from (a descriptive label, never a
claim that the file is an official export), who maintains it, whether it lists every employee, the date
the data is valid for, and which column means what. The column check looks at the data; matching does
not start until every source is confirmed.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hrflow.app.tasks import RoleSpec
from hrflow.core.errors import EncodingConfirmationRequired
from hrflow.core.models import Dataset
from hrflow.i18n import is_rtl, tr
from hrflow.importers.loader import ImportRequest, file_sheets
from hrflow.operations.model import ROLES, OperationKind
from hrflow.operations.service import FileState, import_file
from hrflow.reconcile.mapping import guess_system
from hrflow.reconcile.schema import (
    AMOUNTS,
    COVERAGE,
    FIELDS,
    ID_TYPES,
    OWNERS,
    SENSITIVE_IDS,
    SYSTEMS,
    SourceSpec,
    mask_id,
)
from hrflow.ui import dialogs, motion, theme
from hrflow.ui.components import Badge, Banner, Card, Expander, button, elide, label, set_variant, toast
from hrflow.ui.guards import RingCheckBox
from hrflow.ui.models import FrameModel
from hrflow.ui.ops_common import clear_layout, error_text
from hrflow.ui.recon_common import ReconController
from hrflow.ui.tables import DataTable
from hrflow.ui.widgets import FILE_FILTER, EncodingDialog, OptDate, RoleMapper, SheetPickDialog, compact_combo
from hrflow.utils.text import isolate

STATUS_TONE = {"ok": "success", "changed": "error", "missing": "error", "none": "text3"}
ISSUE_TONE = {"block": "error", "confirm": "review", "info": "text3"}


def changed_meanings(before: SourceSpec, after: SourceSpec) -> list[str]:
    """The meanings whose column changed between two mappings, in the user's words."""
    out = []
    for group, key_fmt in (("ids", "rec.id.{}"), ("fields", "rec.field.{}"), ("amounts", "rec.amount.{}")):
        a, b = getattr(before, group), getattr(after, group)
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                out.append(f"«{tr(key_fmt.format(k))}»" if is_rtl() else f"“{tr(key_fmt.format(k))}”")
    return out


DATE_FORMATS = ("auto", "iso", "dmy", "mdy", "ymd_slash", "hijri_ymd", "hijri_dmy")
SLOTS = [r for r, _l, _q in ROLES[OperationKind.RECONCILE]]


class SourceCard(Card):
    choose = Signal(str)
    accept_new = Signal(str)
    remove = Signal(str)
    edited = Signal(str)
    confirm_toggled = Signal(str, bool)
    undo = Signal(str)

    def __init__(self, ctl: ReconController, role: str) -> None:
        super().__init__(padding=14, spacing=8)
        self.ctl = ctl
        self.role = role
        self.setObjectName("SourceManifest")
        self.lay.setContentsMargins(20, 14, 6, 16)
        self._loading = False
        self.system_chosen = False
        self.setProperty("recon_role", role)
        n = SLOTS.index(role) + 1
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(label(tr("recon.source.slot", n=n), "subtitle"))
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("recon.source.name_placeholder"))
        self.name.setMaximumWidth(280)
        self.name.editingFinished.connect(self._edited)
        head.addWidget(self.name, 1)
        self.system = compact_combo()
        for sysid in SYSTEMS:
            self.system.addItem(tr(f"rec.system.{sysid}"), sysid)
        self.system.setToolTip(tr("recon.source.system_tip"))
        fm = self.system.fontMetrics()
        widest = max(fm.horizontalAdvance(self.system.itemText(i)) for i in range(self.system.count()))
        self.system.setMinimumWidth(max(300, widest + 56))  # the chosen type is never clipped
        self.system.currentIndexChanged.connect(self._system_changed)
        head.addWidget(self.system)
        self.status = Badge("", "info")
        head.addWidget(self.status)
        self.confirmed = Badge("", "info")
        head.addWidget(self.confirmed)
        head.addStretch(1)
        self.lay.addLayout(head)

        facts = QHBoxLayout()
        facts.setSpacing(8)
        self.owner = compact_combo()
        for o in OWNERS:
            self.owner.addItem(tr(f"rec.owner.{o}"), o)
        self.owner.setToolTip(tr("recon.source.owner_tip"))
        self.coverage = compact_combo()
        for c in COVERAGE:
            self.coverage.addItem(tr(f"rec.coverage.{c}"), c)
        self.coverage.setToolTip(tr("recon.source.coverage_tip"))
        self.as_of = OptDate()
        self.as_of.setToolTip(tr("recon.source.as_of_tip"))
        op = ctl.op
        if op is not None and op.period_end:
            # an export is usually taken at the end of the month it covers, not today (D-12)
            import datetime as dt

            self.as_of.set_default(min(dt.date.fromisoformat(op.period_end), dt.date.today()))
        for cap, w in (
            ("recon.source.owner", self.owner),
            ("recon.source.coverage", self.coverage),
            ("recon.source.as_of", self.as_of),
        ):
            facts.addWidget(label(tr(cap), "caption"))
            facts.addWidget(w)
            facts.addSpacing(6)
        facts.addStretch(1)
        facts_box = QWidget()
        facts_box.setLayout(facts)
        self.facts_exp = Expander(tr("recon.source.details"), facts_box, expanded=False)
        self.owner.currentIndexChanged.connect(lambda _i: self._edited())
        self.coverage.currentIndexChanged.connect(lambda _i: self._edited())
        self.as_of.enabled.toggled.connect(lambda _on: self._edited())
        self.as_of.changed.connect(self._edited)

        self.info = elide("", "caption")
        self.info.setProperty("role", "filecode")  # file names in their own isolated mono run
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
        self.lay.addWidget(self.facts_exp)
        # a confirmed mapping that changed is said out loud, with a way back (review finding D-01)
        self.change_notice = Banner(
            "review", "", action=tr("recon.map.undo"), on_action=lambda: self.undo.emit(role), closable=True
        )
        self.change_notice.setProperty("recon_change_notice", role)
        self.change_notice.hide()
        self.lay.addWidget(self.change_notice)

        self.preview_model = FrameModel(show_row=True)
        self.preview = DataTable(self.preview_model)
        self.preview.setMinimumHeight(170)
        self.preview_exp = Expander(tr("ops.files.preview"), self.preview, expanded=False)
        self.lay.addWidget(self.preview_exp)

        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        # what the data check found comes first: a wrong column must be seen before it is confirmed
        self.issues = QVBoxLayout()
        self.issues.setSpacing(2)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        self.id_map = RoleMapper(tuple(RoleSpec(t, f"rec.id.{t}") for t in ID_TYPES))
        self.field_map = RoleMapper(tuple(RoleSpec(f, f"rec.field.{f}") for f in FIELDS))
        self.amount_map = RoleMapper(tuple(RoleSpec(a, f"rec.amount.{a}") for a in AMOUNTS))
        for j, (cap, mapper) in enumerate(
            (
                ("recon.map.identifiers", self.id_map),
                ("recon.map.fields", self.field_map),
                ("recon.map.amounts", self.amount_map),
            )
        ):
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(label(tr(cap), "overline"))
            col.addWidget(mapper)
            if j == 0:
                self.alt_key = QLineEdit()
                self.alt_key.setPlaceholderText(tr("recon.map.alt_key_placeholder"))
                self.alt_key.setToolTip(tr("recon.map.alt_key_tip"))
                self.alt_key.editingFinished.connect(self._edited)
                col.addWidget(label(tr("recon.map.alt_key"), "caption"))
                col.addWidget(self.alt_key)
                self.date_format = compact_combo()
                for f in DATE_FORMATS:
                    self.date_format.addItem(tr(f"recon.datefmt.{f}"), f)
                self.date_format.currentIndexChanged.connect(lambda _i: self._edited())
                col.addWidget(label(tr("recon.map.date_format"), "caption"))
                col.addWidget(self.date_format)
            col.addStretch(1)
            grid.addLayout(col, 0, j)
            mapper.changed.connect(self._edited)
        bl.addLayout(grid)
        bl.addWidget(label(tr("recon.map.amount_note"), "caption", wrap=True))
        self.confirm = RingCheckBox(tr("recon.map.confirm"))
        self.confirm.toggled.connect(self._confirm_toggled)
        # Column alignment (handoff): the column names and their purpose together, open while the
        # columns are being checked, folded once they are confirmed; always reachable by keyboard
        align = QWidget()
        al = QVBoxLayout(align)
        al.setContentsMargins(0, 4, 0, 0)
        al.setSpacing(8)
        self.read_title = label(tr("recon.map.read_as"), "caption")
        al.addWidget(self.read_title)
        al.addLayout(self.issues)
        self.summary = QGridLayout()
        self.summary.setHorizontalSpacing(18)
        self.summary.setVerticalSpacing(4)
        self.summary.setColumnStretch(3, 1)  # values stay beside their column in both directions
        al.addLayout(self.summary)
        al.addWidget(self.confirm)
        self.map_exp = Expander(tr("recon.map.change"), box, expanded=False)
        al.addWidget(self.map_exp)
        self.align_exp = Expander(tr("recon.map.alignment"), align, expanded=True, icon_name="columns")
        self.align_exp.setProperty("recon_alignment", role)
        self.lay.addWidget(self.align_exp)
        self.restyle()

    def restyle(self) -> None:
        """.manifestline: the source's own thread colour at its leading edge, a hairline under it."""
        from hrflow.ui.recon_focus import source_tone

        t = theme.TOKENS[theme.current()]
        lead = "right" if is_rtl() else "left"
        self.setStyleSheet(
            f"QFrame#SourceManifest {{ background: transparent; border: none; border-radius: 0;"
            f" border-{lead}: 3px solid {t[source_tone(self.role)]}; border-bottom: 1px solid {t['line']}; }}"
        )

    # ------------------------------------------------------------------ state -> widgets
    def set_state(
        self, state: FileState, ds: Dataset | None, error: BaseException | None, spec: SourceSpec
    ) -> None:
        self._loading = True
        try:
            sf = state.file
            self.status.setText(tr(f"ops.files.st.{state.status}"))
            self.status.set_tone(STATUS_TONE[state.status])
            if not self.name.hasFocus():
                self.name.setText(spec.name)
            self.system.setCurrentIndex(max(self.system.findData(spec.system), 0))
            self.owner.setCurrentIndex(max(self.owner.findData(spec.owner), 0))
            self.coverage.setCurrentIndex(max(self.coverage.findData(spec.coverage), 0))
            self.as_of.set_value(spec.as_of)
            self.alt_key.setText(spec.alt_key)
            self.date_format.setCurrentIndex(max(self.date_format.findData(spec.date_format), 0))
            if sf is None:
                self.info.setText(tr("ops.files.none"))
            else:
                sheet = f" [{sf.sheet}]" if sf.sheet else ""
                # the name and size of the file; its fingerprint, time and path are on the tooltip
                self.info.setText(
                    tr("recon.source.info_short", file=isolate(sf.file_name + sheet), rows=f"{sf.rows:,}")
                )
                full = tr(
                    "ops.files.info",
                    file=isolate(sf.file_name + sheet),
                    rows=f"{sf.rows:,}",
                    cols=len(sf.columns),
                    sha=sf.sha256[:12],
                    when=sf.registered_at.replace("T", " "),
                )
                self.info.setProperty("tip_fixed", True)
                self.info.setToolTip(full + chr(10) + sf.path)
            self.choose_btn.setText(tr("ops.files.replace") if sf else tr("ops.files.choose"))
            set_variant(self.choose_btn, "ghost" if sf else "primary")
            self.confirm.setVisible(ds is not None)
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
                self.id_map.set_columns(ds.columns, spec.ids)
                self.field_map.set_columns(ds.columns, spec.fields)
                self.amount_map.set_columns(ds.columns, spec.amounts)
            self.preview_exp.setVisible(ds is not None)
            self.map_exp.setVisible(ds is not None)
            self.confirmed.setVisible(ds is not None)
        finally:
            self._loading = False

    def set_summary(self, spec: SourceSpec, ds: Dataset | None) -> None:
        """Meaning · column in the file · first values: what will be compared, in plain sight."""
        clear_layout(self.summary)
        self.read_title.setVisible(ds is not None)
        if ds is None:
            return
        rows = (
            [(tr(f"rec.id.{k}"), c, k in SENSITIVE_IDS) for k, c in spec.ids.items()]
            + [(tr(f"rec.field.{k}"), c, False) for k, c in spec.fields.items()]
            + [(tr(f"rec.amount.{k}"), c, False) for k, c in spec.amounts.items()]
        )
        for j, key in enumerate(("meaning", "file_column", "first_values")):
            self.summary.addWidget(label(tr(f"recon.map.col.{key}"), "th"), 0, j)
        for i, (meaning, column, sensitive) in enumerate(rows, start=1):
            vals: list[str] = []
            if column in ds.columns:
                for v in ds.df[column].head(40).to_list():
                    if v not in (None, "") and len(vals) < 3:
                        vals.append(mask_id(str(v)) if sensitive else str(v))
            self.summary.addWidget(label(meaning, "body"), i, 0)
            self.summary.addWidget(label(column, "body"), i, 1)
            sample = label(" · ".join(vals) or "—", "caption")
            sample.setProperty("recon_sample", column)
            self.summary.addWidget(sample, i, 2)

    def set_review(self, review: Any, confirmed: bool) -> None:
        self._loading = True
        try:
            clear_layout(self.issues)
            for issue in review.issues:
                self.issues.addWidget(
                    label(
                        ("• " if issue.level != "info" else "") + tr(issue.code, **issue.params),
                        "caption",
                        tone=ISSUE_TONE[issue.level],
                        wrap=True,
                    )
                )
            st = review.stats
            self.issues.addWidget(
                label(
                    tr(
                        "recon.map.stats",
                        records=f"{st['records']:,}",
                        blank=st["blank_ids"],
                        dup=st["duplicate_ids"],
                        dates=st["unreadable_dates"],
                        amounts=st["unreadable_amounts"],
                    ),
                    "caption",
                )
            )
            self.confirm.setEnabled(not review.blocked)
            self.confirm.setChecked(confirmed)
            if review.blocked:
                self.confirmed.setText(tr("recon.map.st.blocked"))
                self.confirmed.set_tone("error")
            elif confirmed:
                self.confirmed.setText(tr("recon.map.st.confirmed"))
                self.confirmed.set_tone("success")
            else:
                self.confirmed.setText(tr("recon.map.st.unconfirmed"))
                self.confirmed.set_tone("review")
            self.fold_alignment(bool(confirmed) and not review.blocked)
        finally:
            self._loading = False

    # ------------------------------------------------------------------ widgets -> spec
    def spec(self) -> SourceSpec:
        default = tr("recon.source.default_name", n=SLOTS.index(self.role) + 1)
        return SourceSpec(
            role=self.role,
            name=self.name.text().strip() or default,
            system=self.system.currentData() or "other_internal",
            owner=self.owner.currentData() or "internal",
            coverage=self.coverage.currentData() or "full",
            as_of=self.as_of.value(),
            alt_key=self.alt_key.text().strip().casefold(),
            date_format=self.date_format.currentData() or "auto",
            ids={k: v for k, v in self.id_map.mapping().items() if v},
            fields={k: v for k, v in self.field_map.mapping().items() if v},
            amounts={k: v for k, v in self.amount_map.mapping().items() if v},
        )

    def _system_changed(self) -> None:
        if self._loading:
            return
        self.system_chosen = True
        self._loading = True
        self.owner.setCurrentIndex(max(self.owner.findData(SYSTEMS[self.system.currentData()]), 0))
        self._loading = False
        self._edited()

    def _edited(self) -> None:
        if not self._loading:
            self.edited.emit(self.role)

    def show_change(self, text: str) -> None:
        self.change_notice.set_text(text)
        self.change_notice.show()

    def hide_change(self) -> None:
        self.change_notice.hide()

    def fold_alignment(self, confirmed: bool) -> None:
        """Confirmed columns fold away; unconfirmed or blocked ones stay open (only when that changes,
        so a person who reopened the section keeps it open across refreshes)."""
        if getattr(self, "_aligned", None) is confirmed:
            return
        self._aligned = confirmed
        self.align_exp.set_expanded(not confirmed)

    def _confirm_toggled(self, on: bool) -> None:
        if not self._loading:
            self.confirm_toggled.emit(self.role, on)


class SourcesStage(QScrollArea):
    open_stage = Signal(str)

    def __init__(self, ctl: ReconController) -> None:
        super().__init__()
        self.ctl = ctl
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        host = QWidget()
        host.setObjectName("Transparent")
        self.setWidget(host)
        self.lay = QVBoxLayout(host)
        self.lay.setContentsMargins(0, 0, 6, 0)
        self.lay.setSpacing(12)
        self.cards: dict[str, SourceCard] = {}
        self._undo: dict[str, tuple[SourceSpec, str]] = {}
        self.shown = 2
        self.add_btn = button(tr("recon.source.add"), "ghost", "plus", on_click=self._add_slot)
        self.next_btn = button(
            tr("recon.go.matching"),
            "primary",
            "chevron_right",
            on_click=lambda: self.open_stage.emit("matching"),
        )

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
        files = self.ctl.store.active_files(op.id)
        self.shown = max(2, max((SLOTS.index(r) + 1 for r in files), default=0))
        for role in SLOTS:
            card = SourceCard(self.ctl, role)
            card.choose.connect(self.choose)
            card.accept_new.connect(self.accept_new)
            card.remove.connect(self.remove)
            card.edited.connect(self.edited)
            card.confirm_toggled.connect(self.confirm)
            card.undo.connect(self.undo)
            self.cards[role] = card
            self.lay.addWidget(card)
        row = QHBoxLayout()
        row.addWidget(self.add_btn)
        row.addStretch(1)
        row.addWidget(self.next_btn)
        self.lay.addLayout(row)
        self.lay.addStretch(1)
        self.refresh()
        motion.enter([c for c in self.cards.values() if c.isVisibleTo(self)])

    def refresh(self) -> None:
        op = self.ctl.op
        if op is None or not self.cards:
            return
        states = self.ctl.recon.file_states(op)
        for i, (role, card) in enumerate(self.cards.items()):
            card.setVisible(i < self.shown)
            ds = self.ctl.datasets.get(role)
            spec = self.ctl.recon.spec(op.id, role)
            card.set_state(states[role], ds, self.ctl.load_errors.get(role), spec)
            card.set_summary(spec, ds)
            if ds is not None:
                self._review(role)
        self.add_btn.setVisible(self.shown < len(SLOTS))
        ready = len(self.ctl.store.active_files(op.id)) >= 2 and not self.ctl.recon.unconfirmed(
            op, self.ctl.datasets
        )
        self.next_btn.setEnabled(ready)

    def _review(self, role: str) -> None:
        op = self.ctl.op
        ds = self.ctl.datasets.get(role)
        if op is None or ds is None:
            return
        review = self.ctl.recon.review(op, role, ds)
        self.cards[role].set_review(review, review.confirmed_by(self.ctl.store.confirmed_fp(op.id, role)))

    def _add_slot(self) -> None:
        self.shown = min(self.shown + 1, len(SLOTS))
        self.refresh()

    # ------------------------------------------------------------------ edits
    def edited(self, role: str) -> None:
        op = self.ctl.op
        if op is None:
            return
        card = self.cards[role]
        spec = card.spec()
        before = self.ctl.recon.spec(op.id, role)
        ds = self.ctl.datasets.get(role)
        if ds is None:
            # nothing imported yet: keep what the user said about the source, without column choices
            spec.ids, spec.fields, spec.amounts = before.ids, before.fields, before.amounts
        old_fp = self.ctl.store.confirmed_fp(op.id, role)
        was_confirmed = ds is not None and self.ctl.recon.review(op, role, ds).confirmed_by(old_fp)
        if self.ctl.recon.save_spec(op.id, spec, self.ctl.reviewer()):
            card.set_summary(spec, ds)
            self._review(role)
            if was_confirmed and old_fp:
                changed = changed_meanings(before, spec)
                if role not in self._undo:  # keep the last confirmed state, not an intermediate one
                    self._undo[role] = (before, old_fp)
                card.show_change(
                    tr(
                        "recon.map.changed_notice",
                        fields="، ".join(changed) if is_rtl() else ", ".join(changed),
                    )
                    if changed
                    else tr("recon.map.changed_notice", fields=tr("recon.map.change"))
                )
            self.ctl.notify()
            self.refresh_next()

    def undo(self, role: str) -> None:
        """Put back the columns that were confirmed before an edit (and their confirmation)."""
        op = self.ctl.op
        saved = self._undo.pop(role, None)
        card = self.cards.get(role)
        if card is not None:
            card.hide_change()
        if op is None or saved is None:
            return
        before, old_fp = saved
        ds = self.ctl.datasets.get(role)
        self.ctl.recon.save_spec(op.id, before, self.ctl.reviewer())
        if ds is not None and self.ctl.recon.review(op, role, ds).fingerprint == old_fp:
            # exactly the columns the user had confirmed, for the same file: the confirmation still holds
            self.ctl.recon.confirm(op, role, ds, True, self.ctl.reviewer())
            toast(self, tr("recon.map.undone"), "success")
        self.refresh()
        self.ctl.notify()

    def refresh_next(self) -> None:
        op = self.ctl.op
        if op is not None:
            self.next_btn.setEnabled(
                len(self.ctl.store.active_files(op.id)) >= 2
                and not self.ctl.recon.unconfirmed(op, self.ctl.datasets)
            )

    def confirm(self, role: str, on: bool) -> None:
        op = self.ctl.op
        ds = self.ctl.datasets.get(role)
        if op is None or ds is None:
            return
        if on:
            self._undo.pop(role, None)
            self.cards[role].hide_change()
        try:
            self.ctl.recon.confirm(op, role, ds, on, self.ctl.reviewer())
        except Exception as exc:
            toast(self, error_text(exc), "error")
        self._review(role)
        self.ctl.notify()
        self.refresh_next()

    # ------------------------------------------------------------------ files
    def choose(self, role: str) -> None:
        if self.ctl.op is None:
            return
        if self.ctl.busy:
            toast(self, tr("ops.busy"), "review")
            return
        path = dialogs.open_file(self, self.cards[role].spec().name, "", FILE_FILTER)
        if not path:
            return
        try:
            kind, sheets = file_sheets(path, self.ctl.recon.max_bytes)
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
        card = self.cards[role]
        described = card.spec()

        def done(result: Any) -> None:
            ds, size, sha = result
            system = described.system
            if not card.system_chosen:  # the user did not choose: suggest from the headers
                system = guess_system(ds.columns) or system
            self.ctl.recon.register_source(
                op, role, req, ds, size, sha, self.ctl.reviewer(), system, described.name
            )
            self.ctl.datasets[role] = ds
            self.ctl.load_errors.pop(role, None)
            self.ctl.result = None
            toast(self, tr("ops.files.imported", file=ds.label, rows=f"{ds.height:,}"), "success")
            self.ctl.notify()
            self.refresh()

        def failed(exc: BaseException) -> None:
            if isinstance(exc, EncodingConfirmationRequired):
                dlg = EncodingDialog(exc, self)
                if dlg.exec():
                    self._import(role, ImportRequest(req.path, req.sheet, dlg.encoding()))
                return
            toast(self, error_text(exc), "error")

        self.ctl.run(
            lambda progress, r: import_file(r, progress, self.ctl.recon.max_bytes),
            done,
            req,
            on_failed=failed,
        )

    def accept_new(self, role: str) -> None:
        op = self.ctl.op
        if op is None:
            return
        sf = self.ctl.store.active_file(op.id, role)
        if sf is not None:
            self._import(role, self.ctl.recon.request_of(sf))

    def remove(self, role: str) -> None:
        op = self.ctl.op
        if op is None:
            return
        self.ctl.store.remove_file(op.id, role, self.ctl.reviewer())
        self.ctl.datasets.pop(role, None)
        self.ctl.result = None
        self.ctl.recon.refresh_state(op.id)
        self.ctl.notify()
        self.refresh()


_ = QComboBox
