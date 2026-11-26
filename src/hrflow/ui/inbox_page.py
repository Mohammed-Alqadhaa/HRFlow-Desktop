"""Operations Inbox: one work queue for the cases of every operation (payroll, attendance, reconciliation).

The inbox reads the same case table every operation writes to. It is for finding, sorting, following up
and safely batching; corrections are made in the operation itself (one click away), where the files
and the full context are loaded.
"""

from __future__ import annotations

import datetime as dt
from functools import partial
from pathlib import Path
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from hrflow.i18n import finding_message, language, tr
from hrflow.operations import cases as C
from hrflow.operations.closing import _xlsx
from hrflow.operations.model import Action, CaseState
from hrflow.operations.store import OperationStore
from hrflow.reconcile.package import field_label
from hrflow.ui import dialogs, icons, motion, theme
from hrflow.ui.components import (
    Badge,
    Card,
    Expander,
    Segmented,
    button,
    facts_grid,
    label,
    page_header,
    toast,
)
from hrflow.ui.guards import RingCheckBox
from hrflow.ui.ops_resolve import STATE_TONE
from hrflow.ui.tables import DataTable
from hrflow.ui.widgets import OptDate, compact_combo
from hrflow.utils.paths import atomic_write
from hrflow.utils.settings import Settings

OPEN_STATES = tuple(
    str(s)
    for s in (
        CaseState.OPEN,
        CaseState.UNDER_REVIEW,
        CaseState.PROPOSED,
        CaseState.DEFERRED,
        CaseState.REJECTED,
    )
)
VIEWS: list[tuple[str, tuple[str, ...] | None]] = [
    ("needs_action", OPEN_STATES),
    ("proposed", (str(CaseState.PROPOSED),)),
    ("under_review", (str(CaseState.UNDER_REVIEW),)),
    ("deferred", (str(CaseState.DEFERRED),)),
    ("resolved", (str(CaseState.CONFIRMED), str(CaseState.ACCEPTED))),
    ("all", None),
]
# what needs doing first; the case number, needed least while scanning, comes last
TABS = ("needs_action", "proposed", "under_review", "resolved", "all")
COLS = ("issue", "employee", "field", "state", "operation", "assignee", "due", "updated", "case")


def where_label(row: dict[str, Any]) -> str:
    col = row["column_name"]
    if row["op_kind"] == "reconcile":
        return field_label(col) or row["source_label"] or ""
    return row["day"] or col or ""


def case_who(row: Any) -> str:
    """Who the case is about: the name and number, the number alone, or the row when there is none."""
    name = row.get("employee_name") if isinstance(row, dict) else None
    if name and row["employee_key"]:
        return f"{name} · {row['employee_key']}"
    if row["employee_key"]:
        return tr("case.employee", ref=row["employee_key"])
    return tr("ops.res.row", row=row["row"]) if row["row"] is not None else ""


def case_sentence(row: Any) -> str:
    """The finding as a sentence, from the recorded facts of the case."""
    import json

    params = json.loads(row["params_json"] or "{}")
    params.setdefault("field_label", where_label(row))
    params.setdefault("source", row["source_label"])
    params.setdefault("present_names", "")
    try:
        return finding_message(row["code"], params)
    except (KeyError, IndexError, ValueError):
        return tr(f"code.{row['code']}")


def case_chip(row: Any) -> tuple[str, str]:
    """(word, tone) for a waiting case: critical ones are named as such, the rest are to review."""
    if row["critical"] and row["state"] in OPEN_STATES:
        return tr("case.chip.critical"), "error"
    if row["state"] in OPEN_STATES:
        return tr("case.chip.review"), "review"
    return tr(f"state.{row['state']}"), "success"


