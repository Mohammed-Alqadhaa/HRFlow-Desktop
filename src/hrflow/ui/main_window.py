"""Application shell: collapsible sidebar, pages with transitions, command palette and shortcuts."""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QCloseEvent,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
    QShortcut,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hrflow import APP_NAME, __version__
from hrflow.app.history import History, RunRecord
from hrflow.app.tasks import GROUPS, TASK_ICONS, TASKS, group_of
from hrflow.i18n import is_rtl, tr
from hrflow.profiles.store import Profile, ProfileStore
from hrflow.ui import dialogs, icons, motion, theme
from hrflow.ui.chrome import Chrome
from hrflow.ui.components import button, icon_button
from hrflow.ui.dashboard import Dashboard
from hrflow.ui.guards import RingButton
from hrflow.ui.inbox_page import OPEN_STATES, InboxPage
from hrflow.ui.nav import Sidebar
from hrflow.ui.ops_page import OperationsPage
from hrflow.ui.pages import SettingsPage
from hrflow.ui.recon_page import ReconcilePage
from hrflow.ui.task_panel import GroupPage, TaskPanel
from hrflow.ui.tools_page import ToolsPage
from hrflow.ui.widgets import FILE_FILTER
from hrflow.utils.settings import Settings

AUTO_COLLAPSE_WIDTH = 1100  # the prototype keeps the rail open down to 1100 px


def resource_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "resources" if (base / "resources").is_dir() else base / "hrflow" / "resources"


def examples_dir() -> Path | None:
    exe_dir = Path(sys.executable).resolve().parent
    for cand in (exe_dir / "examples", Path(__file__).resolve().parents[3] / "examples"):
        if cand.is_dir():
            return cand
    return None


class SearchButton(QPushButton):
    """Search field look-alike that opens the command palette; shows its shortcut."""

    def __init__(self) -> None:
        super().__init__()
        self.collapsed = False
        self.setMinimumHeight(36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "border: none; background: transparent; padding: 0; min-height: 36px; max-height: 36px;"
        )
        self.setToolTip(f"{tr('nav.search')} (Ctrl+K)")
        self.setAccessibleName(tr("nav.search"))
        self.hover = motion.HoverProgress(self)

    def enterEvent(self, e) -> None:
        self.hover.to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        self.hover.to(0.0)
        super().leaveEvent(e)

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        h = self.hover.value
        p.setPen(QPen(theme.qcolor("stroke_strong" if h > 0.5 else "stroke"), 1))
        p.setBrush(theme.qcolor("input"))
        p.drawRoundedRect(r, 10, 10)
        rtl = is_rtl()
        size = 15
        x = (self.width() - size) / 2 if self.collapsed else (r.right() - 12 - size if rtl else r.left() + 11)
        p.drawPixmap(QPointF(x, (self.height() - size) / 2), icons.pixmap("search", "text3", size))
        if not self.collapsed:
            p.setPen(theme.qcolor("text3"))
            text_r = r.adjusted(36, 0, -64, 0) if not rtl else r.adjusted(64, 0, -36, 0)
            align = (
                Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft
            ) | Qt.AlignmentFlag.AlignVCenter
            p.drawText(text_r, align, tr("nav.search"))
            f = QFont(self.font())
            f.setPointSizeF(theme.pt(7.6))
            p.setFont(f)
            kbd = QRectF(r.left() + 8 if rtl else r.right() - 52, r.center().y() - 9, 44, 18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.qcolor("subtle_hover"))
            p.drawRoundedRect(kbd, 5, 5)
            p.setPen(theme.qcolor("text2"))
            p.drawText(kbd, Qt.AlignmentFlag.AlignCenter, "Ctrl K")
        p.end()


