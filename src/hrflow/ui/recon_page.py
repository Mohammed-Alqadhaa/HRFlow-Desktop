"""Data Reconciliation page: the list of reconciliations, a short create form and the workspace.

Workspace stages: Overview · Sources · Matching · Review · Deliverables. Every figure shown comes from
recorded local data (files registered, the last matching run, cases, packages).
"""

from __future__ import annotations

import contextlib
from typing import Any

from PySide6.QtCore import QDate, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hrflow.i18n import has_key, tr
from hrflow.operations import cases as C
from hrflow.operations.model import ClosingState, OperationKind
from hrflow.operations.store import OperationStore
from hrflow.ui import dialogs, icons, motion
from hrflow.ui.components import (
    ICON_GAP,
    Badge,
    Card,
    MetricTile,
    Segmented,
    Stepper,
    button,
    icon_button,
    label,
    page_header,
    toast,
)
from hrflow.ui.datefields import MonthField
from hrflow.ui.guards import RingCheckBox
from hrflow.ui.ops_common import clear_layout, empty_card, error_text
from hrflow.ui.ops_page import STATE_TONE, OperationCard, default_workspace
from hrflow.ui.recon_common import ReconController
from hrflow.ui.recon_deliver import DeliverablesStage
from hrflow.ui.recon_focus import ReviewStage
from hrflow.ui.recon_match import MatchingStage
from hrflow.ui.recon_sources import SourcesStage
from hrflow.utils.settings import Settings

STAGES = ("overview", "sources", "matching", "review", "deliverables")
STAGE_ICONS = {
    "overview": "dashboard",
    "sources": "upload",
    "matching": "merge",
    "review": "review",
    "deliverables": "export",
}


class CreateForm(Card):
    created = Signal(str)
    cancelled = Signal()

    def __init__(self, ctl: ReconController) -> None:
        super().__init__(padding=16, spacing=10)
        self.ctl = ctl
        self.lay.addWidget(label(tr("recon.new.title"), "subtitle"))
        self.lay.addWidget(label(tr("recon.new.text"), "caption", wrap=True))
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        self.period = MonthField()  # the month by its name, in the interface language (D-20)
        today = QDate.currentDate()
        self.period.setDate(QDate(today.year(), today.month(), 1).addMonths(-1))
        self.folder = QLineEdit(default_workspace())
        frow = QHBoxLayout()
        frow.addWidget(self.folder, 1)
        frow.addWidget(button(tr("ops.new.browse"), "ghost", "folder", on_click=self._browse))
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("recon.new.name_placeholder"))
        self.saudi = RingCheckBox(tr("recon.new.saudi"))
        self.saudi.setToolTip(tr("recon.opt.wage_rule_tip"))
        self.saudi.setChecked(True)  # the usual Saudi setting; it can be changed under Matching
        form.addRow(label(tr("ops.new.period"), "muted"), self.period)
        form.addRow(label(tr("ops.new.folder"), "muted"), frow)
        form.addRow(label(tr("ops.new.name"), "muted"), self.name)
        form.addRow(label("", "muted"), self.saudi)
        self.lay.addLayout(form)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button(tr("common.cancel"), "ghost", on_click=self.cancelled.emit))
        self.create_btn = button(tr("recon.new.create"), "primary", "plus", on_click=self._create)
        row.addWidget(self.create_btn)
        self.lay.addLayout(row)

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
        try:
            from hrflow.ui.recon_match import WAGE_RULE

            options = {"amount_rules": [dict(WAGE_RULE)]} if self.saudi.isChecked() else None
            op = self.ctl.recon.create_reconciliation(
                f"{d.year():04d}-{d.month():02d}",
                folder,
                self.name.text().strip(),
                options,
                self.ctl.reviewer(),
            )
        except Exception as exc:
            toast(self, error_text(exc), "error")
            return
        self.created.emit(op.id)


