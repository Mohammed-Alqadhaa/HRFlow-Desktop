# HRFlow 1.1 — Results validation (expected vs actual)

All data is **synthetic** (fictional company *Horizon Operations Group*). The expected results were
computed by `qa/horizon/generate.py` from the anomalies it planted, **without any HRFlow code**, and are
stored in `qa/horizon/expected/*.json` (one entry per expected finding with employee ID, date, row and the
expected minutes / amounts / days). `qa/horizon/run_checks.py` runs every task through `run_task` — the
entry point the desktop app uses — and pairs each expected finding with an actual one on
**code + employee ID + date/row**, plus the listed value fields (minutes, difference, percentage, days,
window). Anything unpaired on either side is a mismatch.

Reproduce: `python qa/horizon/generate.py && python qa/horizon/run_checks.py`.

## Summary

| Workflow | Expected findings | Matched exactly | Missing | Unexpected | Value mismatches | Verdict |
|---|---:|---:|---:|---:|---:|---|
| Attendance audit (punch log + shift schedule + leave) | 303 | 303 | 0 | 0 | 0 | PASS |
| Attendance audit with the employee master (new in rc.4) | 303 | 303 | 0 | 0 | 0 | PASS |
| Leave reconciliation | 16 | 16 | 0 | 0 | 0 | PASS |
| Payroll pre-check | 84 | 84 | 0 | 0 | 0 | PASS |
| Month-to-month comparison | 72 | 72 | 0 | 0 | 0 | PASS |
| Contract expiration | 58 | 58 | 0 | 0 | 0 | PASS |
| Document expiration | 133 | 133 | 0 | 0 | 0 | PASS |
| File comparison | 70 | 70 | 0 | 0 | 0 | PASS |
| Department report | 11 | 11 | 0 | 0 | 0 | PASS |
| Merge files | 4 | 4 | 0 | 0 | 0 | PASS |
| File Inspector (messy register) | 7 | 7 | 0 | 0 | 0 | PASS |
| Employee data cleaning | 9 | 9 | 0 | 0 | 0 | PASS |
| Logical validation | 27 | 27 | 0 | 0 | 0 | PASS |

“Expected findings” counts every planted ERROR/REVIEW/WARNING finding (and the listed INFO findings);
“Unexpected” counts any finding of those severities that the ground truth did not predict.

## Attendance audit — October 2026, 1,000 employees

Input: `02_attendance_punches_2026-10.xlsx` (39,036 punch rows), shift schedule (80 night/early shifts plus 3
deliberately bad rows), leave requests (54 rows). Policy (explicit, fictional): Sun–Thu, 08:00–17:00,
grace 10/10 min, overtime ≥ 30 min, duplicate window 2 min, day boundary 240 min, holiday 2026-10-22.

| Finding code | Expected (ground truth) | HRFlow actual | Result |
|---|---:|---:|---|
| `ABSENCE_COVERED_BY_LEAVE` | 91 | 91 | ✅ match |
| `ATTENDANCE_ON_LEAVE` | 4 | 4 | ✅ match |
| `DUPLICATE_PUNCH` | 10 | 10 | ✅ match |
| `EARLY_DEPARTURE` | 25 | 25 | ✅ match |
| `INVALID_PUNCH` | 2 | 2 | ✅ match |
| `LATE_ARRIVAL` | 46 | 46 | ✅ match |
| `LEAVE_END_BEFORE_START` | 1 | 1 | ✅ match |
| `LEAVE_MISSING_DATE` | 1 | 1 | ✅ match |
| `LEAVE_MISSING_EMPLOYEE_ID` | 1 | 1 | ✅ match |
| `LEAVE_STATUS_UNKNOWN` | 1 | 1 | ✅ match |
| `LONG_SHIFT` | 2 | 2 | ✅ match |
| `MISSING_CHECK_IN` | 12 | 12 | ✅ match |
| `MISSING_CHECK_OUT` | 21 | 21 | ✅ match |
| `MISSING_ID` | 2 | 2 | ✅ match |
| `NO_PUNCHES` | 29 | 29 | ✅ match |
| `OUT_BEFORE_IN` | 3 | 3 | ✅ match |
| `OVERTIME_CANDIDATE` | 32 | 32 | ✅ match |
| `SCHEDULE_CONFLICT` | 1 | 1 | ✅ match |
| `SCHEDULE_INVALID_TIME` | 1 | 1 | ✅ match |
| `SCHEDULE_MISSING_ID` | 1 | 1 | ✅ match |
| `UNKNOWN_DIRECTION` | 2 | 2 | ✅ match |
| `WORK_ON_OFF_DAY` | 15 | 15 | ✅ match |

