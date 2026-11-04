"""Pre-export review (Feature 14) and export flow."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressDialog,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from hrflow.core.models import TaskResult
from hrflow.i18n import language, tr, value_text
from hrflow.reports.exporter import export_result
from hrflow.reports.localize import localize_value, table_title
from hrflow.reports.review import build_review
from hrflow.ui.theme import severity_color
from hrflow.ui.widgets import show_error
from hrflow.ui.workers import Worker, start
from hrflow.utils.paths import suggest_output_name, unique_path
from hrflow.utils.settings import Settings


class PreExportDialog(QDialog):
    def __init__(self, result: TaskResult, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.task_result = result
        self.setWindowTitle(tr("export.title"))
        self.setMinimumSize(720, 640)
        review = build_review(result)
        lay = QVBoxLayout(self)

        status = QLabel(
            tr(
                review.export_status.replace("export.", "results."),
                errors=review.errors,
                reviews=review.reviews,
            )
        )
        status.setWordWrap(True)
        key = {"export.clean": "ok", "export.with_unresolved": "review", "export.incomplete": "error"}
        status.setStyleSheet(f"font-weight: 700; color: {severity_color(key[review.export_status])};")
        lay.addWidget(status)
        for w in review.warnings_text:
            lab = QLabel("⚠ " + tr(w, errors=review.errors, reviews=review.reviews))
            lab.setWordWrap(True)
            lab.setObjectName("Banner")
            lay.addWidget(lab)

        box = QGroupBox(tr("export.summary"))
        form = QFormLayout(box)
        for k in (
            "input_records",
            "output_records",
            "valid_records",
            "invalid_records",
            "duplicate_candidates",
            "missing_values",
            "proposed_changes",
            "unresolved",
        ):
            if k in result.stats:
                form.addRow(tr("stat." + k), QLabel(f"{result.stats[k]:,}"))
        form.addRow(tr("export.files_used"), QLabel("\n".join(review.files)))
        rules = QLabel(
            "\n".join(
                f"{tr(k)}: {value_text(localize_value(v) if isinstance(v, str) else v)}"
                for k, v in review.rules
            )
        )
        rules.setWordWrap(True)
        form.addRow(tr("export.rules_applied"), rules)
        lay.addWidget(box)

        fmt_box = QGroupBox(tr("export.format"))
        fl = QVBoxLayout(fmt_box)
        row = QHBoxLayout()
        self.r_xlsx = QRadioButton(tr("export.xlsx"))
        self.r_csv = QRadioButton(tr("export.csv"))
        self.r_pdf = QRadioButton(tr("export.pdf"))
        self.r_xlsx.setChecked(True)
        for r in (self.r_xlsx, self.r_csv, self.r_pdf):
            row.addWidget(r)
            r.toggled.connect(self._fmt_changed)
        fl.addLayout(row)
        self.tables = QListWidget()
        self.tables.setMaximumHeight(140)
        for o in result.outputs:
            it = QListWidgetItem(f"{table_title(o.key)} ({o.df.height:,})")
            it.setData(Qt.ItemDataRole.UserRole, o.key)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.tables.addItem(it)
        self.tables_label = QLabel(tr("export.tables"))
        fl.addWidget(self.tables_label)
        fl.addWidget(self.tables)
        self.csv_table = QComboBox()
        for o in result.outputs:
            self.csv_table.addItem(table_title(o.key), o.key)
        self.csv_table.addItem(tr("sheet.findings"), "findings")
        self.csv_label = QLabel(tr("export.csv_table"))
        fl.addWidget(self.csv_label)
        fl.addWidget(self.csv_table)
        opts = QHBoxLayout()
        opts.addWidget(QLabel(tr("export.language")))
        self.lang = QComboBox()
        self.lang.addItem("English", "en")
        self.lang.addItem("العربية", "ar")
        rep_lang = settings.report_language if settings.report_language != "auto" else language()
        self.lang.setCurrentIndex(self.lang.findData(rep_lang))
        opts.addWidget(self.lang)
        self.numbers = QCheckBox(tr("export.numbers"))
        self.numbers.setChecked(settings.write_numbers_as_numbers)
        opts.addWidget(self.numbers)
        opts.addStretch(1)
        fl.addLayout(opts)
        lay.addWidget(fmt_box)

        note = QLabel(tr("export.originals_safe"))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.ok = bb.addButton(tr("export.choose_location"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.ok.setObjectName("Primary")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._fmt_changed()

    def _fmt_changed(self) -> None:
        xlsx, csv = self.r_xlsx.isChecked(), self.r_csv.isChecked()
        self.tables.setVisible(xlsx)
        self.tables_label.setVisible(xlsx)
        self.csv_table.setVisible(csv)
        self.csv_label.setVisible(csv)
        self.numbers.setVisible(xlsx)

    def ext(self) -> str:
        return ".xlsx" if self.r_xlsx.isChecked() else (".csv" if self.r_csv.isChecked() else ".pdf")

    def selected_tables(self) -> list[str]:
        return [
            self.tables.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.tables.count())
            if self.tables.item(i).checkState() == Qt.CheckState.Checked
        ]


def run_export(parent: QWidget, result: TaskResult, settings: Settings, protected: list[str]) -> None:
    dlg = PreExportDialog(result, settings, parent)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return
    ext = dlg.ext()
    src = result.inputs[0].label if result.inputs else "HRFlow"
    folder = settings.default_output_dir or (str(Path(result.inputs[0].path).parent) if result.inputs else "")
    if not folder or not os.path.isdir(folder):
        folder = str(Path.home() / "Documents")
    suggested = unique_path(Path(folder) / suggest_output_name(src, tr("task." + result.task, "en"), ext))
    filt = {".xlsx": "Excel (*.xlsx)", ".csv": "CSV (*.csv)", ".pdf": "PDF (*.pdf)"}[ext]
    path, _ = QFileDialog.getSaveFileName(parent, tr("export.save_as"), str(suggested), filt)
    if not path:
        return
    if not path.lower().endswith(ext):
        path += ext
    lang = dlg.lang.currentData()
    tables = dlg.selected_tables()
    csv_table = dlg.csv_table.currentData()
    numbers = dlg.numbers.isChecked()

    prog = QProgressDialog(tr("export.writing"), tr("common.cancel"), 0, 100, parent)
    prog.setWindowModality(Qt.WindowModality.WindowModal)
    prog.setMinimumDuration(300)

    def job(progress):
        return export_result(result, path, lang, tables, csv_table, numbers, protected, progress)

    w = Worker(job)
    prog.canceled.connect(w.cancel)
    w.signals.progress.connect(lambda f, _s: prog.setValue(int(f * 100)))

    def done(target) -> None:
        prog.close()
        review = build_review(result)
        key = "export.done" if review.export_status == "export.clean" else "export.done_unresolved"
        box = QMessageBox(parent)
        box.setWindowTitle(tr("export.title"))
        box.setText(tr(key, file=str(target), errors=review.errors, reviews=review.reviews))
        open_btn = box.addButton(tr("export.open_folder"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        box.exec()
        if box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(target).parent)))

    def failed(exc) -> None:
        prog.close()
        show_error(parent, exc)

    def cancelled() -> None:
        prog.close()
        QMessageBox.information(parent, tr("export.title"), tr("export.cancelled"))

    w.signals.done.connect(done)
    w.signals.failed.connect(failed)
    w.signals.cancelled.connect(cancelled)
    start(w)
