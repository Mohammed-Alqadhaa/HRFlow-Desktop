"""The Selvedge dashboard (the prototype's ``dashboard()``).

Today's date and the job in hand as the title, with the next step as the page's one filled action;
the reconciliation flow (a living woven chart of the job's real sources, stages and open cases), its
legend and three value cells; review priorities (the largest open differences) beside the activity
of the workspace. Every figure comes from ``operations.summary`` (one definition per figure); with
no job yet, the same places say so plainly. Single-file checks stay folded under "Your file checks".
"""

from __future__ import annotations

import datetime as dt
from functools import partial
from typing import Any

from PySide6.QtCore import QLocale, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QMouseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from hrflow.app.history import History, RunRecord
from hrflow.app.tasks import TASK_ICONS
from hrflow.i18n import is_rtl, tr
from hrflow.profiles.store import Profile, ProfileStore
from hrflow.ui import theme
from hrflow.ui.charts import BarChart, Donut, Segment
from hrflow.ui.components import (
    Expander,
    HairRow,
    StatusChip,
    button,
    elide,
    group_list,
    icon_label,
    label,
)
from hrflow.ui.guards import SafeComboBox
from hrflow.ui.looms import fmt_int
from hrflow.ui.page import (
    HeadStrip,
    KeyLine,
    PageFooter,
    PageHeader,
    ValueCell,
    identity,
    legend,
    long_date,
    page_margins,
    panel_head,
    value_row,
)
from hrflow.ui.paint import IconChip, Surface
from hrflow.utils.text import isolate

MAX_WIDTH = 960
OPEN_COL = 84  # width of the table's "Open" column


def when_text(iso: str) -> str:
    try:
        t = dt.datetime.fromisoformat(iso)
    except ValueError:
        return iso
    today = dt.date.today()
    if t.date() == today:
        return tr("time.today", time=t.strftime("%H:%M"))
    if t.date() == today - dt.timedelta(days=1):
        return tr("time.yesterday", time=t.strftime("%H:%M"))
    return t.strftime("%Y-%m-%d")


def n_errors(n: int) -> str:
    return tr("dash.n_error_one") if n == 1 else tr("dash.n_errors", n=n)


def _locale() -> QLocale:
    return QLocale(QLocale.Language.Arabic if is_rtl() else QLocale.Language.English)


def friendly_date(d: dt.date | None = None) -> str:
    """Weekday, day and month in the UI language (Latin digits, like the rest of the UI)."""
    d = d or dt.date.today()
    loc = _locale()
    fmt = QLocale.FormatType.LongFormat
    return f"{loc.dayName(d.isoweekday(), fmt)} {d.day} {loc.monthName(d.month, fmt)} {d.year}"


def short_date(d: dt.date) -> str:
    """Day and short month name, e.g. "8 Nov"."""
    return f"{d.day} {_locale().monthName(d.month, QLocale.FormatType.ShortFormat)}"


def leading(lab: QLabel) -> QLabel:
    """Pin a label to the reading-start edge even when its text is digits or Latin."""
    side = Qt.AlignmentFlag.AlignRight if is_rtl() else Qt.AlignmentFlag.AlignLeft
    lab.setAlignment(Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter)
    return lab


def status_of(rec: RunRecord) -> tuple[str, str]:
    """(label, tone) for a run: errors first, then items to review, else clean."""
    if rec.counts.get("error"):
        return tr("status.errors"), "error"
    if rec.counts.get("review"):
        return tr("status.review"), "review"
    return tr("status.clean"), "success"


# ---------------------------------------------------------------------------- pieces
class KpiCard(Surface):
    """Key figure: title with a quiet icon, a large value and one line of scope."""

    def __init__(self, key: str, title: str, icon_name: str) -> None:
        super().__init__(padding=16, spacing=6, clickable=True)
        self.key = key
        self.setAccessibleName(title)
        head = QHBoxLayout()
        head.setSpacing(8)
        self.title = elide(title, "muted")
        head.addWidget(self.title, 1)
        head.addWidget(icon_label(icon_name, "text3", 16))
        self.lay.addLayout(head)
        self.value = leading(label("0", "stat"))
        self.lay.addWidget(self.value)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        self.foot_icon = QLabel()
        foot.addWidget(self.foot_icon)
        self.scope = elide("", "caption")
        foot.addWidget(self.scope, 1)
        self.lay.addLayout(foot)
        self.setMinimumHeight(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, n: int | None, scope: str, icon_name: str = "info", tone: str = "text3") -> None:
        self.scope.setText(scope)
        from hrflow.ui import icons

        self.foot_icon.setPixmap(icons.pixmap(icon_name, tone, 14))
        if n is None:
            self.value.setText("—")
            return
        self.value.setText(f"{n:,}")  # the figure at once: no count-up to wait through


class RunRow(QFrame):
    """One row of the recent-runs table; the whole row opens the run."""

    opened = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("surface", "row")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(10, 8, 10, 8)
        self.lay.setSpacing(12)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.opened.emit()
        super().mouseReleaseEvent(e)


def _cell(w: QWidget) -> QWidget:
    w.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    w.setMinimumWidth(0)
    return w


# Table columns: (header key, stretch). The task column also holds the task icon.
COLUMNS = (
    ("th.task", 30),
    ("th.file", 28),
    ("th.date", 18),
    ("th.rows", 10),
    ("th.errors", 10),
    ("th.review", 12),
    ("th.status", 18),
)