class InboxModel(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[dict[str, Any]] = []
        self.today = dt.date.today().isoformat()

    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.today = dt.date.today().isoformat()
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(COLS)

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(f"inbox.col.{COLS[section]}")
        return None

    def data(
        self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if not index.isValid():
            return None
        r = self.rows[index.row()]
        col = COLS[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            if col == "case":
                return r["id"]
            if col == "operation":
                return r["op_name"]
            if col == "issue":
                return tr(f"code.{r['code']}")
            if col == "employee":
                if r.get("employee_name") and r["employee_key"]:
                    return f"{r['employee_name']} · {r['employee_key']}"
                return r["employee_key"] or (tr("ops.res.row", row=r["row"]) if r["row"] is not None else "—")
            if col == "field":
                return where_label(r) or "—"
            if col == "state":
                return tr(f"state.{r['state']}")
            if col == "assignee":
                return r["assignee"] or ""
            if col == "due":
                return r["due_date"] or ""
            if col == "updated":
                return (r["updated_at"] or "").replace("T", " ")
        if role == Qt.ItemDataRole.ForegroundRole:
            if col == "state":
                return QColor(theme.color(STATE_TONE.get(CaseState(r["state"]), "text2")))
            if col == "due" and r["due_date"] and r["due_date"] < self.today and r["state"] in OPEN_STATES:
                return QColor(theme.color("error"))
        if role == Qt.ItemDataRole.DecorationRole and col == "issue":
            sev = "error" if r["critical"] and r["state"] in OPEN_STATES else r["severity"]
            return icons.icon(icons.SEVERITY_ICON.get(sev, "info"), sev, 14)
        if role == Qt.ItemDataRole.ToolTipRole and col == "operation":
            return f"{tr('ops.kind.' + r['op_kind'])} · {r['op_period']}"
        return None


class InboxPage(QWidget):
    open_case = Signal(str, str, str)  # operation id, operation kind, case id

    LIMIT = 5000

    def __init__(self, settings: Settings, store_provider: Any) -> None:
        super().__init__()
        self.settings = settings
        self._store_provider = store_provider
        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 36, 48, 20)
        lay.setSpacing(16)
        head, _t, _s = page_header(tr("inbox.title"), "")
        _s.hide()  # the title says it; no description under it
        self.export_btn = button(tr("inbox.export"), "subtle", "export", on_click=self.export)
        head.addWidget(self.export_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(head)

        # search and filters open on request; the tabs are enough to start
        self.filters_box = QWidget()
        bar = QHBoxLayout(self.filters_box)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(10)
        self.view = compact_combo()
        for key, _states in VIEWS:
            self.view.addItem(tr(f"inbox.view.{key}"), key)
        self.view.currentIndexChanged.connect(lambda _i: self.reload())
        self.view.hide()  # kept as the model of the tabs below
        self.tabs = Segmented()
        for key in TABS:
            self.tabs.add(key, tr(f"inbox.view.{key}"))
        self.tabs.changed.connect(lambda key: self.view.setCurrentIndex(self.view.findData(key)))
        for b in self.tabs.buttons.values():
            b.setStyleSheet("min-height: 26px;")
        tab_row = QHBoxLayout()
        tab_row.addWidget(self.tabs)
        tab_row.addStretch(1)
        self.filter_btn = button(tr("inbox.filter"), "subtle", "search", on_click=self.toggle_filters)
        self.filter_btn.setCheckable(True)
        tab_row.addWidget(self.filter_btn)
        lay.addLayout(tab_row)
        self.operation = compact_combo()
        self.operation.setMinimumWidth(220)
        self.operation.currentIndexChanged.connect(lambda _i: self.reload())
        bar.addWidget(self.operation)
        self.critical = RingCheckBox(tr("inbox.critical_only"))
        self.critical.toggled.connect(lambda _on: self.reload())
        bar.addWidget(self.critical)
        self.search = QLineEdit()
        self.search.setProperty("role", "search")
        self.search.setPlaceholderText(tr("inbox.search"))
        self.search.addAction(icons.icon("search", "text3", 16), QLineEdit.ActionPosition.LeadingPosition)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(220)
        self._timer.timeout.connect(self.reload)
        self.search.textChanged.connect(lambda _t: self._timer.start())
        bar.addWidget(self.search, 1)
        self.summary = label("", "caption")
        bar.addWidget(self.summary)
        lay.addWidget(self.filters_box)

        self.batch = QFrame()
        self.batch.setProperty("surface", "banner")
        self.batch.setProperty("tone", "info")
        bl = QHBoxLayout(self.batch)
        bl.setContentsMargins(12, 8, 12, 8)
        self.batch_label = label("", "body")
        bl.addWidget(self.batch_label)
        self.batch_reason = QLineEdit()
        self.batch_reason.setPlaceholderText(tr("ops.res.batch_reason"))
        bl.addWidget(self.batch_reason, 1)
        for action, key in (
            (Action.CONFIRM, "ops.act.confirm"),
            (Action.REVIEW, "ops.act.review"),
            (Action.DEFER, "ops.act.defer"),
            (Action.EXCEPTION, "ops.act.exception"),
        ):
            b = button(tr(key), "ghost", on_click=partial(self._batch, action))
            b.setProperty("ops_batch", str(action))
            bl.addWidget(b)
        self.batch.hide()
        lay.addWidget(self.batch)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.model = InboxModel()
        self.table = DataTable(self.model)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.selectionModel().selectionChanged.connect(lambda *_a: self._selected())
        self.table.doubleClicked.connect(lambda _i: self._open())
        # the list answers "what and who"; state, follow-up and dates are in the panel beside it
        for col in ("state", "assignee", "due", "updated", "case"):
            self.table.setColumnHidden(COLS.index(col), True)
        body.addWidget(self.table, 5)

        self.side = Card(padding=14, spacing=8)
        self.side.setMinimumWidth(320)
        self.side.setMaximumWidth(380)
        self.s_title = label("", "subtitle", wrap=True)
        self.s_state = Badge("", "info")
        self.s_text = label("", "body", wrap=True)
        self.side.lay.addWidget(self.s_title)
        self.side.lay.addWidget(self.s_state, 0, Qt.AlignmentFlag.AlignLeft)
        self.side.lay.addWidget(self.s_text)
        # the facts as label / value pairs (a run-on block of "Employee: ... Updated ..." lines before)
        self.s_facts_host = QVBoxLayout()
        self.s_facts_host.setContentsMargins(0, 6, 0, 6)
        self.side.lay.addLayout(self.s_facts_host)
        self.s_facts: QWidget | None = None
        self.open_btn = button(tr("inbox.open"), "primary", "chevron_right", on_click=self._open)
        self.side.lay.addWidget(self.open_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.open_btn.setToolTip(tr("inbox.local_note"))
        follow = QWidget()
        fl = QVBoxLayout(follow)
        fl.setContentsMargins(0, 4, 0, 0)
        fl.setSpacing(8)
        self.assignee = QLineEdit()
        self.assignee.setPlaceholderText(tr("recon.rev.assignee_placeholder"))
        fl.addWidget(self.assignee)
        drow = QHBoxLayout()
        self.due = OptDate()
        drow.addWidget(self.due, 1)
        self.assign_btn = button(tr("recon.rev.save_follow_up"), "ghost", on_click=self._assign)
        drow.addWidget(self.assign_btn)
        fl.addLayout(drow)
        self.follow_box = Expander(tr("focus.follow_up"), follow, expanded=False)
        self.side.lay.addWidget(self.follow_box)
        self.side.lay.addStretch(1)
        body.addWidget(self.side, 2)
        lay.addLayout(body, 1)

        self.empty = label("", "muted", wrap=True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.empty, 1)
        self._total = 0
        self._show_side(None)

    def store(self) -> OperationStore:
        return self._store_provider()

    def toggle_filters(self) -> None:
        on = not self.filters_box.isVisibleTo(self)
        self.filters_box.setVisible(on)
        self.filter_btn.setChecked(on)
        if on:
            self.search.setFocus()

    def showEvent(self, e: Any) -> None:
        super().showEvent(e)
        self.reload()

    # ------------------------------------------------------------------ data
    def reload(self) -> None:
        store = self.store()
        current_op = self.operation.currentData()
        self.operation.blockSignals(True)
        self.operation.clear()
        self.operation.addItem(tr("inbox.all_operations"), None)
        for op in store.operations():
            self.operation.addItem(op.name, op.id)
        self.operation.setCurrentIndex(max(self.operation.findData(current_op), 0))
        self.operation.blockSignals(False)
        current = self.view.currentData() or "needs_action"
        states = dict(VIEWS).get(current)
        if current in self.tabs.buttons:
            self.tabs.set_current(current)
        for key, b in self.tabs.buttons.items():
            n = store.inbox(dict(VIEWS).get(key), limit=1)[1]
            b.setText(f"{tr(f'inbox.view.{key}')} {n:,}")
            b.setMinimumWidth(0)
            b.setMinimumWidth(b.sizeHint().width() + 14)
        selected = self._selected_ids()
        rows, total = store.inbox(
            states, self.operation.currentData(), self.search.text(), self.critical.isChecked(), self.LIMIT
        )
        self._total = total
        self.model.set_rows(rows)
        self.table.setColumnHidden(COLS.index("operation"), len({r["operation_id"] for r in rows}) <= 1)
        self.table.fit_columns(sample=40, max_w=230)
        critical = sum(1 for r in rows if r["critical"] and r["state"] in OPEN_STATES)
        text = tr("inbox.summary", n=f"{total:,}", critical=critical)
        if total > len(rows):
            text += " " + tr("inbox.limited", shown=f"{len(rows):,}")
        self.summary.setText(text)
        any_cases = store.inbox(limit=1)[1] > 0
        self.table.setVisible(bool(rows))
        self.side.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        self.empty.setText(tr("inbox.nothing_here") if any_cases else tr("inbox.empty"))
        self.export_btn.setEnabled(bool(rows))
        keep = next((i for i, r in enumerate(rows) if selected and r["id"] == selected[0]), 0)
        if rows:
            self.table.selectRow(keep)
        else:
            self._show_side(None)

    def _selected_rows(self) -> list[dict[str, Any]]:
        idx = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        return [self.model.rows[i] for i in idx if i < len(self.model.rows)]

    def _selected_ids(self) -> list[str]:
        return [r["id"] for r in self._selected_rows()]

    def _selected(self) -> None:
        rows = self._selected_rows()
        if len(rows) > 1:
            self.batch_label.setText(tr("ops.res.selected", n=len(rows)))
            if not self.batch.isVisible():
                self.batch.show()
                motion.fade_in(self.batch, motion.FAST)
        else:
            self.batch.hide()
        self._show_side(rows[0] if rows else None)

    def _show_side(self, r: dict[str, Any] | None) -> None:
        self._current = r
        for w in (self.open_btn, self.assign_btn, self.assignee, self.due):
            w.setEnabled(r is not None)
        if self.s_facts is not None:
            self.s_facts.deleteLater()
            self.s_facts = None
        if r is None:
            self.s_title.setText(tr("ops.res.pick"))
            self.s_state.hide()
            self.s_text.setText("")
            return
        import json

        params = json.loads(r["params_json"] or "{}")
        params.setdefault("field_label", where_label(r))
        params.setdefault("source", r["source_label"])
        params.setdefault("present_names", "")
        self.s_title.setText(tr(f"code.{r['code']}"))
        self.s_state.setText(tr(f"state.{r['state']}"))
        self.s_state.set_tone(STATE_TONE.get(CaseState(r["state"]), "info"))
        self.s_state.show()
        self.s_text.setText(finding_message(r["code"], params))
        facts: list[tuple[str, str]] = []
        who = case_who(r)
        if who:
            facts.append((tr("inbox.col.employee"), who))
        facts.append((tr("inbox.col.operation"), r["op_name"]))
        if r["proposed_value"]:
            facts.append((tr("ops.res.proposed"), r["proposed_value"]))
        if r["resolution"]:
            facts.append((tr("rec.col.conclusion"), tr(f"rec.res.{r['resolution']}")))
        if r["exception_reason"]:
            facts.append((tr("inbox.fact.reason_label"), r["exception_reason"]))
        facts.append((tr("inbox.col.updated"), (r["updated_at"] or "").replace("T", " ")[:16]))
        facts.append((tr("inbox.fact.case_label"), r["id"]))
        self.s_facts = facts_grid(facts)
        self.s_facts_host.addWidget(self.s_facts)
        self.assignee.setText(r["assignee"] or "")
        self.due.set_value(r["due_date"])

    # ------------------------------------------------------------------ actions
    def _open(self) -> None:
        r = getattr(self, "_current", None)
        if r is not None:
            self.open_case.emit(r["operation_id"], r["op_kind"], r["id"])

    def _assign(self) -> None:
        rows = self._selected_rows()
        for r in rows:
            self.store().assign(r["id"], self.assignee.text(), self.due.value(), self.settings.reviewer_label)
        if rows:
            toast(self, tr("inbox.assigned", n=len(rows)), "success")
            self.reload()

    def _batch(self, action: Action) -> None:
        ids = self._selected_ids()
        try:
            changed, refused = C.batch_decide(
                self.store(), ids, action, self.batch_reason.text(), self.settings.reviewer_label
            )
        except C.DecisionError as exc:
            toast(self, exc.user_message(), "error")
            return
        self.batch_reason.clear()
        toast(
            self,
            tr("ops.res.batch_done", n=changed, refused=len(refused)),
            "success" if not refused else "review",
        )
        self.reload()

    def export_rows(self, path: Path) -> int:
        """Write the listed cases as an action list (what is on screen, in the same order)."""
        lang = language()
        header = [tr(f"inbox.col.{c}", lang) for c in COLS] + [
            tr("rec.col.proposed", lang),
            tr("rec.col.conclusion", lang),
            tr("ops.col.reason", lang),
            tr("ops.col.critical", lang),
        ]
        m = self.model
        rows = []
        for i, r in enumerate(m.rows):
            cells = [m.data(m.index(i, j)) for j in range(len(COLS))]
            rows.append(
                [
                    *cells,
                    r["proposed_value"] or "",
                    tr(f"rec.res.{r['resolution']}", lang) if r["resolution"] else "",
                    r["exception_reason"] or "",
                    tr("common.yes" if r["critical"] else "common.no", lang),
                ]
            )
        atomic_write(path, lambda tmp: _xlsx(tmp, [(tr("inbox.sheet", lang), header, rows)], lang == "ar"))
        return len(rows)

    def export(self) -> None:
        default = str(Path(self.settings.default_output_dir or Path.home()) / "HRFlow_Action_List.xlsx")
        path = dialogs.save_file(self, tr("inbox.export"), default, "Excel (*.xlsx)")
        if not path:
            return
        try:
            n = self.export_rows(Path(path if path.lower().endswith(".xlsx") else path + ".xlsx"))
        except Exception as exc:
            from hrflow.ui.ops_common import error_text

            toast(self, error_text(exc), "error")
            return
        toast(self, tr("inbox.exported", n=n, file=Path(path).name), "success")
