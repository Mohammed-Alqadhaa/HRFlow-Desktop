# HRFlow 1.1 — QA evidence gallery (rc.4 campaign + rc.5 release gates)

Genuine screenshots of the running HRFlow application (its own `MainWindow`, real file loading, real
Run and Export) processing the **synthetic** company *Horizon Operations Group*; Excel images are the
exported workbooks opened read-only in Microsoft Excel (account name masked); PDF images are the
exported PDFs rendered with PyMuPDF. Open `index.html` for the same gallery with larger images.

## Release gates (rc.5): payroll column check

### Payroll - column check (suggested mapping)
*Input:* Current + previous payroll, approved overtime, employee master loaded; nothing corrected by hand.  
*Expected / shown:* 'Every payroll column is clear': amounts Basic/Housing/Transport, gross total separate, gross = components verified in 99.4 % of rows, Approved Hours/Amount recognised.

![Payroll - column check (suggested mapping)](gate_payroll_column_check.png)

### Column check panel (close-up)
*Input:* Same as above.  
*Expected / shown:* What each column is used for; information lines marked i.

![Column check panel (close-up)](gate_payroll_column_check_panel.png)

### Unsafe mapping: Run refused
*Input:* Gross Pay ticked as an amount together with Basic Salary (the rc.4 suggestion), Run pressed.  
*Expected / shown:* No run started; 'Still needed: confirm the column check' and the reason in the panel - no dialog.

![Unsafe mapping: Run refused](gate_payroll_column_check_needs_confirmation.png)

### Point to confirm
*Input:* Same.  
*Expected / shown:* 'One pay change is reported twice. Keep only one of them, or confirm.' plus the check box.

![Point to confirm](gate_payroll_column_check_confirm_panel.png)

### Conflicting mapping blocked
*Input:* Gross Pay also ticked as one of its own components.  
*Expected / shown:* Marked with a cross; no confirmation possible until corrected.

![Conflicting mapping blocked](gate_payroll_column_check_blocked_panel.png)

### Saved workflow on a changed file
*Input:* Saved payroll workflow applied to a file where 'Gross Pay' is now 'Total Pay'.  
*Expected / shown:* Run refused: 'saved column Gross Pay is not in the new file - choose it again' (rc.4 dropped it silently).

![Saved workflow on a changed file](gate_payroll_saved_workflow_schema_changed.png)

### Changed file - column check
*Input:* Same.  
*Expected / shown:* Cross-marked line naming the missing column and file.

![Changed file - column check](gate_payroll_saved_workflow_schema_changed_panel.png)

### Payroll results (suggested mapping)
*Input:* Run with the suggested mapping, Employee Name required.  
*Expected / shown:* 13 errors, 71 to review - identical to the ground truth (84).

![Payroll results (suggested mapping)](gate_payroll_results.png)

### Gross differs from its components
*Input:* Search 'Total mismatch'.  
*Expected / shown:* Exact differences (e.g. -250.00, 0.01) for the planted employees.

![Gross differs from its components](gate_payroll_total_mismatches.png)

### Period comparison
*Input:* Results view.  
*Expected / shown:* 31 changed amounts with previous, current, difference, % and flag - each value verified in the export.

![Period comparison](gate_payroll_period_comparison.png)

### Arabic — Column check panel (close-up)
*Input:* Same as above.  
*Expected / shown:* What each column is used for; information lines marked i.

![Arabic — Column check panel (close-up)](arabic_gate_payroll_column_check_panel.png)

### Arabic — Point to confirm
*Input:* Same.  
*Expected / shown:* 'One pay change is reported twice. Keep only one of them, or confirm.' plus the check box.

![Arabic — Point to confirm](arabic_gate_payroll_column_check_confirm_panel.png)

### Arabic — Payroll results (suggested mapping)
*Input:* Run with the suggested mapping, Employee Name required.  
*Expected / shown:* 13 errors, 71 to review - identical to the ground truth (84).

![Arabic — Payroll results (suggested mapping)](arabic_gate_payroll_results.png)

### Arabic — Period comparison
*Input:* Results view.  
*Expected / shown:* 31 changed amounts with previous, current, difference, % and flag - each value verified in the export.

