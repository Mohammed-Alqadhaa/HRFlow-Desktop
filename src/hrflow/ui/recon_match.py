"""Matching stage: how records are linked, the run, and what was found in which source."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hrflow.i18n import tr
from hrflow.reconcile.engine import Entity, ReconResult
from hrflow.reconcile.schema import ID_TYPES
from hrflow.ui import motion, theme
from hrflow.ui.components import Card, Expander, MetricTile, Segmented, button, label, set_variant, toast
from hrflow.ui.guards import RingCheckBox
from hrflow.ui.ops_common import clear_layout, error_text
from hrflow.ui.recon_common import ReconController
from hrflow.ui.tables import DataTable

TOGGLES = ("status_aware", "snapshot_aware", "name_check", "contract_checks")
WAGE_RULE = {"left": "registered_wage", "right": ["basic", "housing"]}
TILES = (
    ("entities", "employees", "accent"),
    ("in_all", "success", "success"),
    ("in_some", "review", "amber"),
    ("single_source", "warning", "amber"),
    ("identity_conflicts", "error", "error"),
    ("duplicate_groups", "table", "info"),
    ("no_identifier", "info", "info"),
)


class MatrixModel(QAbstractTableModel):
    """Employee x source: the row number where the employee was found, or a dash."""

    def __init__(self) -> None:
        super().__init__()
        self.roles: list[str] = []
        self.full: list[str] = []
        self.names: list[str] = []
        self.all: list[Entity] = []
        self.rows: list[Entity] = []

    def set_result(self, result: ReconResult | None, names: dict[str, str]) -> None:
        self.beginResetModel()
        self.roles = list(result.roles) if result else []
        self.full = list(result.full_roles) if result else []
        self.names = [names.get(r, r) for r in self.roles]
        self.all = list(result.entities) if result else []
        self.rows = self.all
        self.endResetModel()

    def apply(self, mode: str, text: str) -> None:
        t = text.strip().casefold()
        self.beginResetModel()
        self.rows = [
            e
            for e in self.all
            if (
                mode == "all"
                or (mode == "gaps" and not e.held and any(r not in e.rows for r in self.full))
                or (mode == "held" and e.held)
            )
            and (not t or t in e.key.casefold())
        ]
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.roles) + 2

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation != Qt.Orientation.Horizontal or role != Qt.ItemDataRole.DisplayRole:
            return None
        if section == 0:
            return tr("rec.col.employee")
        if section == len(self.roles) + 1:
            return tr("rec.col.link")
        return self.names[section - 1]

    def data(
        self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if not index.isValid():
            return None
        e = self.rows[index.row()]
        c = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            if c == 0:
                return e.key
            if c == len(self.roles) + 1:
                return tr(f"rec.link.{e.state}")
            rr = e.rows.get(self.roles[c - 1])
            if not rr:
                return "—"
            return tr("recon.match.row", row=", ".join(str(x) for x in rr))
        if role == Qt.ItemDataRole.ForegroundRole and 0 < c <= len(self.roles):
            rr = e.rows.get(self.roles[c - 1])
            return QColor(theme.color("text3" if not rr else ("review" if len(rr) > 1 else "text")))
        if role == Qt.ItemDataRole.ForegroundRole and c == len(self.roles) + 1 and e.state != "matched":
            return QColor(theme.color("error" if e.held else "review"))
        return None


class MatchingStage(QScrollArea):
    open_stage = Signal(str)

    def __init__(self, ctl: ReconController) -> None:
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

        # .matchsheet: the sources in hand, the woven bridge, and the matching state (prototype newCompare)
        self.sheet = QFrame()
        self.sheet.setProperty("surface", "wash")
        sl = QHBoxLayout(self.sheet)
        sl.setContentsMargins(16, 6, 20, 6)
        sl.setSpacing(0)
        self.manifest = QVBoxLayout()
        self.manifest.setSpacing(0)
        sl.addLayout(self.manifest, 125)
        from hrflow.ui import looms
        from hrflow.ui.weave import Weave

        self.bridge = Weave((100, 50), height=80)
        fibers, _m, _p = looms.source_ribbon()
        self.bridge.set_content(fibers, [])
        self.bridge.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        sl.addWidget(self.bridge, 30)
        state = QVBoxLayout()
        state.setSpacing(4)
        state.setContentsMargins(20, 14, 0, 14)
        state.addWidget(label(tr("match.key_title"), "small"))
        self.state_title = label("")
        self.state_title.setFont(theme.ui_font(26, QFont.Weight.DemiBold))
        state.addWidget(self.state_title)
        self.state_text = label("", "muted", wrap=True)
        state.addWidget(self.state_text)
        sl.addLayout(state, 100)
        lay.addWidget(self.sheet)

        self.rules = Card(padding=18, spacing=10)
        self.rules.lay.addWidget(label(tr("recon.match.rules_title"), "subtitle"))
        # the one choice most people need, first; the technical options are folded (review finding UX-18)
        self.wage_rule = RingCheckBox(tr("recon.opt.wage_rule_recommended"))
        self.wage_rule.setToolTip(tr("recon.opt.wage_rule_tip"))
        self.rules.lay.addWidget(self.wage_rule)
        adv = QWidget()
        al = QVBoxLayout(adv)
        al.setContentsMargins(0, 4, 0, 0)
        al.setSpacing(8)
        al.addWidget(label(tr("recon.match.rules_note"), "caption", wrap=True))
        keys = QHBoxLayout()
        keys.setSpacing(14)
        keys.addWidget(label(tr("recon.match.link_by"), "muted"))
        self.keys: dict[str, QCheckBox] = {}
        for t in ID_TYPES:
            cb = RingCheckBox(tr(f"rec.id.{t}"))
            self.keys[t] = cb
            keys.addWidget(cb)
        keys.addStretch(1)
        al.addLayout(keys)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        self.toggles: dict[str, QCheckBox] = {}
        for i, k in enumerate(TOGGLES):
            cb = RingCheckBox(tr(f"recon.opt.{k}"))
            cb.setToolTip(tr(f"recon.opt.{k}_tip"))
            self.toggles[k] = cb
            grid.addWidget(cb, i // 2, i % 2)
        tol = QHBoxLayout()
        tol.addWidget(label(tr("recon.opt.tolerance"), "muted"))
        self.tolerance = QLineEdit()
        self.tolerance.setFixedWidth(90)
        tol.addWidget(self.tolerance)
        tol.addStretch(1)
        grid.addLayout(tol, 3, 0, 1, 2)
        al.addLayout(grid)
        self.advanced = Expander(tr("recon.match.advanced"), adv, expanded=False)
        self.rules.lay.addWidget(self.advanced)
        row = QHBoxLayout()
        self.stale = label("", "caption", tone="review", wrap=True)
        row.addWidget(self.stale, 1)
        self.run_btn = button(tr("recon.match.run"), "primary", "play", on_click=self.run)
        row.addWidget(self.run_btn)
        self.rules.lay.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.hide()
        self.rules.lay.addWidget(self.progress)
        lay.addWidget(self.rules)

        self.tiles = QGridLayout()
        self.tiles.setSpacing(10)
        self._tile_widgets: list[QWidget] = []
        lay.addLayout(self.tiles)

        self.src_card = Card(padding=14, spacing=6)
        lay.addWidget(self.src_card)

        self.matrix_card = Card(padding=14, spacing=8)
        head = QHBoxLayout()
        head.addWidget(label(tr("recon.match.matrix"), "subtitle"))
        head.addStretch(1)
        self.mode = Segmented()
        for k in ("all", "gaps", "held"):
            self.mode.add(k, tr(f"recon.match.mode.{k}"))
        self.mode.changed.connect(lambda _k: self._apply())
        head.addWidget(self.mode)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("recon.match.search"))
        self.search.setFixedWidth(200)
        self.search.textChanged.connect(lambda _t: self._apply())
        head.addWidget(self.search)
        self.matrix_card.lay.addLayout(head)
        self.matrix_note = label("", "caption", wrap=True)
        self.matrix_card.lay.addWidget(self.matrix_note)
        self.model = MatrixModel()
        self.table = DataTable(self.model)
        self.table.setMinimumHeight(260)
        self.matrix_card.lay.addWidget(self.table)
        self.go_btn = button(
            tr("recon.go.review"), "ghost", "chevron_right", on_click=lambda: self.open_stage.emit("review")
        )
        self.matrix_card.lay.addWidget(self.go_btn, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(self.matrix_card)
        lay.addStretch(1)
        ctl.progress.connect(lambda f, _s: self.progress.setValue(int(f * 100)))

    # ------------------------------------------------------------------ options
    def rebuild(self) -> None:
        op = self.ctl.op
        if op is None:
            return
        opt = self.ctl.recon.options(op)
        for t, cb in self.keys.items():
            cb.setChecked(t in opt["match_keys"])
        for k, cb in self.toggles.items():
            cb.setChecked(bool(opt[k]))
        self.wage_rule.setChecked(WAGE_RULE in opt["amount_rules"])
        self.tolerance.setText(str(opt["amount_tolerance"]))
        self.refresh()

    def options(self) -> dict[str, Any]:
        op = self.ctl.op
        assert op is not None
        current = self.ctl.recon.options(op)
        rules = [r for r in current["amount_rules"] if r != WAGE_RULE]
        if self.wage_rule.isChecked():
            rules.append(dict(WAGE_RULE))
        keys = [t for t in ID_TYPES if self.keys[t].isChecked()]
        return {
            **{k: v for k, v in op.options.items() if k.startswith("_")},
            "match_keys": keys or current["match_keys"],
            "amount_tolerance": self.tolerance.text().strip() or "0",
            **{k: cb.isChecked() for k, cb in self.toggles.items()},
            "equivalents": current["equivalents"],
            "amount_rules": rules,
        }

    # ------------------------------------------------------------------ display
    def _fill_sheet(self) -> None:
        """The manifest lines: one per active source, its file and rows, in its thread colour."""
        from hrflow.ui.ops_common import clear_layout
        from hrflow.ui.page import KeyLine

        clear_layout(self.manifest)
        ctl = self.ctl
        files = ctl.store.active_files(ctl.op.id) if ctl.op is not None else {}
        specs = ctl.specs() if ctl.op is not None else {}
        tones = ("sec", "iris", "gold")
        for i, (role, f) in enumerate(files.items()):
            row = QFrame()
            row.setObjectName("ManifestLine")
            if i:
                row.setStyleSheet(
                    f"QFrame#ManifestLine {{ border: none; border-top: 1px solid {theme.color('line')}; }}"
                )
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 14, 0, 14)
            h.setSpacing(12)
            h.addWidget(KeyLine(tones[i % 3]))
            col = QVBoxLayout()
            col.setSpacing(0)
            spec = specs.get(role)
            col.addWidget(label(spec.name if spec else role, "caption"))
            name = label(f.file_name, "filecode")
            col.addWidget(name)
            h.addLayout(col, 1)
            h.addWidget(label(tr("match.rows", n=f"{int(f.rows or 0):,}"), "caption"))
            self.manifest.addWidget(row)
        ready = len(files) >= 2
        self.state_title.setText(tr("match.ready") if ready else tr("match.need_two"))
        self.state_text.setText(tr("match.ready_text") if ready else tr("match.need_two_text"))

    def refresh(self) -> None:
        self._fill_sheet()
        op = self.ctl.op
        if op is None:
            return
        svc = self.ctl.recon
        run = self.ctl.store.last_run(op.id, svc.task(op))
        current = run is not None and svc.run_is_current(op, run)
        self.stale.setText("" if run is None or current else tr("recon.match.stale"))
        clear_layout(self.tiles)
        self._tile_widgets = []
        clear_layout(self.src_card.lay)
        self.src_card.lay.addWidget(label(tr("recon.match.per_source"), "subtitle"))
        if run is None:
            self.src_card.lay.addWidget(label(tr("recon.match.not_run"), "caption"))
        else:
            widgets: list[QWidget] = []
            for key, icon, tone in TILES:
                n = run.counts.get(key, 0)
                if n == 0:  # nothing to see: no alarm colour for a zero (review finding UX-44)
                    icon, tone = "success", "text3"
                t = MetricTile(f"{n:,}", tr(f"rec.stat.{key}"), icon, tone, clickable=False)
                t.setProperty("recon_tile", key)
                widgets.append(t)
            self._tile_widgets = widgets
            self._place_tiles()
            motion.enter(widgets)
            self.src_card.lay.addWidget(
                label(
                    tr(
                        "recon.match.run_line",
                        when=run.finished_at.replace("T", " "),
                        n=run.findings,
                        compared=f"{run.counts.get('comparisons', 0):,}",
                        inactive=run.counts.get("explained_inactive", 0),
                        timing=run.counts.get("explained_timing", 0),
                    ),
                    "caption",
                    wrap=True,
                )
            )
        res = self.ctl.result
        specs = self.ctl.specs()
        if res is not None:
            grid = QGridLayout()
            grid.setHorizontalSpacing(18)
            grid.setVerticalSpacing(4)
            heads = ("source", "as_of", "records", "matched", "only_here", "duplicates", "no_id")
            for j, h in enumerate(heads):
                # long headings wrap, so the table never makes the page wider than the window
                grid.addWidget(label(tr(f"rec.col.{h}"), "th", wrap=True), 0, j, Qt.AlignmentFlag.AlignBottom)
            for i, role in enumerate(res.roles, start=1):
                st = res.source_stats[role]
                spec = specs.get(role)
                cells = (
                    spec.name if spec else role,
                    (spec.as_of if spec else None) or "—",
                    f"{st['records']:,}",
                    f"{st['matched']:,}",
                    f"{st['only_here']:,}",
                    f"{st['duplicates']:,}",
                    f"{st['no_id']:,}",
                )
                for j, text in enumerate(cells):
                    grid.addWidget(label(text, "body"), i, j)
            grid.setColumnStretch(len(heads), 1)  # numbers stay next to their source (UX-10)
            self.src_card.lay.addLayout(grid)
        self.model.set_result(res, {r: s.name for r, s in specs.items()})
        self.table.setVisible(res is not None)
        # one main button at a time: "Run matching" until there are results, then this one
        set_variant(self.go_btn, "primary" if res is not None else "ghost")
        set_variant(self.run_btn, "ghost" if res is not None and current else "primary")
        self.matrix_note.setText(
            tr("recon.match.matrix_note") if res is not None else tr("recon.match.matrix_rerun")
        )
        self._apply()

    def _place_tiles(self) -> None:
        """As many result tiles per row as fit (four on a wide window): never wider than the page."""
        widgets = [w for w in self._tile_widgets if w is not None]
        if not widgets:
            return
        for w in widgets:
            self.tiles.removeWidget(w)
        room = max(self.viewport().width() - 6, 1)
        need = max(w.minimumSizeHint().width() for w in widgets) + self.tiles.horizontalSpacing()
        cols = max(1, min(4, room // max(need, 1)))
        for i, w in enumerate(widgets):
            self.tiles.addWidget(w, i // cols, i % cols)
        for c in range(4):
            self.tiles.setColumnStretch(c, 1 if c < cols else 0)

    def resizeEvent(self, e: Any) -> None:
        super().resizeEvent(e)
        try:
            self._place_tiles()
        except RuntimeError:  # tiles of an earlier run, already deleted
            self._tile_widgets = []

    def _apply(self) -> None:
        self.model.apply(self.mode.current() or "all", self.search.text())
        if self.model.rows:
            self.table.fit_columns(sample=40)

    # ------------------------------------------------------------------ run
    def run(self) -> None:
        op = self.ctl.op
        if op is None:
            return
        files = self.ctl.store.active_files(op.id)
        if len(files) < 2:
            toast(self, tr("err.recon_need_two"), "review")
            self.open_stage.emit("sources")
            return
        if any(r not in self.ctl.datasets for r in files):
            toast(self, tr("err.recon_not_loaded"), "review")
            self.open_stage.emit("sources")
            return
        self.ctl.store.set_options(op.id, self.options(), self.ctl.reviewer())
        op = self.ctl.reload_op()
        started = self.ctl.recon.stamp()
        self.progress.setValue(0)
        self.progress.show()
        self.run_btn.setEnabled(False)

        def job(p: Any) -> tuple[ReconResult, Any]:
            # matching and recording both run on the worker: creating thousands of cases must not
            # freeze the window
            datasets = dict(self.ctl.datasets)
            result = self.ctl.recon.match(op, datasets, p)
            _run, sync = self.ctl.recon.record_match(op, datasets, result, started)
            self.ctl.refresh_names()
            return result, sync

        def done(outcome: tuple[ReconResult, Any]) -> None:
            result, sync = outcome
            self.progress.hide()
            self.run_btn.setEnabled(True)
            self.ctl.result = result
            toast(
                self,
                tr(
                    "ops.chk.done",
                    n=len(result.findings),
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
            if getattr(exc, "key", "") in ("err.recon_unconfirmed", "err.recon_not_loaded"):
                self.open_stage.emit("sources")

        if not self.ctl.run(job, done, on_failed=failed):
            self.progress.hide()
            self.run_btn.setEnabled(True)
            toast(self, tr("ops.busy"), "review")
