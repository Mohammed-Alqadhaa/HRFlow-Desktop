"""Deliverables stage: the reconciliation checklist, the package action and the package history."""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from hrflow.i18n import language, tr
from hrflow.operations import cases as C
from hrflow.operations.model import Action, CaseState
from hrflow.reconcile.package import generate_package, stale_packages
from hrflow.reconcile.service import EXCEPTION, FAIL, HARD_CHECKS, OPEN, PASS, PENDING, ReconReport
from hrflow.ui import motion
from hrflow.ui.components import Badge, Card, Expander, button, icon_label, label, toast
from hrflow.ui.ops_closing import _open_folder
from hrflow.ui.ops_common import clear_layout, error_text
from hrflow.ui.recon_common import ReconController
from hrflow.ui.widgets import compact_combo

ICON = {
    PASS: ("success", "success"),
    FAIL: ("error", "error"),
    OPEN: ("review", "review"),
    EXCEPTION: ("review", "review"),
    PENDING: ("info", "text3"),
}
TONE = {PASS: "success", FAIL: "error", OPEN: "review", EXCEPTION: "review"}
TARGET = {
    "sources_present": "sources",
    "import_integrity": "sources",
    "mappings_confirmed": "sources",
    "matching_current": "matching",
    "identity_decided": "review",
    "critical_reviewed": "review",
    "corrections_decided": "review",
    "outstanding_recorded": "review",
}
FILES = (
    "findings",
    "proposals",
    "actions",
    "corrected",
    "unresolved",
    "history",
    "summary",
    "manifest",
)


