"""Monthly Operations page: the list of operations, a short create form and the operation workspace.

Workspace stages: Overview · Files · Checks · Resolve · Output · Closing. Every figure shown comes from
recorded local data (files registered, runs, cases, packages) - never from what was merely viewed.
"""

from __future__ import annotations

import contextlib
import datetime as dt
from functools import partial
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDate, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hrflow.app.tasks import TASKS
from hrflow.i18n import finding_message, is_rtl, tr
from hrflow.operations import cases as C
from hrflow.operations.model import (
    MONTHLY_KINDS,
    ROLES,
    CaseState,
    ClosingState,
    Operation,
    OperationKind,
    required_roles,
)
from hrflow.operations.service import OPTION_IDS
from hrflow.operations.store import OperationStore
from hrflow.ui import dialogs, icons, motion, theme
from hrflow.ui.components import (
    ICON_GAP,
    Badge,
    Card,
    Segmented,
    button,
    icon_button,
    label,
    page_header,
    set_variant,
    toast,
)
from hrflow.ui.datefields import MonthField
from hrflow.ui.guards import SafeComboBox
from hrflow.ui.ops_closing import ClosingStage
from hrflow.ui.ops_common import OpsController, clear_layout, empty_card, error_text
from hrflow.ui.ops_files import FilesStage
from hrflow.ui.ops_output import OutputStage
from hrflow.ui.ops_resolve import ResolutionCenter
from hrflow.ui.page import legend, panel_head
from hrflow.ui.widgets import OptionsForm
from hrflow.utils.settings import Settings

STATE_TONE = {
    ClosingState.DRAFT: "info",
    ClosingState.IN_PROGRESS: "accent",
    ClosingState.REVIEW_REQUIRED: "review",
    ClosingState.READY: "success",
    ClosingState.PREPARED: "success",
    ClosingState.REOPENED: "review",
}
STAGES = ("overview", "files", "checks", "resolve", "output", "closing")


def stages_done(ctl: OpsController) -> int:
    """How many of Files, Checks, Review, Output, Finish are complete (from recorded data only)."""
    op = ctl.op
    if op is None:
        return 0
    svc, store = ctl.service, ctl.store
    files = store.active_files(op.id)
    run = store.last_run(op.id, svc.task(op))
    k = svc.case_counts(op)
    if op.closing_state == ClosingState.PREPARED:
        return 5
    done = 0
    if all(r in files for r in required_roles(op.kind)):
        done = 1
    if done == 1 and run is not None and svc.run_is_current(op, run):
        done = 2
    if done == 2 and k.critical_open == 0 and k.proposed == 0:
        done = 3
    if done == 3 and op.closing_state == ClosingState.READY:
        done = 4
    return done


STAGE_ICONS = {
    "overview": "dashboard",
    "files": "upload",
    "checks": "shield",
    "resolve": "review",
    "output": "columns",
    "closing": "check",
}


def default_workspace() -> str:
    r"""Where new operations keep their packages: ``Documents\HRFlow Operations``, or inside the data-folder
    override (``HRFLOW_HOME``) when one is set, so a test or QA workspace writes nothing elsewhere."""
    import os

    override = os.environ.get("HRFLOW_HOME")
    if override:
        return str(Path(override) / "HRFlow Operations")
    docs = Path.home() / "Documents"
    return str((docs if docs.is_dir() else Path.home()) / "HRFlow Operations")


