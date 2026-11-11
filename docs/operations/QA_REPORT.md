# HRFlow Operations — QA report (1.2.0-rc.1)

Date: 2026-11-09. Branch `feature/hrflow-operations` from `v1.1.0-rc.5`. All data synthetic (the fictional
*Horizon Operations Group* and small hand-written fixtures). Nothing was sent online.

## Summary

| Item | Result |
|---|---|
| Automated tests | **306 passed**, 0 failed (rc.5: 273; **33 new**: 28 operations — payroll, attendance, Bridge — and 5 real-window). Ruff and mypy clean. No existing test changed or removed. |
| Acceptance scenarios A–H | all covered by automated tests; A, B, C, E, G also through the real window (`TEST_SCENARIOS.md`) |
| Independent validation — payroll closing (1,000 employees) | **26 / 26** checks (`results/payroll_validation.json`) |
| Independent validation — attendance & leave closing | **16 / 16** checks (`results/attendance_validation.json`) |
| Original QA ground truth (12 workflows) | unchanged: the engines were not modified (one refactor extracted `payroll_config()`; payroll findings on Horizon still 84 = ground truth, attendance 303 = ground truth) |
| Defects found while building and testing | **5** (OPS-D01 … D05: 1 High, 3 Medium, 1 Low) — **all fixed** with regression tests |
| Real-window screenshots | **60** (English dark, Arabic dark, English light) — `evidence/GALLERY.md` |
| Performance (100,000 rows) | see below; heavy work on worker threads |
| Installer | built (`HRFlow-Desktop-1.2.0-rc.1-Setup.exe`, 65,265,012 bytes, SHA-256 `8547E9E8…F109`); frozen application self-test **23/23** (new step: complete monthly payroll closing package). Local install/uninstall **not run** (see Limitations); clean-runner install, launch 3.5 s / 156 MB, self-test 23/23 and uninstall passed on GitHub Actions. |

## Defects

| ID | Severity | Found by | Defect | Fix | Regression test |
|---|---|---|---|---|---|
| OPS-D02 | **High** | independent attendance validation | An accepted correction that left its own finding in place (a 17:00 check-out proposed for a night shift that started at 21:56; a gross total still not equal to its components) counted as resolved, so the package could be prepared with the problem unresolved. | The *Corrected output re-checked* gate also blocks accepted corrections whose finding is still present in the re-checked output (a deliberate salary change that still exceeds the threshold is exempt). | `test_ops_d02_accepted_value_that_leaves_the_issue_blocks_closing`, `test_ops_d02_correction_that_does_not_resolve_its_finding_blocks_closing`; attendance validation check "gate refuses corrections that do not resolve their finding" |
| OPS-D03 | Medium | screenshot review | "Show N blockers" in the closing checklist filtered the Resolution Center only for an instant, then showed all cases again. | Blockers are pinned with a visible *Showing N cases from the closing checklist — Show all cases* bar until the user clears it. | `test_ops_d03_closing_blockers_stay_listed_until_show_all` |
| OPS-D04 | Medium | Arabic screenshot run | `QTableView.selectRow()` selected nothing in right-to-left layouts, so in Arabic the details panel went blank after each decision. The same call drives the existing *show source row* jump in the task pages, which therefore also failed in Arabic. | `DataTable.selectRow` selects through the selection model. | `test_ops_d04_select_row_works_right_to_left` |
| OPS-D05 | Medium | review of the rendered PDF | The closing summary PDF listed *Export contents verified — Passed*, but it is written before that verification runs, so an invalid package would still have claimed it. | The PDF says the check runs after the summary is written and that the result is in `Package_Manifest.json`; the files table header reads *Rows*. | `test_ops_d05_summary_pdf_does_not_claim_a_verification_that_runs_later` |
| OPS-D01 | Low | attendance window test | A screen refresh queued by the last decision could run after the window closed and touch the closed database (exception in the event loop). | The page detaches from the operation before the store closes; queued refreshes are bound to the widget. | `test_attendance_missing_checkout_through_the_window` |

Also corrected during review (not defects of released code): the re-check gate double-counted open
critical cases already reported by *Critical findings reviewed* (now it counts only issues the
corrections introduced); the Overview said "need a decision" for open items that already had a recorded
reason (now "still open (… with a recorded reason)"); the case-details panel clipped long values and the
Bridge editor columns were too narrow (layout fixed, visible in the screenshots).

## Independent validation (Horizon)

