# HRFlow 1.1 — QA defect log

Campaigns: real-world QA of `v1.1.0-rc.3` on branch `qa/v1.1-rc4` (QA-D01 … D13, fixed in rc.4) and the
release-gate review of `v1.1.0-rc.4` on branch `qa/final-release-gates` (QA-D14 … D20, fixed in rc.5),
November 2026. All data synthetic.
Every defect was reproduced, fixed in the implementation (no test was deleted, skipped or weakened),
covered by a regression test, re-run end to end and re-checked with the full suite.

Severity scale: **High** — wrong HR conclusion or the app stops working for the user; **Medium** — misleading
output or a workflow that cannot be completed; **Low** — presentation or wording that can confuse.

| ID | Workflow | Severity | Summary | Status |
|---|---|---|---|---|
| QA-D01 | Payroll pre-check | Medium | Change % rounded *before* the threshold test → +9.995 % flagged at a 10 % threshold | Fixed |
| QA-D02 | Compare / Month-to-month | **High** | An ID listed twice in one file made the other file's record “added/removed”; month-to-month called the employee *missing* | Fixed |
| QA-D03 | Attendance, Leave, all exports | **High** | Status / issue columns showed raw message templates (“Arrived at {time} on {date}…”) in the result table and in every Excel/PDF export | Fixed |
| QA-D04 | Attendance export | Low | *Exceptions by department* showed an empty department name | Fixed |
| QA-D05 | Export (all tasks) | **High** | Exporting to a folder without write permission hung forever; a file open in Excel gave “unexpected error PermissionError” | Fixed |
| QA-D06 | Import CSV | Medium | A CSV with an unclosed quote silently merged the following records into one cell | Fixed in rc.4 with a review notice — **superseded by QA-D14** (refused in rc.5) |
| QA-D07 | Attendance audit | Medium | No way to give the employee list: employees with no punches at all were invisible; Scenario 1 (“import employee master data”) impossible | Fixed |
| QA-D08 | Import Excel | Low | A password-protected workbook was reported as “the content does not match the file extension” | Fixed |
| QA-D09 | Dashboard | Low | Totals did not show which runs they include (the same file checked by 3 tasks counts 3 times, invisibly) | Fixed |
| QA-D10 | Result tables (all tasks) | Medium | Searching for the text a table displays (“Late arrival”) found nothing — search used the stored code | Fixed |
| QA-D11 | Arabic UI | Low | File names in Arabic issue tables were re-ordered (`02_attendance…` shown as `…attendance [Pun_02`) | Fixed |
| QA-D12 | Reports | Low | Layout rule printed as the internal value `punch_log` | Fixed |
| QA-D13 | Payroll report | Low | Column totals did not state that they count one record per employee (duplicates / ID-less lines excluded) | Fixed |
| QA-D14 | Import CSV | **High** | Malformed CSV (unclosed or broken quotes, records with too few / too many fields) was imported: records merged into one cell or values shifted to other columns, with at most a review notice | Fixed (rc.5) |
| QA-D15 | Payroll pre-check | **High** | Column mapping not treated as safety-critical: Basic + Gross suggested together (one change reported twice), gross not separated from components, approved overtime columns not recognised, conflicting assignments (gross inside its own components, ID or hours used as money) not detected, nothing to confirm | Fixed (rc.5) |
| QA-D16 | Arabic PDF export | Medium | Export crashed (AssertionError in the bidi library) when Arabic text contained Unicode isolate marks (U+2066–U+2069), e.g. text copied from Windows or Word | Fixed (rc.5) |
| QA-D17 | Arabic PDF export | Medium | Negative amounts printed as `250.00-` and ISO dates as `05-10-2026` inside right-to-left text | Fixed (rc.5) |
| QA-D18 | Saved workflows / reopen (all tasks) | **High** | A saved or reopened mapping that referred to a column missing from the new file was dropped **silently** (e.g. an amount column vanished from the payroll check) | Fixed (rc.5) |
| QA-D19 | Payroll column check (new) | Low | Found while capturing evidence: after quick successive changes, replaced lines of the column-check panel stayed drawn underneath the new ones | Fixed (rc.5) |
| QA-D20 | Attendance PDF | Low | Two different findings shared the title “Missing employee ID” (punch file and leave file), so the PDF summary listed it twice without saying which file | Fixed (rc.5) |

