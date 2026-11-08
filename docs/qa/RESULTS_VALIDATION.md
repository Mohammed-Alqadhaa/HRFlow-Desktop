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
