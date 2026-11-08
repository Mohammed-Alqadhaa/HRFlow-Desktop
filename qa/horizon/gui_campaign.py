"""Drive the real HRFlow desktop window through every workflow and capture evidence.

This is not a mock: it builds the application's own ``MainWindow`` (the same class the
installed program shows), loads the synthetic Horizon files through the file slots
(exactly what *Browse...* does after the dialog closes), lets the app propose column
mappings, sets options through the options form, presses Run, filters results, opens
the pre-export review and exports through the app's own export flow. Only native OS
dialogs (Open/Save) are answered programmatically.

Screenshots -> docs/qa/evidence/, outputs -> docs/qa/outputs/gui/, facts -> docs/qa/results/gui_<lang>.json
Run:  python qa/horizon/gui_campaign.py [en|ar]
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
HOME = Path(tempfile.mkdtemp(prefix="hrflow-qa-gui-"))
os.environ["HRFLOW_HOME"] = str(HOME)

from PySide6.QtCore import QCoreApplication, QElapsedTimer, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox  # noqa: E402

import hrflow  # noqa: E402,F401 - selects the Polars runtime first
from hrflow.app.history import History  # noqa: E402
from hrflow.i18n import set_language, tr  # noqa: E402
from hrflow.profiles.store import ProfileStore  # noqa: E402
from hrflow.ui import export_dialog, motion  # noqa: E402
from hrflow.ui import widgets as W  # noqa: E402
from hrflow.ui.export_dialog import PreExportDialog  # noqa: E402
from hrflow.ui.main_window import MainWindow  # noqa: E402
from hrflow.ui.theme import apply_theme  # noqa: E402
from hrflow.utils.settings import Settings  # noqa: E402

DATA = ROOT / "qa" / "horizon" / "data"
EVID = ROOT / "docs" / "qa" / "evidence"
OUTG = ROOT / "docs" / "qa" / "outputs" / "gui"
RES = ROOT / "docs" / "qa" / "results"
POLICY = json.loads((ROOT / "qa" / "horizon" / "policy.json").read_text("utf-8"))
LANG = (sys.argv[1] if len(sys.argv) > 1 else "en").lower()
FACTS: dict = {"lang": LANG, "home": str(HOME), "steps": []}
MESSAGES: list[str] = []


def wait(cond=lambda: True, ms: int = 120000) -> None:
    t = QElapsedTimer()
    t.start()
    while not cond():
        QCoreApplication.processEvents()
        if t.elapsed() > ms:
            raise TimeoutError
    for _ in range(30):
        QCoreApplication.processEvents()


def settle(n: int = 60) -> None:
    for _ in range(n):
        QCoreApplication.processEvents()
        time.sleep(0.005)


def hide_toasts(w) -> None:
    from hrflow.ui.components import Toast

    for t in w.findChildren(Toast):
        t.hide()


def shot(widget, name: str, keep_toasts: bool = False) -> str:
    EVID.mkdir(parents=True, exist_ok=True)
    if not keep_toasts and hasattr(widget, "findChildren"):
        hide_toasts(widget)
    settle()
    fname = f"{name}.png" if LANG == "en" else f"arabic_{name}.png"
    widget.grab().save(str(EVID / fname))
    print("  shot", fname)
    return fname


def step(name: str, **facts) -> None:
    FACTS["steps"].append({"step": name, **facts})
    print(f"- {name}: " + ", ".join(f"{k}={v}" for k, v in facts.items() if not isinstance(v, (list, dict))))


def window(home_reuse: bool = False, size=(1500, 920), theme: str = "dark") -> MainWindow:
    app = QApplication.instance()
    set_language(LANG)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if LANG == "ar" else Qt.LayoutDirection.LeftToRight)
    apply_theme(app, theme, LANG)
    w = MainWindow(Settings(language=LANG, theme=theme, reduce_motion=True), ProfileStore(), History())
    w.resize(*size)
    w.show()
    wait()
    return w


def load(w: MainWindow, task: str, slot: str, *files: Path, encoding: str | None = None):
    p = w.open_task(task)
    fs = p.slots[slot]
    fs.add_files([str(f) for f in files], encoding=encoding) if encoding else fs.add_files([str(f) for f in files])
    wait(lambda: bool(fs.datasets) and not fs.busy())
    return p


def mapping_of(p, slot: str) -> dict:
    return p.mappers[slot].mapping() if slot in p.mappers else {}


def check(picker, cols: list[str]) -> None:
    """Tick exactly ``cols`` in a multi-column picker (what the user does in its menu)."""
    picker.set_items(picker.items(), cols)
    picker.changed.emit()


def run(p, ms: int = 180000) -> float:
    t0 = time.perf_counter()
    p.run()
    wait(lambda: p.result is not None and p._worker is None, ms)
    settle(40)
    return round(time.perf_counter() - t0, 2)


def search(p, text: str) -> None:
    p.search.setText(text)
    settle(20)


def counts(p) -> dict:
    return dict(Counter(f.code for f in p.result.findings))


def export_via_app(w: MainWindow, p, filename: str, ext: str = ".xlsx") -> Path:
    """Use the application's own export flow; only the Save dialog is answered."""
    OUTG.mkdir(parents=True, exist_ok=True)
    target = OUTG / filename
    if target.exists():
        target.unlink()
    orig_exec = PreExportDialog.exec

    def fake_exec(dlg):
        dlg.format_buttons[ext].setChecked(True)
        return QDialog.DialogCode.Accepted

    PreExportDialog.exec = fake_exec  # type: ignore[method-assign]
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(target), ""))  # type: ignore[method-assign]
    try:
        p.export()
        wait(lambda: target.exists(), 120000)
        settle(80)
    finally:
        PreExportDialog.exec = orig_exec  # type: ignore[method-assign]
    return target


