"""Review, one case at a time (the default view of the Review stage).

The employee, the issue in one line, the key values, and the answers. Nothing is chosen in advance and
the save button stays off until the reviewer picks an answer; its consequence appears under the choice.
Where each value comes from, the note, follow-up, history and the queue of cases open only on request.
The table view stays available as "List"; both views record decisions through ``ReconcileService.decide``.
"""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
from functools import partial
from typing import Any

from PySide6.QtCore import QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QProgressBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hrflow.i18n import is_rtl, tr
from hrflow.operations import cases as C
from hrflow.operations.model import Action, Case, CaseState, Correction
from hrflow.operations.store import StaleVersionError
from hrflow.reconcile.package import action_label, case_values, conclusion_label, field_label, values_text
from hrflow.reconcile.schema import norm_text
from hrflow.reconcile.service import field_kind
from hrflow.ui import motion, theme
from hrflow.ui.components import Card, Expander, FieldMessage, Segmented, StatusChip, button, label, toast
from hrflow.ui.decision import DecisionPreview, Seal, Source, seal_box
from hrflow.ui.guards import RingRadio
from hrflow.ui.ops_common import clear_layout, error_text
from hrflow.ui.ops_resolve import VALUE_ERRORS
from hrflow.ui.recon_common import VALUE_TONES, ReconController
from hrflow.ui.recon_review import EQUIVALENCE_CODES, MISMATCH_CODES, ListReview, ReconCaseDetails
from hrflow.validation.values import parse_decimal

BODY_PT = 12  # the smallest size for anything that must be read
VALUE_CODES = MISMATCH_CODES - {"RECON_AMOUNT_RULE_MISMATCH", "RECON_STATUS_TIMING"}


def amount_text(text: str) -> str:
    """An amount as the prototype writes it (2,400 SAR): digits grouped, the value itself unchanged."""
    d = parse_decimal(text)
    return f"{d:,f} {tr('unit.sar')}" if d is not None else text


AMOUNT_CODES = {"RECON_AMOUNT_MISMATCH", "RECON_AMOUNT_RULE_MISMATCH"}
SOURCE_HUES = ("sec", "iris", "gold", "sec", "iris", "gold")  # employees, payroll, attendance threads


def source_tone(role: str) -> str:
    n = int(role[1:]) - 1 if role[1:].isdigit() else 0
    return SOURCE_HUES[n % len(SOURCE_HUES)]


def source_rule(role: str) -> QWidget:
    """The source's knot (a small diamond in its thread colour) before its name: the same colour for
    the same file everywhere (prototype .comparevals)."""
    from hrflow.ui.page import Knot

    dot = Knot(source_tone(role), 8)
    dot.setProperty("source_rule", role)
    return dot


def difference_sentence(lines: list[tuple[str, str, Any, str, str | None]], specs: dict[str, Any]) -> str:
    """A plain statement of the difference ("X is higher by 1,000"), never a judgement of which is right."""
    from hrflow.utils.text import isolate

    nums: dict[str, Decimal] = {}
    for role, _col, _row, value, _g in lines:
        d = parse_decimal(value) if value else None
        if d is not None:
            nums[role] = d
    if len(nums) < 2 or len(set(nums.values())) != 2:
        return ""
    hi, lo = max(nums.values()), min(nums.values())
    higher = [r for r, v in nums.items() if v == hi]
    lower = [r for r, v in nums.items() if v == lo]
    sep = "، " if is_rtl() else ", "
    left, right = ("«", "»") if is_rtl() else ("\u201c", "\u201d")

    def names(roles: list[str]) -> str:
        return sep.join(f"{left}{specs[r].name}{right}" for r in roles if r in specs)

    diff = hi - lo
    text = f"{diff:,.2f}" if diff != diff.to_integral_value() else f"{int(diff):,}"
    return tr("focus.diff.higher", higher=names(higher), lower=names(lower), diff=isolate(text))


def sized(lab: Any, pt: float, bold: bool = False, tone: str | None = None) -> Any:
    css = f"font-size: {theme.pt(pt)}pt;" + (" font-weight: 600;" if bold else "")
    if tone:
        css += f" color: {theme.ink(tone)};"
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
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(4)
        self.radio = RingRadio(text)
        self.radio.setStyleSheet(f"font-size: {theme.pt(BODY_PT + 0.5)}pt; min-height: 34px;")
        self.radio.setCursor(Qt.CursorShape.PointingHandCursor)
        group.addButton(self.radio)
        lay.addWidget(self.radio)
        self.caption = sized(label(caption, "muted", wrap=True), 11)
        self.caption.setVisible(False)
        lay.addWidget(self.caption)
        self.extra: QLineEdit | None = None
        self.message = FieldMessage()
        self.radio.toggled.connect(self._paint)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._paint(False)

    def add_value_field(self, text: str, placeholder: str) -> QLineEdit:
        self.extra = QLineEdit(text)
        self.extra.setPlaceholderText(placeholder)
        self.extra.setMinimumHeight(40)
        self.extra.setVisible(False)
        self._lay.addWidget(self.extra)
        self._lay.addWidget(self.message)
        return self.extra

    def mouseReleaseEvent(self, e: Any) -> None:
        self.radio.setChecked(True)
        super().mouseReleaseEvent(e)

    def _paint(self, on: bool) -> None:
        self.caption.setVisible(on and bool(self.caption.text()))
        if self.extra is not None:
            self.extra.setVisible(on)
        if not on:
            self.message.hide_message()
        bg = theme.color("tint") if on else "transparent"
        self.setStyleSheet(
            f"ChoiceCard {{ border: none; border-bottom: 1px solid {theme.color('line')}; border-radius: 0;"
            f" background: {bg}; }}"
        )