**Open defects: 0** (20 found, 20 fixed). Known limitations that are not defects are listed in `QA_REPORT.md`.

---

## QA-D01 — Payroll change percentage rounded before the threshold test
* **Reproduce:** previous Basic Salary 10000.00, current 10999.50, threshold 10 % → run Payroll check.
* **Expected:** +9.995 % is below 10 % → not flagged (shown as 10.00 % in the table is fine).
* **Actual:** flagged as PAYROLL_UNEXPECTED_CHANGE “10.00 %”.
* **Root cause:** `precheck.py` compared the percentage *after* `quantize(0.01)`.
* **Fix:** compare the exact change: `|difference| × 100 ≥ threshold × |previous|`; rounding only for display.
* **Regression test:** `tests/integration/test_qa_regressions.py::test_qa_d01_change_just_below_threshold_is_not_flagged`
* **Retest:** payroll ground truth 84/84; employee 000465 shows 10.00 % / *Flagged: No* in the app
  (`evidence/payroll_period_comparison.png`).

## QA-D02 — Duplicated key on one side reported as added/removed / missing employee
* **Reproduce:** October file lists employee 000033 twice; September once → Month-to-month (or Compare).
* **Expected:** 000033 cannot be matched → DUPLICATE_KEY for both rows, nothing else.
* **Actual:** additionally MONTHLY_MISSING_EMPLOYEE (“missing from the current month — please review”) and a
  *Removed record* in Compare — an HR user would chase a non-existent leaver.
* **Root cause:** `compare._prepare` dropped duplicated keys only from the file they were duplicated in.
* **Fix:** keys duplicated in either file are excluded from matching in **both** files.
* **Regression tests:** `test_qa_d02_key_duplicated_in_new_file_is_not_reported_removed`,
  `test_qa_d02_monthly_does_not_call_a_duplicated_employee_missing`. The existing unit test
  `test_duplicate_and_missing_keys_excluded` asserted the old behaviour (“added because the old key is
  duplicated”); its expectation was corrected to the documented rule and annotated.
* **Retest:** monthly 72/72, compare 70/70, no finding other than DUPLICATE_KEY for 000033.

## QA-D03 — Raw message templates in status / issue columns
* **Reproduce:** run Attendance → *Results* → *Daily attendance*; or open any attendance/leave export.
* **Expected:** `Late arrival`, `Missing check-out`, … (short titles).
* **Actual:** `Arrived at {time} on {date}: {minutes} min after the shift start ({shift}).` in the *Status*
  column of 19,615 rows, in *Leave records → Issues* and in *Exceptions by department*.
* **Root cause:** `reports/localize.localize_token` looked the bare code up as a key; codes are also keys of the
  full message templates, which need parameters a table cell does not have.
* **Fix:** codes (`UPPER_CASE`) resolve to their short title (`code.<CODE>`) first. Applies to UI and exports.
* **Regression tests:** `test_qa_d03_status_codes_show_titles_not_message_templates` (also asserts every finding
  code has a title), `test_qa_d03_attendance_daily_status_export_has_no_placeholders`,
  `test_qa_exports_of_attendance_are_template_free`.
* **Retest:** `evidence/attendance_daily_status_table.png`, `evidence/excel_export_opened_daily_attendance.png`.

## QA-D04 — Blank department in *Exceptions by department*
* **Fix:** uses the same `(blank)` label as the department report. **Test:** `test_qa_d04_…`.

## QA-D05 — Export into a folder without write permission hangs
* **Reproduce:** export to a folder where the user has no write permission (e.g. a protected share).
* **Expected:** a clear message within a second.
* **Actual:** export never finished (progress dialog forever). Exporting over a file open in Excel showed
  “An unexpected error occurred (PermissionError)”.