class OverviewStage(QScrollArea):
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
        self.lay.setSpacing(14)
        self.stepper = Stepper([tr(f"recon.stage.{s}") for s in STAGES[1:]])
        self.lay.addWidget(self.stepper)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        self.lay.addLayout(self.grid)
        self.next_card = Card(padding=16, spacing=6)
        self.next_title = label("", "subtitle")
        self.next_text = label("", "caption", wrap=True)
        self.next_btn = button("", "primary", "chevron_right")
        self.next_btn.clicked.connect(
            lambda: self.open_stage.emit(self.next_btn.property("target") or "sources")
        )
        self.next_card.lay.addWidget(self.next_title)
        self.next_card.lay.addWidget(self.next_text)
        self.next_card.lay.addWidget(self.next_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.lay.addWidget(self.next_card)
        self.activity = Card(padding=16, spacing=4)
        self.lay.addWidget(self.activity)
        self.lay.addStretch(1)

    def refresh(self) -> None:
        op = self.ctl.op
        if op is None:
            return
        svc, store = self.ctl.recon, self.ctl.store
        files = store.active_files(op.id)
        run = store.last_run(op.id, svc.task(op))
        current = run is not None and svc.run_is_current(op, run)
        k = svc.case_counts(op)
        pkgs = store.packages(op.id)
        confirmed = len(files) - len(svc.unconfirmed(op, self.ctl.datasets)) if self.ctl.datasets else 0
        tiles = [
            (f"{len(files)}", tr("recon.ov.sources", confirmed=confirmed), "upload", "accent", "sources"),
            (
                "—" if run is None else f"{run.counts.get('entities', 0):,}",
                tr("recon.ov.stale") if run is not None and not current else tr("recon.ov.employees"),
                "employees",
                "review" if run is not None and not current else "teal",
                "matching",
            ),
            (
                f"{k.open:,}",
                tr("recon.ov.open", critical=k.critical_open),
                "review",
                "error" if k.critical_open else "amber",
                "review",
            ),
            (f"{k.resolved - k.closed:,}", tr("recon.ov.resolved"), "success", "success", "review"),
            (f"{k.proposed:,}", tr("recon.ov.proposed"), "history", "info", "review"),
            (f"{len(pkgs)}", tr("recon.ov.packages"), "export", "accent", "deliverables"),
        ]
        clear_layout(self.grid)
        widgets: list[QWidget] = []
        for i, (value, caption, icon, tone, target) in enumerate(tiles):
            t = MetricTile(value, caption, icon, tone)
            t.clicked.connect(lambda tg=target: self.open_stage.emit(tg))
            t.setProperty("recon_tile", target)
            self.grid.addWidget(t, i // 3, i % 3)
            widgets.append(t)
        motion.enter(widgets)
        sources_ok = len(files) >= 2 and bool(self.ctl.datasets) and confirmed == len(files)
        done = 0
        if sources_ok:
            done = 1
        if done == 1 and current:
            done = 2
        if done == 2 and k.open == 0:
            done = 3
        if op.closing_state == ClosingState.PREPARED:
            done = 4
        self.stepper.set_state(done, min(done, 3))
        if done == 0:
            self._next("recon.next.sources", tr("recon.next.sources_text"), "sources")
        elif done == 1:
            self._next("recon.next.matching", tr("recon.next.matching_text"), "matching")
        elif done == 2:
            self._next(
                "recon.next.review", tr("recon.next.review_text", n=k.open, c=k.critical_open), "review"
            )
        elif done == 3:
            self._next("recon.next.deliverables", tr("recon.next.deliverables_text"), "deliverables")
        else:
            self._next("recon.next.prepared", tr("recon.next.prepared_text"), "deliverables")
        clear_layout(self.activity.lay)
        self.activity.lay.addWidget(label(tr("ops.ov.activity"), "subtitle"))
        for e in reversed(store.audit_events(op.id)[-8:]):
            self.activity.lay.addWidget(
                label(
                    tr(
                        "ops.ev.line",
                        when=e["at"].replace("T", " "),
                        what=tr(
                            f"recon.ev.{e['kind']}"
                            if has_key(f"recon.ev.{e['kind']}")
                            else f"ops.ev.{e['kind']}"
                        ),
                        who=e["entered_by"] or "—",
                    ),
                    "caption",
                )
            )

    def _next(self, title: str, text: str, target: str) -> None:
        self.next_title.setText(tr(title))
        self.next_text.setText(text)
        self.next_btn.setText(tr(f"recon.go.{target}"))
        self.next_btn.setProperty("target", target)


class ReconcilePage(QWidget):
    def __init__(self, settings: Settings, store_provider: Any) -> None:
        super().__init__()
        self.settings = settings
        self._store_provider = store_provider
        self.ctl: ReconController | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 24, 48, 18)
        lay.setSpacing(14)
        self._outer = lay
        self.views = QStackedWidget()
        lay.addWidget(self.views, 1)
        self.list_view = QWidget()
        ll = QVBoxLayout(self.list_view)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(14)
        head, _t, _s = page_header(tr("recon.title"), tr("recon.subtitle"))
        self.new_btn = button(tr("recon.new"), "primary", "plus", on_click=self.show_create)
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

        self.work = QWidget()
        wl = QVBoxLayout(self.work)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(12)
        whead = QHBoxLayout()
        whead.addWidget(icon_button("chevron_left", tr("recon.back"), self.show_list, 34))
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
            b = self.stage_tabs.add(s, tr(f"recon.stage.{s}"), STAGE_ICONS[s])
            b.setProperty("recon_stage", s)
        self.stage_tabs.changed.connect(self.show_stage)
        srow = QHBoxLayout()
        srow.addWidget(self.stage_tabs)
        srow.addStretch(1)
        self.busy_label = label("", "caption")
        srow.addWidget(self.busy_label)
        self.stage_row = srow  # Review puts its "One at a time / List" switch at the end of this row
        wl.addLayout(srow)
        self.stages = QStackedWidget()
        wl.addWidget(self.stages, 1)
        self.views.addWidget(self.work)
        self.stage_widgets: dict[str, QWidget] = {}
        self.current_stage = "overview"

    # ------------------------------------------------------------------ setup
    def store(self) -> OperationStore:
        return self._store_provider()

    def controller(self) -> ReconController:
        if self.ctl is None:
            self.ctl = ReconController(
                self.store(), self.settings.max_file_bytes, lambda: self.settings.reviewer_label
            )
            self.ctl.changed.connect(self._changed)
            self.ctl.busy_changed.connect(lambda b: self.busy_label.setText(tr("ops.working") if b else ""))
            self.ctl.busy_changed.connect(lambda b: None if b else self._trail())
            self.ctl.error.connect(lambda e: toast(self, error_text(e), "error"))
            self.ctl.remember_names = lambda: self.settings.remember_names
            self.overview = OverviewStage(self.ctl)
            self.sources = SourcesStage(self.ctl)
            self.matching = MatchingStage(self.ctl)
            self.review = ReviewStage(self.ctl, self.stage_row)
            self.review.mode.setVisible(self.current_stage == "review")
            self.deliverables = DeliverablesStage(self.ctl)
            for key, w in zip(
                STAGES,
                (self.overview, self.sources, self.matching, self.review, self.deliverables),
                strict=True,
            ):
                self.stage_widgets[key] = w
                self.stages.addWidget(w)
                w.open_stage.connect(self.show_stage)  # type: ignore[attr-defined]
            self.deliverables.show_cases.connect(self._show_cases)
        return self.ctl

    def showEvent(self, e: Any) -> None:
        super().showEvent(e)
        if self.views.currentWidget() is self.list_view:
            self.reload()

    # ------------------------------------------------------------------ list
    def reload(self) -> None:
        ctl = self.controller()
        clear_layout(self.cards)
        ops = ctl.store.operations((OperationKind.RECONCILE,))
        self._empty = None
        if not ops:
            # one way in: the header button is hidden while the list is empty
            self.new_btn.hide()
            self._empty = empty_card(
                tr("recon.empty_title"), tr("recon.empty_text"), tr("recon.new"), self.show_create
            )
            self.cards.addWidget(self._empty, 0, 0, 1, 2)
            self.cards.setRowStretch(1, 1)
            return
        self.new_btn.show()
        widgets: list[QWidget] = []
        for i, op in enumerate(ops):
            files = ctl.store.active_files(op.id)
            card = OperationCard(op, len(files), max(len(files), 2), C.counts(ctl.recon.cases_for(op)))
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
        form = CreateForm(ctl)
        form.created.connect(self._created)
        form.cancelled.connect(self._cancel_create)
        self.create_host.addWidget(form)
        motion.slide_fade_in(form, 0, 10, motion.NORMAL)

    def _created(self, op_id: str) -> None:
        clear_layout(self.create_host)
        self.open_operation(op_id, "sources")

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
    def open_operation(self, op_id: str, stage: str = "overview", case_id: str | None = None) -> None:
        ctl = self.controller()
        if ctl.busy:
            toast(self, tr("ops.busy"), "review")
            return
        ctl.open(op_id)
        self.views.setCurrentWidget(self.work)
        motion.slide_fade_in(self.work, 0, 10, motion.SLOW)
        self.sources.rebuild()
        self.matching.rebuild()
        self._header()
        self.show_stage(stage)
        if case_id:
            QTimer.singleShot(0, lambda: self.review.show_only([case_id]))
        ctl.load_files(self._loaded)

    def _loaded(self) -> None:
        ctl = self.ctl
        if ctl is None or ctl.op is None:
            return
        ctl.recon.refresh_state(ctl.op.id, ctl.datasets)
        ctl.refresh_names()
        ctl.notify()
        self._refresh_stage(self.current_stage)
        if ctl.load_errors:
            toast(self, tr("ops.load_problems", n=len(ctl.load_errors)), "review")

    def show_list(self) -> None:
        if self.ctl is not None and self.ctl.busy:
            toast(self, tr("ops.busy"), "review")
            return
        self.views.setCurrentWidget(self.list_view)
        self.reload()

    def _page_title(self) -> str:
        return tr("nav.review") if self.current_stage == "review" else tr("nav.reconcile")

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        from hrflow.ui.page import page_margins

        m = page_margins(self.width())
        self._outer.setContentsMargins(m, 24, m, 18)

    def show_stage(self, key: str) -> None:
        if key not in self.stage_widgets:
            return
        self.current_stage = key
        self.w_title.setText(self._page_title())
        self.stage_tabs.set_current(key)
        self.review.mode.setVisible(key == "review")
        w = self.stage_widgets[key]
        self.stages.setCurrentWidget(w)
        motion.slide_fade_in(w, 0, 8, motion.NORMAL)
        self._refresh_stage(key)

    def _refresh_stage(self, key: str) -> None:
        if key in self.stage_widgets:
            self.stage_widgets[key].refresh()  # type: ignore[attr-defined]

    def _show_cases(self, ids: list) -> None:
        self.show_stage("review")
        QTimer.singleShot(0, lambda: self.review.show_only(ids))

    def _changed(self) -> None:
        self._header()
        if self.current_stage == "overview":
            self.overview.refresh()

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
        """Where am I: each step shows whether it is done; Review says how many are left."""
        ctl = self.ctl
        if ctl is None or ctl.op is None or ctl.busy:
            return  # a background job is using the database; refreshed when it ends
        op, svc = ctl.op, ctl.recon
        files = ctl.store.active_files(op.id)
        run = ctl.store.last_run(op.id, svc.task(op))
        k = svc.case_counts(op)
        done = {
            "sources": len(files) >= 2 and bool(ctl.datasets) and not svc.unconfirmed(op, ctl.datasets),
            "matching": run is not None and svc.run_is_current(op, run),
            "review": run is not None and k.open == 0,
            "deliverables": op.closing_state == ClosingState.PREPARED,
        }
        for key, b in self.stage_tabs.buttons.items():
            text = tr(f"recon.stage.{key}")
            if key == "review" and run is not None and k.open:
                text = tr("recon.trail.review", n=f"{k.open:,}")
            ok = bool(done.get(key))
            if bool(b.property("stage_done")) != ok:
                # a drawn tick, not a character: it looks the same in every font and language
                b.setProperty("stage_done", ok)
                b.setIcon(
                    icons.icon("success", "success", 16, pad=ICON_GAP)
                    if ok
                    else icons.icon(STAGE_ICONS[key], "text", 16, pad=ICON_GAP)
                )
                b.setAccessibleDescription(tr("recon.trail.done") if ok else "")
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

    def detach(self) -> None:
        if self.ctl is not None:
            self.ctl.op = None
