"""Closing stage: the checklist with real statuses and blockers, the package action and package history."""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from hrflow.i18n import language, tr
from hrflow.operations import cases as C
from hrflow.operations.closing import (
    EXCEPTION,
    FAIL,
    NA,
    PASS,
    PENDING,
    ClosingReport,
    evaluate,
    generate_package,
    stale_packages,
)
from hrflow.operations.model import Action, CaseState
from hrflow.ui import motion
from hrflow.ui.components import Badge, Card, Expander, button, icon_label, label, toast
from hrflow.ui.ops_common import OpsController, clear_layout, error_text

ICON = {
    PASS: ("success", "success"),
    FAIL: ("error", "error"),
    EXCEPTION: ("review", "review"),
    PENDING: ("info", "text3"),
    NA: ("info", "text3"),
}
# where each check's blockers are fixed
TARGET = {
    "files_present": "files",
    "import_integrity": "files",
    "mappings_verified": "files",
    "processing_current": "checks",
    "critical_reviewed": "resolve",
    "corrections_decided": "resolve",
    "outstanding_recorded": "resolve",
    "record_reconciliation": "resolve",
    "output_recheck": "resolve",
    "output_schema": "output",
}


class ClosingStage(QScrollArea):
    open_stage = Signal(str)
    show_cases = Signal(list)

    def __init__(self, ctl: OpsController) -> None:
        super().__init__()
        self.ctl = ctl
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        host = QWidget()
        host.setObjectName("Transparent")
        self.setWidget(host)
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(12)

        self.head = Card(padding=16, spacing=6)
        hrow = QHBoxLayout()
        col = QVBoxLayout()
        self.status_title = label(tr("ops.cl.evaluating"), "title")
        self.status_sub = label("", "caption", wrap=True)
        col.addWidget(self.status_title)
        col.addWidget(self.status_sub)
        hrow.addLayout(col, 1)
        self.eval_btn = button(tr("ops.cl.evaluate"), "ghost", "refresh", on_click=self.evaluate)
        hrow.addWidget(self.eval_btn)
        self.prepare_btn = button(tr("ops.cl.prepare"), "primary", "export", on_click=self.prepare)
        self.prepare_btn.setEnabled(False)
        hrow.addWidget(self.prepare_btn)
        self.head.lay.addLayout(hrow)
        self.head.lay.addWidget(label(tr("ops.cl.nature"), "caption", wrap=True))
        lay.addWidget(self.head)

        self.list_card = Card(padding=14, spacing=6)
        self.list_card.lay.addWidget(label(tr("ops.cl.checklist"), "subtitle"))
        self.rows = QVBoxLayout()
        self.rows.setSpacing(4)
        self.list_card.lay.addLayout(self.rows)
        lay.addWidget(self.list_card)

        self.exc_card = Card(padding=14, spacing=6)
        self.exc_card.lay.addWidget(label(tr("ops.cl.exceptions"), "subtitle"))
        self.exc_text = label("", "caption", wrap=True)
        self.exc_card.lay.addWidget(self.exc_text)
        erow = QHBoxLayout()
        self.exc_reason = QLineEdit()
        self.exc_reason.setPlaceholderText(tr("ops.cl.exception_reason"))
        erow.addWidget(self.exc_reason, 1)
        self.exc_btn = button(tr("ops.cl.record_exceptions"), "ghost", on_click=self.record_exceptions)
        erow.addWidget(self.exc_btn)
        self.exc_card.lay.addLayout(erow)
        self.exc_card.hide()
        lay.addWidget(self.exc_card)

        self.pkg_card = Card(padding=14, spacing=6)
        self.pkg_card.lay.addWidget(label(tr("ops.cl.packages"), "subtitle"))
        self.pkgs = QVBoxLayout()
        self.pkgs.setSpacing(6)
        self.pkg_card.lay.addLayout(self.pkgs)
        lay.addWidget(self.pkg_card)
        lay.addStretch(1)
        self.report: ClosingReport | None = None

    # ------------------------------------------------------------------ evaluation
    def evaluate(self) -> None:
        op = self.ctl.op
        if op is None:
            return
        self.status_title.setText(tr("ops.cl.evaluating"))
        self.prepare_btn.setEnabled(False)

        def done(report: ClosingReport) -> None:
            self.report = report
            self.ctl.service.refresh_state(op.id, self.ctl.datasets)
            self.ctl.notify()
            self.show_report()

        def job(_p: Any) -> ClosingReport:
            return evaluate(self.ctl.service, op, self.ctl.datasets or None)

        if not self.ctl.run(job, done):
            toast(self, tr("ops.busy"), "review")

    def show_report(self) -> None:
        rep = self.report
        clear_layout(self.rows)
        if rep is None:
            return
        passed_box = QWidget()
        passed_lay = QVBoxLayout(passed_box)
        passed_lay.setContentsMargins(0, 0, 0, 0)
        passed_lay.setSpacing(4)
        n_passed = sum(1 for c in rep.checks if c.status == PASS)
        # what still needs someone comes first; what is in order folds into one line
        for chk in sorted(rep.checks, key=lambda c: c.status == PASS):
            row = QHBoxLayout()
            row.setSpacing(10)
            icon, tone = ICON[chk.status]
            row.addWidget(icon_label(icon, tone, 18))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(tr(f"ops.chk.{chk.id}"), "body"))
            col.addWidget(label(self._detail(chk), "caption", wrap=True))
            row.addLayout(col, 1)
            badge = Badge(
                tr(f"ops.status.{chk.status}"),
                {PASS: "success", FAIL: "error", EXCEPTION: "review"}.get(chk.status, "info"),
            )
            row.addWidget(badge)
            if chk.status in (FAIL, PENDING) and chk.id in TARGET:
                if chk.blockers and TARGET[chk.id] == "resolve":
                    b = button(
                        tr("ops.cl.show_blockers", n=len(chk.blockers)),
                        "link",
                        on_click=partial(self.show_cases.emit, list(chk.blockers)),
                    )
                else:
                    b = button(
                        tr("ops.cl.go"), "link", on_click=partial(self.open_stage.emit, TARGET[chk.id])
                    )
                b.setProperty("check_id", chk.id)
                row.addWidget(b)
            w = QWidget()
            w.setLayout(row)
            w.setProperty("check_id", chk.id)
            w.setProperty("check_status", chk.status)
            if chk.status == PASS and n_passed < len(rep.checks):
                passed_lay.addWidget(w)
            else:
                self.rows.addWidget(w)
        if passed_lay.count():
            self.passed = Expander(tr("ops.cl.passed", n=n_passed), passed_box, expanded=False)
            self.passed.setProperty("check_id", "passed")
            self.rows.addWidget(self.passed)
        ready = rep.ready
        n = len(rep.blockers)
        self.status_title.setText(tr("ops.cl.ready") if ready else tr("ops.cl.blocked", n=n))
        self.status_sub.setText(tr("ops.cl.ready_sub") if ready else tr("ops.cl.blocked_sub"))
        self.status_sub.setVisible(False)  # the list below says it; kept for screen readers
        self.status_title.setAccessibleDescription(self.status_sub.text())
        self.prepare_btn.setEnabled(ready)
        # non-critical outstanding cases without a recorded reason
        op = self.ctl.op
        nonc = (
            [
                c
                for c in self.ctl.service.cases_for(op)
                if not c.critical
                and c.outstanding
                and c.state != CaseState.PROPOSED
                and not c.exception_reason
            ]
            if op
            else []
        )
        self.exc_card.setVisible(bool(nonc))
        self.exc_text.setText(tr("ops.cl.exceptions_text", n=len(nonc)))
        self._nonc = [c.id for c in nonc]
        self.show_packages()
        rows: list[QWidget] = []
        for i in range(self.rows.count()):
            item = self.rows.itemAt(i)
            row_w = item.widget() if item is not None else None
            if row_w is not None:
                rows.append(row_w)
        motion.stagger_in(rows, 25)

    def _detail(self, chk: Any) -> str:
        p = chk.params
        if chk.id == "files_present":
            return tr(
                "ops.cl.d.files",
                n=p.get("count", 0),
                missing=", ".join(self.ctl.role_label(r) for r in chk.blockers) or "—",
            )
        if chk.id == "import_integrity":
            return (
                tr("ops.cl.d.integrity_bad", files=", ".join(self.ctl.role_label(r) for r in chk.blockers))
                if chk.blockers
                else tr("ops.cl.d.integrity_ok")
            )
        if chk.id == "mappings_verified":
            return tr(p["reason"]) if p.get("reason") else tr("ops.cl.d.mapping_ok")
        if chk.id == "processing_current":
            return tr(p["reason"]) if p.get("reason") else tr("ops.cl.d.processed", n=p.get("findings", 0))
        if chk.id == "output_recheck":
            return tr("ops.cl.d.output_recheck", n=p.get("count", 0), m=p.get("ineffective", 0))
        if chk.id in ("critical_reviewed", "corrections_decided", "outstanding_recorded"):
            return tr(f"ops.cl.d.{chk.id}", n=p.get("count", 0))
        if chk.id == "record_reconciliation":
            if "source" in p:
                return tr(
                    "ops.cl.d.records", source=p["source"], output=p["output"], excluded=p.get("excluded", 0)
                )
            return tr("ops.cl.d.after_load")
        if chk.id == "output_schema":
            if "profile" in p:
                name = tr("ops.br.source_layout") if p["profile"] == "source-layout" else p["profile"]
                if chk.status == PASS:
                    return tr("ops.cl.d.schema_ok", profile=name, rows=p.get("rows", 0))
                return tr(
                    "ops.cl.d.schema_bad",
                    profile=name,
                    blocks=p.get("blocks", 0),
                    confirm=p.get("confirm", 0),
                )
            return tr("ops.cl.d.after_load")
        return ""

    def record_exceptions(self) -> None:
        ids = getattr(self, "_nonc", [])
        if not ids:
            return
        try:
            changed, refused = C.batch_decide(
                self.ctl.store, ids, Action.EXCEPTION, self.exc_reason.text(), self.ctl.reviewer()
            )
        except C.DecisionError as exc:
            toast(self, exc.user_message(), "error")
            return
        self.exc_reason.clear()
        toast(
            self,
            tr("ops.res.batch_done", n=changed, refused=len(refused)),
            "success" if not refused else "review",
        )
        self.ctl.notify()
        self.evaluate()

    # ------------------------------------------------------------------ package
    def prepare(self) -> None:
        op = self.ctl.op
        if op is None or self.report is None or not self.report.ready:
            return
        lang = language()

        def done(pkg: Any) -> None:
            self.ctl.notify()
            if pkg.status == "valid":
                toast(
                    self,
                    tr("ops.cl.prepared", folder=Path(pkg.folder).name),
                    "success",
                    tr("ops.cl.open_folder"),
                    partial(_open_folder, pkg.folder),
                )
            else:
                toast(self, tr("ops.cl.invalid", folder=Path(pkg.folder).name), "error")
            self.evaluate()

        def failed(exc: BaseException) -> None:
            toast(self, error_text(exc), "error")
            self.evaluate()

        self.prepare_btn.setEnabled(False)
        self.status_title.setText(tr("ops.cl.writing"))
        self.ctl.run(
            lambda _p: generate_package(
                self.ctl.service, op, self.ctl.datasets, lang, self.ctl.reviewer(), report=self.report
            ),
            done,
            on_failed=failed,
        )

    def show_packages(self) -> None:
        op = self.ctl.op
        clear_layout(self.pkgs)
        if op is None:
            return
        pkgs = self.ctl.store.packages(op.id)
        stale = {p.id for p in stale_packages(self.ctl.service, op)}
        if not pkgs:
            self.pkgs.addWidget(label(tr("ops.cl.no_packages"), "caption"))
            return
        for p in pkgs:
            box = QVBoxLayout()
            box.setSpacing(4)
            row = QHBoxLayout()
            row.addWidget(
                label(tr("ops.cl.pkg_line", v=p.version, when=p.created_at.replace("T", " ")), "body")
            )
            row.addWidget(Badge(tr(f"ops.cl.pkg_{p.status}"), "success" if p.status == "valid" else "error"))
            if p.id in stale:
                row.addWidget(Badge(tr("ops.cl.pkg_stale"), "review"))
            row.addStretch(1)
            exists = Path(p.folder).is_dir()
            ob = button(
                tr("ops.cl.open_folder"),
                "link",
                on_click=partial(_open_folder, p.folder),
            )
            ob.setEnabled(exists)
            row.addWidget(ob)
            box.addLayout(row)
            steps = p.verification.get("steps", [])
            detail = QWidget()
            dl = QVBoxLayout(detail)
            dl.setContentsMargins(8, 0, 0, 0)
            for key, ok, info in steps:
                dl.addWidget(
                    label(
                        f"{'✓' if ok else '✕'}  {tr(key)} {info}".strip(),
                        "caption",
                        tone=None if ok else "error",
                    )
                )
            exp = Expander(tr("ops.cl.verification", ok=sum(1 for s in steps if s[1]), n=len(steps)), detail)
            box.addWidget(exp)
            if not exists:
                box.addWidget(
                    label(tr("ops.cl.pkg_missing", folder=p.folder), "caption", tone="review", wrap=True)
                )
            w = QWidget()
            w.setLayout(box)
            self.pkgs.addWidget(w)


def _open_folder(folder: str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