class TopBar(QWidget):
    """Search field on the reading-start side; settings and the light/dark switch at the end."""

    search = Signal()
    settings = Signal()
    theme_chosen = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("TopBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(26, 14, 26, 2)
        lay.setSpacing(10)
        self.search_btn = SearchButton()
        self.search_btn.setFixedWidth(340)
        self.search_btn.clicked.connect(self.search.emit)
        lay.addWidget(self.search_btn)
        lay.addStretch(1)
        self.settings_btn = icon_button("settings", tr("nav.settings"), self.settings.emit, 36)
        lay.addWidget(self.settings_btn)
        seg = QFrame()
        seg.setProperty("surface", "segmented")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.theme_btns: dict[str, QPushButton] = {}
        for name, icon_name, tip in (("light", "sun", "top.theme_light"), ("dark", "moon", "top.theme_dark")):
            b = RingButton()
            b.setProperty("variant", "segment")
            b.setCheckable(True)
            b.setChecked(theme.current() == name)
            b.setIcon(icons.icon(icon_name, "text" if theme.current() == name else "text2", 16))
            b.setToolTip(tr(tip))
            b.setAccessibleName(tr(tip))
            b.setFixedSize(34, 28)
            b.setStyleSheet("padding: 0; min-height: 26px;")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, n=name: self._choose(n))
            self.theme_btns[name] = b
            sl.addWidget(b)
        lay.addWidget(seg)

    def _choose(self, name: str) -> None:
        for n, b in self.theme_btns.items():
            b.setChecked(n == theme.current())
        if name != theme.current():
            self.theme_chosen.emit(name)