# ---------------------------------------------------------------------------- dashboard
class Dashboard(QWidget):
    inspect_file = Signal()
    open_task = Signal(str)
    open_record = Signal(object)
    quick_run = Signal(object)
    manage_workflows = Signal()
    open_operations = Signal()
    continue_work = Signal(str, str, bool)
    open_inbox = Signal()
    open_case = Signal(str, str, str)
    open_reconcile = Signal()

    def __init__(self, history: History, profiles: ProfileStore) -> None:
        super().__init__()
        self.work_provider: Any = None
        self.summary_provider: Any = None
        self.loom: Any = None
        self._seen = ""
        self.continue_card: QWidget | None = None
        self.waiting_rows: list[Any] = []
        self.history = history
        self.profiles = profiles
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll_area)
        self.refresh()

    def _jobs_group(self) -> QWidget | None:
        """Every unfinished job as one group of rows, the latest first with the page's one main button.

        One container with hairlines between its rows, not a stack of large cards (each job used to
        be its own card; nothing disappears from Today, review finding UX-33)."""
        work = self.work_provider() if callable(self.work_provider) else None
        self.work = work
        self.continue_card = None
        if not work or not work.get("op_id"):
            return None
        jobs = work.get("jobs") or [work]
        group = QFrame()
        group.setProperty("surface", "group")
        lay = QVBoxLayout(group)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for i, job in enumerate(jobs):
            row = self._job_row(job, primary=i == 0)
            if i == 0:
                self.continue_card = row
            lay.addWidget(row)
        return group

    def _job_row(self, work: dict[str, Any], primary: bool) -> QWidget:
        card = QFrame()
        card.setProperty("surface", "grouprow")
        card.setProperty("first", primary)
        card.setProperty("continue_card", primary)
        card.setProperty("job_card", work["op_id"])
        row = QHBoxLayout(card)
        row.setContentsMargins(20, 14, 16, 14)
        row.setSpacing(20)
        col = QVBoxLayout()
        col.setSpacing(2)
        title = leading(label(work["name"], "subtitle", wrap=True))
        col.addWidget(title)
        # what kind of job and what is left, in one quiet line under the name (the kind used to be
        # repeated above it: "Payroll closing / October 2026 - Payroll closing")
        parts = [tr("ops.kind." + work["kind"])]
        if work["open"]:
            parts.append(tr("dash.left", n=f"{work['open']:,}"))
        col.addWidget(leading(label("  ·  ".join(parts), "caption")))
        row.addLayout(col, 1)
        go = button(
            tr("dash.continue_review" if work["open"] else "dash.continue_open_it"),
            "ghost",  # the page's one main button is the header's next step
            "arrow_right",
            on_click=lambda: self.continue_work.emit(work["op_id"], work["kind"], bool(work["open"])),
        )
        go.setProperty("dash_action", "continue" if primary else "continue_other")
        # the arrow follows the words, as in a sentence
        go.setLayoutDirection(Qt.LayoutDirection.LeftToRight if is_rtl() else Qt.LayoutDirection.RightToLeft)
        row.addWidget(go, 0, Qt.AlignmentFlag.AlignVCenter)
        return card

    def _section(self, title: str, action: QWidget | None = None) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(leading(label(title, "section")), 1)
        if action is not None:
            row.addWidget(action)
        return row

    def _waiting_section(self) -> QWidget | None:
        """The first cases waiting for a decision; the Inbox has the rest."""
        from hrflow.ui.inbox_page import case_chip, case_sentence, case_who

        work = self.work
        if not work or not work.get("waiting"):
            return None
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        link = button(tr("dash.see_all", n=f"{work['waiting']:,}"), "link", on_click=self.open_inbox.emit)
        link.setProperty("dash_action", "inbox")
        lay.addLayout(self._section(tr("dash.waiting_head"), link))
        rows: list[QWidget] = []
        self.waiting_rows.clear()
        for r in work.get("top") or []:
            row = HairRow(clickable=True)
            text, tone = case_chip(r)
            row.lay.addWidget(StatusChip(text, tone), 0, Qt.AlignmentFlag.AlignVCenter)
            row.add_text(case_who(r) or tr(f"code.{r['code']}"), tr(f"code.{r['code']}"))
            row.setToolTip(f"{case_sentence(r)}\n{r['op_name']}")
            row.add_chevron()
            row.setAccessibleName(f"{text}: {case_who(r)}")
            row.clicked.connect(partial(self.open_case.emit, r["operation_id"], r["op_kind"], r["id"]))
            rows.append(row)
            self.waiting_rows.append(row)
        if rows:
            lay.addWidget(group_list(rows))
        return w

    def _start_row(self, icon_name: str, title: str, sub: str, signal: Any) -> HairRow:
        row = HairRow(clickable=True, min_height=58)
        row.lay.addWidget(icon_label(icon_name, "text2", 18), 0, Qt.AlignmentFlag.AlignVCenter)
        row.add_text(title, sub)
        row.add_chevron()
        row.setAccessibleName(title)
        row.clicked.connect(signal.emit)
        return row

    def _start_section(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        lay.addLayout(self._section(tr("dash.start_head")))
        # labels, not explanations: the longer description is on the tooltip
        # a title and one line that says what it is for, in view (not only on a tooltip)
        self.compare_btn = self._start_row(
            "compare", tr("dash.start.compare"), tr("dash.start.compare_sub"), self.open_reconcile
        )
        self.inspect_btn = self._start_row(
            "inspect", tr("dash.start.check"), tr("dash.start.check_sub"), self.inspect_file
        )
        self.ops_btn = self._start_row(
            "calendar", tr("dash.start.closing"), tr("dash.start.closing_sub"), self.open_operations
        )
        lay.addWidget(group_list([self.compare_btn, self.inspect_btn, self.ops_btn]))
        return w

    # ------------------------------------------------------------------ build
    def refresh(self) -> None:
        from hrflow.operations.summary import WorkSummary

        records = self.history.load()
        profiles = self.profiles.profiles()
        self.records = records
        summary = self.summary_provider() if callable(self.summary_provider) else None
        self.summary: WorkSummary = summary if summary is not None else WorkSummary(op=None)
        body = QWidget()
        body.setObjectName("Transparent")
        self.body_lay = QVBoxLayout(body)
        m = page_margins(max(self.width(), 1100))
        self.body_lay.setContentsMargins(m, 24, m, 0)
        self.body_lay.setSpacing(0)
        lay = self.body_lay
        self.attention_rows: list[QPushButton] = []
        self.recent_rows: list[QPushButton] = []
        self.metric_tiles: list[KpiCard] = []
        self.kpis: dict[str, KpiCard] = {}
        self.waiting_rows = []

        jobs = self._jobs_group()
        header = self._header(records)
        lay.addWidget(header)
        lay.addSpacing(20)
        hero = self._hero()
        lay.addWidget(hero)
        lay.addSpacing(22)
        under = self._under()
        lay.addWidget(under)
        sections: list[QWidget] = [header, hero, under]
        if jobs is not None and len(getattr(self, "work", {}).get("jobs") or []) > 1:
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 26, 0, 0)
            bl.setSpacing(0)
            bl.addWidget(panel_head(tr("dash.jobs_head")))
            bl.addWidget(jobs)
            lay.addWidget(box)
            sections.append(box)
        elif jobs is not None:
            jobs.hide()  # the one job is the page itself: its button is the header action
            jobs.setParent(body)

        # single-file checks: figures, chart and the list of runs, folded unless asked for
        hist = QWidget()
        hl = QVBoxLayout(hist)
        hl.setContentsMargins(0, 8, 0, 0)
        hl.setSpacing(10)
        if profiles:
            hl.addWidget(self._quick_run(profiles), 0, Qt.AlignmentFlag.AlignLeft)
        hl.addWidget(self._kpi_row(records))
        row = QHBoxLayout()
        row.setSpacing(4)
        activity = self._activity_card()
        findings = self._findings_card(records)
        row.addWidget(activity, 5)
        row.addWidget(findings, 3)
        hl.addLayout(row)
        table = self._runs_card(records)
        hl.addWidget(table)
        self.history_box = Expander(tr("dash.history_head"), hist, expanded=False)
        self.history_box.setVisible(bool(records) or bool(profiles))
        lay.addSpacing(26)
        lay.addWidget(self.history_box)
        lay.addStretch(1)
        lay.addSpacing(24)
        lay.addWidget(PageFooter())
        old = self.scroll_area.takeWidget()
        self.scroll_area.setWidget(body)
        if old is not None:
            old.deleteLater()
        self._sections = sections
        fp = self.summary.fingerprint()
        if self.loom is not None:
            # the chart draws itself in the first time it shows these figures; when only the open
            # cases changed, only the exception threads re-enter (prototype: chartDelta)
            if self._seen and self._seen != fp and self._seen.split("|")[0] == fp.split("|")[0]:
                self.loom.reveal(keys_only=True)
            elif self._seen != fp:
                self.loom.reveal()
        self._seen = fp

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        lay = getattr(self, "body_lay", None)
        if lay is not None:
            m = page_margins(self.width())
            lay.setContentsMargins(m, 24, m, 0)

    # header ------------------------------------------------------------------
    def _header(self, records: list[RunRecord]) -> QWidget:
        """head(): today's date as the eyeline, the job in hand as the title, the next step."""
        s = self.summary
        title = s.op.name if s.op is not None else tr("nav.home")
        self.header = PageHeader(title, long_date())
        self.title_label = self.header.title
        self.subtitle = self.header.eyeline
        nxt = self._priority()
        if nxt:
            first = nxt[0]
            act = button(tr("dash.review_next"), "primary")
            act.clicked.connect(partial(self.open_case.emit, s.op.id, str(s.op.kind), first.id))  # type: ignore[union-attr]
            act.setProperty("dash_action", "continue")
        elif s.op is not None:
            act = button(
                tr("nav.operations") if str(s.op.kind) != "reconcile" else tr("dash.continue_open_it"),
                "primary",
            )
            op = s.op
            act.clicked.connect(lambda: self.continue_work.emit(op.id, str(op.kind), False))
            act.setProperty("dash_action", "continue")
        else:
            act = button(tr("nav.reconcile"), "primary")
            act.clicked.connect(self.open_reconcile.emit)
            act.setProperty("dash_action", "start")
        self.header.set_action(act)
        self.next_button = act
        return self.header

    def _priority(self):
        """Open cases in review order: amount differences first, largest first, then the rest."""
        cases = list(self.summary.open_cases)
        cases.sort(key=lambda c: (c.difference is None, -(c.difference or 0), not c.critical))
        return cases

    # hero: the reconciliation flow -------------------------------------------------
    def _hero(self) -> QWidget:
        from hrflow.ui import looms, probe
        from hrflow.ui.weave import Weave

        s = self.summary
        card = QFrame()
        card.setObjectName("Hero")
        t = theme.TOKENS[theme.current()]
        card.setStyleSheet(
            f"QFrame#Hero {{ background: {t['surface']}; border: 1px solid {t['line']}; border-radius: 4px; }}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(0)
        lay.addWidget(HeadStrip(tr("dash.flow_title"), 8))
        wrap = QFrame()
        wrap.setObjectName("LoomWrap")
        wrap.setStyleSheet(f"QFrame#LoomWrap {{ background: {t['faint']}; border: none; }}")
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(0, 0, 0, 0)
        self.loom = None
        if s.op is not None and s.sources:
            loom = Weave(looms.LOOM_VIEW, height=238, mirror=is_rtl(), background="faint")
            fibers, marks_, probes_ = looms.reconciliation_flow(s)
            loom.set_content(fibers, marks_, probes_)
            loom.setAccessibleName(tr("dash.flow_title"))
            loom.setAccessibleDescription(tr("dash.flow_aria"))
            probe.wire_weave(loom, self._loom_evidence)
            wl.addWidget(loom)
            self.loom = loom
        else:
            wl.addWidget(self._empty_flow())
        lay.addWidget(wrap)
        items = [(src.tone, src.name) for src in s.sources[:3]] + [("key", tr("dash.legend.exceptions"))]
        employees = s.counts_employees or s.op is None
        lay.addWidget(legend(items, tr("dash.endpoints" if employees else "dash.endpoints_cases")))
        cleared = ValueCell(tr("dash.v.cleared" if employees else "dash.v.decided"), "sec")
        waiting = ValueCell(tr("dash.v.open"), "text", "faint")
        money_cell = ValueCell(tr("dash.v.variance" if s.kind in ("reconcile", "") else "dash.v.changes"))
        if s.op is not None:
            if employees:
                cleared.set(fmt_int(s.cleared), tr("dash.of_n", n=fmt_int(s.entities)))
            else:
                cleared.set(f"{s.resolved:,}", tr("dash.of_n", n=f"{s.cases_total:,}"))
            waiting.set(f"{s.open_count:,}")
            money_cell.set(money(s.variance), tr("unit.sar"))
        else:
            for c in (cleared, waiting, money_cell):
                c.set("—")
        for key, cell in (("ready", cleared), ("pending", waiting), ("variance", money_cell)):
            probe.attach(cell, partial(self._cell_evidence, key))
        self.kpi_cells = {"ready": cleared, "pending": waiting, "variance": money_cell}
        lay.addWidget(value_row([cleared, waiting, money_cell], [125, 75, 100]))
        return card

    def _empty_flow(self) -> QWidget:
        """No comparison yet: a still ribbon and the way to start one (nothing invented)."""
        from hrflow.ui import looms
        from hrflow.ui.weave import Weave

        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(30, 30, 30, 30)
        col.setSpacing(6)
        rib = Weave((100, 40), height=38)
        rib.setFixedWidth(100)
        fibers = [
            looms.Fiber(d, "sec", 1.0, 1.0)
            for d in (
                "M2 12C31 12 32 34 51 21S78 9 98 14",
                "M2 17C31 17 32 39 51 26S78 14 98 19",
                "M2 8C31 8 32 30 51 17S78 5 98 10",
            )
        ]
        rib.set_content(fibers, [])
        rib.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        col.addWidget(rib, 0, Qt.AlignmentFlag.AlignHCenter)
        h = QLabel(tr("dash.empty_flow_title"))
        h.setFont(theme.ui_font(16, QFont.Weight.DemiBold))
        h.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(h)
        p = QLabel(tr("dash.empty_flow_sub"))
        p.setProperty("role", "muted")
        p.setAlignment(Qt.AlignmentFlag.AlignCenter)
        p.setWordWrap(True)
        col.addWidget(p)
        w.setMinimumHeight(238)
        return w

    # under: priorities and activity -------------------------------------------------
    def _under(self) -> QWidget:
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(26)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)
        if self.summary.op is not None:
            link = button(tr("dash.all_cases"), "link", on_click=self.open_inbox.emit)
            link.setProperty("dash_action", "inbox")
            ll.addWidget(panel_head(tr("dash.priorities"), link))
            ll.addWidget(self._priorities())
        else:
            ll.addWidget(panel_head(tr("dash.start_head")))
            ll.addWidget(self._start_section())
        ll.addStretch(1)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        rl.addWidget(panel_head(tr("dash.activity")))
        rl.addWidget(self._activity_list())
        rl.addStretch(1)
        row.addWidget(left, 168)
        row.addWidget(right, 100)
        return w

    def _priorities(self) -> QWidget:
        from hrflow.ui.ledger import Ledger, cell_label

        cases = self._priority()[:3]
        if not cases:
            return empty_block(tr("dash.queue_clear"), tr("dash.queue_clear_sub"))
        led = Ledger(
            [(tr("th.employee"), 2, "start"), (tr("th.field"), 2, "start"), (tr("th.difference"), 1, "end")]
        )
        s = self.summary
        for c in cases:
            name = c.employee_name or (
                tr("case.employee", ref=c.employee_key) if c.employee_key else tr(f"code.{c.code}")
            )
            sub = c.employee_key or ""
            who = identity(name, sub, self._case_tone(c))
            opener = partial(self.open_case.emit, s.op.id, str(s.op.kind), c.id)  # type: ignore[union-attr]
            who.name_button.clicked.connect(opener)  # type: ignore[attr-defined]
            diff = (
                cell_label(signed_money(c), "key")
                if c.difference is not None
                else cell_label(tr(f"code.{c.code}"), "muted", size=13)
            )
            diff.setToolTip(diff.text())
            row = led.add_row(
                [who, cell_label(case_field(c, str(s.op.kind))), diff],  # type: ignore[union-attr]
                on_click=opener,
                evidence=partial(self._case_evidence, c),
                accessible=f"{name}: {case_field(c, str(s.op.kind))}",  # type: ignore[union-attr]
            )
            self.waiting_rows.append(row)
        return led

    def _case_tone(self, c) -> str:
        """The employee's thread: the colour of the first source that holds the differing value."""
        for src in self.summary.sources:
            if src.role in c.values:
                return src.tone
        return "sec"

    def _activity_list(self) -> QWidget:
        """.events: what actually happened in this workspace, newest first (three entries)."""
        entries: list[tuple[str, str, str, str]] = []
        s = self.summary
        if s.op is not None:
            cases = {c.id: c for c in s.open_cases}
            for e in s.events[:3]:
                detail = e.detail
                if e.kind == "decision":
                    c = cases.get(e.detail)
                    detail = (c.employee_name or c.employee_key or e.detail) if c else e.detail
                elif e.kind == "run":
                    detail = tr("act.run_detail", n=f"{int(e.detail):,}") if e.detail.isdigit() else e.detail
                entries.append(
                    (_hhmm(e.at), tr(e.title_key), detail, ("sec", "iris", "gold")[len(entries) % 3])
                )
        else:
            for r in self.records[:3]:
                entries.append(
                    (
                        _hhmm(r.when),
                        tr("task." + r.task),
                        r.files_label,
                        ("sec", "iris", "gold")[len(entries) % 3],
                    )
                )
        if not entries:
            return empty_block(tr("dash.no_activity"), tr("dash.no_activity_sub"))
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        for when_, title, detail, tone in entries:
            bl.addWidget(EventRow(when_, title, detail, tone))
        return box

    # evidence ----------------------------------------------------------------------
    def _loom_evidence(self, pr):
        from hrflow.ui.probe import Evidence

        s = self.summary
        key = pr.key
        if key.startswith("band:"):
            src = s.sources[int(key.split(":")[1])]
            return Evidence(
                title=tr("ev.source"),
                lead=src.name,
                facts=[
                    (tr("ev.rows"), f"{src.rows:,}"),
                    (tr("ev.registered"), _when_label(src.registered_at)),
                    (tr("ev.thread"), tr(f"ev.tone.{src.tone}")),
                ],
            )
        if key.startswith("case:"):
            k = key.split(":", 1)[1]
            c = next((c for c in s.open_cases if (c.employee_key or c.id) == k), None)
            return self._case_evidence(c) if c else None
        return self._cell_evidence(key)

    def _cell_evidence(self, key: str):
        from hrflow.ui.probe import Evidence

        s = self.summary
        if s.op is None:
            return Evidence(
                title=tr(f"dash.v.{ {'ready': 'cleared', 'pending': 'open'}.get(key, key) }"),
                lead="—",
                facts=[(tr("ev.no_job"), "")],
            )
        if key == "ready":
            facts = [
                (tr("ev.found"), fmt_int(s.entities)),
                (tr("ev.in_all"), fmt_int(s.in_all)),
                (tr("ev.with_open"), f"{len({c.employee_key for c in s.open_cases if c.employee_key}):,}"),
            ]
            if s.last_run_at:
                facts.append((tr("ev.matched_at"), _when_label(s.last_run_at)))
            return Evidence(
                title=tr("dash.v.cleared"),
                lead=tr("dash.of_lead", a=fmt_int(s.cleared), b=fmt_int(s.entities)),
                facts=facts,
            )
        if key == "pending":
            crit = sum(1 for c in s.open_cases if c.critical)
            facts = [
                (tr("ev.amount_cases"), f"{len(s.amount_cases):,}"),
                (tr("ev.other_cases"), f"{s.open_count - len(s.amount_cases):,}"),
                (tr("ev.critical"), f"{crit:,}"),
                (tr("ev.resolved"), f"{s.resolved:,}"),
            ]
            return Evidence(
                title=tr("dash.v.open"),
                lead=f"{s.open_count:,}",
                facts=facts,
                action=(tr("dash.all_cases"), self.open_inbox.emit) if s.open_count else None,
            )
        top = max(s.amount_cases, key=lambda c: c.difference or 0, default=None)
        facts = [(tr("ev.amount_cases"), f"{len(s.amount_cases):,}")]
        if top is not None:
            facts.append((tr("ev.largest"), f"{money(top.difference)} {tr('unit.sar')}"))
            facts.append((tr("ev.largest_who"), top.employee_name or top.employee_key or "—"))
        return Evidence(
            title=tr("dash.v.variance"),
            lead=f"{money(s.variance)} {tr('unit.sar')}",
            facts=facts,
            lead_tone="key",
        )

    def _case_evidence(self, c):
        from hrflow.ui.probe import Evidence

        s = self.summary
        names = {src.role: src.name for src in s.sources}
        facts = []
        if c.employee_key:
            facts.append(
                (tr("ev.employee"), (c.employee_name + " · " if c.employee_name else "") + c.employee_key)
            )
        for role, value in c.values.items():
            row = c.at.get(role)
            label_ = names.get(role, role)
            facts.append((label_ + (f" · {tr('ev.row_n', n=row)}" if row else ""), value or "—"))
        if c.difference is not None:
            facts.append((tr("th.difference"), signed_money(c)))
        if c.pct is not None:
            facts.append((tr("ev.change_pct"), f"{c.pct} %"))
        facts.append((tr("ev.state"), tr(f"state.{c.state}")))
        return Evidence(
            title=case_field(c, str(s.op.kind)) if s.op else tr(f"code.{c.code}"),
            lead=c.employee_name or c.employee_key or tr(f"code.{c.code}"),
            facts=facts,
            suggestion=tr("ev.suggest_review") if c.state == "open" else "",
            action=(tr("ev.open_case"), partial(self.open_case.emit, s.op.id, str(s.op.kind), c.id))
            if s.op
            else None,
        )

    def _quick_run(self, profiles: list[Profile]) -> QPushButton:
        qr = button(tr("dash.quick_run"), "ghost", "play", tr("dash.quick_run_tip"))
        menu = QMenu(qr)
        for p in profiles[:8]:
            menu.addAction(f"{p.name}  ·  {tr('task.' + p.task)}", partial(self.quick_run.emit, p))
        menu.addSeparator()
        menu.addAction(tr("dash.manage"), self.manage_workflows.emit)
        qr.setMenu(menu)
        qr.setStyleSheet(f"padding-{'left' if is_rtl() else 'right'}: 34px;")
        self.quick_run_btn = qr
        return qr

    # key figures ------------------------------------------------------------
    def _kpi_row(self, records: list[RunRecord]) -> QWidget:
        row_w = QWidget()
        row = QHBoxLayout(row_w)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        latest = _latest_per_task(records)
        errs = sum(r.counts.get("error", 0) for r in latest)
        revs = sum(r.counts.get("review", 0) for r in latest)
        none = tr("dash.no_runs")

        open_card = KpiCard("open", tr("kpi.open"), "review")
        open_card.set_value(errs + revs, tr("kpi.latest_each") if records else none)
        open_card.clicked.connect(lambda: self._open_first(latest, lambda r: r.unresolved > 0))

        err_card = KpiCard("errors", tr("kpi.errors"), "error")
        with_err = sum(1 for r in latest if r.counts.get("error"))
        scope = tr("kpi.errors_tasks", n=with_err) if errs else (tr("kpi.latest_each") if records else none)
        err_card.set_value(errs, scope, "error" if errs else "info", "error" if errs else "text3")
        err_card.clicked.connect(lambda: self._open_first(latest, lambda r: r.counts.get("error", 0) > 0))
        # Which runs make up the totals: one line per task (the same file checked by several tasks
        # contributes once per task).
        parts = [r for r in latest if r.unresolved]
        if parts:
            lines = [
                tr(
                    "kpi.breakdown_line",
                    task=tr("task." + r.task),
                    file=isolate(r.files_label),
                    errors=r.counts.get("error", 0),
                    reviews=r.counts.get("review", 0),
                )
                for r in parts
            ]
            open_card.setToolTip(tr("kpi.breakdown_title") + "\n" + "\n".join(lines))
            err_lines = [ln for r, ln in zip(parts, lines, strict=True) if r.counts.get("error")]
            err_card.setToolTip(tr("kpi.breakdown_title") + "\n" + "\n".join(err_lines))

        exp_card = KpiCard("expiring", tr("kpi.expiring"), "calendar")
        exp = next((r for r in records if r.task in ("contracts", "documents")), None)
        if exp is None:
            exp_card.set_value(None, tr("stat.no_expiry"))
            exp_card.clicked.connect(lambda: self.open_task.emit("contracts"))
        else:
            n30 = exp.expiry.get("expiry.within:30", 0)
            expired = exp.expiry.get("expiry.expired", 0)
            scope = f"{tr('task.' + exp.task)} · {isolate(exp.files_label)}"
            if expired:
                scope = tr("kpi.expired_plus", n=expired) + " · " + scope
            exp_card.set_value(n30, scope, "review" if expired else "info", "review" if expired else "text3")
            exp_card.setToolTip(scope)  # the scope line is elided on narrow cards
            exp_card.clicked.connect(partial(self.open_record.emit, exp))

        runs_card = KpiCard("runs", tr("kpi.runs7"), "history")
        days = _runs_by_day(records, 14)
        this_week, last_week = sum(days[7:]), sum(days[:7])
        diff = this_week - last_week
        if not records:
            runs_card.set_value(0, none)
        elif diff > 0:
            runs_card.set_value(this_week, tr("stat.runs_up", n=diff), "trend_up", "success")
        elif diff < 0:
            runs_card.set_value(this_week, tr("stat.runs_down", n=-diff), "trend_down", "text2")
        else:
            runs_card.set_value(this_week, tr("stat.runs_same"))
        runs_card.clicked.connect(self._scroll_recent)

        for card in (open_card, err_card, exp_card, runs_card):
            row.addWidget(card, 1)
            self.metric_tiles.append(card)
            self.kpis[card.key] = card
        return row_w

    # activity chart --------------------------------------------------------------
    def _activity_card(self) -> Surface:
        card = Surface(padding=18, spacing=10)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(leading(label(tr("chart.activity"), "subtitle")), 1)
        self.period = SafeComboBox()
        self.period.setProperty("variant", "pill")
        self.period.addItem(tr("chart.period_7"), 7)
        self.period.addItem(tr("chart.period_30"), 30)
        self.period.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.period.currentIndexChanged.connect(lambda _i: self._fill_activity())
        head.addWidget(self.period)
        card.lay.addLayout(head)
        self.activity_chart = BarChart()
        self.activity_chart.empty_text = tr("chart.no_runs")
        card.lay.addWidget(self.activity_chart, 1)
        card.setMinimumHeight(300)
        self._fill_activity()
        return card

    def _fill_activity(self) -> None:
        days = int(self.period.currentData() or 7)
        today = dt.date.today()
        runs = _runs_by_day(self.records, days)
        issues = _issues_by_day(self.records, days)
        items = []
        for i in range(days):
            d = today - dt.timedelta(days=days - 1 - i)
            show = days <= 7 or (days - 1 - i) % 5 == 0
            tip = (
                f"{short_date(d)} {d.year}\n{tr('chart.tip_runs')}\t{runs[i]}\n"
                f"{tr('chart.tip_issues')}\t{issues[i]:,}"
            )
            items.append((short_date(d) if show else "", float(runs[i]), tip))
        self.activity_chart.set_data(items)

    # findings donut ---------------------------------------------------------------
    def _findings_card(self, records: list[RunRecord]) -> Surface:
        card = Surface(padding=18, spacing=12)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(leading(label(tr("chart.findings"), "subtitle")), 1)
        if records:
            chip = QFrame()
            chip.setProperty("surface", "chip")
            cl = QHBoxLayout(chip)
            cl.setContentsMargins(9, 4, 10, 4)
            cl.setSpacing(6)
            cl.addWidget(icon_label("calendar", "text2", 14))
            d = _parse(records[0].when)
            cl.addWidget(
                label(short_date(d.date()) + f" {d.year}" if d != dt.datetime.min else "", "caption")
            )
            chip.setToolTip(tr("kpi.latest_each"))
            head.addWidget(chip)
        card.lay.addLayout(head)
        latest = _latest_per_task(records)
        tot = {k: sum(r.counts.get(k, 0) for r in latest) for k in ("error", "review", "warning", "info")}
        segs = [
            Segment(tr("th.errors"), tot["error"], "error"),
            Segment(tr("th.review"), tot["review"], "amber"),
            Segment(tr("chart.warnings"), tot["warning"], "accent"),
            Segment(tr("chart.info"), tot["info"], "teal"),
        ]
        body = QHBoxLayout()
        body.setSpacing(18)
        self.issue_donut = Donut(150, 18)
        self.issue_donut.set_data(segs, f"{sum(tot.values()):,}", tr("chart.findings_total"))
        body.addWidget(self.issue_donut, 0, Qt.AlignmentFlag.AlignVCenter)
        legend = QGridLayout()
        legend.setHorizontalSpacing(12)
        legend.setVerticalSpacing(18)
        for i, s in enumerate(segs):
            cell = QWidget()
            vl = QVBoxLayout(cell)
            vl.setContentsMargins(0, 0, 0, 0)
            vl.setSpacing(3)
            name = QHBoxLayout()
            name.setSpacing(6)
            name.addWidget(label("■", None, s.tone))
            name.addWidget(elide(s.label), 1)
            vl.addLayout(name)
            vl.addWidget(leading(label(f"{int(s.value):,}", "title")))
            legend.addWidget(_cell(cell), i // 2, i % 2, Qt.AlignmentFlag.AlignTop)
        legend.setColumnStretch(0, 1)
        legend.setColumnStretch(1, 1)
        holder = QVBoxLayout()
        holder.addStretch(1)
        holder.addLayout(legend)
        holder.addStretch(1)
        body.addLayout(holder, 1)
        card.lay.addLayout(body, 1)
        if records:
            target = next((r for r in latest if r.unresolved), latest[0])
            self.details_btn = button(
                tr("dash.view_details"), "ghost", on_click=partial(self.open_record.emit, target)
            )
        else:
            self.details_btn = button(
                tr("dash.inspect_title"), "ghost", "upload", on_click=self.inspect_file.emit
            )
        self.details_btn.setMinimumHeight(36)
        card.lay.addWidget(self.details_btn)
        card.setMinimumHeight(300)
        return card

    # recent runs table ---------------------------------------------------------------
    def _runs_card(self, records: list[RunRecord]) -> Surface:
        card = Surface(padding=18, spacing=6)
        self.recent_card = card
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(leading(label(tr("dash.recent_runs"), "subtitle")), 1)
        self.task_filter = SafeComboBox()
        self.task_filter.setProperty("variant", "pill")
        self.task_filter.addItem(tr("dash.all_tasks"), "")
        for r in _latest_per_task(records):
            self.task_filter.addItem(tr("task." + r.task), r.task)
        self.task_filter.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.task_filter.setVisible(bool(records))
        self.task_filter.currentIndexChanged.connect(lambda _i: self._fill_rows())
        head.addWidget(self.task_filter)
        card.lay.addLayout(head)
        if not records:
            card.lay.addWidget(self._empty_runs())
            return card
        card.lay.addSpacing(4)
        card.lay.addWidget(self._header_row())
        line = QFrame()
        line.setProperty("surface", "divider")
        line.setFixedHeight(1)
        card.lay.addWidget(line)
        self.rows_box = QVBoxLayout()
        self.rows_box.setSpacing(0)
        card.lay.addLayout(self.rows_box)
        self._fill_rows()
        return card

    def _header_row(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(10, 4, 10, 6)
        lay.setSpacing(12)
        for i, (key, stretch) in enumerate(COLUMNS):
            if i == 0:
                cell = QWidget()
                cl = QHBoxLayout(cell)
                cl.setContentsMargins(0, 0, 0, 0)
                cl.setSpacing(10)
                spacer = QWidget()
                spacer.setFixedWidth(28)
                cl.addWidget(spacer)
                cl.addWidget(elide(tr(key), "th"), 1)
                lay.addWidget(_cell(cell), stretch)
            else:
                lay.addWidget(_cell(elide(tr(key), "th")), stretch)
        end = QWidget()
        end.setFixedWidth(OPEN_COL)
        lay.addWidget(end)
        return w

    def _fill_rows(self) -> None:
        while self.rows_box.count():
            item = self.rows_box.takeAt(0)
            if item is not None and item.widget() is not None:
                item.widget().deleteLater()  # type: ignore[union-attr]
        self.recent_rows.clear()
        self.attention_rows.clear()
        task = self.task_filter.currentData() or ""
        shown = [r for r in self.records if not task or r.task == task][:6]
        latest_ids = {r.id for r in _latest_per_task(self.records) if r.unresolved}
        for k, r in enumerate(shown):
            row = self._run_row(r)
            self.rows_box.addWidget(row)
            if k < len(shown) - 1:
                line = QFrame()
                line.setProperty("surface", "divider")
                line.setFixedHeight(1)
                self.rows_box.addWidget(line)
            if r.id in latest_ids:
                self.attention_rows.append(row.open_btn)  # type: ignore[attr-defined]

    def _run_row(self, r: RunRecord) -> RunRow:
        row = RunRow()
        row.opened.connect(partial(self.open_record.emit, r))
        stretches = [s for _k, s in COLUMNS]
        task = QWidget()
        tl = QHBoxLayout(task)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(10)
        tl.addWidget(IconChip(TASK_ICONS.get(r.task, "file"), "accent", 28, 15))
        tl.addWidget(elide(tr("task." + r.task), "body"), 1)
        row.lay.addWidget(_cell(task), stretches[0])
        rows_n = r.stats.get("input_records")
        cells = [
            elide(isolate(r.files_label), "muted", mode=Qt.TextElideMode.ElideMiddle),
            elide(when_text(r.when), "muted"),
            elide(f"{rows_n:,}" if isinstance(rows_n, int) else "—", "body"),
            elide(f"{r.counts.get('error', 0):,}", "body", "error" if r.counts.get("error") else None),
            elide(f"{r.counts.get('review', 0):,}", "body", "review" if r.counts.get("review") else None),
        ]
        for w, s in zip(cells, stretches[1:6], strict=True):
            row.lay.addWidget(_cell(w), s)
        text, tone = status_of(r)
        st = QWidget()
        sl = QHBoxLayout(st)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(6)
        sl.addWidget(label("●", None, tone))
        sl.addWidget(elide(text, "body"), 1)
        row.lay.addWidget(_cell(st), stretches[6])
        ob = button(
            tr("dash.open"), "subtle", "chevron_right", tr("dash.open_tip"), partial(self.open_record.emit, r)
        )
        ob.setFixedWidth(OPEN_COL)
        row.lay.addWidget(ob)
        row.open_btn = ob  # type: ignore[attr-defined]
        self.recent_rows.append(ob)
        return row

    def _empty_runs(self) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 26, 0, 26)
        col.setSpacing(8)
        col.addWidget(IconChip("inspect", "accent", 44, 22), 0, Qt.AlignmentFlag.AlignHCenter)
        t = label(tr("dash.no_runs"), "subtitle")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(t)
        c = label(tr("dash.no_runs_caption"), "caption")
        c.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c.setWordWrap(True)
        col.addWidget(c)
        acts = QHBoxLayout()
        acts.setSpacing(10)
        acts.addStretch(1)
        from hrflow.ui.main_window import examples_dir

        ex = examples_dir()
        if ex is not None:
            folder = str(ex)

            def open_examples() -> None:
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

            acts.addWidget(
                button(tr("dash.examples"), "ghost", "folder", tr("dash.examples_tip"), open_examples)
            )
        acts.addWidget(button(tr("dash.inspect_title"), "primary", "upload", "", self.inspect_file.emit))
        acts.addStretch(1)
        col.addSpacing(6)
        col.addLayout(acts)
        return w

    # ------------------------------------------------------------------ actions
    def _scroll_recent(self) -> None:
        card = getattr(self, "recent_card", None)
        if card is not None:
            self.scroll_area.ensureWidgetVisible(card)

    def _open_first(self, latest: list[RunRecord], pred) -> None:
        rec = next((r for r in latest if pred(r)), None)
        if rec is not None:
            self.open_record.emit(rec)


def _parse(iso: str) -> dt.datetime:
    try:
        return dt.datetime.fromisoformat(iso)
    except ValueError:
        return dt.datetime.min


def _latest_per_task(records: list[RunRecord]) -> list[RunRecord]:
    seen: set[str] = set()
    out = []
    for r in records:
        if r.task not in seen:
            seen.add(r.task)
            out.append(r)
    return out


def _by_day(records: list[RunRecord], days: int, weight) -> list[int]:
    today = dt.date.today()
    counts = [0] * days
    for r in records:
        t = _parse(r.when)
        if t == dt.datetime.min:
            continue
        idx = days - 1 - (today - t.date()).days
        if 0 <= idx < days:
            counts[idx] += weight(r)
    return counts


def _runs_by_day(records: list[RunRecord], days: int) -> list[int]:
    return _by_day(records, days, lambda _r: 1)


def _issues_by_day(records: list[RunRecord], days: int) -> list[int]:
    return _by_day(records, days, lambda r: sum(r.counts.get(k, 0) for k in ("error", "review", "warning")))


# ---------------------------------------------------------------------------- Selvedge helpers
def money(d) -> str:
    """A Decimal as written in the sheets: thousands separated, no trailing zero decimals."""
    from decimal import Decimal

    if d is None:
        return "—"
    q = Decimal(d).quantize(Decimal("0.01"))
    text = f"{q:,.2f}"
    return text[:-3] if text.endswith(".00") else text


def signed_money(c) -> str:
    """The difference as the engine recorded it: signed for a change (+500 SAR), plain for a gap."""
    if c.delta is not None:
        sign = "+" if c.delta > 0 else "−" if c.delta < 0 else ""
        return f"{sign}{money(abs(c.delta))} {tr('unit.sar')}"
    return f"{money(c.difference)} {tr('unit.sar')}"


def case_field(c, op_kind: str) -> str:
    """Which field a case is about, in words (reconciliation fields, else the column or day)."""
    if op_kind == "reconcile":
        from hrflow.reconcile.package import field_label

        return field_label(c.column) or c.source_label or tr(f"code.{c.code}")
    return c.day or c.column or tr(f"code.{c.code}")


def _hhmm(iso: str) -> str:
    try:
        t = dt.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    return t.strftime("%H:%M") if t.date() == dt.date.today() else short_date(t.date())


def _when_label(iso: str) -> str:
    return when_text(iso) if iso else "—"


def empty_block(title: str, sub: str) -> QWidget:
    """.empty2: a still woven mark, a title and one plain sentence."""
    w = QFrame()
    w.setObjectName("Empty2")
    col = QVBoxLayout(w)
    col.setContentsMargins(30, 26, 30, 26)
    col.setSpacing(5)
    h = QLabel(title)
    h.setFont(theme.ui_font(16, QFont.Weight.DemiBold))
    h.setAlignment(Qt.AlignmentFlag.AlignCenter)
    col.addWidget(h)
    p = QLabel(sub)
    p.setProperty("role", "muted")
    p.setAlignment(Qt.AlignmentFlag.AlignCenter)
    p.setWordWrap(True)
    col.addWidget(p)
    t = theme.TOKENS[theme.current()]
    w.setStyleSheet(
        f"QFrame#Empty2 {{ border: none; border-top: 1px solid {t['line']}; border-bottom: 1px solid {t['line']}; }}"
    )
    return w


class EventRow(QFrame):
    """.events li: the time in Consolas, then a 2 px thread line and the event over its detail."""

    def __init__(self, when_: str, title: str, detail: str, tone: str) -> None:
        super().__init__()
        self.setObjectName("EventRow")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 9, 0, 10)
        row.setSpacing(13)
        t_ = QLabel(when_)
        t_.setFont(theme.mono_font(12))
        t_.setFixedWidth(47)
        t_.setAlignment(Qt.AlignmentFlag.AlignTop)
        row.addWidget(t_, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(KeyLineTall(tone))
        col = QVBoxLayout()
        col.setSpacing(0)
        a = QLabel(title)
        a.setFont(theme.ui_font(14, QFont.Weight.Medium))
        col.addWidget(a)
        b = QLabel(detail)
        b.setProperty("role", "caption")
        # a Latin file name in the Arabic layout still starts at the reading edge
        side = Qt.AlignmentFlag.AlignRight if is_rtl() else Qt.AlignmentFlag.AlignLeft
        for lab in (a, b):
            lab.setAlignment(Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter)
        col.addWidget(b)
        row.addLayout(col, 1)
        tk = theme.TOKENS[theme.current()]
        self.setStyleSheet(f"QFrame#EventRow {{ border: none; border-bottom: 1px solid {tk['line']}; }}")


class KeyLineTall(KeyLine):
    def __init__(self, tone: str) -> None:
        super().__init__(tone)
        self.setFixedSize(2, 38)