![Arabic — Period comparison](arabic_gate_payroll_period_comparison.png)

## Release gates (rc.5): malformed CSV, daily layout, branch/manager, Hijri

### Malformed CSV refused
*Input:* e06_broken_quotes.csv (quote opened on line 2, never closed).  
*Expected / shown:* Not imported; the line to fix and what to do (EN/AR).

![Malformed CSV refused](gate_csv_rejected_message.png)

### Malformed CSV - nothing loaded
*Input:* Same.  
*Expected / shown:* The file card stays empty: no merged employee table is created.

![Malformed CSV - nothing loaded](gate_csv_rejected_window.png)

### Attendance - daily layout
*Input:* 15_attendance_daily_2026-10.xlsx (one row per employee per day, 40 employees).  
*Expected / shown:* 24 findings identical to the ground truth: late 11/45, early 11/120, overtime 30/95/360, missing in/out, no punches, off-day work, duplicates, invalid time/date, missing ID.

![Attendance - daily layout](gate_attendance_daily_issues.png)

### Daily layout - daily table
*Input:* Results view.  
*Expected / shown:* One row per employee and day with minutes late / early / overtime.

![Daily layout - daily table](gate_attendance_daily_results.png)

### Department report by branch
*Input:* Group by Branch.  
*Expected / shown:* Dammam 197, Jeddah 247, Madinah 151, Riyadh HQ 405 = expected; 1,000 in total.

![Department report by branch](gate_department_by_branch.png)

### Department report by manager
*Input:* Group by Manager ID.  
*Expected / shown:* 33 groups incl. (blank) for top managers; counts identical to the ground truth.

![Department report by manager](gate_department_by_manager.png)

### Contracts with Hijri dates
*Input:* 16_contracts_hijri.xlsx, format Hijri YYYY/MM/DD.  
*Expected / shown:* Converted Gregorian dates and day counts identical to Windows' Umm al-Qura calendar; invalid Hijri dates reported.

![Contracts with Hijri dates](gate_contracts_hijri_results.png)

## Release gates (rc.5): verified payroll export in Microsoft Excel