# ---------------------------------------------------------------------------- list view
class OperationCard(Card):
    opened = Signal(str)
    deleted = Signal(str)

    def __init__(self, op: Operation, files: int, needed: int, counts: C.CaseCounts) -> None:
        super().__init__(clickable=True, padding=16, spacing=6)
        self.op_id = op.id
        self.setProperty("operation_id", op.id)
        head = QHBoxLayout()
        head.addWidget(label(op.name, "subtitle", wrap=True), 1)
        head.addWidget(
            Badge(tr(f"ops.state.{op.closing_state}"), STATE_TONE[op.closing_state]),
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        self.lay.addLayout(head)
        self.lay.addWidget(
            label(
                tr("ops.card.sub", kind=tr(f"ops.kind.{op.kind}"), start=op.period_start, end=op.period_end),
                "caption",
            )
        )
        stats = QHBoxLayout()
        stats.setSpacing(14)
        for text in (
            tr("ops.card.files", n=files, of=needed),
            tr("ops.card.open", n=counts.open),
            tr("ops.card.resolved", n=counts.resolved),
        ):
            stats.addWidget(label(text, "body"))
        stats.addStretch(1)
        menu = icon_button("trash", tr("ops.delete"), lambda: self.deleted.emit(self.op_id), 28)
        stats.addWidget(menu)
        self.lay.addLayout(stats)
        last = tr(f"ops.step.{op.last_step}") if op.last_step else tr("ops.step.created")
        self.lay.addWidget(
            label(tr("ops.card.updated", step=last, when=op.updated_at.replace("T", " ")), "caption")
        )
        self.clicked.connect(lambda: self.opened.emit(self.op_id))


class CreateForm(Card):
    created = Signal(str)
    cancelled = Signal()

    def __init__(self, ctl: OpsController, workflows: list[Any]) -> None:
        super().__init__(padding=16, spacing=10)
        self.ctl = ctl
        self.lay.addWidget(label(tr("ops.new.title"), "subtitle"))
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        self.period = MonthField()  # the month by its name, in the interface language (D-20)
        today = QDate.currentDate()
        self.period.setDate(QDate(today.year(), today.month(), 1).addMonths(-1))
        self.kind = Segmented()
        self.kind.add(OperationKind.PAYROLL, tr("ops.kind.payroll"), "payroll")
        self.kind.add(OperationKind.ATTENDANCE, tr("ops.kind.attendance"), "attendance")
        self.folder = QLineEdit(default_workspace())
        browse = button(tr("ops.new.browse"), "ghost", "folder", on_click=self._browse)
        frow = QHBoxLayout()
        frow.addWidget(self.folder, 1)
        frow.addWidget(browse)
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("ops.new.name_placeholder"))
        self.workflow = SafeComboBox()
        self.workflow.addItem(tr("ops.new.no_workflow"), None)
        self._workflows = workflows
        self.kind.changed.connect(lambda _k: self._fill_workflows())
        self._fill_workflows()
        form.addRow(label(tr("ops.new.period"), "muted"), self.period)
        form.addRow(label(tr("ops.new.kind"), "muted"), self.kind)
        form.addRow(label(tr("ops.new.folder"), "muted"), frow)
        form.addRow(label(tr("ops.new.name"), "muted"), self.name)
        form.addRow(label(tr("ops.new.workflow"), "muted"), self.workflow)
        self.lay.addLayout(form)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button(tr("common.cancel"), "ghost", on_click=self.cancelled.emit))
        self.create_btn = button(tr("ops.new.create"), "primary", "plus", on_click=self._create)
        row.addWidget(self.create_btn)
        self.lay.addLayout(row)

    def _fill_workflows(self) -> None:
        kind = self.kind.current() or OperationKind.PAYROLL
        task = "payroll" if kind == OperationKind.PAYROLL else "attendance"
        self.workflow.clear()
        self.workflow.addItem(tr("ops.new.no_workflow"), None)
        for p in self._workflows:
            if p.task == task:
                self.workflow.addItem(p.name, p.id)

    def _browse(self) -> None:
        d = dialogs.folder(self, tr("ops.new.folder"), self.folder.text())
        if d:
            self.folder.setText(d)

    def _create(self) -> None:
        folder = self.folder.text().strip()
        if not folder:
            toast(self, tr("ops.new.need_folder"), "error")
            return
        d = self.period.date()
        period = f"{d.year():04d}-{d.month():02d}"
        kind = self.kind.current() or OperationKind.PAYROLL
        options: dict[str, Any] = {}
        wf_id = self.workflow.currentData()
        wf = next((p for p in self._workflows if p.id == wf_id), None)
        if wf is not None:
            spec = TASKS["payroll" if kind == OperationKind.PAYROLL else "attendance"]
            keep = {o.id for o in spec.options} - {"period_start", "period_end"}
            options = {k: v for k, v in wf.options.items() if k in keep and not k.startswith("_")}
            options["_workflow"] = wf.id
        try:
            op = self.ctl.service.create(
                kind, period, folder, self.name.text().strip(), options, self.ctl.reviewer()
            )
        except Exception as exc:
            toast(self, error_text(exc), "error")
            return
        if wf is not None:  # saved column choices are used as suggestions and checked against each file
            for role, mapping in wf.mapping.items():
                if isinstance(mapping, dict) and role in [r for r, _l, _q in ROLES[op.kind]]:
                    self.ctl.store.save_mapping(op.id, role, mapping, None, self.ctl.reviewer())
        self.created.emit(op.id)


# ---------------------------------------------------------------------------- stages
class StepBand(QWidget):
    """.stepband: eight thin warp lines. A completed step keeps its woven thread colour (drawn in once);
    the current step and the steps still ahead run on a neutral track (handoff: progress comes from
    completed checks only, never a partly filled band)."""

    def __init__(self, state: str, tone: str) -> None:
        super().__init__()
        self.state = state
        self.tone = tone
        self.setFixedHeight(28)
        self.progress = 1.0 if state != "complete" or motion.reduced() else 0.0
        if state == "complete" and not motion.reduced():
            from PySide6.QtCore import QVariantAnimation

            a = QVariantAnimation(self)
            a.setStartValue(0.1)
            a.setEndValue(1.0)
            a.setDuration(400)
            a.valueChanged.connect(self._step)
            a.start()
            self._anim = a

    def _step(self, v) -> None:
        self.progress = float(v)
        self.update()

    def paintEvent(self, e) -> None:
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QPainter

        p = QPainter(self)
        w = self.width()
        rtl = is_rtl()
        for i in range(8):
            y = 2 + i * 3
            if self.state == "complete":
                length = w * min(1.0, max(0.0, self.progress * (1 + i * 0.035)))
                color = theme.qcolor(self.tone)
            else:
                length = w
                color = theme.qcolor("line_hi" if self.state == "current" else "line")
            x = w - length if rtl else 0
            p.fillRect(QRectF(x, y, length, 2), color)
        p.end()


