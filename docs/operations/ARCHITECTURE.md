# HRFlow Operations — architecture

Same stack as the rest of HRFlow: Python 3.12, PySide6, Polars, python-calamine/openpyxl/xlsxwriter,
reportlab. New: the standard-library `sqlite3` for operational state. No new third-party dependency.

## Modules

```
src/hrflow/operations/
  model.py      Operation, SourceFile, Run, Case, Decision, Package; CaseState / Action / transitions;
                ClosingState; input roles per operation kind
  store.py      OperationStore: SQLite schema v1 (versioned by PRAGMA user_version), transactions,
                append-only decisions and audit events (triggers), purge of a whole operation
  service.py    OperationService: import + fingerprint, mappings, engine runs (payroll; attendance +
                leave), run currency, proposed output, output re-check, dependency fingerprint,
                closing-state derivation
  cases.py      Finding → case rules (category, correction kind, critical), stable case IDs, sync,
                decide() with validation and version check, batch_decide(), counts
  output.py     Proposed payroll output from accepted cases; record reconciliation
  attendance.py Proposed attendance output (added punches / filled cells) and re-check
  bridge.py     Destination profiles, deterministic transformer, validation, atomic writer, read-back
  closing.py    Closing gates, package writer, independent post-write verification, manifest
src/hrflow/ui/
  ops_page.py   Operations page: list, create form, workspace shell, Overview, Checks
  ops_files.py  File cards (status, preview, column mapping, payroll column check)
  ops_resolve.py Resolution Center (filters | cases | details, batch bar, pinned blockers)
  ops_output.py Proposed output, Bridge editor, source → destination → validation → export
  ops_closing.py Checklist, exceptions, Prepare package, package history and verification
  ops_common.py Controller: open operation, loaded datasets, one background job at a time
src/hrflow/i18n/catalog_ops.py   English / Arabic strings (≈470 keys)
```

The existing engines are called through `hrflow.app.tasks.run_task` with the same `TaskInputs` the
standalone pages use. One refactor was needed: `payroll_config()` was extracted from `run_payroll` so the
proposed output can be re-checked with exactly the same configuration.

## Data model (SQLite, `%APPDATA%\HRFlow\operations\hrflow_operations.db`)

| Table | Purpose | Notes |
|---|---|---|
| `operations` | one row per monthly operation | period, workspace, policy options + version, closing state, chosen Bridge profile |
| `source_files` | registered input files | path, sheet, header row, size, SHA-256, rows, column names. Older versions stay (inactive). **No cell values.** |
| `mappings` | column mapping per file role | JSON, confirmation fingerprint (payroll column check), version |
| `runs` | engine runs | task, purpose (`source` / `output_recheck`), input hashes, mapping fingerprint, policy version, finding counts |
| `cases` | resolution cases | stable ID, code, severity, category, role, employee key, row(s), column, day, **original value**, **proposed value**, kept row, exception reason, state, version |
| `decisions` | decision history | append-only (UPDATE/DELETE refused by triggers) |
| `bridge_profiles` | destination formats | JSON definition, version (raised on every change), last status |
| `packages` / `artifacts` | generated packages | folder, status, dependency fingerprint, manifest SHA-256, verification steps; file checksums |
| `audit_events` | audit log | append-only; operation, kind, before/after JSON, reason, label |

**Exposure and retention.** Case rows hold the values needed to review them (for example a flagged salary
and its proposed replacement). The database is not encrypted; it lives in the Windows user's profile and
is protected like the user's documents. Deleting an operation (Operations list → trash icon, confirmed)
purges all of its rows including history. Packages are ordinary files in the chosen workspace folder and
are not deleted by HRFlow. Logs contain no cell values.

## Key mechanisms

* **Stable case IDs**: SHA-256 of operation, task, code, file role, employee key, column, day and an
  occurrence index (row number when there is no key). Duplicate-row findings with the same key form one
  case listing all rows. Re-running the checks updates cases; a finding that disappears closes its case
  (system decision); one that returns reopens it; a decided case whose source value changed goes back to
  *Under review*.
* **Concurrency / repeated actions**: every decision carries the case version shown on screen; a stale
  version records nothing. A decision that would change nothing records nothing.
* **Proposed output**: built from the in-memory source plus accepted cases; every change is checked
  against the current source value; conflicts, missing targets and changed-and-excluded rows are blocking
  problems. Attendance punches added by cases get negative row numbers.
* **Output re-check**: the same engine runs on the proposed output. Findings that no source case covers
  become cases of `<task>.output` (category *Introduced by corrections*). The gate blocks while such a
  critical issue is unresolved, and while an accepted correction leaves its own finding in place.
* **Dependency fingerprint**: hash of active file hashes, mappings, policy, every case's decision state
  and the Bridge profile version. It is stored with each package; any difference marks the package
  outdated and the operation *Reopened*.
* **Atomic package**: written to `.~hrflow-package-*`, verified, then renamed. A failure removes the
  temporary folder; a failed verification produces a folder ending `_INVALID` and an invalid package row.
* **Threads**: imports, engine runs, closing evaluation and package writing run on a worker; the store
  serialises access with a lock; the UI runs one job at a time.

## Performance (100,000 payroll rows, ~4,500 cases; `docs/operations/results/bench_operations*.json`)

| Step | 2 performance cores | 2 efficiency cores (low-end proxy) |
|---|---:|---:|
| Import 3 files + fingerprints | 1.1 s | 4.3 s |
| Checks (existing engine) | 3.0–3.3 s | 12.4 s |
| Create ~4,500 cases | 0.16 s | 0.64 s |
| Load the Resolution Center list | 0.07 s | 0.26 s |
| One decision (median) | 0.6 ms | 1.2 ms |
| Closing evaluation (incl. output re-check) | 6.1–7.0 s | 26 s |
| Package write + verification | 9.8 s | 35 s |
| Extra memory | ≈290 MB | ≈290 MB |
| Database size | 2.7 MB | 2.7 MB |

The efficiency-core figures are a proxy measured on this PC, not a measurement on a physical low-end
office computer.