### Excel: payroll column totals
*Input:* gate_payroll_en.xlsx exported from the app window.  
*Expected / shown:* 16,749,000.75 / 16,828,289.375 / 79,288.625 - stored values equal the expected decimals (Excel's General format rounds the display to the column width).

![Excel: payroll column totals](excel_gate_payroll_column_totals.png)

### Excel: period comparison
*Input:* Same file.  
*Expected / shown:* All 31 rows verified value by value (previous, current, difference, %, flag).

![Excel: period comparison](excel_gate_payroll_period_comparison.png)

### Excel: payroll findings
*Input:* Same file.  
*Expected / shown:* 84 findings with exact IDs, rows and amounts.

![Excel: payroll findings](excel_gate_payroll_all_findings.png)

### Excel: Arabic period comparison
*Input:* gate_payroll_ar.xlsx.  
*Expected / shown:* Right-to-left sheet, same verified values.

![Excel: Arabic period comparison](excel_gate_payroll_period_comparison_arabic.png)

## Release gates (rc.5): installed program

### Installed program's own window (self-test)
*Input:* HRFlow.exe --self-test after installing rc.5: payroll page, two files, column check, Run.  
*Expected / shown:* Rendered off-screen by the installed executable (no desktop control): result cards and findings of the synthetic payroll.

![Installed program's own window (self-test)](installed_selftest_window_payroll.png)

## Dashboard

### Dashboard before any run
*Input:* Fresh profile, no history.  
*Expected / shown:* Zeros and “No runs yet” — no sample or invented figures.

![Dashboard before any run](dashboard_first_run.png)

### Dashboard after the runs
*Input:* 12 task runs above.  
*Expected / shown:* Open items 301 = errors + to review of the latest run of each task (tooltip lists them); errors 68 in 8 runs; expiring 16 (+44 expired).

![Dashboard after the runs](dashboard_after_real_runs.png)

## File Inspector

### Imported messy employee register
*Input:* 11_employee_register_messy.xlsx: 2 title rows, 3 empty rows, 205 data rows × 12 columns.  
*Expected / shown:* Title rows skipped; 205 rows × 12 columns shown in the Data view.

![Imported messy employee register](inspector_imported_messy_register.png)

### File Inspector findings
*Input:* Same file, Run.  
*Expected / shown:* 3 empty rows, 2 exact duplicates, 8 duplicate-ID rows, 2 missing IDs, invalid date/number, mixed date formats.

![File Inspector findings](inspector_findings_messy_register.png)

### Duplicate rows filtered
*Input:* Search “Duplicate row”.  
*Expected / shown:* Rows 207 and 208 point at their originals (rows 65 and 66).

![Duplicate rows filtered](inspector_duplicate_rows.png)

## Employee data cleaning

### Cleaning — before/after change log
*Input:* Clean with `HR Dept = Human Resources`.  
*Expected / shown:* 830 logged changes (trimmed names, Arabic digits → 0-9, dates → ISO, 12,500 → 12500, mapped department); each row shows old and new value.

![Cleaning — before/after change log](employee_data_cleaning_before_after.png)

### Cleaned data
*Input:* Results view.  
*Expected / shown:* 202 rows = 205 − 3 empty rows; missing IDs left blank, duplicates kept.

![Cleaned data](employee_data_cleaned_output.png)

### Cleaning — issues that were NOT changed
*Input:* Issues view.  
*Expected / shown:* Missing IDs, same ID with different names, same name with different IDs, department spelling variant, invalid values — reported, not altered.

![Cleaning — issues that were NOT changed](employee_data_cleaning_issues.png)

## Logical validation

### Logical validation
*Input:* Ranges `Basic Salary: 3000..60000`, reference date 2026-11-01.  
*Expected / shown:* Negative salary/hours, end before start, termination before hire, terminated without date, ages 11 and 96, 26 h/day, out-of-range pay.

![Logical validation](validation_logical_errors.png)

### Error details panel
*Input:* Error filter, first row selected.  
*Expected / shown:* Row, column, value and explanation of the selected error.

![Error details panel](validation_error_details.png)

## Attendance

### Attendance — files and policy
*Input:* Punch log (39,036 rows), shift schedule, leave requests, employee master. Sun–Thu, 08:00–17:00, grace 10/10, holiday 2026-10-22.  
*Expected / shown:* All four inputs loaded; options set explicitly (no assumed labour rules).

![Attendance — files and policy](attendance_configuration.png)

### Attendance — result cards
*Input:* October 2026, 1,000 employees.  
*Expected / shown:* 12 errors, 72 to review, 128 rule warnings — identical to the independent ground truth (303 findings).

![Attendance — result cards](attendance_findings_overview.png)

### Late arrivals
*Input:* Search “Late arrival”.  
*Expected / shown:* 46 late arrivals, each with employee ID, date and exact minutes (e.g. 08:11 = 11 min; night shift 22:30 = 30 min).

![Late arrivals](attendance_late_arrivals.png)

### Missing punches
*Input:* Search “Missing check-out”.  
*Expected / shown:* 21 missing check-outs (18 day + 3 night shift) — review, not absence.

![Missing punches](attendance_missing_punches.png)

### Days covered by approved leave
*Input:* Search “Covered by leave”.  
*Expected / shown:* 91 working days without punches covered by approved / معتمدة leave; rejected and pending leave do not cover.

![Days covered by approved leave](attendance_leave_covered_days.png)

### Daily attendance table
*Input:* Results → Daily attendance, search “Late arrival”.  
*Expected / shown:* Readable status words (fixed QA-D03) and search on the displayed text (fixed QA-D10).

![Daily attendance table](attendance_daily_status_table.png)

### Finding details
*Input:* A selected finding.  
*Expected / shown:* Source row in the punch file, employee, date, explanation.

![Finding details](attendance_finding_details.png)

## Leave reconciliation

### Leave reconciliation
*Input:* Leave + attendance + master.  
*Expected / shown:* Duplicate, overlap, status conflict, unknown status, unknown employees, end before start, before hire, after termination, attendance during leave.

![Leave reconciliation](leave_reconciliation_results.png)

### Leave records table
*Input:* Results view.  
*Expected / shown:* Every leave row with approval status and its issues (readable titles).

![Leave records table](leave_records_with_issues.png)

## Payroll pre-check

### Payroll pre-check
*Input:* October vs September, approved overtime, master.  
*Expected / shown:* 13 errors and 71 to review — matches the ground truth exactly.

![Payroll pre-check](payroll_discrepancy_findings.png)

### Salary changes above threshold
*Input:* Search “Unexpected change”.  
*Expected / shown:* 20 changes ≥ 10 % with exact differences; +9.995 % not flagged.

![Salary changes above threshold](payroll_salary_discrepancies.png)

### Overtime vs approval
*Input:* Search “Overtime mismatch”.  
*Expected / shown:* Paid overtime that differs from the approved file (hours and amounts).

![Overtime vs approval](payroll_overtime_mismatches.png)

### Period comparison table
*Input:* Results → Period comparison.  
*Expected / shown:* Previous, current, difference, % and Flagged; 000465 10.00 % → No (QA-D01).

![Period comparison table](payroll_period_comparison.png)

## File comparison and month-to-month

### File comparison — changed cells
*Input:* Sep vs Oct snapshots, shuffled rows and different column order.  
*Expected / shown:* 45 changed cells (key, column, old, new); no false differences from order or formatting.

![File comparison — changed cells](comparison_changed_records.png)

### File comparison — findings
*Input:* Issues view.  
*Expected / shown:* Only the duplicated key 000033 — not reported as removed (QA-D02).

![File comparison — findings](comparison_findings.png)

### Month-to-month changes
*Input:* Sep → Oct.  
*Expected / shown:* New employees, transfers, title, salary (with difference) and status changes.

![Month-to-month changes](monthly_employee_changes.png)

### Missing ≠ terminated
*Input:* Search “Missing employee”.  
*Expected / shown:* Missing employees are “please review”, never assumed terminated.

![Missing ≠ terminated](monthly_missing_not_terminated.png)

## Merge files

### Encoding confirmation
*Input:* Dammam branch CSV in Windows-1256.  
*Expected / shown:* HRFlow asks instead of guessing; previews show cp1256 is correct.

![Encoding confirmation](merge_encoding_confirmation.png)

### Merge — column alignment
*Input:* English CSV, Arabic-header Excel, abbreviated CSV.  
*Expected / shown:* `الرقم الوظيفي`, `Emp No` → Employee ID; `الراتب الأساسي`, `Salary` → Basic Salary; editable before running.

![Merge — column alignment](merge_column_alignment.png)

### Merge — duplicates and conflicts
*Input:* Key Employee ID.  
*Expected / shown:* 4 duplicate keys, 2 with conflicting salary; nothing overwritten.

![Merge — duplicates and conflicts](merge_duplicates_and_conflicts.png)

### Merge — result
*Input:* Results view.  
*Expected / shown:* All 104 rows kept with Source file / Source row.

![Merge — result](merge_result_all_rows.png)

## Contract and document expiration

### Contract expiration
*Input:* Reference date 2026-11-01, windows 30/60/90.  
*Expected / shown:* Expired, expiring (exclusive bands), missing, invalid, ambiguous, end before start.

![Contract expiration](contract_expiration_findings.png)

### Contract expiry table
*Input:* Results view.  
*Expected / shown:* Days remaining and status per employee; today = within 30, −1 = expired.

![Contract expiry table](contract_expiration_results.png)

### Document expiration
*Input:* Iqama, passport (window 180), work permit, licence.  
*Expected / shown:* Expired / expiring per type, missing and invalid dates, duplicate document.

![Document expiration](document_expiration_findings.png)

### Document expiry table
*Input:* Results view.  
*Expected / shown:* One row per document with days remaining; no claim of government verification.

![Document expiry table](document_expiration_results.png)

## Department reports

### Department summary
*Input:* Group by Department.  
*Expected / shown:* Totals per department add up to 1,000; 5 employees without a department appear as (blank).

![Department summary](department_summary.png)

## Export

### Pre-export review
*Input:* Export → review.  
*Expected / shown:* Input/output counts, unresolved items stated, rules applied, format choice.

![Pre-export review](pre_export_review_attendance.png)

### Export confirmation
*Input:* Excel export finished.  
*Expected / shown:* “Saved … — 12 errors and 72 items to review are listed in the report”, Open folder.

![Export confirmation](export_success_confirmation.png)

## Saved workflow and Quick run

### Saved workflow
*Input:* Payroll set-up saved as a workflow, app reopened.  
*Expected / shown:* Quick run lists “Monthly payroll pre-check”.

![Saved workflow](saved_workflow_on_dashboard.png)

### Quick run on a new month
*Input:* Quick run with a ‘November’ file.  
*Expected / shown:* 86 findings — identical to a manual run with the same settings.

![Quick run on a new month](quick_run_new_month_result.png)

## Errors handled

### Password-protected workbook
*Input:* Encrypted .xlsx (Excel password).  
*Expected / shown:* Clear message telling how to fix it (QA-D08).

![Password-protected workbook](error_message_1.png)

### Not an Excel file
*Input:* Text file renamed .xlsx.  
*Expected / shown:* Refused with a clear message; app keeps working.

![Not an Excel file](error_message_2.png)

## Exports opened in Microsoft Excel

### Excel: Daily attendance
*Input:* attendance_en.xlsx opened read-only in Microsoft Excel.  
*Expected / shown:* IDs keep leading zeros, frozen header, filters, readable statuses.

![Excel: Daily attendance](excel_export_opened_daily_attendance.png)

### Excel: All findings
*Input:* Same workbook.  
*Expected / shown:* One row per finding (303): severity, finding, explanation, file, source row, ID, value.

![Excel: All findings](excel_export_opened_all_findings.png)

### Excel: payroll comparison
*Input:* payroll_en.xlsx.  
*Expected / shown:* Exact decimals; difference and % as numbers.

![Excel: payroll comparison](excel_export_opened_payroll_comparison.png)

### Excel: summary sheet
*Input:* payroll_en.xlsx.  
*Expected / shown:* Generated time, export status with unresolved items, counts and rules.

![Excel: summary sheet](excel_export_opened_summary.png)

### Excel: Arabic report
*Input:* attendance_ar.xlsx.  
*Expected / shown:* Right-to-left sheets; IDs, dates and file names intact.

![Excel: Arabic report](excel_export_opened_arabic_rtl.png)

### Excel: cleaned data
*Input:* cleaned_register_en.xlsx.  
*Expected / shown:* Cleaned table with source row column.

![Excel: cleaned data](excel_export_opened_cleaned_data.png)

## PDF reports (rendered)

### PDF report (attendance, Arabic), page 1
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (attendance, Arabic), page 1](pdf_attendance_ar_page1.png)

### PDF report (attendance, Arabic), page 2
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (attendance, Arabic), page 2](pdf_attendance_ar_page2.png)