* Daily summary rows — expected **19,615** (980 employees × 20 working days +
  off-days with punches), actual **19,615**.
* Employees audited — expected 980, actual 980.
* Boundary cases that must **not** be flagged and were not: 15 arrivals at exactly +10 min (grace), 6
  departures at exactly −10 min, 6 departures at +29 min (overtime threshold 30), 3 same-direction punches
  3 minutes apart (window 2). Flagged at the boundary: +11 min late, overtime of exactly 30 min, duplicate
  punches exactly 2 minutes apart.
* Every LATE_ARRIVAL / EARLY_DEPARTURE / OVERTIME_CANDIDATE matched on employee, date **and minutes**.
* Rejected (3), pending (2) and unknown-status (1) leave did **not** cover absences → NO_PUNCHES; approved
  and `معتمدة` leave did → ABSENCE_COVERED_BY_LEAVE. A day without punches is never called an absence.
* Night shift 22:00–06:00: the 06:00 punch closes the previous day (no false missing check-out).

## Leave reconciliation

| Finding code | Expected (ground truth) | HRFlow actual | Result |
|---|---:|---:|---|
| `ATTENDANCE_DURING_LEAVE` | 4 | 4 | ✅ match |
| `LEAVE_AFTER_TERMINATION` | 1 | 1 | ✅ match |
| `LEAVE_BEFORE_HIRE` | 1 | 1 | ✅ match |
| `LEAVE_DUPLICATE` | 2 | 2 | ✅ match |
| `LEAVE_END_BEFORE_START` | 1 | 1 | ✅ match |
| `LEAVE_MISSING_DATE` | 1 | 1 | ✅ match |
| `LEAVE_MISSING_EMPLOYEE_ID` | 1 | 1 | ✅ match |
| `LEAVE_OVERLAP` | 1 | 1 | ✅ match |
| `LEAVE_STATUS_CONFLICT` | 1 | 1 | ✅ match |
| `LEAVE_STATUS_UNKNOWN` | 1 | 1 | ✅ match |
| `LEAVE_UNKNOWN_EMPLOYEE` | 2 | 2 | ✅ match |

* Approved / not approved / unknown status — expected 44 / 6 / 1, actual 44 / 6 / 1.
* Overlap and duplicate findings point at the correct earlier row (`other_row` / `first_row`).

## Payroll pre-check — October vs September 2026

| Finding code | Expected (ground truth) | HRFlow actual | Result |
|---|---:|---:|---|
| `OVERTIME_INVALID_VALUE` | 1 | 1 | ✅ match |
| `OVERTIME_MISMATCH` | 11 | 11 | ✅ match |
| `OVERTIME_NOT_APPROVED` | 6 | 6 | ✅ match |
| `PAYROLL_DUPLICATE` | 2 | 2 | ✅ match |
| `PAYROLL_INVALID_AMOUNT` | 1 | 1 | ✅ match |
| `PAYROLL_MISSING_EMPLOYEE` | 10 | 10 | ✅ match |
| `PAYROLL_MISSING_FIELD` | 2 | 2 | ✅ match |
| `PAYROLL_MISSING_ID` | 1 | 1 | ✅ match |
| `PAYROLL_NEGATIVE_AMOUNT` | 1 | 1 | ✅ match |
| `PAYROLL_NEW_EMPLOYEE` | 14 | 14 | ✅ match |
| `PAYROLL_NOT_IN_MASTER` | 1 | 1 | ✅ match |
| `PAYROLL_PRECISION` | 2 | 2 | ✅ match |
| `PAYROLL_STATUS_CONFLICT` | 3 | 3 | ✅ match |
| `PAYROLL_TERMINATED_EMPLOYEE` | 3 | 3 | ✅ match |
| `PAYROLL_TOTAL_MISMATCH` | 6 | 6 | ✅ match |
| `PAYROLL_UNEXPECTED_CHANGE` | 20 | 20 | ✅ match |

Amount checks (exact `Decimal` arithmetic, compared as text):

| Column | Previous total — expected | actual | Current total — expected | actual |
|---|---:|---:|---:|---:|
| Basic Salary | 16749000.75 | 16749000.75 | 16828289.375 | 16828289.375 |
| Housing Allowance | 4191075.19 | 4191075.19 | 4193587.69 | 4193587.69 |
| Transport Allowance | 719000 | 719000 | 722500 | 722500 |

* **Boundary +9.995 %** (employee 000465: 10000.00 → 10999.50) — displayed as 10.00 %,
  **not flagged** at a 10 % threshold (this was defect QA-D01 before the fix).
