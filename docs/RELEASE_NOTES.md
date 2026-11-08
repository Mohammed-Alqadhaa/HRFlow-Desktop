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
| ![rc.1 home](screenshots/v1.1-rc.1/01_dashboard_dark_en.png) | ![rc.2 home](screenshots/01_dashboard_dark_en.png) |
| ![rc.1 light home](screenshots/v1.1-rc.1/14_dashboard_light_en_1366.png) | ![rc.2 light home](screenshots/14_dashboard_light_en_1366.png) |
| ![rc.1 Arabic home](screenshots/v1.1-rc.1/11_dashboard_dark_ar.png) | ![rc.2 Arabic home](screenshots/11_dashboard_dark_ar.png) |
| ![rc.1 issues](screenshots/v1.1-rc.1/04_inspector_en.png) | ![rc.2 issues](screenshots/04_inspector_en.png) |
| ![rc.1 payroll Arabic](screenshots/v1.1-rc.1/12_payroll_ar.png) | ![rc.2 payroll Arabic](screenshots/12_payroll_ar.png) |

First run: [English dark](screenshots/00_first_run_dark_en.png) ·
[Arabic light 1366×768](screenshots/00_first_run_light_ar_1366.png). 1920×1080:
[dashboard](screenshots/17_dashboard_dark_en_1920.png). Scaling 125 % / 150 %:
[`screenshots/scale/`](screenshots/scale/). Original 1.0 screens: [`screenshots/v1.0/`](screenshots/v1.0/).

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