* **Root cause:** `tempfile.mkstemp` on Windows retries up to `TMP_MAX` (2³¹) times on `PermissionError`.
* **Fix:** bounded creation of the temporary file (20 attempts) with `err.folder_not_writable`; replacing a
  locked target raises `err.file_in_use` and leaves the old file and no temporary file behind (EN/AR text).
* **Regression tests:** `test_qa_d05_export_to_folder_without_permission_fails_fast`,
  `test_qa_d05_replacing_a_file_open_in_excel_gives_a_clear_message`.
* **Retest:** `results/edge.json` — read-only folder and file locked by Excel both give the new messages.

## QA-D06 — Unclosed CSV quote swallowed records silently
* **Reproduce:** `edge/e06_broken_quotes.csv` (2 records, first has an unclosed quote).
* **Actual:** imported as **1** record whose name cell contains the second record; no notice.
* **Fix:** the CSV reader detects records whose quoted text spans several physical lines and adds a REVIEW
  notice `CSV_MULTILINE_VALUE` (count + first row) — shown on the file card and in the Inspector. Data is not
  altered (multi-line text is legitimate), the user is told to check.
* **Regression test:** `test_qa_d06_unclosed_csv_quote_is_reported`.

## QA-D07 — Attendance could not use the employee master
* **Reproduce:** try Scenario 1 (“import employee master data, import attendance…”).
* **Actual:** the Attendance task had no employee list; an employee with no punches all month produced no
  finding at all. (`AttendanceConfig.expected_employees` existed but was never connected.)
* **Fix:** optional *Employee master data* file (employee ID, optional hire and termination dates). Listed
  employees without punches get NO_PUNCHES (review, never “absent”) on working days; days before hire / after
  termination are not expected; punches outside employment → ATTENDANCE_OUTSIDE_EMPLOYMENT; IDs not in the
  list → ATTENDANCE_UNKNOWN_EMPLOYEE. Without the file, behaviour is unchanged.
* **Regression tests:** `test_qa_d07_attendance_reports_listed_employees_without_punches`,
  `test_qa_d07_without_employee_list_behaviour_is_unchanged`.
* **Retest:** attendance with master = 303/303 (20 terminated and 10 new hires produce no false findings).

## QA-D08 — Password-protected workbook message
* **Fix:** an OLE container with an `EncryptedPackage` stream is reported as “password-protected (encrypted) —
  remove the password in Excel and import a copy”. **Test:** `test_qa_d08_…`. Retest with a workbook encrypted
  by Microsoft Excel (`edge/e16_password_protected.xlsx`) and in the GUI (`evidence/error_message_1.png`).

## QA-D09 — Dashboard totals without a breakdown
* **Fix:** *Open items* and *Errors* show a tooltip listing every included run (task, file, errors, to review);
  the elided scope line of *Expiring* is available as a tooltip. **Test:** `tests/ui/test_qa_ui.py::test_qa_d09_…`.

## QA-D10 — Table search ignored the displayed text
* **Root cause:** `FrameModel.set_search` matched the stored value (`LATE_ARRIVAL`) only.
* **Fix:** search matches the stored value **and** the localized display text (EN/AR).
* **Test:** `test_qa_d10_search_matches_the_displayed_status_text`. **Retest:** `evidence/attendance_daily_status_table.png`.

## QA-D11 — File names re-ordered in Arabic tables
* **Fix:** file, column, record and value cells are wrapped in Unicode first-strong isolates in RTL.
* **Test:** `test_qa_d11_…`. **Retest:** `evidence/arabic_attendance_late_arrivals.png`.

## QA-D12 — Internal layout value in reports
* **Fix:** rule value `layout.punch_log` → “Punch log (one row per punch)” / Arabic. **Test:** `test_qa_d12_…`.

