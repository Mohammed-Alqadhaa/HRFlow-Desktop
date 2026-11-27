"""Resolution Center: filters on the left, cases in the middle, details and actions on the right.

Every action calls :func:`hrflow.operations.cases.decide` with the case version that is on screen, so
a repeated click records nothing. Corrections and acceptances are item-level; the batch bar offers only
the safe actions (confirm / request review / defer / record exception) and refuses critical cases.
"""

from __future__ import annotations

from functools import partial
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from hrflow.core.models import ROW_COL
from hrflow.i18n import finding_message, is_rtl, tr
from hrflow.operations import cases as C
from hrflow.operations.model import Action, Case, CaseState, Correction, allowed
from hrflow.operations.store import StaleVersionError
from hrflow.ui import icons, motion, theme
from hrflow.ui.components import (
    Badge,
    Banner,
    Card,
    FieldMessage,
    FlowLayout,
    button,
    divider,
    facts_grid,
    label,
    toast,
)
from hrflow.ui.guards import RingRadio
from hrflow.ui.ops_common import OpsController, clear_layout, error_text
from hrflow.ui.tables import DataTable
from hrflow.utils.text import ltr

VALUE_ERRORS = {
    "err.ops_value_required",
    "err.ops_bad_amount",
    "err.ops_amount_decimals",
    "err.ops_id_exists",
    "err.ops_same_value",
    "err.ops_bad_time",
}
STATE_TONE = {
    CaseState.OPEN: "error",
    CaseState.UNDER_REVIEW: "review",
    CaseState.PROPOSED: "accent",
    CaseState.CONFIRMED: "success",
    CaseState.ACCEPTED: "success",
    CaseState.DEFERRED: "warning",
    CaseState.REJECTED: "review",
    CaseState.CLOSED: "text3",
}

# left-hand filters: key -> predicate
FILTERS: list[tuple[str, Any]] = [
    ("needs_action", lambda c: c.outstanding),
    ("critical", lambda c: c.critical and c.outstanding),
    ("proposed", lambda c: c.state == CaseState.PROPOSED),
    ("under_review", lambda c: c.state == CaseState.UNDER_REVIEW),
    ("deferred", lambda c: c.state == CaseState.DEFERRED),
    ("accepted", lambda c: c.state == CaseState.ACCEPTED),
    ("confirmed", lambda c: c.state == CaseState.CONFIRMED),
    ("closed", lambda c: c.state == CaseState.CLOSED),
    ("all", lambda c: True),
]


def decision_box(card: Any) -> None:
    """.decisionbox: the surface, a 2 px key edge at its logical start, no frame."""
    t = theme.TOKENS[theme.current()]
    lead = "right" if is_rtl() else "left"
    card.setObjectName("DecisionBox")
    card.setProperty("focus_decision_box", True)
    card.setStyleSheet(
        f"QFrame#DecisionBox {{ background: {t['surface']}; border: none; border-{lead}: 2px solid {t['key']};"
        f" border-radius: 0; }}"
    )
    card.lay.setContentsMargins(20, 17, 20, 17)


def flat_facts(card: Any) -> None:
    """Facts on the page itself, a hairline above and below, no framed card."""
    t = theme.TOKENS[theme.current()]
    card.setObjectName("FlatFacts")
    card.setStyleSheet(
        f"QFrame#FlatFacts {{ background: transparent; border: none; border-top: 1px solid {t['line']};"
        f" border-bottom: 1px solid {t['line']}; border-radius: 0; }}"
    )
    card.lay.setContentsMargins(0, 12, 0, 12)


