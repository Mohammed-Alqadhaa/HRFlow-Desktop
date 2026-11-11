# Test matrix — HRFlow Reconcile and the Operations Inbox

Branch `feature/hrflow-reconcile` (development version 1.3.0.dev0). The Monthly Operations scenarios of
1.2 are in `TEST_SCENARIOS.md` and are unchanged.

Where a requirement is checked:

* **Unit** — `tests/reconcile/test_engine.py` (pure engine, hand-written records)
* **Service** — `tests/reconcile/test_service.py` (operation store, decisions, packages; three small files)
* **Window** — `tests/ui/test_reconcile_ui.py` (the real `MainWindow`, off-screen, through the page's controls)
* **Validation** — `qa/reconcile/run_validation.py` on the synthetic 1,000-employee company; expected cases
  come from `qa/reconcile/generate.py`, which contains no HRFlow code. Result:
  `results/reconcile_validation.json` (**52 / 52 checks**)

## The 20 required scenarios

| # | Scenario | Planted in the synthetic company | Unit | Service | Window | Validation |
|---|---|---|---|---|---|---|
| 1 | Employee exists in only one source | 8 not registered in the insurance export, 6 without a contract row, 5 paid but not in the master, 4 only in the insurance export, 2 only in the residency list (66 "missing" cases) | ✓ | ✓ | ✓ | ✓ exact |
| 2 | Status conflicts across sources | 7 excluded in the insurance export, 4 ended in the contracts list, all active in the master | ✓ | ✓ | ✓ | ✓ exact |
| 3 | Different salary definitions | Insurance "Contribution Wage" next to basic / housing / gross / net: **no** comparison unless the user switches on their own rule (then exactly 24 planted employees) | ✓ | ✓ | ✓ | ✓ exact |
| 4 | Confirmed salary disagreement on equivalent fields | 9 basic, 5 housing, 3 transport differences between payroll and master | ✓ | ✓ | ✓ | ✓ exact |
| 5 | Employee ID with leading zeros | 3 payroll rows lost their zeros: not matched, reported on both sides, hint shown | ✓ | — | — | ✓ |
| 6 | Duplicate identifiers | 4 employees twice in the payroll, 2 twice in the master | ✓ | — | — | ✓ exact |
| 7 | Missing identifiers | 3 payroll rows and 2 insurance rows without identifier | ✓ | — | — | ✓ exact (row numbers) |
| 8 | Similar names, different employees | 6 pairs with identical names stay 12 separate employees | ✓ | — | — | ✓ |
| 9 | Different snapshot dates | Insurance export taken 20 Oct, the rest 31 Oct: 12 hired after it and 6 who left after it are information, not conflicts | ✓ | ✓ | ✓ | ✓ exact |
| 10 | Ambiguous identity mapping | 2 rows with the right employee number and an unknown ID number; 1 row carrying one employee's number and another's ID: held, then *link* and *keep apart* decisions applied | ✓ | ✓ | — | ✓ exact |
| 11 | Incorrect column mapping | Department chosen as the employee number; net pay chosen as basic salary | ✓ | ✓ | ✓ | ✓ |
| 12 | Arabic names and headers | Contracts list entirely in Arabic (headers, names, status words); Arabic-Indic digits; Arabic window | ✓ | — | ✓ | ✓ |
| 13 | Expired and future-dated contracts | 11 ended before 31 Oct, 4 starting after it | ✓ | — | — | ✓ exact |
| 14 | Correctly resolved discrepancy | Accepted correction appears in the corrected copy only; rebuilt independently cell by cell | — | ✓ | ✓ | ✓ |
| 15 | Rejected proposed correction | Listed as rejected, applied nowhere, still unresolved | — | ✓ | — | ✓ |
| 16 | Unresolved critical issue | Package is *interim*, operation not marked prepared | — | ✓ | ✓ | ✓ |
| 17 | Source file changed after a decision | Second insurance export: the one case whose value changed is reopened, the others keep their decision, fixed ones close | — | ✓ | — | ✓ exact |
| 18 | Re-run without duplicate cases | Three runs, identical case IDs | — | ✓ | — | ✓ |
| 19 | Reopened operation after restart | Store closed and reopened; window closed and a new one opened | — | ✓ | ✓ | ✓ |
| 20 | Complete validated export package | Final package: 14 verification steps pass; Arabic package too | — | ✓ | ✓ | ✓ |

"✓ exact" means HRFlow's set of cases equals the generator's expected set — nothing missing, nothing
extra (181 cases for the first export, 142 after the second).

## Safety properties

| Property | How it is checked |
|---|---|
| No silently merged identities | Validation: twins separate; only planted duplicates have two records in one source; ambiguous groups held |
| No unexplained record loss | Validation: for every file, records linked + records without identifier = rows in the file (counted with openpyxl / csv) |
| No unauthorised change to salary or status | Corrected copies rebuilt here from raw cells plus the intended changes and compared cell by cell; HRFlow's own cell-by-cell check is a package verification step |
| Source files untouched | SHA-256 of every input before and after (validation, service and window tests) |
| Sensitive identifiers | Operations database scanned for every national ID and name of the synthetic company: none found; manifest scanned likewise |
| Decisions are append-only and need reasons | Service tests (critical confirm without reason refused; batch refused for critical cases) |
| Stale results are not used | Service tests and validation: file, mapping, rule or identity-decision change makes the run and the package outdated |

## Automated tests added

| File | Tests |
|---|---|
| `tests/reconcile/test_engine.py` | 25 |
| `tests/reconcile/test_service.py` | 20 |
| `tests/ui/test_reconcile_ui.py` | 3 |
| `tests/security/test_security.py` | 1 (one version for application, installer and exe properties); the existing self-test test now also runs the two reconciliation steps with networking blocked |

## Not covered

* Real exports from any government platform or HR system (none were available; all layouts are fictional).
* Reconciliation inside the installed (frozen) application beyond the self-test's three-file example
  (25/25 on the CI runner): no larger data set and no hands-on use.
* A physical display: the window tests and screenshots use Qt's off-screen platform with the Windows fonts.
* Hijri dates inside a reconciliation (the date-format choice exists and is the engine used elsewhere, but
  no reconciliation test uses it).