class PeriodStep(QFrame):
    """One joined stage: its band, its name (with the state said in words, not only in colour) and note.
    The current stage carries a leading rule in the key colour and its name in that colour."""

    def __init__(self, name: str, note: str, state: str, tone: str, first: bool = False) -> None:
        super().__init__()
        self.setObjectName("PeriodStep")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(13, 0, 13, 4)
        lay.setSpacing(2)
        lay.addWidget(StepBand(state, tone))
        b = label(("✓ " if state == "complete" else "") + name)
        b.setFont(theme.ui_font(14, QFont.Weight.DemiBold))
        if state == "current":
            b.setStyleSheet(f"color: {theme.color('key')};")
        b.setAccessibleName(f"{name} · {tr(f'period.step_state.{state}')}")
        lay.addWidget(b)
        s = label(note, "caption", wrap=True)
        lay.addWidget(s)
        self.setProperty("period_step", state)
        t = theme.TOKENS[theme.current()]
        lead = "right" if is_rtl() else "left"
        if state == "current":
            rule = f"border-{lead}: 2px solid {t['key']};"
        elif first:
            rule = "border: none;"
        else:
            rule = f"border-{lead}: 1px solid {t['line']};"
        self.setStyleSheet(f"QFrame#PeriodStep {{ background: transparent; border: none; {rule} }}")


