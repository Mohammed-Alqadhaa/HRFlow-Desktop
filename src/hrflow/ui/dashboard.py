"""Home dashboard — the visual centrepiece.

Every figure comes from the user's own recent runs (``History``) or saved workflows and
states its scope (which run, which file). Charts are drawn only from recorded counts; with no
history, a first-run layout (welcome, task shortcuts, how it works) is shown instead of
sample data.
"""

from __future__ import annotations

import datetime as dt
from functools import partial

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QLinearGradient, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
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
from hrflow.app.tasks import TASK_ICONS, TASKS
from hrflow.i18n import is_rtl, tr
from hrflow.profiles.store import Profile, ProfileStore
from hrflow.ui import motion, theme
from hrflow.ui.charts import SERIES, BarChart, Donut, Segment, StackBar
from hrflow.ui.components import Badge, button, elide, label, section_head
from hrflow.ui.paint import SHADOW_MARGIN, IconChip, Surface, glow, with_alpha
from hrflow.utils.text import isolate

MAX_WIDTH = 1480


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


def friendly_date(d: dt.date | None = None) -> str:
    """Weekday, day and month in the UI language (Latin digits, like the rest of the UI)."""
    from PySide6.QtCore import QLocale

    d = d or dt.date.today()
    loc = QLocale(QLocale.Language.Arabic if is_rtl() else QLocale.Language.English)
    fmt = QLocale.FormatType.LongFormat
    return f"{loc.dayName(d.isoweekday(), fmt)} {d.day} {loc.monthName(d.month, fmt)} {d.year}"


def leading(lab: QLabel) -> QLabel:
    """Pin a label to the reading-start edge even when its text is digits or Latin."""
    side = Qt.AlignmentFlag.AlignRight if is_rtl() else Qt.AlignmentFlag.AlignLeft
    lab.setAlignment(Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter)
    return lab


def greeting(now: dt.datetime | None = None) -> str:
    h = (now or dt.datetime.now()).hour
    return tr("dash.greet_morning" if h < 12 else "dash.greet_afternoon" if h < 18 else "dash.greet_evening")


