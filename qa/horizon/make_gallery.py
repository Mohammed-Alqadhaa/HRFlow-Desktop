"""Build the evidence gallery (docs/qa/evidence/index.html and GALLERY.md) from the screenshots."""

from __future__ import annotations

import html
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "docs" / "qa" / "evidence"

# name -> (title, input scenario, what you should see / expected result)
C: dict[str, tuple[str, str, str]] = {
    "dashboard_first_run": ("Dashboard before any run", "Fresh profile, no history.",
                            "Zeros and “No runs yet” — no sample or invented figures."),
    "inspector_imported_messy_register": ("Imported messy employee register", "11_employee_register_messy.xlsx: "
                                          "2 title rows, 3 empty rows, 205 data rows × 12 columns.",
                                          "Title rows skipped; 205 rows × 12 columns shown in the Data view."),
    "inspector_findings_messy_register": ("File Inspector findings", "Same file, Run.",
                                          "3 empty rows, 2 exact duplicates, 8 duplicate-ID rows, 2 missing IDs, "
                                          "invalid date/number, mixed date formats."),
    "inspector_duplicate_rows": ("Duplicate rows filtered", "Search “Duplicate row”.",
                                 "Rows 207 and 208 point at their originals (rows 65 and 66)."),
    "employee_data_cleaning_before_after": ("Cleaning — before/after change log", "Clean with "
                                            "`HR Dept = Human Resources`.",
                                            "830 logged changes (trimmed names, Arabic digits → 0-9, dates → ISO, "
                                            "12,500 → 12500, mapped department); each row shows old and new value."),
    "employee_data_cleaned_output": ("Cleaned data", "Results view.",
                                     "202 rows = 205 − 3 empty rows; missing IDs left blank, duplicates kept."),
    "employee_data_cleaning_issues": ("Cleaning — issues that were NOT changed", "Issues view.",
                                      "Missing IDs, same ID with different names, same name with different IDs, "
                                      "department spelling variant, invalid values — reported, not altered."),
    "validation_logical_errors": ("Logical validation", "Ranges `Basic Salary: 3000..60000`, reference date "
                                  "2026-11-01.", "Negative salary/hours, end before start, termination before "
                                  "hire, terminated without date, ages 11 and 96, 26 h/day, out-of-range pay."),
    "validation_error_details": ("Error details panel", "Error filter, first row selected.",
                                 "Row, column, value and explanation of the selected error."),
    "attendance_configuration": ("Attendance — files and policy", "Punch log (39,036 rows), shift schedule, "
                                 "leave requests, employee master. Sun–Thu, 08:00–17:00, grace 10/10, holiday "
                                 "2026-10-22.", "All four inputs loaded; options set explicitly (no assumed "
                                 "labour rules)."),
    "attendance_findings_overview": ("Attendance — result cards", "October 2026, 1,000 employees.",
                                     "12 errors, 72 to review, 128 rule warnings — identical to the independent "
                                     "ground truth (303 findings)."),
    "attendance_late_arrivals": ("Late arrivals", "Search “Late arrival”.",
                                 "46 late arrivals, each with employee ID, date and exact minutes (e.g. 08:11 = "
                                 "11 min; night shift 22:30 = 30 min)."),
    "attendance_missing_punches": ("Missing punches", "Search “Missing check-out”.",
                                   "21 missing check-outs (18 day + 3 night shift) — review, not absence."),
    "attendance_leave_covered_days": ("Days covered by approved leave", "Search “Covered by leave”.",
                                      "91 working days without punches covered by approved / معتمدة leave; "
                                      "rejected and pending leave do not cover."),
    "attendance_daily_status_table": ("Daily attendance table", "Results → Daily attendance, search "
                                      "“Late arrival”.", "Readable status words (fixed QA-D03) and search on "
                                      "the displayed text (fixed QA-D10)."),
    "attendance_finding_details": ("Finding details", "A selected finding.", "Source row in the punch file, "
                                   "employee, date, explanation."),
    "pre_export_review_attendance": ("Pre-export review", "Export → review.", "Input/output counts, unresolved "
                                     "items stated, rules applied, format choice."),
    "export_success_confirmation": ("Export confirmation", "Excel export finished.", "“Saved … — 12 errors and "
                                    "72 items to review are listed in the report”, Open folder."),
    "leave_reconciliation_results": ("Leave reconciliation", "Leave + attendance + master.",
                                     "Duplicate, overlap, status conflict, unknown status, unknown employees, "
                                     "end before start, before hire, after termination, attendance during leave."),
    "leave_records_with_issues": ("Leave records table", "Results view.", "Every leave row with approval status "
                                  "and its issues (readable titles)."),
    "payroll_discrepancy_findings": ("Payroll pre-check", "October vs September, approved overtime, master.",
                                     "13 errors and 71 to review — matches the ground truth exactly."),
    "payroll_salary_discrepancies": ("Salary changes above threshold", "Search “Unexpected change”.",
                                     "20 changes ≥ 10 % with exact differences; +9.995 % not flagged."),
    "payroll_overtime_mismatches": ("Overtime vs approval", "Search “Overtime mismatch”.",
                                    "Paid overtime that differs from the approved file (hours and amounts)."),
    "payroll_period_comparison": ("Period comparison table", "Results → Period comparison.",
                                  "Previous, current, difference, % and Flagged; 000465 10.00 % → No (QA-D01)."),
    "comparison_changed_records": ("File comparison — changed cells", "Sep vs Oct snapshots, shuffled rows and "
                                   "different column order.", "45 changed cells (key, column, old, new); no false "
                                   "differences from order or formatting."),
    "comparison_findings": ("File comparison — findings", "Issues view.", "Only the duplicated key 000033 — "
                            "not reported as removed (QA-D02)."),
    "monthly_employee_changes": ("Month-to-month changes", "Sep → Oct.", "New employees, transfers, title, "
                                 "salary (with difference) and status changes."),
    "monthly_missing_not_terminated": ("Missing ≠ terminated", "Search “Missing employee”.",
                                       "Missing employees are “please review”, never assumed terminated."),
    "merge_encoding_confirmation": ("Encoding confirmation", "Dammam branch CSV in Windows-1256.",
                                    "HRFlow asks instead of guessing; previews show cp1256 is correct."),
    "merge_column_alignment": ("Merge — column alignment", "English CSV, Arabic-header Excel, abbreviated CSV.",
                               "`الرقم الوظيفي`, `Emp No` → Employee ID; `الراتب الأساسي`, `Salary` → Basic "
                               "Salary; editable before running."),
    "merge_duplicates_and_conflicts": ("Merge — duplicates and conflicts", "Key Employee ID.",
                                       "4 duplicate keys, 2 with conflicting salary; nothing overwritten."),
    "merge_result_all_rows": ("Merge — result", "Results view.", "All 104 rows kept with Source file / Source "
                              "row."),
    "contract_expiration_findings": ("Contract expiration", "Reference date 2026-11-01, windows 30/60/90.",
                                     "Expired, expiring (exclusive bands), missing, invalid, ambiguous, end before "
                                     "start."),
    "contract_expiration_results": ("Contract expiry table", "Results view.", "Days remaining and status per "
                                    "employee; today = within 30, −1 = expired."),
    "document_expiration_findings": ("Document expiration", "Iqama, passport (window 180), work permit, licence.",
                                     "Expired / expiring per type, missing and invalid dates, duplicate document."),
    "document_expiration_results": ("Document expiry table", "Results view.", "One row per document with days "
                                    "remaining; no claim of government verification."),
    "department_summary": ("Department summary", "Group by Department.", "Totals per department add up to "
                           "1,000; 5 employees without a department appear as (blank)."),
    "dashboard_after_real_runs": ("Dashboard after the runs", "12 task runs above.",
                                  "Open items 301 = errors + to review of the latest run of each task "
                                  "(tooltip lists them); errors 68 in 8 runs; expiring 16 (+44 expired)."),
    "saved_workflow_on_dashboard": ("Saved workflow", "Payroll set-up saved as a workflow, app reopened.",
                                    "Quick run lists “Monthly payroll pre-check”."),
    "quick_run_new_month_result": ("Quick run on a new month", "Quick run with a ‘November’ file.",
                                   "86 findings — identical to a manual run with the same settings."),
    "error_message_1": ("Password-protected workbook", "Encrypted .xlsx (Excel password).",
                        "Clear message telling how to fix it (QA-D08)."),
    "error_message_2": ("Not an Excel file", "Text file renamed .xlsx.", "Refused with a clear message; app keeps "
                        "working."),
    "excel_export_opened_daily_attendance": ("Excel: Daily attendance", "attendance_en.xlsx opened read-only in "
                                             "Microsoft Excel.", "IDs keep leading zeros, frozen header, filters, "
                                             "readable statuses."),
    "excel_export_opened_all_findings": ("Excel: All findings", "Same workbook.", "One row per finding (303): "
                                         "severity, finding, explanation, file, source row, ID, value."),
    "excel_export_opened_payroll_comparison": ("Excel: payroll comparison", "payroll_en.xlsx.",
                                               "Exact decimals; difference and % as numbers."),
    "excel_export_opened_summary": ("Excel: summary sheet", "payroll_en.xlsx.", "Generated time, export status "
                                    "with unresolved items, counts and rules."),
    "excel_export_opened_arabic_rtl": ("Excel: Arabic report", "attendance_ar.xlsx.", "Right-to-left sheets; IDs, "
                                       "dates and file names intact."),
    "excel_export_opened_cleaned_data": ("Excel: cleaned data", "cleaned_register_en.xlsx.", "Cleaned table with "
                                         "source row column."),
    # ---- rc.5 release gates
    "gate_payroll_column_check": ("Payroll - column check (suggested mapping)", "Current + previous payroll, "
                                  "approved overtime, employee master loaded; nothing corrected by hand.",
                                  "'Every payroll column is clear': amounts Basic/Housing/Transport, gross total "
                                  "separate, gross = components verified in 99.4 % of rows, Approved Hours/Amount "
                                  "recognised."),
    "gate_payroll_column_check_panel": ("Column check panel (close-up)", "Same as above.",
                                        "What each column is used for; information lines marked i."),
    "gate_payroll_column_check_needs_confirmation": ("Unsafe mapping: Run refused", "Gross Pay ticked as an amount "
                                                     "together with Basic Salary (the rc.4 suggestion), Run pressed.",
                                                     "No run started; 'Still needed: confirm the column check' and "
                                                     "the reason in the panel - no dialog."),
    "gate_payroll_column_check_confirm_panel": ("Point to confirm", "Same.", "'One pay change is reported "
                                                "twice. Keep only one of them, or confirm.' plus the check box."),
    "gate_payroll_column_check_blocked_panel": ("Conflicting mapping blocked", "Gross Pay also ticked as one of "
                                                "its own components.", "Marked with a cross; no confirmation "
                                                "possible until corrected."),
    "gate_payroll_results": ("Payroll results (suggested mapping)", "Run with the suggested mapping, Employee "
                             "Name required.", "13 errors, 71 to review - identical to the ground truth (84)."),
    "gate_payroll_total_mismatches": ("Gross differs from its components", "Search 'Total mismatch'.",
                                      "Exact differences (e.g. -250.00, 0.01) for the planted employees."),
    "gate_payroll_period_comparison": ("Period comparison", "Results view.", "31 changed amounts with previous, "
                                       "current, difference, % and flag - each value verified in the export."),
    "gate_payroll_saved_workflow_schema_changed": ("Saved workflow on a changed file", "Saved payroll workflow "
                                                   "applied to a file where 'Gross Pay' is now 'Total Pay'.",
                                                   "Run refused: 'saved column Gross Pay is not in the new file "
                                                   "- choose it again' (rc.4 dropped it silently)."),
    "gate_payroll_saved_workflow_schema_changed_panel": ("Changed file - column check", "Same.",
                                                         "Cross-marked line naming the missing column and file."),
    "gate_csv_rejected_message": ("Malformed CSV refused", "e06_broken_quotes.csv (quote opened on line 2, "
                                  "never closed).", "Not imported; the line to fix and what to do (EN/AR)."),
    "gate_csv_rejected_window": ("Malformed CSV - nothing loaded", "Same.", "The file card stays empty: no "
                                 "merged employee table is created."),
    "gate_attendance_daily_issues": ("Attendance - daily layout", "15_attendance_daily_2026-10.xlsx (one row "
                                     "per employee per day, 40 employees).", "24 findings identical to the ground "
                                     "truth: late 11/45, early 11/120, overtime 30/95/360, missing in/out, no "
                                     "punches, off-day work, duplicates, invalid time/date, missing ID."),
    "gate_attendance_daily_results": ("Daily layout - daily table", "Results view.", "One row per employee and "
                                      "day with minutes late / early / overtime."),
    "gate_department_by_branch": ("Department report by branch", "Group by Branch.", "Dammam 197, Jeddah 247, "
                                  "Madinah 151, Riyadh HQ 405 = expected; 1,000 in total."),
    "gate_department_by_manager": ("Department report by manager", "Group by Manager ID.", "33 groups incl. "
                                   "(blank) for top managers; counts identical to the ground truth."),
    "gate_contracts_hijri_results": ("Contracts with Hijri dates", "16_contracts_hijri.xlsx, format Hijri "
                                     "YYYY/MM/DD.", "Converted Gregorian dates and day counts identical to "
                                     "Windows' Umm al-Qura calendar; invalid Hijri dates reported."),
    "installed_selftest_window_payroll": ("Installed program's own window (self-test)", "HRFlow.exe --self-test "
                                          "after installing rc.5: payroll page, two files, column check, Run.",
                                          "Rendered off-screen by the installed executable (no desktop control): "
                                          "result cards and findings of the synthetic payroll."),
    "excel_gate_payroll_column_totals": ("Excel: payroll column totals", "gate_payroll_en.xlsx exported from the "
                                         "app window.", "16,749,000.75 / 16,828,289.375 / 79,288.625 - stored "
                                         "values equal the expected decimals (Excel's General format rounds the "
                                         "display to the column width)."),
    "excel_gate_payroll_period_comparison": ("Excel: period comparison", "Same file.", "All 31 rows verified "
                                             "value by value (previous, current, difference, %, flag)."),
    "excel_gate_payroll_all_findings": ("Excel: payroll findings", "Same file.", "84 findings with exact IDs, "
                                        "rows and amounts."),
    "excel_gate_payroll_period_comparison_arabic": ("Excel: Arabic period comparison", "gate_payroll_ar.xlsx.",
                                                    "Right-to-left sheet, same verified values."),
}