class FocusCase(ReconCaseDetails):
    """The case in the middle of the screen: values, the question, the reason."""

    chosen_changed = Signal()
    reason_box: QWidget | None = None
    options: list[dict[str, Any]] = []  # noqa: RUF012 - replaced per case
    cards: dict[str, ChoiceCard] = {}  # noqa: RUF012

    def __init__(self, ctl: ReconController) -> None:
        super().__init__(ctl)
        self.group: QButtonGroup | None = None
        self.lay.setContentsMargins(4, 8, 4, 8)
        self.lay.setSpacing(18)
        self._keep_view = False  # the next show_case re-draws the same case where the reviewer was
        self._details_open = False

    def remember_view(self) -> None:
        """Keep the scroll position and the open Details for the next draw of this case (a follow-up)."""
        self._keep_view = True
        box = getattr(self, "details_box", None)
        try:
            self._details_open = bool(box is not None and box.is_expanded())
        except RuntimeError:  # the box of an earlier case
            self._details_open = False

    def _to_top(self) -> None:
        # a new case starts at its name, its critical tag and its values; it never opens where the
        # previous one was scrolled to (that hid the values the decision is about)
        motion.stop_scroll(self)  # a glide to the last case's reason would carry the new one down
        bar = self.verticalScrollBar()
        bar.setValue(0)
        QTimer.singleShot(0, self, lambda: bar.setValue(0))

    def show_empty(self) -> None:
        clear_layout(self.lay)
        self.case = None
        self.options = []
        self._sealed: str | None = None
        self.preview: DecisionPreview | None = None
        self._preview_roles: list[str] = []
        self.seal: Seal | None = None
        self.cards = {}
        done = sized(label(tr("focus.all_done"), "title", wrap=True), 16, True)
        done.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint = sized(label(tr("focus.all_done_text"), "muted", wrap=True), BODY_PT)
        self.reason_box = None
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lay.addStretch(1)
        self.lay.addWidget(done)
        self.lay.addWidget(hint)
        self.lay.addStretch(1)

    # ------------------------------------------------------------------ building
    def show_case(self, case: Case) -> None:
        keep, self._keep_view = self._keep_view, False
        position = self.verticalScrollBar().value()
        # the old answers are about to be deleted; if one had the focus, Qt would hand it to the
        # first new answer as if Tab was pressed, drawing the keyboard ring there: it looked chosen
        focused = QApplication.focusWidget()
        if focused is not None and self.isAncestorOf(focused):
            self.setFocus(Qt.FocusReason.OtherFocusReason)
        clear_layout(self.lay)
        self.case = case
        self.value, self.target, self.choice = None, None, None
        specs = self.ctl.specs()
        self.reason_box = None
        rows = self._rows_of(case)
        who = case.employee_key or (tr("ops.res.row", row=case.row) if case.row is not None else "")
        person = self._person(rows, specs)
        from hrflow.ui.page import Eyeline

        root = self.lay
        eyebrow = [who] if who else []
        self.eyeline = Eyeline(" · ".join(eyebrow), "key" if case.critical and case.outstanding else "sec")
        root.addWidget(self.eyeline)
        if case.critical and case.outstanding:
            # said first, not hidden in Details (review finding UX-05)
            crit = StatusChip(tr("focus.critical_tag"), "error")
            crit.setProperty("focus_critical", True)
            row0 = QHBoxLayout()
            row0.addWidget(crit)
            row0.addStretch(1)
            root.addLayout(row0)
        title = person or (tr("focus.employee", ref=who) if who else tr(case.category))
        self.title = label(title)
        self.title.setProperty("role", "record")
        self.title.setWordWrap(True)
        root.addWidget(self.title)
        if person and case.employee_key:
            emp = label(tr("focus.emp_no", ref=case.employee_key), "mono")
            emp.hide()  # the number is on the eyeline
            root.addWidget(emp)
        root.addSpacing(6)
        split = QHBoxLayout()
        split.setSpacing(24)
        left_w = QWidget()
        left = QVBoxLayout(left_w)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(0)
        self.decision_box = QFrame()
        self.decision_box.setProperty("surface", "decision")
        self.decision_box.setProperty("focus_decision_box", True)
        right = QVBoxLayout(self.decision_box)
        right.setContentsMargins(20, 17, 20, 17)
        right.setSpacing(8)
        split.addWidget(left_w, 17)
        split.addWidget(self.decision_box, 9, Qt.AlignmentFlag.AlignTop)
        root.addLayout(split)
        self.lay = left
        head = QHBoxLayout()
        head.setSpacing(12)
        h2 = label(self._headline(case), wrap=True)
        h2.setFont(theme.ui_font(20, QFont.Weight.DemiBold))
        head.addWidget(h2, 1)
        state_word = tr(f"focus.state.{case.state}") if case.state != CaseState.OPEN else tr("state.open")
        self.state_chip = label(state_word, "caption")
        head.addWidget(self.state_chip, 0, Qt.AlignmentFlag.AlignBottom)
        left.addLayout(head)
        left.addSpacing(10)

        lines = self._lines(case, specs)
        # with no values to show, what HRFlow noticed is said on the card, not hidden in Details
        # ("Unreadable values" showed nothing at all, hands-on test)
        said = not lines and case.code not in VALUE_CODES and case.code != "RECON_NOT_IN_SOURCE"
        if said:
            note = self._message(case)
            said = bool(note)
            if said:
                m = sized(label(note, "body", wrap=True), BODY_PT)
                m.setProperty("focus_message", True)
                self.lay.addWidget(m)
        sources: list[str] = []  # where each value comes from: in Details, not beside the value
        money_case = field_kind(case.column) == "amount" or case.code in AMOUNT_CODES
        if lines:
            grid = QGridLayout()
            grid.setSpacing(0)
            tones: dict[str, str] = {}
            cols = 2 if len(lines) != 3 else 3
            lead_side = "right" if is_rtl() else "left"
            for i, (role, column, row, value, group) in enumerate(lines):
                spec = specs.get(role)
                card = Card(padding=13, spacing=4)
                card.setProperty("focus_value", role)
                card.setProperty("surface", "flat")
                rule = f"border-{lead_side}: 1px solid {theme.color('line')};" if i % cols else ""
                card.setObjectName("CompareVal")
                card.setStyleSheet(
                    f"QFrame#CompareVal {{ background: transparent; border: none;"
                    f" border-top: 2px solid {theme.color(source_tone(role))};"
                    f" border-bottom: 1px solid {theme.color('line_hi')}; {rule} border-radius: 0; }}"
                )
                source_name = spec.name if spec else role
                head = QHBoxLayout()
                head.setSpacing(8)
                head.addWidget(source_rule(role), 0, Qt.AlignmentFlag.AlignVCenter)
                head.addWidget(sized(label(source_name, "muted", wrap=True), BODY_PT), 1)
                card.lay.addLayout(head)
                tone = None
                if group is not None:
                    tone = tones.setdefault(group, VALUE_TONES[len(tones) % len(VALUE_TONES)])
                written = amount_text(value) if money_case else value  # 12,000 SAR, never rounded
                big = label(written if written != "" else "—", wrap=True)
                big.setProperty("focus_value_raw", value)
                big.setFont(
                    theme.ui_font(
                        48
                        if len(written) <= 9
                        else 36
                        if len(written) <= 12
                        else 26
                        if len(written) <= 16
                        else 20,
                        QFont.Weight(460),
                    )
                )
                if tone:
                    big.setStyleSheet(f"color: {theme.ink(tone)};")
                big.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                big.setProperty("focus_value_text", role)
                card.lay.addWidget(big)
                meaning = self._meaning(case, column)
                if meaning:
                    cap = sized(label(meaning, "muted", wrap=True), BODY_PT - 0.5)
                    cap.setProperty("focus_meaning", role)
                    card.lay.addWidget(cap)
                place = []
                if spec is not None:
                    place.append(tr(f"rec.owner.{spec.owner}"))
                    if spec.as_of:
                        place.append(tr("focus.data_of", date=spec.as_of))
                if column:
                    place.append(tr("focus.column", column=column))
                if row not in (None, ""):
                    place.append(tr("recon.match.row", row=row))
                if place:
                    sources.append(f"{source_name}: " + " · ".join(place))
                grid.addWidget(card, i // cols, i % cols)
            self.lay.addLayout(grid)
            money = field_kind(case.column) == "amount" or case.code in AMOUNT_CODES
            diff = difference_sentence(lines, specs) if money else ""
            if diff:
                # .reviewimpact: the size of the difference in the exception colour, then the plain sentence
                impact = QFrame()
                impact.setObjectName("ReviewImpact")
                impact.setStyleSheet(
                    f"QFrame#ReviewImpact {{ background: {theme.color('wash')}; border: none;"
                    f" border-bottom: 1px solid {theme.color('line')}; }}"
                )
                il = QHBoxLayout(impact)
                il.setContentsMargins(12, 12, 12, 12)
                il.setSpacing(12)
                amount = case.params.get("difference")
                if amount:
                    from hrflow.ui.dashboard import money as _money

                    try:
                        shown = _money(Decimal(str(amount)))
                    except ArithmeticError:
                        shown = str(amount)
                    big_d = label(f"{shown} {tr('unit.sar')}")
                    big_d.setFont(theme.ui_font(26, QFont.Weight.DemiBold))
                    big_d.setStyleSheet(f"color: {theme.color('key')};")
                    il.addWidget(big_d, 0, Qt.AlignmentFlag.AlignBaseline)
                d = label(diff, "muted", wrap=True)
                d.setProperty("focus_difference", True)
                il.addWidget(d, 1)
                self.lay.addWidget(impact)

        self.preview = None
        self._preview_roles = []
        values = case.params.get("values") if isinstance(case.params.get("values"), dict) else None
        if lines and case.code in VALUE_CODES and values:
            roles = [line[0] for line in lines if line[0] in specs]
            if len(roles) >= 2:
                self.preview = DecisionPreview(self._preview_evidence)
                self.preview.setProperty("focus_preview", True)
                self._preview_roles = roles
                raw = {line[0]: line[3] for line in lines}
                kind_money = field_kind(case.column) == "amount" or case.code in AMOUNT_CODES
                self.preview.set_sources(
                    [
                        Source(r, specs[r].name, source_tone(r), raw.get(r, ""),
                               amount_text(raw.get(r, "")) if kind_money else "")
                        for r in roles
                    ]
                )  # fmt: skip
                self.lay.addWidget(self.preview)

        self.lay = right
        try:
            rh = label(tr("focus.decision_head"))
            rh.setFont(theme.ui_font(20, QFont.Weight.DemiBold))
            head_row = QHBoxLayout()
            head_row.setSpacing(9)
            if self._sealed == case.id:
                # decisionSeal: only after the store recorded the decision for this very case
                self.seal = Seal(32)
                head_row.addWidget(self.seal, 0, Qt.AlignmentFlag.AlignVCenter)
                seal_box(self.decision_box)
            self._sealed = None
            head_row.addWidget(rh, 1)
            right.addLayout(head_row)
            self._question(case, specs)
        finally:
            self.lay = left
        self._preview_state(case)
        if not self.options and case.state != CaseState.CLOSED:
            self.decision_box.hide()

        # ---------------------------------------------------------- Details: everything else, closed by default
        more = QWidget()
        ml = QVBoxLayout(more)
        ml.setContentsMargins(4, 4, 4, 4)
        ml.setSpacing(12)

        def section(text: str) -> None:
            ml.addWidget(sized(label(text, "section"), BODY_PT, True))

        def line(text: str) -> None:
            lab = sized(label(text, "body", wrap=True), BODY_PT)
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lab.setProperty("focus_detail", True)
            ml.addWidget(lab)

        seen = (
            [self._message(case)]
            if case.code not in VALUE_CODES and case.code != "RECON_NOT_IN_SOURCE" and not said
            else []
        )
        seen.append(self._why(case))
        as_of = case.params.get("as_of") or case.params.get("as_of_all")
        if isinstance(as_of, dict) and len(set(as_of.values())) > 1:
            seen.append(tr("recon.rev.snapshots_differ"))
        if case.params.get("hint"):
            seen.append(tr(f"recon.rev.hint.{case.params['hint']}", ref=case.params.get("hint_key", "")))
        if case.critical:
            seen.append(tr("focus.is_critical"))
        seen = [t for t in seen if t]
        if seen:
            section(tr("focus.sec.seen"))
            for t in seen:
                line(t)
        if sources:
            section(tr("focus.sec.sources"))
            for t in sources:
                line(t)
        table = self._record_table(rows, specs)
        if table is not None:
            section(tr("focus.sec.record"))
            ml.addWidget(table)
        if case.state != CaseState.CLOSED:  # the follow-up row carries its own label
            outer, self.lay = self.lay, ml  # the shared builders add to self.lay
            try:
                self._follow_up(case)
            finally:
                self.lay = outer
        outer, self.lay = self.lay, ml
        try:
            self._history(case, specs)
        finally:
            self.lay = outer
        self.details_box = Expander(tr("focus.details"), more, expanded=keep and self._details_open)
        self.details_box.setProperty("focus_details", True)
        self.lay.addSpacing(10)
        self.lay.addWidget(self.details_box)
        self.lay.addStretch(1)
        self.lay = root
        self.lay.addStretch(1)
        if keep:
            motion.stop_scroll(self)
            bar = self.verticalScrollBar()
            QTimer.singleShot(0, self, lambda: bar.setValue(position))
        else:
            self._to_top()
            motion.fade_in(self.host, motion.FAST)

    # ------------------------------------------------------------------ decision preview
    def _group(self, case: Case, text: str) -> str:
        """The comparison key of a value (amounts by number, text by its normal form), as _lines does."""
        if field_kind(case.column) == "amount":
            d = parse_decimal(text)
            return str(d.normalize()) if d is not None else text
        return norm_text(text) or ""

    def _preview_choice(self) -> None:
        """The answer picked (or the value typed) redirects the woven paths to the value it carries."""
        pv, case = getattr(self, "preview", None), self.case
        if pv is None or case is None or case.state == CaseState.PROPOSED or case.resolved:
            return
        o = self.chosen()
        roles = self._preview_roles
        if o is None:
            pv.choose(set())
            return
        key = str(o["key"])
        if key.startswith("right:"):
            role = key.split(":", 1)[1]
            pv.choose({roles.index(role)} if role in roles else set())
        elif key.startswith("change:") and o.get("field") is not None:
            typed = o["field"].text()
            target = key.split(":", 1)[1]
            g = self._group(case, typed)
            same = {
                j for j, s in enumerate(pv.sources) if s.role != target and self._group(case, s.value) == g
            }
            if same:
                pv.choose(same)
            else:
                pv.choose(set(), typed or "—", tr("decision.typed"))
        else:
            pv.choose(set(), tr("decision.no_source"), "")

    def _preview_state(self, case: Case) -> None:
        """A recorded proposal or decision shows the value it carries, marked as recorded."""
        pv = getattr(self, "preview", None)
        if pv is None:
            return
        if case.state != CaseState.PROPOSED and not case.resolved:
            pv.set_state("pending")  # undecided: the preview follows the answer the reviewer picks
            return
        state = "proposed" if case.state == CaseState.PROPOSED else "recorded"
        pv.set_state(state)
        carried = case.proposed_value
        if carried not in (None, ""):
            g = self._group(case, str(carried))
            same = {j for j, s in enumerate(pv.sources) if self._group(case, s.value) == g}
            if same:
                pv.choose(same)
            else:
                pv.choose(set(), str(carried), tr("decision.typed"))

    def _preview_evidence(self, j: int) -> Any:
        from hrflow.ui import probe

        pv, case = getattr(self, "preview", None), self.case
        if pv is None or case is None or j >= len(pv.sources):
            return None
        src = pv.sources[j]
        facts = [(tr("decision.ev.source"), src.name), (tr("decision.ev.value"), src.text or "—")]
        if field_kind(case.column) == "amount" and len(pv.sources) == 2:
            a, b = parse_decimal(pv.sources[j].value), parse_decimal(pv.sources[1 - j].value)
            if a is not None and b is not None:
                from hrflow.ui.plates import signed

                facts.append((tr("decision.ev.difference"), f"{signed(a - b)} {tr('unit.sar')}"))
        if pv.chosen:
            word = tr("decision.ev.carried") if j in pv.chosen else tr("decision.ev.not_carried")
        else:
            word = tr("decision.ev.none")
        facts.append((tr("decision.ev.state"), word))
        return probe.Evidence(title=tr("decision.preview"), lead=src.text or "—", facts=facts)

    def _meaning(self, case: Case, column: str) -> str:
        """What the value is, in the user's words (under each value; review finding UX-06)."""
        if case.code in VALUE_CODES or case.code == "RECON_AMOUNT_MISMATCH":
            return field_label(case.column)
        if case.code == "RECON_AMOUNT_RULE_MISMATCH":
            return column  # "الراتب الأساسي + بدل السكن" or "الأجر المسجل في المنصة"
        return ""

    # ------------------------------------------------------------------ the employee's own rows
    def _rows_of(self, case: Case) -> dict[str, int]:
        """The row of this employee in each source, as recorded by the comparison."""
        out: dict[str, int] = {}
        raw = case.params.get("at")
        at: dict[str, Any] = raw if isinstance(raw, dict) else {}
        for role, r in at.items():
            if isinstance(r, list):
                r = r[0] if r else None
            try:
                out[role] = int(r)
            except (TypeError, ValueError):
                continue
        if case.role and case.row is not None and case.role not in out:
            out[case.role] = case.row
        return out

    def _cell(self, role: str, row: int, column: str) -> str:
        try:
            v = self.ctl.recon.live_value(self.ctl.datasets, role, row, column)
        except Exception:  # a file that is not loaded is simply not shown
            return ""
        return "" if v in (None, "") else str(v)

    def _person(self, rows: dict[str, int], specs: dict[str, Any]) -> str:
        """The employee's name as written in the first loaded file that has one (shown, never stored or matched on)."""
        for role, row in rows.items():
            spec = specs.get(role)
            col = spec.fields.get("name") if spec is not None else None
            if col:
                name = self._cell(role, row, col)
                if name:
                    return name
        return ""

    def _record_table(self, rows: dict[str, int], specs: dict[str, Any]) -> QWidget | None:
        """Every pay amount and field of this employee, one column per file (identity numbers left out)."""
        roles = [r for r in rows if r in specs]
        if not roles:
            return None
        keys: list[tuple[str, str]] = []  # (label, kind:key)
        for role in roles:
            spec = specs[role]
            for k in spec.amounts:
                if (tr(f"rec.amount.{k}"), f"amount:{k}") not in keys:
                    keys.append((tr(f"rec.amount.{k}"), f"amount:{k}"))
            for k in spec.fields:
                if k != "name" and (tr(f"rec.field.{k}"), f"field:{k}") not in keys:
                    keys.append((tr(f"rec.field.{k}"), f"field:{k}"))
        body: list[tuple[str, list[str]]] = []
        for text, key in keys:
            kind, k = key.split(":", 1)
            vals = []
            for role in roles:
                spec = specs[role]
                col = (spec.amounts if kind == "amount" else spec.fields).get(k)
                vals.append(self._cell(role, rows[role], col) if col else "")
            if any(vals):
                body.append((text, vals))
        if not body:
            return None
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(8)
        grid.addWidget(sized(label(tr("focus.col.item"), "muted"), BODY_PT - 0.5), 0, 0)
        for j, role in enumerate(roles, start=1):
            grid.addWidget(sized(label(specs[role].name, "muted", wrap=True), BODY_PT - 0.5), 0, j)
        for i, (text, vals) in enumerate(body[:16], start=1):
            grid.addWidget(sized(label(text), BODY_PT), i, 0)
            for j, v in enumerate(vals, start=1):
                cell = sized(label(v or "—"), BODY_PT)
                cell.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                grid.addWidget(cell, i, j)
        grid.setColumnStretch(len(roles) + 1, 1)
        w.setProperty("focus_record", True)
        return w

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
        self.lay.addWidget(label(self._ask(case), "caption", wrap=True))
        wide = [o for o in self.options if o.get("wide")]
        narrow = [o for o in self.options if not o.get("wide")]
        for o in wide:
            self.lay.addWidget(self._card(o))
        for o in narrow:  # one answer per row in the decision box (prototype .choice)
            self.lay.addWidget(self._card(o))
        # nothing is chosen in advance: the reviewer decides, the software does not
        box = QWidget()
        box.setProperty("focus_reason_box", True)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(6)
        self.reason_label = sized(label(tr("focus.reason"), "section"), BODY_PT, True)
        bl.addWidget(self.reason_label)
        self.reason = QLineEdit()
        self.reason.setPlaceholderText(tr("focus.reason_placeholder"))
        self.reason.setMinimumHeight(46)
        self.reason.setStyleSheet(f"font-size: {theme.pt(BODY_PT)}pt;")
        bl.addWidget(self.reason)
        self.reason_msg = FieldMessage()
        bl.addWidget(self.reason_msg)
        # Enter saves like the main button, and only when the answer is valid (keyboard map, review §7)
        self.reason.returnPressed.connect(self.save)
        box.setVisible(False)
        self.reason_box = box
        self.lay.addWidget(box)
        self.chosen_changed.connect(self._reason_state)
        self.chosen_changed.connect(self._preview_choice)

    def _card(self, o: dict[str, Any]) -> ChoiceCard:
        assert self.group is not None
        card = ChoiceCard(o["key"], o["label"], o.get("caption", ""), self.group)
        card.radio.toggled.connect(lambda on: self.chosen_changed.emit() if on else None)
        if o.get("ask_value"):
            o["field"] = card.add_value_field(o.get("value") or "", tr(f"recon.rev.value.{o['ask_value']}"))
            o["field"].returnPressed.connect(self.save)
            o["field"].textChanged.connect(lambda _t: self._preview_choice())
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
                            "label": tr("focus.opt.fix", source=name(other)),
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
            if case.code == "RECON_AMOUNT_RULE_MISMATCH":
                # the reviewer may say which source must be corrected; HRFlow never decides it (P-15)
                named: list[str] = []
                for entry in case.params.get("entries") or []:
                    if entry and entry[0] in specs and entry[0] not in named:
                        named.append(entry[0])
                for role in named:
                    out.append(
                        {
                            "key": f"needs:{role}",
                            "label": tr("focus.opt.needs_correction", source=name(role)),
                            "caption": tr("focus.cap.needs_correction", source=name(role)),
                            "action": Action.CONFIRM,
                            "kw": {"resolution": "source_needs_correction", "target_role": role},
                            "wide": True,
                        }
                    )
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

    def _reason_state(self) -> None:
        """Show the reason under the answers once one is chosen, and say whether it is required."""
        o = self.chosen()
        box = self.reason_box
        if box is None or self.case is None:
            return
        box.setVisible(o is not None)
        if o is None:
            return
        needed = C.reason_needed(o["action"], self.case)
        self.reason_label.setText(tr("focus.reason_required" if needed else "focus.reason_optional"))
        self.reason_msg.hide_message()
        QTimer.singleShot(0, lambda: self._show_reason(box))

    def _show_reason(self, box: QWidget) -> None:
        """Bring the reason into view with the least movement, gliding (it used to jump past the values)."""
        try:
            if not box.isVisible() or self.reason_msg.isVisible():
                return  # an error under the field has already brought it into view: no glide over it
            bottom = box.mapTo(self.host, QPoint(0, box.height())).y() + 12
            need = bottom - self.viewport().height()
            if need > self.verticalScrollBar().value():
                motion.scroll_to(self, need)
        except RuntimeError:  # the case was replaced meanwhile
            pass

    # ------------------------------------------------------------------ saving
    def chosen(self) -> dict[str, Any] | None:
        return next((o for o in self.options if self.cards[o["key"]].radio.isChecked()), None)

    def _chosen_card(self) -> ChoiceCard | None:
        o = self.chosen()
        card = self.cards.get(o["key"]) if o is not None else None
        return card if card is not None and card.extra is not None else None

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
            # the message stays beside the field it is about, and the cursor goes there (UX-04)
            if exc.key == "err.ops_reason_required" and self.options:
                if self.reason_box is not None:
                    self.reason_box.setVisible(True)
                self.reason_msg.show_for(self.reason, exc.user_message())
                # the field with the message comes into view now, not at the end of a glide
                motion.stop_scroll(self)
                box = self.reason_box
                if box is not None:
                    self.lay.activate()  # the message is part of the box's height now
                    self.ensureWidgetVisible(box, 0, 24)
                    QTimer.singleShot(0, self, lambda: self.ensureWidgetVisible(box, 0, 24))
            elif exc.key in VALUE_ERRORS and action is not None and self._chosen_card() is not None:
                card = self._chosen_card()
                assert card is not None
                card.message.show_for(card.extra, exc.user_message())
            else:
                toast(self, exc.user_message(), "error")
            return False
        except Exception as exc:  # pragma: no cover - shown to the user, never hidden
            toast(self, error_text(exc), "error")
            return False
        if after.version == case.version:
            return False
        note = tr("focus.saved", state=tr(f"focus.state.{after.state}"))
        if after.code == "RECON_IDENTITY_CONFLICT" and after.state == CaseState.ACCEPTED:
            note = tr("recon.rev.rerun_needed")
        self._sealed = case.id  # recorded: the store returned the new version
        notice = toast(self, note, "success")
        if notice is not None and after.state != CaseState.PROPOSED:
            # the review moves on to the next case: the seal draws in the notice that says it was saved
            lay = notice.layout()
            item = lay.itemAt(0) if lay is not None and lay.count() else None
            first = item.widget() if item is not None else None
            if first is not None:
                first.hide()
            if lay is not None:
                lay.insertWidget(0, Seal(24))  # type: ignore[attr-defined]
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
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(12)
        self._top = top
        # the queue is a drawer: one employee and one decision stay in view
        self.queue_btn = button(tr("focus.queue_btn"), "subtle", "menu", on_click=self.toggle_queue)
        self.queue_btn.setCheckable(True)
        top.addWidget(self.queue_btn)
        top.addStretch(1)
        self.position = sized(label("", "muted"), BODY_PT)
        self.position.setProperty("focus_progress", True)
        top.addWidget(self.position)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedSize(160, 4)  # the app's progress style (thin, Fluent's 4 px)
        top.addWidget(self.progress_bar, 0, Qt.AlignmentFlag.AlignVCenter)
        col.addLayout(top)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        col.addLayout(row, 1)

        rail = QWidget()
        self.rail = rail
        rail.setFixedWidth(320)
        rl = QVBoxLayout(rail)
        rl.setContentsMargins(0, 4, 16, 0)
        rl.setSpacing(8)
        head = QHBoxLayout()
        self.rail_title = sized(label(tr("focus.queue"), "subtitle"), 12.5, True)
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
            f"QListWidget {{ font-size: {theme.pt(11)}pt; }} QListWidget::item {{ padding: 8px 10px; border-radius: 6px; }}"
            f" QListWidget::item:selected {{ background: {theme.color('nav_selected')}; color: {theme.color('text')}; }}"
        )
        self.queue.currentRowChanged.connect(self._picked)
        rl.addWidget(self.queue, 1)
        self.progress = sized(label("", "muted", wrap=True), 11)
        rl.addWidget(self.progress)
        row.addWidget(rail)
        rail.setVisible(False)

        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        self.details = FocusCase(ctl)
        self.details.decided.connect(self._after)
        self.details.updated.connect(self._updated)
        self.details.open_stage.connect(self.open_stage)
        self._name_map: dict[str, dict[int, str]] = {}
        self.details.chosen_changed.connect(lambda: self._bar(self.details.case))
        frame = QFrame()
        frame.setProperty("surface", "flat")
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        column = QWidget()
        column.setMaximumWidth(theme.READING_WIDTH + 60)
        column.setProperty("focus_column", True)
        cl = QVBoxLayout(column)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self.details, 1)
        centre = QHBoxLayout()
        centre.addStretch(1)
        centre.addWidget(column, 100)
        centre.addStretch(1)
        fl.addLayout(centre, 1)
        foot = QFrame()
        foot.setProperty("surface", "actionbar")
        bar = QHBoxLayout(foot)
        bar.setContentsMargins(8, 14, 8, 6)
        bar.setSpacing(12)
        self.skip_btn = button(tr("focus.skip"), "ghost", on_click=self.skip)
        self.more_btn = button(tr("focus.more"), "ghost", "chevron_down", on_click=self._more)
        self.note = sized(label("", "caption", wrap=True), 10)
        self.note.hide()  # who the decision is recorded under: on the save button's tooltip
        self.save_btn = button(tr("focus.save_next"), "primary", "arrow_right", on_click=self.save)
        self.save_btn.setLayoutDirection(
            Qt.LayoutDirection.LeftToRight if is_rtl() else Qt.LayoutDirection.RightToLeft
        )
        self.save_btn.setProperty("focus_action", "save")
        # who the decision is about, and whether it is critical, stay in sight next to the buttons
        # however far the card is scrolled (critical warnings must remain visible)
        self.context = QWidget()
        cx = QHBoxLayout(self.context)
        cx.setContentsMargins(0, 0, 0, 0)
        cx.setSpacing(10)
        self.context_chip = StatusChip(tr("ops.res.critical"), "error")
        self.context_chip.setProperty("focus_context_critical", True)
        cx.addWidget(self.context_chip)
        self.context_text = sized(label("", "muted"), BODY_PT)
        self.context_text.setProperty("focus_context", True)
        self.context_text.setMinimumWidth(0)
        cx.addWidget(self.context_text)
        cx.addStretch(1)  # the name stays beside its tag, in Arabic as in English
        bar.addWidget(self.context, 1)
        bar.addWidget(self.skip_btn)
        bar.addWidget(self.save_btn)
        self.more_btn.setProperty("variant", "subtle")
        self._top.insertWidget(1, self.more_btn)
        cl.addWidget(foot)
        self.foot = foot
        main.addWidget(frame, 1)
        row.addLayout(main, 1)
        self._mode = "open"
        self._last_row = 0

    def toggle_queue(self) -> None:
        on = not self.rail.isVisibleTo(self)
        self.rail.setVisible(on)
        self.queue_btn.setChecked(on)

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
        # what waits for acceptance comes first: it is one step from done. Cases kept open (under
        # review) go to the end, so they never block the cases that still need a first decision.
        listed = [c for c in self.cases if tests[key](c)]
        return sorted(
            listed,
            key=lambda c: (c.state != CaseState.PROPOSED, c.state == CaseState.UNDER_REVIEW, not c.critical),
        )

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
            b.setMinimumWidth(b.sizeHint().width() + 14)  # room for the bold "selected" state
        # the list column grows with its filters: "Critical 104" was cut to "ritical 10" (hands-on test)
        self.rail.setFixedWidth(max(320, self.filter.sizeHint().width() + 20))
        self.rail_title.setText(tr("focus.queue" if self._mode == "open" else f"focus.flt.{self._mode}"))
        self.rail_count.setText(f"{len(listed):,}")
        self.progress.setText(tr("focus.progress", done=done, open=open_n))
        self.queue.blockSignals(True)
        self.queue.clear()
        names = self._names(specs)
        self._name_map = names
        row_h = max(58, 2 * self.queue.fontMetrics().lineSpacing() + 22)
        for c in listed[:500]:
            who = c.employee_key or (tr("ops.res.row", row=c.row) if c.row is not None else "")
            person = self._name_of(c, names)
            first = " · ".join(x for x in (person, who) if x) or tr(f"code.{c.code}")
            second = " · ".join(x for x in (tr(f"code.{c.code}"), self._short(c, specs)) if x)
            mark = tr("focus.mark.waiting") + "  " if c.state == CaseState.PROPOSED else ""
            item = QListWidgetItem(f"{mark}{first}\n{second}")
            item.setData(Qt.ItemDataRole.UserRole, c.id)
            # two lines at the real line height: Arabic lines are taller, and a fixed 58 px showed
            # only one elided line ("...Omar Saleh · 000102") without the issue under it
            item.setSizeHint(QSize(0, row_h))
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

    def _names(self, specs: dict[str, Any]) -> dict[str, dict[int, str]]:
        """Employee names by source row, read from the loaded files (one pass per file)."""
        from hrflow.core.models import ROW_COL

        out: dict[str, dict[int, str]] = {}
        for role, spec in specs.items():
            ds = self.ctl.datasets.get(role)
            col = spec.fields.get("name")
            if ds is None or not col or col not in ds.df.columns or ROW_COL not in ds.df.columns:
                continue
            rows = ds.df[ROW_COL].to_list()
            vals = ds.df[col].to_list()
            out[role] = {int(r): str(v) for r, v in zip(rows, vals, strict=False) if r is not None and v}
        return out

    def _name_of(self, c: Case, names: dict[str, dict[int, str]]) -> str:
        for role, row in self.details._rows_of(c).items():
            name = names.get(role, {}).get(row)
            if name:
                return name
        return ""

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
        self._last_row = row
        shown = self.details.case
        if shown is None or shown.id != case.id or shown.version != case.version:
            self.details.show_case(case)
        self._show_progress()
        self._bar(case)

    def _show_progress(self) -> None:
        live = [c for c in self.cases if c.state != CaseState.CLOSED]
        done = sum(1 for c in live if c.resolved)
        left = sum(1 for c in live if c.outstanding)
        self.position.setText(
            tr("focus.progress_line", done=f"{done:,}", total=f"{len(live):,}", left=f"{left:,}")
        )
        self.progress_bar.setMaximum(max(1, len(live)))
        self.progress_bar.setValue(done)

    def _bar(self, case: Case | None) -> None:
        # off until the reviewer has chosen: a decision is never recorded by default
        chosen = self.details.chosen() if case is not None and self.details.options else None
        active = chosen is not None
        if not active and self.save_btn.hasFocus():
            # a disabled button passes its focus on as if Tab was pressed: the first answer of the
            # next case got the keyboard ring and looked chosen (hands-on test). The card takes it.
            self.details.setFocus(Qt.FocusReason.OtherFocusReason)
        self.save_btn.setEnabled(active)
        # a proposed correction waits for acceptance on this same case: the button says so instead
        # of promising the next case (D-02)
        proposing = chosen is not None and chosen["action"] == Action.PROPOSE
        self.save_btn.setText(tr("focus.save_proposal" if proposing else "focus.save_next"))
        self._context(case)
        if case is None:
            self.position.setText("")
        self.skip_btn.setEnabled(self.queue.count() > 1)
        self.more_btn.setEnabled(case is not None and case.state != CaseState.CLOSED)
        who = self.ctl.reviewer() or tr("ops.res.no_label")
        self.note.setText(tr("focus.note", who=who) if case is not None else "")
        self.save_btn.setToolTip(self.note.text())

    def _context(self, case: Case | None) -> None:
        self.context.setVisible(case is not None)
        if case is None:
            return
        self.context_chip.setVisible(case.critical and case.outstanding)
        who = case.employee_key or (tr("ops.res.row", row=case.row) if case.row is not None else "")
        parts = [self._name_of(case, self._name_map), who]
        if case.params.get("difference") not in (None, ""):
            parts.append(tr("focus.apart", difference=case.params["difference"]))
        text = " · ".join(p for p in parts if p)
        self.context_text.setText(text)
        self.context_text.setToolTip(text)

    # ------------------------------------------------------------------ actions
    def save(self) -> None:
        self.details.save()

    def _updated(self, case_id: str) -> None:
        """A follow-up was saved: the same case stays on screen, where the reviewer was."""
        self.ctl.notify()
        self.cases = self.ctl.recon.cases_for(self.ctl.op) if self.ctl.op is not None else []
        self.details.remember_view()
        self._fill(case_id)

    def skip(self) -> None:
        n = self.queue.count()
        if n > 1:
            self.queue.setCurrentRow((self.queue.currentRow() + 1) % n)

    def _after(self, case_id: str) -> None:
        """A decision was recorded: the next case opens ("Save and go to next").

        The only exception is a proposed correction: it stays open one more step so the reviewer can
        accept or reject it. A case kept open moves to the end of the queue (review finding D-02).
        """
        self.ctl.notify()
        self.cases = self.ctl.recon.cases_for(self.ctl.op) if self.ctl.op is not None else []
        self.details.case = None
        self._fill(self.next_after(case_id, self._last_row))
        motion.slide_fade_in(self.details.host, 0, 14, motion.NORMAL)

    def next_after(self, case_id: str, row: int) -> str | None:
        """The case to open after ``case_id`` was saved at position ``row`` of the queue."""
        listed = [c.id for c in self._listed()[:500]]
        saved = next((c for c in self.cases if c.id == case_id), None)
        if saved is not None and saved.state == CaseState.PROPOSED and case_id in listed:
            return case_id
        others = [i for i in listed if i != case_id]
        if others:
            return others[min(max(row, 0), len(others) - 1)]
        return case_id if case_id in listed else None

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

    def __init__(self, ctl: ReconController, mode_host: QHBoxLayout | None = None) -> None:
        super().__init__()
        self.ctl = ctl
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.mode = Segmented()
        self.mode.add("focus", tr("focus.view.focus"))
        self.mode.add("list", tr("focus.view.list"))
        self.mode.changed.connect(self.set_mode)
        if mode_host is not None:
            # on the page's own tab row: one row of chrome less above the case (it had a row to itself)
            mode_host.addWidget(self.mode)
        else:
            top = QHBoxLayout()
            top.addStretch(1)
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