* **Exactly +10.00 %** (employee 000903: 8000.00 → 8800.00) — flagged.
* CEO salary `1,250,000.75` with thousands separators (employee 000001) — parsed exactly, no finding.
* Arabic-Indic digits in an amount (employee 000921) — parsed as the same number.
* Every PAYROLL_TOTAL_MISMATCH matched on its exact difference (100.00, 0.01, −250.00, 1000.00, −0.01, 37.50).
* Column totals are per employee (first record); the repeated line and the line without an ID are
  reported as findings and not added. File total including them (Basic Salary):
  16839589.375 — the report now states this scope (QA-D13).
* HRFlow never modified the payroll file (SHA-256 unchanged) and has no payment function.

## Month-to-month comparison

| Finding code | Expected (ground truth) | HRFlow actual | Result |
|---|---:|---:|---|
| `DUPLICATE_KEY` | 2 | 2 | ✅ match |
| `MONTHLY_DEPARTMENT_CHANGE` | 12 | 12 | ✅ match |
| `MONTHLY_DETAIL_CHANGE` | 7 | 7 | ✅ match |
| `MONTHLY_MISSING_EMPLOYEE` | 5 | 5 | ✅ match |
| `MONTHLY_NEW_EMPLOYEE` | 11 | 11 | ✅ match |
| `MONTHLY_SALARY_CHANGE` | 15 | 15 | ✅ match |
| `MONTHLY_STATUS_CHANGE` | 3 | 3 | ✅ match |
| `MONTHLY_TERMINATION_CONFIRMED` | 9 | 9 | ✅ match |
| `MONTHLY_TITLE_CHANGE` | 8 | 8 | ✅ match |

* Employee `000033` appears twice in October: reported only as DUPLICATE_KEY (both
  rows), **not** as missing/terminated (defect QA-D02 before the fix).
* Missing employees are “terminated” only with a terminated status or a termination date on/before the
  period end; a future termination date (2026-11-15) stays *missing – review*.
* The ID written as `456` instead of `000456` is reported as one new + one missing employee — never
  silently treated as the same person.
* No false changes from shuffled rows, a different column order, `8500` vs `8500.00` or extra spaces.

## File comparison (same snapshots, key = Employee ID)

| Item | Expected | Actual |
|---|---:|---:|
| Added records | 11 | 11 |
| Removed records | 14 | 14 |
| Changed cells | 45 | 45 |
| Duplicate-key rows | 2 | 2 |

Every changed cell matched on key, column, old value and new value.

## Contract expiration — reference date 2026-11-01

| Finding code | Expected (ground truth) | HRFlow actual | Result |
|---|---:|---:|---|
| `AMBIGUOUS_DATE` | 1 | 1 | ✅ match |
| `CONTRACT_EXPIRED` | 5 | 5 | ✅ match |
| `CONTRACT_EXPIRING` | 44 | 44 | ✅ match |
| `CONTRACT_MISSING_DATE` | 4 | 4 | ✅ match |
| `END_BEFORE_START` | 2 | 2 | ✅ match |
| `INVALID_DATE` | 2 | 2 | ✅ match |

Expected bands: {'later': 944, 'within_90': 21, 'within_30': 4, 'within_60': 19, 'expired': 5, 'missing': 4, 'invalid': 2, 'ambiguous': 1}

## Document expiration — reference date 2026-11-01

| Finding code | Expected (ground truth) | HRFlow actual | Result |
|---|---:|---:|---|
| `DOC_DUPLICATE` | 1 | 1 | ✅ match |
| `DOC_EXPIRED` | 44 | 44 | ✅ match |
| `DOC_EXPIRING` | 85 | 85 | ✅ match |
| `DOC_MISSING_DATE` | 2 | 2 | ✅ match |
| `INVALID_DATE` | 1 | 1 | ✅ match |

Expected bands: {'expired': 44, 'Iqama:within_30': 14, 'Iqama:within_60': 9, 'Iqama:within_90': 13, 'later': 461, 'Passport:within_180': 43, 'Work Permit:within_60': 2, 'Work Permit:within_30': 2, 'Work Permit:within_90': 2, 'missing': 2, 'invalid': 1}

Boundaries verified individually: −1 day → expired; 0 (today) → within 30; 30 → within 30; 31 → within 60;
60 → 60; 61 → 90; 90 → 90; 91 → not flagged. Passport window 180: 180 flagged, 181 not. Bands are
exclusive (each item is counted in its nearest window only). `03/04/2027` is reported as ambiguous, never
guessed; `2026-02-30` and `31/02/2027` are invalid; Arabic-Indic `٢٠٢٧-٠٥-١٥` parses correctly.

