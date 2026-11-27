"""Unified task workspace: Import → Configure → Run → Review → Export.

Layout: a compact configuration rail, a central table (data / issues / results /
changes) with one-click issue filters and search, and a contextual inspector.
"""

from __future__ import annotations

import contextlib
import logging
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtGui import QFont as QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hrflow.app.history import History, InputRef, RunRecord, record_from_result
from hrflow.app.tasks import TASK_ICONS, TASKS, TaskInputs, payroll_review, run_task, suggest_mapping
from hrflow.core.models import Dataset, Finding, Severity, TaskResult
from hrflow.i18n import is_rtl, tr
from hrflow.payroll.mapping_review import BLOCK, MappingIssue
from hrflow.profiles.store import Profile, ProfileStore
from hrflow.reports.excel import changes_frame
from hrflow.reports.localize import table_title
from hrflow.ui import icons, motion, theme
from hrflow.ui.components import (
    Banner,
    Card,
    ChipBar,
    EmptyState,
    Expander,
    Segmented,
    Stepper,
    button,
    elide,
    icon_button,
    icon_label,
    label,
    set_variant,
    toast,
)
from hrflow.ui.desk import SourceBook
from hrflow.ui.export_dialog import run_export
from hrflow.ui.guards import SafeComboBox
from hrflow.ui.inspector import Inspector
from hrflow.ui.marks import family_of as _family_of
from hrflow.ui.merge_panel import MergePanel
from hrflow.ui.models import ROW_HEADER, FindingsModel, FrameModel
from hrflow.ui.tables import DataTable
from hrflow.ui.theme import CONFIG_WIDTH, INSPECTOR_WIDTH, set_props
from hrflow.ui.widgets import DropFrame, FileSlot, MappingReviewCard, OptionsForm, RoleMapper, show_error
from hrflow.ui.workers import Worker, start
from hrflow.utils.settings import Settings

log = logging.getLogger(__name__)
SEV_KEYS = [Severity.ERROR, Severity.REVIEW, Severity.WARNING, Severity.INFO]
STEPS = ["step.import", "step.configure", "step.run", "step.review", "step.export"]


class _ResizeWatch(QObject):
    """Calls ``fn`` (after layout settles) whenever ``widget`` is resized."""

    def __init__(self, widget: QWidget, fn) -> None:
        super().__init__(widget)
        self.fn = fn
        widget.installEventFilter(self)

    def eventFilter(self, obj, e) -> bool:
        if e.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self, self.fn)  # dropped if the panel is gone by then
        return False


class _NoRecord:  # a placeholder record that draws nothing
    task = ""
    kind = "words"


_NO_RECORD: Any = _NoRecord()


def marks_family_tone(task_id: str) -> str:
    return _family_of(task_id)[1]


class ResultStat(Card):
    """One result figure (rows checked, errors, to review, warnings); click to filter."""

    def __init__(self, title: str, icon_name: str) -> None:
        super().__init__(clickable=True, padding=10, spacing=1)
        self.setObjectName("ResultStat")
        self.setAccessibleName(title)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(elide(title, "muted"), 1)
        self.icon = icon_label(icon_name, "text3", 16)
        head.addWidget(self.icon)
        self.lay.addLayout(head)
        self.value = label("0", "stat")
        self.value.setStyleSheet("font-size: 24px;")  # a strip figure, not a dashboard figure
        side = Qt.AlignmentFlag.AlignRight if is_rtl() else Qt.AlignmentFlag.AlignLeft
        self.value.setAlignment(Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self.value)
        self.scope = elide("", "caption")
        row.addWidget(self.scope, 1, Qt.AlignmentFlag.AlignVCenter)
        self.lay.addLayout(row)
        self.icon_name = icon_name
        self.restyle(first=False)

    def restyle(self, first: bool) -> None:
        t = theme.TOKENS[theme.current()]
        lead = "right" if is_rtl() else "left"
        rule = "none" if first else f"1px solid {t['line']}"
        self.setStyleSheet(
            f"QFrame#ResultStat {{ background: transparent; border: none; border-{lead}: {rule};"
            f" border-radius: 0; }} QFrame#ResultStat:hover {{ background: {t['band']}; }}"
        )

    def set(self, n: int, scope: str, tone: str | None) -> None:
        self.value.setText(f"{n:,}")
        set_props(self.value, tone=tone or "")
        self.scope.setText(scope)
        self.icon.setPixmap(icons.pixmap(self.icon_name, tone or "text3", 16))


