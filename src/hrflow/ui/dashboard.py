"""Home dashboard: start actions, saved workflows, items needing review, expiries and recent work.

Every figure comes from the user's own recent runs (``History``) or saved workflows; when
there is no data, a short empty state with a useful action is shown instead.
"""

from __future__ import annotations

import datetime as dt
from functools import partial

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from hrflow.app.history import History, RunRecord
from hrflow.app.tasks import GROUPS, TASK_ICONS, TASKS
from hrflow.i18n import language, tr
from hrflow.profiles.store import Profile, ProfileStore
from hrflow.ui import motion
from hrflow.ui.components import (
    Badge,
    Card,
    EmptyState,
    MetricTile,
    SectionHeader,
    button,
    divider,
    icon_label,
    label,
)
from hrflow.utils.text import isolate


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
        lay = QVBoxLayout(body)
        lay.setContentsMargins(28, 22, 28, 28)
        lay.setSpacing(18)

        head = QVBoxLayout()
        head.setSpacing(2)
        head.addWidget(label(tr("dash.title"), "display"))
        today = dt.date.today()
        head.addWidget(label(tr("dash.subtitle", date=today.strftime("%Y-%m-%d")), "caption"))
        lay.addLayout(head)

        hero = QHBoxLayout()
        hero.setSpacing(14)
        hero.addWidget(self._inspect_card(), 1)
        hero.addWidget(self._quick_run_card(profiles, records), 1)
        lay.addLayout(hero)

        if records:
            lay.addLayout(self._metrics(records, profiles))

        mid = QHBoxLayout()
        mid.setSpacing(14)
        mid.addWidget(self._attention_card(records), 3)
        mid.addWidget(self._expiry_card(records), 2)
        lay.addLayout(mid)
        lay.addWidget(self._recent_card(records))
        lay.addWidget(self._tasks_card())
        lay.addStretch(1)
        old = self.scroll_area.takeWidget()
        self.scroll_area.setWidget(body)
        if old is not None:
            old.deleteLater()
        motion.fade_in(body, motion.NORMAL)

    def _inspect_card(self) -> Card:
        card = Card(padding=20, spacing=10)
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addWidget(icon_label("inspect", "accent_fg", 30), 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(label(tr("dash.inspect_title"), "title"))
        col.addWidget(label(tr("dash.inspect_caption"), "muted", wrap=True))
        row.addLayout(col, 1)
        card.lay.addLayout(row)
        card.lay.addStretch(1)
        actions = QHBoxLayout()
        self.inspect_btn = button(
            tr("dash.inspect_action"), "primary", "upload", tr("shortcut.open"), self.inspect_file.emit
        )
        actions.addWidget(self.inspect_btn)
        actions.addStretch(1)
        card.lay.addLayout(actions)
        card.setMinimumHeight(150)
        return card

    def _quick_run_card(self, profiles: list[Profile], records: list[RunRecord]) -> Card:
        card = Card(padding=20, spacing=8)
        card.lay.addWidget(
            SectionHeader(
                tr("dash.quick_run"),
                tr("dash.manage") if profiles else "",
                self.manage_workflows.emit,
                "bookmark",
            )
        )
        if not profiles:
            card.lay.addWidget(label(tr("dash.quick_run_empty"), "muted", wrap=True))
            card.lay.addStretch(1)
            return card
        last_used = {r.profile_id: r.when for r in reversed(records) if r.profile_id}
        ordered = sorted(profiles, key=lambda p: last_used.get(p.id, p.updated or ""), reverse=True)
        self.workflow_buttons: dict[str, object] = {}
        for p in ordered[:3]:
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(icon_label(TASK_ICONS.get(p.task, "workflow"), "text2", 18))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(p.name, "body"))
            used = last_used.get(p.id)
            meta = tr("task." + p.task) + (f" · {tr('dash.last_used', when=when_text(used))}" if used else "")
            col.addWidget(label(meta, "caption"))
            row.addLayout(col, 1)
            b = button(
                tr("dash.run_new_file"),
                None,
                "play",
                tr("dash.run_new_file_tip"),
                partial(self.quick_run.emit, p),
                icon_tone="accent_fg",
            )
            self.workflow_buttons[p.id] = b
            row.addWidget(b)
            card.lay.addLayout(row)
        if len(ordered) > 3:
            card.lay.addWidget(label(tr("dash.more_workflows", count=len(ordered) - 3), "caption"))
        card.lay.addStretch(1)
        return card

    def _metrics(self, records: list[RunRecord], profiles: list[Profile]) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(14)
        week_ago = dt.datetime.now() - dt.timedelta(days=7)
        recent = [r for r in records if _parse(r.when) >= week_ago]
        latest = _latest_per_task(records)
        unresolved = sum(r.unresolved for r in latest)
        exported = sum(1 for r in records if r.exported)
        tiles = [
            (f"{len(recent):,}", tr("dash.metric_runs"), "history", "text2", self._scroll_recent),
            (
                f"{unresolved:,}",
                tr("dash.metric_unresolved"),
                "review",
                "review" if unresolved else "success",
                lambda: self._open_first_unresolved(latest),
            ),
            (
                f"{len(profiles):,}",
                tr("dash.metric_workflows"),
                "bookmark",
                "text2",
                self.manage_workflows.emit,
            ),
            (f"{exported:,}", tr("dash.metric_exports"), "export", "text2", self._scroll_recent),
        ]
        self.metric_tiles: list[MetricTile] = []
        for i, (v, cap, ic, tone, fn) in enumerate(tiles):
            t = MetricTile(v, cap, ic, tone)
            t.clicked.connect(lambda _c=False, f=fn: f())
            self.metric_tiles.append(t)
            grid.addWidget(t, 0, i)
        return grid

    def _attention_card(self, records: list[RunRecord]) -> Card:
        card = Card(padding=18, spacing=6)
        card.lay.addWidget(SectionHeader(tr("dash.attention"), icon_name="review"))
        items = [r for r in _latest_per_task(records) if r.unresolved][:5]
        self.attention_rows: list[object] = []
        if not items:
            card.lay.addWidget(
                EmptyState(
                    "success", tr("dash.attention_empty"), tr("dash.attention_empty_caption"), compact=True
                )
            )
            return card
        for i, r in enumerate(items):
            if i:
                card.lay.addWidget(divider())
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(icon_label(TASK_ICONS.get(r.task, "file"), "text2", 18))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(tr("task." + r.task), "body"))
            col.addWidget(label(f"{isolate(r.files_label)} · {when_text(r.when)}", "caption"))
            row.addLayout(col, 1)
            if r.counts.get("error"):
                row.addWidget(Badge(tr("dash.n_errors", n=r.counts["error"]), "error"))
            if r.counts.get("review"):
                row.addWidget(Badge(tr("dash.n_review", n=r.counts["review"]), "review"))
            b = button(
                tr("dash.review"),
                "subtle",
                "chevron_right",
                on_click=partial(self.open_record.emit, r),
            )
            self.attention_rows.append(b)
            row.addWidget(b)
            card.lay.addLayout(row)
        card.lay.addStretch(1)
        return card

    def _expiry_card(self, records: list[RunRecord]) -> Card:
        card = Card(padding=18, spacing=8)
        card.lay.addWidget(SectionHeader(tr("dash.expiry"), icon_name="expiry"))
        shown = 0
        for task in ("contracts", "documents"):
            r = next((x for x in records if x.task == task), None)
            if r is None:
                continue
            shown += 1
            row = QHBoxLayout()
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(tr("task." + task), "body"))
            col.addWidget(label(f"{isolate(r.files_label)} · {when_text(r.when)}", "caption"))
            row.addLayout(col, 1)
            b = button("", "subtle", "chevron_right", tr("dash.review"), partial(self.open_record.emit, r))
            b.setFixedWidth(36)
            row.addWidget(b)
            card.lay.addLayout(row)
            badges = QHBoxLayout()
            badges.setSpacing(6)
            e = r.expiry
            for key, tone in (
                ("expiry.expired", "error"),
                ("expiry.within:30", "review"),
                ("expiry.within:60", "warning"),
                ("expiry.within:90", "info"),
            ):
                n = e.get(key, 0)
                if n:
                    days = key.split(":")[1] if ":" in key else ""
                    text = tr("dash.expired_n", n=n) if not days else tr("dash.within_n", n=n, days=days)
                    badges.addWidget(Badge(text, tone))
            if not any(e.get(k) for k in e):
                badges.addWidget(Badge(tr("dash.nothing_expiring"), "success"))
            badges.addStretch(1)
            card.lay.addLayout(badges)
        if not shown:
            card.lay.addWidget(
                EmptyState("expiry", tr("dash.expiry_empty"), tr("dash.expiry_empty_caption"), compact=True)
            )
            go = button(
                tr("dash.check_expiry"),
                None,
                "chevron_right",
                on_click=lambda: self.open_task.emit("contracts"),
            )
            card.lay.addWidget(go, 0, Qt.AlignmentFlag.AlignHCenter)
        card.lay.addStretch(1)
        return card

    def _recent_card(self, records: list[RunRecord]) -> Card:
        card = Card(padding=18, spacing=6)
        self.recent_card = card
        card.lay.addWidget(SectionHeader(tr("dash.recent"), icon_name="history"))
        if not records:
            card.lay.addWidget(
                EmptyState("history", tr("dash.recent_empty"), tr("dash.recent_empty_caption"), compact=True)
            )
            return card
        self.recent_rows: list[object] = []
        for i, r in enumerate(records[:8]):
            if i:
                card.lay.addWidget(divider())
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(icon_label(TASK_ICONS.get(r.task, "file"), "text2", 18))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(tr("task." + r.task), "body"))
            col.addWidget(label(isolate(r.files_label), "caption"))
            row.addLayout(col, 1)
            if r.unresolved:
                row.addWidget(Badge(tr("dash.n_open", n=r.unresolved), "review"))
            else:
                row.addWidget(Badge(tr("dash.clean"), "success"))
            if r.exported:
                ex = icon_label("export", "text3", 16)
                ex.setToolTip(tr("dash.exported_to", path=r.exported))
                row.addWidget(ex)
            row.addWidget(label(when_text(r.when), "caption"))
            b = button(
                tr("dash.open"),
                "subtle",
                "refresh",
                tr("dash.open_tip"),
                partial(self.open_record.emit, r),
            )
            self.recent_rows.append(b)
            row.addWidget(b)
            card.lay.addLayout(row)
        return card

    def _tasks_card(self) -> QWidget:
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(SectionHeader(tr("dash.all_tasks"), icon_name="workflow"))
        grid = QGridLayout()
        grid.setSpacing(10)
        tasks = [t for _g, _l, _i, ts in GROUPS for t in ts]
        cols = 4
        self.task_tiles: dict[str, object] = {}
        for i, tid in enumerate(tasks):
            b = button(
                tr(TASKS[tid].title),
                "tile",
                TASK_ICONS[tid],
                tr("short." + tid),
                partial(self.open_task.emit, tid),
                icon_tone="accent_fg",
            )
            b.setMinimumHeight(44)
            self.task_tiles[tid] = b
            grid.addWidget(b, i // cols, i % cols)
        lay.addLayout(grid)
        return wrap

    # ------------------------------------------------------------------ actions
    def _scroll_recent(self) -> None:
        card = getattr(self, "recent_card", None)
        if card is not None:
            self.scroll_area.ensureWidgetVisible(card)

    def _open_first_unresolved(self, latest: list[RunRecord]) -> None:
        rec = next((r for r in latest if r.unresolved), None)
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


_ = language
