"""GUI evidence for the release gates (rc.5), driven through the real ``MainWindow``.

Same approach as ``gui_campaign.py`` (whose helpers are reused): files go through the file cards,
the app proposes the column mapping, options are set through the options form, Run is pressed and
the app's own export flow writes the reports. Only native Open/Save dialogs are answered.

Run:  python qa/horizon/gui_gates.py en|ar
Screenshots -> docs/qa/evidence/gate_*.png, exports -> docs/qa/outputs/gui/gate_*, facts ->
docs/qa/results/gui_gates_<lang>.json. All data is synthetic.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import gui_campaign as G  # sets HRFLOW_HOME to a temporary folder and the language from argv
import openpyxl
from PySide6.QtWidgets import QApplication, QMessageBox

from hrflow.i18n import tr

LANG = G.LANG
FACTS: dict = {"lang": LANG, "steps": []}


def step(name: str, **facts) -> None:
    FACTS["steps"].append({"step": name, **facts})
    print(f"- {name}: " + ", ".join(f"{k}={v}" for k, v in facts.items() if not isinstance(v, (list, dict))))


def shot(widget, name: str) -> str:
    return G.shot(widget, f"gate_{name}")


def card_lines(p) -> list[str]:
    card = p.review_card
    return [w.text() for w in card.findChildren(type(card.status)) if w.property("mapping_issue")]


def payroll(w) -> None:
    p = G.load(w, "payroll", "current", G.DATA / "05_payroll_2026-10.xlsx")
    G.load(w, "payroll", "previous", G.DATA / "06_payroll_2026-09.xlsx")
    G.load(w, "payroll", "overtime", G.DATA / "07_overtime_approved_2026-10.xlsx")
    G.load(w, "payroll", "master", G.DATA / "01_employees_master.xlsx")
    suggested = {s: G.mapping_of(p, s) for s in ("current", "overtime", "master")}
    p.set_config(True)
    G.settle(40)
    shot(w, "payroll_column_check")
    shot(p.config, "payroll_column_check_panel")
    review = p._review
    step("Payroll column check (suggested mapping)", suggested=suggested, blocked=review.blocked,
         needs_confirmation=review.needs_confirmation, lines=card_lines(p),
         summary=[f"{tr(k)}: {v}" for k, v in review.summary])
    m = p.mappers["current"]
    # the rc.4 suggestion (basic + gross compared together) now needs an explicit confirmation
    G.check(m.widgets["amount_columns"], ["Basic Salary", "Gross Pay"])
    G.settle(30)
    p.run()
    G.settle(30)
    shot(w, "payroll_column_check_needs_confirmation")
    shot(p.config, "payroll_column_check_confirm_panel")
    step("Run refused until confirmed", worker_started=p._worker is not None, needs=p.needs.text(),
         lines=card_lines(p))
    # a conflicting assignment blocks the run
    G.check(m.widgets["components"], [*m.widgets["components"].checked(), "Gross Pay"])
    G.settle(30)
    shot(p.config, "payroll_column_check_blocked_panel")
    step("Conflicting assignment blocked", blocked=p._review.blocked, lines=card_lines(p))
    # back to the suggested mapping: no question, run, export through the app
    G.check(m.widgets["amount_columns"], suggested["current"]["amount_columns"])
    G.check(m.widgets["components"], suggested["current"]["components"])
    G.check(m.widgets["required_columns"], ["Employee Name"])  # company policy: a name is required
    p.options.set_values({"change_threshold_pct": "10", "period_start": "2026-10-01", "max_decimals": 2})
    secs = G.run(p)
    p.set_config(False)
    shot(w, "payroll_results")
    G.search(p, tr("code.PAYROLL_TOTAL_MISMATCH", LANG))
    shot(w, "payroll_total_mismatches")
    G.search(p, "")
    p.views.set_current("results", emit=True)
    shot(w, "payroll_period_comparison")
    xlsx = G.export_via_app(w, p, f"gate_payroll_{LANG}.xlsx")
    pdf = G.export_via_app(w, p, f"gate_payroll_{LANG}.pdf", ".pdf")
    step("Payroll run with the suggested mapping", secs=secs, counts=G.counts(p),
         rules=[list(r) for r in p.result.rules if r[0] == "rule.mapping_check"], exports=[xlsx.name, pdf.name])
    if LANG == "en":
        saved_workflow_changed_schema(w, p)


def saved_workflow_changed_schema(w, p) -> None:
    from PySide6.QtWidgets import QInputDialog

    QInputDialog.getText = staticmethod(lambda *a, **k: ("Monthly payroll", True))  # type: ignore[method-assign]
    p.save_profile()
    prof = p.profiles.profiles("payroll")[0]
    # next month's file from another system version: "Gross Pay" was renamed
    src = openpyxl.load_workbook(G.DATA / "05_payroll_2026-10.xlsx")
    ws = src.active
    for c in ws[1]:
        if c.value == "Gross Pay":
            c.value = "Total Pay"
    tmp = Path(tempfile.mkdtemp(prefix="hrflow-gate-")) / "payroll_2026-11_renamed.xlsx"
    src.save(tmp)
    p.slots["previous"].clear()
    p.slots["overtime"].clear()
    p.slots["master"].clear()
    p.slots["current"].clear()
    G.load(w, "payroll", "current", tmp)
    p.apply_profile(prof, confirm=False)
    p.set_config(True)
    G.settle(40)
    p.run()
    G.settle(30)
    shot(w, "payroll_saved_workflow_schema_changed")
    shot(p.config, "payroll_saved_workflow_schema_changed_panel")
    step("Saved workflow on a file with a renamed column", worker_started=p._worker is not None,
         needs=p.needs.text(), lines=card_lines(p))


def malformed_csv(w) -> None:
    p = w.open_task("inspect")
    seen: list[str] = []

    def warn(parent, title, text, *a, **k):
        seen.append(text)
        box = QMessageBox(QMessageBox.Icon.Warning, title, text, QMessageBox.StandardButton.Ok, parent)
        box.show()
        G.settle(30)
        shot(box, "csv_rejected_message")
        shot(w, "csv_rejected_window")
        box.close()
        return QMessageBox.StandardButton.Ok

    QMessageBox.warning = staticmethod(warn)  # type: ignore[method-assign]
    p.slots["data"].add_files([str(G.DATA / "edge" / "e06_broken_quotes.csv")])
    G.wait(lambda: bool(seen), 20000)
    G.settle(30)
    step("Malformed CSV", message=seen[0], dataset_loaded=bool(p.datasets("data")))


def attendance_daily(w) -> None:
    pol = G.POLICY["attendance"]
    p = G.load(w, "attendance", "attendance", G.DATA / "15_attendance_daily_2026-10.xlsx")
    proposed = G.mapping_of(p, "attendance")
    p.options.set_values({"layout": "daily", "working_days": pol["working_days"], "shift_start": "08:00",
                          "shift_end": "17:00", "grace_late": 10, "grace_early": 10, "overtime_threshold": 30,
                          "holidays": "\n".join(pol["holidays"]), "period_start": pol["period_start"],
                          "period_end": pol["period_end"], "report_missing_days": True})
    secs = G.run(p)
    p.set_config(False)
    p.views.set_current("issues", emit=True)
    shot(w, "attendance_daily_issues")
    p.views.set_current("results", emit=True)
    shot(w, "attendance_daily_results")
    step("Attendance daily layout", secs=secs, proposed=proposed, counts=G.counts(p))


def department(w) -> None:
    for name, cols in (("branch", ["Branch"]), ("manager", ["Manager ID"])):
        p = G.load(w, "department", "data", G.DATA / "01_employees_master.xlsx")
        G.check(p.mappers["data"].widgets["group_by"], cols)
        secs = G.run(p)
        p.set_config(False)
        p.views.set_current("results", emit=True)
        for i in range(p.output_combo.count()):
            if "group_summary" in str(p.output_combo.itemData(i)):
                p.output_combo.setCurrentIndex(i)
                break
        shot(w, f"department_by_{name}")
        summ = p.result.output("out.group_summary")
        step(f"Department report by {name}", secs=secs, groups=summ.height, total=int(summ[summ.columns[-1]].sum()))
        p.slots["data"].clear()


def hijri(w) -> None:
    p = w.open_task("contracts")
    fs = p.slots["data"]
    fs.add_files([str(G.DATA / "16_contracts_hijri.xlsx")], sheet="YMD")
    G.wait(lambda: bool(fs.datasets) and not fs.busy())
    p.options.set_values({"reference_date": "2026-11-01", "periods": "30, 60, 90", "date_format": "hijri_ymd"})
    secs = G.run(p)
    p.set_config(False)
    p.views.set_current("results", emit=True)
    shot(w, "contracts_hijri_results")
    step("Contracts with Hijri dates", secs=secs, counts=G.counts(p))


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    G.motion.set_reduce_motion(True)
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)  # type: ignore[method-assign]
    w = G.window()
    payroll(w)
    if LANG == "en":
        malformed_csv(w)
        attendance_daily(w)
        department(w)
        hijri(w)
    w.close()
    del app
    G.RES.mkdir(parents=True, exist_ok=True)
    (G.RES / f"gui_gates_{LANG}.json").write_text(json.dumps(FACTS, ensure_ascii=False, indent=1, default=str),
                                                  "utf-8")
    print("done")


if __name__ == "__main__":
    main()
