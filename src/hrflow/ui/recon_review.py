"""Review stage: every discrepancy with the value of each source side by side, and what can be done.

The details panel answers, in this order: what differs, where each value came from (source, export
date, file column, row), why the values were compared, which actions are possible now, and what happens
after each of them. HRFlow never marks a value as the wrong one; the colours only tell different
values apart.
"""

from __future__ import annotations

from functools import partial
from typing import Any

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hrflow.core.models import ROW_COL
from hrflow.i18n import finding_message, tr
from hrflow.operations import cases as C
from hrflow.operations.model import Action, Case, CaseState, Correction, allowed
from hrflow.operations.store import StaleVersionError
from hrflow.reconcile.package import action_label, case_values, conclusion_label, field_label, values_text
from hrflow.reconcile.schema import norm_text
from hrflow.reconcile.service import field_kind, source_column
from hrflow.ui import motion, theme
from hrflow.ui.components import Badge, Card, button, divider, label, toast
from hrflow.ui.guards import RingRadio
from hrflow.ui.ops_common import OpsController, clear_layout, error_text
from hrflow.ui.ops_resolve import STATE_TONE, CaseModel, FitsItsContent, ResolutionCenter
from hrflow.ui.recon_common import VALUE_TONES, ReconController
from hrflow.ui.widgets import OptDate, compact_combo
from hrflow.validation.values import parse_decimal

MISMATCH_CODES = {
    "RECON_STATUS_CONFLICT",
    "RECON_STATUS_TIMING",
    "RECON_AMOUNT_MISMATCH",
    "RECON_AMOUNT_RULE_MISMATCH",
    "RECON_DATE_MISMATCH",
    "RECON_TEXT_MISMATCH",
}
EQUIVALENCE_CODES = {"RECON_TEXT_MISMATCH", "RECON_STATUS_CONFLICT"}


def value_chip(text: str, tone: str | None) -> QLabel:
    lab = QLabel(text if text != "" else "—")
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if tone:
        fg = theme.color(tone if tone in theme.TOKENS["dark"] else "text")
        bg = (
            theme.color(f"{tone}_tint")
            if f"{tone}_tint" in theme.TOKENS["dark"]
            else theme.color("info_tint")
        )
        lab.setStyleSheet(
            f"background: {bg}; color: {fg}; border-radius: 7px; padding: 2px 8px; font-weight: 600;"
        )
    return lab


