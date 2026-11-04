"""Main window: sidebar navigation and pages."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hrflow import APP_NAME, __version__
from hrflow.i18n import tr
from hrflow.profiles.store import ProfileStore
from hrflow.ui.pages import HomePage, ProfilesPage, SettingsPage
from hrflow.ui.task_panel import SectionPage, TaskPanel
from hrflow.utils.settings import Settings

SECTIONS: list[tuple[str, str, list[str]]] = [
    ("nav.inspector", "inspect", ["inspect", "validate"]),
    ("nav.cleaner", "clean", ["clean"]),
    ("nav.attendance", "attendance", ["attendance"]),
    ("nav.leave", "leave", ["leave"]),
    ("nav.payroll", "payroll", ["payroll"]),
    ("nav.comparison", "compare", ["compare", "monthly"]),
    ("nav.merger", "merge", ["merge"]),
    ("nav.expiration", "expiry", ["contracts", "documents"]),
    ("nav.reports", "reports", ["department"]),
]


def resource_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "resources" if (base / "resources").is_dir() else base / "hrflow" / "resources"


def examples_dir() -> Path | None:
    exe_dir = Path(sys.executable).resolve().parent
    for cand in (exe_dir / "examples", Path(__file__).resolve().parents[3] / "examples"):
        if cand.is_dir():
            return cand
    return None


class MainWindow(QMainWindow):
    settings_changed = Signal(object)

    def __init__(self, settings: Settings, profiles: ProfileStore) -> None:
        super().__init__()
        self.settings = settings
        self.profiles = profiles
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        icon = resource_dir() / "hrflow.ico"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.resize(1400, 860)
        self.setMinimumSize(1000, 640)

        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(230)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 8)
        t = QLabel(APP_NAME)
        t.setObjectName("AppTitle")
        sl.addWidget(t)
        st = QLabel(tr("app.tagline"))
        st.setObjectName("AppSubtitle")
        st.setWordWrap(True)
        sl.addWidget(st)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        sl.addWidget(self.nav, 1)
        offline = QLabel("● " + tr("app.offline"))
        offline.setObjectName("Muted")
        offline.setWordWrap(True)
        offline.setContentsMargins(16, 0, 16, 0)
        sl.addWidget(offline)
        h.addWidget(side)
        self.stack = QStackedWidget()
        h.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self.task_panels: dict[str, TaskPanel] = {}
        self._add("nav.home", HomePage(SECTIONS, lambda i: self.nav.setCurrentRow(i + 1), examples_dir()))
        for key, _icon, ids in SECTIONS:
            page = SectionPage(key, ids, settings, profiles)
            for p in page.panels:
                self.task_panels[p.spec.id] = p
            self._add(key, page)
        self.profiles_page = ProfilesPage(profiles)
        self.profiles_page.changed.connect(self._profiles_changed)
        self._add("nav.profiles", self.profiles_page)
        self.settings_page = SettingsPage(settings)
        self.settings_page.apply_requested.connect(self.settings_changed)
        self._add("nav.settings", self.settings_page)
        self.nav.currentRowChanged.connect(self._navigate)
        self.nav.setCurrentRow(0)

    def _add(self, key: str, widget: QWidget) -> None:
        it = QListWidgetItem(tr(key))
        it.setData(Qt.ItemDataRole.UserRole, key)
        self.nav.addItem(it)
        self.stack.addWidget(widget)

    def _navigate(self, row: int) -> None:
        self.stack.setCurrentIndex(row)
        if self.stack.currentWidget() is self.profiles_page:
            self.profiles_page.reload()

    def _profiles_changed(self) -> None:
        for p in self.task_panels.values():
            p.reload_profiles()

    def navigate_to(self, key: str) -> None:
        for i in range(self.nav.count()):
            if self.nav.item(i).data(Qt.ItemDataRole.UserRole) == key:
                self.nav.setCurrentRow(i)
                return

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
