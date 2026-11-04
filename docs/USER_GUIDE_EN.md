# HRFlow Desktop — User Guide (English)

HRFlow Desktop checks, cleans, compares and reconciles HR spreadsheets on your own computer.
It never connects to the internet, needs no account and does not use AI: every result follows
fixed rules that are explained next to each finding.

> All screenshots in this guide use **synthetic** data. The example files are installed in
> `Start menu ▸ HRFlow Desktop - Example files` (or the `examples` folder of the installation).

![Home](screenshots/01_home_dark_en.png)

## 1. The workflow (same for every task)

1. **Choose a task** in the left menu (or on the Home page).
2. **Import** an Excel (`.xlsx`, `.xlsm`, `.xls`) or CSV file: drag it onto the dashed box or click
   **Choose file…**. Large files show a progress bar and a **Cancel** button.
3. **Preview** the data in the *Preview* tab. If the file has several worksheets, pick one.
   Title rows above the column headers are skipped automatically; set **Header row** if needed.
4. **Confirm the columns.** HRFlow suggests which column is the employee ID, department, date…
   (English and Arabic headers are recognised). Correct any suggestion. `*` marks required columns.
5. **Set the options** (date format, grace periods, thresholds…).
6. Click **Run**. Processing happens in the background; the window stays usable.
7. **Review** the results: key figures, findings by severity, before/after changes and output tables.
   Click a finding to see its full explanation, file, row and value.
8. Click **Review and export…** to see the pre-export review, choose Excel / CSV / PDF and save.

Your original files are **never modified**. Reports are written to a new file, and only appear once
complete (a failed export never leaves a half-written file).

![Import and column mapping](screenshots/02_cleaner_import_mapping_en.png)

### Severities

| Severity | Meaning |
|---|---|
| **Error** | Definitely wrong or impossible (invalid date, end before start, missing employee ID). |
| **Needs review** | Possibly wrong or unresolved — a person must decide (duplicates, missing punches, ambiguous dates). |
| **Rule warning** | Result of a rule you configured (late arrival, contract expiring in 30 days, value outside range). |
| **Info** | Neutral information or a safe change that was applied. |

### Dates

HRFlow never guesses an ambiguous date. In *Automatic* mode it accepts real Excel dates,
`2026-03-25`, `2026/03/25`, and `25/03/2026` style dates **only when the file proves the order**
(a day above 12 appears). Values like `03/04/2026` are reported as *ambiguous* until you choose
*Day/Month/Year* or *Month/Day/Year*. Years such as `1447` are flagged as possibly Hijri; choose a
**Hijri** format (Umm al-Qura calendar) to convert them. Arabic-Indic digits (`٢٥/٠٣/٢٠٢٦`) are understood.

## 2. File Inspector

**Inspect file** shows rows, columns, each column's detected type, missing values, empty rows,
exact duplicate rows, duplicate IDs, invalid dates/numbers/times and columns with leading zeros
(identifiers such as `000123` are always kept as text).

**Logical validation** finds impossible or suspicious values: duplicate IDs, missing mandatory
fields, contract end before start, termination before hire, negative salary or hours, more than
24 hours a day, inconsistent status (terminated without a date, active after termination),
unusual ages and unusually high/low values. Configure **Allowed ranges** as business rules, e.g.:

```
Basic Salary: 3000..60000
Hours: 0..12
```

## 3. Data Cleaner

Safe formatting changes are applied to the cleaned file and listed in the *Before / after* tab:
extra spaces, Arabic-Indic digits in ID/date/number columns, dates to `YYYY-MM-DD`, times to
`HH:MM`, numbers without thousands separators, and department names you map, for example:

```
HR Dept = Human Resources
الموارد = الموارد البشرية
```

Everything else is **reported, not changed**: missing IDs (never filled in), duplicates, same ID
with different names, same name with different IDs, department spelling variants, invalid values.
Completely empty rows are removed (each is listed). Exact duplicate rows are removed **only** if you
tick that option and confirm.

![Cleaner results](screenshots/03_cleaner_results_en.png)
![Before and after](screenshots/04_cleaner_before_after_en.png)

## 4. Attendance

Import a **punch log** (one row per clock event: employee, date + time or a timestamp, optional
IN/OUT) or a **daily** file (one row per employee per day with check-in and check-out). *Automatic*
layout detects which one you mapped. Configure working days, the default shift, grace periods,
overtime threshold, holidays and the period. Optionally import a **shift schedule**
(employee, shift start, shift end) and **leave records**.

* Late arrival, early departure, overtime candidates, work on weekends/holidays and duplicate
  punches are *rule warnings*.
* Missing check-in/out, single punches, unusually long shifts and **days without any punch** are
  *needs review*. A day without punches is **never classified as absence** automatically.
