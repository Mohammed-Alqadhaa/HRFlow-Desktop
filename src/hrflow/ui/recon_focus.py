"""Review, one case at a time (the default view of the Review stage).

A short queue on the side, the values of each source large in the middle, the answer picked as a
sentence with its consequence underneath, a reason, and one primary button that saves and moves to
the next case. Filters, follow-up and history open on request. The table view stays available as
"List" for scanning and batch work; both views record decisions through ``ReconcileService.decide``.
"""

from __future__ import annotations

from collections import Counter
from functools import partial
from typing import Any

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QRadioButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hrflow.i18n import tr
from hrflow.operations import cases as C
from hrflow.operations.model import Action, Case, CaseState, Correction
from hrflow.operations.store import StaleVersionError
from hrflow.reconcile.package import action_label, case_values, conclusion_label, field_label, values_text
from hrflow.reconcile.service import field_kind
from hrflow.ui import motion, theme
from hrflow.ui.components import Badge, Card, Expander, Segmented, button, label, toast
from hrflow.ui.ops_common import clear_layout, error_text
from hrflow.ui.ops_resolve import STATE_TONE
from hrflow.ui.recon_common import VALUE_TONES, ReconController
from hrflow.ui.recon_review import EQUIVALENCE_CODES, MISMATCH_CODES, ListReview, ReconCaseDetails

BODY_PT = 11  # the smallest size for anything that must be read
VALUE_CODES = MISMATCH_CODES - {"RECON_AMOUNT_RULE_MISMATCH", "RECON_STATUS_TIMING"}


def sized(lab: Any, pt: float, bold: bool = False, tone: str | None = None) -> Any:
    css = f"font-size: {pt}pt;" + (" font-weight: 600;" if bold else "")
    if tone:
        css += f" color: {theme.color(tone)};"
    lab.setStyleSheet(css)
    return lab


class ChoiceCard(QFrame):
    """An answer as a sentence; its consequence is shown under it while it is chosen."""

    def __init__(self, key: str, text: str, caption: str, group: QButtonGroup) -> None:
        super().__init__()
        self.key = key
        self.setProperty("focus_choice", key)
        lay = QVBoxLayout(self)
        self._lay = lay
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(2)
        self.radio = QRadioButton(text)
        self.radio.setStyleSheet(f"font-size: {BODY_PT}pt; min-height: 30px;")
        self.radio.setCursor(Qt.CursorShape.PointingHandCursor)
        group.addButton(self.radio)
        lay.addWidget(self.radio)
        self.caption = sized(label(caption, "caption", wrap=True), 10)
        self.caption.setVisible(False)
        lay.addWidget(self.caption)
        self.extra: QLineEdit | None = None
        self.radio.toggled.connect(self._paint)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._paint(False)

    def add_value_field(self, text: str, placeholder: str) -> QLineEdit:
        self.extra = QLineEdit(text)
        self.extra.setPlaceholderText(placeholder)
        self.extra.setMinimumHeight(40)
        self.extra.setVisible(False)
        self._lay.addWidget(self.extra)
        return self.extra

    def mouseReleaseEvent(self, e: Any) -> None:
        self.radio.setChecked(True)
        super().mouseReleaseEvent(e)

    def _paint(self, on: bool) -> None:
        self.caption.setVisible(on and bool(self.caption.text()))
        if self.extra is not None:
            self.extra.setVisible(on)
        border = theme.color("accent") if on else theme.color("stroke")
        bg = theme.color("accent_tint") if on else theme.color("card")
        self.setStyleSheet(
            f"ChoiceCard {{ border: 1px solid {border}; border-radius: 11px; background: {bg}; }}"
        )