## Department report

| Department | Expected employees | Actual |
|---|---:|---:|
| (blank) | 5 | 5 |
| Customer Service | 148 | 148 |
| Finance | 77 | 77 |
| Human Resources | 66 | 66 |
| IT | 94 | 94 |
| Logistics | 165 | 165 |
| Operations | 259 | 259 |
| Procurement | 58 | 58 |
| Sales | 128 | 128 |
| **Total** | **1000** | **1000** |

Basic Salary / Housing / Transport were excluded (sensitive) because *Include sensitive columns* was off.

## Merge files (UTF-8 CSV + Arabic-header Excel + Windows-1256 CSV)

* Rows in → out: 104 → 104 expected; all kept. Duplicate keys
  ['000412', '000413', '000414', '000415'] reported; conflicts (different salary)
  ['000414', '000415'] reported. Windows-1256 Arabic decoded after the encoding prompt.
* Column alignment proposed: {'Employee ID': ['0:Employee ID', '1:الرقم الوظيفي', '2:Emp No'], 'Full Name': ['0:Full Name', '1:الاسم', '2:Name'], 'Department': ['0:Department', '1:القسم', '2:Dept'], 'Job Title': ['0:Job Title', '1:المسمى الوظيفي'], 'Basic Salary': ['0:Basic Salary', '1:الراتب الأساسي', '2:Salary']}

## Messy employee register (Inspect → Clean → Validate)

* Import: 205 data rows × 12 columns (expected 205 × 12); the 2 title rows above the header were detected and skipped.
* Inspector: empty rows [54, 105, 156], exact duplicates ['207', '208'], duplicate-ID rows [28, 29, 30, 31, 65, 66, 207, 208], missing IDs [26, 27] — all found.
* Cleaning: 202 rows out (= 202 records; only the 3 empty rows removed, each
  listed); 830 logged changes {'CLEAN_WHITESPACE': 10, 'CLEAN_DIGITS': 4, 'CLEAN_DATE_FORMAT': 810, 'CLEAN_NUMBER_FORMAT': 1, 'CLEAN_DEPARTMENT_MAPPED': 2, 'CLEAN_EMPTY_ROW_REMOVED': 3}; 3 Arabic-digit IDs converted, 2 `HR Dept`
  mapped, missing IDs left blank (2), names not re-cased, duplicates kept.
* Validation: every planted logical error found at its row — see the table below.

| Finding code | Expected (ground truth) | HRFlow actual | Result |
|---|---:|---:|---|
| `NEGATIVE_VALUE` | 3 | 3 | ✅ match |
| `END_BEFORE_START` | 2 | 2 | ✅ match |
| `TERMINATION_BEFORE_HIRE` | 2 | 2 | ✅ match |
| `TERMINATED_WITHOUT_DATE` | 2 | 2 | ✅ match |
| `ACTIVE_WITH_PAST_TERMINATION` | 2 | 2 | ✅ match |
| `STATUS_UNKNOWN` | 1 | 1 | ✅ match |
| `HOURS_EXCEED` | 1 | 1 | ✅ match |
| `AGE_UNUSUAL` | 2 | 2 | ✅ match |
| `HIRE_DATE_FAR_FUTURE` | 1 | 1 | ✅ match |
| `MISSING_MANDATORY` | 4 | 4 | ✅ match |
| `OUT_OF_RANGE` | 4 | 4 | ✅ match |
| `INVALID_NUMBER` | 1 | 1 | ✅ match |
| `INVALID_DATE` | 2 | 2 | ✅ match |

Validation pairs: 27/27 expected findings matched on code and row, 0 unexpected.

## Ground-truth corrections made during the campaign (honesty note)

Five first-run mismatches were caused by mistakes in the QA generator, not in HRFlow. Each was traced, the
generator was corrected and the reason is kept here:

1. Arabic-digit amount `٧٥٠` was written while the employee’s transport allowance was 1000, so the gross
   no longer added up — HRFlow’s PAYROLL_TOTAL_MISMATCH (difference 250.00) was correct.
2. The 3-decimal basic salary also made the gross 3-decimal; HRFlow correctly reported precision on both.
3. Off-by-one row in the expected DOC_DUPLICATE (a row was appended after computing it).
4. A contract end date planted for the expiry test leaked into the messy register (end before start);
   HRFlow’s END_BEFORE_START was correct.
5. CONFLICTING_RECORD is documented as *same ID, different name*; the generator expected it for
   same-name/different-department. PAYROLL_STATUS_CONFLICT (payroll “Active” vs master “Terminated”) is a
   documented separate check and was added to the ground truth.

