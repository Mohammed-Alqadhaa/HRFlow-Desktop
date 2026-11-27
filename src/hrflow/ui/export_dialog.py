"""Pre-export review (Feature 14) and the export flow."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hrflow.core.models import TaskResult
from hrflow.i18n import language, tr, value_text
from hrflow.reports.exporter import export_result
from hrflow.reports.localize import localize_value, table_title
from hrflow.reports.review import build_review
from hrflow.ui import dialogs, icons, theme
from hrflow.ui.components import Banner, Card, Expander, button, label, toast
from hrflow.ui.guards import RingCheckBox, SafeComboBox
from hrflow.ui.widgets import show_error
from hrflow.ui.workers import Worker, start
from hrflow.utils.paths import suggest_output_name, unique_path
from hrflow.utils.settings import Settings
from hrflow.utils.text import isolate

FORMATS = [
    (".xlsx", "export.xlsx", "table", "export.xlsx_hint"),
    (".pdf", "export.pdf", "file", "export.pdf_hint"),
    (".csv", "export.csv", "columns", "export.csv_hint"),
]


class FormatButton(QPushButton):
    def __init__(self, title: str, hint: str, icon_name: str) -> None:
        super().__init__()
        self.setProperty("variant", "tile")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(64)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(10)
        ic = label()
        ic.setPixmap(icons.pixmap(icon_name, "accent_fg", 22))
        lay.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(title, "subtitle"))
        col.addWidget(label(hint, "caption"))
        lay.addLayout(col, 1)
        self.setAccessibleName(title)


class PreExportDialog(QDialog):
    def __init__(self, result: TaskResult, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.task_result = result
        self.setWindowTitle(tr("export.title"))
        self.setObjectName("PreExport")
        t = theme.TOKENS[theme.current()]
        # dialog: the paper surface with the key colour along its top edge (prototype dialog)
        self.setStyleSheet(
            f"QDialog#PreExport {{ background: {t['paper']}; border-top: 3px solid {t['key']}; }}"
            f"QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}"
        )
        self.setMinimumSize(680, 600)
        self.resize(760, 720)
        review = build_review(result)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(24, 20, 24, 12)
        lay.setSpacing(14)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        from hrflow.ui.page import Eyeline

        lay.addWidget(Eyeline(tr("task." + result.task), "sec"))
        heading = label(tr("export.title"))
        heading.setProperty("role", "serif")
        lay.addWidget(heading)
        tone = {"export.clean": "success", "export.with_unresolved": "review", "export.incomplete": "error"}
        status = Banner(
            tone[review.export_status],
            tr(
                review.export_status.replace("export.", "results."),
                errors=review.errors,
                reviews=review.reviews,
            ),
        )
        lay.addWidget(status)
        for w in review.warnings_text:
            if w in ("review.warn_errors", "review.warn_reviews"):
                continue  # already summarised by the status banner
            lay.addWidget(Banner("review", tr(w, errors=review.errors, reviews=review.reviews)))

        st = result.stats
        # .reporthead: what is exported and how many rows, between two rules
        head = QFrame()
        head.setObjectName("ReportHead")
        head.setStyleSheet(
            f"QFrame#ReportHead {{ border: none; border-top: 2px solid {t['line']}; border-bottom: 2px solid {t['line']}; }}"
        )
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 15, 0, 15)
        hcol = QVBoxLayout()
        hcol.setSpacing(2)
        hcol.addWidget(label(tr("export.files_used"), "small"))
        first = label(isolate(review.files[0]) if review.files else tr("task." + result.task))
        first.setProperty("role", "filecode")
        hcol.addWidget(first)
        hl.addLayout(hcol, 1)
        rows = QLabel(f"{st.get('output_records', 0):,}")
        rows.setFont(theme.ui_font(31, QFont.Weight.Medium))
        rows.setStyleSheet(f"color: {t['sec']};")
        rows.setProperty("export_rows", True)
        hl.addWidget(rows, 0, Qt.AlignmentFlag.AlignBottom)
        hl.addWidget(label(tr("export.rows_word"), "caption"), 0, Qt.AlignmentFlag.AlignBottom)
        lay.addWidget(head)
        # .krow: the figures of the run, label and value on one hairlined row each
        facts = [
            (tr("stat.input_records"), f"{st.get('input_records', 0):,}", ""),
            (tr("stat.output_records"), f"{st.get('output_records', 0):,}", ""),
            (tr("sev.error"), f"{review.errors:,}", "error" if review.errors else ""),
            (tr("sev.review"), f"{review.reviews:,}", "review" if review.reviews else ""),
            (tr("stat.proposed_changes"), f"{st.get('proposed_changes', 0):,}", ""),
            (tr("stat.duplicate_candidates"), f"{st.get('duplicate_candidates', 0):,}", ""),
        ]
        kbox = QWidget()
        kl = QVBoxLayout(kbox)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(0)
        for cap, value, vt in facts:
            row = QFrame()
            row.setObjectName("KRow")
            row.setStyleSheet(f"QFrame#KRow {{ border: none; border-top: 1px solid {t['line']}; }}")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 8, 0, 8)
            rl.addWidget(label(cap, "body"), 1)
            v = label(value, "body", tone=vt or None)
            v.setFont(theme.ui_font(14, QFont.Weight.DemiBold))
            rl.addWidget(v)
            kl.addWidget(row)
        lay.addWidget(kbox)

        details = QWidget()
        dl = QFormLayout(details)
        dl.setContentsMargins(4, 0, 4, 0)
        dl.setVerticalSpacing(6)
        dl.addRow(
            label(tr("export.files_used"), "caption"),
            label("\n".join(isolate(f) for f in review.files), wrap=True),
        )
        rules = "\n".join(
            f"{tr(k)}: {value_text(localize_value(v) if isinstance(v, str) else v)}" for k, v in review.rules
        )
        dl.addRow(label(tr("export.rules_applied"), "caption"), label(rules, wrap=True))
        lay.addWidget(
            Expander(
                tr("export.details"),
                details,
                summary=tr("export.n_rules", count=len(review.rules)),
                icon_name="info",
            )
        )

        lay.addWidget(label(tr("export.format"), "subtitle"))
        fmt_row = QHBoxLayout()
        self.format_group = QButtonGroup(self)
        self.format_buttons: dict[str, FormatButton] = {}
        for ext, title, ic, hint in FORMATS:
            b = FormatButton(tr(title), tr(hint), ic)
            self.format_group.addButton(b)
            self.format_buttons[ext] = b
            b.toggled.connect(lambda _on: self._fmt_changed())
            fmt_row.addWidget(b)
        lay.addLayout(fmt_row)
        self.r_xlsx, self.r_pdf, self.r_csv = (self.format_buttons[e] for e in (".xlsx", ".pdf", ".csv"))

        self.options_card = Card(padding=12, spacing=8)
        self.options_card.setObjectName("ExportOptions")
        self.options_card.setStyleSheet(
            f"QFrame#ExportOptions {{ background: transparent; border: none; border-top: 1px solid {t['line']};"
            f" border-radius: 0; }}"
        )
        self.options_card.lay.setContentsMargins(0, 12, 0, 0)
        self.tables_label = label(tr("export.tables"), "caption")
        self.options_card.lay.addWidget(self.tables_label)
        self.tables = QListWidget()
        self.tables.setMaximumHeight(130)
        for o in result.outputs:
            it = QListWidgetItem(f"{table_title(o.key)}  ({o.df.height:,})")
            it.setData(Qt.ItemDataRole.UserRole, o.key)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.tables.addItem(it)
        self.options_card.lay.addWidget(self.tables)
        self.csv_label = label(tr("export.csv_table"), "caption")
        self.options_card.lay.addWidget(self.csv_label)
        self.csv_table = SafeComboBox()
        for o in result.outputs:
            self.csv_table.addItem(table_title(o.key), o.key)
        self.csv_table.addItem(tr("sheet.findings"), "findings")
        self.options_card.lay.addWidget(self.csv_table)
        opts = QHBoxLayout()
        opts.addWidget(label(tr("export.language"), "caption"))
        self.lang = SafeComboBox()
        self.lang.addItem("English", "en")
        self.lang.addItem("العربية", "ar")
        rep_lang = settings.report_language if settings.report_language != "auto" else language()
        self.lang.setCurrentIndex(max(self.lang.findData(rep_lang), 0))
        opts.addWidget(self.lang)
        opts.addStretch(1)
        self.numbers = RingCheckBox(tr("export.numbers"))
        self.numbers.setChecked(settings.write_numbers_as_numbers)
        opts.addWidget(self.numbers)
        self.options_card.lay.addLayout(opts)
        lay.addWidget(self.options_card)
        lay.addStretch(1)

        footer = QHBoxLayout()
        footer.setContentsMargins(24, 12, 24, 18)
        safe = QHBoxLayout()
        safe.setSpacing(6)
        lock = label()
        lock.setPixmap(icons.pixmap("lock", "text3", 14))
        safe.addWidget(lock)
        safe.addWidget(label(tr("export.originals_safe_short"), "caption"))
        safe.addStretch(1)
        footer.addLayout(safe, 1)
        cancel = button(tr("common.cancel"), None, on_click=self.reject)
        self.ok = button(tr("export.choose_location"), "primary", "export", on_click=self.accept)
        footer.addWidget(cancel)
        footer.addWidget(self.ok)
        outer.addLayout(footer)
        self.r_xlsx.setChecked(True)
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


def default_outputs_dir() -> Path:
    """Documents\\HRFlow Outputs: where exported results go unless Settings say otherwise."""
    return Path.home() / "Documents" / "HRFlow Outputs"


def _open_folder(folder: str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(folder))


def run_export(
    parent: QWidget,
    result: TaskResult,
    settings: Settings,
    protected: list[str],
    on_done: Callable[[str], None] | None = None,
) -> None:
    dlg = PreExportDialog(result, settings, parent)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return
    ext = dlg.ext()
    src = result.inputs[0].label if result.inputs else "HRFlow"
    # results go to an outputs folder of their own, never next to the input files (UX-28)
    folder = settings.default_output_dir or str(default_outputs_dir())
    if not os.path.isdir(folder):
        try:
            Path(folder).mkdir(parents=True, exist_ok=True)
        except OSError:
            folder = str(Path.home() / "Documents")
    name_lang = dlg.lang.currentData() or language()
    suggested = unique_path(
        Path(folder) / suggest_output_name(src, tr("task." + result.task, name_lang), ext)
    )
    filt = {".xlsx": "Excel (*.xlsx)", ".csv": "CSV (*.csv)", ".pdf": "PDF (*.pdf)"}[ext]
    path = dialogs.save_file(parent, tr("export.save_as"), str(suggested), filt)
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
    prog.setMinimumDuration(400)

    def job(progress):
        return export_result(result, path, lang, tables, csv_table, numbers, protected, progress)

    w = Worker(job)
    prog.canceled.connect(w.cancel)
    w.signals.progress.connect(lambda f, _s: prog.setValue(int(f * 100)))

    def done(target) -> None:
        prog.close()
        review = build_review(result)
        key = (
            "export.done_short" if review.export_status == "export.clean" else "export.done_unresolved_short"
        )
        folder_ = str(Path(target).parent)
        toast(
            parent,
            tr(key, file=isolate(Path(target).name), errors=review.errors, reviews=review.reviews),
            "success" if review.export_status == "export.clean" else "review",
            tr("export.open_folder"),
            lambda: _open_folder(folder_),
        )
        if on_done:
            on_done(str(target))

    def failed(exc) -> None:
        prog.close()
        show_error(parent, exc)

    def cancelled() -> None:
        prog.close()
        toast(parent, tr("export.cancelled"), "info")

    w.signals.done.connect(done)
    w.signals.failed.connect(failed)
    w.signals.cancelled.connect(cancelled)
    start(w)
