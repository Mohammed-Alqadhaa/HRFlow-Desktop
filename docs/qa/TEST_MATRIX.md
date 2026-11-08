# HRFlow 1.1 — QA test matrix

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
| Department — by branch / manager | other grouping columns | — | executed only by unit tests | NOT TESTED (campaign) | — |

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
| Broken CSV quoting | merged records flagged | CSV_MULTILINE_VALUE (QA-D06) | PASS |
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
| Hands-on GUI workflows in the installed copy | this PC | desktop control not granted | BLOCKED |
| Test suite + installer build/install/launch/self-test | GitHub Actions, clean Windows Server (run 42486553917) | 223 passed; 4.8 s, 149 MB, 16/16 | PASS |