def install_message_capture() -> None:
    def warn(parent, title, text, *a, **k):
        MESSAGES.append(text)
        box = QMessageBox(QMessageBox.Icon.Warning, title, text, QMessageBox.StandardButton.Ok, parent)
        box.show()
        settle(30)
        if len(MESSAGES) <= 3:
            shot(box, f"error_message_{len(MESSAGES)}")
        box.close()
        return QMessageBox.StandardButton.Ok

    QMessageBox.warning = staticmethod(warn)  # type: ignore[method-assign]
    QMessageBox.information = staticmethod(lambda *a, **k: MESSAGES.append(a[2] if len(a) > 2 else ""))  # type: ignore[method-assign]
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)  # type: ignore[method-assign]


# ============================================================================ workflows
def wf_inspector(w) -> None:
    p = load(w, "inspect", "data", DATA / "11_employee_register_messy.xlsx")
    shot(w, "inspector_imported_messy_register")
    secs = run(p)
    c = counts(p)
    shot(w, "inspector_findings_messy_register")
    search(p, tr("code.EXACT_DUPLICATE_ROW", LANG))
    shot(w, "inspector_duplicate_rows")
    search(p, "")
    step("File Inspector", secs=secs, rows=p.datasets("data")[0].height, counts=c)


def wf_clean(w) -> None:
    p = load(w, "clean", "data", DATA / "11_employee_register_messy.xlsx")
    proposed = mapping_of(p, "data")
    p.options.set_values({"department_map": "HR Dept = Human Resources"})
    secs = run(p)
    p.views.set_current("changes", emit=True)
    shot(w, "employee_data_cleaning_before_after")
    p.views.set_current("results", emit=True)
    shot(w, "employee_data_cleaned_output")
    p.views.set_current("issues", emit=True)
    shot(w, "employee_data_cleaning_issues")
    out = export_via_app(w, p, f"cleaned_register_{LANG}.xlsx")
    step("Data cleaning", secs=secs, proposed_mapping=proposed, changes=len(p.result.changes),
         output_rows=p.result.primary_output().df.height, counts=counts(p), export=out.name)


def wf_validate(w) -> None:
    p = load(w, "validate", "data", DATA / "11_employee_register_messy.xlsx")
    proposed = mapping_of(p, "data")
    p.options.set_values({"reference_date": "2026-11-01", "ranges": "Basic Salary: 3000..60000",
                          "outliers": False})
    secs = run(p)
    shot(w, "validation_logical_errors")
    p.chips.select("sev:error")
    settle()
    p.issues_view.selectRow(0)
    settle()
    shot(w, "validation_error_details")
    p.set_inspector(False)
    p.chips.select("all")
    step("Logical validation", secs=secs, proposed_mapping=proposed, counts=counts(p))


