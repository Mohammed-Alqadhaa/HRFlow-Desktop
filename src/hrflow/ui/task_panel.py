"""Guided workflow for one task: import -> preview -> map columns -> options -> run -> review -> export."""

from __future__ import annotations

import logging
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from hrflow.app.tasks import TASKS, TaskInputs, run_task, suggest_mapping
from hrflow.core.models import Dataset, TaskResult
from hrflow.i18n import tr
from hrflow.profiles.store import Profile, ProfileStore
from hrflow.ui.export_dialog import run_export
from hrflow.ui.merge_panel import MergePanel
from hrflow.ui.models import FrameModel
from hrflow.ui.results import ResultsView, make_table
from hrflow.ui.widgets import FileSlot, RoleMapper, show_error
from hrflow.ui.workers import Worker, start
from hrflow.utils.settings import Settings

log = logging.getLogger(__name__)


class TaskPanel(QWidget):
    def __init__(
        self, task_id: str, settings: Settings, profiles: ProfileStore, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.spec = TASKS[task_id]
        self.settings = settings
        self.profiles = profiles
        self.result: TaskResult | None = None
        self._worker: Worker | None = None
        self._dismissed_profiles: set[str] = set()

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        split = QSplitter(Qt.Orientation.Horizontal)
        outer.addWidget(split)

        # ---------------- left: setup
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(500)
        left = QWidget()
        scroll.setWidget(left)
        lay = QVBoxLayout(left)
        lay.setContentsMargins(4, 4, 10, 4)
        desc = QLabel(tr(self.spec.description))
        desc.setWordWrap(True)
        desc.setObjectName("Muted")
        lay.addWidget(desc)

        prof = QHBoxLayout()
        prof.addWidget(QLabel(tr("profile.label")))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumContentsLength(12)
        self.profile_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        prof.addWidget(self.profile_combo, 1)
        apply_btn = QPushButton(tr("profile.apply"))
        apply_btn.clicked.connect(self._apply_selected_profile)
        prof.addWidget(apply_btn)
        lay.addLayout(prof)
        prof2 = QHBoxLayout()
        prof2.addStretch(1)
        save_btn = QPushButton(tr("profile.save"))
        save_btn.clicked.connect(self.save_profile)
        prof2.addWidget(save_btn)
        lay.addLayout(prof2)
        self.banner = QLabel()
        self.banner.setObjectName("Banner")
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)
        self.banner_btn = QPushButton(tr("profile.apply_suggested"))
        self.banner_btn.setVisible(False)
        self.banner_btn.clicked.connect(self._apply_suggested)
        lay.addWidget(self.banner)
        lay.addWidget(self.banner_btn)
        self._suggested: Profile | None = None

        self.slots: dict[str, FileSlot] = {}
        self.mappers: dict[str, RoleMapper] = {}
        for i, slot in enumerate(self.spec.slots, start=1):
            fs = FileSlot(slot, settings.max_file_bytes)
            fs.changed.connect(lambda s=slot.id: self._slot_changed(s))
            fs.preview_requested.connect(self._show_preview)
            step = QLabel(tr("step.import", n=i))
            step.setObjectName("Muted")
            lay.addWidget(fs)
            self.slots[slot.id] = fs
            if slot.roles:
                box = QGroupBox(tr("step.mapping", file=tr(slot.label)))
                bl = QVBoxLayout(box)
                mapper = RoleMapper(slot.roles)
                bl.addWidget(mapper)
                box.setVisible(False)
                self.mappers[slot.id] = mapper
                mapper.setProperty("box", box)
                lay.addWidget(box)

        self.merge_panel: MergePanel | None = None
        if self.spec.custom == "merge":
            self.merge_panel = MergePanel()
            self.merge_panel.setVisible(False)
            lay.addWidget(self.merge_panel)

        from hrflow.ui.widgets import OptionsForm

        self.options = OptionsForm(self.spec.options)
        if self.spec.options:
            ob = QGroupBox(tr("step.options"))
            ol = QVBoxLayout(ob)
            ol.addWidget(self.options)
            lay.addWidget(ob)

        run_row = QHBoxLayout()
        self.run_btn = QPushButton(tr("task.run"))
        self.run_btn.setObjectName("Primary")
        self.run_btn.setMinimumHeight(36)
        self.run_btn.clicked.connect(self.run)
        run_row.addWidget(self.run_btn, 1)
        self.cancel_btn = QPushButton(tr("common.cancel"))
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.setVisible(False)
        run_row.addWidget(self.cancel_btn)
        lay.addLayout(run_row)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        lay.addWidget(self.progress)
        self.stage = QLabel("")
        self.stage.setObjectName("Muted")
        lay.addWidget(self.stage)
        lay.addStretch(1)
        split.addWidget(scroll)

        # ---------------- right: preview + results
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(10, 4, 4, 4)
        top = QHBoxLayout()
        self.export_btn = QPushButton(tr("export.button"))
        self.export_btn.setObjectName("Primary")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self.export)
        top.addStretch(1)
        top.addWidget(self.export_btn)
        rl.addLayout(top)
        self.tabs = QTabWidget()
        self.preview_model = FrameModel()
        self.preview_view = make_table(self.preview_model)
        pv = QWidget()
        pvl = QVBoxLayout(pv)
        pvl.setContentsMargins(0, 0, 0, 0)
        self.preview_label = QLabel(tr("preview.empty"))
        self.preview_label.setObjectName("Muted")
        pvl.addWidget(self.preview_label)
        pvl.addWidget(self.preview_view, 1)
        self.tabs.addTab(pv, tr("tab.preview"))
        self.results = ResultsView()
        self.tabs.addTab(self.results, tr("tab.results"))
        rl.addWidget(self.tabs, 1)
        split.addWidget(right)
        split.setSizes([520, 860])
        split.setCollapsible(0, False)
        split.setStretchFactor(1, 1)
        self.reload_profiles()

    # ------------------------------------------------------------------ data
    def datasets(self, slot: str) -> list[Dataset]:
        return self.slots[slot].datasets

    def _show_preview(self, ds: Dataset) -> None:
        self.preview_model.set_frame(ds.df.head(5000))
        more = f" — {tr('preview.first', n='5,000')}" if ds.height > 5000 else ""
        self.preview_label.setText(f"{ds.label}: {ds.height:,} × {len(ds.columns)}{more}")
        self.tabs.setCurrentIndex(0)

    def _slot_changed(self, slot_id: str) -> None:
        dss = self.datasets(slot_id)
        mapper = self.mappers.get(slot_id)
        if mapper is not None:
            box = mapper.property("box")
            if dss:
                spec = next(s for s in self.spec.slots if s.id == slot_id)
                mapper.set_columns(dss[0].columns, suggest_mapping(spec, dss[0]))
            box.setVisible(bool(dss))
        if self.merge_panel is not None and slot_id == "files":
            self.merge_panel.set_datasets(dss)
            self.merge_panel.setVisible(len(dss) >= 1)
        if dss:
            self._check_profiles(slot_id, dss[0])
        self.result = None
        self.export_btn.setEnabled(False)

    # ------------------------------------------------------------------ profiles
    def reload_profiles(self) -> None:
        self.profile_combo.clear()
        self.profile_combo.addItem(tr("profile.none"), None)
        for p in self.profiles.profiles(self.spec.id):
            self.profile_combo.addItem(p.name, p.id)

    def _check_profiles(self, slot_id: str, ds: Dataset) -> None:
        matches = [
            m
            for m in self.profiles.match(self.spec.id, slot_id, ds.columns)
            if m.profile.id not in self._dismissed_profiles
        ]
        if not matches:
            self.banner.setVisible(False)
            self.banner_btn.setVisible(False)
            return
        m = matches[0]
        self._suggested = m.profile
        text = tr("profile.suggest", name=m.profile.name, score=int(m.score * 100))
        if not m.exact:
            text += "\n" + tr(
                "profile.structure_changed",
                missing=", ".join(m.missing) or "-",
                unexpected=", ".join(m.unexpected) or "-",
            )
        self.banner.setText(text)
        self.banner.setVisible(True)
        self.banner_btn.setVisible(True)

    def _apply_suggested(self) -> None:
        if self._suggested:
            self.apply_profile(self._suggested)
            self.banner.setVisible(False)
            self.banner_btn.setVisible(False)

    def _apply_selected_profile(self) -> None:
        pid = self.profile_combo.currentData()
        if not pid:
            return
        try:
            self.apply_profile(self.profiles.get(pid))
        except Exception as exc:
            show_error(self, exc)

    def apply_profile(self, prof: Profile) -> None:
        issues: list[str] = []
        for slot_id, expected in prof.expected_columns.items():
            dss = self.datasets(slot_id) if slot_id in self.slots else []
            if dss:
                have = set(dss[0].columns)
                miss = [c for c in expected if c not in have]
                extra = [c for c in dss[0].columns if c not in set(expected)]
                if miss or extra:
                    issues.append(
                        tr(
                            "profile.slot_diff",
                            file=dss[0].label,
                            missing=", ".join(miss) or "-",
                            unexpected=", ".join(extra) or "-",
                        )
                    )
        if issues:
            ans = QMessageBox.question(
                self, tr("profile.confirm_title"), tr("profile.confirm_changed") + "\n\n" + "\n".join(issues)
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        for slot_id, mapping in prof.mappings.items():
            mapper = self.mappers.get(slot_id)
            dss = self.datasets(slot_id) if slot_id in self.slots else []
            if mapper is not None and dss:
                cols = dss[0].columns
                clean: dict[str, Any] = {}
                for role, v in mapping.items():
                    if isinstance(v, list):
                        clean[role] = [c for c in v if c in cols]
                    else:
                        clean[role] = v if v in cols else None
                mapper.set_columns(cols, clean)
        self.options.set_values(prof.options)
        if self.merge_panel is not None and "merge_alignment" in prof.options:
            names = {d.label: i for i, d in enumerate(self.datasets("files"))}
            align = {}
            for item in prof.options.get("merge_alignment", []):
                for i, d in enumerate(self.datasets("files")):
                    if item.get("source") in d.columns:
                        align[(i, item["source"])] = item.get("target") or None
            _ = names
            self.merge_panel.set_datasets(self.datasets("files"), alignment=align)
            keys = prof.options.get("merge_keys") or []
            self.merge_panel.keys.set_items(
                [self.merge_panel.keys.item(i).text() for i in range(self.merge_panel.keys.count())], keys
            )
        idx = self.profile_combo.findData(prof.id)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)
        self._dismissed_profiles.add(prof.id)

    def save_profile(self) -> None:
        if not any(self.datasets(s.id) for s in self.spec.slots):
            QMessageBox.information(self, tr("profile.save"), tr("profile.need_file"))
            return
        name, ok = QInputDialog.getText(self, tr("profile.save"), tr("profile.name_prompt"))
        if not ok or not name.strip():
            return
        options = self.options.values()
        if self.merge_panel is not None:
            options["merge_alignment"] = [
                {"source": col, "target": t or ""} for (_i, col), t in self.merge_panel.alignment().items()
            ]
            options["merge_keys"] = self.merge_panel.key_columns()
        prof = Profile(
            name=name.strip(),
            task=self.spec.id,
            expected_columns={
                s.id: self.datasets(s.id)[0].columns for s in self.spec.slots if self.datasets(s.id)
            },
            mappings={sid: m.mapping() for sid, m in self.mappers.items() if self.datasets(sid)},
            options=options,
        )
        try:
            self.profiles.save(prof)
        except Exception as exc:
            show_error(self, exc)
            return
        self.reload_profiles()
        self.profile_combo.setCurrentIndex(self.profile_combo.findData(prof.id))
        QMessageBox.information(self, tr("profile.save"), tr("profile.saved", name=prof.name))

    # ------------------------------------------------------------------ run
    def inputs(self) -> TaskInputs:
        t = TaskInputs()
        for s in self.spec.slots:
            t.datasets[s.id] = list(self.datasets(s.id))
            if s.id in self.mappers and t.datasets[s.id]:
                t.mapping[s.id] = self.mappers[s.id].mapping()
        t.options = self.options.values()
        if self.merge_panel is not None:
            t.extra["alignment"] = self.merge_panel.alignment()
            t.extra["key_columns"] = self.merge_panel.key_columns()
        return t

    def run(self) -> None:
        if any(fs.busy() for fs in self.slots.values()):
            return
        missing = [tr(s.label) for s in self.spec.slots if s.required and not self.datasets(s.id)]
        if self.spec.custom == "merge" and len(self.datasets("files")) < 2:
            missing.append(tr("merge.need_two"))
        for sid, mapper in self.mappers.items():
            if self.datasets(sid):
                missing += mapper.missing_required()
        if missing:
            QMessageBox.warning(
                self, tr("task.cannot_run"), tr("task.missing_inputs") + "\n• " + "\n• ".join(missing)
            )
            return
        inputs = self.inputs()
        self.run_btn.setEnabled(False)
        self.cancel_btn.setVisible(True)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.export_btn.setEnabled(False)
        w = Worker(lambda progress, t: run_task(self.spec.id, t, progress), inputs)
        w.signals.progress.connect(self._on_progress)
        w.signals.done.connect(self._on_done)
        w.signals.failed.connect(self._on_failed)
        w.signals.cancelled.connect(self._on_cancelled)
        self._worker = start(w)

    def cancel(self) -> None:
        if self._worker:
            self._worker.cancel()
            self.stage.setText(tr("task.cancelling"))

    def _on_progress(self, f: float, stage: str) -> None:
        self.progress.setValue(int(f * 100))
        if stage:
            self.stage.setText(tr(stage))

    def _finish(self) -> None:
        self._worker = None
        self.run_btn.setEnabled(True)
        self.cancel_btn.setVisible(False)
        self.progress.setVisible(False)

    def _on_done(self, result: TaskResult) -> None:
        self._finish()
        self.result = result
        self.stage.setText(tr("task.finished"))
        self.results.show_result(result)
        self.tabs.setCurrentIndex(1)
        self.export_btn.setEnabled(True)

    def _on_failed(self, exc: BaseException) -> None:
        self._finish()
        self.stage.setText(tr("task.failed"))
        show_error(self, exc)

    def _on_cancelled(self) -> None:
        self._finish()
        self.stage.setText(tr("task.cancelled"))

    def export(self) -> None:
        if self.result is None:
            return
        protected = [d.source.path for s in self.spec.slots for d in self.datasets(s.id)]
        run_export(self, self.result, self.settings, protected)


class SectionPage(QWidget):
    """A navigation section containing one or more task panels as tabs."""

    def __init__(
        self, title_key: str, task_ids: list[str], settings: Settings, profiles: ProfileStore
    ) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        title = QLabel(tr(title_key))
        title.setObjectName("PageTitle")
        lay.addWidget(title)
        self.panels: list[TaskPanel] = []
        if len(task_ids) == 1:
            p = TaskPanel(task_ids[0], settings, profiles)
            self.panels.append(p)
            lay.addWidget(p, 1)
        else:
            tabs = QTabWidget()
            for tid in task_ids:
                p = TaskPanel(tid, settings, profiles)
                self.panels.append(p)
                tabs.addTab(p, tr(TASKS[tid].title))
            lay.addWidget(tabs, 1)


__all__ = ["QFrame", "SectionPage", "TaskPanel"]
