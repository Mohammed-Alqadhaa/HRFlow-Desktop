"""Home, Saved Profiles and Settings pages."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from hrflow import APP_NAME, __version__
from hrflow.app.tasks import TASKS
from hrflow.i18n import tr
from hrflow.profiles.store import ProfileStore
from hrflow.ui.widgets import show_error
from hrflow.utils.appdirs import app_data_dir, log_dir
from hrflow.utils.settings import Settings


class HomePage(QWidget):
    def __init__(
        self,
        sections: list[tuple[str, str, list[str]]],
        navigate: Callable[[int], None],
        examples_dir: Path | None,
    ) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        title = QLabel(tr("home.title"))
        title.setObjectName("PageTitle")
        lay.addWidget(title)
        sub = QLabel(tr("home.subtitle"))
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        steps = QLabel(tr("home.steps"))
        steps.setWordWrap(True)
        steps.setObjectName("Banner")
        lay.addWidget(steps)
        grid = QGridLayout()
        grid.setSpacing(10)
        n = 0
        for idx, (key, _icon, task_ids) in enumerate(sections):
            if not task_ids:
                continue
            desc = " · ".join(tr(TASKS[t].title) for t in task_ids)
            btn = QPushButton(f"{tr(key)}\n{desc}")
            btn.setObjectName("TaskCard")
            btn.setMinimumHeight(70)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, i=idx: navigate(i))
            grid.addWidget(btn, n // 3, n % 3)
            n += 1
        lay.addLayout(grid)
        privacy = QLabel("🔒 " + tr("home.privacy"))
        privacy.setWordWrap(True)
        privacy.setObjectName("Muted")
        lay.addWidget(privacy)
        if examples_dir and examples_dir.is_dir():
            ex = QPushButton(tr("home.examples"))
            ex.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(examples_dir))))
            row = QHBoxLayout()
            row.addWidget(ex)
            row.addStretch(1)
            lay.addLayout(row)
        lay.addStretch(1)


class ProfilesPage(QWidget):
    changed = Signal()

    def __init__(self, store: ProfileStore) -> None:
        super().__init__()
        self.store = store
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        title = QLabel(tr("nav.profiles"))
        title.setObjectName("PageTitle")
        lay.addWidget(title)
        info = QLabel(tr("profiles.info"))
        info.setWordWrap(True)
        info.setObjectName("Muted")
        lay.addWidget(info)
        body = QHBoxLayout()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._show)
        body.addWidget(self.list, 1)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        body.addWidget(self.detail, 2)
        lay.addLayout(body, 1)
        row = QHBoxLayout()
        for key, fn in (
            ("profiles.rename", self.rename),
            ("profiles.delete", self.delete),
            ("profiles.import", self.import_),
            ("profiles.export", self.export),
        ):
            b = QPushButton(tr(key))
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.reload()

    def reload(self) -> None:
        self.list.clear()
        for p in self.store.profiles():
            it = QListWidgetItem(f"{p.name}  —  {tr(TASKS[p.task].title) if p.task in TASKS else p.task}")
            it.setData(Qt.ItemDataRole.UserRole, p.id)
            self.list.addItem(it)
        if not self.list.count():
            self.detail.setPlainText(tr("profiles.empty"))

    def _current(self) -> str | None:
        it = self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _show(self, _row: int) -> None:
        pid = self._current()
        if not pid:
            return
        try:
            p = self.store.get(pid)
        except Exception as exc:
            show_error(self, exc)
            return
        lines = [
            f"{tr('profiles.task')}: {tr(TASKS[p.task].title) if p.task in TASKS else p.task}",
            f"{tr('profiles.created')}: {p.created}",
            f"{tr('profiles.updated')}: {p.updated}",
            "",
        ]
        for slot, cols in p.expected_columns.items():
            lines.append(f"{tr('profiles.expected_columns')} [{slot}]: {', '.join(cols)}")
        lines.append("")
        for slot, m in p.mappings.items():
            lines.append(f"{tr('profiles.mappings')} [{slot}]:")
            lines += [
                f"   {tr('role.' + k) if not k.startswith('role.') else tr(k)} → {v}"
                for k, v in m.items()
                if v
            ]
        lines += ["", tr("profiles.options") + ":", json.dumps(p.options, ensure_ascii=False, indent=2)]
        self.detail.setPlainText("\n".join(lines))

    def rename(self) -> None:
        pid = self._current()
        if not pid:
            return
        p = self.store.get(pid)
        name, ok = QInputDialog.getText(self, tr("profiles.rename"), tr("profile.name_prompt"), text=p.name)
        if ok and name.strip():
            p.name = name.strip()
            self.store.save(p)
            self.reload()
            self.changed.emit()

    def delete(self) -> None:
        pid = self._current()
        if not pid:
            return
        if (
            QMessageBox.question(self, tr("profiles.delete"), tr("profiles.delete_confirm"))
            == QMessageBox.StandardButton.Yes
        ):
            self.store.delete(pid)
            self.reload()
            self.changed.emit()

    def import_(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("profiles.import"), "", "HRFlow profile (*.json)")
        if path:
            try:
                self.store.import_from(Path(path))
            except Exception as exc:
                show_error(self, exc)
            self.reload()
            self.changed.emit()

    def export(self) -> None:
        pid = self._current()
        if not pid:
            return
        p = self.store.get(pid)
        path, _ = QFileDialog.getSaveFileName(
            self, tr("profiles.export"), f"{p.name}.json", "HRFlow profile (*.json)"
        )
        if path:
            try:
                self.store.export_to(pid, Path(path))
            except Exception as exc:
                show_error(self, exc)


class SettingsPage(QWidget):
    apply_requested = Signal(object)

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        title = QLabel(tr("nav.settings"))
        title.setObjectName("PageTitle")
        lay.addWidget(title)
        card = QFrame()
        card.setObjectName("Card")
        form = QFormLayout(card)
        self.lang = QComboBox()
        self.lang.addItem("English", "en")
        self.lang.addItem("العربية", "ar")
        self.lang.setCurrentIndex(self.lang.findData(settings.language))
        form.addRow(tr("settings.language"), self.lang)
        self.theme = QComboBox()
        self.theme.addItem(tr("settings.dark"), "dark")
        self.theme.addItem(tr("settings.light"), "light")
        self.theme.setCurrentIndex(self.theme.findData(settings.theme))
        form.addRow(tr("settings.theme"), self.theme)
        self.report_lang = QComboBox()
        self.report_lang.addItem(tr("settings.same_as_ui"), "auto")
        self.report_lang.addItem("English", "en")
        self.report_lang.addItem("العربية", "ar")
        self.report_lang.setCurrentIndex(self.report_lang.findData(settings.report_language))
        form.addRow(tr("settings.report_language"), self.report_lang)
        self.max_mb = QSpinBox()
        self.max_mb.setRange(1, 4096)
        self.max_mb.setSuffix(" MB")
        self.max_mb.setValue(settings.max_file_mb)
        form.addRow(tr("settings.max_file"), self.max_mb)
        out_row = QHBoxLayout()
        self.out_dir = QLineEdit(settings.default_output_dir)
        self.out_dir.setPlaceholderText(tr("settings.output_dir_hint"))
        browse = QPushButton(tr("settings.browse"))
        browse.clicked.connect(self._browse)
        out_row.addWidget(self.out_dir, 1)
        out_row.addWidget(browse)
        form.addRow(tr("settings.output_dir"), out_row)
        self.numbers = QCheckBox(tr("export.numbers"))
        self.numbers.setChecked(settings.write_numbers_as_numbers)
        form.addRow(self.numbers)
        lay.addWidget(card)
        save = QPushButton(tr("settings.save"))
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        row = QHBoxLayout()
        row.addWidget(save)
        row.addStretch(1)
        lay.addLayout(row)

        about = QLabel(
            tr(
                "settings.about",
                app=APP_NAME,
                version=__version__,
                data=str(app_data_dir()),
                logs=str(log_dir()),
            )
        )
        about.setWordWrap(True)
        about.setObjectName("Muted")
        about.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(about)
        lay.addStretch(1)

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("settings.output_dir"), self.out_dir.text())
        if d:
            self.out_dir.setText(d)

    def _save(self) -> None:
        s = Settings(
            language=self.lang.currentData(),
            theme=self.theme.currentData(),
            max_file_mb=self.max_mb.value(),
            default_output_dir=self.out_dir.text().strip(),
            include_source_row=self.settings.include_source_row,
            report_language=self.report_lang.currentData(),
            write_numbers_as_numbers=self.numbers.isChecked(),
            confirm_before_export=self.settings.confirm_before_export,
        ).validate()
        self.apply_requested.emit(s)