class TaskPanel(QWidget):
    history_changed = Signal()

    def __init__(
        self,
        task_id: str,
        settings: Settings,
        profiles: ProfileStore,
        parent: QWidget | None = None,
        history: History | None = None,
    ) -> None:
        super().__init__(parent)
        self.spec = TASKS[task_id]
        self.settings = settings
        self.profiles = profiles
        self.history = history or History()
        self.result: TaskResult | None = None
        self.record_id: str | None = None
        self._worker: Worker | None = None
        self._dismissed_profiles: set[str] = set()
        self._suggested: Profile | None = None
        self._pending: dict[str, Any] | None = None
        self._active_profile: str | None = None
        self._run_started = 0.0
        self._exported = False
        self._marks: dict[str, dict[int, dict[str, str]]] = {}
        self._tips: dict[str, dict[tuple[int, str], str]] = {}
        self._current_ds: Dataset | None = None
        self.inspector_open = False
        # saved/reopened mapping entries whose column is not in the newly loaded file
        # (slot -> role -> columns); they block the run until that role is chosen again
        self._stale: dict[str, dict[str, list[str]]] = {}
        self._applied: dict[str, dict[str, Any]] = {}
        self._confirmed_fp: str | None = None  # payroll column check confirmed for this fingerprint
        self._review: Any = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # progress through Import → Configure → Run → Review → Export is tracked (and tested)
        # but not drawn: the file cards, figures and the Run / Export buttons show where you are
        self.stepper = Stepper([tr(s) for s in STEPS])
        self.stepper.setVisible(False)

        # ---- page actions (shown in the page header next to the title, like the dashboard)
        self.action_bar = QWidget()
        al = QHBoxLayout(self.action_bar)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(8)
        self.profile_btn = button(tr("profile.workflows"), "ghost", "bookmark")
        self.profile_btn.setToolTip(tr("profile.workflows_tip"))
        self.profile_btn.clicked.connect(self._show_profile_menu)
        al.addWidget(self.profile_btn)
        self.config_btn = button(tr("step.options"), "ghost", "settings", tr("ws.setup"), self.toggle_config)
        self.config_btn.setCheckable(True)
        self.config_btn.setChecked(True)
        al.addWidget(self.config_btn)
        self.config_open = True
        self.cancel_btn = button(tr("common.cancel"), "ghost", None, "", self.cancel)
        self.cancel_btn.setVisible(False)
        al.addWidget(self.cancel_btn)
        self.run_btn = button(tr("task.run"), "primary", "play", tr("task.run_tip"), self.run)
        self.run_btn.setMinimumHeight(36)
        self.run_btn.setMinimumWidth(110)
        al.addWidget(self.run_btn)

        self.banner = Banner("info", "", tr("profile.apply_short"), self._apply_suggested, closable=True)
        self.banner.closed.connect(self._dismiss_suggestion)
        self.banner.setVisible(False)
        root.addWidget(self.banner)

        # ---- the source book (prototype .sourcebook): one tab per input, the chosen input's file card,
        # then its column mapping (open while setting up, folded once results are in) and the options
        self.files_row = SourceBook(self.spec.id)
        self.slots: dict[str, FileSlot] = {}
        for slot in self.spec.slots:
            fs = FileSlot(slot, settings.max_file_bytes)
            fs.changed.connect(lambda s=slot.id: self._slot_changed(s))
            fs.preview_requested.connect(self._show_dataset)
            self.files_row.add_slot(slot, fs)
            self.slots[slot.id] = fs
        self.files_row.slot_chosen.connect(self._slot_tab)

        status = QHBoxLayout()
        status.setSpacing(12)
        self.needs = label("", "caption", wrap=True)
        self.needs.setProperty("tone", "review")
        status.addWidget(self.needs, 1)
        self.hint = label("", "body", wrap=True)  # the next step, in a sentence
        self.hint.setVisible(False)
        status.addWidget(self.hint, 1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setVisible(False)
        self.progress.setMaximumWidth(280)
        status.addWidget(self.progress)
        self.stage = label("", "caption")
        status.addWidget(self.stage)

        body = QHBoxLayout()
        body.setSpacing(0)
        root.addLayout(body, 1)

        # ---- options card (columns and task options); opened and closed from the header
        self.config = QFrame()
        self.config.setObjectName("DeskSetup")
        cl = QVBoxLayout(self.config)
        cl.setContentsMargins(0, 6, 0, 0)
        cl.setSpacing(8)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        cl.addWidget(inner)

        self.review_card: MappingReviewCard | None = None
        if self.spec.id == "payroll":
            self.review_card = MappingReviewCard()
            self.review_card.setVisible(False)
            self.review_card.confirmed_changed.connect(self._review_confirmed)
            lay.addWidget(self.review_card)

        self.mappers: dict[str, RoleMapper] = {}
        self.mapping_boxes: dict[str, Expander] = {}
        with_roles = [s for s in self.spec.slots if s.roles]
        for slot in with_roles:
            mapper = RoleMapper(slot.roles)
            mapper.changed.connect(lambda s=slot.id: self._mapping_changed(s))
            title = tr("map.columns") if len(with_roles) == 1 else f"{tr('map.columns')} · {tr(slot.label)}"
            exp = Expander(title, mapper, icon_name="columns", expanded=True)
            exp.setVisible(False)
            self.mappers[slot.id] = mapper
            self.mapping_boxes[slot.id] = exp
            lay.addWidget(exp)

        self.merge_panel: MergePanel | None = None
        self.merge_box: Expander | None = None
        if self.spec.custom == "merge":
            self.merge_panel = MergePanel()
            self.merge_box = Expander(tr("merge.alignment"), self.merge_panel, icon_name="columns")
            self.merge_box.setVisible(False)
            lay.addWidget(self.merge_box)

        self.options = OptionsForm(self.spec.options, self.spec.id)
        self.options_box: Expander | None = None
        if self.spec.options:
            self.options_box = Expander(tr("step.options"), self.options, icon_name="settings", expanded=True)
            lay.addWidget(self.options_box)
        lay.addStretch(1)
        self.files_row.add_setup(self.config)
        if not (with_roles or self.spec.options or self.merge_panel):
            self.config_open = False
            self.config.setVisible(False)
            self.config_btn.setVisible(False)

        # ---- results: four figures, then one card with views, filters and the table
        centre = QWidget()
        centre.setObjectName("ProofDesk")
        centre_lay = QVBoxLayout(centre)
        centre_lay.setContentsMargins(0, 0, 0, 0)
        centre_lay.setSpacing(12)
        centre_lay.addLayout(status)
        self.result_title = label(tr(f"desk.result.{self.spec.id}"))
        self.result_title.setProperty("role", "deskh2")
        self.result_title.setFont(theme.ui_font(17, QFont.Weight.DemiBold))
        centre_lay.addWidget(self.result_title)
        self.stats_row = QWidget()
        self.stats_row.setObjectName("ResultStrip")
        sr = QHBoxLayout(self.stats_row)
        sr.setContentsMargins(0, 0, 0, 0)
        sr.setSpacing(0)
        self.stats: dict[str, ResultStat] = {}
        for key, title, icon_name, chip in (
            ("rows", tr("res.rows"), "table", ""),
            ("error", tr("th.errors"), "error", "sev:error"),
            ("review", tr("th.review"), "review", "sev:review"),
            ("warning", tr("chart.warnings"), "warning", "sev:warning"),
        ):
            card = ResultStat(title, icon_name)
            if chip:
                card.clicked.connect(lambda c=chip: self.filter_issues(c))
            else:
                card.clicked.connect(self._show_rows)
            self.stats[key] = card
            card.restyle(first=not self.stats)
            sr.addWidget(card, 1)
        t_ = theme.TOKENS[theme.current()]
        self.stats_row.setStyleSheet(
            f"QWidget#ResultStrip {{ border: none; border-top: 1px solid {t_['line']};"
            f" border-bottom: 1px solid {t_['line']}; }}"
        )
        self.stats_row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.stats_row.setVisible(False)
        from hrflow.ui.plates import ToolPlate

        self.plate = ToolPlate(self.spec.id)  # the selected record, drawn (prototype .plate)
        centre_lay.addWidget(self.plate)
        centre_lay.addWidget(self.stats_row)
        self.table_frame = DropFrame("table")
        self.table_frame.files_dropped.connect(self._drop_files)
        tl = QVBoxLayout(self.table_frame)
        tl.setContentsMargins(14, 12, 14, 8)
        tl.setSpacing(10)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.views = Segmented()
        self.views.add("data", tr("view.data"), "table")
        self.views.add("issues", tr("view.issues"), "review")
        self.views.add("results", tr("view.results"), "check")
        self.views.add("changes", tr("view.changes"), "edit")
        self.views.changed.connect(self.set_view)
        bar.addWidget(self.views)
        self.source_combo = SafeComboBox()
        self.source_combo.setVisible(False)
        self.source_combo.currentIndexChanged.connect(self._source_changed)
        bar.addWidget(self.source_combo)
        self.output_combo = SafeComboBox()
        self.output_combo.setVisible(False)
        self.output_combo.currentIndexChanged.connect(self._output_changed)
        bar.addWidget(self.output_combo)
        bar.addStretch(1)
        self.search = QLineEdit()
        self.search.setProperty("role", "search")
        self.search.setPlaceholderText(tr("view.search"))
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icons.icon("search", "text3", 16), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setMaximumWidth(220)
        self.search.setMinimumWidth(120)
        self.search.setToolTip(tr("view.search_tip"))
        self.search.setAccessibleName(tr("view.search"))
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(220)
        self._search_timer.timeout.connect(self._apply_search)
        self.search.textChanged.connect(lambda _t: self._search_timer.start())
        bar.addWidget(self.search)
        self.inspector_btn = icon_button("panel", tr("insp.toggle"), self.toggle_inspector)
        self.inspector_btn.setCheckable(True)
        bar.addWidget(self.inspector_btn)
        self.export_btn = button(tr("export.button_short"), "ghost", "export", tr("export.tip"), self.export)
        self.export_btn.setEnabled(False)
        bar.addWidget(self.export_btn)
        tl.addLayout(bar)
        # a narrow proof desk moves search, inspector and export to a second row instead of scrolling
        self._bar, self._bar_low_host = bar, QWidget()
        self._bar_low = QHBoxLayout(self._bar_low_host)
        self._bar_low.setContentsMargins(0, 0, 0, 0)
        self._bar_low.setSpacing(8)
        self._bar_low.addStretch(1)
        self._bar_low_host.hide()
        self._two_rows = False
        tl.addWidget(self._bar_low_host)

        self.status_banner = Banner(
            "success", "", tr("results.show_issues"), lambda: self.views.set_current("issues", emit=True)
        )
        self.status_banner.setVisible(False)  # shown only when a run is incomplete
        tl.addWidget(self.status_banner)
        self.metrics = label("", "caption")
        self.metrics.setVisible(False)  # summary text kept for accessibility; the stat cards show it
        self.chips = ChipBar()
        self.chips.changed.connect(self._chip_changed)
        self.chips.setVisible(False)
        tl.addWidget(self.chips)
        self.stack = QStackedWidget()
        tl.addWidget(self.stack)
        first = self.spec.slots[0]
        self.empty = EmptyState(
            "upload",
            tr("ws.empty_title"),
            tr("ws.empty_caption", file=tr(first.label)),
            tr("file.browse"),
            lambda: self.slots[first.id].choose(),
        )
        self.stack.addWidget(self.empty)
        self.data_model = FrameModel(show_row=True)
        self.data_view = DataTable(self.data_model)
        self.findings_model = FindingsModel()
        self.issues_view = DataTable(self.findings_model)
        self.output_model = FrameModel()
        self.output_view = DataTable(self.output_model)
        self.changes_model = FrameModel()
        self.changes_view = DataTable(self.changes_model)
        self.no_issues = EmptyState("success", tr("ws.no_issues"), tr("ws.no_issues_caption"), compact=True)
        for w in (self.data_view, self.issues_view, self.output_view, self.changes_view, self.no_issues):
            self.stack.addWidget(w)
        centre_lay.addWidget(self.table_frame, 1)
        self.data_view.selectionModel().currentRowChanged.connect(lambda *_: self._data_selected())
        self.data_view.horizontalHeader().sectionClicked.connect(self._column_clicked)
        self.issues_view.selectionModel().currentRowChanged.connect(lambda *_: self._finding_selected())
        self.issues_view.doubleClicked.connect(lambda _i: self._jump_from_finding())
        self.output_view.selectionModel().currentRowChanged.connect(lambda *_: self._output_selected())
        from hrflow.ui.desk import mark_chosen_rows

        accent = marks_family_tone(self.spec.id)
        for v in (self.output_view, self.issues_view):
            mark_chosen_rows(v, accent)
        self.metrics.setVisible(False)
        self.metrics.setProperty("role", "caption")
        centre_lay.addWidget(self.metrics)  # the proof note: what the run read and found
        body.addWidget(self.files_row, 27)
        body.addSpacing(28)
        # the proof desk scrolls as one column when the window is short (the prototype's page scroll):
        # the plate is never squeezed and the result table keeps room for its rows
        self.proof_scroll = QScrollArea()
        self.proof_scroll.setObjectName("ProofScroll")
        self.proof_scroll.setWidgetResizable(True)
        self.proof_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.proof_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.proof_scroll.setWidget(centre)
        self.table_frame.setMinimumHeight(320)
        body.addWidget(self.proof_scroll, 73)
        self._watch = _ResizeWatch(self.proof_scroll.viewport(), self._fit_toolbar)

        # ---- inspector
        self.inspector = Inspector()
        self.inspector.setFixedWidth(0)
        self.inspector.setVisible(False)
        self.inspector.closed.connect(lambda: self.set_inspector(False))
        self.inspector.jump_to_row.connect(self._jump_to_row)
        body.addWidget(self.inspector)

        self.view = "data"
        self._update_views()
        self._update_state()

    # ------------------------------------------------------------------ datasets
    def datasets(self, slot: str) -> list[Dataset]:
        return self.slots[slot].datasets

    def all_datasets(self) -> list[Dataset]:
        return [d for s in self.spec.slots for d in self.datasets(s.id)]

    def _refresh_sources(self) -> None:
        dss = self.all_datasets()
        self.source_combo.blockSignals(True)
        self.source_combo.clear()
        for d in dss:
            self.source_combo.addItem(icons.icon("file", "text2", 14), d.label, d.label)
        if self._current_ds is not None:
            self.source_combo.setCurrentIndex(max(self.source_combo.findData(self._current_ds.label), 0))
        self.source_combo.blockSignals(False)

    def _show_dataset(self, ds: Dataset) -> None:
        self._current_ds = ds
        self.data_model.set_frame(ds.df)
        self.data_model.set_marks(self._marks.get(ds.label, {}), self._tips.get(ds.label, {}))
        self.data_view.fit_columns()
        self._refresh_sources()
        self.set_view("data")
        self.views.set_current("data")
        if self.inspector_open:
            self.inspector.show_summary(self.all_datasets(), self.result)

    def _source_changed(self, _i: int) -> None:
        lab = self.source_combo.currentData()
        ds = next((d for d in self.all_datasets() if d.label == lab), None)
        if ds is not None and ds is not self._current_ds:
            self._show_dataset(ds)

    def _drop_files(self, paths: list[str]) -> None:
        empty_slots = [s for s in self.spec.slots if not self.datasets(s.id)] or list(self.spec.slots)
        if len(paths) > 1 and not self.spec.slots[0].multiple:
            for s, p in zip(empty_slots, paths, strict=False):
                self.slots[s.id].add_files([p])
        else:
            self.slots[empty_slots[0].id].add_files(paths)

    def _slot_changed(self, slot_id: str) -> None:
        dss = self.datasets(slot_id)
        mapper = self.mappers.get(slot_id)
        self._stale.pop(slot_id, None)  # a newly loaded file starts from fresh suggestions
        if mapper is not None:
            if dss:
                spec = next(s for s in self.spec.slots if s.id == slot_id)
                mapper.set_columns(dss[0].columns, suggest_mapping(spec, dss[0]))
            self.mapping_boxes[slot_id].setVisible(bool(dss) and self.files_row.current() == slot_id)
        if self.merge_panel is not None and self.merge_box is not None and slot_id == "files":
            self.merge_panel.set_datasets(dss)
            self.merge_box.setVisible(len(dss) >= 1)
            self.merge_box.set_expanded(len(dss) >= 2)
        if not dss and self._current_ds is not None and self._current_ds not in self.all_datasets():
            self._current_ds = None
            others = self.all_datasets()
            if others:
                self._show_dataset(others[0])
            else:
                self.data_model.set_frame(self.data_model.frame.clear())
        self._reset_result()
        self._refresh_sources()
        self._refresh_review()
        if dss and self._pending is None:
            self._check_profiles(slot_id, dss[0])
        self._update_views()
        self._update_state()
        self._maybe_run_pending()

    def _mapping_changed(self, slot_id: str) -> None:
        mapper = self.mappers[slot_id]
        box = self.mapping_boxes[slot_id]
        stale = self._stale.get(slot_id)
        if stale:
            now = mapper.mapping()
            for role in list(stale):
                if not _same(now.get(role), self._applied.get(slot_id, {}).get(role)):
                    del stale[role]  # the user chose this role again
        missing = mapper.missing_required()
        got, total = mapper.matched()
        if missing:
            box.set_summary(tr("map.missing_n", count=len(missing)), "review")
            if self.datasets(slot_id):
                box.set_expanded(True)
        else:
            box.set_summary(tr("map.matched", got=got, total=total), "success")
        self._refresh_review()
        self._update_state()

    # ------------------------------------------------------------------ payroll column check
    def _refresh_review(self) -> None:
        if self.review_card is None:
            return
        if not self.datasets("current"):
            self._review = None
            self.review_card.setVisible(False)
            return
        review = payroll_review(self.inputs())
        for slot_id, roles in self._stale.items():
            for role, cols in roles.items():
                for c in cols:
                    review.issues.insert(
                        0,
                        MappingIssue(
                            BLOCK,
                            "map.block.column_missing",
                            {
                                "column": c,
                                "role": self._role_label(slot_id, role),
                                "file": self.datasets(slot_id)[0].label if self.datasets(slot_id) else "",
                            },
                            slot_id,
                        ),
                    )
        self._review = review
        self.review_card.set_review(review, self._confirmed_fp == review.fingerprint)
        self.review_card.setVisible(True)

    def _review_confirmed(self, on: bool) -> None:
        self._confirmed_fp = self._review.fingerprint if (on and self._review is not None) else None
        if self._review is not None and self.review_card is not None:
            self.review_card.set_review(self._review, on)
        self._update_state()

    def _role_label(self, slot_id: str, role: str) -> str:
        spec = next((s for s in self.spec.slots if s.id == slot_id), None)
        r = next((r for r in spec.roles if r.id == role), None) if spec else None
        return r.label if r else role

    # ------------------------------------------------------------------ profiles (saved workflows)
    def reload_profiles(self) -> None:
        self.profile_btn.setText(
            tr("profile.workflows_n", count=len(self.profiles.profiles(self.spec.id)))
            if self.profiles.profiles(self.spec.id)
            else tr("profile.workflows")
        )

    def profile_ids(self) -> list[str]:
        return [p.id for p in self.profiles.profiles(self.spec.id)]

    def _show_profile_menu(self) -> None:
        m = QMenu(self)
        profs = self.profiles.profiles(self.spec.id)
        for p in profs:
            act = QAction(
                icons.icon("bookmark", "accent_fg" if p.id == self._active_profile else "text2", 16),
                p.name,
                m,
            )
            act.triggered.connect(lambda _c=False, pid=p.id: self._apply_profile_id(pid))
            m.addAction(act)
        if profs:
            m.addSeparator()
        save = QAction(icons.icon("plus", "text", 16), tr("profile.save"), m)
        save.triggered.connect(self.save_profile)
        m.addAction(save)
        m.exec(self.profile_btn.mapToGlobal(self.profile_btn.rect().bottomLeft()))

    def _apply_profile_id(self, pid: str) -> None:
        try:
            self.apply_profile(self.profiles.get(pid))
        except Exception as exc:
            show_error(self, exc)

    def _check_profiles(self, slot_id: str, ds: Dataset) -> None:
        matches = [
            m
            for m in self.profiles.match(self.spec.id, slot_id, ds.columns)
            if m.profile.id not in self._dismissed_profiles and m.profile.id != self._active_profile
        ]
        if not matches:
            self.banner.setVisible(False)
            return
        m = matches[0]
        self._suggested = m.profile
        text = tr("profile.suggest", name=m.profile.name, score=int(m.score * 100))
        tone = "info"
        if not m.exact:
            text += " " + tr(
                "profile.structure_changed_short",
                missing=", ".join(m.missing) or "-",
                unexpected=", ".join(m.unexpected) or "-",
            )
            tone = "review"
        self.banner.set_text(text)
        self.banner.set_tone(tone)
        self.banner.setVisible(True)
        motion.fade_in(self.banner)

    def _dismiss_suggestion(self) -> None:
        if self._suggested:
            self._dismissed_profiles.add(self._suggested.id)

    def _apply_suggested(self) -> None:
        if self._suggested:
            self.apply_profile(self._suggested)
            self.banner.setVisible(False)

    def apply_profile(self, prof: Profile, confirm: bool = True) -> bool:
        issues: list[str] = []
        for slot_id, expected in prof.expected_columns.items():
            dss = self.datasets(slot_id) if slot_id in self.slots else []
            if dss:
                have = set(dss[0].columns)
                miss = [c for c in expected if c not in have]
                extra = [c for c in dss[0].columns if c not in set(expected)]
                if miss or extra:
                    issues.append(
                        tr(
                            "profile.slot_diff",
                            file=dss[0].label,
                            missing=", ".join(miss) or "-",
                            unexpected=", ".join(extra) or "-",
                        )
                    )
        if issues and confirm:
            ans = QMessageBox.question(
                self, tr("profile.confirm_title"), tr("profile.confirm_changed") + "\n\n" + "\n".join(issues)
            )
            if ans != QMessageBox.StandardButton.Yes:
                return False
        self._confirmed_fp = prof.options.get("_mapping_confirmed") or None
        self._apply_setup(prof.mappings, prof.options)
        self._refresh_review()
        self._active_profile = prof.id
        self._dismissed_profiles.add(prof.id)
        toast(self, tr("profile.applied", name=prof.name), "success")
        return True

    def _apply_setup(
        self,
        mappings: dict[str, Any],
        options: dict[str, Any],
        merge_alignment: list | None = None,
        merge_keys: list | None = None,
    ) -> None:
        for slot_id, mapping in mappings.items():
            mapper = self.mappers.get(slot_id)
            dss = self.datasets(slot_id) if slot_id in self.slots else []
            if mapper is not None and dss:
                cols = dss[0].columns
                clean: dict[str, Any] = {}
                stale: dict[str, list[str]] = {}
                for role, v in mapping.items():
                    clean[role] = (
                        [c for c in v if c in cols] if isinstance(v, list) else (v if v in cols else None)
                    )
                    gone = [c for c in (v if isinstance(v, list) else [v]) if c and c not in cols]
                    if gone:
                        stale[role] = gone  # never drop a saved column silently
                self._stale[slot_id] = stale
                self._applied[slot_id] = clean
                mapper.set_columns(cols, clean)
                if stale:
                    self.mapping_boxes[slot_id].set_expanded(True)
        self.options.set_values(options)
        alignment_items = merge_alignment if merge_alignment is not None else options.get("merge_alignment")
        if self.merge_panel is not None and alignment_items:
            align: dict[tuple[int, str], str | None] = {}
            for item in alignment_items:
                for i, d in enumerate(self.datasets("files")):
                    if item.get("source") in d.columns:
                        align[(i, item["source"])] = item.get("target") or None
            self.merge_panel.set_datasets(self.datasets("files"), alignment=align)
            keys = merge_keys if merge_keys is not None else options.get("merge_keys") or []
            self.merge_panel.keys.set_items(self.merge_panel.keys.items(), keys)

    def _merge_extra(self) -> dict[str, Any]:
        if self.merge_panel is None:
            return {}
        return {
            "merge_alignment": [
                {"source": col, "target": t or ""} for (_i, col), t in self.merge_panel.alignment().items()
            ],
            "merge_keys": self.merge_panel.key_columns(),
        }

    def save_profile(self) -> None:
        if not any(self.datasets(s.id) for s in self.spec.slots):
            QMessageBox.information(self, tr("profile.save"), tr("profile.need_file"))
            return
        name, ok = QInputDialog.getText(self, tr("profile.save"), tr("profile.name_prompt"))
        if not ok or not name.strip():
            return
        options = {**self.options.values(), **self._merge_extra()}
        if self._confirmed_fp and self._review is not None and self._review.needs_confirmation:
            options["_mapping_confirmed"] = self._confirmed_fp
        prof = Profile(
            name=name.strip(),
            task=self.spec.id,
            expected_columns={
                s.id: self.datasets(s.id)[0].columns for s in self.spec.slots if self.datasets(s.id)
            },
            mappings={sid: m.mapping() for sid, m in self.mappers.items() if self.datasets(sid)},
            options=options,
        )
        try:
            self.profiles.save(prof)
        except Exception as exc:
            show_error(self, exc)
            return
        self._active_profile = prof.id
        self.reload_profiles()
        self.history_changed.emit()
        toast(self, tr("profile.saved_short", name=prof.name), "success")

    # ------------------------------------------------------------------ quick run / reopen
    def start_with(
        self,
        files: dict[str, list[dict[str, Any]]],
        mappings: dict[str, Any] | None = None,
        options: dict[str, Any] | None = None,
        extra: dict[str, Any] | None = None,
        profile: Profile | None = None,
    ) -> None:
        """Load files into slots, then apply the setup and run automatically."""
        for fs in self.slots.values():
            if fs.datasets:
                fs.clear()
        self._pending = {
            "slots": set(files),
            "mappings": mappings or {},
            "options": options or {},
            "extra": extra or {},
            "profile": profile,
        }
        for slot_id, refs in files.items():
            fs = self.slots[slot_id]
            if fs.spec.multiple:
                for ref in refs:
                    fs.add_files([ref["path"]], sheet=ref.get("sheet"), encoding=ref.get("encoding"))
            else:
                ref = refs[0]
                fs.add_files(
                    [ref["path"]],
                    sheet=ref.get("sheet"),
                    encoding=ref.get("encoding"),
                    header_row=ref.get("header_row"),
                )

    def _maybe_run_pending(self) -> None:
        p = self._pending
        if not p or any(fs.busy() for fs in self.slots.values()):
            return
        if not all(self.datasets(s) for s in p["slots"]):
            return
        self._pending = None
        if p["profile"] is not None:
            self.apply_profile(p["profile"], confirm=True)
        else:
            extra = p["extra"]
            self._confirmed_fp = extra.get("mapping_confirmed") or None
            self._apply_setup(
                p["mappings"], p["options"], extra.get("merge_alignment"), extra.get("merge_keys")
            )
            self._refresh_review()
        self.banner.setVisible(False)
        self.run()

    def open_record(self, rec: RunRecord) -> bool:
        missing = rec.missing_files()
        if missing:
            QMessageBox.warning(self, tr("dash.reopen"), tr("dash.files_missing", files=", ".join(missing)))
            return False
        files: dict[str, list[dict[str, Any]]] = {}
        for ref in rec.inputs:
            files.setdefault(ref.slot, []).append(
                {"path": ref.path, "sheet": ref.sheet, "encoding": ref.encoding, "header_row": ref.header_row}
            )
        self.start_with(files, rec.mapping, rec.options, rec.extra)
        return True

    # ------------------------------------------------------------------ run
    def inputs(self) -> TaskInputs:
        t = TaskInputs()
        for s in self.spec.slots:
            t.datasets[s.id] = list(self.datasets(s.id))
            if s.id in self.mappers and t.datasets[s.id]:
                t.mapping[s.id] = self.mappers[s.id].mapping()
        t.options = self.options.values()
        if self.merge_panel is not None:
            t.extra["alignment"] = self.merge_panel.alignment()
            t.extra["key_columns"] = self.merge_panel.key_columns()
        if self._confirmed_fp:
            t.extra["mapping_confirmed"] = self._confirmed_fp
        return t

    def missing_inputs(self) -> list[str]:
        missing = [tr(s.label) for s in self.spec.slots if s.required and not self.datasets(s.id)]
        if self.spec.custom == "merge" and len(self.datasets("files")) < 2:
            missing.append(tr("merge.need_two"))
        for sid, mapper in self.mappers.items():
            if self.datasets(sid):
                missing += mapper.missing_required()
        for sid, roles in self._stale.items():
            if self.datasets(sid):
                for role, cols in roles.items():
                    missing += [tr("map.stale", column=c, role=tr(self._role_label(sid, role))) for c in cols]
        if self._review is not None and not missing:
            if self._review.blocked:
                missing.append(tr("map.needs_fix"))
            elif not self._review.confirmed_by(self._confirmed_fp):
                missing.append(tr("map.needs_confirm"))
        return missing

    def run(self) -> None:
        if self._worker is not None or any(fs.busy() for fs in self.slots.values()):
            return
        missing = self.missing_inputs()
        if missing:
            self.needs.setText(tr("task.needs", items=", ".join(missing)))
            self.needs.setVisible(True)
            motion.fade_in(self.needs)
            if not self.config_open:
                self.set_config(True)  # the column check / mapping that needs attention is there
            return
        self.run_btn.setEnabled(False)
        self.cancel_btn.setVisible(True)
        set_props(self.progress, state="")
        self.progress.setValue(0)
        self.progress.setVisible(True)
        self.stage.setText(tr("task.running"))
        self.export_btn.setEnabled(False)
        self._run_started = time.perf_counter()
        w = Worker(lambda progress, t: run_task(self.spec.id, t, progress), self.inputs())
        w.signals.progress.connect(self._on_progress)
        w.signals.done.connect(self._on_done)
        w.signals.failed.connect(self._on_failed)
        w.signals.cancelled.connect(self._on_cancelled)
        self._worker = start(w)
        self._update_state()

    def cancel(self) -> None:
        if self._worker:
            self._worker.cancel()
            self.stage.setText(tr("task.cancelling"))

    def _on_progress(self, f: float, stage: str) -> None:
        motion.progress_to(self.progress, int(f * 100))
        if stage:
            self.stage.setText(tr(stage))

    def _finish(self) -> None:
        self._worker = None
        self.cancel_btn.setVisible(False)
        self._update_state()

    def _on_done(self, result: TaskResult) -> None:
        self._worker = None
        self.cancel_btn.setVisible(False)
        set_props(self.progress, state="done")
        motion.progress_to(self.progress, 100, motion.NORMAL)
        QTimer.singleShot(900, self.progress, lambda: self.progress.setVisible(self._worker is not None))
        secs = time.perf_counter() - self._run_started
        self.stage.setText(tr("task.finished_in", secs=f"{secs:.1f}"))
        self.result = result
        self._exported = False
        self._build_marks(result)
        self._show_result(result)
        self._remember(result)
        self.export_btn.setEnabled(True)
        set_variant(self.run_btn, "ghost")
        set_variant(self.export_btn, "primary")
        if result.count(Severity.INFO) and len(result.findings) > result.count(Severity.INFO):
            self.findings_model.set_filter("attention")
            self._set_chips()
        self._update_state()
        tone = "success" if not (result.count(Severity.ERROR) or result.count(Severity.REVIEW)) else "review"
        toast(self, tr("task.done_toast", task=tr(self.spec.title), secs=f"{secs:.1f}"), tone)

    def _on_failed(self, exc: BaseException) -> None:
        self.progress.setVisible(False)
        self.stage.setText(tr("task.failed"))
        self._finish()
        show_error(self, exc)

    def _on_cancelled(self) -> None:
        self.progress.setVisible(False)
        self.stage.setText(tr("task.cancelled"))
        self._finish()

    def _remember(self, result: TaskResult) -> None:
        if not self.settings.keep_history:
            return
        refs: list[InputRef] = []
        for s in self.spec.slots:
            for ds in self.datasets(s.id):
                refs.append(
                    InputRef(
                        s.id,
                        ds.source.path,
                        ds.source.sheet if ds.source.file_type != "csv" else None,
                        ds.source.encoding if ds.source.file_type == "csv" else None,
                        None,
                        ds.label,
                    )
                )
        mapping = {sid: m.mapping() for sid, m in self.mappers.items() if self.datasets(sid)}
        extra = self._merge_extra()
        if self._confirmed_fp:
            extra["mapping_confirmed"] = self._confirmed_fp
        try:
            rec = self.history.add(
                record_from_result(
                    self.spec.id,
                    result,
                    refs,
                    mapping,
                    self.options.values(),
                    extra,
                    self._active_profile,
                )
            )
            self.record_id = rec.id
        except OSError:
            log.warning("history not saved")
            self.record_id = None
        self.history_changed.emit()

    # ------------------------------------------------------------------ results
    def _reset_result(self) -> None:
        self.plate.show_finding(None)
        self.result = None
        self.record_id = None
        self._marks, self._tips = {}, {}
        self.export_btn.setEnabled(False)
        self.status_banner.setVisible(False)
        self.metrics.setVisible(False)
        self.stats_row.setVisible(False)
        self.chips.setVisible(False)
        self.findings_model.set_findings([])
        self.output_model.set_frame(self.output_model.frame.clear())
        self.output_combo.clear()
        self.data_model.set_marks({})
        self.progress.setVisible(False)
        self.stage.setText("")

    def _build_marks(self, result: TaskResult) -> None:
        rank = {Severity.ERROR: 0, Severity.REVIEW: 1, Severity.WARNING: 2, Severity.INFO: 3}
        marks: dict[str, dict[int, dict[str, str]]] = {}
        tips: dict[str, dict[tuple[int, str], str]] = {}
        for f in result.findings:
            if f.row is None or f.severity == Severity.INFO:
                continue
            col = f.column or "*"
            cell = marks.setdefault(f.source, {}).setdefault(f.row, {})
            old = cell.get(col)
            if old is None or rank[f.severity] < rank[Severity(old)]:
                cell[col] = f.severity.value
            key = (f.row, col)
            t = tips.setdefault(f.source, {})
            t[key] = (t[key] + "\n" if key in t else "") + f.message()
        self._marks, self._tips = marks, tips

    def _show_result(self, result: TaskResult) -> None:
        # the plate draws the tool's first record until the reviewer picks another one
        self.plate.result = result
        from hrflow.ui.plates import draw, from_finding

        # the plate draws the first finding that has a shape of its own (a status or file-level finding
        # is told in words); the Issues list keeps its own order
        first = next(
            (f for f in result.findings[:200] if draw(from_finding(self.spec.id, f, result) or _NO_RECORD)),
            result.findings[0] if result.findings else None,
        )
        self.plate.show_finding(first, result)
        errors, reviews = result.count(Severity.ERROR), result.count(Severity.REVIEW)
        if not result.complete:
            self.status_banner.set_tone("error")
            self.status_banner.set_text(tr("results.incomplete"))
        elif errors or reviews:
            self.status_banner.set_tone("review" if not errors else "error")
            key = (
                "results.with_unresolved"
                if errors and reviews
                else "results.errors_only"
                if errors
                else "results.reviews_only"
            )
            self.status_banner.set_text(tr(key, errors=errors, reviews=reviews))
        else:
            self.status_banner.set_tone("success")
            self.status_banner.set_text(tr("results.clean"))
        if self.status_banner.action:
            self.status_banner.action.setVisible(bool(errors or reviews))
        self.status_banner.setVisible(not result.complete)
        st = result.stats
        parts = [
            tr("metric.input", n=f"{st.get('input_records', 0):,}"),
            tr("metric.output", n=f"{st.get('output_records', 0):,}"),
        ]
        if st.get("proposed_changes"):
            parts.append(tr("metric.changes", n=f"{st['proposed_changes']:,}"))
        parts += [f"{tr('sev.' + s.value)} {result.count(s):,}" for s in SEV_KEYS if result.count(s)]
        self.metrics.setText("  ·  ".join(parts))
        self.metrics.setAccessibleName(self.metrics.text())
        out_n = f"{st.get('output_records', 0):,}"
        rows_scope = (
            tr("res.rows_changes", n=out_n, c=f"{st['proposed_changes']:,}")
            if st.get("proposed_changes")
            else tr("res.rows_scope", n=out_n)
        )
        self.stats["rows"].set(st.get("input_records", 0), rows_scope, None)
        for key, sev, scope in (
            ("error", Severity.ERROR, "res.errors_scope"),
            ("review", Severity.REVIEW, "res.review_scope"),
            ("warning", Severity.WARNING, "res.warn_scope"),
        ):
            n = result.count(sev)
            self.stats[key].set(n, tr(scope) if n else tr("res.none"), key if n else None)
        self.stats_row.setVisible(True)
        motion.enter(list(self.stats.values()))
        if self.config_open:
            self.set_config(False)

        self.findings_model.set_findings(result.findings)
        self.output_combo.blockSignals(True)
        self.output_combo.clear()
        for o in result.outputs:
            self.output_combo.addItem(f"{table_title(o.key)}  ({o.df.height:,})", o.key)
        primary = result.primary_output()
        if primary is not None:
            self.output_combo.setCurrentIndex(max(self.output_combo.findData(primary.key), 0))
        self.output_combo.blockSignals(False)
        self._output_changed(self.output_combo.currentIndex())
        if result.changes:
            self.changes_model.set_frame(changes_frame(result, _lang()))
            self.changes_view.fit_columns()
        if self._current_ds is not None:
            self.data_model.set_marks(
                self._marks.get(self._current_ds.label, {}), self._tips.get(self._current_ds.label, {})
            )
        self.views.buttons["issues"].setProperty(
            "full_text", f"{tr('view.issues')}  {len(result.findings):,}"
        )
        if not getattr(self, "_compact", False):
            self.views.buttons["issues"].setText(f"{tr('view.issues')}  {len(result.findings):,}")
        self._fit_toolbar()
        self._update_views()
        target = "issues" if (errors or reviews or not result.outputs) and result.findings else "results"
        from hrflow.ui.plates import PROOF

        proof = PROOF.get(self.spec.id)
        proof_df = result.output(proof) if proof else None
        # errors and items to review still come first (trust fixes); otherwise the desk opens on its
        # own result table (prototype .proofdesk table), first record drawn
        if target == "results" and proof_df is not None and proof_df.height:
            self.output_combo.setCurrentIndex(max(self.output_combo.findData(proof), 0))
        elif target == "results" and PROOF.get(self.spec.id, "") is None and result.findings:
            target = "issues"
        self.views.set_current(target)
        self.set_view(target)
        if target == "results" and self.output_model.rowCount():
            self.output_view.selectRow(0)  # the plate draws it; Issues keep the first finding drawn
        if self.inspector_open:
            self.inspector.show_summary(self.all_datasets(), result)

    def _show_rows(self) -> None:
        target = "results" if self.result is not None and self.result.outputs else "data"
        self.views.set_current(target)
        self.set_view(target)

    def _output_changed(self, _i: int) -> None:
        if self.result is None:
            return
        key = self.output_combo.currentData()
        out = next((o for o in self.result.outputs if o.key == key), None)
        if out is not None:
            self.output_model.set_frame(out.df, localize=not out.user_data)
            self.output_view.fit_columns()
            self._apply_search()

    # ------------------------------------------------------------------ views, chips, search
    def _update_views(self) -> None:
        has_data = bool(self.all_datasets())
        has_result = self.result is not None
        self.views.buttons["issues"].setVisible(has_result)
        self.views.buttons["results"].setVisible(has_result and bool(self.result and self.result.outputs))
        self.views.buttons["changes"].setVisible(has_result and bool(self.result and self.result.changes))
        if not has_result:
            self.views.buttons["issues"].setProperty("full_text", tr("view.issues"))
            self.views.buttons["issues"].setText(
                "" if getattr(self, "_compact", False) else tr("view.issues")
            )
        self.views.setVisible(has_data)
        self.search.setVisible(has_data)
        self.inspector_btn.setVisible(has_data)
        self.source_combo.setVisible(has_data and len(self.all_datasets()) > 1 and self.view == "data")
        if not has_data:
            self.stack.setCurrentWidget(self.empty)
        elif not has_result and self.view != "data":
            self.set_view("data")

    def set_view(self, view: str) -> None:
        self.view = view
        if not self.all_datasets():
            self.stack.setCurrentWidget(self.empty)
            return
        self.output_combo.setVisible(view == "results")
        self.source_combo.setVisible(view == "data" and len(self.all_datasets()) > 1)
        self._fit_toolbar()
        if view == "issues":
            if self.result is not None and not self.result.findings:
                self.stack.setCurrentWidget(self.no_issues)
            else:
                self.stack.setCurrentWidget(self.issues_view)
                self.issues_view.fit_columns(max_w=260)
                # at least 150 px, more when the severity and its icon need it ("Needs revi...")
                self.issues_view.setColumnWidth(0, max(150, self.issues_view.columnWidth(0)))
        elif view == "results":
            self.stack.setCurrentWidget(self.output_view)
        elif view == "changes":
            self.stack.setCurrentWidget(self.changes_view)
        else:
            self.stack.setCurrentWidget(self.data_view)
        self._set_chips()
        self._apply_search()
        current = self.stack.currentWidget()
        if current is not None:
            motion.fade_in(current, motion.FAST)

    def _set_chips(self) -> None:
        r = self.result
        if r is None or self.view not in ("issues", "data"):
            self.chips.setVisible(False)
            return
        if self.view == "issues":
            chips: list[tuple[str, str, int, str | None]] = []
            info_n = r.count(Severity.INFO)
            attention = len(r.findings) - info_n
            if info_n and attention:
                # what needs a look first; alerts "for information" stay one click away (UX-40)
                chips.append(("attention", tr("chip.attention"), attention, "review"))
            chips.append(("all", tr("chip.all"), len(r.findings), None))
            chips += [
                (f"sev:{s.value}", tr("sev." + s.value), r.count(s), s.value) for s in SEV_KEYS if r.count(s)
            ]
            counts: dict[str, int] = {}
            for f in r.findings:
                if f.severity in (Severity.ERROR, Severity.REVIEW):
                    counts[f.code] = counts.get(f.code, 0) + 1
            for code, n in sorted(counts.items(), key=lambda x: -x[1])[:4]:
                chips.append((f"code:{code}", tr("code." + code), n, None))
            self.chips.set_chips(chips, self.findings_model._key)
        else:
            n = self.data_model.issue_row_count()
            if not n:
                self.chips.setVisible(False)
                return
            self.chips.set_chips(
                [
                    ("rows:all", tr("chip.all_rows"), self.data_model.total_rows(), None),
                    ("rows:issues", tr("chip.issue_rows"), n, "review"),
                ],
                "rows:issues" if self.data_model._issue_rows is not None else "rows:all",
            )
        self.chips.setVisible(True)

    def _chip_changed(self, key: str) -> None:
        if key.startswith("rows:"):
            self.data_model.set_issue_filter(key == "rows:issues")
        else:
            self.findings_model.set_filter(key)

    def filter_issues(self, key: str) -> None:
        """Public entry for one-click filters (used by the dashboard and tests)."""
        self.views.set_current("issues")
        self.set_view("issues")
        self.chips.select(key)

    def _apply_search(self) -> None:
        text = self.search.text()
        if self.view == "issues":
            self.findings_model.set_filter(self.findings_model._key, text)
        elif self.view == "results":
            self.output_model.set_search(text)
        elif self.view == "changes":
            self.changes_model.set_search(text)
        else:
            self.data_model.set_search(text)

    # ------------------------------------------------------------------ inspector
    def toggle_inspector(self) -> None:
        self.set_inspector(not self.inspector_open)

    def set_inspector(self, on: bool) -> None:
        if on == self.inspector_open:
            return
        self.inspector_open = on
        self.inspector_btn.setChecked(on)
        self._fit_toolbar()
        if on:
            if self.inspector.mode in ("empty", "summary"):
                self.inspector.show_summary(self.all_datasets(), self.result)
            self.inspector.setVisible(True)
            # Give the table room: hide the setup rail when the window is not wide enough.
            if self.config_open and self.width() < CONFIG_WIDTH + INSPECTOR_WIDTH + 760:
                self.set_config(False)
            motion.animate_width(self.inspector, INSPECTOR_WIDTH, motion.SLOW)
        else:
            motion.animate_width(
                self.inspector, 0, motion.SLOW, lambda: self.inspector.setVisible(self.inspector_open)
            )

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._fit_toolbar()

    def _fit_toolbar(self) -> None:
        book = self.files_row.width() + 28 if hasattr(self, "files_row") and self.files_row.isVisible() else 0
        insp = INSPECTOR_WIDTH if getattr(self, "inspector_open", False) else 0
        centre = self.width() - book - insp
        needed = 980 if self.output_combo.isVisible() or self.source_combo.isVisible() else 780
        compact = centre < needed
        if compact != getattr(self, "_compact", None):
            self._compact = compact
            self.views.set_compact(compact)
        if hasattr(self, "proof_scroll") and self.proof_scroll.viewport().width() > 0:
            centre = self.proof_scroll.viewport().width() - 28  # the table frame's own margins
        parts = (
            self.views,
            self.source_combo,
            self.output_combo,
            self.search,
            self.inspector_btn,
            self.export_btn,
        )
        need = sum(w.sizeHint().width() for w in parts if not w.isHidden()) + 8 * len(parts) + 24
        two = centre < need  # one row when everything fits whole, else search, inspector, export below
        if hasattr(self, "_bar_low") and two != self._two_rows:
            self._two_rows = two
            for w in (self.search, self.inspector_btn, self.export_btn):
                (self._bar if not two else self._bar_low).addWidget(w)
            self._bar_low_host.setVisible(two)

    def toggle_config(self) -> None:
        self.set_config(not self.config_open)

    def set_config(self, on: bool) -> None:
        """Unfold or fold the column mapping and options (handoff: open while setting up, folded once
        results are available; the disclosure stays keyboard operable)."""
        if on == self.config_open:
            return
        self.config_open = on
        self.config_btn.setChecked(on)
        self._fit_toolbar()
        for exp in [*self.mapping_boxes.values(), self.merge_box, self.options_box]:
            if exp is not None:
                exp.set_expanded(on)

    def _slot_tab(self, slot_id: str) -> None:
        """A file tab was chosen: its column mapping shows under it."""
        for sid, exp in self.mapping_boxes.items():
            exp.setVisible(sid == slot_id and bool(self.datasets(sid)))
        if self.merge_box is not None:
            self.merge_box.setVisible(bool(self.all_datasets()))

    def _output_selected(self) -> None:
        """A row of the result table: the plate draws it (prototype selectDeskRow)."""
        if self.result is None:
            return
        idx = self.output_view.currentIndex()
        key = self.output_combo.currentData()
        if not idx.isValid() or not key:
            return
        from hrflow.ui.models import ROW_HEADER

        row = {k: v for k, v in self.output_model.row_dict(idx.row()).items() if k != ROW_HEADER}
        self.plate.show_row(key, row, self.result)

    def _dataset_by_label(self, lab: str) -> Dataset | None:
        return next((d for d in self.all_datasets() if d.label == lab), None)

    def _finding_selected(self) -> None:
        idx = self.issues_view.currentIndex()
        if not idx.isValid():
            return
        f = self.findings_model.finding(idx.row())
        self.plate.show_finding(f)
        rec = Inspector.record(self._dataset_by_label(f.source), f.row)
        related = [
            o
            for o in (self.result.findings if self.result else [])
            if o.row == f.row and o.source == f.source and f.row is not None
        ]
        self.inspector.show_finding(f, rec, related)
        self.set_inspector(True)

    def _data_selected(self) -> None:
        idx = self.data_view.currentIndex()
        if not idx.isValid():
            return
        rec = self.data_model.row_dict(idx.row())
        src = self.data_model.source_row(idx.row())
        fs: list[Finding] = []
        if self.result is not None and self._current_ds is not None:
            fs = [f for f in self.result.findings if f.row == src and f.source == self._current_ds.label]
        self.inspector.show_row(rec, src, fs)
        if self.inspector_open or fs:
            self.set_inspector(True)

    def _column_clicked(self, section: int) -> None:
        if self._current_ds is None:
            return
        from hrflow.validation import inference as I

        name = self.data_model.column_name(section)
        if name == ROW_HEADER:
            return
        s = self._current_ds.df[name]
        ct = I.infer_column(s)
        missing = int((s.is_null() | (s.str.strip_chars() == "")).sum())
        examples = ", ".join(str(v) for v in s.drop_nulls().unique(maintain_order=True).head(4).to_list())
        info = [
            (tr("insp.type"), tr("dtype." + ct.type)),
            (tr("insp.filled"), f"{ct.non_empty:,}"),
            (tr("insp.missing"), f"{missing:,}"),
            (tr("insp.unique"), f"{s.drop_nulls().n_unique():,}"),
            (tr("insp.examples"), examples),
        ]
        if ct.leading_zeros:
            info.append((tr("insp.leading_zeros"), tr("common.yes")))
        self.inspector.show_column(name, info)
        self.set_inspector(True)

    def _jump_from_finding(self) -> None:
        idx = self.issues_view.currentIndex()
        if idx.isValid():
            f = self.findings_model.finding(idx.row())
            if f.row is not None:
                self._jump_to_row(f.row, f.source)

    def _jump_to_row(self, row: int, source: str | None = None) -> None:
        if source is None:
            idx = self.issues_view.currentIndex()
            source = self.findings_model.finding(idx.row()).source if idx.isValid() else None
        ds = self._dataset_by_label(source) if source else self._current_ds
        if ds is None:
            return
        if ds is not self._current_ds:
            self._show_dataset(ds)
        self.views.set_current("data")
        self.set_view("data")
        r = self.data_model.view_row_of_source(row)
        if r is None:
            self.data_model.set_issue_filter(False)
            self.data_model.set_search("")
            self.search.clear()
            r = self.data_model.view_row_of_source(row)
        if r is not None:
            self.data_view.selectRow(r)
            self.data_view.scrollTo(self.data_model.index(r, 0))

    # ------------------------------------------------------------------ state & export
    def _update_state(self) -> None:
        required_loaded = all(self.datasets(s.id) for s in self.spec.slots if s.required)
        missing = self.missing_inputs()
        running = self._worker is not None
        self.run_btn.setEnabled(not running and not any(fs.busy() for fs in self.slots.values()))
        self.needs.setVisible(bool(missing) and required_loaded)
        if missing and required_loaded:
            self.needs.setText(tr("task.needs", items=", ".join(missing)))
        hint = ""
        if required_loaded and not missing and not running:
            if self.result is None:
                hint = tr("task.hint.run", run=tr("task.run"))
            elif not self._exported:
                hint = tr("task.hint.export", export=tr("export.button_short"))
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))
        done = -1
        if required_loaded:
            done = 0
            if not missing:
                done = 1
                if self.result is not None:
                    done = 3 if self._exported else 2
                    if self._exported:
                        done = 4
        active = min(done + 1, len(STEPS) - 1)
        if running:
            active = 2
        self.stepper.set_state(done, active)

    def export(self) -> None:
        if self.result is None:
            return
        protected = [d.source.path for d in self.all_datasets()]
        run_export(self, self.result, self.settings, protected, self._exported_to)

    def _exported_to(self, path: str) -> None:
        self._exported = True
        if self.record_id:
            with contextlib.suppress(OSError):
                self.history.mark_exported(self.record_id, path)
            self.history_changed.emit()
        self._update_state()

    def open_primary(self) -> None:
        empty = next((s for s in self.spec.slots if not self.datasets(s.id)), self.spec.slots[0])
        self.slots[empty.id].choose()

    def focus_search(self) -> None:
        if self.search.isVisible():
            self.search.setFocus()
            self.search.selectAll()


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, list) or isinstance(b, list):
        return set(a or []) == set(b or [])
    return (a or None) == (b or None)


