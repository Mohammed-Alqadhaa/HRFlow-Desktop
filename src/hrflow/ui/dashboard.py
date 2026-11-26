"""Today: where to pick up, what is waiting, and how to start something new.

One calm column: the page name and the date, the jobs in progress (the latest with the page's one
Continue button), the first few cases waiting for a decision, and rows to start new work, each list
one bordered group with hairlines between its rows. The figures and charts of single-file checks
are still here, folded under "Your file checks". Every figure comes from the user's own local
history and store; nothing is invented.
"""

from __future__ import annotations

import datetime as dt
from functools import partial
from typing import Any

from PySide6.QtCore import QLocale, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QMouseEvent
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
from hrflow.ui import motion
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
        self.continue_card: QWidget | None = None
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
            "primary" if primary else "ghost",  # one main button on the page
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
        self.waiting_rows: list[HairRow] = []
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
        records = self.history.load()
        profiles = self.profiles.profiles()
        self.records = records
        body = QWidget()
        body.setObjectName("Transparent")
        center = QHBoxLayout(body)
        center.setContentsMargins(40, 32, 40, 28)
        center.addStretch(1)
        inner = QWidget()
        inner.setMaximumWidth(MAX_WIDTH)
        inner.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        center.addWidget(inner, 100)
        center.addStretch(1)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(28)
        self.attention_rows: list[QPushButton] = []
        self.recent_rows: list[QPushButton] = []
        self.metric_tiles: list[KpiCard] = []
        self.kpis: dict[str, KpiCard] = {}
        self.waiting_rows = []

        jobs = self._jobs_group()
        header = self._header(records)
        lay.addWidget(header)
        sections: list[QWidget] = [header]
        if jobs is not None:
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(10)
            bl.addLayout(self._section(tr("dash.jobs_head")))
            bl.addWidget(jobs)
            lay.addWidget(box)
            sections.append(box)
        waiting = self._waiting_section()
        if waiting is not None:
            lay.addWidget(waiting)
            sections.append(waiting)
        start = self._start_section()
        lay.addWidget(start)
        sections.append(start)

        # single-file checks: figures, chart and the list of runs, folded unless that is all there is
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
        # no standing statistics: the figures open only when asked for
        self.history_box = Expander(tr("dash.history_head"), hist, expanded=False)
        self.history_box.setVisible(bool(records) or bool(profiles))
        lay.addWidget(self.history_box)
        lay.addStretch(1)
        old = self.scroll_area.takeWidget()
        self.scroll_area.setWidget(body)
        if old is not None:
            old.deleteLater()
        self._sections = sections
        motion.enter(self._sections)

    # header ------------------------------------------------------------------
    def _header(self, records: list[RunRecord]) -> QWidget:
        """The page's name, as on every other page, and one quiet line: the date and what waits.

        No greeting: "Good evening" in display type was a welcome heading, not information."""
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        self.title_label = leading(label(tr("nav.home"), "display"))
        col.addWidget(self.title_label)
        line = QHBoxLayout()
        line.setSpacing(8)
        self.subtitle = leading(label(friendly_date(), "muted"))
        line.addWidget(self.subtitle)
        work = getattr(self, "work", None) or {}
        jobs = len(work.get("jobs") or ([work] if work.get("op_id") else []))
        if jobs or work.get("waiting"):
            # one sentence: what is in progress and what waits for a decision
            line.addWidget(label("·", "muted"))
            self.status_line = leading(
                label(tr("dash.status_line", jobs=jobs, waiting=work.get("waiting", 0)), "muted", wrap=True)
            )
            self.status_line.setProperty("dash_status", True)
            line.addWidget(self.status_line, 1)
        else:
            line.addStretch(1)
        col.addLayout(line)
        return w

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
