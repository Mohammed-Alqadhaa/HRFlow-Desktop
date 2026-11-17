"""Screenshots of Data Reconciliation and the Operations Inbox from the real application window.

Builds HRFlow's own ``MainWindow`` off-screen and works through the synthetic Najd Meridian company
(1,000 employees, five files) with the page's own controls: the create form, the source cards (only the
native Open dialog is answered), the column check and confirmation boxes, the Run button, the buttons of
the review panel and the Prepare button. Routine conclusions for the remaining cases are recorded with
the same ``decide()`` call those buttons use (stated in the facts file). Nothing is mocked.

Run:  python qa/reconcile/gui_reconcile.py en|ar [light]
Screenshots -> docs/operations/evidence/recon_*.png, facts -> docs/operations/results/recon_gui_<lang>.json
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "qa" / "horizon"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))

import gui_campaign as G  # noqa: E402  (temporary HRFLOW_HOME, language from argv, helpers)
from PySide6.QtCore import QDate  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton  # noqa: E402

from hrflow.operations.model import Action, CaseState  # noqa: E402

LANG = G.LANG
THEME = "light" if "light" in sys.argv[2:] else "dark"
SIZE = os.environ.get("HRFLOW_QA_SIZE", "")  # e.g. 1280x720: a small laptop, or 1080p at 150% scaling
EVID = Path(os.environ.get("HRFLOW_QA_EVID") or ROOT / "docs" / "operations" / "evidence")
DATA = ROOT / "qa" / "reconcile" / "data"
TRUTH = json.loads((ROOT / "qa" / "reconcile" / "expected" / "ground_truth.json").read_text("utf-8"))
PLAN, EXTRA, FILES = TRUTH["plan"], TRUTH["extra"], TRUTH["files"]
WS = Path(tempfile.mkdtemp(prefix="hrflow-recon-gui-ws-"))
FACTS: dict = {
    "lang": LANG,
    "theme": THEME,
    "steps": [],
    "note": "Routine conclusions of the remaining cases were recorded with the same decide() call the "
    "review buttons use.",
}
AR = LANG == "ar"
SOURCES = {
    "s1": ("ملف الموظفين الأساسي" if AR else "HR master", "hr_master", "full", "2026-10-31"),
    "s2": ("مسير الرواتب" if AR else "Payroll workbook", "payroll", "full", "2026-10-31"),
    "s3": ("تصدير التأمينات" if AR else "Insurance export", "social_insurance", "full", "2026-10-20"),
    "s4": ("قائمة العقود" if AR else "Contracts list", "labor_platform", "full", "2026-10-31"),
    "s5": ("قائمة الإقامات" if AR else "Residency list", "residency", "partial", "2026-10-31"),
}


def shot(widget, name: str) -> None:
    EVID.mkdir(parents=True, exist_ok=True)
    G.hide_toasts(widget)
    G.settle(40)
    suffix = ("_light" if THEME == "light" else "") + (f"_{SIZE}" if SIZE else "")
    fname = (f"arabic_recon_{name}" if AR else f"recon_{name}") + suffix + ".png"
    widget.grab().save(str(EVID / fname))
    print("  shot", fname)


def step(name: str, **facts) -> None:
    FACTS["steps"].append({"step": name, **facts})
    print("-", name, {k: v for k, v in facts.items() if not isinstance(v, (list, dict))})


def idle(page) -> None:
    G.wait(lambda: not page.busy(), 180000)


def press(widget, action: str) -> None:
    QApplication.processEvents()
    b = next(
        b for b in widget.findChildren(QPushButton) if b.property("ops_action") == action and b.isVisible()
    )
    b.click()
    G.settle(10)


def select(page, case_id: str) -> None:
    QApplication.processEvents()
    res = page.review
    res.set_mode("list")
    res._unpin_and_apply()
    res.filters.setCurrentRow(res.filters.count() - 1)
    res.search.setText(case_id)
    G.settle(10)


def case(ctl, code: str, key: str | None = None, role: str | None = None, column: str | None = None):
    return next(
        c
        for c in ctl.recon.cases_for(ctl.op)
        if c.code == code
        and (key is None or c.employee_key == key)
        and (role is None or c.role == role)
        and (column is None or c.column == column)
    )


def reconcile(w) -> None:
    page = w.reconcile
    w.navigate("reconcile")
    G.settle()
    shot(w, "list_empty")
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(WS))
    form.name.setText("أكتوبر 2026 — مطابقة سجلات الموظفين" if AR else "October 2026 — Employee Records Reconciliation")
    G.settle()
    shot(w, "create_form")
    form.create_btn.click()
    ctl = page.ctl
    for role, (name, system, coverage, as_of) in SOURCES.items():
        while not page.sources.cards[role].isVisible():
            page.sources.add_btn.click()
            G.settle(5)
        card = page.sources.cards[role]
        card.name.setText(name)
        card.name.editingFinished.emit()
        card.system.setCurrentIndex(card.system.findData(system))
        QFileDialog.getOpenFileName = staticmethod(lambda *a, p=DATA / FILES[role], **k: (str(p), ""))  # type: ignore[method-assign]
        idle(page)
        page.sources.choose(role)
        idle(page)
        card.coverage.setCurrentIndex(card.coverage.findData(coverage))
        card.as_of.set_value(as_of)
        card.map_exp.set_expanded(role == "s3")
        G.settle(5)
    specs = ctl.specs()
    step(
        "sources imported",
        sources=len(specs),
        suggested={r: {"ids": s.ids, "fields": s.fields, "amounts": s.amounts} for r, s in specs.items()},
    )
    page.sources.ensureWidgetVisible(page.sources.cards["s3"])
    G.settle()
    shot(w, "sources_columns")
    # a deliberate mistake: net pay chosen as basic salary -> the column check says so
    s2 = page.sources.cards["s2"]
    s2.map_exp.set_expanded(True)
    page.sources.cards["s3"].map_exp.set_expanded(False)
    basic, net = s2.amount_map.widgets["basic"], s2.amount_map.widgets["net"]
    basic.setCurrentIndex(basic.findData("Net Pay"))
    net.setCurrentIndex(0)
    G.settle()
    page.sources.ensureWidgetVisible(s2)
    G.settle()
    shot(w, "sources_wrong_column_warning")
    basic.setCurrentIndex(basic.findData("Basic"))
    net.setCurrentIndex(net.findData("Net Pay"))
    s2.map_exp.set_expanded(False)
    for role in SOURCES:
        page.sources.cards[role].confirm.setChecked(True)
    G.settle()
    page.sources.verticalScrollBar().setValue(0)
    G.settle()
    shot(w, "sources_confirmed")
    step("columns confirmed", unconfirmed=ctl.recon.unconfirmed(ctl.op, ctl.datasets))

    page.sources.next_btn.click()
    G.settle()
    shot(w, "matching_before_run")
    page.matching.run_btn.click()
    idle(page)
    G.settle()
    shot(w, "matching_result")
    page.matching.mode.set_current("gaps", emit=True)
    page.matching.verticalScrollBar().setValue(page.matching.verticalScrollBar().maximum())
    G.settle()
    shot(w, "matching_matrix_gaps")
    cases = ctl.recon.cases_for(ctl.op)
    step("matching", cases=len(cases), expected=len(TRUTH["first_export"]["expected"]), stats=dict(ctl.result.stats))

    page.show_stage("review")
    G.settle()
    shot(w, "review_focus_queue")
    pay = case(ctl, "RECON_AMOUNT_MISMATCH", PLAN["C2a"][0], column="amount:basic")
    page.review.show_only([pay.id])
    fd = page.review.details
    G.settle()
    shot(w, "review_focus_start")  # as it opens: nothing chosen, Save off, Details closed
    fd.details_box.set_expanded(True)
    G.settle(400)
    fd.verticalScrollBar().setValue(fd.verticalScrollBar().maximum())
    G.settle()
    shot(w, "review_focus_details")
    fd.details_box.set_expanded(False)
    fd.verticalScrollBar().setValue(0)
    fd.cards["right:s2"].radio.setChecked(True)
    fd.reason.setText("الزيادة سارية من 1 أكتوبر (خطاب موقع)" if AR else "Raise effective 1 October (signed letter)")
    G.settle()
    shot(w, "review_focus_pay")
    for code, key, role, name in (
        ("RECON_NOT_IN_SOURCE", PLAN["D1"][0], "s2", "review_focus_missing"),
        ("RECON_IDENTITY_CONFLICT", PLAN["D5a"][1], None, "review_focus_identity"),
        ("RECON_STATUS_CONFLICT", PLAN["B3"][0], None, "review_focus_status_three_files"),
        ("RECON_DUPLICATE_ID", PLAN["D2a"][1], "s2", "review_focus_duplicate"),
    ):
        page.review.show_only([case(ctl, code, key, role).id])
        G.settle()
        shot(w, name)
    page.review.set_mode("list")
    G.settle()
    shot(w, "review_list")
    select(page, pay.id)
    d = page.review.details
    d.target.setCurrentIndex(d.target.findData("s1"))
    d.value.setText(pay.params["values"]["s2"])
    d.reason.setText("الزيادة سارية من 1 أكتوبر (خطاب موقع)" if AR else "Raise effective 1 October (signed letter)")
    G.settle()
    shot(w, "review_pay_difference")
    press(d, "propose_correction")
    select(page, pay.id)
    press(page.review.details, "accept_for_output")
    select(page, pay.id)
    shot(w, "review_pay_accepted_history")
    status = case(ctl, "RECON_STATUS_CONFLICT", PLAN["B1"][0])
    select(page, status.id)
    d = page.review.details
    d.target.setCurrentIndex(d.target.findData("s3"))
    d.value.setText("Active")
    d.reason.setText("ما زال على رأس العمل؛ يُعاد تفعيل السجل" if AR else "Still employed; platform record to be reactivated")
    d.assignee.setText("فريق التأمينات" if AR else "GOSI officer")
    d.due.set_value("2026-11-20")
    G.settle()
    shot(w, "review_status_external_action")
    press(d, "assign")
    press(d, "propose_correction")
    select(page, status.id)
    press(page.review.details, "accept_for_output")
    zero = case(ctl, "RECON_NOT_IN_SOURCE", PLAN["D1"][0], "s2")
    select(page, zero.id)
    shot(w, "review_missing_with_hint")
    ident = case(ctl, "RECON_IDENTITY_CONFLICT", PLAN["D5a"][0])
    select(page, ident.id)
    d = page.review.details
    for b in d.choice.buttons():
        if b.property("choice") == "link":
            b.setChecked(True)
    d.reason.setText("جُدّد رقم الهوية في سبتمبر" if AR else "ID number renewed in September (copy on file)")
    G.settle()
    shot(w, "review_identity_question")
    press(d, "propose_correction")
    select(page, ident.id)
    press(page.review.details, "accept_for_output")
    dup = case(ctl, "RECON_DUPLICATE_ID", PLAN["D2a"][0], "s2")
    select(page, dup.id)
    shot(w, "review_duplicate")
    text = case(ctl, "RECON_TEXT_MISMATCH", PLAN["F1"][0], column="department")
    select(page, text.id)
    shot(w, "review_wording_equivalence")
    press(page.review.details, "equivalent")
    step("review decisions through the panel", accepted=3, equivalence="Human Resources = HR")

    # the identity decision and the equivalence need a new run
    page.show_stage("matching")
    G.settle()
    shot(w, "matching_stale")
    page.matching.run_btn.click()
    idle(page)
    closed = sum(1 for c in ctl.recon.cases_for(ctl.op) if c.state == CaseState.CLOSED)
    step("second run", closed_by_equivalence=closed, linked=sum(1 for e in ctl.result.entities if e.state == "linked"))

    page.show_stage("deliverables")
    G.settle()
    shot(w, "deliverables_interim")
    page.deliverables.prepare_btn.click()
    idle(page)
    idle(page)
    G.settle()
    page.deliverables.verticalScrollBar().setValue(page.deliverables.verticalScrollBar().maximum())
    G.settle()
    shot(w, "deliverables_interim_package")
    pk = ctl.store.packages(ctl.op.id)[0]
    step("interim package", status=pk.status, files=sorted(p.name for p in Path(pk.folder).iterdir()))
    rep = page.deliverables.report
    page._show_cases(list(rep.check("critical_reviewed").blockers))
    G.wait(lambda: page.review.pin_bar.isVisible() and page.review.model.rowCount() > 1)
    G.settle()
    shot(w, "review_pinned_from_checklist")
    page.review._unpin_and_apply()

    # the inbox: the same cases, across operations
    w.navigate("home")
    G.settle()
    shot(w, "home_continue")
    w.sidebar.set_tools_open(True)
    G.settle()
    shot(w, "home_all_tools_open")
    w.sidebar.set_tools_open(False)
    w.navigate("inbox")
    G.settle()
    shot(w, "inbox")
    w.inbox.search.setText("GOSI" if not AR else "التأمينات")
    w.inbox.reload()
    G.settle()
    shot(w, "inbox_search_follow_up")
    w.inbox.search.setText("")
    w.inbox._timer.stop()
    w.inbox.critical.setChecked(True)
    w.inbox.table.selectAll()
    w.inbox.batch_reason.setText("روجعت في الاجتماع الأسبوعي" if AR else "Reviewed in the weekly meeting")
    G.settle()
    shot(w, "inbox_batch")
    w.inbox.table.clearSelection()
    w.inbox.batch_reason.clear()
    w.inbox.critical.setChecked(False)

    # routine conclusions for the rest (same decide() as the buttons), then the final package
    w.navigate("reconcile")
    for c in ctl.recon.cases_for(ctl.op):
        if c.state == CaseState.CLOSED or c.resolved:
            continue
        if c.state == CaseState.PROPOSED:
            ctl.recon.decide(c.id, Action.ACCEPT, c.version, "", "QA")
        else:
            ctl.recon.decide(c.id, Action.CONFIRM, c.version, "reviewed with the branch HR officer", "QA", resolution="no_change")
    if not ctl.recon.run_is_current(ctl.op):
        page.show_stage("matching")
        page.matching.run_btn.click()
        idle(page)
    page.show_stage("deliverables")
    G.settle()
    shot(w, "deliverables_ready")
    page.deliverables.prepare_btn.click()
    idle(page)
    idle(page)
    G.settle()
    page.deliverables.verticalScrollBar().setValue(page.deliverables.verticalScrollBar().maximum())
    G.settle()
    shot(w, "deliverables_final_package")
    pk = ctl.store.packages(ctl.op.id)[0]
    step("final package", status=pk.status, complete=pk.verification.get("complete"), steps=pk.verification["steps"])
    page.show_stage("overview")
    G.settle()
    shot(w, "overview")
    page.show_list()
    G.settle()
    shot(w, "list")
    w.navigate("home")
    G.settle()
    shot(w, "home_with_new_navigation")


def main() -> None:
    _app = QApplication.instance() or QApplication(sys.argv[:1])
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)  # type: ignore[method-assign]
    w = G.window(theme=THEME, size=tuple(int(x) for x in SIZE.split("x")) if SIZE else (1500, 920))
    w.settings.reviewer_label = "مراجع الجودة" if AR else "QA Reviewer"
    w.reconcile.w_reviewer.setText(w.settings.reviewer_label)
    reconcile(w)
    res = ROOT / "docs" / "operations" / "results"
    res.mkdir(parents=True, exist_ok=True)
    (res / f"recon_gui_{LANG}{'_light' if THEME == 'light' else ''}.json").write_text(
        json.dumps(FACTS, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    w.close()


if __name__ == "__main__":
    main()