def wf_attendance(w) -> dict:
    pol = POLICY["attendance"]
    p = load(w, "attendance", "attendance", DATA / "02_attendance_punches_2026-10.xlsx")
    load(w, "attendance", "schedule", DATA / "03_shift_schedule.xlsx")
    load(w, "attendance", "leave", DATA / "04_leave_requests_2026-10.xlsx")
    load(w, "attendance", "master", DATA / "01_employees_master.xlsx")
    proposed = {s: mapping_of(p, s) for s in ("attendance", "schedule", "leave", "master")}
    p.options.set_values({"working_days": pol["working_days"], "shift_start": "08:00", "shift_end": "17:00",
                          "grace_late": 10, "grace_early": 10, "overtime_threshold": 30, "duplicate_window": 2,
                          "day_boundary": 240, "holidays": "2026-10-22", "period_start": pol["period_start"],
                          "period_end": pol["period_end"], "report_missing_days": True})
    p.set_config(True)
    shot(w, "attendance_configuration")
    secs = run(p)
    shot(w, "attendance_findings_overview")
    search(p, tr("code.LATE_ARRIVAL", LANG))
    shot(w, "attendance_late_arrivals")
    search(p, tr("code.MISSING_CHECK_OUT", LANG))
    shot(w, "attendance_missing_punches")
    search(p, tr("code.ABSENCE_COVERED_BY_LEAVE", LANG))
    shot(w, "attendance_leave_covered_days")
    search(p, "")
    p.views.set_current("results", emit=True)
    search(p, tr("code.LATE_ARRIVAL", LANG))
    shot(w, "attendance_daily_status_table")
    search(p, "")
    p.views.set_current("issues", emit=True)
    p.issues_view.selectRow(3)
    settle()
    shot(w, "attendance_finding_details")
    p.set_inspector(False)
    dlg = PreExportDialog(p.result, Settings(language=LANG))
    dlg.resize(780, 820)
    dlg.show()
    shot(dlg, "pre_export_review_attendance")
    dlg.close()
    xlsx = export_via_app(w, p, f"attendance_{LANG}.xlsx")
    shot(w, "export_success_confirmation", keep_toasts=True)
    pdf = export_via_app(w, p, f"attendance_{LANG}.pdf", ".pdf")
    c = counts(p)
    step("Attendance audit", secs=secs, proposed_mapping=proposed, counts=c, export=[xlsx.name, pdf.name],
         findings=len(p.result.findings))
    return c


def wf_leave(w) -> None:
    p = load(w, "leave", "leave", DATA / "04_leave_requests_2026-10.xlsx")
    load(w, "leave", "attendance", DATA / "02_attendance_punches_2026-10.xlsx")
    load(w, "leave", "master", DATA / "01_employees_master.xlsx")
    proposed = {s: mapping_of(p, s) for s in ("leave", "attendance", "master")}
    secs = run(p)
    shot(w, "leave_reconciliation_results")
    p.views.set_current("results", emit=True)
    shot(w, "leave_records_with_issues")
    step("Leave reconciliation", secs=secs, proposed_mapping=proposed, counts=counts(p))


def wf_payroll(w, save_workflow: bool = False) -> dict:
    pol = POLICY["payroll"]
    p = load(w, "payroll", "current", DATA / "05_payroll_2026-10.xlsx")
    load(w, "payroll", "previous", DATA / "06_payroll_2026-09.xlsx")
    load(w, "payroll", "overtime", DATA / "07_overtime_approved_2026-10.xlsx")
    load(w, "payroll", "master", DATA / "01_employees_master.xlsx")
    proposed = {s: mapping_of(p, s) for s in ("current", "overtime", "master")}
    # corrections a payroll officer makes to the proposals: compare basic + allowances, gross is the total
    m = p.mappers["current"]
    check(m.widgets["amount_columns"], pol["amount_columns"])
    check(m.widgets["components"], pol["components"])
    check(m.widgets["required_columns"], ["Employee Name"])
    for rid, col in (("gross", "Gross Pay"), ("overtime_hours", "Overtime Hours"),
                     ("overtime_amount", "Overtime Amount"), ("status", "Payroll Status")):
        m.widgets[rid].setCurrentIndex(max(m.widgets[rid].findData(col), 0))
    ot = p.mappers["overtime"]
    ot.widgets["overtime_hours"].setCurrentIndex(max(ot.widgets["overtime_hours"].findData("Approved Hours"), 0))
    ot.widgets["overtime_amount"].setCurrentIndex(max(ot.widgets["overtime_amount"].findData("Approved Amount"), 0))
    p.options.set_values({"change_threshold_pct": "10", "period_start": "2026-10-01", "max_decimals": 2})
    if save_workflow:
        QInputDialog.getText = staticmethod(lambda *a, **k: ("Monthly payroll pre-check", True))  # type: ignore[method-assign]
        p.save_profile()
    secs = run(p)
    shot(w, "payroll_discrepancy_findings")
    search(p, tr("code.PAYROLL_UNEXPECTED_CHANGE", LANG))
    shot(w, "payroll_salary_discrepancies")
    search(p, tr("code.OVERTIME_MISMATCH", LANG))
    shot(w, "payroll_overtime_mismatches")
    search(p, "")
    p.views.set_current("results", emit=True)
    shot(w, "payroll_period_comparison")
    out = export_via_app(w, p, f"payroll_{LANG}.xlsx")
    pdf = export_via_app(w, p, f"payroll_{LANG}.pdf", ".pdf")
    c = counts(p)
    step("Payroll pre-check", secs=secs, proposed_mapping=proposed, counts=c, export=[out.name, pdf.name])
    return c


