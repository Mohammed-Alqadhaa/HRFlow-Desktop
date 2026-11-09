# HRFlow Desktop — User Guide (English)

HRFlow Desktop checks, cleans, compares and reconciles HR spreadsheets on your own computer.
It never connects to the internet, needs no account and does not use AI: every result follows
fixed rules that are explained next to each finding.

> All screenshots in this guide use **synthetic** data. The example files are installed in
> `Start menu ▸ HRFlow Desktop - Example files` (or the `examples` folder of the installation).

![Home](screenshots/01_dashboard_dark_en.png)

## 1. Getting around

* **Sidebar** (left; right in Arabic): *Dashboard*, then the pages grouped under **Files**
  (*Inspect File*, *Compare & Merge*), **People** (*Employee Data*, *Attendance & Leave*, *Expiry
  Checks*) and **Pay & reports** (*Payroll Check*, *Reports*), and *Settings*. Each page has its own
  colour, and a small badge shows the result of its latest run — red for errors, amber for items to
  review, green *Clean*. Collapse it to icons with the arrow at its top or **Ctrl+B**; on narrow
  windows it collapses automatically.
* **Top bar:** **Search** (**Ctrl+K**) finds any task, saved workflow or action by name; the gear opens
  Settings; the sun/moon switch changes between the light and dark theme.
* **Dashboard** shows only real information from your own recent runs: four key figures (open
  items, errors, items expiring within 30 days in the latest contract or document check, runs in the
  last 7 days), each saying which runs it covers (point at *Open items* or *Errors* for the list); an *Activity* chart (last 7 or 30 days — point at a bar for details); *Findings* by
  severity for the latest run of each task, with *View details*; and *Recent runs* — click a row or
  **Open** to reload the same files and settings and run again, or filter by task. *Inspect a file* and
  *Quick run* (saved workflows) are at the top right. Before your first run the cards show zeros and
  "No runs yet" instead of sample data.

## 2. The workflow (same for every task)

Every task page has the same layout: the title with **Workflows**, **Options** and **Run** at the top
right, your input files as cards across the top, then the results. The steps are always
**Import → Configure → Run → Review → Export**.

1. **Import.** Drag an Excel (`.xlsx`, `.xlsm`, `.xls`) or CSV file onto a file card or click
   **Browse…** (**Ctrl+O**). Large files show progress and can be cancelled. The file
   card's **⋯** menu lets you replace the file, add more files or set the **Header row** (title rows
   above the headers are skipped automatically). If a file has several worksheets you are asked which one.
   **CSV files are checked strictly:** a quotation mark that is never closed, text after a closing quote,
   or a line with more or fewer fields than the header means values would be merged or shifted, so the
   file is **not imported** and the message names the line to fix (open the file in Excel and save it
   again, or correct that line). Multi-line text inside quotes is fine.
2. **Preview.** The file appears in the results card (*Data* view) straight away.
3. **Configure.** Open **Options** (**Ctrl+L**). Under **Columns**, HRFlow has already matched the employee ID, department, date…
   (English and Arabic headers are recognised); a counter shows how many are matched and which
   required ones are missing. Essential **Options** are shown; less common ones are under
   **Advanced options**. The ⓘ icons explain each setting.
4. **Run** (**Ctrl+Enter** or the **Run** button). Processing happens in the background; the window
   stays usable. If something is missing, a line under the file cards says exactly what
   (*Still needed: …*).
5. **Review.** Four cards show *Rows checked*, *Errors*, *To review* and *Warnings*; click one to see
   only those issues. Switch the view with **Data / Issues / Results / Changes**, filter with the chips (by severity or
   issue type), search with **Ctrl+F**, and open the **Details** panel (**Ctrl+I**) to see the full
   explanation, file, row, column and the other issues of the same row. **Show in data** jumps to the
   row in the original file, where problem cells are highlighted.