class OverviewStage(QScrollArea):
    """The period loom (prototype ``periodEdition``): the period's status, four woven steps whose
    completion comes from the job itself (files received, checks current, cases decided, package),
    the cases still blocking the closing, and the closing balance with the next step."""

    open_stage = Signal(str)

    def __init__(self, ctl: OpsController) -> None:
        super().__init__()
        self.ctl = ctl
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        host = QWidget()
        host.setObjectName("Transparent")
        self.setWidget(host)
        self.lay = QVBoxLayout(host)
        self.lay.setContentsMargins(0, 0, 6, 0)
        self.lay.setSpacing(0)
        self.grid = QGridLayout()  # kept for callers that look for it
        self.next_title = label("", "subtitle")
        self.next_text = label("", "caption", wrap=True)
        self.next_btn = button("", "primary")
        self.next_btn.clicked.connect(
            lambda: self.open_stage.emit(self.next_btn.property("target") or "files")
        )
        self.activity = Card(padding=0, spacing=0)
        self.body = QVBoxLayout()
        self.body.setSpacing(0)
        self.lay.addLayout(self.body)
        self.lay.addStretch(1)

    def refresh(self) -> None:
        from hrflow.operations.summary import summarize
        from hrflow.ui import probe
        from hrflow.ui.dashboard import EventRow, case_field, empty_block, money, signed_money
        from hrflow.ui.ledger import Ledger, cell_label
        from hrflow.ui.page import identity

        op = self.ctl.op
        if op is None:
            return
        svc, store = self.ctl.service, self.ctl.store
        files = store.active_files(op.id)
        needed = required_roles(op.kind)
        run = store.last_run(op.id, svc.task(op))
        k = svc.case_counts(op)
        pkgs = store.packages(op.id)
        current_run = run is not None and svc.run_is_current(op, run)
        s = summarize(store, op)
        self.summary = s
        have = sum(1 for r in needed if r in files)
        steps_done = [
            have == len(needed),
            current_run,
            current_run and k.open == 0,
            op.closing_state == ClosingState.PREPARED,
        ]
        n_done = 0
        for d in steps_done:
            if not d:
                break
            n_done += 1
        clear_layout(self.body)
        loom = QFrame()
        loom.setProperty("surface", "wash")
        ll = QVBoxLayout(loom)
        ll.setContentsMargins(19, 17, 19, 19)
        ll.setSpacing(0)
        head = QHBoxLayout()
        ph = QVBoxLayout()
        ph.setSpacing(2)
        ph.addWidget(label(tr("period.status"), "small"))
        status = label(tr(f"period.state.{n_done}"))
        status.setProperty("role", "serif")
        ph.addWidget(status)
        head.addLayout(ph, 1)
        # the count of completed checks: the figure, and what it counts under it (handoff)
        tally = QVBoxLayout()
        tally.setSpacing(0)
        count = label(f"{n_done}")
        count.setFont(theme.ui_font(29, QFont.Weight(450)))
        count.setProperty("period_count", True)
        count.setAccessibleName(tr("period.checks_of", n=n_done, total=4))
        tally.addWidget(count, 0, Qt.AlignmentFlag.AlignTrailing)
        tally.addWidget(
            label(tr("period.checks_of_tail", total=4), "caption"), 0, Qt.AlignmentFlag.AlignTrailing
        )
        head.addLayout(tally)
        ll.addLayout(head)
        ll.addSpacing(17)
        row = QHBoxLayout()
        row.setSpacing(0)  # joined stages, a thin rule between them
        tones = ("sec", "iris", "gold", "key")
        notes = [
            tr("period.note.files", have=have, need=len(needed)),
            (
                tr("ops.ov.checks_stale")
                if run is not None and not current_run
                else tr("period.note.findings", n=f"{run.findings:,}")
                if run is not None
                else tr("period.note.not_run")
            ),
            tr("period.note.decided", a=f"{k.resolved:,}", b=f"{k.resolved + k.open:,}"),
            tr("period.note.prepared") if steps_done[3] else tr("period.note.after"),
        ]
        names = [
            tr("period.step.files"),
            tr("period.step.checks"),
            tr("period.step.resolve"),
            tr("period.step.signoff"),
        ]
        targets = ["files", "checks", "resolve", "closing"]
        self.steps: list[PeriodStep] = []
        for i in range(4):
            state = "complete" if i < n_done else "current" if i == n_done else "ahead"
            st = PeriodStep(names[i], notes[i], state, tones[i], first=i == 0)
            st.setCursor(Qt.CursorShape.PointingHandCursor)
            probe.attach(st, partial(self._step_evidence, i, names[i], notes[i], state, targets[i]))
            row.addWidget(st, 1)
            self.steps.append(st)
        ll.addLayout(row)
        self.body.addWidget(loom)
        self.body.addSpacing(21)

        work = QHBoxLayout()
        work.setSpacing(26)
        left = QVBoxLayout()
        left.setSpacing(0)
        more = label(tr("period.open_n", n=f"{s.open_count:,}"), "caption")
        left.addWidget(
            panel_head(tr("period.blocking") if s.open_count else tr("period.review_complete"), more)
        )
        if s.open_count:
            led = Ledger(
                [
                    (tr("th.employee"), 2, "start"),
                    (tr("th.field"), 2, "start"),
                    (tr("th.difference"), 1, "end"),
                ]
            )
            order = sorted(
                s.open_cases, key=lambda c: (not c.critical, c.difference is None, -(c.difference or 0))
            )
            for c in order[:8]:
                name = c.employee_name or (
                    tr("case.employee", ref=c.employee_key) if c.employee_key else tr(f"code.{c.code}")
                )
                who = identity(name, c.employee_key or "", "gold" if str(op.kind) == "attendance" else "iris")
                diff = (
                    cell_label(signed_money(c), "key")
                    if c.difference is not None
                    else cell_label(tr(f"code.{c.code}"), "muted", size=13)
                )
                if c.difference is None:
                    diff.setWordWrap(True)  # a finding's name wraps; it is never cut mid-word
                led.add_row(
                    [who, cell_label(case_field(c, str(op.kind))), diff],
                    on_click=partial(self.open_stage.emit, "resolve"),
                    accessible=name,
                )
            left.addWidget(led)
            if s.open_count > 8:
                rest = button(
                    tr("period.see_all", n=f"{s.open_count:,}"),
                    "link",
                    on_click=partial(self.open_stage.emit, "resolve"),
                )
                left.addWidget(rest, 0, Qt.AlignmentFlag.AlignLeading)
        else:
            left.addWidget(
                empty_block(
                    tr("period.state.4") if steps_done[3] else tr("period.ready_title"),
                    tr("period.ready_sub"),
                )
            )
        left.addStretch(1)
        work.addLayout(left, 17)
        side = QFrame()
        side.setObjectName("PeriodNext")
        side.setStyleSheet(
            f"QFrame#PeriodNext {{ border: none; border-top: 2px solid {theme.color('key')}; }}"
        )
        sl = QVBoxLayout(side)
        sl.setContentsMargins(4, 12, 4, 12)
        sl.setSpacing(0)
        sh = label(tr("period.balance"))
        sh.setFont(theme.ui_font(20, QFont.Weight.DemiBold))
        sl.addWidget(sh)
        sl.addSpacing(6)
        rows = [
            (tr("period.k.decided"), f"{k.resolved:,} / {k.resolved + k.open:,}"),
            (tr("period.k.critical"), f"{k.critical_open:,}"),
            (tr("period.k.pending"), f"{k.pending_review:,}"),
            (tr("dash.v.changes"), f"{money(s.variance)} {tr('unit.sar')}"),
            (tr("period.k.packages"), f"{len(pkgs):,}"),
        ]
        for a, b in rows:
            r = QFrame()
            r.setObjectName("KRow")
            r.setStyleSheet(f"QFrame#KRow {{ border: none; border-top: 1px solid {theme.color('line')}; }}")
            h = QHBoxLayout(r)
            h.setContentsMargins(0, 8, 0, 8)
            la = label(a)
            la.setFont(theme.ui_font(14))
            lb = label(b)
            lb.setFont(theme.ui_font(14, QFont.Weight.DemiBold))
            h.addWidget(la, 1)
            h.addWidget(lb)
            sl.addWidget(r)
        self._next_step(n_done, k, files, needed, op)
        sl.addSpacing(13)
        sl.addWidget(self.next_text)
        sl.addSpacing(6)
        sl.addWidget(self.next_btn)
        work.addWidget(side, 8, Qt.AlignmentFlag.AlignTop)
        self.body.addLayout(work)
        # activity: the audit log (never cell values)
        events = [e for e in store.audit_events(op.id) if e["kind"] != "run.output_recheck"][-4:]
        if events:
            self.body.addSpacing(22)
            self.body.addWidget(panel_head(tr("ops.ov.activity")))
            tones_ = ("sec", "iris", "gold")
            for i, e in enumerate(reversed(events)):
                when_ = (e["at"] or "").replace("T", " ")[11:16]
                self.body.addWidget(
                    EventRow(when_, tr(f"ops.ev.{e['kind']}"), e["entered_by"] or "—", tones_[i % 3])
                )

    def _next_step(self, done, k, files, needed, op) -> None:
        if done == 0:
            missing = [r for r in needed if r not in files]
            self._next(
                "ops.next.files",
                tr("ops.next.files_text", files=", ".join(self.ctl.role_label(r) for r in missing)),
                "files",
            )
        elif done == 1:
            self._next("ops.next.checks", tr("ops.next.checks_text"), "checks")
        elif done == 2:
            self._next(
                "ops.next.resolve", tr("ops.next.resolve_text", n=k.critical_open, p=k.proposed), "resolve"
            )
        elif done == 3 and op.closing_state != ClosingState.PREPARED:
            self._next("ops.next.closing", tr("ops.next.closing_text"), "closing")
        else:
            self._next("ops.next.prepared", tr("ops.next.prepared_text"), "closing")

    def _step_evidence(self, i, name, note, state, target):
        from hrflow.ui.probe import Evidence

        word = tr(f"period.word.{state}")
        return Evidence(
            title=name,
            lead=word,
            facts=[(tr("period.where"), note)],
            action=(tr(f"ops.go.{target}"), partial(self.open_stage.emit, target)),
        )

    def _next(self, title: str, text: str, target: str) -> None:
        self.next_title.setText(tr(title))
        self.next_text.setText(text)
        self.next_btn.setText(tr(f"ops.go.{target}"))
        self.next_btn.setProperty("target", target)