## QA-D13 — Scope of payroll column totals not stated
* **Observation:** the October file's Basic Salary lines add up to 16,839,589.375; the report total is
  16,828,289.375 because the repeated line and the line without an ID are findings, not added.
* **Fix:** the rules section now states “One record per employee: repeated lines and lines without an
  employee ID are not added (they are listed as findings)”. **Test:** `test_qa_d13_…`.

---

# Release-gate review of rc.4 (fixed in rc.5)

## QA-D14 — Malformed CSV could become a plausible but wrong employee table (release blocker 1)
* **Original behaviour (rc.4):** the CSV reader used Python's lenient `csv` dialect. An unclosed quote swallowed
  the rest of the file into one cell (rc.4 added only a *review* notice, QA-D06); text after a closing quote was
  glued into the value; a record with a missing field or an unquoted delimiter (`9,100`) was imported with its
  values shifted into other columns, without any message. Reproduction: `ID,Name,Salary` /
  `1,"Unclosed,5000` / `2,Normal,6000` imported as **one** employee.
* **Root cause:** no strict quoting and no check of the record structure against the header.
* **Fix (`importers/csv_reader.py`):** strict CSV parsing (`strict=True`) plus a structure check once the header
  is known. Safety policy: every record after the header must have the header's field count (empty lines and
  extra *empty* trailing fields allowed); a quoted value spanning several lines is accepted unless it contains
  as many delimiters as a whole record (an unclosed quote resumed at a later quote). Otherwise the file is
  **refused** with the line to fix: `err.csv_unclosed_quote`, `err.csv_bad_quote`, `err.csv_field_count`,
  `err.csv_merged_records` (English and Arabic, no cell values in the message). Valid multi-line text is
  accepted and shown as an information notice. Title rows above the header are not checked.
* **Tests:** `tests/integration/test_csv_integrity.py` (26 tests: the 13 required categories — plain, quoted
  commas, quoted line breaks, escaped quotes, unclosed quotes, broken escaping, inconsistent field counts, empty
  fields, Arabic UTF-8, Windows-1256, UTF-16, 60,000-row file, malformed content at the end of a large file —
  plus the silent-merge case, the loader message in both languages and no cell values in messages);
  `test_qa_d06_unclosed_csv_quote_is_refused` (the rc.4 test asserted the merge + notice; it now asserts the
  refusal — a stricter expectation, documented here).
* **Retest:** edge campaign 27/27 (e06 now refused with line 2), merge with the Windows-1256 branch file
  unchanged (104 rows), GUI `evidence/gate_csv_rejected_message.png`. **Performance:** 100,000-row import
  0.44 s (rc.4) vs 0.43–0.46 s (rc.5) — no measurable cost.

## QA-D15 — Payroll column mapping (release blocker 2)
* **Original behaviour (rc.4):** the suggestion compared *Basic Salary* and *Gross Pay* month to month
  together (a basic-salary change was reported twice), did not separate the gross total from its components,
  did not recognise *Approved Hours / Approved Amount*, and the run accepted conflicting mappings (gross as
  one of its own components, the employee ID or overtime hours as a money column, two roles on one column).
* **Root cause:** generic role matching with no payroll semantics and no review step.
* **Fix:** `payroll/mapping_review.py` (deterministic, no inference service):
  * suggestions: fixed pay elements (basic, housing, transport, other allowances) are the amounts compared;
    the gross total is identified separately and **not** compared again; components are suggested only when
    the file's own values show gross = sum of components in ≥ 90 % of rows; approved overtime columns
    recognised in English and Arabic; more English/Arabic header variants (`core/roles.py`);
  * review levels: **block** (missing employee ID/amounts, saved column missing from the file, one column with
    two incompatible meanings, hours as money, gross inside its components, a money column without numbers,
    overtime file with nothing comparable, previous payroll without the ID column), **confirm** (gross and
    components compared together, gross formula holds in < 90 % of rows, ambiguous similarly named columns,
    a mostly non-numeric amount column, an ID column that repeats, amount columns missing from the previous
    payroll) and **info**;
  * the task page shows an inline *Column check* panel (no dialog) with what each column is used for; a single
    check box confirms the reviewed mapping for exactly these columns and file layouts (fingerprint). Saved
    workflows and reopened runs keep the confirmation and are re-checked against every new file: unchanged
    layout → no question; changed layout → reviewed again;
  * `run_payroll` refuses a blocked or unconfirmed mapping (`err.mapping_blocked` / `err.mapping_unconfirmed`)
    whatever the caller, and the report records *Column check: confirmed by the user* / *no ambiguous or
    conflicting columns*.