6. **Export** (**Ctrl+E**) opens *Review before export*: counts, unresolved items, files and rules
   used, then the choice of Excel report, PDF summary or CSV table.

The **Options** card closes after a run so the table gets the full width; reopen it with **Options**
or **Ctrl+L**. Your original files are **never
modified**. Reports are written to a new file and only appear once complete (a failed export never
leaves a half-written file).

![Import and column mapping](screenshots/02_workspace_import_en.png)
![Issues and filters](screenshots/03_issues_filters_en.png)
![Details panel](screenshots/04_inspector_en.png)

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

## 3. File Inspector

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

## 4. Data Cleaner

Safe formatting changes are applied to the cleaned file and listed in the *Changes* view:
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

![Cleaned results](screenshots/05_cleaned_results_en.png)

## 5. Attendance

Import a **punch log** (one row per clock event: employee, date + time or a timestamp, optional
IN/OUT) or a **daily** file (one row per employee per day with check-in and check-out). *Automatic*
layout detects which one you mapped. Configure working days, the default shift, grace periods,
overtime threshold, holidays and the period. Optionally import a **shift schedule**
(employee, shift start, shift end), **leave records** and the **employee master data** (employee ID,
optionally hire and termination dates). With the employee master, employees who have no punches at all are
reported too, days before hire or after termination are not expected working days, and IDs that are not in
the master are flagged.

* Late arrival, early departure, overtime candidates, work on weekends/holidays and duplicate
  punches are *rule warnings*.
* Missing check-in/out, single punches, unusually long shifts and **days without any punch** are
  *needs review*. A day without punches is **never classified as absence** automatically.
* Overnight shifts (e.g. 22:00–06:00) are supported. A punch belongs to the work day that starts
  *Day boundary* minutes before the shift start (default 240), so a 06:00 punch closes the previous
  night shift.
* Days covered by **approved** leave are marked *covered by leave*; attendance on an approved leave
  day is flagged for review.

![Attendance](screenshots/07_attendance_highlights_en.png)

## 6. Leave Reconciliation

Compares leave records with attendance and employee master data: duplicate leave, overlapping
leave, end before start, leave before hire or after termination, unknown employees, conflicting or
unknown statuses, and attendance during approved leave. **Leave counts as approved only when its
status says so** (e.g. *Approved*, *معتمدة*), or when you explicitly confirm the file contains
approved leave only. Leave balances are never changed.

## 7. Payroll Check

A pre-check of payroll **inputs** — it never changes amounts, never calculates deductions and
never submits payments. It finds duplicates, missing IDs, missing required fields, invalid,
negative or over-precise amounts, totals that do not equal their components, changes from the
previous period above your threshold (percentage and/or amount), new or missing employees,
overtime that differs from the approved overtime file, and employees paid although terminated in
the master data. All money arithmetic uses exact decimals.