No expectation was changed to make HRFlow pass where HRFlow was wrong: those cases are defects
QA-D01 … QA-D13 in `DEFECT_LOG.md`, fixed in the code with regression tests.

---

# Release gates (rc.5): independent export validation and new ground truth

`qa/horizon/validate_exports.py` re-reads every exported report **without HRFlow's processing code**:
workbooks through `zipfile` (the exact stored number text, compared as `Decimal`) and openpyxl, CSV with
`csv`, PDF with PyMuPDF. Each exported finding is paired with an independently expected one on finding
type + employee ID + source row / date, and its numbers (minutes, days, differences, percentages) must
appear in the exported row. Financial tables are compared row by row and value by value.

**Result: 286 of 286 export checks passed.**

| Report | Checks passed |
|---|---:|
| payroll (en) | 17 / 17 |
| payroll (ar) | 18 / 18 |
| payroll via app window (en) | 10 / 10 |
| payroll via app window (ar) | 10 / 10 |
| attendance | 19 / 19 |
| attendance_master | 19 / 19 |
| attendance_daily | 16 / 16 |
| leave | 14 / 14 |
| monthly | 15 / 15 |
| compare | 12 / 12 |
| contracts | 17 / 17 |
| documents | 16 / 16 |
| contracts_hijri_ymd | 16 / 16 |
| contracts_hijri_dmy | 16 / 16 |
| department | 11 / 11 |
| department_branch | 10 / 10 |
| department_manager | 10 / 10 |
| department_branch_department | 1 / 1 |
| merge | 13 / 13 |
| clean | 12 / 12 |
| validate | 13 / 13 |
| formula injection | 1 / 1 |

Full list with expected and actual values: `docs/qa/results/export_validation.json`.

## Payroll: column totals in the Excel export (exact decimals)

| Column | Expected previous | Exported previous | Expected current | Exported current | Expected difference | Exported difference | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| Basic Salary | 16749000.75 | 16749000.75 | 16828289.375 | 16828289.375 | 79288.625 | 79288.625 | ✅ equal |
| Housing Allowance | 4191075.19 | 4191075.19 | 4193587.69 | 4193587.69 | 2512.50 | 2512.5 | ✅ equal |
| Transport Allowance | 719000 | 719000 | 722500 | 722500 | 3500 | 3500 | ✅ equal |

The same totals are printed in the PDF (`Basic Salary: 16828289.375` …) and were found there verbatim.

## Payroll: period comparison — all 31 rows, expected vs exported

Expected values come from the generator's own salary records (previous and current month), with the
documented rule *flagged when |difference| × 100 ≥ 10 × |previous|, or previous is 0*.

