# HRFlow 1.1 — QA test matrix (rc.4 campaign + rc.5 release gates)

Status: **PASS** = executed and its output checked against an independent expectation; **FAIL** = still
failing; **BLOCKED** = could not be executed; **NOT TESTED** = not covered by this campaign.
Evidence paths are relative to `docs/qa/`. “GT” = ground truth in `qa/horizon/expected/`.
Defects found are listed in `DEFECT_LOG.md`; the status shown is the status **after** the fixes.

## A. Workflows against independent ground truth (synthetic company, 1,000 employees)

| Workflow | Test cases | Expected result | Actual result | Status | Evidence |
|---|---|---|---|---|---|
| File Inspector | messy register: title rows, empty rows, exact duplicates, duplicate IDs, missing IDs, invalid date/number, mixed formats | 205 rows × 12 cols; 3 empty, 2 exact dup, 8 dup-ID rows, 2 missing IDs | identical | PASS | `results/register.json`, `evidence/inspector_*` |
| Inspector — workbook types | multi-sheet workbook (Notes sheet), Arabic headers, 400 columns, duplicate headers, CSV UTF-8 BOM / UTF-16 / cp1256 | correct import or explicit prompt | as expected | PASS | `results/edge.json` |
| Employee data cleaning | whitespace, Arabic-digit IDs/dates, department mapping + variant, thousands separators, invalid values, missing IDs, same ID/different name, same name/different ID | safe changes logged, others reported; no record deleted except empty rows | 202 rows out, 830 logged changes, missing IDs blank | PASS | `results/register.json`, `evidence/employee_data_*` |
| Cleaning — re-import | export cleaned Excel, read back independently | sheets Summary/Unresolved/All findings/Changes/Cleaned data/Change log; 202 data rows | identical | PASS | `outputs/gui/cleaned_register_en.xlsx` |
| Logical validation | negative salary/hours, end<start, termination<hire, terminated w/o date, active after termination, unknown status, >24 h, ages 11/96, hire +2 y, missing mandatory, range 3000..60000, invalid number/date, 29/02/1990 | 27 findings at planted rows; valid rows pass | 27/27, 0 unexpected | PASS | `RESULTS_VALIDATION.md` |
| Attendance audit | late (incl. +11 boundary), within grace (+10), early, OT ≥30 (30 boundary, 29 not), missing in/out, duplicates (≤2 min; 3 min not), 4-punch days, overnight shift, long shift, weekend & holiday work, out-before-in, unknown direction, invalid time, missing ID, schedule conflicts | 303 findings with exact minutes; 19,615 daily rows | 303/303, 19,615 | PASS | `results/attendance.json`, `evidence/attendance_*` |
| Attendance + approved leave | approved, معتمدة, rejected, pending, unknown status, duplicate, overlap, month-boundary leave, attendance on leave | approved covers (91 days), others → NO_PUNCHES, 4 ATTENDANCE_ON_LEAVE | identical | PASS | same |
| Attendance + employee master | listed employees without punches, days before hire / after termination, unknown IDs | no false findings for 20 terminated / 10 new hires; no-punch employee reported | 303/303 (new in rc.4, QA-D07) | PASS | `results/attendance_master.json`, regression tests |
| Missing attendance ≠ absence | working day without punches | NO_PUNCHES (review) “not classified as absence” | as expected | PASS | `evidence/attendance_findings_overview.png` |
| Leave reconciliation | approved/not approved, overlap, duplicate, status conflict, unknown employee, end<start, missing ID/date, leave before hire / after termination, attendance during leave, multi-day & month-boundary leave | 16 findings incl. correct related rows | 16/16 | PASS | `results/leave.json` |
| Payroll pre-check | duplicates, missing ID/name, negative, invalid (`4,5OO`), 3 decimals, gross ≠ components (±0.01 … 1000), changes ≥10 % (boundary 9.995 % / 10 %), from 0, decrease, new/missing employees, overtime mismatch / not approved / split approval / invalid approval, terminated paid, not in master, 1,250,000.75, Arabic digits | 84 findings; exact totals | 84/84; totals identical to the last decimal | PASS | `results/payroll.json`, `evidence/payroll_*` |
| Payroll — never modifies / pays | SHA-256 of inputs before/after; no payment feature | unchanged | unchanged | PASS | `results/stability.json`, `results/edge.json` |
| File comparison | identical rows, added, removed, changed salary/department/name/branch, shuffled rows, different column order, duplicate key, `8500` vs `8500.00`, extra spaces | 11 added, 14 removed, 45 changed cells, 2 dup-key rows | identical | PASS | `results/compare.json` |
| Month-to-month | new, missing (no evidence / future termination), confirmed (status / date), transfers, title, salary, status, detail changes, `456` vs `000456`, duplicate ID | 72 findings; missing never assumed terminated | 72/72 | PASS | `results/monthly.json` |
| Merge files | 3 branch files, Arabic headers, different order, `Emp No`/`Dept`/`Salary`, cp1256 CSV, missing column, identical & conflicting duplicates | 104 rows kept; 4 dup keys, 2 conflicts | identical | PASS | `results/merge.json`, `evidence/merge_*` |
| Contract expiration | −400, −30, −1, 0, 1, 29, 30, 31, 59, 60, 61, 89, 90, 91, 365 days; missing; invalid; ambiguous; Arabic digits; end<start | exclusive bands; 58 findings | 58/58 | PASS | `results/contracts.json` |
| Document expiration | 4 types, several per employee, passport window 180 (179/180/181), missing, invalid, same document twice | 133 findings | 133/133 | PASS | `results/documents.json` |
| Department reports | group by department incl. 5 blanks; sensitive columns | totals per group = source (sum 1,000); pay columns excluded | identical | PASS | `results/department.json` |
| Department — by branch / manager | group by Branch, Manager ID, Branch + Department; missing / no group column | 4 / 33 / 35 groups with exact counts; errors refused | identical; both errors refused (rc.5) | PASS | `results/department_groups.json`, `evidence/gate_department_by_*` |
| Attendance — daily layout | late 10/11/45, early 10/11/120, overtime 29/30/95/360, missing in/out, empty row, no row, Friday and holiday work, duplicate day, invalid time/date, missing ID, Arabic-digit time, long shift | 24 findings with exact minutes | 24/24 (rc.5) | PASS | `results/attendance_daily.json`, `evidence/gate_attendance_daily_*` |
| Contracts — Hijri dates | YYYY/MM/DD and DD/MM/YYYY; −400 … +900 days; Arabic-Indic digits; `هـ` suffix; month 13; day 30 of a 29-day month; year 1200; Gregorian year; empty | conversions = Windows .NET Umm al-Qura; 20 findings | 20/20 in both orders, all conversions equal (rc.5) | PASS | `results/contracts_hijri.json`, `evidence/gate_contracts_hijri_results.png` |

