# HRFlow Operations — test scenarios

All data is synthetic. Expected values in the tests are written out by hand or derived in the QA scripts
from the raw spreadsheet cells — not computed with HRFlow code.

## Acceptance scenarios (brief §14)

| Scenario | Automated test(s) | Real window | Result |
|---|---|---|---|
| A — payroll review: unexpected salary change → case → proposed corrected salary with reason → accepted → revised preview → validated proposed file → original unchanged → audit history | `tests/operations/test_payroll_operation.py::test_scenario_a_salary_correction_end_to_end` (amounts as `Decimal`, totals by hand, SHA-256 of the source before/after, decision history, change file, manifest without employee data) | `tests/ui/test_operations_ui.py::test_payroll_closing_through_the_window` (Propose / Accept buttons) | PASS |
| B — duplicate payroll row: both rows traceable, review, choose kept record, preview impact, excluded only after the decision, audit keeps both references | `test_scenario_b_duplicate_row_needs_an_explicit_decision` | same window test (radio button for the kept row) | PASS |
| C — missing check-out: case → proposed time with reason → recalculated attendance → original untouched → corrections file | `tests/operations/test_attendance_operation.py::test_scenario_c_missing_checkout_in_a_punch_log`, `test_missing_checkout_in_a_daily_layout` | `test_attendance_missing_checkout_through_the_window` | PASS |
| D — file transformation: profile with different names and date formats, transform, preview, missing mandatory values detected, export only after validation, reuse next month | `tests/operations/test_bridge.py` (9 tests: formats, required values, unmapped values and duplicate keys, xlsx/csv read-back, reuse + schema change + versioning, no rounding, concatenation and formula-like text, structural errors) | Output stage screenshots | PASS |
| E — unresolved critical payroll findings block the package; each blocker identifiable; resolving updates readiness; package only when conditions met | `test_scenario_e_unresolved_critical_cases_block_the_package` | `ops_closing_blocked.png`, `ops_closing_blockers_pinned.png`, `ops_closing_ready.png` | PASS |
| F — source changed after the package: fingerprint change detected, results stale, earlier package kept, new outputs not current until regenerated | `test_scenario_f_changed_source_makes_results_stale`, `test_changed_value_reopens_a_decided_case` | — | PASS |
| G — restart midway: operation exists, decisions preserved, unresolved cases open, no corruption, repeated actions create no duplicate decisions | `test_scenario_g_restart_keeps_decisions_and_ignores_repeated_clicks` (SQLite `integrity_check`), window test step 15 (new window, same database) | window test | PASS |
| H — gross salary mapped into a basic-salary destination column: detected, explicit review required, no misleading file | `test_scenario_h_gross_into_basic_salary_needs_review`, `test_mapping_that_conflicts_blocks_the_run` | `ops_bridge_validation_role_mismatch.png` | PASS |

## Further automated checks

* State machine: invalid transitions, reasons, identical proposals, append-only history (triggers),
  whole-operation purge — `test_invalid_transitions_are_refused`, `test_history_is_append_only`.
* Batch safety — `test_batch_refuses_critical_and_allows_safe_actions`.
* Audit log file = decisions — `test_audit_log_csv_matches_decisions`.
* Ineffective corrections (OPS-D02) — `test_ops_d02_accepted_value_that_leaves_the_issue_blocks_closing`,
  `test_ops_d02_correction_that_does_not_resolve_its_finding_blocks_closing`.
* Pinned closing blockers (OPS-D03) and right-to-left row selection (OPS-D04) — UI tests.
* Arabic page — `test_operations_page_in_arabic`.
* The summary PDF does not claim the post-write verification (OPS-D05) — `test_ops_d05_summary_pdf_does_not_claim_a_verification_that_runs_later`.
* Installed program: the self-test (`HRFlow.exe --self-test`) now prepares a complete monthly payroll
  closing package (23 steps).

## Independent validation on the Horizon company (1,000 employees)

| Script | What is compared | Result |
|---|---|---|
| `qa/operations/payroll_closing.py` | 84 findings / 83 cases; 11 intended changes, a rejected proposal, a duplicate decision and an exclusion; every cell of the proposed payroll vs raw source + intended changes (amounts exact, thousands separators treated as formatting), IDs, five money totals, change file, exclusion sheet, pending/resolved files, audit log, manifest checksums and input fingerprints, no employee data in the manifest, PDF text, untouched sources | **26 / 26** |
| `qa/operations/attendance_closing.py` | 303 attendance findings (= ground truth) + 16 leave findings in one operation; 8 proposed punches; the gate refuses the 3 that cannot close a night shift; the 5 others: corrected punch log = raw rows + intended punches, re-check loses exactly those missing-punch findings, corrections file, manifest, untouched sources | **16 / 16** |

## Real-window evidence

`qa/operations/gui_operations.py en|ar [light]` drives the application's own `MainWindow` off-screen
through both operations and writes 60 screenshots to `docs/operations/evidence/` (English dark, Arabic
dark, English light). Hands-on use of the *installed* program by a person was not possible in this
environment (desktop control not granted earlier); see the QA report.