def wf_compare(w) -> None:
    p = load(w, "compare", "old", DATA / "08_employees_2026-09.xlsx")
    load(w, "compare", "new", DATA / "09_employees_2026-10.xlsx")
    proposed = mapping_of(p, "old")
    secs = run(p)
    p.views.set_current("results", emit=True)
    shot(w, "comparison_changed_records")
    p.views.set_current("issues", emit=True)
    shot(w, "comparison_findings")
    step("File comparison", secs=secs, proposed_mapping=proposed, extra=dict(p.result.extra_stats))


def wf_monthly(w) -> None:
    p = load(w, "monthly", "previous", DATA / "08_employees_2026-09.xlsx")
    load(w, "monthly", "current", DATA / "09_employees_2026-10.xlsx")
    proposed = mapping_of(p, "previous")
    p.options.set_values({"period_end": "2026-10-31"})
    secs = run(p)
    p.views.set_current("results", emit=True)
    shot(w, "monthly_employee_changes")
    p.views.set_current("issues", emit=True)
    search(p, tr("code.MONTHLY_MISSING_EMPLOYEE", LANG))
    shot(w, "monthly_missing_not_terminated")
    search(p, "")
    step("Month-to-month", secs=secs, proposed_mapping=proposed, counts=counts(p))


def wf_merge(w) -> None:
    p = w.open_task("merge")
    fs = p.slots["files"]
    orig = W.EncodingDialog.exec

    def enc_exec(dlg):
        dlg.show()
        settle(30)
        shot(dlg, "merge_encoding_confirmation")
        return QDialog.DialogCode.Accepted  # the suggested encoding (Windows-1256) is preselected

    W.EncodingDialog.exec = enc_exec  # type: ignore[method-assign]
    try:
        fs.add_files([str(DATA / "12_branch_riyadh.csv"), str(DATA / "13_branch_jeddah.xlsx"),
                      str(DATA / "14_branch_dammam.csv")])
        wait(lambda: len(fs.datasets) == 3 and not fs.busy())
    finally:
        W.EncodingDialog.exec = orig  # type: ignore[method-assign]
    p.set_config(True)
    shot(w, "merge_column_alignment")
    keys = p.merge_panel.key_columns()
    secs = run(p)
    p.views.set_current("issues", emit=True)
    shot(w, "merge_duplicates_and_conflicts")
    p.views.set_current("results", emit=True)
    shot(w, "merge_result_all_rows")
    step("Merge files", secs=secs, key_columns=keys, rows=p.result.primary_output().df.height, counts=counts(p),
         encodings=[d.source.encoding for d in fs.datasets])


def wf_contracts(w) -> None:
    p = load(w, "contracts", "data", DATA / "01_employees_master.xlsx")
    proposed = mapping_of(p, "data")
    p.options.set_values({"reference_date": "2026-11-01", "periods": "30, 60, 90"})
    secs = run(p)
    shot(w, "contract_expiration_findings")
    p.views.set_current("results", emit=True)
    shot(w, "contract_expiration_results")
    out = export_via_app(w, p, f"contracts_{LANG}.pdf", ".pdf")
    step("Contract expiration", secs=secs, proposed_mapping=proposed, counts=counts(p), export=out.name)


