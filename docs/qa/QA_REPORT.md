# HRFlow Desktop 1.1 — Real-world QA report (rc.3 → rc.4)

Campaign date: 2026-11-08. Branch `qa/v1.1-rc4`, starting from `v1.1.0-rc.3`. All data is **synthetic**: the
fictional company *Horizon Operations Group* (1,000 employees, 4 branches, 8 departments). No real names, IDs,
salaries or documents were used. Nothing was sent online.

## A. Testing summary

| Item | Result |
|---|---|
| Automated tests | **223 passed**, 0 failed (Ruff and mypy clean); 18 of them are new regression tests for the defects below |
| Workflows tested against independent ground truth | **12 of 12** task types (+ attendance with the employee master) — 13 runs, **1,097 expected findings, all matched exactly**, 0 missing, 0 unexpected |
| End-to-end scenarios in the real app window | **5 of 5** (attendance review, payroll preparation, master-data cleanup, monthly reconciliation, saved workflow + Quick run), in **English and Arabic** |
| Edge-case / failure-recovery cases | **27**, all pass after fixes |
| Independent output validations | 50 export files (Excel/CSV/PDF) re-read with openpyxl, `csv` and PyMuPDF; 6 workbooks opened in Microsoft Excel; 12 PDF pages rendered |
| Defects found | **13** (3 High, 4 Medium, 6 Low) |
| Defects fixed | **13** — each with a regression test and an end-to-end re-run |
| Unresolved defects | **0** |
| Installer | rc.4 installer built and verified on this PC: install (no admin), launch without Python on PATH, frozen self-test 16/16, uninstall clean. **GitHub Actions** (clean Windows Server runner, run 42486553917): 223 tests passed; installer built, installed, launched in 4.8 s (149 MB), self-test 16/16, passed. Hands-on GUI workflows in the *installed* copy: **BLOCKED** (desktop control was not granted) — the same code was driven in the GUI from source |

## B. Evidence

* **Screenshot gallery:** [`evidence/index.html`](evidence/index.html) (open in a browser) and
  [`evidence/GALLERY.md`](evidence/GALLERY.md) — 98 genuine screenshots, each with its input and expected result.
  Highlights: [late arrivals](evidence/attendance_late_arrivals.png),
  [missing punches](evidence/attendance_missing_punches.png),
  [payroll salary changes](evidence/payroll_salary_discrepancies.png),
  [cleaning before/after](evidence/employee_data_cleaning_before_after.png),
  [comparison](evidence/comparison_changed_records.png),
  [contracts](evidence/contract_expiration_results.png),
  [Arabic attendance](evidence/arabic_attendance_late_arrivals.png),
  [Excel export opened](evidence/excel_export_opened_daily_attendance.png),
  [PDF rendered](evidence/pdf_attendance_en_page1.png).
* **Synthetic workbooks:** `qa/horizon/data/` (generator: `qa/horizon/generate.py`, seed 20261101, policy
  `qa/horizon/policy.json`).
* **Independently calculated expected results:** `qa/horizon/expected/*.json`.
* **Expected vs actual:** [`RESULTS_VALIDATION.md`](RESULTS_VALIDATION.md); raw comparison data in `results/`.
* **Generated Excel / CSV / PDF outputs:** `outputs/` (engine runs) and `outputs/gui/` (exported through the app).
* **Defect log:** [`DEFECT_LOG.md`](DEFECT_LOG.md). **Test matrix:** [`TEST_MATRIX.md`](TEST_MATRIX.md).
* **Reproduce everything:** `python qa/horizon/generate.py`, `run_checks.py`, `run_edge.py`,
  `gui_campaign.py en|ar`, `run_stability.py`, `close_during_run.py`, `render_pdfs.py`, `make_reports.py`,
  `make_gallery.py`; Excel captures: `qa/horizon/excel_screenshots.ps1`.

## C. Functional conclusions

**Fully verified (against independent expected results, in the real window, exports re-read):**
File Inspector, data cleaning, logical validation, attendance audit (punch log, schedules, overnight shifts,
approved/unapproved leave, employee master), leave reconciliation, payroll pre-check (exact decimals, thresholds,
overtime, master status), file comparison, month-to-month comparison, merge (incl. Arabic headers and Windows-1256
CSV), contract and document expiration (all window boundaries), department report, saved workflows and Quick run,
dashboard figures, Arabic UI and Arabic Excel/PDF reports.

**Known limitations (by design or out of scope — not defects):**
* Column mapping is proposed, not guaranteed: for the payroll file HRFlow proposed *Basic Salary + Gross Pay* as
  amounts and did not recognise *Approved Hours/Amount* in the overtime file; the user must confirm or correct the
  mapping (it is always shown). Saved workflows remove this step for recurring files.
* Payroll *status conflict* and *terminated employee still paid* are two separate checks, so one situation can
  produce two review items.
* A second document of the same type counts as a duplicate only when the document number is also the same.
* The daily attendance *daily layout* and Hijri dates were not part of this campaign's ground truth (covered by
  unit tests only). Department reports by branch/manager were covered by unit tests, not by the campaign.
* Import notes (e.g. the CSV line-break notice) appear on the file card and in the Inspector, not as a pop-up.
* Very large exports remain limited by Excel's 1,048,576-row sheet limit; a 100,000-row Excel export takes ≈12 s.
* Memory grows during the first ~20 repeated large audits in one session and then levels off (≈231 MB for a
  39,036-punch month); watch item, not a leak within 25 runs.

**Inputs HRFlow cannot handle (it refuses with a clear message):** password-protected workbooks, damaged files,
non-spreadsheet files with a spreadsheet extension, files over the size limit; formulas without values saved by
Excel are read as empty (never recalculated). Ambiguous dates (`03/04/2026`) and unknown encodings are not guessed
— the user must choose.

**Always needs human review:** every *To review* item (missing punches, days without punches — never treated as
absence —, missing employees — never assumed terminated —, duplicates, ambiguous dates, unexpected payroll changes,
overtime differences). HRFlow does not verify documents with any government system and never changes payroll,
leave balances or source files.

**Remaining risks:** not tested on a physical low-end PC or a clean consumer Windows image; installer not
code-signed (SmartScreen warning possible); the evidence campaign uses synthetic data designed by QA — real
exports from specific HR/attendance systems may contain layouts not seen here (the Inspector and mapping step
exist for that, and a pilot should start with one month of real files reviewed side by side).

## D. Recommendation

**Ready for controlled pilot testing** with real users on real (local) files, alongside the current manual
process for one payroll/attendance cycle. **Not yet “production-ready”**: that requires the pilot feedback, a
test on the target office PCs and a code-signed installer. There are **no known open defects**, and the release
candidate is **not** promoted to stable without the product owner's approval.