class CaseModel(QAbstractTableModel):
    COLS = ("issue", "employee", "where", "original", "proposed", "state", "case")
    names: dict[str, str] = {}  # noqa: RUF012 - employee number -> name, read from the loaded files

    def __init__(self) -> None:
        super().__init__()
        self.all: list[Case] = []
        self.rows: list[Case] = []

    def set_cases(self, cases: list[Case], keep: list[str] | None = None) -> None:
        self.beginResetModel()
        self.all = cases
        self.rows = cases
        self.endResetModel()

    def apply(self, pred: Any, text: str, category: str | None) -> None:
        t = text.strip().casefold()
        self.beginResetModel()
        self.rows = [
            c
            for c in self.all
            if pred(c)
            and (category is None or c.category == category)
            and (
                not t
                or t in (c.employee_key or "").casefold()
                or t in self.names.get(c.employee_key or "", "").casefold()  # a name finds its cases
                or t in c.id.casefold()
                or t in tr(f"code.{c.code}").casefold()
                or t in (c.column or "").casefold()
            )
        ]
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.COLS)

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(f"ops.cm.{self.COLS[section]}")
        return None

    def data(
        self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if not index.isValid():
            return None
        c = self.rows[index.row()]
        col = self.COLS[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            if col == "case":
                return c.id
            if col == "issue":
                return tr(f"code.{c.code}")
            if col == "employee":
                name = self.names.get(c.employee_key or "")
                return f"{name} · {c.employee_key}" if name else (c.employee_key or "—")
            if col == "where":
                return c.date or c.column or "—"
            if col == "original":
                return ltr(c.original_value or "")
            if col == "proposed":
                if c.correction == Correction.RETAIN and c.retain_row is not None:
                    return tr("ops.keep_row", row=c.retain_row)
                if c.correction == Correction.EXCLUDE and c.state in (CaseState.PROPOSED, CaseState.ACCEPTED):
                    return tr("ops.excluded_record")
                return ltr(c.proposed_value or "")
            if col == "state":
                return tr(f"state.{c.state}")
        if role == Qt.ItemDataRole.ForegroundRole and col == "state":
            return QColor(theme.color(STATE_TONE.get(c.state, "text2")))
        if role == Qt.ItemDataRole.DecorationRole and col == "issue":
            sev = "error" if c.critical and c.outstanding else c.severity
            return icons.icon(icons.SEVERITY_ICON.get(sev, "info"), sev, 14)
        if role == Qt.ItemDataRole.ToolTipRole and col == "issue":
            return finding_message(c.code, c.params)
        return None

    def case(self, row: int) -> Case:
        return self.rows[row]


class FitsItsContent:
    """A details panel beside a case list: never squeezed narrower than its widest tag or button.

    A scroll area would let the splitter squeeze it and cut them off; the case list beside it
    gives up the room instead (UX-42). Used by the closing and the comparison details panels.
    """

    host: QWidget

    def minimumSizeHint(self) -> QSize:
        inner = self.host.minimumSizeHint().width() + self.verticalScrollBar().sizeHint().width() + 4  # type: ignore[attr-defined]
        return QSize(inner, super().minimumSizeHint().height())  # type: ignore[misc]

    def resizeEvent(self, e: Any) -> None:
        super().resizeEvent(e)  # type: ignore[misc]
        if self.width() < self.minimumSizeHint().width():  # type: ignore[attr-defined]
            owner = self.parentWidget()  # type: ignore[attr-defined]
            while owner is not None and not hasattr(owner, "_fit_details"):
                owner = owner.parentWidget()
            if owner is not None:
                QTimer.singleShot(0, owner, owner._fit_details)  # once the splitter has finished


class CaseDetails(FitsItsContent, QScrollArea):
    """The selected case: what was found, the values, the actions allowed now and the history."""

    decided = Signal(str)

    def __init__(self, ctl: OpsController) -> None:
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
        from hrflow.ui.page import Eyeline

        # the review vocabulary of Employee review: eyeline, the person in the record serif, then
        # the finding as the field heading, the decision box with its key edge, the facts flat below
        self.lay.addWidget(
            Eyeline(
                case.employee_key or tr(case.category), "key" if case.critical and case.outstanding else "sec"
            )
        )
        head = QHBoxLayout()
        title = label(tr(f"code.{case.code}"), wrap=True)
        title.setFont(theme.ui_font(20, QFont.Weight.DemiBold))
        head.addWidget(title, 1)
        self.state_badge = Badge(tr(f"state.{case.state}"), STATE_TONE.get(case.state, "info"))
        head.addWidget(self.state_badge, 0, Qt.AlignmentFlag.AlignTop)
        self.lay.addLayout(head)
        badges = QHBoxLayout()
        badges.setSpacing(6)
        if case.critical and case.outstanding:
            badges.addWidget(Badge(tr("focus.critical_tag"), "error"))
        else:
            badges.addWidget(Badge(tr(f"sev.{case.severity}"), case.severity))
        badges.addWidget(Badge(tr(case.category), "info"))
        badges.addStretch(1)
        self.lay.addLayout(badges)
        name = CaseModel.names.get(case.employee_key or "")
        if name or case.employee_key:
            who = label(" · ".join(x for x in (name, case.employee_key) if x), wrap=True)
            who.setProperty("role", "serif")  # the record serif, sized for the side pane
            who.setProperty("case_person", True)
            self.lay.addWidget(who)
        self.lay.addWidget(label(finding_message(case.code, case.params), "body", wrap=True))
        # the decision comes before the facts, so its buttons are in view on a small screen (UX-42)
        if case.state == CaseState.CLOSED:
            self.lay.addWidget(label(tr("ops.res.closed_note"), "caption", wrap=True))
        else:
            self._actions(case)

        facts = Card(padding=12, spacing=4)
        flat_facts(facts)
        rows = [
            ("ops.res.employee", case.employee_key or "—"),
            ("ops.res.source", f"{self.ctl.role_label(case.role)} · {case.source_label}"),
            ("ops.res.rows", ", ".join(str(r) for r in case.rows) or "—"),
        ]
        if case.column:
            rows.append(("ops.res.column", case.column))
        if case.date:
            rows.append(("ops.res.day", case.date))
        if case.correction not in (Correction.RETAIN,):
            rows.append(("ops.res.original", case.original_value or "—"))
        if case.proposed_value:
            rows.append(("ops.res.proposed", case.proposed_value))
        if case.exception_reason:
            rows.append(("ops.res.exception", case.exception_reason))
        rows.append(("ops.res.case", case.id))  # the reference, last
        facts.lay.addWidget(facts_grid([(tr(k), str(v)) for k, v in rows]))
        self.lay.addWidget(facts)
        self._history(case)
        self.lay.addStretch(1)
        self.updateGeometry()  # the splitter reads the new minimum width (minimumSizeHint)
        motion.fade_in(self.host, motion.FAST)

    def _actions(self, case: Case) -> None:
        box = Card(padding=12, spacing=8)
        decision_box(box)
        head = label(tr("ops.res.decide"))
        head.setFont(theme.ui_font(20, QFont.Weight.DemiBold))
        box.lay.addWidget(head)
        self.value: QLineEdit | None = None
        self.retain_group: QButtonGroup | None = None
        can_propose = allowed(Action.PROPOSE, case.state) and case.correction != Correction.NONE
        if can_propose and case.correction in (Correction.VALUE, Correction.TIME):
            self.value = QLineEdit()
            self.value.setPlaceholderText(
                tr("ops.res.time_placeholder")
                if case.correction == Correction.TIME
                else tr("ops.res.value_placeholder")
            )
            if case.proposed_value:
                self.value.setText(case.proposed_value)
            self.value.textChanged.connect(self._preview_impact)
            box.lay.addWidget(label(tr("ops.res.new_value"), "caption"))
            box.lay.addWidget(self.value)
            self.value_msg = FieldMessage()
            box.lay.addWidget(self.value_msg)
            self.impact = label("", "caption", wrap=True)
            self.impact.hide()  # shown with the effect of a new amount; no empty gap before that
            box.lay.addWidget(self.impact)
        if can_propose and case.correction == Correction.RETAIN:
            box.lay.addWidget(label(tr("ops.res.keep_which"), "caption"))
            self.retain_group = QButtonGroup(box)
            for r in case.rows:
                summary = self._row_summary(case, r)
                rb = RingRadio(summary if len(summary) <= 70 else summary[:69].rstrip() + "…")
                rb.setToolTip(summary)  # the whole row; the choice stays short enough for a small window
                rb.setProperty("row", r)
                rb.setChecked(case.retain_row == r)
                self.retain_group.addButton(rb)
                box.lay.addWidget(rb)
            box.lay.addWidget(label(tr("ops.res.keep_note"), "caption", wrap=True))
        self.reason = QLineEdit()
        self.reason.setPlaceholderText(tr("ops.res.reason_placeholder"))
        box.lay.addWidget(self.reason)
        self.reason_msg = FieldMessage()
        box.lay.addWidget(self.reason_msg)
        buttons: list[Any] = []

        def add(action: Action, key: str, variant: str = "ghost") -> None:
            if not allowed(action, case.state):
                return
            if action == Action.PROPOSE and case.correction == Correction.NONE:
                return
            if action == Action.EXCEPTION and case.critical:
                return
            b = button(tr(key), variant, on_click=partial(self._do, action))
            b.setProperty("ops_action", str(action))
            buttons.append(b)

        add(
            Action.PROPOSE,
            "ops.act.propose_exclude" if case.correction == Correction.EXCLUDE else "ops.act.propose",
            "primary",
        )
        add(Action.ACCEPT, "ops.act.accept", "primary")
        add(Action.REJECT, "ops.act.reject")
        add(Action.CONFIRM, "ops.act.confirm")
        add(Action.REVIEW, "ops.act.review")
        add(Action.DEFER, "ops.act.defer")
        add(Action.EXCEPTION, "ops.act.exception")
        add(Action.REOPEN, "ops.act.reopen")
        # the main decision first; the buttons wrap to the next line instead of being cut off (UX-42)
        flow = FlowLayout()
        for b in buttons:
            b.setMinimumWidth(0)
            flow.addWidget(b)
        box.lay.addLayout(flow)
        self.action_flow = flow
        # Enter in a field runs the main decision; it is checked like a click (keyboard map, review §7)
        main = next((b for b in buttons if b.property("variant") == "primary"), None)
        if main is not None:
            for field in (self.value, self.reason):
                if field is not None:
                    field.returnPressed.connect(main.click)
        box.lay.addWidget(
            label(
                tr("ops.res.local_note", who=self.ctl.reviewer() or tr("ops.res.no_label")),
                "caption",
                wrap=True,
            )
        )
        self.lay.addWidget(box)

    def _row_summary(self, case: Case, row: int) -> str:
        ds = self.ctl.datasets.get(case.role)
        if ds is None:
            return tr("ops.res.row", row=row)
        rec = ds.df.filter(ds.df[ROW_COL] == row)
        if rec.height == 0:
            return tr("ops.res.row", row=row)
        vals = [f"{c}: {rec[c][0]}" for c in ds.columns[:6] if rec[c][0] not in (None, "")]
        return tr("ops.res.row", row=row) + " — " + " · ".join(vals)

    def _preview_impact(self) -> None:
        if self.case is None or self.value is None:
            return
        from hrflow.validation.values import parse_decimal

        new = parse_decimal(self.value.text())
        old = parse_decimal(self.case.original_value)
        if new is not None and old is not None and self.case.code in C.MONEY_CODES:
            self.impact.setText(tr("ops.res.impact", old=str(old), new=str(new), diff=str(new - old)))
        else:
            self.impact.setText("")
        self.impact.setVisible(bool(self.impact.text()))

    def _history(self, case: Case) -> None:
        hist = self.ctl.store.decisions(case.id)
        self.lay.addWidget(divider())
        self.lay.addWidget(label(tr("ops.res.history", n=len(hist)), "subtitle"))
        if not hist:
            self.lay.addWidget(label(tr("ops.res.no_history"), "caption"))
        for d in reversed(hist):
            text = tr(
                "ops.res.hist_line",
                at=d.at.replace("T", " "),
                action=tr(f"act.{d.action}"),
                frm=tr(f"state.{d.from_state}"),
                to=tr(f"state.{d.to_state}"),
            )
            item = QVBoxLayout()
            item.setSpacing(1)
            item.addWidget(label(text, "caption", wrap=True))
            detail = []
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
    def _do(self, action: Action) -> None:
        if self.case is None:
            return
        case = self.case
        value = self.value.text() if self.value is not None else None
        retain = None
        checked = self.retain_group.checkedButton() if self.retain_group is not None else None
        if checked is not None:
            retain = checked.property("row")
        op = self.ctl.op
        decimals = int((op.options if op else {}).get("max_decimals", 2) or 2)
        ids: set[str] | None = None
        ds = self.ctl.datasets.get(case.role)
        mapping = self.ctl.store.mapping(case.operation_id, case.role) or {}
        id_col = mapping.get("employee_id")
        if ds is not None and isinstance(id_col, str) and id_col in ds.columns:
            ids = {str(v).strip() for v in ds.df[id_col].drop_nulls().to_list()}
        try:
            after = C.decide(
                self.ctl.store,
                case.id,
                action,
                case.version,
                self.reason.text(),
                self.ctl.reviewer(),
                value=value,
                retain_row=retain,
                max_decimals=decimals,
                existing_ids=ids,
            )
        except StaleVersionError:
            toast(self, tr("err.ops_stale_case"), "review")
            self.decided.emit(case.id)
            return
        except C.DecisionError as exc:
            # beside the field it is about, until the user changes that field (review finding UX-04)
            if exc.key == "err.ops_reason_required":
                self.reason_msg.show_for(self.reason, exc.user_message())
            elif exc.key in VALUE_ERRORS and self.value is not None:
                self.value_msg.show_for(self.value, exc.user_message())
            else:
                toast(self, exc.user_message(), "error")
            return
        except Exception as exc:  # pragma: no cover - shown to the user, never hidden
            toast(self, error_text(exc), "error")
            return
        if after.version != case.version:
            toast(self, tr("ops.res.recorded", state=tr(f"state.{after.state}")), "success")
        self.decided.emit(case.id)


class ResolutionCenter(QWidget):
    open_stage = Signal(str)

    def __init__(self, ctl: OpsController) -> None:
        super().__init__()
        self.ctl = ctl
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        top = QHBoxLayout()
        self.filter_toggle = button(tr("ops.res.filters"), "ghost", "filter", on_click=self._toggle_filters)
        top.addWidget(self.filter_toggle)
        self.search = QLineEdit()
        self.search.setProperty("role", "search")
        self.search.setPlaceholderText(tr("ops.res.search"))
        self.search.addAction(icons.icon("search", "text3", 16), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(lambda _t: self._unpin_and_apply())
        top.addWidget(self.search, 1)
        self.summary = label("", "caption")
        top.addWidget(self.summary)
        lay.addLayout(top)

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

        # cases pinned from the closing checklist ("Show N blockers") stay listed until "Show all"
        self.pin_bar = QFrame()
        self.pin_bar.setProperty("surface", "banner")
        self.pin_bar.setProperty("tone", "review")
        pl_ = QHBoxLayout(self.pin_bar)
        pl_.setContentsMargins(12, 6, 12, 6)
        self.pin_label = label("", "body")
        pl_.addWidget(self.pin_label, 1)
        self.pin_clear = button(tr("ops.res.show_all"), "link", on_click=self._unpin_and_apply)
        pl_.addWidget(self.pin_clear)
        self.pin_bar.hide()
        lay.addWidget(self.pin_bar)

        # cases raised by re-checking accepted corrections are explained where the count changes (UX-31)
        self.introduced = Banner("info", "")
        self.introduced.setProperty("introduced_note", True)
        self.introduced.hide()
        lay.addWidget(self.introduced)

        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(True)
        # left: filters and categories
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 6, 0)
        ll.setSpacing(6)
        ll.addWidget(label(tr("ops.res.show"), "overline"))
        self.filters = QListWidget()
        self.filters.setProperty("surface", "plain")
        self.filters.currentRowChanged.connect(lambda _r: self._unpin_and_apply())
        ll.addWidget(self.filters, 3)
        ll.addWidget(label(tr("ops.res.categories"), "overline"))
        self.cats = QListWidget()
        self.cats.setProperty("surface", "plain")
        self.cats.currentRowChanged.connect(lambda _r: self._unpin_and_apply())
        ll.addWidget(self.cats, 2)
        self.left = left
        self.split.addWidget(left)
        # centre: cases
        self.model = self.make_model()
        self.table = DataTable(self.model)
        cols = getattr(self.model, "COLS", ())
        if "case" in cols:
            self.table.setColumnHidden(cols.index("case"), True)  # the reference stays in the details
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.selectionModel().selectionChanged.connect(lambda *_a: self._selected())
        self.split.addWidget(self.table)
        # right: details
        self.details = self.make_details(ctl)
        self.details.decided.connect(self._after_decision)
        self.split.addWidget(self.details)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 3)
        self.split.setStretchFactor(2, 2)
        self.split.setSizes([170, 640, 430])  # the case list gets the room; names and values fit
        lay.addWidget(self.split, 1)
        self._pinned: list[str] | None = None

    # the list model and the details panel can be replaced by another kind of operation (reconciliation)
    def _load_names(self) -> None:
        """Employee number -> name, from the loaded files (shown next to the number; P-07)."""
        op = self.ctl.op
        names: dict[str, str] = {}
        if op is not None:
            for role in ("master", "current", "previous"):
                ds = self.ctl.datasets.get(role)
                m = self.ctl.store.mapping(op.id, role) or {}
                id_col, name_col = m.get("employee_id"), m.get("name")
                if ds is None or not isinstance(id_col, str) or not isinstance(name_col, str):
                    continue
                if id_col not in ds.df.columns or name_col not in ds.df.columns:
                    continue
                for k, v in zip(ds.df[id_col].to_list(), ds.df[name_col].to_list(), strict=False):
                    if k not in (None, "") and v not in (None, "") and str(k).strip() not in names:
                        names[str(k).strip()] = str(v)
        CaseModel.names = names

    def make_model(self) -> CaseModel:
        return CaseModel()

    def make_details(self, ctl: OpsController) -> Any:
        return CaseDetails(ctl)

    # ------------------------------------------------------------------ data
    def refresh(self, select: str | None = None) -> None:
        op = self.ctl.op
        if op is None:
            return
        if isinstance(self.model, CaseModel):
            self._load_names()
        cases = self.ctl.service.cases_for(op)
        introduced = sum(1 for c in cases if c.outstanding and c.category == "cat.introduced")
        self.introduced.set_text(tr("ops.res.introduced_note", n=introduced))
        self.introduced.setVisible(introduced > 0)
        current_filter = (
            self.filters.currentItem().data(Qt.ItemDataRole.UserRole) if self.filters.currentItem() else None
        )
        current_cat = (
            self.cats.currentItem().data(Qt.ItemDataRole.UserRole) if self.cats.currentItem() else None
        )
        self.filters.blockSignals(True)
        self.filters.clear()
        for key, pred in FILTERS:
            n = sum(1 for c in cases if pred(c))
            it = QListWidgetItem(f"{tr(f'ops.flt.{key}')}  {n:,}")
            it.setData(Qt.ItemDataRole.UserRole, key)
            self.filters.addItem(it)
            it.setHidden(n == 0 and key not in (FILTERS[0][0], "all", current_filter))
        keys = [k for k, _p in FILTERS]
        self.filters.setCurrentRow(keys.index(current_filter) if current_filter in keys else 0)
        self.filters.blockSignals(False)
        self.cats.blockSignals(True)
        self.cats.clear()
        counts: dict[str, int] = {}
        for c in cases:
            if c.outstanding:
                counts[c.category] = counts.get(c.category, 0) + 1
        all_item = QListWidgetItem(tr("ops.res.all_categories"))
        all_item.setData(Qt.ItemDataRole.UserRole, None)
        self.cats.addItem(all_item)
        for cat in sorted({c.category for c in cases}):
            it = QListWidgetItem(f"{tr(cat)}  {counts.get(cat, 0):,}")
            it.setData(Qt.ItemDataRole.UserRole, cat)
            self.cats.addItem(it)
            it.setHidden(counts.get(cat, 0) == 0 and cat != current_cat)
        idx = next(
            (
                i
                for i in range(self.cats.count())
                if self.cats.item(i).data(Qt.ItemDataRole.UserRole) == current_cat
            ),
            0,
        )
        self.cats.setCurrentRow(idx)
        self.cats.blockSignals(False)
        self.model.set_cases(cases)
        k = C.counts(cases)
        self.summary.setText(
            tr("ops.res.summary", open=k.open, critical=k.critical_open, resolved=k.resolved)
        )
        self._apply(select)

    def show_only(self, ids: list[str]) -> None:
        """Pin these cases (closing blockers): they stay listed until the user chooses "Show all"."""
        self._pinned = list(ids)
        self.pin_label.setText(tr("ops.res.pinned", n=len(ids)))
        self.pin_bar.show()
        self._apply(ids[0] if ids else None)

    def _unpin_and_apply(self) -> None:
        if self._pinned is not None:
            self._pinned = None
            self.pin_bar.hide()
        self._apply()

    def _apply(self, select: str | None = None) -> None:
        item = self.filters.currentItem()
        key = item.data(Qt.ItemDataRole.UserRole) if item else "needs_action"
        pred = dict(FILTERS).get(key, FILTERS[0][1])
        cat_item = self.cats.currentItem()
        cat = cat_item.data(Qt.ItemDataRole.UserRole) if cat_item else None
        if self._pinned is not None:
            pinned = set(self._pinned)
            self.model.apply(lambda c: c.id in pinned, "", None)
        else:
            self.model.apply(pred, self.search.text(), cat)
        if self.model.rows:
            # columns as wide as what they hold: "Invalid am..." while an empty column sat beside it
            self.table.fit_columns(sample=40, max_w=260)
        motion.fade_in(self.table.viewport(), motion.FAST)
        target = select or (self.details.case.id if self.details.case else None)
        row = next((i for i, c in enumerate(self.model.rows) if c.id == target), None)
        if row is not None:
            self.table.selectRow(row)
        elif self.model.rows:
            self.table.selectRow(0)
        else:
            self.details.show_empty()

    def _selected(self) -> None:
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        if len(rows) > 1:
            self.batch_label.setText(tr("ops.res.selected", n=len(rows)))
            if not self.batch.isVisible():
                self.batch.show()
                motion.fade_in(self.batch, motion.FAST)
        else:
            self.batch.hide()
        if rows:
            case = self.model.case(rows[0])
            if (
                self.details.case is None
                or self.details.case.id != case.id
                or self.details.case.version != case.version
            ):
                self.details.show_case(case)
                # once the new widgets are shown (Qt shows them on the next turn), they count
                QTimer.singleShot(0, self, self._fit_details)

    def _after_decision(self, case_id: str) -> None:
        self.ctl.notify()
        QTimer.singleShot(0, self, lambda: self.refresh(case_id))

    def _batch(self, action: Action) -> None:
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        ids = [self.model.case(r).id for r in rows]
        try:
            changed, refused = C.batch_decide(
                self.ctl.store, ids, action, self.batch_reason.text(), self.ctl.reviewer()
            )
        except C.DecisionError as exc:
            toast(self, exc.user_message(), "error")
            return
        self.batch_reason.clear()
        tone = "success" if not refused else "review"
        toast(self, tr("ops.res.batch_done", n=changed, refused=len(refused)), tone)
        self.ctl.notify()
        self.refresh()

    def _fit_details(self) -> None:
        """Give the decision panel its minimum width, taken from the case list (which can scroll).

        QSplitter knows the minimum but keeps the sizes it already has, so a small window left the
        decision buttons cut off (UX-42).
        """
        sizes = self.split.sizes()
        i, j = self.split.indexOf(self.details), self.split.indexOf(self.table)
        if min(i, j) < 0 or not self.details.isVisibleTo(self):
            return
        short = self.details.minimumSizeHint().width() - sizes[i]
        if short <= 0:
            return
        give = min(short, max(sizes[j] - self.table.minimumSizeHint().width(), 0))
        if give > 0:
            sizes[j] -= give
            sizes[i] += give
            self.split.setSizes(sizes)

    def _toggle_filters(self) -> None:
        self.setProperty("filters_user", True)  # the reviewer's choice wins over the automatic fold
        self.left.setVisible(self.left.isHidden())

    def resizeEvent(self, e: Any) -> None:
        super().resizeEvent(e)
        narrow = self.width() < 1240  # filters fold away on a small laptop so the decision panel fits (UX-42)
        # isHidden, not isVisible: the page may itself be hidden (another stage) when it is resized
        if narrow and not self.left.isHidden() and not self.property("filters_user"):
            self.left.hide()
        elif not narrow and self.left.isHidden() and not self.property("filters_user"):
            self.left.show()