## B. End-to-end scenarios (real application window)

| Scenario | Steps | Expected | Actual | Status | Evidence |
|---|---|---|---|---|---|
| 1 Monthly attendance review | master + punches + schedule + leave → policy → run → filter → review leave → pre-export review → Excel + PDF → verify | 303 findings, exports readable | as expected; exports read back | PASS | `evidence/attendance_*`, `outputs/gui/attendance_en.*` |
| 2 Monthly payroll preparation | current + previous + overtime + master → corrected mapping → run → review → export → verify amounts | 84 findings; totals exact | as expected | PASS | `evidence/payroll_*` |
| 3 Master-data cleanup | inspect → clean (department map) → compare before/after → export → re-import | 202 rows, change log | as expected | PASS | `evidence/employee_data_*` |
| 4 Monthly HR reconciliation | Sep vs Oct compare + month-to-month → contracts + documents → department summary → exports | as section A | as expected | PASS | `evidence/comparison_*`, `monthly_*`, `contract_*`, `department_*` |
| 5 Saved workflow + Quick run | save → close → reopen → Quick run on a new month → compare with manual run | identical results | 86 = 86, identical | PASS | `results/gui_en.json`, `evidence/quick_run_new_month_result.png` |
| Arabic workflows | all 12 workflows in Arabic, RTL tables, exports, PDF | same numbers; RTL intact | identical counts; RTL sheets; shaped PDF | PASS | `evidence/arabic_*`, `evidence/pdf_*_ar_*` |