def caption(name: str) -> tuple[str, str, str]:
    base = name[len("arabic_"):] if name.startswith("arabic_") else name
    if base.startswith("pdf_"):
        parts = base.split("_")
        lang = "Arabic" if parts[-2] == "ar" else "English"
        return (f"PDF report ({parts[1]}, {lang}), page {parts[-1][-1]}", "Exported from the app, rendered "
                "independently with PyMuPDF.", "Shaped right-to-left Arabic / readable tables, key figures, "
                "rules and exceptions.")
    t = C.get(base, (base.replace("_", " ").capitalize(), "", ""))
    if name.startswith("arabic_"):
        return ("Arabic — " + t[0], t[1], t[2])
    return t


SECTIONS = [
    ("Release gates (rc.5): payroll column check", [
        "gate_payroll_column_check", "gate_payroll_column_check_panel",
        "gate_payroll_column_check_needs_confirmation", "gate_payroll_column_check_confirm_panel",
        "gate_payroll_column_check_blocked_panel", "gate_payroll_saved_workflow_schema_changed",
        "gate_payroll_saved_workflow_schema_changed_panel", "gate_payroll_results", "gate_payroll_total_mismatches",
        "gate_payroll_period_comparison", "arabic_gate_payroll_column_check_panel",
        "arabic_gate_payroll_column_check_confirm_panel", "arabic_gate_payroll_results",
        "arabic_gate_payroll_period_comparison"]),
    ("Release gates (rc.5): malformed CSV, daily layout, branch/manager, Hijri", [
        "gate_csv_rejected_message", "gate_csv_rejected_window", "gate_attendance_daily_issues",
        "gate_attendance_daily_results", "gate_department_by_branch", "gate_department_by_manager",
        "gate_contracts_hijri_results"]),
    ("Release gates (rc.5): verified payroll export in Microsoft Excel", [
        "excel_gate_payroll_column_totals", "excel_gate_payroll_period_comparison",
        "excel_gate_payroll_all_findings", "excel_gate_payroll_period_comparison_arabic"]),
    ("Release gates (rc.5): installed program", ["installed_selftest_window_payroll"]),
    ("Dashboard", ["dashboard_first_run", "dashboard_after_real_runs"]),
    ("File Inspector", ["inspector_imported_messy_register", "inspector_findings_messy_register",
                        "inspector_duplicate_rows"]),
    ("Employee data cleaning", ["employee_data_cleaning_before_after", "employee_data_cleaned_output",
                                "employee_data_cleaning_issues"]),
    ("Logical validation", ["validation_logical_errors", "validation_error_details"]),
    ("Attendance", ["attendance_configuration", "attendance_findings_overview", "attendance_late_arrivals",
                    "attendance_missing_punches", "attendance_leave_covered_days", "attendance_daily_status_table",
                    "attendance_finding_details"]),
    ("Leave reconciliation", ["leave_reconciliation_results", "leave_records_with_issues"]),
    ("Payroll pre-check", ["payroll_discrepancy_findings", "payroll_salary_discrepancies",
                           "payroll_overtime_mismatches", "payroll_period_comparison"]),
    ("File comparison and month-to-month", ["comparison_changed_records", "comparison_findings",
                                            "monthly_employee_changes", "monthly_missing_not_terminated"]),
    ("Merge files", ["merge_encoding_confirmation", "merge_column_alignment", "merge_duplicates_and_conflicts",
                     "merge_result_all_rows"]),
    ("Contract and document expiration", ["contract_expiration_findings", "contract_expiration_results",
                                          "document_expiration_findings", "document_expiration_results"]),
    ("Department reports", ["department_summary"]),
    ("Export", ["pre_export_review_attendance", "export_success_confirmation"]),
    ("Saved workflow and Quick run", ["saved_workflow_on_dashboard", "quick_run_new_month_result"]),
    ("Errors handled", ["error_message_1", "error_message_2"]),
    ("Exports opened in Microsoft Excel", [n for n in C if n.startswith("excel_export")]),
]