def _lang() -> str:
    from hrflow.i18n import language

    return language()


class GroupPage(QWidget):
    """A tool desk (prototype ``instrumentDesk``): return link, the tool's emblem and description, the
    run bar, and the tool's workspace with its plate, figures and results."""

    panel_created = Signal(object)
    back_requested = Signal()

    def __init__(
        self,
        key: str,
        title_key: str,
        icon_name: str,
        task_ids: tuple[str, ...],
        settings: Settings,
        profiles: ProfileStore,
        history: History,
    ) -> None:
        super().__init__()
        self.key = key
        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 22, 48, 18)
        lay.setSpacing(0)
        self._outer = lay
        from hrflow.ui.tools_page import EmblemView

        # .returnlink, then .deskheader: the tool's emblem, family, name and what it does
        self.back_btn = QPushButton(("› " if is_rtl() else "‹ ") + tr("tools.directory"))
        self.back_btn.setProperty("variant", "quiet")
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.clicked.connect(self.back_requested.emit)
        lay.addWidget(self.back_btn, 0, Qt.AlignmentFlag.AlignLeading)
        lay.addSpacing(6)
        self.desk = QFrame()
        self.desk.setObjectName("DeskHeader")
        dl = QHBoxLayout(self.desk)
        dl.setContentsMargins(0, 12, 0, 22)
        dl.setSpacing(22)
        self.emblem = EmblemView(task_ids[0], 66)
        dl.addWidget(self.emblem, 0, Qt.AlignmentFlag.AlignVCenter)
        dcol = QVBoxLayout()
        dcol.setSpacing(2)
        self.family = label("", "small")
        dcol.addWidget(self.family)
        self.title = label(tr(TASKS[task_ids[0]].title), "h1")
        dcol.addWidget(self.title)
        self.subtitle = label("", "muted", wrap=True)
        self.subtitle.setMaximumWidth(860)
        dcol.addWidget(self.subtitle)
        dl.addLayout(dcol, 1)
        dl.addStretch(1)  # the description keeps its reading width; the rest stays empty
        lay.addWidget(self.desk)
        head = QHBoxLayout()
        head.setContentsMargins(0, 14, 0, 14)
        head.setSpacing(16)
        bar_col = QVBoxLayout()
        bar_col.setSpacing(0)
        bar_title = label(tr("desk.your_files"))
        bar_title.setFont(theme.ui_font(16, QFont.Weight.DemiBold))
        bar_col.addWidget(bar_title)
        bar_col.addWidget(label(tr("desk.local_note"), "caption"))
        head.addLayout(bar_col, 1)
        self.icon_name = icon_name
        self.action_stack = QStackedWidget()
        self.action_stack.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
        self.tabs = Segmented()
        for tid in task_ids:
            self.tabs.add(tid, tr(TASKS[tid].title), TASK_ICONS[tid])
        self.tabs.setVisible(len(task_ids) > 1)
        self.tabs.changed.connect(self.show_task)
        head.addWidget(self.tabs, 0, Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(self.action_stack, 0, Qt.AlignmentFlag.AlignVCenter)
        self.samplebar = QFrame()
        self.samplebar.setObjectName("SampleBar")
        self.samplebar.setLayout(head)
        lay.addWidget(self.samplebar)
        lay.addSpacing(14)
        self.tabs.setVisible(False)  # each tool is opened from the Tools directory
        self.stack = QStackedWidget()
        self.panels: list[TaskPanel] = []
        self.task_ids = task_ids
        self.active_task = task_ids[0]
        self._args = (settings, profiles, history)
        lay.addWidget(self.stack, 1)
        self._dress(task_ids[0])

    def panel(self, task_id: str) -> TaskPanel:
        """Workspaces are built on first use, which keeps start-up fast on modest PCs."""
        p = next((p for p in self.panels if p.spec.id == task_id), None)
        if p is None:
            settings, profiles, history = self._args
            p = TaskPanel(task_id, settings, profiles, history=history)
            self.panels.append(p)
            self.stack.addWidget(p)
            self.action_stack.addWidget(p.action_bar)
            self.panel_created.emit(p)
        return p

    def _dress(self, task_id: str) -> None:
        """The desk wears its tool: emblem, family colour, name and description."""
        from hrflow.ui import marks

        fam, tone = marks.family_of(task_id)
        spec = TASKS[task_id]
        self.emblem.task_id = task_id
        self.emblem.update()
        self.family.setText(tr(fam))
        self.title.setText(tr(spec.title))
        self.subtitle.setText(tr(spec.description))
        t = theme.TOKENS[theme.current()]
        self.desk.setStyleSheet(f"QFrame#DeskHeader {{ border: none; border-bottom: 2px solid {t[tone]}; }}")
        self.samplebar.setStyleSheet(
            f"QFrame#SampleBar {{ border: none; border-bottom: 1px solid {t['line']}; }}"
        )
        self.emblem.seat()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        from hrflow.ui.page import page_margins

        m = page_margins(self.width())
        self._outer.setContentsMargins(m, 22, m, 18)

    def show_task(self, task_id: str) -> None:
        p = self.panel(task_id)
        self.active_task = task_id
        self.tabs.set_current(task_id)
        self._dress(task_id)
        self.action_stack.setCurrentWidget(p.action_bar)
        if self.stack.currentWidget() is not p:
            self.stack.setCurrentWidget(p)
            motion.fade_in(p, motion.NORMAL)

    def current(self) -> TaskPanel:
        return self.panel(self.active_task)


__all__ = ["TASK_ICONS", "GroupPage", "Path", "TaskPanel"]
