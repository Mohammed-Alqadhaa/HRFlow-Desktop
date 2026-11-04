"""Results view: key figures, findings with filters, before/after changes and output tables."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSplitter,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from hrflow.core.models import Severity, TaskResult
from hrflow.i18n import language, tr, value_text
from hrflow.reports.excel import changes_frame
from hrflow.reports.localize import localize_value, table_title
from hrflow.reports.review import build_review
from hrflow.ui.models import FindingsModel, FrameModel
from hrflow.ui.theme import severity_color

STAT_ORDER = (
    "input_records",
    "output_records",
    "valid_records",
    "invalid_records",
    "duplicate_candidates",
    "missing_values",
    "proposed_changes",
    "unresolved",
)


def make_table(model) -> QTableView:
    view = QTableView()
    view.setModel(model)
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    view.horizontalHeader().setDefaultSectionSize(140)
    view.verticalHeader().setDefaultSectionSize(24)
    view.verticalHeader().setVisible(False)  # rows carry their source-row number; avoids per-row header work
    view.setWordWrap(False)
    return view


class StatCard(QFrame):
    def __init__(self, label: str, value: str, color: str | None = None) -> None:
        super().__init__()
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        v = QLabel(value)
        v.setStyleSheet(
            f"font-size: 15pt; font-weight: 700; background: transparent;"
            f"{' color: ' + color + ';' if color else ''}"
        )
        lab = QLabel(label)
        lab.setObjectName("Muted")
        lab.setWordWrap(True)
        lay.addWidget(v)
        lay.addWidget(lab)


class ResultsView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.result: TaskResult | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.status = QLabel(tr("results.empty"))
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.cards = QGridLayout()
        lay.addLayout(self.cards)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)

    def _clear_cards(self) -> None:
        while self.cards.count():
            item = self.cards.takeAt(0)
            widget = item.widget() if item else None
            if widget is not None:
                widget.deleteLater()

    def show_result(self, result: TaskResult) -> None:
        self.result = result
        review = build_review(result)
        self._clear_cards()
        status_key = review.export_status.replace("export.", "results.")
        color = {"results.clean": "ok", "results.with_unresolved": "review", "results.incomplete": "error"}
        self.status.setText(tr(status_key, errors=review.errors, reviews=review.reviews))
        self.status.setStyleSheet(
            f"color: {severity_color(color.get(status_key, 'text'))}; font-weight: 600;"
        )
        items: list[tuple[str, str, str | None]] = [
            (tr("stat." + k), f"{result.stats[k]:,}", None) for k in STAT_ORDER if k in result.stats
        ]
        items += [(tr("sev." + s.value), f"{result.count(s):,}", severity_color(s.value)) for s in Severity]
        for i, (label, value, col) in enumerate(items):
            self.cards.addWidget(StatCard(label, value, col), i // 6, i % 6)

        self.tabs.clear()
        self.tabs.addTab(
            self._findings_tab(result), tr("results.findings", count=f"{len(result.findings):,}")
        )
        if result.changes:
            view = make_table(FrameModel(changes_frame(result, language())))
            self.tabs.addTab(view, tr("results.changes", count=f"{len(result.changes):,}"))
        for o in result.outputs:
            model = FrameModel(o.df, localize=not o.user_data)
            self.tabs.addTab(make_table(model), f"{table_title(o.key)} ({o.df.height:,})")
        self.tabs.addTab(self._summary_tab(result), tr("results.details"))

    def _findings_tab(self, result: TaskResult) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        bar = QHBoxLayout()
        model = FindingsModel()
        model.set_findings(result.findings)
        boxes: dict[Severity, QCheckBox] = {}
        search = QLineEdit()
        search.setPlaceholderText(tr("results.search"))

        def refresh() -> None:
            model.set_filter({s for s, b in boxes.items() if b.isChecked()}, search.text())

        for s in Severity:
            cb = QCheckBox(f"{tr('sev.' + s.value)} ({result.count(s):,})")
            cb.setChecked(True)
            cb.setStyleSheet(f"color: {severity_color(s.value)}; background: transparent;")
            cb.toggled.connect(refresh)
            boxes[s] = cb
            bar.addWidget(cb)
        bar.addStretch(1)
        bar.addWidget(search, 1)
        search.textChanged.connect(refresh)
        lay.addLayout(bar)
        split = QSplitter(Qt.Orientation.Vertical)
        view = make_table(model)
        view.setColumnWidth(2, 460)
        split.addWidget(view)
        detail = QPlainTextEdit()
        detail.setReadOnly(True)
        detail.setPlaceholderText(tr("results.select_finding"))
        split.addWidget(detail)
        split.setSizes([400, 110])
        lay.addWidget(split, 1)

        def on_select() -> None:
            idx = view.currentIndex()
            if not idx.isValid():
                return
            f = model.finding(idx.row())
            lines = [f"{tr('sev.' + f.severity.value)} — {tr('code.' + f.code)}", f.message(), ""]
            for label, val in (
                (tr("col.file"), f.source),
                (tr("col.source_row"), f.row),
                (tr("col.column"), f.column),
                (tr("col.record"), f.key),
                (tr("col.value"), f.value),
            ):
                if val not in (None, ""):
                    lines.append(f"{label}: {val}")
            detail.setPlainText("\n".join(lines))

        view.selectionModel().currentRowChanged.connect(lambda *_: on_select())
        return w

    def _summary_tab(self, result: TaskResult) -> QWidget:
        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        lines = [tr("rep.input_files")]
        for i in result.inputs:
            role = f"{tr('role.' + i.role)}: " if i.role else ""
            lines.append(
                f"  • {role}{i.label} — {i.rows:,} {tr('rep.rows')}, {i.columns} {tr('rep.columns')}"
            )
        if result.extra_stats:
            lines += ["", tr("rep.key_figures")]
            lines += [f"  • {localize_value(k) or k}: {v}" for k, v in result.extra_stats]
        lines += ["", tr("rep.rules")]
        lines += [
            f"  • {tr(k)}: {value_text(localize_value(v) if isinstance(v, str) else v)}"
            for k, v in result.rules
        ]
        notes = [*build_review(result).warnings_text, *result.notes]
        if notes:
            lines += ["", tr("rep.notes")]
            review = build_review(result)
            lines += [f"  • {tr(n, errors=review.errors, reviews=review.reviews)}" for n in notes]
        txt.setPlainText("\n".join(lines))
        return txt