class DeliverablesStage(QScrollArea):
    open_stage = Signal(str)
    show_cases = Signal(list)

    def __init__(self, ctl: ReconController) -> None:
        super().__init__()
        self.ctl = ctl
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        host = QWidget()
        host.setObjectName("Transparent")
        self.setWidget(host)
        cols = QHBoxLayout(host)
        cols.setContentsMargins(0, 0, 6, 0)
        cols.setSpacing(14)
        lay = QVBoxLayout()
        lay.setSpacing(12)
        side = QVBoxLayout()
        side.setSpacing(12)
        cols.addLayout(lay, 3)
        cols.addLayout(side, 2)

        self.head = Card(padding=16, spacing=6)
        hrow = QHBoxLayout()
        col = QVBoxLayout()
        self.status_title = label("", "title")
        self.status_sub = label("", "caption", wrap=True)
        col.addWidget(self.status_title)
        col.addWidget(self.status_sub)
        hrow.addLayout(col, 1)
        self.prepare_btn = button(tr("recon.del.prepare"), "primary", "export", on_click=self.prepare)
        self.prepare_btn.setEnabled(False)
        hrow.addWidget(self.prepare_btn)
        self.head.lay.addLayout(hrow)
        self.head.lay.addWidget(label(tr("recon.del.nature"), "caption", wrap=True))
        prow = QHBoxLayout()
        prow.addWidget(label(tr("recon.del.destination"), "caption"))
        self.profile = compact_combo()
        self.profile.setToolTip(tr("recon.del.destination_tip"))
        self.profile.currentIndexChanged.connect(self._profile_changed)
        prow.addWidget(self.profile)
        prow.addStretch(1)
        self.head.lay.addLayout(prow)
        lay.addWidget(self.head)

        self.list_card = Card(padding=14, spacing=6)
        self.list_card.lay.addWidget(label(tr("recon.del.checklist"), "subtitle"))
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
        erow.addWidget(button(tr("ops.cl.record_exceptions"), "ghost", on_click=self.record_exceptions))
        self.exc_card.lay.addLayout(erow)
        self.exc_card.hide()
        lay.addWidget(self.exc_card)

        self.what = Card(padding=14, spacing=4)
        self.what.lay.addWidget(label(tr("recon.del.contents"), "subtitle"))
        for k in FILES:
            self.what.lay.addWidget(label("•  " + tr(f"recon.del.file.{k}"), "caption", wrap=True))
        side.addWidget(self.what)
        side.addStretch(1)

        self.pkg_card = Card(padding=14, spacing=6)
        self.pkg_card.lay.addWidget(label(tr("ops.cl.packages"), "subtitle"))
        self.pkgs = QVBoxLayout()
        self.pkgs.setSpacing(6)
        self.pkg_card.lay.addLayout(self.pkgs)
        lay.addWidget(self.pkg_card)
        lay.addStretch(1)
        self.report: ReconReport | None = None
        self._nonc: list[str] = []
        self._loading = False

    # ------------------------------------------------------------------ checklist
    def refresh(self) -> None:
        op = self.ctl.op
        if op is None:
            return
        self._fill_profiles()
        self.report = self.ctl.recon.evaluate(op, self.ctl.datasets or None)
        self.ctl.recon.refresh_state(op.id, self.ctl.datasets or None)
        self.show_report()

    def _fill_profiles(self) -> None:
        op = self.ctl.op
        self._loading = True
        self.profile.clear()
        self.profile.addItem(tr("recon.del.no_destination"), None)
        for row in self.ctl.store.profile_rows():
            self.profile.addItem(
                tr("ops.br.profile_item", name=row["name"], version=row["version"]), row["id"]
            )
        if op is not None and op.profile_id:
            self.profile.setCurrentIndex(max(self.profile.findData(op.profile_id), 0))
        self._loading = False

    def _profile_changed(self) -> None:
        op = self.ctl.op
        if self._loading or op is None:
            return
        self.ctl.store.set_profile(op.id, self.profile.currentData(), self.ctl.reviewer())
        self.ctl.notify()
        self.show_packages()

    def show_report(self) -> None:
        rep = self.report
        clear_layout(self.rows)
        op = self.ctl.op
        if rep is None or op is None:
            return
        shown = list(rep.checks)
        if rep.hard_ok:
            # what is in order takes one line; only what still needs someone is spelled out
            shown = [c for c in rep.checks if c.id not in HARD_CHECKS]
            ok = QHBoxLayout()
            ok.setSpacing(10)
            ok.addWidget(icon_label("success", "success", 18))
            okc = QVBoxLayout()
            okc.setSpacing(0)
            okc.addWidget(label(tr("recon.del.in_order"), "body"))
            okc.addWidget(
                label(tr("recon.del.in_order_sub", n=len(self.ctl.store.active_files(op.id))), "caption")
            )
            ok.addLayout(okc, 1)
            okw = QWidget()
            okw.setLayout(ok)
            okw.setProperty("check_id", "in_order")
            self.rows.addWidget(okw)
        for chk in shown:
            row = QHBoxLayout()
            row.setSpacing(10)
            icon, tone = ICON[chk.status]
            row.addWidget(icon_label(icon, tone, 18))
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(tr(f"recon.chk.{chk.id}"), "body"))
            col.addWidget(label(self._detail(chk), "caption", wrap=True))
            row.addLayout(col, 1)
            row.addWidget(Badge(tr(f"recon.status.{chk.status}"), TONE.get(chk.status, "info")))
            if chk.status in (FAIL, OPEN, PENDING):
                if chk.blockers and TARGET[chk.id] == "review":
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
            self.rows.addWidget(w)
        if not rep.hard_ok:
            n = sum(1 for c in rep.checks if c.status in (FAIL, PENDING) and TARGET[c.id] != "review")
            self.status_title.setText(tr("recon.del.blocked", n=n))
            self.status_sub.setText(tr("recon.del.blocked_sub"))
            self.prepare_btn.setText(tr("recon.del.prepare"))
        elif rep.complete:
            self.status_title.setText(tr("recon.del.ready"))
            self.status_sub.setText(tr("recon.del.ready_sub"))
            self.prepare_btn.setText(tr("recon.del.prepare"))
        else:
            self.status_title.setText(tr("recon.del.interim", n=len(rep.open_items)))
            self.status_sub.setText(tr("recon.del.interim_sub"))
            self.prepare_btn.setText(tr("recon.del.prepare_interim"))
        self.prepare_btn.setEnabled(rep.hard_ok)
        nonc = [
            c
            for c in self.ctl.recon.cases_for(op)
            if not c.critical and c.outstanding and c.state != CaseState.PROPOSED and not c.exception_reason
        ]
        self._nonc = [c.id for c in nonc]
        self.exc_card.setVisible(bool(nonc))
        self.exc_text.setText(tr("recon.del.exceptions_text", n=len(nonc)))
        self.show_packages()
        items = [self.rows.itemAt(i) for i in range(self.rows.count())]
        rows = [it.widget() for it in items if it is not None]
        motion.stagger_in([w for w in rows if w is not None], 25)

    def _detail(self, chk: Any) -> str:
        p = chk.params
        if chk.id == "sources_present":
            return tr("recon.del.d.sources", n=p.get("count", 0))
        if chk.id == "import_integrity":
            if chk.blockers:
                return tr(
                    "ops.cl.d.integrity_bad", files=", ".join(self.ctl.role_label(r) for r in chk.blockers)
                )
            return tr("ops.cl.d.integrity_ok")
        if chk.id == "mappings_confirmed":
            if chk.status == PENDING:
                return tr("recon.del.d.after_load")
            if chk.blockers:
                return tr(
                    "recon.del.d.unconfirmed", sources=", ".join(self.ctl.role_label(r) for r in chk.blockers)
                )
            return tr("recon.del.d.confirmed")
        if chk.id == "matching_current":
            return tr(p["reason"]) if p.get("reason") else tr("recon.del.d.matched", n=p.get("findings", 0))
        return tr(f"recon.del.d.{chk.id}", n=p.get("count", 0))

    def record_exceptions(self) -> None:
        if not self._nonc:
            return
        try:
            changed, refused = C.batch_decide(
                self.ctl.store, self._nonc, Action.EXCEPTION, self.exc_reason.text(), self.ctl.reviewer()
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
        self.refresh()

    # ------------------------------------------------------------------ package
    def prepare(self) -> None:
        op = self.ctl.op
        if op is None or self.report is None or not self.report.hard_ok:
            return
        lang = language()
        result = self.ctl.result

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
            self.refresh()

        def failed(exc: BaseException) -> None:
            toast(self, error_text(exc), "error")
            self.refresh()

        self.prepare_btn.setEnabled(False)
        self.status_title.setText(tr("ops.cl.writing"))
        if not self.ctl.run(
            lambda _p: generate_package(
                self.ctl.recon, op, self.ctl.datasets, lang, self.ctl.reviewer(), result=result
            ),
            done,
            on_failed=failed,
        ):
            toast(self, tr("ops.busy"), "review")
            self.refresh()

    def show_packages(self) -> None:
        op = self.ctl.op
        clear_layout(self.pkgs)
        if op is None:
            return
        pkgs = self.ctl.store.packages(op.id)
        stale = {p.id for p in stale_packages(self.ctl.recon, op)}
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
            final = bool(p.verification.get("complete"))
            row.addWidget(
                Badge(
                    tr("recon.del.final" if final else "recon.del.interim_badge"),
                    "accent" if final else "info",
                )
            )
            if p.id in stale:
                row.addWidget(Badge(tr("ops.cl.pkg_stale"), "review"))
            row.addStretch(1)
            exists = Path(p.folder).is_dir()
            ob = button(tr("ops.cl.open_folder"), "link", on_click=partial(_open_folder, p.folder))
            ob.setEnabled(exists)
            row.addWidget(ob)
            box.addLayout(row)
            files = [a["file_name"] for a in self.ctl.store.artifacts(p.id)]
            box.addWidget(label(" · ".join(files), "caption", wrap=True))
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
            box.addWidget(
                Expander(tr("ops.cl.verification", ok=sum(1 for s in steps if s[1]), n=len(steps)), detail)
            )
            if not exists:
                box.addWidget(
                    label(tr("ops.cl.pkg_missing", folder=p.folder), "caption", tone="review", wrap=True)
                )
            w = QWidget()
            w.setLayout(box)
            w.setProperty("package_version", p.version)
            self.pkgs.addWidget(w)