def main() -> None:
    files = {p.stem for p in EV.glob("*.png")}
    used: set[str] = set()
    sections = []
    for title, names in SECTIONS:
        items = [n for n in names if n in files]
        used |= set(items)
        sections.append((title, items))
    pdfs = sorted(n for n in files if n.startswith("pdf_"))
    used |= set(pdfs)
    sections.append(("PDF reports (rendered)", pdfs))
    ar = sorted(n for n in files if n.startswith("arabic_"))
    used |= set(ar)
    sections.append(("Arabic (right-to-left) screens", ar))
    rest = sorted(files - used)
    if rest:
        sections.append(("Other", rest))

    md = ["# HRFlow 1.1 — QA evidence gallery (rc.4 campaign + rc.5 release gates)", "",
          "Genuine screenshots of the running HRFlow application (its own `MainWindow`, real file loading, real",
          "Run and Export) processing the **synthetic** company *Horizon Operations Group*; Excel images are the",
          "exported workbooks opened read-only in Microsoft Excel (account name masked); PDF images are the",
          "exported PDFs rendered with PyMuPDF. Open `index.html` for the same gallery with larger images.", ""]
    for title, items in sections:
        if not items:
            continue
        md += [f"## {title}", ""]
        for n in items:
            t, scen, exp = caption(n)
            md += [f"### {t}", f"*Input:* {scen}  ", f"*Expected / shown:* {exp}", "", f"![{t}]({n}.png)", ""]
    (EV / "GALLERY.md").write_text("\n".join(md), "utf-8")

    css = """
:root{--bg:#0b0b10;--card:#16161e;--line:#2a2a36;--text:#ececf1;--muted:#a0a0b2;--accent:#7b5cfa}
@media (prefers-color-scheme: light){:root{--bg:#f5f5f9;--card:#fff;--line:#e1e1ea;--text:#16161e;--muted:#5d5d70}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 Segoe UI,system-ui,sans-serif}
header{padding:28px 16px 8px;max-width:1280px;margin:auto}h1{margin:0 0 6px;font-size:26px}
header p{color:var(--muted);margin:0;max-width:900px}nav{max-width:1280px;margin:12px auto;padding:0 16px;
display:flex;flex-wrap:wrap;gap:8px}nav a{color:var(--text);text-decoration:none;border:1px solid var(--line);
border-radius:999px;padding:4px 12px;font-size:13px}nav a:hover{border-color:var(--accent)}
main{max-width:1280px;margin:auto;padding:0 16px 40px}h2{margin:32px 0 12px;font-size:20px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(380px,1fr));gap:16px}
figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
figure img{width:100%;display:block;border-bottom:1px solid var(--line);cursor:zoom-in}
figcaption{padding:10px 12px}figcaption b{display:block;margin-bottom:4px}figcaption span{display:block;
color:var(--muted);font-size:13px}.tag{color:var(--accent);font-weight:600}
@media (max-width:640px){.grid{grid-template-columns:1fr}}
"""
    out = ["<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' "
           "content='width=device-width,initial-scale=1'><title>HRFlow QA Evidence</title>"
           f"<style>{css}</style></head><body><header><h1>HRFlow 1.1 — QA evidence gallery</h1><p>Genuine "
           "screenshots of the running application processing the <b>synthetic</b> company Horizon Operations "
           "Group (1,000 fictional employees). Each card states the input scenario and what the screen shows. "
           "Excel images: exported workbooks opened in Microsoft Excel (account name masked). PDF images: "
           "exported reports rendered independently. Click an image to open it full size.</p></header><nav>"]
    for i, (title, items) in enumerate(sections):
        if items:
            out.append(f"<a href='#s{i}'>{html.escape(title)} ({len(items)})</a>")
    out.append("</nav><main>")
    for i, (title, items) in enumerate(sections):
        if not items:
            continue
        out.append(f"<h2 id='s{i}'>{html.escape(title)}</h2><div class='grid'>")
        for n in items:
            t, scen, exp = caption(n)
            out.append(f"<figure><a href='{n}.png' target='_blank'><img loading='lazy' src='{n}.png' "
                       f"alt='{html.escape(t)}'></a><figcaption><b>{html.escape(t)}</b>"
                       f"<span><span class='tag'>Input</span> {html.escape(scen)}</span>"
                       f"<span><span class='tag'>Shows</span> {html.escape(exp)}</span></figcaption></figure>")
        out.append("</div>")
    out.append("</main></body></html>")
    (EV / "index.html").write_text("".join(out), "utf-8")
    print("gallery:", sum(len(i) for _t, i in sections), "images")


if __name__ == "__main__":
    main()