## C. Edge cases and failure recovery (`results/edge.json`, 27 cases)

| Case | Expected | Actual | Status |
|---|---|---|---|
| Empty workbook / headers only | clear notice, no crash | IMPORT_NO_DATA / INSPECT_NO_ROWS | PASS |
| 400 columns, duplicate headers, 32,000-char cell, Arabic + emoji | imported and exported intact | intact | PASS |
| Broken CSV quoting | refused with the line to fix (rc.5 policy) | `err.csv_unclosed_quote`, line 2 (QA-D14) | PASS |
| Text file named .xlsx, random bytes .xls | refused with message | refused | PASS |
| Password-protected workbook (Excel-encrypted) | clear message | specific message (QA-D08) | PASS |
| Formula cells without saved values | empty, reported, never recalculated | EMPTY_COLUMN | PASS |
| Leading zeros, `123` vs `000123` | kept as text, different IDs | as expected | PASS |
| Ambiguous `01/02/2026` | reported, not guessed | 3/3 ambiguous | PASS |
| Leap years 2024/2000 valid, 2026/1900 invalid | correct | correct | PASS |
| UTF-16 CSV; cp1256 CSV | decoded; encoding confirmed by user | as expected | PASS |
| Formula injection `=HYPERLINK`, `+cmd`, `@SUM` | neutralised in xlsx and csv | 0 formulas | PASS |
| Existing output file | replaced atomically | valid workbook | PASS |
| Folder missing / bad extension / missing drive | useful message | messages | PASS |
| Read-only folder | useful message, no hang | message (QA-D05) | PASS |
| Output open in Excel (locked) | useful message | message (QA-D05) | PASS |
| Export over an imported source file | refused | refused | PASS |
| Source open in another program | still readable | read | PASS |
| Export cancelled half-way | no output, no temp file | none left | PASS |
| Sources unchanged after everything | identical SHA-256 | identical | PASS |
| Rapid repeated Run clicks (6) | one run | 1 worker | PASS |
| Switching pages while processing | run completes | 303 findings | PASS |
| Cancel while processing, run again | no partial result; reruns | as expected | PASS |
| Close the app while processing | confirmation, clean exit | asked; exit code 0 in ≈5 s | PASS |
| Reopen / continue after errors | valid file still works | works | PASS |

## D. Dashboard numbers

| Figure | Rule | Expected (from history) | Shown | Status |
|---|---|---|---|---|
| Open items | errors + to review of the latest run of each task | 301 | 301 (tooltip lists the 11 contributing runs) | PASS |
| Errors | errors of latest runs; number of runs with errors | 68 in 8 runs | 68, “In 8 of the latest task runs” | PASS |
| Expiring ≤ 30 days | latest contract/document run, `within:30` | 16 (+44 expired), documents run | identical | PASS |
| Runs · 7 days | runs in the last 7 days vs previous 7 | 12, +12 | identical | PASS |

## E. Performance, stability, security

| Area | Test | Result | Status |
|---|---|---|---|
| Performance 10 → 100,000 rows | import, inspect, clean, validate, compare, attendance, Excel/CSV/PDF export, 2 cores | 100k: import 2.4 s, clean 2.5 s, Excel export 11.8 s, peak 394 MB | PASS (`results/benchmarks_qa_2cores.json`) |
| UI responsiveness | 100k-row task with timer probe | max event-loop gap 26 ms | PASS |
| Repeated workloads | 10× attendance + 10× payroll; 25× attendance | memory levels off at ≈231 MB (no unbounded growth) | PASS (watch item) |
| Offline / network | connections opened during 20 runs | 0 | PASS |
| Logs | 2,419 synthetic IDs/names/salaries searched in the app log | none found | PASS |
| History / workflows | cell values in history.json and saved workflows | none (column names only) | PASS |
| Temporary files | `.~hrflow-*` left after exports, failures, cancels | none | PASS |
| Physical low-end PC | — | not available | NOT TESTED |