* **Tests:** `tests/integration/test_payroll_mapping.py` (19 tests: English, Arabic and mixed headers, gross vs
  components, similarly named salary fields, missing employee ID, missing overtime approval columns,
  reordered and renamed columns, saved mappings with changed schemas, duplicate assignments, ambiguity,
  invalid numeric values, exact decimals) and UI tests in `tests/ui/test_qa_ui.py`.
* **Retest:** Horizon payroll — the suggestion now equals the documented policy without any correction, 84/84
  findings, totals and all 31 comparison rows exact in the exports (EN/AR, engine and app window).

## QA-D16 — Arabic PDF crashed on Unicode isolate marks
* **Found by:** the independent export validation (testing a fix for QA-D17).
* **Reproduction:** an Arabic cell `انظر ⁨report.xlsx⁩` → Arabic PDF export → `AssertionError: FSI not
  allowed here` from python-bidi, which implements explicit embeddings but not isolates.
* **Fix (`reports/pdf.py`):** isolates are mapped to the equivalent embeddings before shaping (first-strong
  isolate → embedding in the direction of the first strong character). **Test:** `test_qa_d16_…` (exports
  an Arabic PDF from data containing isolates).

## QA-D17 — Signs and dates reordered in Arabic PDF text
* **Found by:** rendering the Arabic payroll PDF (`evidence/pdf_payroll_ar_page*.png`): `-250.00` was printed
  `250.00-` and `2026-10-05` as `05-10-2026` inside right-to-left sentences.
* **Fix:** signed numbers (with `%`) and ISO dates are kept as one left-to-right unit when Arabic text is
  shaped. Excel/CSV values are unaffected (amounts are real numbers there). **Test:** `test_qa_d17_…`.

## QA-D18 — Saved workflow silently dropped a missing column
* **Original behaviour:** `TaskPanel._apply_setup` removed every saved column that the new file did not
  contain; for a list role (payroll amounts) the column simply disappeared from the analysis and the run went
  ahead. The rc.4 confirmation dialog appeared only when a saved workflow was applied by hand, not when a run
  was reopened from history.
* **Fix:** missing columns are kept as *stale* entries per role, the mapping section opens, the run is refused
  with “saved column "Gross Pay" (Gross total column) is not in the new file - choose it again”, and the entry
  clears as soon as that role is chosen again. Applies to every task. **Tests:**
  `test_saved_workflow_keeps_confirmation_and_rechecks_new_schemas`,
  `test_renamed_column_in_a_saved_mapping_cannot_run`. **Retest:**
  `evidence/gate_payroll_saved_workflow_schema_changed.png`.

## QA-D19 — Column-check panel kept replaced lines on screen
* **Found by:** the GUI evidence run (`gate_payroll_column_check_confirm_panel.png` showed overlapping text).
* **Root cause:** replaced labels were only `deleteLater()`-ed, so they stayed drawn until the next event-loop
  pass. **Fix:** hide and detach them immediately. **Test:** `test_column_check_card_replaces_its_lines`
  (35 stacked lines without the fix, 4 with it).

## QA-D20 — Same title for two different findings
* **Found by:** the PDF per-type count check (`Error - Missing employee ID` 2 + 1 in the attendance PDF).
* **Fix:** the leave-file finding is titled “Leave record without employee ID” / “سجل إجازة بدون رقم موظف”.
  The validator now also verifies counts per finding type.