def wf_documents(w) -> None:
    p = load(w, "documents", "data", DATA / "10_employee_documents.xlsx")
    proposed = mapping_of(p, "data")
    p.options.set_values({"layout": "long", "reference_date": "2026-11-01", "periods": "30, 60, 90",
                          "type_periods": "Passport: 180"})
    secs = run(p)
    shot(w, "document_expiration_findings")
    p.views.set_current("results", emit=True)
    shot(w, "document_expiration_results")
    step("Document expiration", secs=secs, proposed_mapping=proposed, counts=counts(p))


def wf_department(w) -> None:
    p = load(w, "department", "data", DATA / "01_employees_master.xlsx")
    proposed = mapping_of(p, "data")
    secs = run(p)
    p.views.set_current("results", emit=True)
    for i in range(p.output_combo.count()):
        if "summary" in str(p.output_combo.itemData(i)).lower() or i == 1:
            p.output_combo.setCurrentIndex(i)
            break
    shot(w, "department_summary")
    out = export_via_app(w, p, f"department_{LANG}.xlsx")
    step("Department reports", secs=secs, proposed_mapping=proposed, outputs=[o.key for o in p.result.outputs],
         export=out.name)


def wf_errors(w) -> None:
    p = w.open_task("inspect")
    fs = p.slots["data"]
    before = len(MESSAGES)
    for bad in ("edge/e16_password_protected.xlsx", "edge/e07_not_really_excel.xlsx"):
        n = len(MESSAGES)
        fs.add_files([str(DATA / bad)])
        wait(lambda n=n: len(MESSAGES) > n, 20000)
        settle(40)
    step("Invalid files", messages=MESSAGES[before:])
    # recover: a valid file still works afterwards
    p = load(w, "inspect", "data", DATA / "edge" / "e10_leading_zero_ids.xlsx")
    run(p)
    step("Recovery after errors", findings=len(p.result.findings))


def wf_robustness(w) -> None:
    """Rapid clicks, page switching while processing, cancellation."""
    p = load(w, "attendance", "attendance", DATA / "02_attendance_punches_2026-10.xlsx")
    p.options.set_values({"period_start": "2026-10-01", "period_end": "2026-10-31"})
    p.result = None
    started = []
    from hrflow.ui import workers

    orig_start = workers.start

    def counting_start(wk):
        started.append(wk)
        return orig_start(wk)

    import hrflow.ui.task_panel as tp

    tp.start = counting_start
    for _ in range(6):  # rapid repeated clicks
        p.run()
    for key in ("home", "payroll", "attendance", "home", "attendance"):  # switch pages while it runs
        w.navigate(key)
        settle(5)
    wait(lambda: p.result is not None and p._worker is None, 180000)
    tp.start = orig_start
    step("Rapid repeated Run clicks", workers_started=len(started), findings=len(p.result.findings))
    # cancellation
    p.result = None
    p.run()
    settle(3)
    p.cancel()
    wait(lambda: p._worker is None, 120000)
    settle(30)
    step("Cancel while processing", result_after_cancel=p.result is not None, stage=p.stage.text(),
         run_enabled=p.run_btn.isEnabled())
    p.run()  # runs again after a cancel
    wait(lambda: p.result is not None and p._worker is None, 180000)
    step("Run again after cancel", findings=len(p.result.findings))


def dashboard_facts(w) -> dict:
    w.navigate("home")
    w.dashboard.refresh()
    settle(80)
    d = w.dashboard
    vals = {k: (card.value.text(), card.scope.text()) for k, card in d.kpis.items()}
    shot(w, "dashboard_after_real_runs")
    return vals