### PDF report (attendance, English), page 1
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (attendance, English), page 1](pdf_attendance_en_page1.png)

### PDF report (attendance, English), page 2
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (attendance, English), page 2](pdf_attendance_en_page2.png)

### PDF report (contracts, Arabic), page 1
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (contracts, Arabic), page 1](pdf_contracts_ar_page1.png)

### PDF report (contracts, Arabic), page 2
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (contracts, Arabic), page 2](pdf_contracts_ar_page2.png)

### PDF report (contracts, English), page 1
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (contracts, English), page 1](pdf_contracts_en_page1.png)

### PDF report (contracts, English), page 2
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (contracts, English), page 2](pdf_contracts_en_page2.png)

### PDF report (payroll, Arabic), page 1
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (payroll, Arabic), page 1](pdf_payroll_ar_page1.png)

### PDF report (payroll, Arabic), page 2
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (payroll, Arabic), page 2](pdf_payroll_ar_page2.png)

### PDF report (payroll, English), page 1
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (payroll, English), page 1](pdf_payroll_en_page1.png)

### PDF report (payroll, English), page 2
*Input:* Exported from the app, rendered independently with PyMuPDF.  
*Expected / shown:* Shaped right-to-left Arabic / readable tables, key figures, rules and exceptions.

![PDF report (payroll, English), page 2](pdf_payroll_en_page2.png)