SEV_TONE = {"error": "error", "review": "review", "warning": "warning", "info": "muted"}


def flat_section(card: Any) -> None:
    """A Selvedge section: no framed card, a hairline above it, the page's own background."""
    t = theme.TOKENS[theme.current()]
    card.setObjectName("FlatSection")
    card.setStyleSheet(
        f"QFrame#FlatSection {{ background: transparent; border: none; border-top: 1px solid {t['line']};"
        f" border-radius: 0; }}"
    )
    card.lay.setContentsMargins(0, 16, 0, 12)


class ChecksStage(QScrollArea):
    open_stage = Signal(str)

    def __init__(self, ctl: OpsController) -> None:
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
        self.opt_card = Card(padding=14, spacing=8)
        flat_section(self.opt_card)
        self.opt_card.lay.addWidget(panel_head(tr("ops.chk.policy"), size=17))
        self.opt_host = QVBoxLayout()
        self.opt_card.lay.addLayout(self.opt_host)
        row = QHBoxLayout()
        self.stale = label("", "caption", tone="review", wrap=True)
        row.addWidget(self.stale, 1)
        self.run_btn = button(tr("ops.chk.run"), "primary", "play", on_click=self.run)
        row.addWidget(self.run_btn)
        self.opt_card.lay.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.hide()
        self.opt_card.lay.addWidget(self.progress)
        self.lay.addWidget(self.opt_card)
        self.result_card = Card(padding=14, spacing=6)
        flat_section(self.result_card)
        self.lay.addWidget(self.result_card)
        self.lay.addStretch(1)
        self.form: OptionsForm | None = None
        ctl.progress.connect(lambda f, _s: self.progress.setValue(int(f * 100)))

    def rebuild(self) -> None:
        clear_layout(self.opt_host)
        op = self.ctl.op
        if op is None:
            return
        spec = TASKS[self.ctl.service.task(op)]
        opts = tuple(o for o in spec.options if o.id in OPTION_IDS[op.kind])
        self.form = OptionsForm(opts, "")
        self.form.set_values(op.options)
        self.opt_host.addWidget(self.form)
        self.opt_host.addWidget(
            label(tr("ops.chk.period", start=op.period_start, end=op.period_end), "caption")
        )
        self.refresh()

    def refresh(self) -> None:
        op = self.ctl.op
        if op is None:
            return
        svc = self.ctl.service
        run = self.ctl.store.last_run(op.id, svc.task(op))
        current = run is not None and svc.run_is_current(op, run)
        self.stale.setText("" if run is None or current else tr("ops.chk.stale"))
        # one main button: Run until there are current results, then the way on to the review
        set_variant(self.run_btn, "ghost" if current else "primary")
        clear_layout(self.result_card.lay)
        self.result_card.lay.addWidget(panel_head(tr("ops.chk.results"), size=17))
        if run is None:
            self.result_card.lay.addWidget(label(tr("ops.chk.not_run"), "caption"))
            return
        self.result_card.lay.addWidget(
            label(tr("ops.chk.run_line", when=run.finished_at.replace("T", " "), n=run.findings), "caption")
        )
        n_cases = len([c for c in self.ctl.service.cases_for(op) if c.state != CaseState.CLOSED])
        if n_cases and n_cases != run.findings:
            # "82 results" and "81 to decide" are both right: say why (review finding UX-30)
            note = label(tr("ops.chk.results_cases", n=run.findings, cases=n_cases), "caption", wrap=True)
            note.setProperty("results_cases_note", True)
            self.result_card.lay.addWidget(note)
        # the result counts as legend knots in their severity colours (.chartfoot)
        self.result_card.lay.addWidget(
            legend([(SEV_TONE[s], f"{tr(f'sev.{s}')}  {run.counts.get(s, 0):,}") for s in SEV_TONE])
        )
        by_code: dict[str, list[Any]] = {}
        for c in self.ctl.service.cases_for(op):
            by_code.setdefault(c.code, []).append(c)
        from hrflow.ui.ledger import Ledger, cell_label

        led = Ledger(
            [
                (tr("ops.chk.th.finding"), 6, "start"),
                (tr("ops.chk.th.cases"), 2, "end"),
                (tr("ops.chk.th.open"), 2, "end"),
                (tr("ops.chk.th.tag"), 2, "end"),
            ]
        )
        for code, items in sorted(
            by_code.items(), key=lambda kv: (-sum(1 for c in kv[1] if c.critical), -len(kv[1]))
        ):
            open_n = sum(1 for c in items if c.outstanding)
            title = cell_label(tr(f"code.{code}"))
            title.setToolTip(finding_message(code, items[0].params))
            tag: QWidget = (
                Badge(tr("ops.res.critical"), "error") if any(c.critical for c in items) else cell_label("")
            )
            led.add_row(
                [
                    title,
                    cell_label(f"{len(items):,}"),
                    cell_label(f"{open_n:,}", "key" if open_n else "muted"),
                    tag,
                ],
                on_click=lambda: self.open_stage.emit("resolve"),
                accessible=f"{tr(f'code.{code}')} · {tr('ops.chk.code_counts', n=len(items), open=open_n)}",
            )
        self.result_card.lay.addWidget(led)
        go = button(
            tr("ops.go.resolve"),
            "primary" if current else "ghost",
            "chevron_right",
            on_click=lambda: self.open_stage.emit("resolve"),
        )
        go.setProperty("resolve_go", True)
        self.result_card.lay.addWidget(go, 0, Qt.AlignmentFlag.AlignLeft)

    def run(self) -> None:
        op = self.ctl.op
        if op is None or self.form is None:
            return
        missing = self.ctl.service.required_missing(op)
        if missing:
            toast(
                self,
                tr("ops.chk.need_files", files=", ".join(self.ctl.role_label(r) for r in missing)),
                "review",
            )
            self.open_stage.emit("files")
            return
        if any(r not in self.ctl.datasets for r in self.ctl.store.active_files(op.id)):
            toast(self, tr("ops.chk.files_not_loaded"), "review")
            self.open_stage.emit("files")
            return
        values = {k: v for k, v in self.form.values().items()}
        keep = {k: v for k, v in op.options.items() if k.startswith("_")}
        self.ctl.store.set_options(op.id, {**keep, **values}, self.ctl.reviewer())
        op = self.ctl.reload_op()
        started = self.ctl.service.stamp()
        self.progress.setValue(0)
        self.progress.show()
        self.run_btn.setEnabled(False)

        def done(result: Any) -> None:
            self.progress.hide()
            self.run_btn.setEnabled(True)
            _run, sync = self.ctl.service.record_run(op, self.ctl.datasets, result, started)
            self.ctl.refresh_names()
            toast(
                self,
                tr(
                    "ops.chk.done",
                    n=sum(len(r.findings) for r in result.values()),
                    created=sync.created,
                    closed=sync.closed,
                    changed=sync.invalidated,
                ),
                "success",
            )
            self.ctl.notify()
            self.refresh()

        def failed(exc: BaseException) -> None:
            self.progress.hide()
            self.run_btn.setEnabled(True)
            toast(self, error_text(exc), "error")
            if "mapping" in getattr(exc, "key", ""):
                self.open_stage.emit("files")

        self.ctl.run(lambda p: self.ctl.service.compute_all(op, self.ctl.datasets, p), done, on_failed=failed)