| Employee | Column | Previous (expected / exported) | Current (expected / exported) | Difference (expected / exported) | % (expected / exported) | Flagged (expected / exported) | Result |
|---|---|---|---|---|---|---|---|
| 000035 | Basic Salary | 37350 / 37350 | 39217.50 / 39217.5 | 1867.50 / 1867.5 | 5.00 / 5 | No / No | ✅ |
| 000059 | Basic Salary | 12200 / 12200 | 15860.00 / 15860 | 3660.00 / 3660 | 30.00 / 30 | Yes / Yes | ✅ |
| 000066 | Basic Salary | 6900 / 6900 | 8280.00 / 8280 | 1380.00 / 1380 | 20.00 / 20 | Yes / Yes | ✅ |
| 000111 | Basic Salary | 22150 / 22150 | 23257.50 / 23257.5 | 1107.50 / 1107.5 | 5.00 / 5 | No / No | ✅ |
| 000129 | Basic Salary | 19200 / 19200 | 20160.00 / 20160 | 960.00 / 960 | 5.00 / 5 | No / No | ✅ |
| 000133 | Basic Salary | 4650 / 4650 | 5812.50 / 5812.5 | 1162.50 / 1162.5 | 25.00 / 25 | Yes / Yes | ✅ |
| 000151 | Basic Salary | 9400 / 9400 | 10904.00 / 10904 | 1504.00 / 1504 | 16.00 / 16 | Yes / Yes | ✅ |
| 000196 | Basic Salary | 10600 / 10600 | 11130.00 / 11130 | 530.00 / 530 | 5.00 / 5 | No / No | ✅ |
| 000211 | Housing Allowance | 2675.00 / 2675 | -1250.00 / -1250 | -3925.00 / -3925 | -146.73 / -146.73 | Yes / Yes | ✅ |
| 000281 | Basic Salary | 23150 / 23150 | 24307.50 / 24307.5 | 1157.50 / 1157.5 | 5.00 / 5 | No / No | ✅ |
| 000298 | Basic Salary | 11550 / 11550 | 13167.00 / 13167 | 1617.00 / 1617 | 14.00 / 14 | Yes / Yes | ✅ |
| 000313 | Basic Salary | 13200 / 13200 | 14652.00 / 14652 | 1452.00 / 1452 | 11.00 / 11 | Yes / Yes | ✅ |
| 000321 | Basic Salary | 15650 / 15650 | 18467.00 / 18467 | 2817.00 / 2817 | 18.00 / 18 | Yes / Yes | ✅ |
| 000369 | Basic Salary | 13000 / 13000 | 13650.00 / 13650 | 650.00 / 650 | 5.00 / 5 | No / No | ✅ |
| 000378 | Basic Salary | 17200 / 17200 | 20984.00 / 20984 | 3784.00 / 3784 | 22.00 / 22 | Yes / Yes | ✅ |
| 000386 | Basic Salary | 23600 / 23600 | 25960.00 / 25960 | 2360.00 / 2360 | 10.00 / 10 | Yes / Yes | ✅ |
| 000397 | Basic Salary | 4000 / 4000 | 4200.00 / 4200 | 200.00 / 200 | 5.00 / 5 | No / No | ✅ |
| 000433 | Basic Salary | 7200 / 7200 | 10080.00 / 10080 | 2880.00 / 2880 | 40.00 / 40 | Yes / Yes | ✅ |
| 000465 | Basic Salary | 10000.00 / 10000 | 10999.50 / 10999.5 | 999.50 / 999.5 | 10.00 / 10 | No / No | ✅ |
| 000504 | Basic Salary | 5600 / 5600 | 15000.125 / 15000.125 | 9400.125 / 9400.125 | 167.86 / 167.86 | Yes / Yes | ✅ |
| 000509 | Basic Salary | 15550 / 15550 | 17105.00 / 17105 | 1555.00 / 1555 | 10.00 / 10 | Yes / Yes | ✅ |
| 000575 | Basic Salary | 11800 / 11800 | 17700.00 / 17700 | 5900.00 / 5900 | 50.00 / 50 | Yes / Yes | ✅ |
| 000657 | Basic Salary | 24950 / 24950 | 28692.50 / 28692.5 | 3742.50 / 3742.5 | 15.00 / 15 | Yes / Yes | ✅ |
| 000660 | Basic Salary | 9800 / 9800 | 10976.00 / 10976 | 1176.00 / 1176 | 12.00 / 12 | Yes / Yes | ✅ |
| 000673 | Basic Salary | 18600 / 18600 | 19530.00 / 19530 | 930.00 / 930 | 5.00 / 5 | No / No | ✅ |
| 000705 | Basic Salary | 24300 / 24300 | 25515.00 / 25515 | 1215.00 / 1215 | 5.00 / 5 | No / No | ✅ |
| 000793 | Basic Salary | 23400 / 23400 | 19890.00 / 19890 | -3510.00 / -3510 | -15.00 / -15 | Yes / Yes | ✅ |
| 000887 | Basic Salary | 10250 / 10250 | 10762.50 / 10762.5 | 512.50 / 512.5 | 5.00 / 5 | No / No | ✅ |
| 000893 | Basic Salary | 13300 / 13300 | 15029.00 / 15029 | 1729.00 / 1729 | 13.00 / 13 | Yes / Yes | ✅ |
| 000903 | Basic Salary | 8000.00 / 8000 | 8800.00 / 8800 | 800.00 / 800 | 10.00 / 10 | Yes / Yes | ✅ |
| 000914 | Transport Allowance | 0 / 0 | 750 / 750 | 750 / 750 | n/a / n/a | Yes / Yes | ✅ |

31 of 31 rows identical. Boundary cases: 000465 (+9.995 %, not flagged) and 000903 (+10.00 %, flagged).

## Payroll: financial findings — expected value vs exported explanation