class CommandPalette(QFrame):
    """Ctrl+K launcher: type to find a task, a saved workflow or an action."""

    chosen = Signal(str, object)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Palette")
        self.setFixedWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)
        self.input = QLineEdit()
        self.input.setProperty("role", "search")
        self.input.addAction(icons.icon("search", "text3", 16), QLineEdit.ActionPosition.LeadingPosition)
        self.input.setPlaceholderText(tr("palette.placeholder"))
        self.input.textChanged.connect(self._filter)
        self.input.installEventFilter(self)
        lay.addWidget(self.input)
        self.list = QListWidget()
        self.list.setProperty("surface", "plain")
        self.list.setMinimumHeight(300)
        self.list.itemActivated.connect(self._activate)
        self.list.itemClicked.connect(self._activate)
        lay.addWidget(self.list)
        self.items: list[tuple[str, str, str, Any]] = []
        self.hide()

    def open(self, items: list[tuple[str, str, str, Any]]) -> None:
        self.items = items
        self.input.clear()
        self._filter("")
        parent = self.parentWidget()
        if parent is not None:
            self.move((parent.width() - self.width()) // 2, 70)
        self.adjustSize()
        self.show()
        self.raise_()
        # depth: one soft shadow on this small transient panel; entrance: a short drop-in
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(48)
        shadow.setOffset(0, 14)
        shadow.setColor(theme.qcolor("shadow", 150 if theme.current() == "dark" else 60))
        self.setGraphicsEffect(shadow)
        if not motion.reduced():
            end = self.pos()
            anim = QPropertyAnimation(self, b"pos", self)
            anim.setStartValue(QPoint(end.x(), end.y() - 10))
            anim.setEndValue(end)
            anim.setDuration(motion.NORMAL)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            motion._keep(self, anim, "_drop_in")
            anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self.input.setFocus()

    def _filter(self, text: str) -> None:
        t = text.strip().casefold()
        self.list.clear()
        for kind, title, icon_name, payload in self.items:
            if t and t not in title.casefold():
                continue
            it = QListWidgetItem(icons.icon(icon_name, "text2", 16), title)
            it.setData(Qt.ItemDataRole.UserRole, (kind, payload))
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _activate(self, item: QListWidgetItem) -> None:
        kind, payload = item.data(Qt.ItemDataRole.UserRole)
        self.hide()
        self.chosen.emit(kind, payload)

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        if obj is self.input and e.type() == QEvent.Type.KeyPress:
            key = e.key()  # type: ignore[attr-defined]
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                row = self.list.currentRow() + (1 if key == Qt.Key.Key_Down else -1)
                self.list.setCurrentRow(max(0, min(row, self.list.count() - 1)))
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.list.currentItem():
                self._activate(self.list.currentItem())
                return True
            if key == Qt.Key.Key_Escape:
                self.hide()
                return True
        return super().eventFilter(obj, e)


def carry_window(old: QWidget, new: QWidget) -> None:
    """Give a rebuilt window the size, place and state of the one it replaces (review finding D-43).

    Copying ``geometry()`` of a maximized window made the maximized size the window's normal size, so
    after a language or theme switch the window could no longer be made smaller by its edges.
    ``saveGeometry`` keeps the normal size and the maximized state apart.
    """
    new.restoreGeometry(old.saveGeometry())
    if old.isMaximized() and not new.isMaximized():
        new.setWindowState(new.windowState() | Qt.WindowState.WindowMaximized)


class MainWindow(QMainWindow):
    settings_changed = Signal(object)

    def __init__(self, settings: Settings, profiles: ProfileStore, history: History | None = None) -> None:
        super().__init__()
        self.settings = settings
        self.profiles = profiles
        self.history = history or History()
        motion.set_mode(settings.motion or ("reduced" if settings.reduce_motion else "full"))
        from hrflow.ui import stars as _stars

        _stars.set_mode(settings.stars)
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        icon = resource_dir() / "hrflow.ico"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.resize(1440, 900)
        self.setMinimumSize(1080, 660)

        root = QWidget()
        root.setObjectName("AppRoot")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.sidebar = Sidebar(settings.sidebar_collapsed, self.history)
        self.sidebar.navigate.connect(self.navigate)
        self.sidebar.user_toggled.connect(self._sidebar_toggled)
        h.addWidget(self.sidebar)
        self.content = QWidget()
        self.content.setObjectName("ContentLayer")
        self.content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        cl = QVBoxLayout(self.content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        self.chrome = Chrome()
        self.chrome.language_toggled.connect(self._toggle_language)
        self.chrome.theme_toggled.connect(self._toggle_theme)
        cl.addWidget(self.chrome)
        self.topbar = TopBar()
        self.topbar.search.connect(self.open_palette)
        self.topbar.settings.connect(lambda: self.open_settings())
        self.topbar.theme_chosen.connect(self.set_theme)
        cl.addWidget(self.topbar)
        # the design has no top bar: search stays on Ctrl+K, theme and language live in Settings
        self.topbar.hide()
        # shown after a case is opened from the Inbox: one click back to the same list (UX-35)
        self.back_bar = QWidget()
        bb = QHBoxLayout(self.back_bar)
        bb.setContentsMargins(40, 10, 40, 0)
        self.back_btn = button(tr("dash.back_to_inbox"), "link", "chevron_left", on_click=self._back_to_inbox)
        self.back_btn.setProperty("back_to_inbox", True)
        bb.addWidget(self.back_btn)
        bb.addStretch(1)
        self.back_bar.hide()
        cl.addWidget(self.back_bar)
        self.stack = QStackedWidget()
        cl.addWidget(self.stack)
        h.addWidget(self.content, 1)
        # the bottom details panel (evidence contract): layout-owned, so the work area shrinks above it
        shell = QWidget()
        shell.setObjectName("AppShell")
        sl = QVBoxLayout(shell)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        sl.addWidget(root, 1)
        from hrflow.ui.probe import CONTROLLER, EvidenceDock

        self.evidence_dock = EvidenceDock()
        self.evidence_dock.close_btn.clicked.connect(CONTROLLER.dismiss)
        sl.addWidget(self.evidence_dock)
        self.setCentralWidget(shell)

        self.pages: dict[str, QWidget] = {}
        self.task_panels: dict[str, TaskPanel] = {}
        self.dashboard = Dashboard(self.history, profiles)
        self.dashboard.inspect_file.connect(self.inspect_file)
        self.dashboard.open_task.connect(self.open_task)
        self.dashboard.open_record.connect(self.open_record)
        self.dashboard.quick_run.connect(self.quick_run)
        self.dashboard.manage_workflows.connect(lambda: self.open_settings("workflows"))
        self.dashboard.open_operations.connect(lambda: self._start_new("operations"))
        self._add_page("home", self.dashboard)
        self.operations = OperationsPage(settings, profiles)
        self._add_page("operations", self.operations)
        # one local store for every kind of operation: the inbox lists the cases of all of them
        self.reconcile = ReconcilePage(settings, self.operations.store)
        self._add_page("reconcile", self.reconcile)
        self.inbox = InboxPage(settings, self.operations.store)
        self.inbox.open_case.connect(self.open_case)
        self._add_page("inbox", self.inbox)
        for key, title, icon_name, tasks in GROUPS:
            page = GroupPage(key, title, icon_name, tasks, settings, profiles, self.history)
            page.panel_created.connect(self._panel_created)
            page.back_requested.connect(lambda: self.navigate("tools"))
            self._add_page(key, page)
        self.tools = ToolsPage()
        self.tools.open_tool.connect(self.open_task)
        self._add_page("tools", self.tools)
        self.settings_page = SettingsPage(settings, profiles, self.history, self._summary)
        self.settings_page.apply_requested.connect(self.settings_changed)
        self.settings_page.history_cleared.connect(self._history_changed)
        self.settings_page.names_cleared.connect(self._clear_names)
        self.settings_page.profiles_page.changed.connect(self._profiles_changed)
        self.settings_page.profiles_page.run_requested.connect(self.quick_run)
        self._add_page("settings", self.settings_page)
        self.command_palette = CommandPalette(self)
        self.command_palette.chosen.connect(self._palette_chosen)
        self.current = ""
        self.dashboard.work_provider = self._work_summary
        self.dashboard.summary_provider = self._summary
        self.dashboard.continue_work.connect(self._continue_work)
        self.dashboard.open_inbox.connect(lambda: self.navigate("inbox"))
        self.dashboard.open_case.connect(self.open_case)
        self.dashboard.open_reconcile.connect(lambda: self._start_new("reconcile"))
        self._dashboard_stale = self._store_available()
        self.sidebar.set_reviewer(settings.reviewer_label)
        self.navigate("home")
        self._shortcuts()

    # ------------------------------------------------------------------ navigation
    def _add_page(self, key: str, widget: QWidget) -> None:
        self.pages[key] = widget
        self.stack.addWidget(widget)

    def navigate(self, key: str) -> None:
        if key == "review":
            self._open_review()
            return
        if key not in self.pages:
            return
        if not getattr(self, "_opening_case", False):
            self.back_bar.hide()
        self.sidebar.select(key)
        self._set_chrome(key)
        if key == self.current:
            return
        previous, self.current = self.current, key
        page = self.pages[key]
        if isinstance(page, GroupPage):
            page.show_task(page.active_task)
        if previous in ("operations", "reconcile", "inbox") and key == "home":
            self._dashboard_stale = True  # work may have moved on
        self._update_inbox_count()
        if key == "home" and self._dashboard_stale:
            self._dashboard_stale = False
            self.dashboard.refresh()
        self.stack.setCurrentWidget(page)
        motion.slide_fade_in(page, 0, 8, 360)  # pageIn: .36 s, 8 px
        if key == "settings":
            self.settings_page.profiles_page.reload()
            self.settings_page.refresh_preview()

    def _set_chrome(self, key: str) -> None:
        from hrflow.app.tasks import GROUPS as _G

        names = {
            "home": "nav.home",
            "inbox": "nav.inbox",
            "reconcile": "nav.reconcile",
            "review": "nav.review",
            "operations": "nav.operations",
            "tools": "nav.tools",
            "settings": "nav.settings",
        }
        if key in names:
            title = tr(names[key])
        elif any(key == g for g, *_r in _G):
            title = tr("nav.tools")
        else:
            title = ""
        # the dashboard keeps its stars in the chart strip; Settings has two, other pages four
        self.chrome.set_page(title, 0 if key == "home" else 2 if key == "settings" else 4)

    def _open_review(self) -> None:
        """Employee review: the newest comparison's review, or the plain explanation that none exists."""
        op_id = self._latest_reconcile()
        self.navigate("reconcile")
        if op_id:
            self.reconcile.open_operation(op_id, "review")
        self.sidebar.select("review")
        self._set_chrome("review")

    def _latest_reconcile(self) -> str:
        if not self._store_available():
            return ""
        try:
            ops = [o for o in self.operations.store().operations() if str(o.kind) == "reconcile"]
        except Exception:
            return ""
        if not ops:
            return ""
        return max(ops, key=lambda o: o.updated_at).id

    def _toggle_language(self) -> None:
        import dataclasses

        self.settings_changed.emit(
            dataclasses.replace(self.settings, language="en" if self.settings.language == "ar" else "ar")
        )

    def _toggle_theme(self) -> None:
        self.set_theme("light" if theme.current() == "dark" else "dark")

    # ------------------------------------------------------------------ work summary
    def _store_available(self) -> bool:
        """True when operations data exists (the database is not created just to look)."""
        from hrflow.operations.store import default_db_path

        if self.operations.busy() or self.reconcile.busy():
            return False  # a background job is using the database; looked at again on the next visit
        return self.operations._store is not None or default_db_path().exists()

    def _update_inbox_count(self) -> None:
        if not self._store_available():
            return
        try:
            n = self.operations.store().inbox(states=OPEN_STATES, limit=1)[1]  # the same number Today shows
        except Exception:  # a closed or unreadable store must never block navigation
            return
        self.sidebar.set_inbox_count(n)
        try:
            ops = [
                o for o in self.operations.store().operations() if str(o.closing_state) != "package_prepared"
            ]
        except Exception:
            ops = []
        if ops:
            latest = max(ops, key=lambda o: o.updated_at)
            kind = tr(f"ops.kind.{latest.kind}") if latest.kind else ""
            if kind and kind.lower() in latest.name.lower():
                try:  # this job's own open cases, not the whole inbox
                    own = self.operations.store().inbox(states=OPEN_STATES, operation_id=latest.id, limit=1)[
                        1
                    ]
                except Exception:
                    own = 0
                kind = tr("rail.open_cases", n=own) if own else tr("rail.no_open_cases")
            self.sidebar.set_workspace(latest.name, kind)
        else:
            self.sidebar.set_workspace("", "")

    def _work_summary(self) -> dict[str, Any] | None:
        """The operation to continue and what waits in the inbox (None before any operation exists)."""
        if not self._store_available():
            return None
        try:
            store = self.operations.store()
            ops = [o for o in store.operations() if str(o.closing_state) != "package_prepared"]
            waiting = store.inbox(states=OPEN_STATES, limit=1)[1]
            critical = store.inbox(states=OPEN_STATES, critical_only=True, limit=1)[1]
            top = store.inbox(states=OPEN_STATES, limit=3)[0] if waiting else []
            if not ops:
                return {"waiting": waiting, "critical": critical, "top": top} if waiting else None
            # every unfinished job, newest first (review finding UX-33); the first is "the" job to continue
            jobs = []
            for o in sorted(ops, key=lambda o: o.updated_at, reverse=True)[:4]:
                cases = [c for c in store.cases(o.id) if c.outstanding]
                jobs.append(
                    {
                        "op_id": o.id,
                        "kind": str(o.kind),
                        "name": o.name,
                        "open": len(cases),
                        "open_critical": sum(1 for c in cases if c.critical),
                        "files": len(store.active_files(o.id)),
                    }
                )
            return {**jobs[0], "jobs": jobs, "waiting": waiting, "critical": critical, "top": top}
        except Exception:
            return None

    def _summary(self):
        """The job in hand, summarised once for the dashboard (operations.summary)."""
        if not self._store_available():
            return None
        try:
            from hrflow.operations.summary import latest_operation, summarize

            store = self.operations.store()
            return summarize(store, latest_operation(store))
        except Exception:  # an unreadable store must never block the dashboard
            return None

    def _start_new(self, key: str) -> None:
        """ "Start something new" on Today opens the new form directly, not the list first (UX: one click)."""
        self.navigate(key)
        page = self.reconcile if key == "reconcile" else self.operations
        if hasattr(page, "show_list"):
            page.show_list()
        page.show_create()

    def _continue_work(self, op_id: str, kind: str, has_open: bool) -> None:
        if kind == "reconcile":
            self.navigate("reconcile")
            self.reconcile.open_operation(op_id, "review" if has_open else "overview")
        else:
            self.navigate("operations")
            self.operations.open_operation(op_id, "resolve" if has_open else "overview")

    def navigate_to(self, key: str) -> None:
        """Compatibility: accepts page keys or legacy ``nav.*`` keys."""
        self.navigate({"nav.settings": "settings", "nav.home": "home"}.get(key, key))

    def _clear_names(self) -> None:
        if self._store_available():
            self.operations.store().clear_names()

    def _back_to_inbox(self) -> None:
        self.back_bar.hide()
        self.navigate("inbox")

    def open_case(self, op_id: str, kind: str, case_id: str) -> None:
        """Open a case from the inbox in its own operation, where the files and actions are."""
        self._opening_case = True
        try:
            self._open_case(op_id, kind, case_id)
        finally:
            self._opening_case = False
        self.back_bar.setVisible(self.sender() is self.inbox)

    def _open_case(self, op_id: str, kind: str, case_id: str) -> None:
        if kind == "reconcile":
            self.navigate("reconcile")
            self.reconcile.open_operation(op_id, "review", case_id)
        else:
            self.navigate("operations")
            self.operations.open_operation(op_id, "resolve")
            self.operations._show_cases([case_id])

    def open_task(self, task_id: str) -> TaskPanel:
        group = group_of(task_id)
        self.navigate(group)
        page = self.pages[group]
        assert isinstance(page, GroupPage)
        page.show_task(task_id)
        return page.panel(task_id)

    def panel(self, task_id: str) -> TaskPanel:
        """The workspace for ``task_id`` (built on first use) without navigating to it."""
        page = self.pages[group_of(task_id)]
        assert isinstance(page, GroupPage)
        return page.panel(task_id)

    def _panel_created(self, p: TaskPanel) -> None:
        self.task_panels[p.spec.id] = p
        p.history_changed.connect(self._history_changed)

    def set_theme(self, name: str) -> None:
        """Switch light/dark from the top bar (saved like the Settings choice)."""
        import dataclasses

        self.settings_changed.emit(dataclasses.replace(self.settings, theme=name))

    def open_settings(self, tab: str = "general") -> None:
        self.navigate("settings")
        self.settings_page.show_tab(tab)

    def current_panel(self) -> TaskPanel | None:
        page = self.pages.get(self.current)
        return page.current() if isinstance(page, GroupPage) else None

    # ------------------------------------------------------------------ dashboard actions
    def inspect_file(self, path: str | None = None) -> None:
        panel = self.open_task("inspect")
        if path is None:
            path = dialogs.open_file(self, tr("dash.inspect_title"), "", FILE_FILTER)
        if path:
            panel.start_with({"data": [{"path": path}]})

    def quick_run(self, profile: Profile, files: dict[str, list[str]] | None = None) -> None:
        if profile.task not in TASKS:
            return
        panel = self.open_task(profile.task)
        spec = TASKS[profile.task]
        chosen: dict[str, list[dict[str, Any]]] = {}
        for slot in spec.slots:
            if not (slot.required or slot.id in profile.expected_columns):
                continue
            if files is not None:
                paths = files.get(slot.id, [])
            elif slot.multiple:
                paths = dialogs.open_files(self, f"{profile.name} — {tr(slot.label)}", "", FILE_FILTER)
            else:
                p = dialogs.open_file(self, f"{profile.name} — {tr(slot.label)}", "", FILE_FILTER)
                paths = [p] if p else []
            if not paths:
                if slot.required:
                    return
                continue
            chosen[slot.id] = [{"path": p} for p in paths]
        panel.start_with(chosen, profile=profile)

    def open_record(self, rec: RunRecord) -> None:
        if rec.task in TASKS:
            self.open_task(rec.task).open_record(rec)

    def _refresh_dashboard(self) -> None:
        """Rebuild the dashboard now if it is on screen, otherwise when it is next opened.

        Finishing a run should not pay for rebuilding a page nobody is looking at.
        """
        if self.current == "home":
            self._dashboard_stale = False
            self.dashboard.refresh()
        else:
            self._dashboard_stale = True

    def _history_changed(self) -> None:
        self._refresh_dashboard()
        self.sidebar.refresh_badges()

    def _profiles_changed(self) -> None:
        for p in self.task_panels.values():
            p.reload_profiles()
        self._refresh_dashboard()

    # ------------------------------------------------------------------ palette and shortcuts
    def palette_items(self) -> list[tuple[str, str, str, Any]]:
        items: list[tuple[str, str, str, Any]] = [
            ("action", tr("dash.inspect_title"), "inspect", "inspect_file")
        ]
        for _g, _t, _i, tasks in GROUPS:
            for tid in tasks:
                items.append(("task", tr(TASKS[tid].title), TASK_ICONS[tid], tid))
        for p in self.profiles.profiles():
            items.append(("workflow", tr("palette.run_workflow", name=p.name), "bookmark", p))
        items.append(("page", tr("nav.home"), "home", "home"))
        items.append(("page", tr("nav.inbox"), "check", "inbox"))
        items.append(("page", tr("nav.reconcile"), "merge", "reconcile"))
        items.append(("page", tr("nav.operations"), "calendar", "operations"))
        items.append(("page", tr("nav.tools"), "dashboard", "tools"))
        items.append(("page", tr("nav.settings"), "settings", "settings"))
        return items

    def open_palette(self) -> None:
        self.command_palette.open(self.palette_items())

    def _palette_chosen(self, kind: str, payload: Any) -> None:
        if kind == "task":
            self.open_task(payload)
        elif kind == "workflow":
            self.quick_run(payload)
        elif kind == "page":
            self.navigate(payload)
        elif payload == "inspect_file":
            self.inspect_file()

    def _shortcuts(self) -> None:
        def sc(seq: str | QKeySequence.StandardKey, fn) -> None:
            s = QShortcut(QKeySequence(seq), self)
            s.setContext(Qt.ShortcutContext.WindowShortcut)
            s.activated.connect(fn)

        sc("Ctrl+K", self.open_palette)
        sc("Ctrl+B", self.sidebar.toggle_collapsed)

        def on_panel(method: str) -> Callable[[], None]:
            def call() -> None:
                p = self.current_panel()
                if p is not None:
                    getattr(p, method)()

            return call

        def open_file() -> None:
            p = self.current_panel()
            if p is not None:
                p.open_primary()
            else:
                self.inspect_file()

        sc("Ctrl+O", open_file)
        sc("Ctrl+Return", on_panel("run"))
        sc("F5", on_panel("run"))
        sc("Ctrl+E", on_panel("export"))
        sc("Ctrl+F", on_panel("focus_search"))
        sc("Ctrl+I", on_panel("toggle_inspector"))
        sc("Ctrl+L", on_panel("toggle_config"))
        sc("Escape", self._escape)
        sc("Ctrl+,", lambda: self.open_settings())
        sc("Alt+Home", lambda: self.navigate("home"))
        for i, (key, *_rest) in enumerate(GROUPS, start=1):
            sc(f"Ctrl+{i}", lambda k=key: self.navigate(k))

    def _sidebar_toggled(self, collapsed: bool) -> None:
        from hrflow.utils.settings import save_settings

        self.setProperty("sidebar_user", True)
        self.settings.sidebar_collapsed = collapsed
        with contextlib.suppress(OSError):
            save_settings(self.settings)

    def _escape(self) -> None:
        if self.command_palette.isVisible():
            self.command_palette.hide()
            return
        p = self.current_panel()
        if p is not None and p.inspector_open:
            p.set_inspector(False)

    # ------------------------------------------------------------------ window
    def resizeEvent(self, e: QResizeEvent) -> None:
        super().resizeEvent(e)
        from hrflow.ui.page import page_margins

        self.chrome.set_margin(
            page_margins(self.content.width() or (e.size().width() - self.sidebar.width()))
        )
        if not self.property("sidebar_user"):
            narrow = e.size().width() < AUTO_COLLAPSE_WIDTH
            self.sidebar.set_collapsed(narrow or self.settings.sidebar_collapsed, animate=False)
        if self.command_palette.isVisible():
            self.command_palette.move((self.width() - self.command_palette.width()) // 2, 70)

    def busy(self) -> bool:
        if self.operations.busy() or self.reconcile.busy():
            return True
        return any(
            p._worker is not None or any(s.busy() for s in p.slots.values())
            for p in self.task_panels.values()
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.busy():
            ans = QMessageBox.question(self, tr("app.confirm_title"), tr("app.quit_busy"))
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            for p in self.task_panels.values():
                p.cancel()
                for s in p.slots.values():
                    s.cancel()
            if self.operations.ctl is not None:
                self.operations.ctl.cancel()
            if self.reconcile.ctl is not None:
                self.reconcile.ctl.cancel()
        self.inbox.shutdown()
        self.reconcile.detach()
        self.operations.close_store()
        event.accept()