## F. Installer

| Check | Where | Result | Status |
|---|---|---|---|
| Build + frozen self-test | this PC | 16/16 | PASS |
| Install without admin, launch with Python off PATH, uninstall | this PC | 5.9 s, 172 MB, clean removal | PASS |
| Hands-on GUI workflows in the installed copy (rc.4) | this PC | desktop control not granted | BLOCKED |
| Test suite + installer build/install/launch/self-test | GitHub Actions, clean Windows Server (run 42486553917) | 223 passed; 4.8 s, 149 MB, 16/16 | PASS |
| rc.5: build + frozen self-test (22 steps incl. payroll column check, malformed CSV refusal, main window driven off-screen) | this PC | 22/22 | PASS |
| rc.5: install without admin, launch, installed self-test, uninstall | this PC | 5.2 s, 163 MB, 22/22, clean removal | PASS |
| rc.5: test suite + installer on a clean runner | GitHub Actions run 42502522982 | 273 passed; 3.9 s, 150 MB, 22/22 | PASS |
| rc.5: hands-on GUI workflows in the installed copy | this PC | desktop control requested again and declined | BLOCKED |

## G. Release gates (rc.5)

### G1. CSV structural integrity (`tests/integration/test_csv_integrity.py`, 26 tests)

| Case | Expected (policy) | Actual | Status |
|---|---|---|---|
| 1 Valid CSV without quotes | imported exactly, no error/review notice | exact records | PASS |
| 2 Quoted commas (`"Hassan, Ali"`, `"8,500"`) | one field each | exact | PASS |
| 3 Quoted line breaks (LF and CRLF) | accepted; information notice only; record numbers continuous | 3 records, INFO notice | PASS |
| 4 Escaped quotes (`""`) | one `"` in the value | exact | PASS |
| 5 Unclosed quote (end of file) | refused, line of the opening quote | `err.csv_unclosed_quote` line 3 | PASS |
| 5b Unclosed quote resumed by a later quote (silent-merge case) | refused | `err.csv_merged_records` line 2 | PASS |
| 6 Broken escaping (`"Ali "Abu" Hassan"`, `"Ali"x`, `\"`) | refused | `err.csv_bad_quote` line 2 | PASS |
| 7 Inconsistent field counts (missing field, unquoted `9,100`, unquoted line break) | refused with expected/found | `err.csv_field_count` | PASS |
| 7b Trailing delimiter, blank lines, title rows above header | accepted | accepted | PASS |
| 8 Empty fields (`,,` and `""`) | empty values | empty | PASS |
| 9 Arabic UTF-8 (with and without BOM), Arabic comma inside quotes | exact | exact | PASS |
| 10 Windows-1256 | encoding confirmed by the user, then exact; malformed cp1256 refused | as expected | PASS |
| 11 UTF-16 (tab-separated) | exact; malformed refused | as expected | PASS |
| 12 Large valid CSV (60,000 rows with multi-line notes) | all rows, IDs with leading zeros | 60,000 unique IDs | PASS |
| 13 Malformed content at the end of a large file (3 kinds) | refused with the exact line (60,063) | exact line | PASS |
| Messages | EN + AR, file name and line, no cell values | as expected | PASS |
| Edge campaign / merge with CSV branch files | e06 refused; Riyadh UTF-8-BOM and Dammam cp1256 CSV still merge (104 rows) | as expected | PASS |

### G2. Payroll column mapping (`tests/integration/test_payroll_mapping.py`, 19 tests + UI tests)