## Arabic (right-to-left) screens

### Arabic — Attendance — files and policy
*Input:* Punch log (39,036 rows), shift schedule, leave requests, employee master. Sun–Thu, 08:00–17:00, grace 10/10, holiday 2026-10-22.  
*Expected / shown:* All four inputs loaded; options set explicitly (no assumed labour rules).

![Arabic — Attendance — files and policy](arabic_attendance_configuration.png)

### Arabic — Daily attendance table
*Input:* Results → Daily attendance, search “Late arrival”.  
*Expected / shown:* Readable status words (fixed QA-D03) and search on the displayed text (fixed QA-D10).

![Arabic — Daily attendance table](arabic_attendance_daily_status_table.png)

### Arabic — Finding details
*Input:* A selected finding.  
*Expected / shown:* Source row in the punch file, employee, date, explanation.

![Arabic — Finding details](arabic_attendance_finding_details.png)

### Arabic — Attendance — result cards
*Input:* October 2026, 1,000 employees.  
*Expected / shown:* 12 errors, 72 to review, 128 rule warnings — identical to the independent ground truth (303 findings).

![Arabic — Attendance — result cards](arabic_attendance_findings_overview.png)

### Arabic — Late arrivals
*Input:* Search “Late arrival”.  
*Expected / shown:* 46 late arrivals, each with employee ID, date and exact minutes (e.g. 08:11 = 11 min; night shift 22:30 = 30 min).