# ---------------------------------------------------------------------------- pieces
class HeroBanner(QWidget):
    """Brand band: layered indigo gradient, two soft light sources and fine data lines."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(158)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(34, 24, 30, 24)
        self.lay.setSpacing(16)
        self.light = 1.0

    def animate_light(self) -> None:
        def step(v: object) -> None:
            self.light = float(v)  # type: ignore[arg-type]
            self.update()

        self.light = 0.0 if not motion.reduced() else 1.0
        motion.tween(self, 0.0, 1.0, 900, step, key="_hero_light")

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rtl = is_rtl()
        g = QLinearGradient(r.topRight() if rtl else r.topLeft(), r.bottomLeft() if rtl else r.bottomRight())
        g.setColorAt(0.0, theme.qcolor("hero_a"))
        g.setColorAt(0.5, theme.qcolor("hero_b"))
        g.setColorAt(1.0, theme.qcolor("hero_c"))
        p.setPen(QPen(theme.qcolor("hero_stroke"), 1))
        p.setBrush(g)
        p.drawRoundedRect(r, 18, 18)
        p.save()
        clip = r.adjusted(1, 1, -1, -1)
        from hrflow.ui.paint import rounded

        p.setClipPath(rounded(clip, 17))
        dark = theme.current() == "dark"
        k = self.light
        far = r.left() + r.width() * 0.08 if rtl else r.right() - r.width() * 0.08

        def mx(x: float) -> float:
            return r.left() + r.right() - x if rtl else x

        glow(p, QPointF(far, r.top() - 30), 260, theme.qcolor("glow_a"), int((120 if dark else 95) * k))
        glow(
            p,
            QPointF(mx(r.right() - r.width() * 0.32), r.bottom() + 70),
            230,
            theme.qcolor("glow_b"),
            int(70 * k),
        )
        # fine "data lines": three smooth curves fading towards the text side
        for i in range(3):
            pen_c = with_alpha(theme.qcolor("highlight" if dark else "accent"), int((26 - i * 6) * k))
            p.setPen(QPen(pen_c, 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            from PySide6.QtGui import QPainterPath

            path = QPainterPath()
            y0 = r.bottom() - 26 - i * 16
            path.moveTo(mx(r.left() + r.width() * 0.45), y0 + 20)
            path.cubicTo(
                QPointF(mx(r.left() + r.width() * 0.62), y0 - 40 - i * 6),
                QPointF(mx(r.left() + r.width() * 0.78), y0 + 30),
                QPointF(mx(r.right() + 10), y0 - 34 - i * 10),
            )
            p.drawPath(path)
        # dot grid near the far edge
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(with_alpha(theme.qcolor("highlight" if dark else "accent"), int((30 if dark else 34) * k)))
        for row in range(4):
            for col in range(7):
                x = mx(r.right() - 34 - col * 14)
                y = r.top() + 26 + row * 14
                p.drawEllipse(QPointF(x, y), 1.3, 1.3)
        p.restore()
        p.end()


class KpiCard(Surface):
    """Key figure with icon, animated value, explicit scope and an optional mini chart."""

    def __init__(self, key: str, title: str, icon_name: str, tone: str) -> None:
        super().__init__(padding=16, spacing=6, clickable=True)
        self.key = key
        self.setAccessibleName(title)
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(IconChip(icon_name, tone, 30, 16))
        self.title = label(title, "caption")
        head.addWidget(self.title, 1)
        self.lay.addLayout(head)
        self.value = label("0", "metric")
        self.lay.addWidget(self.value)
        self.scope = label("", "caption")
        self.scope.setWordWrap(True)
        self.extra = QVBoxLayout()
        self.extra.setSpacing(6)
        self.lay.addLayout(self.extra)
        self.lay.addWidget(self.scope)
        self.lay.addStretch(1)
        self.setMinimumHeight(150)

    def set_value(self, n: int | None, scope: str) -> None:
        self.scope.setText(scope)
        if n is None:
            self.value.setText("—")
            return
        self.value.setText(f"{n:,}")
        motion.count_up(self, n, lambda v: self.value.setText(f"{round(v):,}"))


class TimelineItem(QWidget):
    """One recent run on a vertical timeline; the dot shows its status."""

    def __init__(self, rec: RunRecord, last: bool, on_open) -> None:
        super().__init__()
        self.tone = "error" if rec.counts.get("error") else ("review" if rec.unresolved else "success")
        self.last = last
        lay = QHBoxLayout(self)
        lay.setContentsMargins(30, 6, 0, 6) if not is_rtl() else lay.setContentsMargins(0, 6, 30, 6)
        lay.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(label(tr("task." + rec.task), "body"))
        meta = f"{isolate(rec.files_label)} · {when_text(rec.when)}"
        col.addWidget(elide(meta))
        lay.addLayout(col, 1)
        if rec.unresolved:
            lay.addWidget(Badge(tr("dash.n_open", n=rec.unresolved), "review"))
        else:
            lay.addWidget(Badge(tr("dash.clean"), "success"))
        if rec.exported:
            b = Badge("↗", "info")
            b.setToolTip(tr("dash.exported_to", path=rec.exported))
            lay.addWidget(b)
        self.open_btn = button(tr("dash.open"), "subtle", "refresh", tr("dash.open_tip"), on_open)
        lay.addWidget(self.open_btn)

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = self.width() - 11 if is_rtl() else 11
        cy = self.height() / 2
        p.setPen(QPen(theme.qcolor("stroke_strong"), 1.4))
        p.drawLine(
            QPointF(x, 0 if self.property("first") is not True else cy),
            QPointF(x, cy if self.last else self.height()),
        )
        c = theme.qcolor(self.tone)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(with_alpha(c, 50))
        p.drawEllipse(QPointF(x, cy), 7.5, 7.5)
        p.setBrush(c)
        p.drawEllipse(QPointF(x, cy), 4, 4)
        p.end()


class QuickAction(Surface):
    def __init__(
        self, icon_name: str, title: str, caption: str, tone: str = "accent", large: bool = False
    ) -> None:
        super().__init__(
            padding=12 if not large else 16,
            spacing=12,
            clickable=True,
            horizontal=True,
            radius=12,
            shadow=0.35,
        )
        self.setAccessibleName(title)
        self.lay.addWidget(
            IconChip(icon_name, tone, 36 if large else 32, 18 if large else 16),
            0,
            Qt.AlignmentFlag.AlignTop if large else Qt.AlignmentFlag.AlignVCenter,
        )
        col = QVBoxLayout()
        col.setSpacing(2)
        head = label(title, "subtitle" if large else "body")
        head.setWordWrap(True)
        col.addWidget(head)
        cap = label(caption, "caption")
        cap.setWordWrap(True)
        col.addWidget(cap)
        col.addStretch(1)
        self.lay.addLayout(col, 1)
        self.setToolTip(caption)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)


class StepsArt(QWidget):
    """First-run 'how it works': three numbered steps joined by a gradient rail."""

    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)
        for icon_name, key, tone in (
            ("upload", "dash.step_import", "accent"),
            ("review", "dash.step_review", "teal"),
            ("export", "dash.step_export", "violet"),
        ):
            row = QHBoxLayout()
            row.setSpacing(14)
            row.addWidget(IconChip(icon_name, tone, 40, 20))
            row.addWidget(label(tr(key), "body"), 1)
            lay.addLayout(row)

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = self.width() - 20 if is_rtl() else 20
        g = QLinearGradient(QPointF(x, 30), QPointF(x, self.height() - 30))
        g.setColorAt(0, theme.qcolor("accent"))
        g.setColorAt(0.5, theme.qcolor("teal"))
        g.setColorAt(1, theme.qcolor("violet"))
        p.setPen(QPen(g, 2, Qt.PenStyle.DotLine))
        p.drawLine(QPointF(x, 42), QPointF(x, self.height() - 42))
        p.end()


# ---------------------------------------------------------------------------- dashboard
class Dashboard(QWidget):
    inspect_file = Signal()
    open_task = Signal(str)
    open_record = Signal(object)
    quick_run = Signal(object)
    manage_workflows = Signal()

    def __init__(self, history: History, profiles: ProfileStore) -> None:
        super().__init__()
        self.history = history
        self.profiles = profiles
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll_area)
        self.refresh()

    # ------------------------------------------------------------------ build
    def refresh(self) -> None:
        records = self.history.load()
        profiles = self.profiles.profiles()
        body = QWidget()
        center = QHBoxLayout(body)
        center.setContentsMargins(26, 20, 26, 28)
        inner = QWidget()
        inner.setMaximumWidth(MAX_WIDTH)
        center.addWidget(inner)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)
        self.attention_rows: list[QPushButton] = []
        self.recent_rows: list[QPushButton] = []
        self.metric_tiles: list[KpiCard] = []
        self.kpis: dict[str, KpiCard] = {}
        self.quick_actions: dict[str, QuickAction] = {}
        sections: list[QWidget] = []

        hero = self._hero(records, profiles)
        hero_wrap = QWidget()
        hw = QVBoxLayout(hero_wrap)
        m = SHADOW_MARGIN  # align with the painted cards, which reserve room for their shadow
        hw.setContentsMargins(m, 0, m, 0)
        hw.addWidget(hero)
        lay.addWidget(hero_wrap)
        sections.append(hero_wrap)
        if records:
            kpi_row = self._kpi_row(records, profiles)
            lay.addWidget(kpi_row)
            sections.extend(self.metric_tiles)
            grid = QGridLayout()
            grid.setHorizontalSpacing(4)
            grid.setVerticalSpacing(4)
            grid.setColumnStretch(0, 5)
            grid.setColumnStretch(1, 3)
            cells = [
                (self._activity_card(records), 0, 0),
                (self._expiry_card(records), 0, 1),
                (self._attention_card(records), 1, 0),
                (self._issue_card(records), 1, 1),
                (self._recent_card(records), 2, 0),
                (self._actions_card(profiles, compact=True), 2, 1),
            ]
            for w, r, c in cells:
                grid.addWidget(w, r, c)
                sections.append(w)
            lay.addLayout(grid)
        else:
            row = QHBoxLayout()
            row.setSpacing(4)
            a = self._actions_card(profiles, compact=False)
            b = self._how_card()
            row.addWidget(a, 5)
            row.addWidget(b, 3)
            lay.addLayout(row)
            tasks = self._all_tasks_card()
            lay.addWidget(tasks)
            sections += [a, b, tasks]
        lay.addStretch(1)
        old = self.scroll_area.takeWidget()
        self.scroll_area.setWidget(body)
        if old is not None:
            old.deleteLater()
        self._sections = sections
        hero.animate_light()
        motion.stagger_in(sections, step=40, dy=14)

    # hero -----------------------------------------------------------------
    def _hero(self, records: list[RunRecord], profiles: list[Profile]) -> HeroBanner:
        hero = HeroBanner()
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(
            leading(label(friendly_date().upper() if not is_rtl() else friendly_date(), "overline"))
        )
        if records:
            title = greeting()
            week = sum(1 for r in records if _parse(r.when) >= dt.datetime.now() - dt.timedelta(days=7))
            open_items = sum(r.unresolved for r in _latest_per_task(records))
            sub = (
                tr("dash.hero_summary", runs=week, open=f"{open_items:,}")
                if open_items
                else tr("dash.hero_clear", runs=week)
            )
        else:
            title, sub = tr("dash.welcome"), tr("dash.welcome_sub")
        self.hero_title = leading(label(title, "hero"))
        col.addWidget(self.hero_title)
        s = leading(label(sub, "muted"))
        s.setWordWrap(True)
        col.addWidget(s)
        col.addStretch(1)
        hero.lay.addLayout(col, 1)
        acts = QHBoxLayout()
        acts.setSpacing(10)
        if profiles:
            qr = button(
                tr("dash.quick_run"), "ghost", "play", tr("dash.quick_run_tip"), icon_tone="accent_fg"
            )
            menu = QMenu(qr)
            for p in profiles[:8]:
                menu.addAction(f"{p.name}  ·  {tr('task.' + p.task)}", partial(self.quick_run.emit, p))
            menu.addSeparator()
            menu.addAction(tr("dash.manage"), self.manage_workflows.emit)
            qr.setMenu(menu)
            self.quick_run_btn = qr
            acts.addWidget(qr)
        elif not records:
            from hrflow.ui.main_window import examples_dir

            ex = examples_dir()
            if ex is not None:
                folder = str(ex)

                def open_examples() -> None:
                    QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

                eb = button(
                    tr("dash.examples"),
                    "ghost",
                    "folder",
                    tr("dash.examples_tip"),
                    open_examples,
                    icon_tone="accent_fg",
                )
                acts.addWidget(eb)
        self.inspect_btn = button(
            tr("dash.inspect_title"), "primary", "upload", tr("shortcut.open"), self.inspect_file.emit
        )
        self.inspect_btn.setMinimumHeight(38)
        acts.addWidget(self.inspect_btn)
        hero.lay.addLayout(acts)
        return hero

    # key figures ------------------------------------------------------------
    def _kpi_row(self, records: list[RunRecord], profiles: list[Profile]) -> QWidget:
        row_w = QWidget()
        row = QHBoxLayout(row_w)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        latest = _latest_per_task(records)
        errs = sum(r.counts.get("error", 0) for r in latest)
        revs = sum(r.counts.get("review", 0) for r in latest)
        unresolved = errs + revs

        open_card = KpiCard("open", tr("kpi.open"), "review", "review" if unresolved else "success")
        open_card.set_value(unresolved, tr("kpi.latest_each"))
        bar = StackBar(8)
        bar.set_data([Segment(tr("sev.error"), errs, "error"), Segment(tr("sev.review"), revs, "review")])
        open_card.extra.addWidget(bar)
        legend = QHBoxLayout()
        legend.setSpacing(12)
        for n, key, tone in ((errs, "sev.error", "error"), (revs, "sev.review", "review")):
            legend.addWidget(label(f"● {n:,} {tr(key)}", "caption", tone))
        legend.addStretch(1)
        open_card.extra.addLayout(legend)
        open_card.clicked.connect(lambda: self._open_first(latest, lambda r: r.unresolved > 0))

        err_card = KpiCard("errors", tr("kpi.errors"), "error", "error" if errs else "success")
        with_err = sum(1 for r in latest if r.counts.get("error"))
        err_card.set_value(errs, tr("kpi.errors_tasks", n=with_err) if errs else tr("kpi.latest_each"))
        err_card.clicked.connect(lambda: self._open_first(latest, lambda r: r.counts.get("error", 0) > 0))

        exp_card = KpiCard("expiring", tr("kpi.expiring"), "expiry", "review")
        exp = next((r for r in records if r.task in ("contracts", "documents")), None)
        if exp is None:
            exp_card.set_value(None, tr("dash.expiry_empty"))
            exp_card.clicked.connect(lambda: self.open_task.emit("contracts"))
        else:
            n30 = exp.expiry.get("expiry.within:30", 0)
            expired = exp.expiry.get("expiry.expired", 0)
            scope = f"{tr('task.' + exp.task)} · {isolate(exp.files_label)}"
            if expired:
                scope = tr("kpi.expired_plus", n=expired) + " · " + scope
            exp_card.set_value(n30, scope)
            exp_card.clicked.connect(partial(self.open_record.emit, exp))

        runs_card = KpiCard("runs", tr("kpi.runs"), "history", "teal")
        days = _runs_by_day(records, 7)
        runs_card.set_value(sum(days), tr("kpi.exported", n=sum(1 for r in records if r.exported)))
        spark = BarChart(compact=True)
        spark.set_data([("", float(v), "") for v in days])
        runs_card.extra.addWidget(spark)
        runs_card.clicked.connect(self._scroll_recent)

        for card, stretch in ((open_card, 4), (err_card, 3), (exp_card, 3), (runs_card, 3)):
            row.addWidget(card, stretch)
            self.metric_tiles.append(card)
            self.kpis[card.key] = card
        return row_w

    # analytics -----------------------------------------------------------------
    def _activity_card(self, records: list[RunRecord]) -> Surface:
        card = Surface(padding=18, spacing=12)
        card.lay.addLayout(
            section_head(tr("chart.activity"), tr("chart.activity_scope"), "history", "accent")
        )
        today = dt.date.today()
        days = _runs_by_day(records, 14)
        items = []
        for i, n in enumerate(days):
            d = today - dt.timedelta(days=13 - i)
            items.append((str(d.day), float(n), tr("chart.runs_tip", date=d.strftime("%Y-%m-%d"), n=n)))
        self.activity_chart = BarChart()
        self.activity_chart.set_data(items)
        card.lay.addWidget(self.activity_chart, 1)
        card.setMinimumHeight(240)
        return card

    def _issue_card(self, records: list[RunRecord]) -> Surface:
        card = Surface(padding=18, spacing=12)
        card.lay.addLayout(section_head(tr("chart.issue_mix"), tr("kpi.latest_each"), "filter", "violet"))
        totals: dict[str, int] = {}
        for r in _latest_per_task(records):
            for code, n in r.codes.items():
                totals[code] = totals.get(code, 0) + n
        if not totals:
            card.lay.addWidget(label(tr("chart.issue_empty"), "body"))
            card.lay.addWidget(label(tr("chart.issue_empty_caption"), "caption"))
            card.lay.addStretch(1)
            return card
        ranked = sorted(totals.items(), key=lambda kv: -kv[1])
        top = ranked[:5]
        rest = sum(n for _c, n in ranked[5:])
        segs = [Segment(tr("code." + c), n, SERIES[i]) for i, (c, n) in enumerate(top)]
        if rest:
            segs.append(Segment(tr("chart.issue_other"), rest, "text3"))
        row = QHBoxLayout()
        row.setSpacing(16)
        self.issue_donut = Donut(124, 13)
        self.issue_donut.set_data(segs, f"{sum(totals.values()):,}", tr("chart.issues"))
        row.addWidget(self.issue_donut, 0, Qt.AlignmentFlag.AlignTop)
        legend = QVBoxLayout()
        legend.setSpacing(5)
        for s in segs:
            line = QHBoxLayout()
            line.setSpacing(8)
            dot = label("●", None, s.tone if s.tone != "text3" else None)
            line.addWidget(dot)
            name = elide(s.label)
            line.addWidget(name, 1)
            line.addWidget(label(f"{int(s.value):,}", "body"))
            legend.addLayout(line)
        legend.addStretch(1)
        row.addLayout(legend, 1)
        card.lay.addLayout(row)
        card.lay.addStretch(1)
        return card

    def _expiry_card(self, records: list[RunRecord]) -> Surface:
        card = Surface(padding=18, spacing=12)
        card.lay.addLayout(section_head(tr("dash.expiry"), "", "expiry", "review"))
        r = next((x for x in records if x.task in ("contracts", "documents")), None)
        if r is None:
            card.lay.addWidget(label(tr("dash.expiry_empty"), "body"))
            card.lay.addWidget(label(tr("dash.expiry_empty_caption"), "caption"))
            card.lay.addStretch(1)
            go = button(
                tr("dash.check_expiry"),
                "ghost",
                "chevron_right",
                on_click=lambda: self.open_task.emit("contracts"),
            )
            card.lay.addWidget(go, 0, Qt.AlignmentFlag.AlignLeading)
            return card
        e = r.expiry
        bins = [
            ("expiry.expired", "exp.expired", "error"),
            ("expiry.within:30", "exp.d30", "review"),
            ("expiry.within:60", "exp.d60", "accent"),
            ("expiry.within:90", "exp.d90", "teal"),
        ]
        bar = StackBar(10)
        bar.set_data([Segment(tr(lk), e.get(k, 0), tone) for k, lk, tone in bins])
        card.lay.addWidget(bar)
        nums = QGridLayout()
        nums.setHorizontalSpacing(10)
        for i, (k, lk, tone) in enumerate(bins):
            v = label(f"{e.get(k, 0):,}", "title", tone if e.get(k, 0) else None)
            nums.addWidget(v, 0, i)
            nums.addWidget(label(tr(lk), "caption"), 1, i)
        card.lay.addLayout(nums)
        missing = e.get("expiry.missing", 0)
        if missing:
            card.lay.addWidget(label(tr("exp.missing", n=missing), "caption", "review"))
        card.lay.addStretch(1)
        src = QHBoxLayout()
        src.setSpacing(10)
        src.addWidget(IconChip(TASK_ICONS.get(r.task, "file"), "accent", 30, 15))
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(tr("task." + r.task), "body"))
        col.addWidget(elide(f"{isolate(r.files_label)} · {when_text(r.when)}"))
        src.addLayout(col, 1)
        src.addWidget(
            button(tr("exp.open"), "subtle", "chevron_right", on_click=partial(self.open_record.emit, r))
        )
        card.lay.addLayout(src)
        return card

    # lists -------------------------------------------------------------------
    def _attention_card(self, records: list[RunRecord]) -> Surface:
        card = Surface(padding=18, spacing=8)
        card.lay.addLayout(section_head(tr("dash.attention"), tr("kpi.latest_each"), "review", "error"))
        items = [r for r in _latest_per_task(records) if r.unresolved][:5]
        if not items:
            row = QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(IconChip("success", "success", 36, 18))
            col = QVBoxLayout()
            col.addWidget(label(tr("dash.attention_empty"), "body"))
            col.addWidget(label(tr("dash.attention_empty_caption"), "caption"))
            row.addLayout(col, 1)
            card.lay.addLayout(row)
            card.lay.addStretch(1)
            return card
        for r in items:
            row = QHBoxLayout()
            row.setSpacing(12)
            tone = "error" if r.counts.get("error") else "review"
            row.addWidget(IconChip(TASK_ICONS.get(r.task, "file"), tone, 32, 16))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(tr("task." + r.task), "body"))
            col.addWidget(elide(f"{isolate(r.files_label)} · {when_text(r.when)}"))
            row.addLayout(col, 1)
            if r.counts.get("error"):
                row.addWidget(Badge(n_errors(r.counts["error"]), "error"))
            if r.counts.get("review"):
                row.addWidget(Badge(tr("dash.n_review", n=r.counts["review"]), "review"))
            b = button(
                tr("dash.review"), "subtle", "chevron_right", on_click=partial(self.open_record.emit, r)
            )
            self.attention_rows.append(b)
            row.addWidget(b)
            card.lay.addLayout(row)
        card.lay.addStretch(1)
        return card

    def _recent_card(self, records: list[RunRecord]) -> Surface:
        card = Surface(padding=18, spacing=4)
        self.recent_card = card
        card.lay.addLayout(section_head(tr("dash.recent"), "", "history", "teal"))
        shown = records[:6]
        for i, r in enumerate(shown):
            item = TimelineItem(r, i == len(shown) - 1, partial(self.open_record.emit, r))
            item.setProperty("first", i == 0)
            self.recent_rows.append(item.open_btn)
            card.lay.addWidget(item)
        card.lay.addStretch(1)
        return card

    def _actions_card(self, profiles: list[Profile], compact: bool) -> Surface:
        card = Surface(padding=18, spacing=10)
        title = tr("dash.quick_actions") if compact else tr("dash.start_with")
        card.lay.addLayout(section_head(title, "", "play", "accent"))
        grid = QGridLayout()
        grid.setSpacing(2)
        acts = [
            ("inspect", "inspect", "accent"),
            ("attendance", "attendance", "teal"),
            ("clean", "employees", "violet"),
            ("compare", "compare", "accent"),
            ("payroll", "payroll", "review"),
            ("contracts", "file", "teal"),
        ]
        cols = 2 if compact else 3
        for c in range(cols):
            grid.setColumnStretch(c, 1)
        for i, (tid, ic, tone) in enumerate(acts):
            qa = QuickAction(ic, tr(TASKS[tid].title), tr("short." + tid), tone, large=not compact)
            qa.clicked.connect(partial(self._action, tid))
            self.quick_actions[tid] = qa
            grid.addWidget(qa, i // cols, i % cols)
        card.lay.addLayout(grid)
        if profiles:
            wf = QuickAction(
                "bookmark", tr("dash.saved_workflows"), tr("dash.quick_run_tip"), "violet", not compact
            )
            wf.clicked.connect(self.manage_workflows.emit)
            self.quick_actions["workflows"] = wf
            card.lay.addWidget(wf)
        card.lay.addStretch(1)
        return card

    def _all_tasks_card(self) -> Surface:
        from hrflow.app.tasks import GROUPS

        card = Surface(padding=18, spacing=10)
        card.lay.addLayout(section_head(tr("dash.all_tasks"), "", "workflow", "violet"))
        grid = QGridLayout()
        grid.setSpacing(8)
        cols = 4
        for c in range(cols):
            grid.setColumnStretch(c, 1)
        self.task_tiles: dict[str, QPushButton] = {}
        tasks = [t for _g, _l, _i, ts in GROUPS for t in ts]
        for i, tid in enumerate(tasks):
            b = button(
                tr(TASKS[tid].title),
                "tile",
                TASK_ICONS[tid],
                tr("short." + tid),
                partial(self.open_task.emit, tid),
                icon_tone="accent_fg",
            )
            b.setMinimumHeight(42)
            self.task_tiles[tid] = b
            grid.addWidget(b, i // cols, i % cols)
        card.lay.addLayout(grid)
        return card

    def _how_card(self) -> Surface:
        card = Surface(padding=22, spacing=18)
        card.lay.addLayout(section_head(tr("dash.how"), "", "info", "teal"))
        card.lay.addWidget(StepsArt())
        card.lay.addStretch(1)
        pill = QHBoxLayout()
        pill.setSpacing(8)
        pill.addWidget(IconChip("lock", "success", 26, 14))
        pill.addWidget(label(tr("dash.private"), "caption"), 1)
        card.lay.addLayout(pill)
        return card

    # ------------------------------------------------------------------ actions
    def _action(self, tid: str) -> None:
        if tid == "inspect":
            self.inspect_file.emit()
        else:
            self.open_task.emit(tid)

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


def _runs_by_day(records: list[RunRecord], days: int) -> list[int]:
    today = dt.date.today()
    counts = [0] * days
    for r in records:
        d = _parse(r.when).date() if _parse(r.when) != dt.datetime.min else None
        if d is None:
            continue
        idx = days - 1 - (today - d).days
        if 0 <= idx < days:
            counts[idx] += 1
    return counts