| Finding | Employee | Expected | Exported explanation (Excel, English) |
|---|---|---|---|
| `PAYROLL_TOTAL_MISMATCH` | 000886 | difference 100.00 | "Gross Pay" is 28787.50 but Basic Salary, Housing Allowance, Transport Allowance, Overtime Amount add up to 28687.50 (difference 100.00). |
| `PAYROLL_TOTAL_MISMATCH` | 000632 | difference 0.01 | "Gross Pay" is 17875.01 but Basic Salary, Housing Allowance, Transport Allowance, Overtime Amount add up to 17875.00 (difference 0.01). |
| `PAYROLL_TOTAL_MISMATCH` | 000088 | difference -250.00 | "Gross Pay" is 14875.00 but Basic Salary, Housing Allowance, Transport Allowance, Overtime Amount add up to 15125.00 (difference -250.00). |
| `PAYROLL_TOTAL_MISMATCH` | 000852 | difference 1000.00 | "Gross Pay" is 27750.00 but Basic Salary, Housing Allowance, Transport Allowance, Overtime Amount add up to 26750.00 (difference 1000.00). |
| `PAYROLL_TOTAL_MISMATCH` | 000661 | difference -0.01 | "Gross Pay" is 24999.99 but Basic Salary, Housing Allowance, Transport Allowance, Overtime Amount add up to 25000.00 (difference -0.01). |
| `PAYROLL_TOTAL_MISMATCH` | 000844 | difference 37.50 | "Gross Pay" is 27037.50 but Basic Salary, Housing Allowance, Transport Allowance, Overtime Amount add up to 27000.00 (difference 37.50). |
| `OVERTIME_MISMATCH` | 000817 | difference 150.00 (amount) | Payroll overtime amount (3712.56) differs from approved overtime (3562.56) by 150.00. |
| `OVERTIME_MISMATCH` | 000800 | difference 150.00 (amount) | Payroll overtime amount (656.28) differs from approved overtime (506.28) by 150.00. |
| `OVERTIME_MISMATCH` | 000830 | difference 150.00 (amount) | Payroll overtime amount (3131.94) differs from approved overtime (2981.94) by 150.00. |
| `OVERTIME_MISMATCH` | 000322 | difference 150.00 (amount) | Payroll overtime amount (3312.74) differs from approved overtime (3162.74) by 150.00. |
| `OVERTIME_MISMATCH` | 000627 | difference 3 (hours) | Payroll overtime hours (10) differs from approved overtime (7) by 3. |
| `OVERTIME_MISMATCH` | 000154 | difference 3 (hours) | Payroll overtime hours (17) differs from approved overtime (14) by 3. |

## New ground truth (release gate 4)

| Workflow | Expected | Matched exactly | Missing | Unexpected | Value mismatches | Verdict |
|---|---:|---:|---:|---:|---:|---|
| Attendance — daily layout (one row per employee per day) | 24 | 24 | 0 | 0 | 0 | ✅ PASS |
| Contracts — Hijri dates (YMD, format hijri_ymd) | 20 | 20 | 0 | 0 | 0 | ✅ PASS |
| Contracts — Hijri dates (DMY, format hijri_dmy) | 20 | 20 | 0 | 0 | 0 | ✅ PASS |
| Department report — by branch | 4 | 4 | 0 | 0 | 0 | ✅ PASS |
| Department report — by manager | 33 | 33 | 0 | 0 | 0 | ✅ PASS |
| Department report — by branch and department | 35 | 35 | 0 | 0 | 0 | ✅ PASS |
| Department report — error cases | 2 | 2 | 0 | 0 | 0 | ✅ PASS |

Department errors: grouping by a column that does not exist → `err.columns_missing`; no group column →
`err.role_required` (both refused with a message, nothing produced).

### Attendance daily layout — expected findings

| Expected finding | Employee | Date / row | Minutes |
|---|---|---|---:|
| `LATE_ARRIVAL` | 000001 | 2026-10-05 | 11 |
| `LATE_ARRIVAL` | 000002 | 2026-10-07 | 45 |
| `EARLY_DEPARTURE` | 000003 | 2026-10-08 | 11 |
| `EARLY_DEPARTURE` | 000004 | 2026-10-12 | 120 |
| `OVERTIME_CANDIDATE` | 000005 | 2026-10-13 | 30 |
| `OVERTIME_CANDIDATE` | 000006 | 2026-10-15 | 95 |
| `MISSING_CHECK_OUT` | 000007 | 2026-10-18 |  |
| `MISSING_CHECK_IN` | 000008 | 2026-10-19 |  |
| `NO_PUNCHES_IN_ROW` | 000009 | 2026-10-20 |  |
| `NO_PUNCHES` | 000009 | 2026-10-20 |  |
| `NO_PUNCHES` | 000010 | 2026-10-21 |  |
| `WORK_ON_OFF_DAY` | 000011 | 2026-10-02 |  |
| `WORK_ON_OFF_DAY` | 000012 | 2026-10-22 |  |
| `INVALID_PUNCH_TIME` | 000014 | row 656 |  |
| `MISSING_CHECK_IN` | 000014 | 2026-10-26 |  |
| `LONG_SHIFT` | 000016 | 2026-10-28 |  |
| `OVERTIME_CANDIDATE` | 000016 | 2026-10-28 | 360 |
| `LATE_ARRIVAL` | 000017 | 2026-10-29 | 25 |
| `DUPLICATE_DAY_RECORD` | 000013 | row 803 |  |
| `DUPLICATE_PUNCH` | 000013 | 2026-10-25 |  |
| `DUPLICATE_PUNCH` | 000013 | 2026-10-25 |  |
| `INVALID_PUNCH_DATE` | 000015 | row 697 |  |
| `NO_PUNCHES` | 000015 | 2026-10-27 |  |
| `MISSING_ID` | — | row 804 |  |

