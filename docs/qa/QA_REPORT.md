# HRFlow Desktop 1.1 — QA report: final release gates (rc.4 → rc.5)

Date: 2026-11-08. Branch `qa/final-release-gates`, starting from `v1.1.0-rc.4`. All data is **synthetic**
(the fictional company *Horizon Operations Group*); nothing was sent online. The earlier real-world campaign
(rc.3 → rc.4, 13 defects) is summarised at the end and in `DEFECT_LOG.md`.

The independent review withheld approval of rc.4 for four reasons: malformed CSV input, payroll column
mapping, export validation depth and real-application coverage. Each was investigated, fixed in the code
where it was a defect, and re-verified against independently calculated results.

## A. Summary

| Item | Result |
|---|---|
| Automated tests | **273 passed**, 0 failed (rc.4: 223; **50 new**: 26 CSV integrity, 19 payroll mapping, 3 UI, 2 Arabic PDF). Ruff and mypy clean. No test deleted, skipped or weakened; one rc.4 test that asserted the old CSV merge behaviour now asserts the refusal (stricter) |
| Ground truth — original 12 workflows (13 runs) | **1,097 / 1,097** expected findings still matched exactly, 0 missing, 0 unexpected |
| Ground truth — new | daily attendance layout **24/24**; Hijri contracts **20/20** in YYYY/MM/DD and DD/MM/YYYY (every conversion equal to Windows' own Umm al-Qura calendar); department by branch **4/4**, by manager **33/33**, by branch + department **35/35**; 2/2 error cases refused |
| Independent export validation | **286 / 286** checks: every exported finding paired with the ground truth (IDs, rows, dates, minutes, amounts, %), payroll totals and all 31 comparison rows exact as `Decimal`, CSV = Excel cell by cell, PDF counts / IDs / amounts / clipping, EN and AR, including reports exported through the app window |
| Edge / failure cases | 27 / 27 (malformed CSV now refused) |
| Defects found in this round | **7** (QA-D14 … D20: 3 High, 2 Medium, 2 Low) — **all fixed** with regression tests |
| Open defects | **0** (20 found across both campaigns, 20 fixed) |
| Installer rc.5 | built; **this PC:** install without admin, launch 5.2 s / 163 MB, self-test 22/22, clean uninstall. **GitHub Actions** (clean Windows Server, run 42502522982): 273 tests passed; installer built, installed, launched in 3.9 s (150 MB), self-test 22/22 — the self-test now drives the installed program's main window off-screen through a payroll run with the column check and an export |
| Hands-on GUI workflows in the installed copy | **BLOCKED** — desktop control was requested again and declined; not bypassed |

### 1. Summary of fixes

* **QA-D14 (High) — malformed CSV.** Strict CSV parsing plus a record-structure check against the header.
  Unclosed quotes, text after a closing quote, records with too few / too many fields and quoted values that
  swallow whole records are **refused** with the line to fix (English/Arabic, no cell values in messages).
  Valid multi-line text, quoted commas, escaped quotes, empty fields, UTF-8/BOM, Windows-1256 (confirmed by
  the user) and UTF-16 import exactly as before. Policy in `tests/integration/test_csv_integrity.py`.
* **QA-D15 (High) — payroll column mapping.** Deterministic suggestions that separate the gross total from
  its components (components only when the file's values confirm the formula in ≥ 90 % of rows), recognise
  *Approved Hours / Approved Amount* and more English/Arabic headers; an inline *Column check* on the task
  page with **block / confirm / info** levels; one check box confirms the reviewed mapping for exactly those
  columns and file layouts; saved workflows keep the confirmation and are re-checked on every new file;
  `run_payroll` itself refuses blocked or unconfirmed mappings.
* **QA-D18 (High) — saved workflows.** A saved or reopened mapping that refers to a column missing from the
  new file is never dropped silently any more; the task names the column to choose again (all tasks).
* **QA-D16 / D17 (Medium) — Arabic PDF.** No crash on Unicode isolate marks; negative amounts, percentages and
  ISO dates stay left-to-right (`-250.00`, not `250.00-`).
* **QA-D19, D20 (Low)** — column-check panel redraw; distinct title for the leave-file missing-ID finding.

### 6. Performance (100,000 payroll rows, 2 cores — `results/bench_gates.json`)

| | CSV import | Column check | Payroll run |
|---|---:|---:|---:|
| rc.4 | 0.44 s | — | 2.12 s |
| rc.5, same mapping as rc.4 | 0.46 s | 0.05 s | 2.12 s |
| rc.5, default mapping (3 amounts + gross formula) | 0.43 s | 0.16 s | 3.13 s |

Strict CSV parsing has no measurable cost; the extra second with the default mapping is the additional
analysis (three amount columns compared, gross formula verified), not slower code. Privacy is unchanged:
offline, no telemetry, messages and logs contain file names and line numbers only (the refused-CSV log line
was checked), workflows store column names only.

## B. Evidence

* **Gallery:** [`evidence/index.html`](evidence/index.html) / [`evidence/GALLERY.md`](evidence/GALLERY.md) — 132
  genuine screenshots; the first three sections are the rc.5 gates:
  [column check](evidence/gate_payroll_column_check.png),
  [unsafe mapping refused](evidence/gate_payroll_column_check_needs_confirmation.png),
  [conflict blocked](evidence/gate_payroll_column_check_blocked_panel.png),
  [saved workflow on a changed file](evidence/gate_payroll_saved_workflow_schema_changed.png),
  [payroll results](evidence/gate_payroll_results.png),
  [Arabic column check](evidence/arabic_gate_payroll_column_check_panel.png) and
  [Arabic results](evidence/arabic_gate_payroll_results.png),
  [malformed CSV refused](evidence/gate_csv_rejected_message.png),
  [daily layout](evidence/gate_attendance_daily_issues.png),
  [by branch](evidence/gate_department_by_branch.png), [by manager](evidence/gate_department_by_manager.png),
  [Hijri](evidence/gate_contracts_hijri_results.png),
  [Excel with verified totals](evidence/excel_gate_payroll_column_totals.png),
  [rendered Arabic PDF](evidence/pdf_payroll_ar_page1.png),
  [installed program's window (self-test, off-screen)](evidence/installed_selftest_window_payroll.png).
* **Expected vs actual:** [`RESULTS_VALIDATION.md`](RESULTS_VALIDATION.md) — the second part lists the payroll
  totals and all 31 comparison rows (expected vs exported), financial findings with their values, the new
  ground truth and the Hijri conversions; `results/export_validation.json` holds all 286 checks.
* **Defects:** [`DEFECT_LOG.md`](DEFECT_LOG.md). **Matrix:** [`TEST_MATRIX.md`](TEST_MATRIX.md) section G.
* **Reproduce:** `python qa/horizon/generate.py` (deterministic; Hijri expectations need Windows),
  `run_checks.py`, `run_edge.py`, `validate_exports.py`, `gui_gates.py en|ar`, `bench_gates.py`,
  `make_reports.py`, `make_gallery.py`; Excel captures `excel_screenshots.ps1 -Set gates` then
  `mask_excel_account.py`.

## C. Conclusions and limitations

**Verified against independent expectations:** all 12 workflows (unchanged results), CSV import safety,
payroll mapping behaviour, the content of every Excel/CSV/PDF export, daily attendance layout, Hijri dates,
department reports by branch and manager, Arabic and English output.

**Release gates (brief §10):** CSV parsing safe for the tested valid and malformed inputs ✅ · payroll mapping
ambiguity explicitly handled ✅ · financial export contents independently validated ✅ · previously uncovered
workflows have ground truth ✅ · discovered release-blocking defects fixed ✅ · existing workflows pass ✅ ·
all automated tests pass ✅ · Arabic and English correct ✅ · GUI screenshots captured ✅ · installer built and
verified ✅ · GitHub Actions successful ✅ · blocked verification documented ✅ (below).

**Not verified / limitations (8):**
* **Hands-on operation of the installed executable** (clicking through its windows) — **BLOCKED**: desktop
  control was declined. Covered instead by: the same `MainWindow` code driven from source in English and
  Arabic (`gui_gates.py`, `gui_campaign.py`), and the installed `HRFlow.exe --self-test`, which now loads
  files into the payroll page, shows the column check, runs and exports through the real window off-screen
  (this PC and the clean GitHub runner). A person should still click through one payroll and one attendance
  workflow in the installed copy before stable.
* Not tested on a physical low-end office PC or a clean consumer Windows image; installer not code-signed.
* The CSV structure check refuses a quoted multi-line value containing as many delimiters as a whole record
  (e.g. a 2-comma note in a 3-column file). This is deliberate (that is what an unclosed quote looks like);
  such a file must be saved as `.xlsx`.
* The PDF lists unresolved items (errors, items to review) individually and rule warnings as counts; the
  Excel report has every row.
* Arabic PDF counts per finding type are not machine-parsed (shaped text); per-severity counts are, and the
  pages were inspected visually.
* Excel's General format shows amounts rounded to the column width (16828289.38); stored values are exact.
* The synthetic files were designed by QA; real exports from specific HR systems may use layouts not seen
  here — the column check and the Inspector exist for that.

## D. Recommendation (9)

**Accept rc.5 as the release candidate for a controlled pilot.** All automated and independently checkable
gates pass, every defect found (7 in this round, 20 in total) is fixed with a regression test, and there are
**no known High, Critical or financially relevant Medium defects**.

**Do not promote to stable yet.** One gate is not fully met because it was blocked, not failed: hands-on use
of the installed program. Before stable: (1) one person runs a payroll and an attendance workflow in the
installed rc.5 (about 15 minutes); (2) a one-cycle pilot on the target office PCs with real files reviewed
alongside the current process; (3) a code-signed installer. rc.5 is a **private pre-release** and is not
marked Latest; v1.0.0 stays the stable release.

---

### Earlier campaign (rc.3 → rc.4)

Synthetic company with 1,000 employees and 14 linked workbooks, 13 runs matched 1,097/1,097 expected findings,
5 end-to-end scenarios in English and Arabic, 27 edge cases, 13 defects (QA-D01 … D13) fixed. Details are in
`DEFECT_LOG.md`, `TEST_MATRIX.md` sections A–F and the first part of `RESULTS_VALIDATION.md`.