**Payroll** (`qa/operations/payroll_closing.py`): imports the four Horizon payroll files into a scratch
folder; 84 findings → 83 cases (duplicate rows grouped); scripted, documented decisions — 11 corrections
(missing ID, negative housing, invalid transport restored from September, two precision roundings, an
unapproved +50 % salary reverted, two recomputed gross totals, a missing name, plus the gross totals the
corrections required), one duplicate decision, one exclusion of a terminated employee, one proposal that
is **rejected** and then confirmed, all other critical cases confirmed and non-critical ones given a
reason. The expected proposed payroll is built from the raw cells plus the script's own list of changes
and compared cell by cell (amounts as exact decimals; thousands separators treated as formatting): 0
differing cells, IDs exact with leading zeros, five money totals exact, the rejected value unchanged,
change and exclusion sheets exactly as intended, pending + resolved = all 87 cases, audit log = 102
decisions, manifest checksums and input fingerprints correct, no employee IDs or names in the manifest,
the PDF renders with the right reconciliation sentence, the four source files unchanged (SHA-256).

**Attendance & leave** (`qa/operations/attendance_closing.py`): 303 attendance findings (= ground truth)
and 16 leave findings in one operation (319 cases). Five missing check-outs and three missing check-ins
get proposed times. The closing gate refuses exactly the three night-shift days (computed independently
from the raw rows: a punch later than the proposed time); they are reopened with a reason. For the other
five: corrected punch log = raw rows unchanged and in order + exactly the intended punches; the engine's
re-check loses exactly those missing-punch findings (33 → 28); corrections file, manifest and source
fingerprints correct.

## Performance (`results/bench_operations.json`, `results/bench_operations_ecores.json`)

100,000 payroll rows, ~4,500 cases, this PC (i5-14400F) pinned to two cores:

| Step | 2 performance cores | 2 efficiency cores (low-end proxy) |
|---|---:|---:|
| Import 3 files + fingerprints | 1.1 s | 4.3 s |
| Checks | 3.0–3.3 s | 12.4 s |
| Create cases / re-sync | 0.16 s / 0.24 s | 0.64 s / 1.0 s |
| Resolution Center list / search | 0.07 s / 4 ms | 0.26 s / 12 ms |
| One decision (median / max) | 0.6 / 1.8 ms | 1.2 / 2.0 ms |
| Closing evaluation (with re-check) | 6.1–7.0 s | 26 s |
| Package write + verification | 9.8 s | 35 s |
| Extra memory / database size | ≈290 MB / 2.7 MB | ≈290 MB / 2.7 MB |

Optimisations made during QA: the second output re-check is skipped when no correction of an introduced
issue exists (evaluation 9.2 → 6.1 s); the package reuses the evaluation the user just saw when nothing
changed, the authorisation comparison is vectorised and the read-back uses Calamine (package 21 → 9.8 s;
efficiency cores 76 → 35 s).

## Privacy and safety review

* Offline: no new dependency, no network code; the self-test runs with sockets blocked.
* The operations database holds file references, mappings, runs, cases (with the reviewed and proposed
  values), decisions and an audit log — no imported tables. Exposure and deletion are documented in
  ARCHITECTURE.md. Logs contain no cell values.
* Originals are never modified; outputs are written atomically; an import is refused if the file changes
  while it is read; a registered file that changed is never used until accepted explicitly.
* Decisions are labelled *locally recorded*; the package states it is not an approval or payment
  instruction (PDF, manifest `nature`, UI).

## Real-window coverage

`qa/operations/gui_operations.py` builds the application's own `MainWindow` off-screen and operates the
Operations page: the create form, the file cards (only the native Open dialog is answered), Run checks,
the Resolution Center buttons (propose, accept, keep record), the Bridge editor and validation, the
closing checklist (including "Show 54") and Prepare closing package. The remaining routine confirmations
in the screenshot run are recorded with the same `decide()` call the buttons use (stated in the facts
files). The pytest-qt window tests drive the same widgets.

## Limitations (not verified)

* **Installed copy, by hand:** not done. Desktop control was declined earlier. In addition, HRFlow 1.1.0
  (rc.5) was installed on this PC today — presumably the product owner's own test copy — so the local
  install → launch → self-test → **uninstall** check was deliberately **not run** to avoid replacing and
  removing it. Covered instead by the frozen application's self-test (23/23, this PC) and the GitHub
  Actions clean-runner install check (below).
* No physical low-end office PC; installer not code-signed.
* Employee-data / department / expiry operations and saved recurring operations: not built.
* Overnight-shift check-outs belonging to the next calendar day cannot be proposed (the gate refuses).

## GitHub Actions