All 24 matched (code, employee, date/row and exact minutes). Boundaries: 10 min late / early and 29 min
overtime were **not** flagged; 11 min late / early and 30 min overtime were.

### Hijri dates — conversion expected (Windows .NET Umm al-Qura) vs HRFlow

| Employee | Hijri (as written) | Expected Gregorian (.NET) | HRFlow converted | Days | Result |
|---|---|---|---|---:|---|
| 000201 | 1447/04/05 | 2025-09-27 | 2025-09-27 | -400 | ✅ |
| 000202 | 1448/04/21 | 2026-10-02 | 2026-10-02 | -30 | ✅ |
| 000203 | 1448/05/20 | 2026-10-31 | 2026-10-31 | -1 | ✅ |
| 000204 | 1448/05/21 | 2026-11-01 | 2026-11-01 | 0 | ✅ |
| 000205 | 1448/05/22 | 2026-11-02 | 2026-11-02 | 1 | ✅ |
| 000206 | 1448/06/20 | 2026-11-30 | 2026-11-30 | 29 | ✅ |
| 000207 | 1448/06/21 | 2026-12-01 | 2026-12-01 | 30 | ✅ |
| 000208 | 1448/06/22 | 2026-12-02 | 2026-12-02 | 31 | ✅ |
| 000209 | 1448/07/21 | 2026-12-30 | 2026-12-30 | 59 | ✅ |
| 000210 | 1448/07/22 | 2026-12-31 | 2026-12-31 | 60 | ✅ |
| 000211 | 1448/07/23 | 2027-01-01 | 2027-01-01 | 61 | ✅ |
| 000212 | 1448/08/21 | 2027-01-29 | 2027-01-29 | 89 | ✅ |
| 000213 | 1448/08/22 | 2027-01-30 | 2027-01-30 | 90 | ✅ |
| 000214 | 1448/08/23 | 2027-01-31 | 2027-01-31 | 91 | ✅ |
| 000215 | 1449/06/02 | 2027-11-01 | 2027-11-01 | 365 | ✅ |
| 000216 | 1450/12/05 | 2029-04-19 | 2029-04-19 | 900 | ✅ |

Also matched: Arabic-Indic digits (`١٤٤٨/…`) and the `هـ` suffix (valid); month 13, day 30 of a 29-day
month, year 1200 and a Gregorian year in a Hijri column → `INVALID_DATE`; empty → `CONTRACT_MISSING_DATE`.
The DD/MM/YYYY sheet gave identical results.

## Exclusions and how they are covered

* **PDF rows:** the PDF is a summary — one row per *unresolved* item (errors and items to review); rule
  warnings and information appear as counts per finding type. Checked: counts per severity and per type
  equal the validated Excel sheet, every unresolved employee ID is printed, critical amounts appear in
  full, and no text lies outside the page. Arabic PDF pages were rendered and inspected visually.
* **Arabic PDF per-type counts** are not parsed (shaped right-to-left labels); per-severity counts are.
* **Excel display:** the General number format rounds the *display* to the column width (16828289.38 for
  16828289.375); the stored value is exact and is what is compared.
* **Reports exported through the app window** (`outputs/gui/gate_payroll_*`) were exported as Excel and
  PDF only (no CSV) and validated with the same checks.
* **Inspector** results are counts and notices rather than financial values; covered by the ground-truth
  matching in the first part of this document.

## Performance impact (100,000 payroll rows, 2 cores)

| Build | CSV import | Column suggestion | Column check | Payroll run | Amount columns |
|---|---:|---:|---:|---:|---|
| rc.4 | 0.441 s | 0.0 s | — | 2.117 s | Basic Salary, Gross Pay |
| rc.5-same-mapping | 0.462 s | 0.067 s | 0.052 s | 2.115 s | Basic Salary, Gross Pay |
| rc.5 | 0.428 s | 0.071 s | 0.162 s | 3.125 s | Basic Salary, Housing Allowance, Transport Allowance |

Strict CSV parsing costs nothing measurable; with the same mapping the payroll run is unchanged. The
default rc.5 mapping compares three amount columns and verifies the gross formula, which is more
analysis (≈1 s more on 100,000 rows).