class ReconCaseModel(CaseModel):
    """The shared case list, with reconciliation wording for the field, the values and the proposal."""

    # the difference and its values first: the case number is the least useful column while reviewing
    COLS = ("issue", "employee", "where", "original", "proposed", "state", "case")
    HEADERS = (("where", "rec.col.field"), ("original", "rec.col.values"), ("proposed", "rec.col.conclusion"))

    def __init__(self, ctl: ReconController) -> None:
        super().__init__()
        self.ctl = ctl

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            col = self.COLS[section]
            return tr(dict(self.HEADERS).get(col, f"ops.cm.{col}"))
        return None

    def data(
        self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if index.isValid() and role == Qt.ItemDataRole.DisplayRole:
            c = self.rows[index.row()]
            col = self.COLS[index.column()]
            if col == "employee":
                return c.employee_key or (tr("ops.res.row", row=c.row) if c.row is not None else "—")
            if col == "where":
                return field_label(c.column) or (self.ctl.role_label(c.role) if c.role else "—")
            if col == "original":
                return values_text(c, self.ctl.specs())
            if col == "proposed":
                if c.resolution and c.state in (CaseState.PROPOSED, CaseState.ACCEPTED, CaseState.REJECTED):
                    target = self.ctl.role_label(c.target_role) if c.target_role else ""
                    what = c.proposed_value or action_label(c)
                    return f"{target}: {what}" if target else what
                return conclusion_label(c)
        return super().data(index, role)


class ReconCaseDetails(FitsItsContent, QScrollArea):
    decided = Signal(str)
    updated = Signal(str)  # saved without a decision (a follow-up): the same case stays on screen
    open_stage = Signal(str)

    def __init__(self, ctl: ReconController) -> None:
        super().__init__()
        self.ctl = ctl
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.host.setObjectName("Transparent")
        self.setWidget(self.host)
        self.lay = QVBoxLayout(self.host)
        self.lay.setContentsMargins(4, 4, 4, 4)
        self.lay.setSpacing(10)
        self.case: Case | None = None
        self.value: QLineEdit | None = None
        self.target: Any = None
        self.choice: QButtonGroup | None = None
        self.show_empty()

    def show_empty(self) -> None:
        clear_layout(self.lay)
        self.case = None
        hint = label(tr("ops.res.pick"), "muted", wrap=True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lay.addStretch(1)
        self.lay.addWidget(hint)
        self.lay.addStretch(1)

    # ------------------------------------------------------------------ building
    def show_case(self, case: Case) -> None:
        clear_layout(self.lay)
        self.case = case
        self.value, self.target, self.choice = None, None, None
        specs = self.ctl.specs()
        head = QHBoxLayout()
        head.addWidget(label(tr(f"code.{case.code}"), "subtitle", wrap=True), 1)
        head.addWidget(
            Badge(tr(f"state.{case.state}"), STATE_TONE.get(case.state, "info")), 0, Qt.AlignmentFlag.AlignTop
        )
        self.lay.addLayout(head)
        badges = QHBoxLayout()
        badges.setSpacing(6)
        badges.addWidget(Badge(tr(f"sev.{case.severity}"), case.severity))
        if case.critical:
            badges.addWidget(Badge(tr("ops.res.critical"), "error"))
        badges.addWidget(Badge(tr(case.category), "info"))
        badges.addStretch(1)
        self.lay.addLayout(badges)
        who = case.employee_key or (tr("ops.res.row", row=case.row) if case.row is not None else "")
        if who:
            self.lay.addWidget(label(tr("recon.rev.employee", ref=who, case=case.id), "caption"))
        self.lay.addWidget(label(self._message(case), "body", wrap=True))

        self._comparison(case, specs)
        if case.state == CaseState.CLOSED:
            self.lay.addWidget(label(tr("ops.res.closed_note"), "caption", wrap=True))
        else:
            self._actions(case, specs)
            self._follow_up(case)
        self._history(case, specs)
        self.lay.addStretch(1)
        motion.fade_in(self.host, motion.FAST)

    def _message(self, case: Case) -> str:
        p = dict(case.params)
        p["source"] = self.ctl.role_label(case.role) if case.role else ""
        p["field_label"] = field_label(case.column)
        p["present_names"] = ", ".join(self.ctl.role_label(r) for r in p.get("present", []))
        return finding_message(case.code, p)

    def _comparison(self, case: Case, specs: dict[str, Any]) -> None:
        """Source · as of · file column · row · value, one line per source."""
        box = Card(padding=12, spacing=6)
        box.setProperty("recon_compare", True)
        box.lay.addWidget(label(tr("recon.rev.compare"), "overline"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(3, 1)
        for j, h in enumerate(("source", "as_of", "file_column", "value")):
            grid.addWidget(label(tr(f"rec.col.{h}"), "th"), 0, j)
        lines = self._lines(case, specs)
        tones: dict[str, str] = {}
        for i, (role, column, row, value, group) in enumerate(lines, start=1):
            spec = specs.get(role)
            grid.addWidget(
                label(spec.name if spec else role, "body", wrap=True), i, 0, Qt.AlignmentFlag.AlignTop
            )
            grid.addWidget(
                label((spec.as_of if spec else None) or "—", "caption"), i, 1, Qt.AlignmentFlag.AlignTop
            )
            where = column or "—"
            if row not in (None, ""):
                where = tr("recon.rev.column_row", column=where, row=row)
            grid.addWidget(label(where, "caption", wrap=True), i, 2, Qt.AlignmentFlag.AlignTop)
            tone = None
            if group is not None:
                tone = tones.setdefault(group, VALUE_TONES[len(tones) % len(VALUE_TONES)])
            chip = value_chip(value, tone)
            chip.setProperty("recon_value", role)
            grid.addWidget(chip, i, 3, Qt.AlignmentFlag.AlignTop)
        box.lay.addLayout(grid)
        why = self._why(case)
        if why:
            box.lay.addWidget(label(why, "caption", wrap=True))
        as_of = case.params.get("as_of") or case.params.get("as_of_all")
        if isinstance(as_of, dict) and len(set(as_of.values())) > 1:
            box.lay.addWidget(label(tr("recon.rev.snapshots_differ"), "caption", tone="review", wrap=True))
        hint = case.params.get("hint")
        if hint:
            box.lay.addWidget(
                label(
                    tr(f"recon.rev.hint.{hint}", ref=case.params.get("hint_key", "")),
                    "caption",
                    tone="review",
                    wrap=True,
                )
            )
        if lines:
            self.lay.addWidget(box)

    def _lines(self, case: Case, specs: dict[str, Any]) -> list[tuple[str, str, Any, str, str | None]]:
        """(source role, file column, row, shown value, group key for the colour)."""
        p = case.params
        at: dict[str, Any] = p["at"] if isinstance(p.get("at"), dict) else {}
        out: list[tuple[str, str, Any, str, str | None]] = []
        if case.code == "RECON_NAME_MISMATCH":  # names are read from the loaded files, never stored
            for role in p.get("roles", []):
                col = (p.get("columns") or {}).get(role, "")
                v = self.ctl.recon.live_value(self.ctl.datasets, role, at.get(role), col)
                out.append((role, col, at.get(role), v or tr("recon.rev.not_loaded"), norm_text(v) or ""))
        elif isinstance(p.get("values"), dict):
            kind = field_kind(case.column)
            for role, v in p["values"].items():
                text = "" if v is None else str(v)
                if kind == "amount":
                    d = parse_decimal(text)
                    group = str(d.normalize()) if d is not None else text
                elif isinstance(p.get("classes"), dict):
                    group = str(p["classes"].get(role))
                else:
                    group = norm_text(text) or ""
                out.append((role, (p.get("columns") or {}).get(role, ""), at.get(role), text, group))
        elif isinstance(p.get("entries"), list):
            for role, lbl, v in p["entries"]:
                shown = " + ".join(tr(f"rec.amount.{d}") for d in lbl.split("+"))
                out.append((role, shown, at.get(role), str(v), str(v)))
        elif case.code.startswith("RECON_NOT_IN_SOURCE"):
            present = set(p.get("present", []))
            for role in specs:
                if role in present:
                    rows = at.get(role) or []
                    out.append((role, "", ", ".join(str(r) for r in rows), tr("rec.present"), "present"))
                elif role == case.role:
                    out.append((role, "", "", tr("rec.absent"), "absent"))
        elif isinstance(p.get("records"), dict):
            for role, recs in p["records"].items():
                rows = at.get(role) or []
                for n, rec in enumerate(recs):
                    text = " · ".join(f"{tr(f'rec.id.{k}')}: {v}" for k, v in rec.items())
                    out.append((role, "", rows[n] if n < len(rows) else "", text, text))
        elif case.code in ("RECON_DUPLICATE_ID", "RECON_MISSING_IDENTIFIER") and case.role:
            spec = specs.get(case.role)
            col = (source_column(spec, case.column) or "") if spec else ""
            for r in case.rows or ([case.row] if case.row is not None else []):
                out.append((case.role, col, r, self._row_summary(case.role, r), None))
        return out

    def _row_summary(self, role: str, row: int) -> str:
        ds = self.ctl.datasets.get(role)
        if ds is None:
            return tr("recon.rev.not_loaded")
        rec = ds.df.filter(ds.df[ROW_COL] == row)
        if rec.height == 0:
            return tr("recon.rev.not_loaded")
        spec = self.ctl.specs().get(role)
        vals: list[str] = []
        if spec is not None:
            # the record in the user's words: name, department, job, basic salary (review finding UX-06)
            wanted = [
                (tr("rec.field.name_short"), spec.fields.get("name")),
                (tr("rec.field.department"), spec.fields.get("department")),
                (tr("rec.field.job_title"), spec.fields.get("job_title")),
                (tr("rec.amount.basic"), spec.amounts.get("basic")),
            ]
            for lbl, col in wanted:
                if col and col in rec.columns and rec[col][0] not in (None, ""):
                    vals.append(f"{lbl}: {rec[col][0]}")
        if not vals:
            vals = [f"{c}: {rec[c][0]}" for c in ds.columns[:4] if rec[c][0] not in (None, "")]
        text = " · ".join(vals) or "—"
        return text if len(text) <= 90 else text[:89] + "…"

    def _why(self, case: Case) -> str:
        if case.code == "RECON_AMOUNT_RULE_MISMATCH":
            return tr("recon.rev.why_rule", rule=field_label(case.column))
        if case.code in MISMATCH_CODES:
            key = "recon.rev.why_amount" if field_kind(case.column) == "amount" else "recon.rev.why_field"
            return tr(key, field=field_label(case.column))
        if case.code.startswith("RECON_NOT_IN_SOURCE"):
            return tr("recon.rev.why_presence")
        if case.code == "RECON_IDENTITY_CONFLICT":
            return tr("recon.rev.why_identity")
        return ""

    # ------------------------------------------------------------------ decision box
    def _actions(self, case: Case, specs: dict[str, Any]) -> None:
        box = Card(padding=12, spacing=8)
        box.lay.addWidget(label(tr("ops.res.decide"), "subtitle"))
        can_propose = allowed(Action.PROPOSE, case.state) and case.correction != Correction.NONE
        self.next_note = label("", "caption", wrap=True)
        if can_propose and case.correction == Correction.VALUE:
            roles = [case.role] if case.role else list((case.params.get("values") or {}).keys())
            self.target = compact_combo()
            for r in roles:
                if r in specs:
                    self.target.addItem(tr("recon.rev.change_in", source=specs[r].name), r)
            if case.target_role:
                self.target.setCurrentIndex(max(self.target.findData(case.target_role), 0))
            self.target.currentIndexChanged.connect(lambda _i: self._consequence())
            self.value = QLineEdit(case.proposed_value or "")
            self.value.setPlaceholderText(tr(f"recon.rev.value.{field_kind(case.column) or 'text'}"))
            box.lay.addWidget(label(tr("recon.rev.propose_value"), "caption"))
            box.lay.addWidget(self.target)
            box.lay.addWidget(self.value)
        elif can_propose and case.correction == Correction.ACTION:
            self.choice = QButtonGroup(box)
            if case.code == "RECON_IDENTITY_CONFLICT":
                options = (["link"] if case.params.get("linkable") else []) + ["separate"]
            else:
                options = ["add_to_source", "remove_from_sources"]
            for opt in options:
                rb = RingRadio(tr(f"recon.rev.opt.{opt}", source=self.ctl.role_label(case.role)))
                rb.setProperty("choice", opt)
                rb.setChecked(case.resolution == opt)
                rb.toggled.connect(lambda _on: self._consequence())
                self.choice.addButton(rb)
                box.lay.addWidget(rb)
        elif can_propose and case.correction == Correction.RETAIN:
            box.lay.addWidget(label(tr("ops.res.keep_which"), "caption"))
            self.choice = QButtonGroup(box)
            for r in case.rows:
                rb = RingRadio(f"{tr('ops.res.row', row=r)} — {self._row_summary(case.role, r)}")
                rb.setProperty("row", r)
                rb.setChecked(case.retain_row == r)
                self.choice.addButton(rb)
                box.lay.addWidget(rb)
        box.lay.addWidget(self.next_note)
        self.reason = QLineEdit()
        self.reason.setPlaceholderText(tr("ops.res.reason_placeholder"))
        box.lay.addWidget(self.reason)
        buttons: list[Any] = []

        def add(action: Action, key: str, variant: str = "ghost", resolution: str | None = None) -> None:
            if not allowed(action, case.state):
                return
            if action == Action.PROPOSE and case.correction == Correction.NONE:
                return
            if action == Action.EXCEPTION and case.critical:
                return
            b = button(tr(key), variant, on_click=partial(self._do, action, resolution))
            b.setProperty("ops_action", str(action) + (f":{resolution}" if resolution else ""))
            b.setToolTip(tr(f"{key}_tip"))
            buttons.append(b)

        add(Action.PROPOSE, "recon.act.propose", "primary")
        add(Action.ACCEPT, "recon.act.accept", "primary")
        add(Action.REJECT, "ops.act.reject")
        if case.code in MISMATCH_CODES:
            add(Action.CONFIRM, "recon.act.both_valid", resolution="both_valid")
        add(
            Action.CONFIRM,
            "recon.act.expected" if case.code.startswith("RECON_NOT_IN_SOURCE") else "recon.act.no_change",
            resolution="expected" if case.code.startswith("RECON_NOT_IN_SOURCE") else "no_change",
        )
        add(Action.REVIEW, "recon.act.investigate")
        add(Action.DEFER, "ops.act.defer")
        add(Action.EXCEPTION, "ops.act.exception")
        add(Action.REOPEN, "ops.act.reopen")
        for i in range(0, len(buttons), 2):
            row = QHBoxLayout()
            row.setSpacing(6)
            for b in buttons[i : i + 2]:
                row.addWidget(b)
            row.addStretch(1)
            box.lay.addLayout(row)
        if case.code in EQUIVALENCE_CODES and case.outstanding:
            vals = sorted({v for v in case_values(case).values() if v})
            if len(vals) >= 2:
                eq = button(tr("recon.act.equivalent"), "link", on_click=self._equivalent)
                eq.setToolTip(tr("recon.act.equivalent_tip", values=" = ".join(vals)))
                eq.setProperty("ops_action", "equivalent")
                box.lay.addWidget(eq, 0, Qt.AlignmentFlag.AlignLeft)
        if case.code in ("RECON_MAPPING_SUSPECT", "RECON_UNPARSED_VALUES"):
            box.lay.addWidget(
                button(tr("recon.go.sources"), "link", on_click=lambda: self.open_stage.emit("sources")),
                0,
                Qt.AlignmentFlag.AlignLeft,
            )
        box.lay.addWidget(
            label(
                tr("recon.rev.local_note", who=self.ctl.reviewer() or tr("ops.res.no_label")),
                "caption",
                wrap=True,
            )
        )
        self.lay.addWidget(box)
        self._consequence()

    def _consequence(self) -> None:
        """What happens after the proposal is accepted - shown before anything is recorded."""
        case = self.case
        if case is None:
            return
        specs = self.ctl.specs()
        text = ""
        if case.state == CaseState.PROPOSED:
            text = tr("recon.rev.next.awaiting")
        elif self.target is not None and self.target.currentData() in specs:
            spec = specs[self.target.currentData()]
            text = tr(f"recon.rev.next.{spec.owner}", source=spec.name)
        elif self.choice is not None and (checked := self.choice.checkedButton()) is not None:
            opt = checked.property("choice")
            if opt:
                text = tr(f"recon.rev.next.{opt}", source=self.ctl.role_label(case.role))
            elif case.role in specs:
                text = tr(f"recon.rev.next.{specs[case.role].owner}", source=specs[case.role].name)
        self.next_note.setText(text)
        self.next_note.setVisible(bool(text))

    def _follow_up(self, case: Case) -> None:
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(label(tr("recon.rev.follow_up"), "caption"))
        self.assignee = QLineEdit(case.assignee or "")
        self.assignee.setPlaceholderText(tr("recon.rev.assignee_placeholder"))
        row.addWidget(self.assignee, 1)
        self.due = OptDate()
        self.due.set_value(case.due_date)
        row.addWidget(self.due)
        save = button(tr("recon.rev.save_follow_up"), "ghost", on_click=self._assign)
        save.setProperty("ops_action", "assign")
        row.addWidget(save)
        w = QWidget()
        w.setLayout(row)
        self.lay.addWidget(w)

    def _history(self, case: Case, specs: dict[str, Any]) -> None:
        hist = self.ctl.store.decisions(case.id)
        self.lay.addWidget(divider())
        self.lay.addWidget(label(tr("ops.res.history", n=len(hist)), "subtitle"))
        if not hist:
            self.lay.addWidget(label(tr("ops.res.no_history"), "caption"))
        for d in reversed(hist):
            item = QVBoxLayout()
            item.setSpacing(1)
            item.addWidget(
                label(
                    tr(
                        "ops.res.hist_line",
                        at=d.at.replace("T", " "),
                        action=tr(f"act.{d.action}"),
                        frm=tr(f"state.{d.from_state}"),
                        to=tr(f"state.{d.to_state}"),
                    ),
                    "caption",
                    wrap=True,
                )
            )
            detail = []
            if d.resolution:
                detail.append(tr(f"rec.res.{d.resolution}"))
            if d.target_role in specs:
                detail.append(specs[d.target_role].name)
            if d.proposed_value:
                detail.append(tr("ops.res.hist_value", value=d.proposed_value))
            if d.retain_row is not None:
                detail.append(tr("ops.keep_row", row=d.retain_row))
            if d.reason:
                detail.append(tr(d.reason) if d.reason.startswith("sys.") else d.reason)
            if d.entered_by:
                detail.append(tr("ops.res.hist_by", who=d.entered_by))
            if detail:
                item.addWidget(label(" · ".join(detail), "body", wrap=True))
            self.lay.addLayout(item)

    # ------------------------------------------------------------------ actions
    def _do(self, action: Action, resolution: str | None = None) -> None:
        case = self.case
        if case is None:
            return
        value = self.value.text() if self.value is not None else None
        target = self.target.currentData() if self.target is not None else None
        retain = None
        if action == Action.PROPOSE and self.choice is not None:
            checked = self.choice.checkedButton()
            if checked is not None:
                resolution = checked.property("choice") or resolution
                retain = checked.property("row")
        try:
            after = self.ctl.recon.decide(
                case.id,
                action,
                case.version,
                self.reason.text(),
                self.ctl.reviewer(),
                value=value,
                target_role=target,
                resolution=resolution,
                retain_row=retain,
                datasets=self.ctl.datasets,
            )
        except StaleVersionError:
            toast(self, tr("err.ops_stale_case"), "review")
            self.decided.emit(case.id)
            return
        except C.DecisionError as exc:
            toast(self, exc.user_message(), "error")
            self.reason.setFocus()
            return
        except Exception as exc:  # pragma: no cover - shown to the user, never hidden
            toast(self, error_text(exc), "error")
            return
        if after.version != case.version:
            note = tr("ops.res.recorded", state=tr(f"state.{after.state}"))
            if after.code == "RECON_IDENTITY_CONFLICT" and after.state == CaseState.ACCEPTED:
                note = tr("recon.rev.rerun_needed")
            toast(self, note, "success")
        self.decided.emit(case.id)

    def _equivalent(self) -> None:
        case, op = self.case, self.ctl.op
        if case is None or op is None or not case.column:
            return
        vals = sorted({v for v in case_values(case).values() if v})
        try:
            self.ctl.recon.add_equivalence(op, case.column, vals, self.ctl.reviewer())
        except Exception as exc:
            toast(self, error_text(exc), "error")
            return
        toast(self, tr("recon.rev.equivalent_done"), "success")
        self.decided.emit(case.id)

    def _assign(self) -> None:
        if self.case is None:
            return
        self.ctl.store.assign(self.case.id, self.assignee.text(), self.due.value(), self.ctl.reviewer())
        toast(self, tr("recon.rev.follow_up_saved"), "success")
        self.updated.emit(self.case.id)


class ListReview(ResolutionCenter):
    """The shared Resolution Center with the reconciliation list wording and comparison panel."""

    def make_model(self) -> CaseModel:
        assert isinstance(self.ctl, ReconController)
        return ReconCaseModel(self.ctl)

    def _load_names(self) -> None:
        # the names kept for this comparison (only when names are remembered): shown beside the
        # number and found by the search ("Alzaheri" found nothing in the list, hands-on test)
        op = self.ctl.op
        self.model.names = self.ctl.store.names(op.id) if op is not None else {}

    def make_details(self, ctl: OpsController) -> Any:
        assert isinstance(ctl, ReconController)
        details = ReconCaseDetails(ctl)
        details.open_stage.connect(self.open_stage)
        details.updated.connect(self._after_decision)
        return details