![Arabic — Late arrivals](arabic_attendance_late_arrivals.png)

### Arabic — Days covered by approved leave
*Input:* Search “Covered by leave”.  
*Expected / shown:* 91 working days without punches covered by approved / معتمدة leave; rejected and pending leave do not cover.

![Arabic — Days covered by approved leave](arabic_attendance_leave_covered_days.png)

### Arabic — Missing punches
*Input:* Search “Missing check-out”.  
*Expected / shown:* 21 missing check-outs (18 day + 3 night shift) — review, not absence.

![Arabic — Missing punches](arabic_attendance_missing_punches.png)

### Arabic — File comparison — changed cells
*Input:* Sep vs Oct snapshots, shuffled rows and different column order.  
*Expected / shown:* 45 changed cells (key, column, old, new); no false differences from order or formatting.

![Arabic — File comparison — changed cells](arabic_comparison_changed_records.png)

### Arabic — File comparison — findings
*Input:* Issues view.  
*Expected / shown:* Only the duplicated key 000033 — not reported as removed (QA-D02).

![Arabic — File comparison — findings](arabic_comparison_findings.png)

### Arabic — Contract expiration
*Input:* Reference date 2026-11-01, windows 30/60/90.  
*Expected / shown:* Expired, expiring (exclusive bands), missing, invalid, ambiguous, end before start.

![Arabic — Contract expiration](arabic_contract_expiration_findings.png)

### Arabic — Contract expiry table
*Input:* Results view.  
*Expected / shown:* Days remaining and status per employee; today = within 30, −1 = expired.

![Arabic — Contract expiry table](arabic_contract_expiration_results.png)

### Arabic — Dashboard after the runs
*Input:* 12 task runs above.  
*Expected / shown:* Open items 301 = errors + to review of the latest run of each task (tooltip lists them); errors 68 in 8 runs; expiring 16 (+44 expired).

![Arabic — Dashboard after the runs](arabic_dashboard_after_real_runs.png)

### Arabic — Dashboard before any run
*Input:* Fresh profile, no history.  
*Expected / shown:* Zeros and “No runs yet” — no sample or invented figures.

![Arabic — Dashboard before any run](arabic_dashboard_first_run.png)

### Arabic — Department summary
*Input:* Group by Department.  
*Expected / shown:* Totals per department add up to 1,000; 5 employees without a department appear as (blank).

![Arabic — Department summary](arabic_department_summary.png)

### Arabic — Document expiration
*Input:* Iqama, passport (window 180), work permit, licence.  
*Expected / shown:* Expired / expiring per type, missing and invalid dates, duplicate document.

![Arabic — Document expiration](arabic_document_expiration_findings.png)

### Arabic — Document expiry table
*Input:* Results view.  
*Expected / shown:* One row per document with days remaining; no claim of government verification.

![Arabic — Document expiry table](arabic_document_expiration_results.png)