| Case | Expected | Actual | Status |
|---|---|---|---|
| Standard English payroll | amounts = basic/housing/transport, gross separate, components verified, no question | as expected | PASS |
| Common Arabic headers | same mapping | as expected | PASS |
| Mixed Arabic/English and variants (`Emp No.`, `Basic Pay`, `OT Hrs`, `Total Earnings`) | recognised | as expected | PASS |
| Gross vs components confusion (Basic + Gross compared) | needs confirmation; run refused until confirmed | `map.confirm.total_and_components` | PASS |
| Gross inside its own components | blocked | `map.block.total_in_components` | PASS |
| Components when the file does not support the formula | not suggested; explicit choice → confirm (0.0 %) | as expected | PASS |
| Similarly named salary fields (`Gross Pay` + `Gross Salary`, `Employee ID` + `Employee Number`, `Salary Advance`) | ambiguity to confirm / best match kept | as expected | PASS |
| Missing employee ID | blocked with explanation | as expected | PASS |
| Missing / unrecognised overtime approval columns | `Approved Hours/Amount` (EN/AR) recognised; otherwise blocked | as expected | PASS |
| Previous payroll without the ID / amount columns | blocked / confirm | as expected | PASS |
| Reordered columns | same mapping and same confirmation fingerprint | as expected | PASS |
| Renamed column in a saved mapping | blocked, never silently dropped (QA-D18) | as expected | PASS |
| Saved workflow with unchanged vs changed schema | runs without a question / reviewed again | as expected | PASS |
| Duplicate / incompatible assignments (ID or hours as money, two roles on one column) | blocked | as expected | PASS |
| Invalid numeric values (text column as amount, `8,5OO`, mostly `n/a`) | blocked / reported per row / confirm | as expected | PASS |
| Exact decimal calculations (1000.10 + 200.20, 1,250,000.75) | exact `Decimal`, one-fils mismatch reported | as expected | PASS |
| GUI: inline panel, refusal without dialog, confirmation check box, saved workflow | as designed | `evidence/gate_payroll_*` | PASS |

### G3. Independent export validation (`qa/horizon/validate_exports.py`)

| Report | What is compared | Result | Status |
|---|---|---|---|
| Payroll EN/AR (engine) and EN/AR exported through the app window | 84 findings (IDs, rows, amounts, %), column totals (exact `Decimal`), 31-row period comparison (every value + flag), CSV = Excel cell by cell, PDF counts / IDs / amounts / clipping | all equal | PASS |
| Attendance (+ employee master) | 303 findings; 19,615 daily rows; minutes of every late/early/overtime day; no-punch days; exceptions by department totals; CSV; PDF | all equal | PASS |
| Attendance daily layout | 24 findings; 10-minute boundary shown but not flagged; CSV; PDF | all equal | PASS |
| Leave, monthly, validate | every finding with its values; CSV; PDF | all equal | PASS |
| Compare | 45 changed cells with exact before/after; added / removed IDs; modified records; duplicate key | all equal | PASS |
| Contracts, documents, Hijri contracts | days remaining for every expiring / expired record; status counts per band | all equal | PASS |
| Department (department, branch, manager, branch + department) | count per group, every employee once, one sheet per department, pay columns excluded | all equal | PASS |
| Merge | every input row once, rows per file, duplicates kept, conflicting values preserved, missing column empty, aligned headers | all equal | PASS |
| Clean | 202 records, no stray spaces, Arabic-digit IDs converted with zeros, missing IDs blank, change log complete | all equal | PASS |
| Formula injection | `=HYPERLINK`, `+cmd`, `@SUM` neutralised in xlsx and csv | neutralised | PASS |
| **Total** | **286 checks** | **286 passed** | PASS |

### G4. Real application coverage

| Area | How | Result | Status |
|---|---|---|---|
| Payroll column check, unsafe/blocked mapping, saved workflow on changed file (EN/AR) | real `MainWindow` from source (`gui_gates.py`) | as designed; screenshots | PASS |
| Malformed CSV refused in the window | same | message, nothing loaded | PASS |
| Daily layout, department by branch / manager, Hijri contracts in the window | same | results equal the ground truth | PASS |
| Payroll exported from the window (EN/AR) | app export flow → validator | 2 × (Excel + PDF) all checks pass | PASS |
| Installed executable: install, launch, self-test incl. payroll with column check, malformed CSV refusal and the main window driven off-screen (load files → column check → Run → export), uninstall | `scripts/verify_installer.ps1` | see section F | see F |
| Hands-on GUI workflows in the installed copy | requires desktop control | see `QA_REPORT.md` | see QA_REPORT |
