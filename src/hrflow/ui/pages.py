"""Settings page with two sections: preferences and saved workflows."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hrflow import APP_NAME, __version__
from hrflow.app.history import History
from hrflow.app.tasks import TASK_ICONS, TASKS
from hrflow.i18n import tr
from hrflow.profiles.store import ProfileStore
from hrflow.ui import dialogs, icons, theme
from hrflow.ui.components import (
    Card,
    ChoiceRow,
    EmptyState,
    Segmented,
    SettingRow,
    button,
    group_list,
    label,
    toast,
)
from hrflow.ui.guards import RingCheckBox, SafeComboBox
from hrflow.ui.paint import IconChip
from hrflow.ui.widgets import show_error
from hrflow.utils.appdirs import app_data_dir, log_dir
from hrflow.utils.settings import TEXT_SCALES, Settings
from hrflow.utils.text import isolate, ltr

PAGE_WIDTH = 1100  # a readable line from a setting's name to its control


def _form() -> QFormLayout:
    f = QFormLayout()
    f.setHorizontalSpacing(24)
    f.setVerticalSpacing(12)
    f.setLabelAlignment(Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter)
    f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
    return f


class ProfilesPage(QWidget):
    """Saved workflows: list, details, run, rename, delete, import and export."""

    changed = Signal()
    run_requested = Signal(object)

    def __init__(self, store: ProfileStore) -> None:
        super().__init__()
        self.store = store
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setMinimumWidth(260)
        self.list.setMaximumWidth(340)
        self.list.currentRowChanged.connect(self._show)
        left.addWidget(self.list, 1)
        imp = button(tr("profiles.import"), None, "upload", on_click=self.import_)
        left.addWidget(imp)
        lay.addLayout(left)
        self.detail_card = Card(padding=18, spacing=10)
        lay.addWidget(self.detail_card, 1)
        self.reload()

    def _clear_detail(self) -> None:
        while self.detail_card.lay.count():
            it = self.detail_card.lay.takeAt(0)
            w = it.widget() if it else None
            if w is not None:
                w.deleteLater()
            elif it is not None and it.layout() is not None:
                _clear_layout(it.layout())

    def reload(self) -> None:
        self.list.clear()
        for p in self.store.profiles():
            it = QListWidgetItem(
                icons.icon(TASK_ICONS.get(p.task, "bookmark"), "text2", 16),
                f"{p.name}\n{tr(TASKS[p.task].title) if p.task in TASKS else p.task}",
            )
            it.setData(Qt.ItemDataRole.UserRole, p.id)
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)
        else:
            self._clear_detail()
            self.detail_card.lay.addWidget(
                EmptyState("bookmark", tr("profiles.empty_title"), tr("profiles.empty"))
            )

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
        self._clear_detail()
        head = QHBoxLayout()
        head.addWidget(IconChip(TASK_ICONS.get(p.task, "bookmark"), "violet", 34, 17))
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(p.name, "title"))
        col.addWidget(label(tr(TASKS[p.task].title) if p.task in TASKS else p.task, "caption"))
        head.addLayout(col, 1)
        run = button(tr("dash.run_new_file"), "primary", "play", on_click=lambda: self.run_requested.emit(p))
        head.addWidget(run)
        self.detail_card.lay.addLayout(head)
        form = _form()
        form.addRow(label(tr("profiles.updated"), "caption"), label(p.updated or p.created))
        for slot, cols in p.expected_columns.items():
            text = ", ".join(cols[:12]) + (" …" if len(cols) > 12 else "")
            form.addRow(label(tr("profiles.expected_columns"), "caption"), label(isolate(text), wrap=True))
            _ = slot
        mapped = [
            f"{tr('role.' + k)} → {', '.join(v) if isinstance(v, list) else v}"
            for m in p.mappings.values()
            for k, v in m.items()
            if v
        ]
        form.addRow(label(tr("profiles.mappings"), "caption"), label("\n".join(mapped) or "—", wrap=True))
        opts = {k: v for k, v in p.options.items() if k not in ("merge_alignment",)}
        form.addRow(
            label(tr("profiles.options"), "caption"),
            label(json.dumps(opts, ensure_ascii=False)[:600], "caption", wrap=True),
        )
        self.detail_card.lay.addLayout(form)
        self.detail_card.lay.addStretch(1)
        actions = QHBoxLayout()
        actions.addWidget(button(tr("profiles.rename"), None, "edit", on_click=self.rename))
        actions.addWidget(button(tr("profiles.export"), None, "export", on_click=self.export))
        actions.addStretch(1)
        actions.addWidget(
            button(tr("profiles.delete"), "danger", "trash", on_click=self.delete, icon_tone="error")
        )
        self.detail_card.lay.addLayout(actions)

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
        if (
            pid
            and QMessageBox.question(self, tr("profiles.delete"), tr("profiles.delete_confirm"))
            == QMessageBox.StandardButton.Yes
        ):
            self.store.delete(pid)
            self.reload()
            self.changed.emit()

    def import_(self) -> None:
        path = dialogs.open_file(self, tr("profiles.import"), "", "HRFlow workflow (*.json)")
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
        path = dialogs.save_file(self, tr("profiles.export"), f"{p.name}.json", "HRFlow workflow (*.json)")
        if path:
            try:
                self.store.export_to(pid, Path(path))
            except Exception as exc:
                show_error(self, exc)


def _clear_layout(lay) -> None:
    while lay.count():
        it = lay.takeAt(0)
        if it.widget() is not None:
            it.widget().deleteLater()
        elif it.layout() is not None:
            _clear_layout(it.layout())


class SettingsPage(QWidget):
    apply_requested = Signal(object)
    history_cleared = Signal()
    names_cleared = Signal()

    def __init__(
        self,
        settings: Settings,
        profiles: ProfileStore | None = None,
        history: History | None = None,
        summary_provider=None,
    ) -> None:
        super().__init__()
        from hrflow.ui.appearance import AppearancePreview, ThemeShelf
        from hrflow.ui.page import PageFooter, PageHeader

        self.settings = settings
        self.history = history or History()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(48, 24, 48, 0)
        outer.setSpacing(0)
        self._outer = outer
        self.tabs = Segmented(
            [("general", tr("settings.tab_general")), ("workflows", tr("settings.tab_workflows"))]
        )
        self.tabs.changed.connect(self.show_tab)
        self.header = PageHeader(tr("nav.settings"), tr("settings.eyeline"), self.tabs)
        self.title = self.header.title
        self.subtitle = self.header.eyeline
        outer.addWidget(self.header)
        outer.addSpacing(18)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        general = QWidget()
        general.setObjectName("Transparent")
        prefgrid = QHBoxLayout(general)
        prefgrid.setContentsMargins(0, 0, 8, 0)
        prefgrid.setSpacing(32)
        left = QWidget()
        g = QVBoxLayout(left)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(8)
        prefgrid.addWidget(left, 135)
        self._summary_provider = summary_provider
        self.preview = AppearancePreview(summary_provider)
        side = QVBoxLayout()
        side.addWidget(self.preview)
        side.addStretch(1)
        self._side = side
        prefgrid.addLayout(side, 85)
        scroll.setWidget(general)
        self.stack.addWidget(scroll)
        self.profiles_page = ProfilesPage(profiles or ProfileStore())
        self.stack.addWidget(self.profiles_page)

        # Each section: a heading, then its settings as rows of one group, the name and what it does at
        # the start and the control at the end (the Windows Settings / PowerToys page), instead of a
        # filled card per section with a form inside it.
        # Appearance: two or three choices are buttons side by side, not a list to open
        self.lang = ChoiceRow()
        self.lang.addItem("English", "en")
        self.lang.addItem("العربية", "ar")
        self.lang.setCurrentIndex(max(self.lang.findData(settings.language), 0))
        self.theme = ChoiceRow()
        self.theme.addItem(tr("settings.dark"), "dark")
        self.theme.addItem(tr("settings.light"), "light")
        self.theme.setCurrentIndex(max(self.theme.findData(settings.theme), 0))
        self.text_size = ChoiceRow()
        for pct in TEXT_SCALES:
            self.text_size.addItem(f"{pct}%", pct)
        self.text_size.setCurrentIndex(max(self.text_size.findData(settings.text_scale), 0))
        self.text_preview = label(tr("settings.text_preview"), "body")  # one line, at the chosen size
        self.motion = ChoiceRow()
        for mode in ("full", "reduced", "off"):
            self.motion.addItem(tr(f"settings.motion.{mode}"), mode)
        self.motion.setCurrentIndex(max(self.motion.findData(settings.motion or "full"), 0))
        self.stars = ChoiceRow()
        for mode in ("soft", "static", "off"):
            self.stars.addItem(tr(f"settings.stars.{mode}"), mode)
        self.stars.setCurrentIndex(max(self.stars.findData(settings.stars or "soft"), 0))
        self.shelf = ThemeShelf(settings.finish)
        self.shelf.chosen.connect(lambda _n: self._save())
        self._section(g, tr("settings.appearance"), first=True)
        g.addWidget(self.shelf)
        g.addSpacing(4)
        g.addWidget(
            group_list(
                [
                    SettingRow(tr("settings.theme"), tr("settings.theme_sub"), self.theme),
                    SettingRow(tr("settings.language"), tr("settings.language_sub"), self.lang),
                    SettingRow(tr("settings.text_size"), self.text_preview, self.text_size),
                    SettingRow(tr("settings.motion"), tr("settings.motion_sub"), self.motion),
                    SettingRow(tr("settings.stars"), tr("settings.stars_sub"), self.stars),
                ]
            )
        )

        # Reports and files
        self.report_lang = SafeComboBox()
        self.report_lang.addItem(tr("settings.same_as_ui"), "auto")
        self.report_lang.addItem("English", "en")
        self.report_lang.addItem("العربية", "ar")
        self.report_lang.setCurrentIndex(max(self.report_lang.findData(settings.report_language), 0))
        self.numbers = RingCheckBox(tr("export.numbers"))
        self.numbers.setChecked(settings.write_numbers_as_numbers)
        out_row = QHBoxLayout()
        out_row.setSpacing(8)
        self.out_dir = QLineEdit(settings.default_output_dir)
        self.out_dir.setPlaceholderText(tr("settings.output_dir_hint"))
        self.out_dir.setMinimumWidth(300)
        out_row.addWidget(self.out_dir, 1)
        out_row.addWidget(button(tr("settings.browse"), None, "folder", on_click=self._browse))
        # one click, like the other choices here (the spin box drew its text against the border)
        self.max_mb = SafeComboBox()
        sizes = sorted({50, 100, 200, 300, 500, 1000, 2000, 4096, int(settings.max_file_mb)})
        for mb in sizes:
            self.max_mb.addItem(ltr(f"{mb:,} MB"), mb)  # "300 MB", not "MB 300", in Arabic
        self.max_mb.setCurrentIndex(self.max_mb.findData(int(settings.max_file_mb)))
        self.max_mb.setMinimumWidth(150)
        self._section(g, tr("settings.reports_files"))
        g.addWidget(
            group_list(
                [
                    SettingRow(tr("settings.report_language"), "", self.report_lang),
                    SettingRow(tr("settings.excel_values"), "", self.numbers),
                    SettingRow(tr("settings.output_dir"), "", out_row),
                    SettingRow(tr("settings.max_file"), "", self.max_mb),
                ]
            )
        )

        # Privacy: the switch names itself; what it keeps is said under it, the clearing at the end
        self.keep_history = RingCheckBox(tr("settings.keep_history"))
        self.keep_history.setChecked(settings.keep_history)
        # employee names kept in the local operations file (approved; see operations.names)
        self.remember_names = RingCheckBox(tr("settings.remember_names"))
        self.remember_names.setChecked(settings.remember_names)
        self._section(g, tr("settings.privacy"))
        g.addWidget(
            group_list(
                [
                    SettingRow(
                        self.keep_history,
                        tr("settings.privacy_note"),
                        button(tr("settings.clear_history"), None, "trash", on_click=self._clear_history),
                    ),
                    SettingRow(
                        self.remember_names,
                        tr("settings.names_note"),
                        button(tr("settings.clear_names"), None, "trash", on_click=self._clear_names),
                    ),
                ]
            )
        )

        # About
        about = QWidget()
        al = QVBoxLayout(about)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(2)
        for text in (
            tr("settings.about_short"),
            tr("settings.data_at", path=isolate(str(app_data_dir()))),
            tr("settings.logs_at", path=isolate(str(log_dir()))),
        ):
            lab = label(text, "caption", wrap=True)
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            al.addWidget(lab)
        self._section(g, tr("settings.about_head"))
        g.addWidget(group_list([SettingRow(f"{APP_NAME} {__version__}", about)]))
        g.addStretch(1)
        g.addSpacing(24)
        g.addWidget(PageFooter())

        for w in (self.lang, self.theme, self.report_lang, self.text_size, self.motion, self.stars):
            w.currentIndexChanged.connect(lambda _i: self._save())
        for c in (self.numbers, self.keep_history, self.remember_names):
            c.toggled.connect(lambda _on: self._save())
        self.max_mb.currentIndexChanged.connect(lambda _i: self._save())
        self.out_dir.editingFinished.connect(self._save)

    def _section(self, lay: QVBoxLayout, text: str, first: bool = False) -> None:
        from PySide6.QtGui import QFont as _QFont

        if not first:
            lay.addSpacing(22)
        head = label(text)
        head.setFont(theme.ui_font(20, _QFont.Weight.DemiBold))
        head.setContentsMargins(0, 0, 0, 6)
        lay.addWidget(head)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        from hrflow.ui.page import page_margins

        m = page_margins(self.width())
        self._outer.setContentsMargins(m, 24, m, 0)

    def refresh_preview(self) -> None:
        """Rebuild the appearance preview from the job in hand (called when the page opens)."""
        from hrflow.ui.appearance import AppearancePreview

        fresh = AppearancePreview(self._summary_provider)
        self._side.replaceWidget(self.preview, fresh)
        self.preview.deleteLater()
        self.preview = fresh

    def show_tab(self, key: str) -> None:
        self.tabs.set_current(key)
        self.stack.setCurrentIndex(0 if key == "general" else 1)
        if key == "workflows":
            self.profiles_page.reload()

    def _browse(self) -> None:
        d = dialogs.folder(self, tr("settings.output_dir"), self.out_dir.text())
        if d:
            self.out_dir.setText(d)
            self._save()

    def _clear_names(self) -> None:
        if (
            QMessageBox.question(self, tr("settings.clear_names"), tr("settings.clear_names_confirm"))
            == QMessageBox.StandardButton.Yes
        ):
            self.names_cleared.emit()
            toast(self, tr("settings.names_cleared"), "success")

    def _clear_history(self) -> None:
        if (
            QMessageBox.question(self, tr("settings.clear_history"), tr("settings.clear_history_confirm"))
            == QMessageBox.StandardButton.Yes
        ):
            self.history.clear()
            self.history_cleared.emit()
            toast(self, tr("settings.history_cleared"), "success")

    def values(self) -> Settings:
        return Settings(
            language=str(self.lang.currentData() or "en"),
            theme=str(self.theme.currentData() or "dark"),
            max_file_mb=int(self.max_mb.currentData() or 300),
            default_output_dir=self.out_dir.text().strip(),
            include_source_row=self.settings.include_source_row,
            report_language=self.report_lang.currentData(),
            write_numbers_as_numbers=self.numbers.isChecked(),
            confirm_before_export=self.settings.confirm_before_export,
            reduce_motion=(self.motion.currentData() or "full") != "full",
            sidebar_collapsed=self.settings.sidebar_collapsed,
            keep_history=self.keep_history.isChecked(),
            reviewer_label=self.settings.reviewer_label,
            text_scale=int(str(self.text_size.currentData() or 100)),
            remember_names=self.remember_names.isChecked(),
            finish=self.shelf.current(),
            motion=str(self.motion.currentData() or "full"),
            stars=str(self.stars.currentData() or "soft"),
        ).validate()

    def _save(self) -> None:
        self.apply_requested.emit(self.values())