| Run | Commit | Result |
|---|---|---|
| [42581161172](https://github.com/Mohammed-Alqadhaa/HRFlow-Desktop/actions/runs/42581161172) (manual, branch) | `3b17230` (before the OPS-D05 fix) | lint, types, 305 tests passed; installer built, installed, launched and self-tested on a clean Windows Server runner — **success** |
| [42582241969](https://github.com/Mohammed-Alqadhaa/HRFlow-Desktop/actions/runs/42582241969) (manual, branch) | `02d27c2` (release code) | lint, types, **306 tests passed**; installer built, installed without admin (exit 0), launched in 3.5 s (156 MB), self-test **23/23**, uninstalled (exit 0) on a clean Windows Server runner — **success** |

---

# Part 2 — HRFlow Reconcile and the Operations Inbox (development, 1.3.0.dev0)

Date: 2026-11-11. Branch `feature/hrflow-reconcile` from `v1.2.0-rc.1`. All data synthetic (the fictional
*Najd Meridian Trading Co.* and small hand-written fixtures). Nothing was sent online.

## Summary

| Item | Result |
|---|---|
| Automated tests | **355 passed**, 0 failed (1.2.0-rc.1: 306; **49 new**: 25 engine, 20 service / package / migration, 3 real-window, 1 version consistency). Ruff and mypy clean. No existing test changed or removed. |
| Independent validation (1,000 employees, five files) | **52 / 52** checks (`results/reconcile_validation.json`) |
| Ground-truth accuracy | First export: **181 expected cases, 181 found, 0 missing, 0 unexpected.** With the optional wage rule: 24 / 24. After identity decisions: 185 / 185. After the second export: 142 / 142. |
| The 20 required scenarios | all covered (`TEST_MATRIX.md`) |
| Defects found while building and testing | **10** (3 High, 4 Medium, 3 Low) — all fixed |
| Real-window screenshots | **84** (28 × English dark, Arabic, English light) — `EVIDENCE_GALLERY.md` |
| Performance | up to 50,000 employees / 212,553 rows; see `ARCHITECTURE.md` Part 2 |
| GitHub Actions | **Passed** on a clean Windows runner: 355 tests, installer built, installed, launched, self-test 25/25 from the installed copy, uninstalled (run 42987020707) |
| Reconciliation in the frozen application | Self-test has 25 steps, two of them reconciliation: a three-source reconciliation that must find exactly the planted differences and write a verified final package; the same reconciliation and the inbox opened in the real window off-screen |
| Hands-on use of the installed application | **Not done** |

## Defects

| ID | Severity | Found by | Defect | Fix | Regression test |
|---|---|---|---|---|---|
| REC-D01 | **High** | writing the ground truth | An employee who left between two exports was reported as *missing* from every newer source, because an older export still called them active. | Absence is explained when the newest export that knows a status says the employee left and the source without them is at least as recent as the leaving. | `test_termination_between_two_exports_is_information_and_explains_the_absence` |
| REC-D03 | **High** | writing the ground truth | *Keep these records apart* split every record of the group into its own employee, including records that agreed with each other, producing false "missing" cases. | The group is divided along the disputed identifier only; records without it stay with the group they share another identifier with. | `test_keeping_records_apart_only_detaches_the_contradicting_record`; validation check "identity decisions applied" |
| REC-D08 | **High** | benchmark in the real window | Creating the cases after matching ran on the UI thread: the window froze 0.58 s at 10,000 employees (about 3 s at 50,000). The column check, called by several screens, was recomputed each time. | Recording runs on the worker with the matching; the column check is cached until mapping, file or identifiers change. Longest pause now 75 ms at 10,000 employees. | measured (`results/recon_bench_window.json`); no automated test |
| REC-D02 | Medium | review of the engine rules | A status difference was called "explained by the export dates" whenever the later export said *left*, even with no termination date on record. | A termination date after the older exports is required; otherwise it stays a conflict and the dates are shown with it. | `test_status_conflict_and_status_explained_by_snapshot_dates` |
| REC-D04 | Medium | screenshot review | *Missing from at least one source* counted every Saudi employee absent from the residents-only list (589 instead of the real gaps). | Counted against sources expected to list everyone; the matrix filter uses the same rule. | `test_a_source_that_lists_only_some_employees_does_not_count_as_a_gap` |
| REC-D05 | Medium | screenshot review | The column check's warning (net pay used as basic salary) was below the mapping grid, out of view. | Warnings are the first thing in the Columns section. | `test_reconciliation_through_the_window` asserts the warning text is present; position checked in the screenshot |
| REC-D06 | Medium | screenshot review | Long option labels widened the review panel past its edge; hint and reason text were cut off. | Shorter labels; record summaries elided. | screenshot `review_missing_with_hint` |
| REC-D07 | Low | screenshot review | "The exports have different dates" was shown on a missing-employee case although a source of the same date listed the employee. | Shown only when no source of that date lists them. | none (wording rule) |
| REC-D09 | Low | validation (32 of 34 columns suggested) | "Residence ID" and the Arabic contract-status header were not suggested. | Synonyms added; 34 of 34. | validation check "column suggestions" |
| REC-D10 | Low | screenshot review | Inbox: state and follow-up columns were pushed out of view by the operation name; a missing-employee row had no field. | Column order and widths; the source name is shown. | screenshot `inbox_batch` |

Not counted as defects: several test expectations of mine that were wrong on first writing (for example
counting a date difference as critical) were corrected to match the documented rules, not the other way
round.

## Independent validation

`qa/reconcile/generate.py` builds the company and writes the expected cases from its planting plan with
plain Python — it imports nothing from HRFlow. `qa/reconcile/run_validation.py` then:

1. registers the five files through the service, logs how many columns the suggestion got right (34 / 34),
   confirms that matching is refused before confirmation, confirms the mappings;
2. runs the matching and compares the set of cases with the expected set (exact), compares the statistics,
   counts the rows of every file with openpyxl / csv and checks that every record is linked or reported as
   having no identifier;
3. checks twins, duplicates, held identities, the leading-zero hint, and that the registered wage is not
   compared with pay;
4. checks the optional wage rule, a wrong identifier column and a wrong pay column in separate runs;
5. records identity decisions (link, keep apart) and review decisions (internal correction accepted,
   proposal rejected, external updates, registrations, removal, repeated record, missing identifier,
   equivalence, confirmations, a follow-up label, batch actions) through `ReconcileService.decide`;
6. writes an interim package and checks it **without HRFlow code**: corrected master and payroll rebuilt
   from the raw cells plus the script's own intended changes and compared cell by cell; action lists,
   proposals, unresolved list, findings, decision history and manifest checksums compared with the store
   and the plan;
7. closes and reopens the store; replaces the insurance export with the later one and checks which cases
   closed, which decision was reopened and which were kept;
8. concludes everything, writes the final package (English and Arabic), re-hashes the source files, and
   scans the database for national IDs and names.

In the second export, 23 cases closed because their difference was gone (12 hired after the first
export, 6 who left after it, 3 now registered, 2 status corrections), one decided case was reopened because
its value had changed, and the other decisions were kept.

## Real-window coverage

`tests/ui/test_reconcile_ui.py` (pytest-qt, off-screen): create form → three source cards (file dialog
answered, everything else real) → suggested columns → matching refused → a deliberate wrong column and its
warning → confirmation → matching → matrix filter → review panel values, consequence text, propose without
reason refused, propose, accept → external target wording → follow-up → interim package → checklist "Show
N" → final package → source files unchanged → **new window on the same database**: list, state, decisions,
files reloaded. Second test: inbox filters, search, safe batch, export, *Open in its operation*. Third
test: the same flow in Arabic, right-to-left.

`qa/reconcile/gui_reconcile.py` repeats the flow on the 1,000-employee company for the screenshots and
records 181 cases = 181 expected in each of the three runs.

## Limitations (not verified)

* No real platform export or HR-system file was tested; no HR practitioner has used the feature.
* In the installed application the reconciliation screens were exercised by the self-test only
  (off-screen, a three-file example): nobody has operated the installed window by hand on a display.
* REC-D08 has a measurement, not an automated regression test.
* Hijri dates were not exercised inside a reconciliation.
* Performance on a physical low-end office PC was not measured.

## Release readiness

**Not ready for a release candidate.** Pushed and green on CI; ready for a hands-on review.
Before an rc: a hands-on pass in the installed application, and at least one trial with real exports on
the PC of someone authorised to hold them.

## GitHub Actions

GitHub Actions run 42978944998 (manual, commit `b89c38e`, clean Windows Server runner): lint, format and type checks clean; **354 tests passed**; installer built (`HRFlow-Desktop-1.2.0-Setup.exe` — the installer script still carries the 1.2.0 file name — SHA-256 `4CC4468C…E8AA`); frozen self-test 23/23; silent install, launch in 2.5 s (window title *HRFlow Desktop 1.3.0.dev0*, 158 MB), self-test from the installed copy 23/23, clean uninstall.

GitHub Actions run 42987020707 (manual, commit `b0e091f`, after the self-test and installer-version change): lint, format and type checks clean; **355 tests passed**; installer built as `HRFlow-Desktop-1.3.0.dev0-Setup.exe` (SHA-256 `232A6F9C…0BC2`); frozen self-test 25/25; silent install, launch in 3.6 s (window title *HRFlow Desktop 1.3.0.dev0*), self-test from the installed copy 25/25, clean uninstall.