class FocusCase(ReconCaseDetails):
    """The case in the middle of the screen: values, the question, the reason."""

    options: list[dict[str, Any]] = []  # noqa: RUF012 - replaced per case
    cards: dict[str, ChoiceCard] = {}  # noqa: RUF012

    def __init__(self, ctl: ReconController) -> None:
        super().__init__(ctl)
        self.group: QButtonGroup | None = None
        self.lay.setContentsMargins(28, 18, 28, 8)
        self.lay.setSpacing(12)

    def show_empty(self) -> None:
        clear_layout(self.lay)
        self.case = None
        self.options = []
        self.cards = {}
        done = sized(label(tr("focus.all_done"), "title", wrap=True), 16, True)
        done.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint = sized(label(tr("focus.all_done_text"), "muted", wrap=True), BODY_PT)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lay.addStretch(1)
        self.lay.addWidget(done)
        self.lay.addWidget(hint)
        self.lay.addStretch(1)

    # ------------------------------------------------------------------ building
    def show_case(self, case: Case) -> None:
        clear_layout(self.lay)
        self.case = case
        self.value, self.target, self.choice = None, None, None
        specs = self.ctl.specs()
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(Badge(tr(f"focus.state.{case.state}"), STATE_TONE.get(case.state, "info")))
        who = case.employee_key or (tr("ops.res.row", row=case.row) if case.row is not None else "")
        where = tr(case.category) + (f" · {tr('focus.employee', ref=who)}" if who else "")
        top.addWidget(sized(label(where, "muted"), 10))
        top.addStretch(1)
        self.lay.addLayout(top)
        self.lay.addWidget(sized(label(self._headline(case), wrap=True), 19, True))
        if case.code not in VALUE_CODES and case.code != "RECON_NOT_IN_SOURCE":
            # these headlines already say it; the others need the full explanation
            self.lay.addWidget(sized(label(self._message(case), "muted", wrap=True), BODY_PT))

        lines = self._lines(case, specs)
        if lines:
            grid = QGridLayout()
            grid.setSpacing(12)
            tones: dict[str, str] = {}
            cols = 2 if len(lines) != 3 else 3
            for i, (role, column, row, value, group) in enumerate(lines):
                spec = specs.get(role)
                card = Card(padding=16, spacing=2)
                card.setProperty("focus_value", role)
                head = QHBoxLayout()
                head.addWidget(sized(label(spec.name if spec else role, wrap=True), 11.5, True), 1)
                if spec is not None:
                    facts = tr(f"rec.owner.{spec.owner}")
                    if spec.as_of:
                        facts += " · " + tr("focus.data_of", date=spec.as_of)
                    head.addWidget(sized(label(facts, "caption"), 9.5))
                card.lay.addLayout(head)
                tone = None
                if group is not None:
                    tone = tones.setdefault(group, VALUE_TONES[len(tones) % len(VALUE_TONES)])
                big = sized(
                    label(value if value != "" else "—", wrap=True),
                    22 if len(value) <= 14 else 13,
                    True,
                    tone,
                )
                big.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                big.setProperty("focus_value_text", role)
                card.lay.addWidget(big)
                place = []
                if column:
                    place.append(tr("focus.column", column=column))
                if row not in (None, ""):
                    place.append(tr("recon.match.row", row=row))
                if place:
                    card.lay.addWidget(sized(label(" · ".join(place), "caption", wrap=True), 10))
                grid.addWidget(card, i // cols, i % cols)
            self.lay.addLayout(grid)
        notes = [self._why(case)]
        as_of = case.params.get("as_of") or case.params.get("as_of_all")
        if isinstance(as_of, dict) and len(set(as_of.values())) > 1:
            notes.append(tr("recon.rev.snapshots_differ"))
        if case.params.get("hint"):
            notes.append(tr(f"recon.rev.hint.{case.params['hint']}", ref=case.params.get("hint_key", "")))
        for text in (n for n in notes if n):
            self.lay.addWidget(sized(label(text, "caption", wrap=True), 10))

        self._question(case, specs)
        if case.state != CaseState.CLOSED:
            follow = QWidget()
            fl = QVBoxLayout(follow)
            fl.setContentsMargins(0, 0, 0, 0)
            outer, self.lay = self.lay, fl  # the shared builders add to self.lay
            try:
                self._follow_up(case)
            finally:
                self.lay = outer
            summary = " · ".join(x for x in (case.assignee, case.due_date) if x)
            self.lay.addWidget(Expander(tr("focus.follow_up"), follow, expanded=False, summary=summary))
        hist = QWidget()
        hl = QVBoxLayout(hist)
        hl.setContentsMargins(0, 0, 0, 0)
        outer, self.lay = self.lay, hl
        try:
            self._history(case, specs)
        finally:
            self.lay = outer
        n = len(self.ctl.store.decisions(case.id))
        self.lay.addWidget(Expander(tr("ops.res.history", n=n), hist, expanded=False))
        self.lay.addStretch(1)
        motion.fade_in(self.host, motion.FAST)

    def _headline(self, case: Case) -> str:
        if case.code == "RECON_AMOUNT_MISMATCH":
            return tr(
                "focus.head.amount",
                field=field_label(case.column),
                difference=case.params.get("difference", ""),
            )
        if case.code in VALUE_CODES:
            return tr("focus.head.differs", field=field_label(case.column))
        if case.code == "RECON_NOT_IN_SOURCE":
            return tr("focus.head.missing", source=self.ctl.role_label(case.role))
        if case.code == "RECON_IDENTITY_CONFLICT":
            return tr("focus.head.identity")
        return tr(f"code.{case.code}")

    # ------------------------------------------------------------------ the question
    def _question(self, case: Case, specs: dict[str, Any]) -> None:
        self.options = self._options(case, specs)
        self.cards = {}
        self.group = QButtonGroup(self)
        if not self.options:
            if case.state == CaseState.CLOSED:
                self.lay.addWidget(sized(label(tr("ops.res.closed_note"), "caption", wrap=True), 10))
            return
        if case.state == CaseState.PROPOSED:
            what = case.proposed_value or action_label(case)
            target = self.ctl.role_label(case.target_role) if case.target_role else ""
            text = tr("focus.proposed", what=f"{target}: {what}" if target else what)
            self.lay.addWidget(sized(label(text, wrap=True), BODY_PT, True))
        elif case.resolved:
            done = conclusion_label(case) or tr(f"state.{case.state}")
            self.lay.addWidget(sized(label(tr("focus.decided", what=done), wrap=True), BODY_PT, True))
        self.lay.addWidget(sized(label(self._ask(case)), 13, True))
        wide = [o for o in self.options if o.get("wide")]
        narrow = [o for o in self.options if not o.get("wide")]
        for o in wide:
            self.lay.addWidget(self._card(o))
        if narrow:
            grid = QGridLayout()
            grid.setSpacing(8)
            cols = min(len(narrow), 3)
            for i, o in enumerate(narrow):
                grid.addWidget(self._card(o), i // cols, i % cols)
            self.lay.addLayout(grid)
        current = self._current_key(case)
        if current in self.cards:
            self.cards[current].radio.setChecked(True)
        self.reason = QLineEdit()
        self.reason.setPlaceholderText(tr("focus.reason_placeholder"))
        self.reason.setMinimumHeight(42)
        self.reason.setStyleSheet(f"font-size: {BODY_PT}pt;")
        self.lay.addWidget(sized(label(tr("focus.reason")), BODY_PT, True))
        self.lay.addWidget(self.reason)

    def _card(self, o: dict[str, Any]) -> ChoiceCard:
        assert self.group is not None
        card = ChoiceCard(o["key"], o["label"], o.get("caption", ""), self.group)
        if o.get("ask_value"):
            o["field"] = card.add_value_field(o.get("value") or "", tr(f"recon.rev.value.{o['ask_value']}"))
        self.cards[o["key"]] = card
        return card

    def _ask(self, case: Case) -> str:
        if case.state == CaseState.PROPOSED:
            return tr("focus.ask.accept")
        if case.resolved:
            return tr("focus.ask.decided")
        if case.code in VALUE_CODES:
            return tr("focus.ask.which")
        if case.code == "RECON_IDENTITY_CONFLICT":
            return tr("focus.ask.same_person")
        if case.code == "RECON_DUPLICATE_ID":
            return tr("ops.res.keep_which")
        return tr("focus.ask.what")

    def _current_key(self, case: Case) -> str:
        if case.state == CaseState.UNDER_REVIEW:
            return "ask"
        return ""

    def _options(self, case: Case, specs: dict[str, Any]) -> list[dict[str, Any]]:
        if case.state == CaseState.CLOSED:
            return []
        name = self.ctl.role_label
        ask = {
            "key": "ask",
            "label": tr("focus.opt.ask"),
            "caption": tr("focus.cap.ask"),
            "action": Action.REVIEW,
        }
        if case.state == CaseState.PROPOSED:
            return [
                {
                    "key": "accept",
                    "label": tr("focus.opt.accept"),
                    "caption": self._next(case, specs),
                    "action": Action.ACCEPT,
                    "wide": True,
                },
                {
                    "key": "reject",
                    "label": tr("focus.opt.reject"),
                    "caption": tr("focus.cap.reject"),
                    "action": Action.REJECT,
                },
                ask,
            ]
        if case.resolved:
            return [
                {
                    "key": "reopen",
                    "label": tr("focus.opt.reopen"),
                    "caption": tr("focus.cap.reopen"),
                    "action": Action.REOPEN,
                }
            ]
        out: list[dict[str, Any]] = []
        values = case.params.get("values") if isinstance(case.params.get("values"), dict) else None
        if case.code in VALUE_CODES and values:
            roles = [r for r in values if r in specs]
            kind = field_kind(case.column) or "text"
            if len(roles) == 2:
                for right, other in ((roles[0], roles[1]), (roles[1], roles[0])):
                    out.append(
                        {
                            "key": f"right:{right}",
                            "label": tr("focus.opt.right", source=name(right), value=values[right]),
                            "caption": tr(f"recon.rev.next.{specs[other].owner}", source=name(other)),
                            "action": Action.PROPOSE,
                            "kw": {"target_role": other, "value": str(values[right])},
                            "wide": True,
                        }
                    )
            else:
                for target in roles:
                    others = Counter(str(v) for r, v in values.items() if r != target and v is not None)
                    out.append(
                        {
                            "key": f"change:{target}",
                            "label": tr("focus.opt.change", source=name(target), value=values[target]),
                            "caption": tr(f"recon.rev.next.{specs[target].owner}", source=name(target)),
                            "action": Action.PROPOSE,
                            "kw": {"target_role": target},
                            "ask_value": kind,
                            "value": others.most_common(1)[0][0] if others else "",
                            "wide": True,
                        }
                    )
            out.append(
                {
                    "key": "both",
                    "label": tr("focus.opt.both"),
                    "caption": tr("focus.cap.both"),
                    "action": Action.CONFIRM,
                    "kw": {"resolution": "both_valid"},
                }
            )
        elif case.code == "RECON_NOT_IN_SOURCE":
            out.append(
                {
                    "key": "add",
                    "label": tr("recon.rev.opt.add_to_source", source=name(case.role)),
                    "caption": tr("recon.rev.next.add_to_source", source=name(case.role)),
                    "action": Action.PROPOSE,
                    "kw": {"resolution": "add_to_source"},
                    "wide": True,
                }
            )
            out.append(
                {
                    "key": "remove",
                    "label": tr("recon.rev.opt.remove_from_sources"),
                    "caption": tr("recon.rev.next.remove_from_sources"),
                    "action": Action.PROPOSE,
                    "kw": {"resolution": "remove_from_sources"},
                }
            )
            out.append(
                {
                    "key": "expected",
                    "label": tr("focus.opt.expected"),
                    "caption": tr("focus.cap.expected"),
                    "action": Action.CONFIRM,
                    "kw": {"resolution": "expected"},
                }
            )
        elif case.code == "RECON_IDENTITY_CONFLICT":
            if case.params.get("linkable"):
                out.append(
                    {
                        "key": "link",
                        "label": tr("recon.rev.opt.link"),
                        "caption": tr("recon.rev.next.link"),
                        "action": Action.PROPOSE,
                        "kw": {"resolution": "link"},
                        "wide": True,
                    }
                )
            out.append(
                {
                    "key": "separate",
                    "label": tr("recon.rev.opt.separate"),
                    "caption": tr("recon.rev.next.separate"),
                    "action": Action.PROPOSE,
                    "kw": {"resolution": "separate"},
                    "wide": True,
                }
            )
        elif case.correction == Correction.RETAIN:
            owner = specs[case.role].owner if case.role in specs else "internal"
            for r in case.rows:
                out.append(
                    {
                        "key": f"keep:{r}",
                        "label": tr("focus.opt.keep", row=r, summary=self._row_summary(case.role, r)),
                        "caption": tr(f"recon.rev.next.{owner}", source=name(case.role)),
                        "action": Action.PROPOSE,
                        "kw": {"retain_row": r},
                        "wide": True,
                    }
                )
        elif case.code == "RECON_MISSING_IDENTIFIER":
            owner = specs[case.role].owner if case.role in specs else "internal"
            out.append(
                {
                    "key": "set",
                    "label": tr("focus.opt.set_id"),
                    "caption": tr(f"recon.rev.next.{owner}", source=name(case.role)),
                    "action": Action.PROPOSE,
                    "kw": {},
                    "ask_value": "id",
                    "wide": True,
                }
            )
        else:
            out.append(
                {
                    "key": "fine",
                    "label": tr("focus.opt.fine"),
                    "caption": tr("focus.cap.fine"),
                    "action": Action.CONFIRM,
                    "kw": {"resolution": "no_change"},
                }
            )
        out.append(ask)
        return out

    def _next(self, case: Case, specs: dict[str, Any]) -> str:
        if case.resolution in ("add_to_source", "remove_from_sources", "link", "separate"):
            return tr(f"recon.rev.next.{case.resolution}", source=self.ctl.role_label(case.role))
        target = case.target_role or case.role
        if target in specs:
            return tr(f"recon.rev.next.{specs[target].owner}", source=specs[target].name)
        return ""

    # ------------------------------------------------------------------ saving
    def chosen(self) -> dict[str, Any] | None:
        return next((o for o in self.options if self.cards[o["key"]].radio.isChecked()), None)

    def save(self, action: Action | None = None) -> bool:
        """Record the chosen answer (or ``action`` from the More menu). True when something was recorded."""
        case = self.case
        if case is None:
            return False
        kw: dict[str, Any] = {}
        if action is None:
            o = self.chosen()
            if o is None:
                toast(self, tr("focus.choose_first"), "review")
                return False
            action = o["action"]
            kw = dict(o.get("kw", {}))
            if o.get("field") is not None:
                kw["value"] = o["field"].text()
        reason = self.reason.text() if self.options else ""
        try:
            after = self.ctl.recon.decide(
                case.id, action, case.version, reason, self.ctl.reviewer(), datasets=self.ctl.datasets, **kw
            )
        except StaleVersionError:
            toast(self, tr("err.ops_stale_case"), "review")
            self.decided.emit(case.id)
            return False
        except C.DecisionError as exc:
            toast(self, exc.user_message(), "error")
            if exc.key == "err.ops_reason_required" and self.options:
                self.reason.setFocus()
            return False
        except Exception as exc:  # pragma: no cover - shown to the user, never hidden
            toast(self, error_text(exc), "error")
            return False
        if after.version == case.version:
            return False
        note = tr("focus.saved", state=tr(f"focus.state.{after.state}"))
        if after.code == "RECON_IDENTITY_CONFLICT" and after.state == CaseState.ACCEPTED:
            note = tr("recon.rev.rerun_needed")
        toast(self, note, "success")
        self.decided.emit(case.id)
        return True


class FocusReview(QWidget):
    open_stage = Signal(str)
    show_list = Signal()

    FILTERS = ("open", "critical", "other", "waiting", "done")

    def __init__(self, ctl: ReconController) -> None:
        super().__init__()
        self.ctl = ctl
        self.cases: list[Case] = []
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        rail = QWidget()
        rail.setFixedWidth(300)
        rl = QVBoxLayout(rail)
        rl.setContentsMargins(0, 4, 12, 0)
        rl.setSpacing(8)
        head = QHBoxLayout()
        self.rail_title = sized(label(tr("focus.queue"), "subtitle"), 12, True)
        head.addWidget(self.rail_title, 1)
        self.rail_count = sized(label("", "muted"), BODY_PT)
        head.addWidget(self.rail_count)
        rl.addLayout(head)
        self.filter = Segmented()
        for key in ("open", "critical", "other"):
            self.filter.add(key, tr(f"focus.flt.{key}"))
        self.filter.changed.connect(lambda _k: self._fill())
        rl.addWidget(self.filter)
        self.more_filter = button(tr("focus.flt.more"), "link", on_click=self._more_filters)
        rl.addWidget(self.more_filter, 0, Qt.AlignmentFlag.AlignLeft)
        self.queue = QListWidget()
        self.queue.setProperty("surface", "plain")
        self.queue.setWordWrap(True)
        self.queue.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.queue.setStyleSheet(
            f"QListWidget {{ font-size: 10.5pt; }} QListWidget::item {{ padding: 8px 10px; border-radius: 10px; }}"
            f" QListWidget::item:selected {{ background: {theme.color('nav_selected')}; color: {theme.color('text')};"
            f" border: 1px solid {theme.color('accent')}; }}"
        )
        self.queue.currentRowChanged.connect(self._picked)
        rl.addWidget(self.queue, 1)
        self.progress = sized(label("", "caption", wrap=True), 10)
        rl.addWidget(self.progress)
        row.addWidget(rail)

        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        self.details = FocusCase(ctl)
        self.details.decided.connect(self._after)
        self.details.open_stage.connect(self.open_stage)
        frame = QFrame()
        frame.setProperty("surface", "card")
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        fl.addWidget(self.details, 1)
        bar = QHBoxLayout()
        bar.setContentsMargins(24, 12, 24, 14)
        bar.setSpacing(10)
        self.skip_btn = button(tr("focus.skip"), "ghost", on_click=self.skip)
        self.more_btn = button(tr("focus.more"), "ghost", "chevron_down", on_click=self._more)
        self.note = sized(label("", "caption", wrap=True), 9.5)
        self.note.setAlignment(Qt.AlignmentFlag.AlignTrailing | Qt.AlignmentFlag.AlignVCenter)
        self.save_btn = button(tr("focus.save_next"), "primary", on_click=self.save)
        self.save_btn.setProperty("focus_action", "save")
        for b in (self.skip_btn, self.more_btn, self.save_btn):
            b.setMinimumHeight(44)
            b.setStyleSheet(f"font-size: {BODY_PT}pt; min-height: 44px; padding: 0 18px;")
        bar.addWidget(self.skip_btn)
        bar.addWidget(self.more_btn)
        bar.addWidget(self.note, 1)
        bar.addWidget(self.save_btn)
        fl.addLayout(bar)
        main.addWidget(frame, 1)
        row.addLayout(main, 1)
        self._mode = "open"

    # ------------------------------------------------------------------ queue
    def refresh(self, select: str | None = None) -> None:
        op = self.ctl.op
        if op is None:
            return
        self.cases = self.ctl.recon.cases_for(op)
        self._fill(select or (self.details.case.id if self.details.case else None))

    def _listed(self) -> list[Case]:
        key = self.filter.current() or "open"
        if self._mode in ("waiting", "done"):
            key = self._mode
        tests = {
            "open": lambda c: c.outstanding,
            "critical": lambda c: c.outstanding and c.critical,
            "other": lambda c: c.outstanding and not c.critical,
            "waiting": lambda c: c.state == CaseState.PROPOSED,
            "done": lambda c: c.resolved and c.state != CaseState.CLOSED,
        }
        # what waits for acceptance comes first: it is one step from done
        listed = [c for c in self.cases if tests[key](c)]
        return sorted(listed, key=lambda c: (c.state != CaseState.PROPOSED, not c.critical))

    def _fill(self, select: str | None = None) -> None:
        listed = self._listed()
        specs = self.ctl.specs()
        open_n = sum(1 for c in self.cases if c.outstanding)
        crit = sum(1 for c in self.cases if c.outstanding and c.critical)
        done = sum(1 for c in self.cases if c.resolved and c.state != CaseState.CLOSED)
        for key, n in (("open", open_n), ("critical", crit), ("other", open_n - crit)):
            b = self.filter.buttons[key]
            b.setText(f"{tr(f'focus.flt.{key}')} {n:,}")
            b.setMinimumWidth(0)
        self.rail_title.setText(tr("focus.queue" if self._mode == "open" else f"focus.flt.{self._mode}"))
        self.rail_count.setText(f"{len(listed):,}")
        self.progress.setText(tr("focus.progress", done=done, open=open_n))
        self.queue.blockSignals(True)
        self.queue.clear()
        for c in listed[:500]:
            who = c.employee_key or (tr("ops.res.row", row=c.row) if c.row is not None else "")
            second = " · ".join(
                x for x in (tr("focus.employee", ref=who) if who else "", self._short(c, specs)) if x
            )
            mark = tr("focus.mark.waiting") + "  " if c.state == CaseState.PROPOSED else ""
            item = QListWidgetItem(f"{mark}{tr(f'code.{c.code}')}\n{second}")
            item.setData(Qt.ItemDataRole.UserRole, c.id)
            item.setSizeHint(QSize(0, 58))
            self.queue.addItem(item)
        self.queue.blockSignals(False)
        ids = [c.id for c in listed[:500]]
        row = ids.index(select) if select in ids else (0 if ids else -1)
        if row >= 0:
            self.queue.setCurrentRow(row)
            self._picked(row)
        else:
            self.details.show_empty()
            self._bar(None)

    def _short(self, c: Case, specs: dict[str, Any]) -> str:
        if c.code == "RECON_AMOUNT_MISMATCH":
            return tr("focus.apart", difference=c.params.get("difference", ""))
        if c.code in VALUE_CODES:
            return field_label(c.column)
        if c.code.startswith("RECON_NOT_IN_SOURCE"):
            return specs[c.role].name if c.role in specs else ""
        text = values_text(c, specs)
        return text if len(text) <= 40 else ""

    def _picked(self, row: int) -> None:
        item = self.queue.item(row) if row >= 0 else None
        if item is None:
            return
        case_id = item.data(Qt.ItemDataRole.UserRole)
        case = next((c for c in self.cases if c.id == case_id), None)
        if case is None:
            return
        shown = self.details.case
        if shown is None or shown.id != case.id or shown.version != case.version:
            self.details.show_case(case)
        self._bar(case)

    def _bar(self, case: Case | None) -> None:
        active = case is not None and bool(self.details.options)
        self.save_btn.setEnabled(active)
        self.skip_btn.setEnabled(self.queue.count() > 1)
        self.more_btn.setEnabled(case is not None and case.state != CaseState.CLOSED)
        who = self.ctl.reviewer() or tr("ops.res.no_label")
        self.note.setText(tr("focus.note", who=who) if case is not None else "")

    # ------------------------------------------------------------------ actions
    def save(self) -> None:
        self.details.save()

    def skip(self) -> None:
        n = self.queue.count()
        if n > 1:
            self.queue.setCurrentRow((self.queue.currentRow() + 1) % n)

    def _after(self, case_id: str) -> None:
        """A decision was recorded: the case leaves the queue and the next one opens."""
        row = self.queue.currentRow()
        self.ctl.notify()
        self.cases = self.ctl.recon.cases_for(self.ctl.op) if self.ctl.op is not None else []
        listed = [c.id for c in self._listed()[:500]]
        if case_id in listed:
            nxt: str | None = case_id  # still listed (for example now waiting for acceptance)
        else:
            nxt = listed[min(row, len(listed) - 1)] if listed else None
        self.details.case = None
        self._fill(nxt)

    def _more_filters(self) -> None:
        menu = QMenu(self)
        for key in ("open", "waiting", "done"):
            menu.addAction(tr(f"focus.flt.{key}_all"), partial(self._set_mode, key))
        menu.addSeparator()
        menu.addAction(tr("focus.flt.list"), self.show_list.emit)
        menu.exec(self.more_filter.mapToGlobal(self.more_filter.rect().bottomLeft()))

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        self.filter.setVisible(mode == "open")
        self.details.case = None
        self._fill()

    def _more(self) -> None:
        case = self.details.case
        if case is None:
            return
        menu = QMenu(self)
        if case.outstanding and case.state != CaseState.PROPOSED:
            menu.addAction(tr("focus.more.defer"), lambda: self.details.save(Action.DEFER))
            if not case.critical:
                menu.addAction(tr("focus.more.exception"), lambda: self.details.save(Action.EXCEPTION))
        if (
            case.code in EQUIVALENCE_CODES
            and case.outstanding
            and len({v for v in case_values(case).values() if v}) >= 2
        ):
            menu.addAction(tr("recon.act.equivalent"), self.details._equivalent)
        if case.code in ("RECON_MAPPING_SUSPECT", "RECON_UNPARSED_VALUES"):
            menu.addAction(tr("recon.go.sources"), lambda: self.open_stage.emit("sources"))
        menu.addAction(tr("focus.flt.list"), self.show_list.emit)
        menu.exec(self.more_btn.mapToGlobal(self.more_btn.rect().topLeft()))


class ReviewStage(QWidget):
    """Review: one case at a time by default, the table as "List"."""

    open_stage = Signal(str)

    def __init__(self, ctl: ReconController) -> None:
        super().__init__()
        self.ctl = ctl
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.addStretch(1)
        self.mode = Segmented()
        self.mode.add("focus", tr("focus.view.focus"))
        self.mode.add("list", tr("focus.view.list"))
        self.mode.changed.connect(self.set_mode)
        top.addWidget(self.mode)
        lay.addLayout(top)
        self.stack = QStackedWidget()
        self.focus = FocusReview(ctl)
        self.list = ListReview(ctl)
        self.stack.addWidget(self.focus)
        self.stack.addWidget(self.list)
        lay.addWidget(self.stack, 1)
        self.focus.open_stage.connect(self.open_stage)
        self.list.open_stage.connect(self.open_stage)
        self.focus.show_list.connect(lambda: self.set_mode("list"))

    @property
    def details(self) -> Any:
        """The case panel of the view that is on screen."""
        return self.focus.details if self.current_mode() == "focus" else self.list.details

    def current_mode(self) -> str:
        return "focus" if self.stack.currentWidget() is self.focus else "list"

    def set_mode(self, mode: str) -> None:
        self.mode.set_current(mode)
        self.stack.setCurrentWidget(self.focus if mode == "focus" else self.list)
        self.refresh()

    def refresh(self, select: str | None = None) -> None:
        if self.current_mode() == "focus":
            self.focus.refresh(select)
        else:
            self.list.refresh(select)

    def show_only(self, ids: list[str]) -> None:
        """Cases named by the checklist or the inbox: one opens in place, several are pinned in the list."""
        if len(ids) == 1 and self.current_mode() == "focus":
            self.focus._mode = "open"
            self.focus.refresh(ids[0])
            if self.focus.details.case is not None and self.focus.details.case.id == ids[0]:
                return
        if self.current_mode() != "list":
            self.mode.set_current("list")
            self.stack.setCurrentWidget(self.list)
            self.list.refresh()
        self.list.show_only(ids)

    def __getattr__(self, name: str) -> Any:
        # the table view's parts (model, details, filters, search, pin bar) under their earlier names
        lst = self.__dict__.get("list")
        if lst is None or name.startswith("__"):
            raise AttributeError(name)
        return getattr(lst, name)