# ---------------------------------------------------------------------------- page
class OperationsPage(QWidget):
    def __init__(self, settings: Settings, profiles: Any, store: OperationStore | None = None) -> None:
        super().__init__()
        self.settings = settings
        self.profiles = profiles
        self._store = store
        self.ctl: OpsController | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 18, 26, 18)
        lay.setSpacing(14)
        self._outer = lay
        self.views = QStackedWidget()
        lay.addWidget(self.views, 1)
        # list
        self.list_view = QWidget()
        ll = QVBoxLayout(self.list_view)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(14)
        head, _t, _s = page_header(tr("ops.title"), tr("ops.subtitle"))
        self.new_btn = button(tr("ops.new"), "primary", "plus", on_click=self.show_create)
        head.addWidget(self.new_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        ll.addLayout(head)
        self.create_host = QVBoxLayout()
        ll.addLayout(self.create_host)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        cards_host = QWidget()
        cards_host.setObjectName("Transparent")
        self.cards = QGridLayout(cards_host)
        self.cards.setSpacing(12)
        self.cards.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(cards_host)
        ll.addWidget(scroll, 1)
        self.views.addWidget(self.list_view)
        # workspace
        self.work = QWidget()
        wl = QVBoxLayout(self.work)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(12)
        whead = QHBoxLayout()
        whead.addWidget(icon_button("chevron_left", tr("ops.back"), self.show_list, 34))
        tcol = QVBoxLayout()
        tcol.setSpacing(0)
        from hrflow.ui.page import Eyeline

        self.w_title = label("", "h1")
        self.w_sub = Eyeline("")
        tcol.setSpacing(4)
        tcol.addWidget(self.w_sub)
        tcol.addWidget(self.w_title)
        whead.addLayout(tcol, 1)
        self.w_state = Badge("", "info")
        whead.addWidget(self.w_state, 0, Qt.AlignmentFlag.AlignVCenter)
        self.w_reviewer = QLineEdit(settings.reviewer_label)
        self.w_reviewer.setPlaceholderText(tr("ops.reviewer_placeholder"))
        self.w_reviewer.setToolTip(tr("ops.reviewer_tip"))
        self.w_reviewer.setFixedWidth(200)
        self.w_reviewer.editingFinished.connect(self._save_reviewer)
        whead.addWidget(self.w_reviewer, 0, Qt.AlignmentFlag.AlignVCenter)
        wl.addLayout(whead)
        self.stage_tabs = Segmented()
        for s in STAGES:
            b = self.stage_tabs.add(s, tr(f"ops.stage.{s}"), STAGE_ICONS[s])
            b.setProperty("ops_stage", s)
        self.stage_tabs.changed.connect(self.show_stage)
        srow = QHBoxLayout()
        srow.addWidget(self.stage_tabs)
        srow.addStretch(1)
        self.busy_label = label("", "caption")
        srow.addWidget(self.busy_label)
        wl.addLayout(srow)
        self.stages = QStackedWidget()
        wl.addWidget(self.stages, 1)
        self.views.addWidget(self.work)
        self.stage_widgets: dict[str, QWidget] = {}
        self.current_stage = "overview"

    # ------------------------------------------------------------------ setup
    def store(self) -> OperationStore:
        if self._store is None:
            self._store = OperationStore()
        return self._store

    def controller(self) -> OpsController:
        if self.ctl is None:
            self.ctl = OpsController(
                self.store(), self.settings.max_file_bytes, lambda: self.settings.reviewer_label
            )
            self.ctl.changed.connect(self._changed)
            self.ctl.busy_changed.connect(lambda b: self.busy_label.setText(tr("ops.working") if b else ""))
            self.ctl.busy_changed.connect(lambda b: None if b else self._trail())
            self.ctl.error.connect(lambda e: toast(self, error_text(e), "error"))
            self.ctl.remember_names = lambda: self.settings.remember_names
            self._build_stages()
        return self.ctl

    def _build_stages(self) -> None:
        ctl = self.ctl
        assert ctl is not None
        self.overview = OverviewStage(ctl)
        self.files = FilesStage(ctl)
        self.checks = ChecksStage(ctl)
        self.resolve = ResolutionCenter(ctl)
        self.output = OutputStage(ctl)
        self.closing = ClosingStage(ctl)
        for key, w in zip(
            STAGES,
            (self.overview, self.files, self.checks, self.resolve, self.output, self.closing),
            strict=True,
        ):
            self.stage_widgets[key] = w
            self.stages.addWidget(w)
            if hasattr(w, "open_stage"):
                w.open_stage.connect(self.show_stage)
        self.closing.show_cases.connect(self._show_cases)
        self.files.files_changed.connect(lambda: None)

    def showEvent(self, e: Any) -> None:
        super().showEvent(e)
        if self.views.currentWidget() is self.list_view:
            self.reload()

    # ------------------------------------------------------------------ list
    def reload(self) -> None:
        ctl = self.controller()
        clear_layout(self.cards)
        ops = ctl.store.operations(MONTHLY_KINDS)
        self._empty = None
        if not ops:
            # one way in: the header button is hidden while the list is empty
            self.new_btn.hide()
            self._empty = empty_card(
                tr("ops.empty_title"), tr("ops.empty_text"), tr("ops.new"), self.show_create
            )
            self.cards.addWidget(self._empty, 0, 0, 1, 2)
            self.cards.setRowStretch(1, 1)
            return
        self.new_btn.show()
        widgets: list[QWidget] = []
        for i, op in enumerate(ops):
            files = ctl.store.active_files(op.id)
            needed = required_roles(op.kind)
            counts = C.counts(ctl.service.cases_for(op))
            card = OperationCard(op, sum(1 for r in needed if r in files), len(needed), counts)
            card.opened.connect(self.open_operation)
            card.deleted.connect(self.delete_operation)
            self.cards.addWidget(card, i // 2, i % 2)
            widgets.append(card)
        self.cards.setRowStretch(len(ops) // 2 + 1, 1)
        motion.enter(widgets)

    def _cancel_create(self) -> None:
        clear_layout(self.create_host)
        self.reload()

    def show_create(self) -> None:
        ctl = self.controller()
        if self.create_host.count():
            return
        empty = getattr(self, "_empty", None)
        if empty is not None:
            empty.hide()  # the form takes its place; no second "new" button under it
        self.new_btn.hide()
        form = CreateForm(ctl, self.profiles.profiles() if self.profiles is not None else [])
        form.created.connect(self._created)
        form.cancelled.connect(self._cancel_create)
        self.create_host.addWidget(form)
        motion.slide_fade_in(form, 0, 10, motion.NORMAL)

    def _created(self, op_id: str) -> None:
        clear_layout(self.create_host)
        self.open_operation(op_id, "files")

    def delete_operation(self, op_id: str) -> None:
        ctl = self.controller()
        op = ctl.store.operation(op_id)
        ans = QMessageBox.question(self, tr("ops.delete"), tr("ops.delete_confirm", name=op.name))
        if ans != QMessageBox.StandardButton.Yes:
            return
        ctl.store.delete_operation(op_id)
        toast(self, tr("ops.deleted"), "success")
        self.reload()

    # ------------------------------------------------------------------ workspace
    def open_operation(self, op_id: str, stage: str = "overview") -> None:
        ctl = self.controller()
        ctl.open(op_id)
        self.views.setCurrentWidget(self.work)
        motion.slide_fade_in(self.work, 0, 10, motion.SLOW)
        self.files.rebuild()
        self.checks.rebuild()
        self._header()
        self.show_stage(stage)
        ctl.load_files(self._loaded)

    def _loaded(self) -> None:
        ctl = self.ctl
        if ctl is None or ctl.op is None:
            return
        ctl.service.refresh_state(ctl.op.id, ctl.datasets)
        ctl.refresh_names()
        ctl.notify()
        if ctl.load_errors:
            toast(self, tr("ops.load_problems", n=len(ctl.load_errors)), "review")

    def show_list(self) -> None:
        if self.ctl is not None and self.ctl.busy:
            toast(self, tr("ops.busy"), "review")
            return
        self.views.setCurrentWidget(self.list_view)
        self.reload()

    def show_stage(self, key: str) -> None:
        if key not in self.stage_widgets:
            return
        self.current_stage = key
        self.stage_tabs.set_current(key)
        w = self.stage_widgets[key]
        self.stages.setCurrentWidget(w)
        motion.slide_fade_in(w, 0, 8, motion.NORMAL)
        self._refresh_stage(key)

    def _refresh_stage(self, key: str) -> None:
        if key == "overview":
            self.overview.refresh()
        elif key == "files":
            self.files.refresh()
        elif key == "checks":
            self.checks.refresh()
        elif key == "resolve":
            self.resolve.refresh()
        elif key == "output":
            self.output.refresh()
        elif key == "closing":
            self.closing.show_report()
            if self.ctl is not None and not self.ctl.busy:
                self.closing.evaluate()

    def _show_cases(self, ids: list) -> None:
        self.show_stage("resolve")
        QTimer.singleShot(0, lambda: self.resolve.show_only(ids))

    def _changed(self) -> None:
        self._header()
        if self.current_stage == "overview":
            self.overview.refresh()

    def _page_title(self) -> str:
        return tr("nav.operations")

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        from hrflow.ui.page import page_margins

        m = page_margins(self.width())
        self._outer.setContentsMargins(m, 24, m, 18)

    def _header(self) -> None:
        ctl = self.ctl
        if ctl is None or ctl.op is None:
            return
        op = ctl.op
        # the page keeps its own name as the title (prototype head()); the job is the eyeline above it
        self.w_title.setText(self._page_title())
        self.w_sub.setText(f"{op.name} · {op.period_start} – {op.period_end}")
        self.w_state.setText(tr(f"ops.state.{op.closing_state}"))
        self.w_state.set_tone(STATE_TONE[op.closing_state])
        self._trail()

    def _trail(self) -> None:
        """Where am I: each step shows a tick when done; Review says how many are left."""
        ctl = self.ctl
        if ctl is None or ctl.op is None or ctl.busy:
            return  # a background job is using the database; refreshed when it ends
        done = stages_done(ctl)
        k = ctl.service.case_counts(ctl.op)
        for i, key in enumerate(STAGES[1:]):
            b = self.stage_tabs.buttons[key]
            ok = i < done
            if bool(b.property("stage_done")) != ok:
                b.setProperty("stage_done", ok)
                b.setIcon(
                    icons.icon("success", "success", 16, pad=ICON_GAP)
                    if ok
                    else icons.icon(STAGE_ICONS[key], "text", 16, pad=ICON_GAP)
                )
                b.setAccessibleDescription(tr("recon.trail.done") if ok else "")
            text = tr(f"ops.stage.{key}")
            if key == "resolve" and done == 2 and k.open:
                text = tr("recon.trail.review", n=f"{k.open:,}")
            if b.text() != text:
                b.setText(text)
                b.setMinimumWidth(0)
                b.setMinimumWidth(b.sizeHint().width() + 14)

    def _save_reviewer(self) -> None:
        from hrflow.utils.settings import save_settings

        text = self.w_reviewer.text().strip()[:80]
        if text == self.settings.reviewer_label:
            return
        self.settings.reviewer_label = text
        with contextlib.suppress(OSError):
            save_settings(self.settings)

    def busy(self) -> bool:
        return self.ctl is not None and self.ctl.busy

    def close_store(self) -> None:
        if self.ctl is not None:
            self.ctl.op = None  # queued screen refreshes become no-ops (OPS-D01)
        if self._store is not None:
            self._store.close()


_ = dt