### Arabic — Cleaned data
*Input:* Results view.  
*Expected / shown:* 202 rows = 205 − 3 empty rows; missing IDs left blank, duplicates kept.

![Arabic — Cleaned data](arabic_employee_data_cleaned_output.png)

### Arabic — Cleaning — before/after change log
*Input:* Clean with `HR Dept = Human Resources`.  
*Expected / shown:* 830 logged changes (trimmed names, Arabic digits → 0-9, dates → ISO, 12,500 → 12500, mapped department); each row shows old and new value.

![Arabic — Cleaning — before/after change log](arabic_employee_data_cleaning_before_after.png)

### Arabic — Cleaning — issues that were NOT changed
*Input:* Issues view.  
*Expected / shown:* Missing IDs, same ID with different names, same name with different IDs, department spelling variant, invalid values — reported, not altered.

![Arabic — Cleaning — issues that were NOT changed](arabic_employee_data_cleaning_issues.png)

### Arabic — Export confirmation
*Input:* Excel export finished.  
*Expected / shown:* “Saved … — 12 errors and 72 items to review are listed in the report”, Open folder.

![Arabic — Export confirmation](arabic_export_success_confirmation.png)

### Arabic — Payroll - column check (suggested mapping)
*Input:* Current + previous payroll, approved overtime, employee master loaded; nothing corrected by hand.  
*Expected / shown:* 'Every payroll column is clear': amounts Basic/Housing/Transport, gross total separate, gross = components verified in 99.4 % of rows, Approved Hours/Amount recognised.

![Arabic — Payroll - column check (suggested mapping)](arabic_gate_payroll_column_check.png)

### Arabic — Conflicting mapping blocked
*Input:* Gross Pay also ticked as one of its own components.  
*Expected / shown:* Marked with a cross; no confirmation possible until corrected.

![Arabic — Conflicting mapping blocked](arabic_gate_payroll_column_check_blocked_panel.png)

### Arabic — Point to confirm
*Input:* Same.  
*Expected / shown:* 'One pay change is reported twice. Keep only one of them, or confirm.' plus the check box.

![Arabic — Point to confirm](arabic_gate_payroll_column_check_confirm_panel.png)

### Arabic — Unsafe mapping: Run refused
*Input:* Gross Pay ticked as an amount together with Basic Salary (the rc.4 suggestion), Run pressed.  
*Expected / shown:* No run started; 'Still needed: confirm the column check' and the reason in the panel - no dialog.

![Arabic — Unsafe mapping: Run refused](arabic_gate_payroll_column_check_needs_confirmation.png)

### Arabic — Column check panel (close-up)
*Input:* Same as above.  
*Expected / shown:* What each column is used for; information lines marked i.

![Arabic — Column check panel (close-up)](arabic_gate_payroll_column_check_panel.png)

### Arabic — Period comparison
*Input:* Results view.  
*Expected / shown:* 31 changed amounts with previous, current, difference, % and flag - each value verified in the export.

![Arabic — Period comparison](arabic_gate_payroll_period_comparison.png)

### Arabic — Payroll results (suggested mapping)
*Input:* Run with the suggested mapping, Employee Name required.  
*Expected / shown:* 13 errors, 71 to review - identical to the ground truth (84).

![Arabic — Payroll results (suggested mapping)](arabic_gate_payroll_results.png)

### Arabic — Gross differs from its components
*Input:* Search 'Total mismatch'.  
*Expected / shown:* Exact differences (e.g. -250.00, 0.01) for the planted employees.

![Arabic — Gross differs from its components](arabic_gate_payroll_total_mismatches.png)

### Arabic — Duplicate rows filtered
*Input:* Search “Duplicate row”.  
*Expected / shown:* Rows 207 and 208 point at their originals (rows 65 and 66).

![Arabic — Duplicate rows filtered](arabic_inspector_duplicate_rows.png)

### Arabic — File Inspector findings
*Input:* Same file, Run.  
*Expected / shown:* 3 empty rows, 2 exact duplicates, 8 duplicate-ID rows, 2 missing IDs, invalid date/number, mixed date formats.

![Arabic — File Inspector findings](arabic_inspector_findings_messy_register.png)

