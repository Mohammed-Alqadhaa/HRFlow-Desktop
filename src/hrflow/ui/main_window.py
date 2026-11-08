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
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QFont,
    QIcon,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QResizeEvent,
    QShortcut,
)
from PySide6.QtWidgets import (
    QFileDialog,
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
from hrflow.ui import icons, motion, theme
from hrflow.ui.components import NavButton, NavIndicator, icon_button, icon_label, label
from hrflow.ui.dashboard import Dashboard
from hrflow.ui.pages import SettingsPage
from hrflow.ui.task_panel import GroupPage, TaskPanel
from hrflow.ui.theme import SIDEBAR_COLLAPSED, SIDEBAR_EXPANDED
from hrflow.ui.widgets import FILE_FILTER
from hrflow.utils.settings import Settings

AUTO_COLLAPSE_WIDTH = 1340


def resource_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "resources" if (base / "resources").is_dir() else base / "hrflow" / "resources"


def examples_dir() -> Path | None:
    exe_dir = Path(sys.executable).resolve().parent
    for cand in (exe_dir / "examples", Path(__file__).resolve().parents[3] / "examples"):
        if cand.is_dir():
            return cand
    return None


class BrandMark(QPushButton):
    """The HRFlow mark: an indigo-to-teal tile with a checked-list glyph."""

    def __init__(self, size: int = 32) -> None:
        super().__init__()
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self.setStyleSheet("border: none; background: transparent; padding: 0;")

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0.0, theme.qcolor("violet"))
        g.setColorAt(0.55, theme.qcolor("accent"))
        g.setColorAt(1.0, theme.qcolor("teal"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 9, 9)
        p.setPen(
            QPen(
                QColor(255, 255, 255, 235),
                1.8,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        w = r.width()
        x0, y0 = r.left() + w * 0.24, r.top() + w * 0.3
        p.drawLine(QPointF(x0, y0), QPointF(x0 + w * 0.36, y0))
        p.drawLine(QPointF(x0, y0 + w * 0.2), QPointF(x0 + w * 0.24, y0 + w * 0.2))
        p.drawLine(QPointF(x0, y0 + w * 0.4), QPointF(x0 + w * 0.16, y0 + w * 0.4))
        path = QPainterPath(QPointF(x0 + w * 0.34, y0 + w * 0.32))
        path.lineTo(QPointF(x0 + w * 0.42, y0 + w * 0.4))
        path.lineTo(QPointF(x0 + w * 0.56, y0 + w * 0.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


class SearchButton(QPushButton):
    """Search field look-alike that opens the command palette; shows its shortcut."""

    def __init__(self) -> None:
        super().__init__()
        self.collapsed = False
        self.setMinimumHeight(36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("border: none; background: transparent;")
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
            f.setPointSizeF(7.6)
            p.setFont(f)
            kbd = QRectF(r.left() + 8 if rtl else r.right() - 52, r.center().y() - 9, 44, 18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.qcolor("subtle_hover"))
            p.drawRoundedRect(kbd, 5, 5)
            p.setPen(theme.qcolor("text2"))
            p.drawText(kbd, Qt.AlignmentFlag.AlignCenter, "Ctrl K")
        p.end()


class Sidebar(QWidget):
    navigate = Signal(str)
    search = Signal()
    user_toggled = Signal(bool)

    def __init__(self, collapsed: bool) -> None:
        super().__init__()
        self.setObjectName("Sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.collapsed = collapsed
        self.indicator = NavIndicator(self)
        self.indicator.hide()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 16, 12, 12)
        lay.setSpacing(3)
        brand = QHBoxLayout()
        brand.setContentsMargins(2, 0, 0, 12)
        brand.setSpacing(10)
        self.logo = BrandMark(32)
        self.logo.setToolTip(tr("nav.toggle"))
        self.logo.clicked.connect(self._logo_clicked)
        brand.addWidget(self.logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        self.brand = label("HRFlow", "brand")
        self.brand_sub = label("Desktop", "caption")
        names.addWidget(self.brand)
        names.addWidget(self.brand_sub)
        brand.addLayout(names, 1)
        self.toggle = icon_button("menu", tr("nav.toggle"), self.toggle_collapsed, 32)
        brand.addWidget(self.toggle)
        lay.addLayout(brand)
        self.search_btn = SearchButton()
        self.search_btn.clicked.connect(self.search.emit)
        lay.addWidget(self.search_btn)
        lay.addSpacing(10)
        self.section = label(tr("nav.workspace").upper(), "overline")
        self.section.setContentsMargins(12, 4, 0, 4)
        lay.addWidget(self.section)
        self.buttons: dict[str, NavButton] = {}
        self._add(lay, "home", tr("nav.home"), "home")
        for key, title, icon_name, _tasks in GROUPS:
            self._add(lay, key, tr(title), icon_name)
        lay.addStretch(1)
        self._add(lay, "settings", tr("nav.settings"), "settings")
        lay.addSpacing(6)
        self.offline_pill = QFrame()
        self.offline_pill.setProperty("surface", "banner")
        off = QHBoxLayout(self.offline_pill)
        off.setContentsMargins(10, 7, 10, 7)
        off.setSpacing(8)
        self.offline_icon = icon_label("lock", "success", 14)
        off.addWidget(self.offline_icon)
        self.offline = label(tr("app.offline_short"), "caption")
        self.offline.setToolTip(tr("app.offline"))
        off.addWidget(self.offline, 1)
        lay.addWidget(self.offline_pill)
        self.selected = ""
        self.setFixedWidth(SIDEBAR_COLLAPSED if collapsed else SIDEBAR_EXPANDED)
        self._apply_collapsed()

    def _add(self, lay: QVBoxLayout, key: str, text: str, icon_name: str) -> None:
        b = NavButton(key, text, icon_name)
        b.setMinimumHeight(38)
        b.clicked.connect(lambda _c=False, k=key: self.navigate.emit(k))
        self.buttons[key] = b
        lay.addWidget(b)

    def select(self, key: str) -> None:
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        first = not self.selected
        self.selected = key
        self._place_indicator(animate=not first)

    def _place_indicator(self, animate: bool = True) -> None:
        b = self.buttons.get(self.selected)
        if b is None or (not b.isVisible() and self.isVisible()):
            return
        self.indicator.lower()
        self.indicator.glide_to(b.geometry(), animate)

    def resizeEvent(self, e: QResizeEvent) -> None:
        super().resizeEvent(e)
        QTimer.singleShot(0, lambda: self._place_indicator(animate=False))

    def showEvent(self, e) -> None:
        super().showEvent(e)
        QTimer.singleShot(0, lambda: self._place_indicator(animate=False))

    def _logo_clicked(self) -> None:
        if self.collapsed:
            self.toggle_collapsed()

    def _apply_collapsed(self) -> None:
        for b in self.buttons.values():
            b.set_collapsed(self.collapsed)
        self.search_btn.collapsed = self.collapsed
        self.search_btn.update()
        for w in (self.brand, self.brand_sub, self.toggle, self.section, self.offline):
            w.setVisible(not self.collapsed)
        self.offline_pill.setProperty("surface", "flat" if self.collapsed else "banner")
        self.offline_pill.style().unpolish(self.offline_pill)
        self.offline_pill.style().polish(self.offline_pill)
        QTimer.singleShot(0, lambda: self._place_indicator(animate=False))

    def set_collapsed(self, collapsed: bool, animate: bool = True) -> None:
        if collapsed == self.collapsed:
            return
        self.collapsed = collapsed
        target = SIDEBAR_COLLAPSED if collapsed else SIDEBAR_EXPANDED
        if collapsed:
            self._apply_collapsed()
        if animate:
            motion.animate_width(self, target, motion.SLOW, self._apply_collapsed)
        else:
            self.setFixedWidth(target)
            self._apply_collapsed()

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self.collapsed)
        self.user_toggled.emit(self.collapsed)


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


class MainWindow(QMainWindow):
    settings_changed = Signal(object)

    def __init__(self, settings: Settings, profiles: ProfileStore, history: History | None = None) -> None:
        super().__init__()
        self.settings = settings
        self.profiles = profiles
        self.history = history or History()
        motion.set_reduce_motion(settings.reduce_motion)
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
        self.sidebar = Sidebar(settings.sidebar_collapsed)
        self.sidebar.navigate.connect(self.navigate)
        self.sidebar.search.connect(self.open_palette)
        self.sidebar.user_toggled.connect(self._sidebar_toggled)
        h.addWidget(self.sidebar)
        self.content = QWidget()
        self.content.setObjectName("ContentLayer")
        self.content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        cl = QVBoxLayout(self.content)
        cl.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        cl.addWidget(self.stack)
        h.addWidget(self.content, 1)
        self.setCentralWidget(root)

        self.pages: dict[str, QWidget] = {}
        self.task_panels: dict[str, TaskPanel] = {}
        self.dashboard = Dashboard(self.history, profiles)
        self.dashboard.inspect_file.connect(self.inspect_file)
        self.dashboard.open_task.connect(self.open_task)
        self.dashboard.open_record.connect(self.open_record)
        self.dashboard.quick_run.connect(self.quick_run)
        self.dashboard.manage_workflows.connect(lambda: self.open_settings("workflows"))
        self._add_page("home", self.dashboard)
        for key, title, icon_name, tasks in GROUPS:
            page = GroupPage(key, title, icon_name, tasks, settings, profiles, self.history)
            page.panel_created.connect(self._panel_created)
            self._add_page(key, page)
        self.settings_page = SettingsPage(settings, profiles, self.history)
        self.settings_page.apply_requested.connect(self.settings_changed)
        self.settings_page.history_cleared.connect(self._history_changed)
        self.settings_page.profiles_page.changed.connect(self._profiles_changed)
        self.settings_page.profiles_page.run_requested.connect(self.quick_run)
        self._add_page("settings", self.settings_page)
        self.command_palette = CommandPalette(self)
        self.command_palette.chosen.connect(self._palette_chosen)
        self.current = ""
        self.navigate("home")
        self._shortcuts()

    # ------------------------------------------------------------------ navigation
    def _add_page(self, key: str, widget: QWidget) -> None:
        self.pages[key] = widget
        self.stack.addWidget(widget)

    def navigate(self, key: str) -> None:
        if key not in self.pages:
            return
        self.sidebar.select(key)
        if key == self.current:
            return
        self.current = key
        page = self.pages[key]
        if isinstance(page, GroupPage):
            page.show_task(page.active_task)
        self.stack.setCurrentWidget(page)
        motion.slide_fade_in(page, 0, 10, motion.SLOW)
        if key == "settings":
            self.settings_page.profiles_page.reload()

    def navigate_to(self, key: str) -> None:
        """Compatibility: accepts page keys or legacy ``nav.*`` keys."""
        self.navigate({"nav.settings": "settings", "nav.home": "home"}.get(key, key))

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
            path, _ = QFileDialog.getOpenFileName(self, tr("dash.inspect_title"), "", FILE_FILTER)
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
                paths, _ = QFileDialog.getOpenFileNames(
                    self, f"{profile.name} — {tr(slot.label)}", "", FILE_FILTER
                )
            else:
                p, _ = QFileDialog.getOpenFileName(
                    self, f"{profile.name} — {tr(slot.label)}", "", FILE_FILTER
                )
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

    def _history_changed(self) -> None:
        self.dashboard.refresh()

    def _profiles_changed(self) -> None:
        for p in self.task_panels.values():
            p.reload_profiles()
        self.dashboard.refresh()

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
        if not self.property("sidebar_user"):
            narrow = e.size().width() < AUTO_COLLAPSE_WIDTH
            self.sidebar.set_collapsed(narrow or self.settings.sidebar_collapsed, animate=False)
        if self.command_palette.isVisible():
            self.command_palette.move((self.width() - self.command_palette.width()) // 2, 70)

    def busy(self) -> bool:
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
        event.accept()
