# HRFlow Desktop 1.2.0 — Release Candidate 1 (HRFlow Operations)

**Date:** 2026-11-09 · **Installer:** `HRFlow-Desktop-1.2.0-rc.1-Setup.exe` · **Status:** private release
candidate for the product owner's review — 1.0.0 remains the stable release; all 1.1.0 release candidates
are unchanged.

HRFlow now helps finish the month, not only find the problems: a **monthly operation** takes a payroll or
attendance month from the imported files through review decisions to a **verified closing package** with
the proposed file in the format another system expects. Details: [`docs/operations/`](operations/).

## New

* **Monthly Operations** — create an operation for a month, import the files once (fingerprinted and
  re-verified every time they are used), confirm the columns, run the existing checks.
* **Resolution Center** — every finding becomes a case: propose a corrected amount or time, choose the
  record to keep for a duplicate, leave a terminated employee's line out, confirm a value as correct,
  request review, defer, or record an exception for non-critical items — each with a reason and a history.
  Financial corrections are decided one case at a time.
* **Proposed output and re-check** — only accepted corrections are applied; record counts are reconciled;
  the same checks run again on the corrected data, and problems the corrections introduce become cases.
* **HRFlow Bridge** — save a destination format once (column names and order, date/time/decimal formats,
  value maps, leading zeros, unique keys) and reuse it next month; amounts are never rounded and a gross
  amount mapped into a basic-salary column must be confirmed.
* **Monthly Closing** — a checklist of 10 gates with links to each blocker; the package is prepared only
  when they pass, verified after writing, and marked outdated if anything changes later.
* **Attendance & leave closing** on the same framework (proposed punches with recalculated days).

Decisions are recorded locally with an optional name label. A package is a set of proposed files for HR
review — not an approval and not a payment instruction. Everything stays offline.

## Verification

* 305 automated tests passed (32 new); Ruff and mypy clean. Acceptance scenarios A–H covered.
* Independent validation on the synthetic 1,000-employee company: payroll closing 26/26, attendance &
  leave closing 16/16 (expected values from the raw cells, not from HRFlow code).
* 60 screenshots of the real window (English, Arabic, light theme).
* 100,000 payroll rows: checks 3 s, ~4,500 cases in 0.2 s, a decision in under 2 ms, closing evaluation
  6–7 s and package 10 s on two performance cores (26 s / 35 s on two efficiency cores).

## Known limitations

* No authenticated approvals; gates are fixed (not configurable per company).
* Overnight-shift check-outs on the next calendar day cannot be proposed (the gate refuses such a
  correction).
* Employee-data, department and expiry operations and saved recurring operations are not built yet.
* Not tested on a physical low-end office PC; installer not code-signed.

**SHA-256** `HRFlow-Desktop-1.2.0-rc.1-Setup.exe` (65,267,553 bytes): `BFAE2D5D921C3FE82031330ADA0AF7191628CDA570E94661ED70EB0EF96B04EA`

---

# HRFlow Desktop 1.1.0 — Release Candidate 5 (final release gates)

**Date:** 2026-11-08 · **Installer:** `HRFlow-Desktop-1.1.0-rc.5-Setup.exe` · **Status:** release candidate for a
controlled pilot — 1.0.0 remains the stable release; rc.1 … rc.4 are unchanged.

rc.5 resolves the four concerns of the independent review of rc.4 (malformed CSV, payroll column mapping,
export validation depth, real-application coverage). Full report: [`docs/qa/QA_REPORT.md`](qa/QA_REPORT.md).

## Fixed

* **Malformed CSV files are refused, never imported wrongly.** An unclosed or broken quotation mark, or a line
  with more or fewer fields than the header, used to merge employees into one cell or shift values into other
  columns. HRFlow now refuses such a file and names the line to fix (English and Arabic). Valid CSV — quoted
  commas, multi-line text, escaped quotes, Arabic UTF-8, Windows-1256, UTF-16 — imports as before.
* **Payroll column check.** The payroll page shows what each column is used for before you run: employee ID,
  amounts compared month to month, the gross total and its components, approved overtime. Conflicts (e.g. the
  gross total as one of its own components, an ID or hours used as money) block the run; risky choices (e.g.
  gross and its components both compared, so one change is reported twice; similarly named columns) need one
  tick to confirm. Suggestions now keep the gross total separate, recognise *Approved Hours / Approved Amount*
  and more English/Arabic headers. Saved workflows keep the confirmation and are re-checked on every new file.
