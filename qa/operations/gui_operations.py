"""Screenshots of Monthly Operations from the real application window (synthetic Horizon data).

Builds HRFlow's own ``MainWindow`` off-screen, creates operations with the page's form, imports files
through the file cards (only the native Open dialog is answered), runs the checks, records decisions
with the Resolution Center's buttons, edits a Bridge destination format, evaluates the closing gates
and prepares the package with the Prepare button. The bulk of the routine confirmations is recorded
with the same ``decide()`` call the buttons use (stated in the facts file). Nothing is mocked.

Run:  python qa/operations/gui_operations.py en|ar [light]
Screenshots -> docs/operations/evidence/, facts -> docs/operations/results/gui_<lang>.json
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

from hrflow.operations import cases as C  # noqa: E402
from hrflow.operations.bridge import BridgeProfile, DestColumn  # noqa: E402
from hrflow.operations.model import Action, CaseState  # noqa: E402

LANG = G.LANG
THEME = "light" if "light" in sys.argv[2:] else "dark"
SIZE = os.environ.get("HRFLOW_QA_SIZE", "")  # e.g. 1280x720: a small laptop, or 1080p at 150% scaling
EVID = Path(os.environ.get("HRFLOW_QA_EVID") or ROOT / "docs" / "operations" / "evidence")
DATA = ROOT / "qa" / "horizon" / "data"
FACTS: dict = {
    "lang": LANG,
    "theme": THEME,
    "steps": [],
    "note": "Routine confirmations of the remaining "
    "cases were recorded with the same decide() call the Resolution Center buttons use.",
}
WS = Path(tempfile.mkdtemp(prefix="hrflow-ops-gui-ws-"))


def shot(widget, name: str) -> None:
    EVID.mkdir(parents=True, exist_ok=True)
    G.hide_toasts(widget)
    G.settle(40)
    suffix = ("_light" if THEME == "light" else "") + (f"_{SIZE}" if SIZE else "")
    fname = (f"arabic_{name}" if LANG == "ar" else name) + suffix + ".png"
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
    """Find a case the way a user would: type its ID in the search box."""
    QApplication.processEvents()
    res = page.resolve
    res._unpin_and_apply()
    res.filters.setCurrentRow(
        len(res.filters) - 1 if hasattr(res.filters, "__len__") else res.filters.count() - 1
    )
    res.search.setText(case_id)
    G.settle(10)


def create(page, kind: str, name: str) -> None:
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.kind.set_current(kind, emit=True)
    form.folder.setText(str(WS))
    form.name.setText(name)
    return form


def import_files(page, files: dict[str, Path]) -> None:
    for role, path in files.items():
        QFileDialog.getOpenFileName = staticmethod(lambda *a, p=path, **k: (str(p), ""))  # type: ignore[method-assign]
        idle(page)
        page.files.choose(role)
        idle(page)


def payroll(w) -> None:
    page = w.operations
    w.navigate("operations")
    G.settle()
    shot(w, "ops_list_empty")
    form = create(
        page, "payroll", "October 2026 — Payroll Closing" if LANG == "en" else "أكتوبر 2026 — إقفال الرواتب"
    )
    shot(w, "ops_create_form")
    form.create_btn.click()
    idle(page)
    ctl = page.ctl
    import_files(
        page,
        {
            "current": DATA / "05_payroll_2026-10.xlsx",
            "previous": DATA / "06_payroll_2026-09.xlsx",
            "master": DATA / "01_employees_master.xlsx",
            "overtime": DATA / "07_overtime_approved_2026-10.xlsx",
        },
    )
    m = ctl.store.mapping(ctl.op.id, "current")
    m["required_columns"] = ["Employee Name"]  # company policy (same as the QA ground truth)
    ctl.store.save_mapping(ctl.op.id, "current", m)
    page.files.refresh()
    card = page.files.cards["current"]
    card.map_exp.set_expanded(True)
    G.settle()
    shot(w, "ops_files")
    page.show_stage("checks")
    page.checks.run()
    idle(page)
    shot(w, "ops_checks")
    cases = ctl.service.cases_for(ctl.reload_op())
    step("payroll checks", cases=len(cases), files=len(ctl.datasets))
    by = {(c.code, c.employee_key, c.column): c for c in cases}
    change = by[("PAYROLL_UNEXPECTED_CHANGE", "000575", "Basic Salary")]
    dup = next(c for c in cases if c.code == "PAYROLL_DUPLICATE")
    page.show_stage("resolve")
    select(page, change.id)
    d = page.resolve.details
    d.value.setText("11800.00")
    d.reason.setText(
        "Increase not approved — September value" if LANG == "en" else "الزيادة غير معتمدة — قيمة سبتمبر"
    )
    shot(w, "ops_resolve_propose")
    press(d, "propose_correction")
    select(page, change.id)
    press(d, "accept_for_output")
    select(page, change.id)
    shot(w, "ops_resolve_history")
    select(page, dup.id)
    for b in d.retain_group.buttons():
        if b.property("row") == dup.rows[0]:
            b.setChecked(True)
    d.reason.setText("Same line exported twice" if LANG == "en" else "السطر نفسه صُدّر مرتين")
    shot(w, "ops_resolve_duplicate")
    press(d, "propose_correction")
    select(page, dup.id)
    press(d, "accept_for_output")
    # closing while critical cases are open: blocked, with the blockers listed
    page.show_stage("closing")
    idle(page)
    G.settle()
    shot(w, "ops_closing_blocked")
    rep = page.closing.report
    crit = next(c for c in rep.checks if c.id == "critical_reviewed")
    page._show_cases(list(crit.blockers))  # what "Show 54" does
    G.settle()
    shot(w, "ops_closing_blockers_pinned")
    page.resolve._unpin_and_apply()
    page.show_stage("closing")
    idle(page)
    step("closing before review", ready=rep.ready, blockers=[c.id for c in rep.blockers])
    # routine decisions for the rest (same decide() as the buttons)
    for c in ctl.service.cases_for(ctl.op):
        if c.resolved or c.state == CaseState.PROPOSED:
            continue
        if c.code == "PAYROLL_MISSING_ID":
            c = C.decide(
                ctl.store, c.id, Action.PROPOSE, c.version, "ID from branch office", "QA", value="009999"
            )
            C.decide(ctl.store, c.id, Action.ACCEPT, c.version, "", "QA")
        elif c.code == "PAYROLL_PRECISION":  # a 2-decimal destination would otherwise have to round it
            from decimal import ROUND_HALF_UP, Decimal

            v = str(Decimal(c.original_value).quantize(Decimal("0.01"), ROUND_HALF_UP))
            c = C.decide(ctl.store, c.id, Action.PROPOSE, c.version, "currency has 2 decimals", "QA", value=v)
            C.decide(ctl.store, c.id, Action.ACCEPT, c.version, "", "QA")
        elif c.code in ("PAYROLL_INVALID_AMOUNT",):
            c = C.decide(
                ctl.store, c.id, Action.PROPOSE, c.version, "restored from September", "QA", value="500"
            )
            C.decide(ctl.store, c.id, Action.ACCEPT, c.version, "", "QA")
        elif c.critical:
            C.decide(ctl.store, c.id, Action.CONFIRM, c.version, "checked against the signed register", "QA")
        else:
            C.decide(ctl.store, c.id, Action.EXCEPTION, c.version, "follow up next month", "QA")
    # issues the corrections introduced (gross no longer equal to its components)
    page.show_stage("output")
    page.output.recheck()
    idle(page)
    for c in ctl.service.cases_for(ctl.op):
        if c.task.endswith(".output") and c.outstanding:
            if c.code == "PAYROLL_TOTAL_MISMATCH":
                exp = c.params.get("expected")
                c = C.decide(
                    ctl.store,
                    c.id,
                    Action.PROPOSE,
                    c.version,
                    "gross follows corrected components",
                    "QA",
                    value=exp,
                )
                C.decide(ctl.store, c.id, Action.ACCEPT, c.version, "", "QA")
            else:
                C.decide(
                    ctl.store,
                    c.id,
                    Action.CONFIRM if c.critical else Action.EXCEPTION,
                    c.version,
                    "reviewed",
                    "QA",
                )
    page.show_stage("resolve")
    page.resolve.refresh()
    shot(w, "ops_resolve_center")
    # Bridge: a destination format (fictional generic template) with a deliberate gross->basic mistake
    prof = BridgeProfile(
        name="Generic payroll import (example)",
        destination="Fictional import template used for QA",
        columns=[
            DestColumn("EmpNo", source="Employee ID", required=True, pad=6),
            DestColumn("FullName", source="Employee Name"),
            DestColumn("BasicSalary", source="Gross Pay", type="decimal", fmt="2", required=True),
            DestColumn("Housing", source="Housing Allowance", type="decimal", fmt="2"),
            DestColumn("Transport", source="Transport Allowance", type="decimal", fmt="2"),
            DestColumn("Period", kind="constant", constant="2026-10"),
        ],
        key_columns=["EmpNo"],
        source_columns=[
            "Employee ID",
            "Employee Name",
            "Gross Pay",
            "Housing Allowance",
            "Transport Allowance",
        ],
    )
    ctl.store.save_profile(prof.id, prof.name, prof.to_dict(), "needs_attention")
    ctl.store.set_profile(ctl.op.id, prof.id)
    ctl.notify()
    page.show_stage("output")
    out = page.output
    out.edit_profile()
    G.settle()
    shot(w, "ops_bridge_editor")
    out.editor.hide()
    out.tabs.set_current("valid", emit=True)
    G.settle()
    shot(w, "ops_bridge_validation_role_mismatch")
    step(
        "bridge with gross mapped to basic",
        ok=out.result.ok,
        confirmations=[i.code for i in out.result.confirmations],
    )
    # fix the mapping: BasicSalary from Basic Salary
    prof.columns[2] = DestColumn("BasicSalary", source="Basic Salary", type="decimal", fmt="2", required=True)
    prof.source_columns = [
        "Employee ID",
        "Employee Name",
        "Basic Salary",
        "Housing Allowance",
        "Transport Allowance",
    ]
    ctl.store.save_profile(prof.id, prof.name, prof.to_dict(), "valid")
    ctl.notify()
    out.refresh()
    out.tabs.set_current("dest", emit=True)
    G.settle()
    shot(w, "ops_bridge_destination_preview")
    out.tabs.set_current("valid", emit=True)
    G.settle()
    step(
        "bridge after fixing the mapping",
        ok=out.result.ok,
        blocks=len(out.result.blocks),
        issues=[i.code for i in out.result.issues[:10]],
    )
    shot(w, "ops_bridge_validation")
    page.show_stage("closing")
    idle(page)
    G.settle()
    shot(w, "ops_closing_ready")
    rep = page.closing.report
    step("closing after review", ready=rep.ready, statuses={c.id: c.status for c in rep.checks})
    if rep.ready:
        page.closing.prepare_btn.click()
        idle(page)
        idle(page)
        G.settle()
        shot(w, "ops_closing_package")
        pk = ctl.store.packages(ctl.op.id)[0]
        step(
            "package",
            status=pk.status,
            files=sorted(p.name for p in Path(pk.folder).iterdir()),
            verification=pk.verification["steps"],
        )
    page.show_stage("overview")
    G.settle()
    shot(w, "ops_overview")
    page.show_list()
    G.settle()
    shot(w, "ops_list")


def attendance(w) -> None:
    page = w.operations
    form = create(
        page,
        "attendance",
        "October 2026 — Attendance & Leave" if LANG == "en" else "أكتوبر 2026 — الحضور والإجازات",
    )
    form.create_btn.click()
    idle(page)
    ctl = page.ctl
    pol = G.POLICY["attendance"]
    ctl.store.set_options(
        ctl.op.id,
        {
            "working_days": pol["working_days"],
            "shift_start": "08:00",
            "shift_end": "17:00",
            "grace_late": 10,
            "grace_early": 10,
            "overtime_threshold": 30,
            "holidays": "2026-10-22",
            "report_missing_days": True,
        },
    )
    ctl.reload_op()
    page.checks.rebuild()
    import_files(
        page,
        {
            "attendance": DATA / "02_attendance_punches_2026-10.xlsx",
            "schedule": DATA / "03_shift_schedule.xlsx",
            "leave": DATA / "04_leave_requests_2026-10.xlsx",
            "master": DATA / "01_employees_master.xlsx",
        },
    )
    page.show_stage("checks")
    page.checks.run()
    idle(page)
    shot(w, "ops_attendance_checks")
    cases = ctl.service.cases_for(ctl.reload_op())
    miss = sorted(
        (c for c in cases if c.code == "MISSING_CHECK_OUT"), key=lambda c: (c.employee_key, c.date)
    )[0]
    page.show_stage("resolve")
    select(page, miss.id)
    d = page.resolve.details
    d.value.setText("17:00")
    d.reason.setText(
        "Badge reader fault — supervisor note" if LANG == "en" else "عطل في جهاز البصمة — ملاحظة المشرف"
    )
    shot(w, "ops_attendance_missing_checkout")
    press(d, "propose_correction")
    select(page, miss.id)
    press(d, "accept_for_output")
    page.show_stage("output")
    G.settle()
    out = page.output
    step(
        "attendance output",
        added=out.output.added_rows() if out.output else None,
        reconciled=out.output.reconciled if out.output else None,
        cases=len(cases),
    )
    shot(w, "ops_attendance_output")


def main() -> None:
    _app = QApplication.instance() or QApplication(sys.argv[:1])
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)  # type: ignore[method-assign]
    w = G.window(theme=THEME, size=tuple(int(x) for x in SIZE.split("x")) if SIZE else (1500, 920))
    w.operations.settings.reviewer_label = "QA Reviewer" if LANG == "en" else "مراجع الجودة"
    w.operations.w_reviewer.setText(w.operations.settings.reviewer_label)
    if THEME == "light":
        payroll(w)
    else:
        payroll(w)
        attendance(w)
    res = ROOT / "docs" / "operations" / "results"
    res.mkdir(parents=True, exist_ok=True)
    (res / f"gui_{LANG}{'_light' if THEME == 'light' else ''}.json").write_text(
        json.dumps(FACTS, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )
    w.close()


if __name__ == "__main__":
    main()