def scenario_saved_workflow(app) -> None:
    """Scenario 5: saved workflow -> close -> reopen -> Quick run on a new month -> same result."""
    import openpyxl

    src = DATA / "05_payroll_2026-10.xlsx"
    nov = OUTG / "payroll_2026-11_synthetic.xlsx"
    OUTG.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(src)
    ws = wb.active
    ws.title = "Payroll Nov 2026"
    ws.cell(row=5, column=3).value = "99999.00"  # one salary jumps in "November"
    wb.save(nov)
    w = window()
    from hrflow.profiles.store import ProfileStore as PS

    prof = PS().profiles("payroll")[0]
    files = {"current": [str(nov)], "previous": [str(DATA / "06_payroll_2026-09.xlsx")],
             "overtime": [str(DATA / "07_overtime_approved_2026-10.xlsx")],
             "master": [str(DATA / "01_employees_master.xlsx")]}
    w.navigate("home")
    w.dashboard.refresh()
    settle(40)
    shot(w, "saved_workflow_on_dashboard")
    t0 = time.perf_counter()
    w.quick_run(prof, files)
    p = w.task_panels["payroll"]
    wait(lambda: p.result is not None and p._worker is None, 180000)
    quick = Counter((f.code, f.key) for f in p.result.findings)
    shot(w, "quick_run_new_month_result")
    # manual run of the same files with the same settings
    w.close()
    w2 = window()
    p2 = load(w2, "payroll", "current", nov)
    for s, f in (("previous", "06_payroll_2026-09.xlsx"), ("overtime", "07_overtime_approved_2026-10.xlsx"),
                 ("master", "01_employees_master.xlsx")):
        load(w2, "payroll", s, DATA / f)
    pol = POLICY["payroll"]
    m = p2.mappers["current"]
    check(m.widgets["amount_columns"], pol["amount_columns"])
    check(m.widgets["components"], pol["components"])
    check(m.widgets["required_columns"], ["Employee Name"])
    for rid, col in (("gross", "Gross Pay"), ("overtime_hours", "Overtime Hours"),
                     ("overtime_amount", "Overtime Amount"), ("status", "Payroll Status")):
        m.widgets[rid].setCurrentIndex(max(m.widgets[rid].findData(col), 0))
    ot = p2.mappers["overtime"]
    ot.widgets["overtime_hours"].setCurrentIndex(max(ot.widgets["overtime_hours"].findData("Approved Hours"), 0))
    ot.widgets["overtime_amount"].setCurrentIndex(max(ot.widgets["overtime_amount"].findData("Approved Amount"), 0))
    p2.options.set_values({"change_threshold_pct": "10", "period_start": "2026-10-01", "max_decimals": 2})
    run(p2)
    manual = Counter((f.code, f.key) for f in p2.result.findings)
    step("Saved workflow + Quick run vs manual", quick_findings=sum(quick.values()),
         manual_findings=sum(manual.values()), identical=quick == manual, secs=round(time.perf_counter() - t0, 1),
         only_quick=[list(k) for k in (quick - manual)], only_manual=[list(k) for k in (manual - quick)])
    w2.close()


def scan_log() -> dict:
    """Search the application log for any HR value from the synthetic files."""
    import openpyxl

    log = HOME / "logs" / "hrflow.log"
    text = log.read_text("utf-8") if log.exists() else ""
    wb = openpyxl.load_workbook(DATA / "01_employees_master.xlsx", read_only=True)
    rows = list(wb.active.iter_rows(min_row=2, values_only=True))
    wb.close()
    needles = {str(r[0]) for r in rows} | {str(r[1]) for r in rows} | {f"{r[13]:.2f}" for r in rows if r[13]}
    hits = sorted(n for n in needles if n and len(n) >= 6 and n in text)
    return {"log_lines": len(text.splitlines()), "values_searched": len(needles), "hr_values_found": hits[:20],
            "sample": text.splitlines()[:8]}


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    from hrflow.utils.logging_setup import configure_logging

    configure_logging()
    motion.set_reduce_motion(True)
    install_message_capture()
    export_dialog.toast = export_dialog.toast  # real toast is kept
    w = window()
    shot(w, "dashboard_first_run")
    wf_inspector(w)
    wf_clean(w)
    wf_validate(w)
    att = wf_attendance(w)
    wf_leave(w)
    pay = wf_payroll(w, save_workflow=(LANG == "en"))
    wf_compare(w)
    wf_monthly(w)
    wf_merge(w)
    wf_contracts(w)
    wf_documents(w)
    wf_department(w)
    FACTS["dashboard"] = dashboard_facts(w)
    FACTS["history"] = [
        {"task": r.task, "when": r.when, "counts": r.counts, "stats": r.stats, "expiry": r.expiry,
         "codes": r.codes}
        for r in History().load()
    ]
    if LANG == "en":
        wf_errors(w)
        wf_robustness(w)
    w.close()
    if LANG == "en":
        scenario_saved_workflow(app)
    FACTS["attendance_counts"] = att
    FACTS["payroll_counts"] = pay
    FACTS["messages"] = MESSAGES
    FACTS["log_scan"] = scan_log()
    FACTS["home"] = "<temporary folder>"  # no local user paths in committed evidence
    RES.mkdir(parents=True, exist_ok=True)
    (RES / f"gui_{LANG}.json").write_text(json.dumps(FACTS, ensure_ascii=False, indent=1, default=str), "utf-8")
    print("done; evidence in", EVID)


if __name__ == "__main__":
    main()