* **Saved workflows never drop a column silently** when the new file no longer has it — the task says which
  column to choose again.
* **Arabic PDF:** no crash on text containing Unicode direction marks; negative amounts and dates read
  correctly (`-250.00`, `2026-10-05`).
* Column-check panel redraw; a distinct title for leave records without an employee ID.

## Verification

* 273 automated tests passed (50 new); Ruff and mypy clean.
* The 1,097 independently expected findings of the 12 workflows still match exactly; new ground truth for the
  daily attendance layout (24/24), Hijri dates (20/20, conversions equal to Windows' Umm al-Qura calendar) and
  department reports by branch / manager (4, 33 and 35 groups exact).
* 286/286 independent checks of the exported Excel, CSV and PDF content (payroll totals and every comparison
  row exact to the last decimal), English and Arabic, including reports exported through the app window.
* Installer on this PC and on a clean GitHub Actions runner: install, launch, self-test 22/22 (now including
  payroll with the column check, a refused malformed CSV and the main window driven off-screen), uninstall.
* Hands-on operation of the installed copy could not be performed (desktop control not granted).

## Known limitations

* Before stable: one hands-on run in the installed copy, a pilot on the target PCs, a code-signed installer.
* A quoted multi-line value that contains as many delimiters as a whole record is refused (save as `.xlsx`).

**SHA-256** `HRFlow-Desktop-1.1.0-rc.5-Setup.exe`: `30196E751673EAF5A83812537EEB32EB7DFC47B20DF6ED96D5E3E8918A648B05`

---

# HRFlow Desktop 1.1.0 — Release Candidate 4 (real-world QA)

**Date:** 2026-11-08 · **Installer:** `HRFlow-Desktop-1.1.0-rc.4-Setup.exe` · **Status:** release candidate for
product-owner review — 1.0.0 remains the stable release; rc.1, rc.2 and rc.3 are unchanged.

rc.4 is the result of a full practical QA campaign on rc.3 with a synthetic 1,000-employee company, independently
calculated expected results, the real application window in English and Arabic, exports opened in Excel and
rendered PDFs. The design is the rc.3 design. Full report: [`docs/qa/QA_REPORT.md`](qa/QA_REPORT.md).

## Fixed (13 defects found by the campaign)

* **Month-to-month / Compare:** an employee listed twice in one file is no longer reported as *missing* or
  *removed* — a duplicated key is left out of matching in both files.
* **Readable statuses:** the *Status* and *Issues* columns (daily attendance, leave records, exceptions by
  department) showed raw message templates such as “Arrived at {time} …” in the app and in every export; they
  now show “Late arrival”, “Missing check-out”, …
* **Export no longer hangs** in a folder without write permission, and a report that is open in Excel gives a
  clear “close it or choose another name” message.
* **Payroll:** a change of +9.995 % is no longer flagged at a 10 % threshold (the percentage was rounded before
  the comparison); the report states that column totals count one record per employee.
* **CSV:** a missing closing quote that merges records into one cell is now reported for review.
* **Searching a result table** finds what the table shows (e.g. “Late arrival”).
* **Password-protected workbooks** get a clear explanation; Arabic tables keep file names in order; layout rules
  and blank departments are printed as words; dashboard totals list the runs they include (tooltip).

## New

* **Attendance — optional employee master file:** employees in the list who have no punches at all are reported
  (as *no punches — review*, never as absence); days before hire or after termination are not expected working
  days; punches outside employment and IDs not in the list are flagged. Without the file nothing changes.

## Verification

* 223 automated tests passed (18 new regression tests); Ruff and mypy clean.
* 13 task runs on the synthetic company matched **1,097 of 1,097** independently expected findings, with exact
  minutes, amounts, percentages and day counts; payroll totals identical to the last decimal.
* 27 edge and failure cases, 5 end-to-end scenarios (English and Arabic), saved workflow + Quick run identical to a
  manual run, dashboard figures reconciled with history, no network connections, no HR values in logs.
* Performance (2 cores): 100,000 rows — import 2.4 s, cleaning 2.5 s, Excel export 11.8 s, peak 394 MB; the
  window stays responsive (longest pause 26 ms).
* Installer on this PC: install without admin rights, launch with Python removed from PATH, self-test 16/16,
  clean uninstall. Hands-on workflows in the installed copy could not be driven automatically (desktop control
  not granted); the same build's code was driven in the GUI from source and by the frozen self-test.
* GitHub Actions on a clean Windows Server runner: 223 tests passed; installer built, installed, launched
  (4.8 s, 149 MB) and self-tested 16/16.

## Known limitations

* Ready for a controlled pilot, not yet production: not tested on a physical low-end PC or a clean consumer
  Windows image; the installer is not code-signed.
* Column mapping proposals must be confirmed (e.g. payroll overtime approval columns are not recognised
  automatically). See `docs/qa/QA_REPORT.md` § C for the complete list.

**SHA-256** `HRFlow-Desktop-1.1.0-rc.4-Setup.exe`: `D2829CD2DDAEBD93E0A1F2BB33DF081F2F1CEF298B2D8CE451A9FD087AB91519`

---

# HRFlow Desktop 1.1.0 — Release Candidate 3 (simplified design)

**Date:** 2026-11-08 · **Installer:** `HRFlow-Desktop-1.1.0-rc.3-Setup.exe` · **Status:** release candidate for product-owner
review — 1.0.0 remains the stable release; rc.1 and rc.2 are unchanged.

rc.3 follows the product owner's feedback on rc.2 — *"make it simple … I don't want it to be
confusing"* — and a reference dashboard they supplied: near-black surfaces, one violet accent, few
plain sections, hairline borders. Tasks, rules, findings, reports and every safety and privacy
guarantee are unchanged.

## What changed

* **Night Violet theme:** near-black dark theme and a clean white light theme, one violet accent,
  thin borders instead of glows and shadows; no zebra striping in tables.
* **Top bar:** search with its Ctrl K hint, Settings, and a sun/moon light/dark switch (it keeps you
  on the page you are on).
* **Dashboard, simplified:** page title with *Inspect a file* (and *Quick run* for saved workflows);
  four stat cards with one line of scope each (runs card shows the change against the previous 7
  days); an *Activity* bar chart (last 7 / 30 days, hover card with runs and issues found);
  *Findings* donut by severity for the latest run of each task with a 2×2 legend and *View details*;
  a *Recent runs* table (task, file, date, rows, errors, to review, status) with a task filter and
  one-click reopen. Before the first run the same layout shows zeros and "No runs yet" — no sample
  figures. The hero band, glows, timeline and quick-action grid are gone.
* **Task pages, restructured:** the same header as the dashboard with **Workflows**, **Options**
  and **Run** on the right; input files as cards side by side; after a run, four result cards
  (*Rows checked*, *Errors*, *To review*, *Warnings* — click to filter); one full-width results card
  with views, search, details panel and Export; column matching and options in an **Options** card
  that closes after a run (Ctrl+L or the Options button reopens it). The left setup rail, the
  numbered step bar and the red result banner were removed (the banner remains for incomplete runs).
* **Elegant Sidebar** (chosen from three directions built in the app — Elegant Sidebar, Card
  Navigation, Rich Nav Rail): pages grouped under *Files*, *People* and *Pay & reports*; each page has
  its own colour and a tinted icon tile; the selected tile fills with its colour and a glowing band
  glides to it and takes on that colour; a small status pill from the latest run (red errors, amber to
  review, green *Clean*); animated hover, press and keyboard focus; collapses to coloured icons with
  status dots.
* **Settings** uses the same header and plain section cards.

## Gallery

| v1.1-rc.2 | v1.1-rc.3 |
|---|---|
| ![rc.2 home](screenshots/v1.1-rc.2/01_dashboard_dark_en.png) | ![rc.3 home](screenshots/01_dashboard_dark_en.png) |
| ![rc.2 light home](screenshots/v1.1-rc.2/14_dashboard_light_en_1366.png) | ![rc.3 light home](screenshots/14_dashboard_light_en_1366.png) |
| ![rc.2 Arabic home](screenshots/v1.1-rc.2/11_dashboard_dark_ar.png) | ![rc.3 Arabic home](screenshots/11_dashboard_dark_ar.png) |
| ![rc.2 attendance](screenshots/v1.1-rc.2/07_attendance_highlights_en.png) | ![rc.3 attendance](screenshots/07_attendance_highlights_en.png) |
| ![rc.2 payroll Arabic](screenshots/v1.1-rc.2/12_payroll_ar.png) | ![rc.3 payroll Arabic](screenshots/12_payroll_ar.png) |

First run: [English dark](screenshots/00_first_run_dark_en.png) ·
[Arabic light 1366×768](screenshots/00_first_run_light_ar_1366.png). 1920×1080:
[dashboard](screenshots/17_dashboard_dark_en_1920.png). Scaling 125 % / 150 %:
[`screenshots/scale/`](screenshots/scale/). Animations: [`motion/`](motion/).

## Measured impact (installed copies, same PC, 3 launches each)

| | rc.2 | rc.3 |
|---|---:|---:|
| First start after install | 3.8 s | 3.3 s |
| Warm start (window visible) | 1.4–1.5 s | 1.4 s |
| Working set after start | 162 MB | 163–164 MB |
| CPU time for start-up | 1.5–1.8 s | 1.4–1.6 s |

Longest event-loop gap while animations run: 5–23 ms, 35–38 ms when task results first appear
(rc.2: 66 ms) — the dashboard is now rebuilt when it is next shown instead of while you work in a
task ([`motion_timing.json`](motion/motion_timing.json)). Dashboard rebuild with 40 history
records: 94–119 ms.

## Verification

205 automated tests passed; Ruff and mypy clean. Installer: install → launch → self-test 16/16 →
uninstall passed; rc.2 → rc.3 upgrade in place passed. Details: [TEST_REPORT.md](TEST_REPORT.md).

## Known limitations

* Not yet reviewed by the product owner — this candidate is for that review.
* Changing language or theme rebuilds the window; files open in a task must be loaded again.
* At 1366×768 the Options card of tasks with many options scrolls; the Findings legend shortens long
  labels with "…" on narrow windows.
* Animation smoothness was measured on the development PC only, not on a low-spec PC.
* Installer not code-signed; not tested on a clean consumer Windows 10/11 image.

---

# HRFlow Desktop 1.1.0 — Release Candidate 2 (visual redesign)

**Date:** 2026-11-08 · **Installer:** `HRFlow-Desktop-1.1.0-rc.2-Setup.exe` · **Status:** release
candidate for product-owner visual review — 1.0.0 remains the stable release; rc.1 is unchanged.

rc.2 is a visual transformation of the 1.1 interface. Tasks, rules, findings, reports and every
safety and privacy guarantee are unchanged.

## Design direction

Three dashboard directions were explored on a Claude Design canvas (Midnight Indigo, Graphite
Precision, Aurora Glass). **Midnight Indigo** was chosen: layered navy surfaces, a single indigo
accent with teal for data, soft radial light in the hero band, and painted cards with real
shadows — distinctive, readable, and cheap to draw in Qt (no blur effects). Graphite was too close
to rc.1; Aurora's glass needs blur and competes with data. The light theme ("porcelain indigo") was
designed alongside, not inverted.

## What changed

* **Dashboard as the centrepiece:** hero band with greeting and primary action; four KPI cards
  that count up and always state their scope (*Latest run of each task*, the file of the expiry
  check…); animated charts drawn only from your own run history — runs per day (14 days), issue
  types (from recorded finding codes) and expiry windows; *Needs attention*; a recent-activity
  timeline with reopen; quick actions. First run shows a welcome, task shortcuts, all 12 tasks and
  "how it works" — no sample figures.
* **Navigation:** brand mark, search field with its Ctrl K hint, section label, a selection pill
  that glides between pages, animated hover, smooth collapse.
* **Motion system:** staged entrances, count-up, chart sweeps, page slide-fade, toast and palette
  drop-ins, hover lift on cards; 120–260 ms, off the processing path, fully disabled by *Reduce
  motion*. Recordings: [`docs/motion/`](motion/).
* **Workspaces:** branded page headers with soft light, icon chips, illustrated empty states, file
  names that elide instead of clipping, softer status banners, refined tables (quiet headers,
  hover rows, highlighted problem cells), gradient primary actions.
* **Details:** focus rings for keyboard users, translucent semantic washes, unified radii,
  thinner scrollbars, deeper command palette, correct Arabic paragraph direction for sentences
  that start with a Latin word.

## Gallery

| v1.1-rc.1 | v1.1-rc.2 |
|---|---|
| ![rc.1 home](screenshots/v1.1-rc.1/01_dashboard_dark_en.png) | ![rc.2 home](screenshots/v1.1-rc.2/01_dashboard_dark_en.png) |
| ![rc.1 light home](screenshots/v1.1-rc.1/14_dashboard_light_en_1366.png) | ![rc.2 light home](screenshots/v1.1-rc.2/14_dashboard_light_en_1366.png) |
| ![rc.1 Arabic home](screenshots/v1.1-rc.1/11_dashboard_dark_ar.png) | ![rc.2 Arabic home](screenshots/v1.1-rc.2/11_dashboard_dark_ar.png) |
| ![rc.1 issues](screenshots/v1.1-rc.1/04_inspector_en.png) | ![rc.2 issues](screenshots/v1.1-rc.2/04_inspector_en.png) |
| ![rc.1 payroll Arabic](screenshots/v1.1-rc.1/12_payroll_ar.png) | ![rc.2 payroll Arabic](screenshots/v1.1-rc.2/12_payroll_ar.png) |

First run: [English dark](screenshots/v1.1-rc.2/00_first_run_dark_en.png) ·
[Arabic light 1366×768](screenshots/v1.1-rc.2/00_first_run_light_ar_1366.png). 1920×1080:
[dashboard](screenshots/v1.1-rc.2/17_dashboard_dark_en_1920.png). Scaling 125 % / 150 %:
[`screenshots/v1.1-rc.2/scale/`](screenshots/v1.1-rc.2/scale/). Original 1.0 screens: [`screenshots/v1.0/`](screenshots/v1.0/).

## Measured impact (installed copies, same PC)

| | rc.1 | rc.2 |
|---|---:|---:|
| Warm start (window visible) | 1.5 s | 1.4–1.5 s |
| First start after install | 3.5 s | 4.1 s |
| Working set after start | 159–160 MB | 162 MB |
| CPU time for start-up | 1.3–1.4 s | 1.5–1.8 s |

Dashboard rebuild with 40 history records: 55–88 ms. Longest event-loop gap while animations run:
≤ 24 ms (66 ms once, when task results first render) — [`motion_timing.json`](motion/motion_timing.json).

## Verification

200 automated tests passed (8 new for the redesign); Ruff and mypy clean. Installer: install →
launch → self-test 16/16 → uninstall passed; rc.1 → rc.2 upgrade in place passed. Details:
[TEST_REPORT.md](TEST_REPORT.md).

## Known limitations

* Not yet reviewed by the product owner — this candidate is for that review.
* Changing language or theme rebuilds the window; files open in a task must be loaded again.
* Animation smoothness was measured on the development PC only, not on a low-spec PC.
* Activity and issue charts need history from 1.1 runs; issue types appear after the next run for
  older entries. The window background stays flat (no Windows Mica material).
* Installer not code-signed; not tested on a clean consumer Windows 10/11 image.

---

# HRFlow Desktop 1.1.0 — Release Notes (release candidate 1)

**Date:** 2026-11-08 · **Installer:** `HRFlow-Desktop-1.1.0-Setup.exe` (Windows 10/11 64-bit) ·
**Status:** release candidate — 1.0.0 remains the current stable release.

1.1 is a complete redesign of the interface. The 12 tasks, their rules, the findings and the
Excel/CSV/PDF reports are the same as in 1.0, and so are the safety guarantees: originals are
never modified, nothing is changed silently, all data stays on the PC, no account, telemetry or AI.

## What's new

* **Home dashboard** built only from your own work — inspect a file, quick-run a saved workflow,
  open items, items needing attention, contracts/documents expiring soon, and recent work you can
  reopen and re-run. Before your first run it shows short empty states, never sample data.
* **Sidebar with seven groups** (Inspect File, Attendance & Leave, Employee Data, Compare & Merge,
  Payroll Check, Expiry Checks, Reports), collapsible to icons; **Ctrl+K** search.
* **One workspace for every task:** Import → Configure → Run → Review → Export in a single screen.
  The file appears in the central table immediately; issues are filtered by severity or type with
  chips; a **details panel** explains the selected issue, row or column and jumps to the row in the
  original data, where problem cells are highlighted.
* **Less text:** essential options first, the rest under *Advanced options*; explanations in ⓘ
  tooltips; a one-line status (*Errors: 3 · To review: 12*). Important warnings stay visible.
* **Saved workflows** (formerly profiles) and **Quick run**: choose next month's file and the task
  runs with the saved columns and options.
* **Fluent-style dark and light themes**, Windows 11 typography, line icons, short animations with a
  **Reduce motion** setting, and a fully mirrored Arabic layout.

## Before and after

| 1.0 | 1.1 |
|---|---|
| ![1.0 home](screenshots/v1.0/01_home_dark_en.png) | ![1.1 home](screenshots/v1.1-rc.1/01_dashboard_dark_en.png) |
| ![1.0 cleaner results](screenshots/v1.0/03_cleaner_results_en.png) | ![1.1 issues](screenshots/v1.1-rc.1/03_issues_filters_en.png) |
| ![1.0 pre-export](screenshots/v1.0/05_pre_export_review_en.png) | ![1.1 pre-export](screenshots/v1.1-rc.1/06_pre_export_review_en.png) |
| ![1.0 Arabic home](screenshots/v1.0/09_home_dark_ar.png) | ![1.1 Arabic home](screenshots/v1.1-rc.1/11_dashboard_dark_ar.png) |
| ![1.0 payroll Arabic](screenshots/v1.0/10_payroll_results_ar.png) | ![1.1 payroll Arabic](screenshots/v1.1-rc.1/12_payroll_ar.png) |

All 16 new screenshots are in [`docs/screenshots/v1.1-rc.1/`](screenshots/v1.1-rc.1/) (1440×900, plus 1366×768 light
theme in English and Arabic); 150 % scaling in [`docs/screenshots/v1.1-rc.1/scale/`](screenshots/v1.1-rc.1/scale/).

## Verification

* 192 automated tests passed (unit, integration, security, property-based, 15 GUI tests); Ruff and
  mypy clean.
* Installer: install without admin rights → first launch → offline self-test 16/16 → uninstall:
  passed on the development PC and on a fresh GitHub Actions Windows runner. Upgrade from 1.0.0 in place: passed (one uninstall entry, version 1.1.0, clean uninstall).
* Details: [TEST_REPORT.md](TEST_REPORT.md).

## Installation and upgrade

Run the installer; it upgrades an existing 1.0 installation in place. Settings and saved
workflows are kept. Verify the download with the published SHA-256 checksum.

## Known limitations

* Changing the language or theme rebuilds the window: files open in a task must be loaded again
  (or reopened from *Recent work*). It is blocked while a task is running.
* The first time each task is opened in a session its workspace is built (≈ 0.2 s).
* In narrow setup panels long file details (e.g. "headers in row 1") are cut off; the full text is
  in the ⓘ tooltip.
* Not tested on a physical low-spec PC or a clean consumer Windows 10/11 image; the installer is not
  code-signed (SmartScreen may warn).
* Excel export of very large results remains slow on low-end CPUs (≈ 38 s for 100,000 rows).
* See also [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md#known-issues-and-limitations).

---

# HRFlow Desktop 1.0.0 — Release Notes

**Release date:** 2026-11-04 · **Installer:** `HRFlow-Desktop-1.0.0-Setup.exe` (Windows 10/11 64-bit)

HRFlow Desktop is a free, offline Windows application that helps HR teams check, clean, compare
and reconcile Excel and CSV files without reviewing thousands of rows by hand. Arabic and English.

## Highlights

* 12 guided tasks: file inspection, logical validation, data cleaning, attendance audit, leave
  reconciliation, payroll pre-check, file comparison, month-to-month changes, file merging,
  contract and document expiration, department reports.
* Every finding is explained and traceable to file, row and column; errors, items needing review,
  rule warnings and information are kept separate.
* Original files are never modified; nothing is deleted or changed silently; money uses exact decimals.
* Excel (with Arabic right-to-left sheets), CSV and PDF reports after a pre-export review.
* Saved profiles for recurring monthly files.
* Fully offline: no account, no telemetry, no AI; per-user installation without admin rights.