**Column check.** Because a wrong column gives a correct-looking but wrong report, the payroll page shows
a *Column check* panel under **Options** before you run: which column is the employee ID, which amounts
are compared month to month (basic salary and allowances), which column is the **gross total** and which
components add up to it (suggested only when the file's own values confirm it), and which approved
overtime columns are compared. Problems are listed in the panel:

* ✕ **must be corrected** — e.g. a required column is missing, one column is used for two different
  things, the gross total is one of its own components, a column chosen as an amount contains no numbers,
  or a saved workflow refers to a column the new file does not have;
* **!** **needs your confirmation** — e.g. the gross total and its components are both compared (one pay
  change would be reported twice), the gross formula holds for few rows, or two columns look alike.
  Tick **I have checked these columns** to continue;
* *i* information only.

The confirmation applies to exactly these columns and file layouts. A saved workflow keeps it: next
month's file with the same layout runs without a question, a changed layout is checked again.

![Payroll (Arabic)](screenshots/12_payroll_ar.png)

## 8. File Comparison

**Compare two files** matches records by the key column(s) you choose (composite keys such as
*Employee ID + Month* are supported) and lists added, removed and modified records with old value,
new value, column, record key and row numbers in both files. Rows with missing or duplicated keys
are reported and excluded from matching instead of being guessed. Matching by name only is warned
against when an ID column exists.

**Month-to-month changes** classifies differences in HR terms: new employees, employees missing
from the latest month (*needs review — not assumed terminated* unless the data contains a
termination status or date), department, job title, salary (with exact difference) and status changes.

![Comparison](screenshots/08_compare_en.png)

## 9. File Merger

Add files from several branches, departments, periods or worksheets. Columns with the same meaning
are aligned automatically (also between English and Arabic headers); correct any line or choose
*(exclude)*. Every row is kept, with optional *Source file* and *Source row* columns. Choose key
columns to report duplicates and conflicting values across files.

![Merger](screenshots/09_merge_alignment_en.png)

## 10. Expiration Checks

**Contract expiration** lists expired contracts and contracts expiring within your warning periods
(default 30/60/90 days), plus missing and invalid dates, with days remaining and review status.
**Document expiration** does the same for Iqama, passport, work permit, licences or any document
type — either one row per document or one expiry column per type — with optional per-type periods
(`Passport: 180`). Days are counted from the **reference date** printed on the report. HRFlow does
not contact any government system and does not verify document validity.

![Contracts](screenshots/15_contracts_light_en_1366.png)

## 11. Reports

**Department reports** group records by department, branch, manager, status or any column and
create one worksheet per group, a combined sheet and a missing-data summary. Pay, bank and identity
columns are **excluded by default**; including them requires explicit confirmation.

## 12. Exporting

The pre-export review shows input/output record counts, valid/invalid records, duplicates, missing
values, changes, unresolved items, the files used and the rules applied. Unresolved issues are
always stated — HRFlow never shows a plain success message when items remain open.

* **Excel**: summary sheet, *Unresolved* sheet, *All findings*, change log and output tables, with
  frozen headers, filters and sized columns. Arabic reports use right-to-left sheets.
* **CSV**: one table, UTF-8 (opens correctly in Excel), formula-like text is neutralised.
* **PDF**: a printable summary with key figures, rules and exceptions.

![Pre-export review](screenshots/06_pre_export_review_en.png)

## 13. Saved workflows

After setting up a recurring file (e.g. the monthly attendance export), open **Workflows ▸ Save as
workflow…** in the task. A workflow stores column names, mappings, date formats, keys and options —
**never employee data**. When you later import a similar file, HRFlow offers to apply it; if the
columns changed, it shows what is missing or new and asks you to confirm. A saved column that the new
file does not have is never dropped silently: the task says which column to choose again before it can
run. On **Home**, **Quick run**
lists your workflows: *Run with new file* asks for this month's file, applies the workflow and runs
the task in one step. Manage workflows under **Settings ▸ Saved workflows** (rename, delete,
import/export as JSON).

## 14. Monthly Operations

*Monthly Operations* (sidebar, under the Dashboard) takes one month's payroll or attendance from the
imported files to a reviewable closing package. The standalone tools stay available for one-off checks.

1. **New operation** — choose the month, *Payroll closing* or *Attendance & leave closing*, the workspace
   folder for the packages and, optionally, a name and a saved workflow whose column choices and settings
   are used as a starting point.
2. **Files** — choose each file on its card. Payroll needs the current payroll, the previous payroll and
   the employee master; approved overtime is optional. Attendance needs the attendance file; the shift
   schedule, approved leave and employee master are optional (with a leave file, leave reconciliation runs
   too). Each card shows the file's fingerprint, rows, columns, a preview and the column mapping
   (payroll: the *Column check*). HRFlow re-checks the fingerprint every time it uses a file; if the file
   was edited, the card says so and nothing is used until you choose **Use the new version**.
3. **Checks** — set the few company settings and press **Run checks**. Every finding becomes a *case*.
   Running again updates the same cases; a finding that disappears closes its case.
4. **Resolve** — the Resolution Center lists the cases (filters and categories on the left). Open a case
   to see the original value and decide:
   * **Propose correction** (with a reason): a replacement amount (exact, with at most the configured
     decimals), the record to keep for a duplicate employee, leaving a terminated employee's record out,
     or a check-out / check-in time; then **Accept for output** or **Reject correction**.
   * **Confirm correct** (a reason is required for critical cases), **Request review**, **Defer** (with a
     reason) or, for non-critical cases, **Record exception** (with a reason).
   Several selected cases can be confirmed, deferred, sent for review or given an exception together;
   critical cases and all corrections are decided one at a time. Lateness and absences are never
   "corrected": confirm them with an explanation, ask for review or leave them open. Each decision is
   recorded on this PC with your name label (top right); it is not an approval and not a payment instruction.
5. **Output** — shows the proposed output: the source plus **accepted** corrections only, with record
   counts reconciled. **Re-check output** runs the same checks on it; problems the corrections introduce
   (for example a gross total that no longer adds up) appear as new cases. Choose a **destination format**:
   *Keep the source layout* or a Bridge format that renames, orders and formats columns for another
   system (see *Output formats*). The preview shows exactly the rows the file will contain; export is
   possible only when validation passes.
6. **Closing** — the checklist shows each gate with its status and a link to fix it. Critical findings must
   be resolved (deferring does not count); open non-critical items need a recorded reason. When every gate
   passes, **Prepare closing package** writes and verifies `HRFlow_Closing_YYYY-MM` in the workspace folder:
   the proposed file, the changes file, resolved and pending exceptions, the audit log, a PDF summary and
   a manifest with checksums. If anything changes afterwards (a file, a column, a setting, a decision or the
   destination format), the operation shows *Reopened* and the package is marked outdated; earlier packages
   are kept.

You can close HRFlow at any time and reopen the operation later; decisions and history are kept. Deleting
an operation (trash icon on its card) removes its cases and history from HRFlow but not the packages in
your folder.

## 15. Settings

Changes are saved immediately.

* **Appearance:** language (English / العربية), dark or light theme, **Reduce motion** (turns off
  animations).
* **Reports and files:** report language, maximum file size, default export folder and whether
  numbers/dates are written as Excel values.
* **Privacy:** *Keep a list of recent work on this PC* and **Clear recent work**. Recent work stores
  file locations, column choices and issue counts — never cell values.

Settings, workflows and recent work are stored in `%APPDATA%\HRFlow`; logs (with no employee data)
in `%LOCALAPPDATA%\HRFlow\logs`. Changing the language or theme rebuilds the window, so files that
are open in a task need to be loaded again (or reopened from *Recent work*).

### Keyboard shortcuts

| Keys | Action |
|---|---|
| Ctrl+K | Search tasks, workflows and actions |
| Ctrl+O | Choose a file |
| Ctrl+Enter / F5 | Run |
| Ctrl+E | Review and export |
| Ctrl+F | Search the table |
| Ctrl+I | Details panel |
| Ctrl+L | Show or hide setup |
| Ctrl+B | Collapse or expand the sidebar |
| Ctrl+1 … Ctrl+7 | Go to a task group (Inspect File … Reports) |
| Alt+Home | Home |
| Ctrl+, | Settings |
| Esc | Close the details panel or dialog |

## 16. Limitations

* Excel identifiers that were stored as **numbers** with a display format (e.g. `00123` shown via a
  custom number format) are read as the number (`123`); store identifiers as text in the source.
* Formula cells are read from the values saved by Excel; formulas are never recalculated.
* Hijri conversion covers the Umm al-Qura calendar range supported by the `hijridate` library
  (approx. 1343–1500 AH).
* Very large exports are limited by Excel's 1,048,576-row sheet limit.