### Arabic — Imported messy employee register
*Input:* 11_employee_register_messy.xlsx: 2 title rows, 3 empty rows, 205 data rows × 12 columns.  
*Expected / shown:* Title rows skipped; 205 rows × 12 columns shown in the Data view.

![Arabic — Imported messy employee register](arabic_inspector_imported_messy_register.png)

### Arabic — Leave reconciliation
*Input:* Leave + attendance + master.  
*Expected / shown:* Duplicate, overlap, status conflict, unknown status, unknown employees, end before start, before hire, after termination, attendance during leave.

![Arabic — Leave reconciliation](arabic_leave_reconciliation_results.png)

### Arabic — Leave records table
*Input:* Results view.  
*Expected / shown:* Every leave row with approval status and its issues (readable titles).

![Arabic — Leave records table](arabic_leave_records_with_issues.png)

### Arabic — Merge — column alignment
*Input:* English CSV, Arabic-header Excel, abbreviated CSV.  
*Expected / shown:* `الرقم الوظيفي`, `Emp No` → Employee ID; `الراتب الأساسي`, `Salary` → Basic Salary; editable before running.

![Arabic — Merge — column alignment](arabic_merge_column_alignment.png)

### Arabic — Merge — duplicates and conflicts
*Input:* Key Employee ID.  
*Expected / shown:* 4 duplicate keys, 2 with conflicting salary; nothing overwritten.

![Arabic — Merge — duplicates and conflicts](arabic_merge_duplicates_and_conflicts.png)

### Arabic — Encoding confirmation
*Input:* Dammam branch CSV in Windows-1256.  
*Expected / shown:* HRFlow asks instead of guessing; previews show cp1256 is correct.

![Arabic — Encoding confirmation](arabic_merge_encoding_confirmation.png)

### Arabic — Merge — result
*Input:* Results view.  
*Expected / shown:* All 104 rows kept with Source file / Source row.

![Arabic — Merge — result](arabic_merge_result_all_rows.png)

### Arabic — Month-to-month changes
*Input:* Sep → Oct.  
*Expected / shown:* New employees, transfers, title, salary (with difference) and status changes.

![Arabic — Month-to-month changes](arabic_monthly_employee_changes.png)

### Arabic — Missing ≠ terminated
*Input:* Search “Missing employee”.  
*Expected / shown:* Missing employees are “please review”, never assumed terminated.

![Arabic — Missing ≠ terminated](arabic_monthly_missing_not_terminated.png)

### Arabic — Payroll pre-check
*Input:* October vs September, approved overtime, master.  
*Expected / shown:* 13 errors and 71 to review — matches the ground truth exactly.

![Arabic — Payroll pre-check](arabic_payroll_discrepancy_findings.png)

### Arabic — Overtime vs approval
*Input:* Search “Overtime mismatch”.  
*Expected / shown:* Paid overtime that differs from the approved file (hours and amounts).

![Arabic — Overtime vs approval](arabic_payroll_overtime_mismatches.png)

### Arabic — Period comparison table
*Input:* Results → Period comparison.  
*Expected / shown:* Previous, current, difference, % and Flagged; 000465 10.00 % → No (QA-D01).

![Arabic — Period comparison table](arabic_payroll_period_comparison.png)

### Arabic — Salary changes above threshold
*Input:* Search “Unexpected change”.  
*Expected / shown:* 20 changes ≥ 10 % with exact differences; +9.995 % not flagged.

![Arabic — Salary changes above threshold](arabic_payroll_salary_discrepancies.png)

### Arabic — Pre-export review
*Input:* Export → review.  
*Expected / shown:* Input/output counts, unresolved items stated, rules applied, format choice.

![Arabic — Pre-export review](arabic_pre_export_review_attendance.png)

### Arabic — Error details panel
*Input:* Error filter, first row selected.  
*Expected / shown:* Row, column, value and explanation of the selected error.

![Arabic — Error details panel](arabic_validation_error_details.png)

### Arabic — Logical validation
*Input:* Ranges `Basic Salary: 3000..60000`, reference date 2026-11-01.  
*Expected / shown:* Negative salary/hours, end before start, termination before hire, terminated without date, ages 11 and 96, 26 h/day, out-of-range pay.

![Arabic — Logical validation](arabic_validation_logical_errors.png)