* Overnight shifts (e.g. 22:00–06:00) are supported. A punch belongs to the work day that starts
  *Day boundary* minutes before the shift start (default 240), so a 06:00 punch closes the previous
  night shift.
* Days covered by **approved** leave are marked *covered by leave*; attendance on an approved leave
  day is flagged for review.

![Attendance](screenshots/06_attendance_results_en.png)

## 5. Leave Reconciliation

Compares leave records with attendance and employee master data: duplicate leave, overlapping
leave, end before start, leave before hire or after termination, unknown employees, conflicting or
unknown statuses, and attendance during approved leave. **Leave counts as approved only when its
status says so** (e.g. *Approved*, *معتمدة*), or when you explicitly confirm the file contains
approved leave only. Leave balances are never changed.

## 6. Payroll Check

A pre-check of payroll **inputs** — it never changes amounts, never calculates deductions and
never submits payments. It finds duplicates, missing IDs, missing required fields, invalid,
negative or over-precise amounts, totals that do not equal their components, changes from the
previous period above your threshold (percentage and/or amount), new or missing employees,
overtime that differs from the approved overtime file, and employees paid although terminated in
the master data. All money arithmetic uses exact decimals.

![Payroll (Arabic)](screenshots/10_payroll_results_ar.png)

## 7. File Comparison

**Compare two files** matches records by the key column(s) you choose (composite keys such as
*Employee ID + Month* are supported) and lists added, removed and modified records with old value,
new value, column, record key and row numbers in both files. Rows with missing or duplicated keys
are reported and excluded from matching instead of being guessed. Matching by name only is warned
against when an ID column exists.

**Month-to-month changes** classifies differences in HR terms: new employees, employees missing
from the latest month (*needs review — not assumed terminated* unless the data contains a
termination status or date), department, job title, salary (with exact difference) and status changes.

![Comparison](screenshots/07_compare_changes_en.png)

## 8. File Merger

Add files from several branches, departments, periods or worksheets. Columns with the same meaning
are aligned automatically (also between English and Arabic headers); correct any line or choose
*(exclude)*. Every row is kept, with optional *Source file* and *Source row* columns. Choose key
columns to report duplicates and conflicting values across files.

![Merger](screenshots/08_merger_alignment_en.png)

## 9. Expiration Checks

**Contract expiration** lists expired contracts and contracts expiring within your warning periods
(default 30/60/90 days), plus missing and invalid dates, with days remaining and review status.
**Document expiration** does the same for Iqama, passport, work permit, licences or any document
type — either one row per document or one expiry column per type — with optional per-type periods
(`Passport: 180`). Days are counted from the **reference date** printed on the report. HRFlow does
not contact any government system and does not verify document validity.

![Contracts](screenshots/11_contracts_light_en.png)

## 10. Reports

**Department reports** group records by department, branch, manager, status or any column and
create one worksheet per group, a combined sheet and a missing-data summary. Pay, bank and identity
columns are **excluded by default**; including them requires explicit confirmation.

## 11. Exporting

The pre-export review shows input/output record counts, valid/invalid records, duplicates, missing
values, changes, unresolved items, the files used and the rules applied. Unresolved issues are
always stated — HRFlow never shows a plain success message when items remain open.

* **Excel**: summary sheet, *Unresolved* sheet, *All findings*, change log and output tables, with
  frozen headers, filters and sized columns. Arabic reports use right-to-left sheets.
* **CSV**: one table, UTF-8 (opens correctly in Excel), formula-like text is neutralised.
* **PDF**: a printable summary with key figures, rules and exceptions.

![Pre-export review](screenshots/05_pre_export_review_en.png)

## 12. Saved Profiles

After setting up a recurring file (e.g. the monthly attendance export), click **Save as profile…**.
The profile stores column names, mappings, date formats, keys and options — **never employee
data**. When you later import a similar file, HRFlow suggests the profile; if the columns changed,
it shows what is missing or new and asks you to confirm. Manage profiles under **Saved Profiles**
(rename, delete, import/export as JSON).

## 13. Settings

Language (English / العربية), dark or light theme, report language, maximum file size, default
export folder and whether numbers/dates are written as Excel values. Settings are stored in
`%APPDATA%\HRFlow`; logs (with no employee data) in `%LOCALAPPDATA%\HRFlow\logs`.

## 14. Limitations

* Excel identifiers that were stored as **numbers** with a display format (e.g. `00123` shown via a
  custom number format) are read as the number (`123`); store identifiers as text in the source.
* Formula cells are read from the values saved by Excel; formulas are never recalculated.
* Hijri conversion covers the Umm al-Qura calendar range supported by the `hijridate` library
  (approx. 1343–1500 AH).
* Very large exports are limited by Excel's 1,048,576-row sheet limit.
