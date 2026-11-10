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

---

# Part 2 — HRFlow Reconcile and the Operations Inbox (development, 1.3.0.dev0)

## What was reused

| Existing piece | Used for |
|---|---|
| `operations/store.py` (SQLite, versioned migrations, append-only decisions and audit log) | A reconciliation is an operation of kind `reconcile`; its sources are file roles `s1`…`s6`; its mapping, runs, cases, decisions and packages use the same tables |
| `operations/cases.py` (stable case IDs, state machine, `sync_cases`, `decide`, `batch_decide`) | Every difference is a case; re-runs update, close, reopen or invalidate cases exactly as for payroll |
| `operations/service.py` (fingerprints, registered files, run currency, dependency fingerprint) | `ReconcileService` subclasses `OperationService` |
| `operations/output.py`, `operations/closing.py` (`ProposedOutput`, `_unauthorised`, workbook writer, PDF fonts) | Corrected copies and their cell-by-cell authorisation check; report workbooks |
| `operations/bridge.py` | Optional destination layout |
| `importers/`, `validation/values.py`, `core/roles.py` | Reading files as text, exact decimals, date parsing with ambiguity detection, header synonyms |
| `ui/ops_resolve.py` (Resolution Center) | The review stage is the same widget with another list model and details panel |
| `ui/ops_common.py`, `ui/ops_page.py`, components, motion, theme | Controller, operation cards, stage layout |

No engine of 1.0–1.2 was changed. Changes to shared code: `OperationKind.RECONCILE`, `Correction.ACTION`,
four case columns and two decision columns (schema v2), `decide()` records the proposal target and the
kind of conclusion, a finding may carry the rows of a group, `ResolutionCenter` creates its model and
details panel through two overridable methods, the monthly list shows monthly kinds only.

## New modules

| Module | Responsibility |
|---|---|
| `reconcile/schema.py` | Source types, identifier types, comparable fields, pay definitions, normalisation (identifiers, text, status words, name skeletons), shortening of sensitive identifiers, `SourceSpec` |
| `reconcile/mapping.py` | Column suggestions from headers; the data-based column check and its fingerprint |
| `reconcile/engine.py` | Pure function `reconcile(sources, options, period_end, context)`: matching, holding, comparison, findings, statistics |
| `reconcile/service.py` | Sources, confirmations, `match` (worker thread), `record_match`, decision validation, equivalences, checklist, state |
| `reconcile/package.py` | Deliverables, verification, manifest |
| `ui/recon_page.py`, `recon_sources.py`, `recon_match.py`, `recon_review.py`, `recon_deliver.py`, `recon_common.py` | Data Reconciliation page and its stages |
| `ui/inbox_page.py` | Operations Inbox |
| `i18n/catalog_recon.py` | English and Arabic strings, finding messages and titles |

## Schema v2

`ALTER TABLE cases ADD target_role, resolution, assignee, due_date`; `ALTER TABLE decisions ADD target_role,
resolution`; one index. Applied in one transaction when a v1 database is opened; existing rows keep NULL.
A 1.2 application refuses a v2 database with "created by a newer HRFlow version" (existing behaviour).
Tested: `test_schema_v1_database_is_migrated_without_losing_cases`.

A source's description (name, kind of system, owner, coverage, as-of date, date format) is stored with its
column mapping in the existing `mappings` table, so changing any of it changes the mapping fingerprint and
makes the last run outdated — no second invalidation mechanism.

## Matching

1. Identifiers are normalised to text (trimmed, ASCII digits, upper case); leading zeros are kept.
2. Records without any usable identifier become *record without identifier* cases and are not matched.
3. A union-find over all records links records that share an identifier value of the same kind. Kinds:
   `employee_id`, `national_id`, and `alt:<name>` — a source-specific number links only to a source that
   declared the same name.
4. A component is an employee if no identifier kind has two values and no source has two records with
   different identifiers. Identical-identifier repeats inside one source are a *repeated identifier* case;
   the employee still counts as present there, but that source's values are not compared (which row is
   right is unknown).
5. Any other component is **held**: one *identity question* case, nothing else. The case value is a
   signature of the (shortened) identifiers. An accepted decision is passed back to the engine as
   `DecisionContext.links[entity key] = (signature, "link" | "separate")` and applies only while the
   signature is unchanged. *Link* is possible only with at most one record per source. *Separate* divides
   the group along the lowest-priority disputed identifier; a record that does not carry it stays with the
   group it shares another identifier with (earliest source slot wins), recursively.
6. A source of which fewer than 2 % of the records match anything (both sides ≥ 20 records) gets a
   *source matches almost nothing* case, and presence findings involving it are held back until the
   mapping is fixed or the case is confirmed.

The identity decisions are part of the run's fingerprint (`ReconcileService.mapping_fp`), so accepting one
makes the last run outdated and the checklist asks for a new run.

## Why a decision survives a re-run, and when it does not

Each finding carries a canonical value: `s1=12000|s2=12500` for pay (formatting removed), status classes,
ISO dates, normalised text, a hash for names. `sync_cases` compares it with the stored one: unchanged →
the case and its decision stay; changed while proposed / accepted / confirmed → the case goes back to
*under review* with a system entry in its history; finding gone → closed with its history; finding back →
reopened. Case IDs derive from operation, code, source role, employee reference and field, so a re-run
cannot create a duplicate.

## Threads

Importing, matching **and recording the run** (creating cases) run on a worker; so does writing the
package. The column check reads every mapped column, so its result is cached per source until the
mapping, the file or the allowed identifiers change. Measured in the real window with 10,000 employees:
longest event-loop pause 75 ms during matching (578 ms before recording was moved off the UI thread).

## Privacy boundaries (what is and is not protected)

* Stored in the operations database: file paths and fingerprints, column names, mappings, counts, and per
  case the compared values needed to review it (status, dates, department, job title, **pay amounts**),
  employee IDs, shortened national / residence IDs. **Not stored:** full national / residence IDs, names,
  any row that produced no finding.
* The shortened form is the last four characters plus a 4-character check code derived from the identifier.
  It keeps two identifiers apart; it does not reveal the identifier, but it is not anonymisation: someone
  who already knows an identifier can recognise its short form.
* The database is not encrypted; it is protected by the Windows account like the user's other files.
  Deleting a reconciliation removes its rows; packages already written to the workspace folder stay.
* Packages contain employee data by design (they are the working papers). The manifest does not.
* No network code was added. No telemetry. Logs contain message keys and exception class names, not cell
  values (unchanged rule).
* Offline does not mean compliant: whether storing these values on a given PC meets the company's
  obligations under the applicable personal-data rules is the company's assessment to make.

## Performance (synthetic companies, five files; `results/recon_bench*.json`)

This PC (i5-14400F), process pinned to two cores.

| Employees (rows in 5 files) | Cases | Import + fingerprints | Column checks | Match + compare | Record run, create cases | Unchanged re-run | Interim package + verification | Peak memory | Database |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 (428) | 40 | 0.10 s | 0.03 s | 0.05 s | 0.05 s | 0.12 s | 0.5 s | 100 MB | 0.14 MB |
| 1,000 (4,266) | 181 | 0.15 s | 0.05 s | 0.23 s | 0.08 s | 0.32 s | 0.6 s | 114 MB | 0.21 MB |
| 10,000 (42,492) | 1,792 | 0.55 s | 0.43 s | 2.5 s | 0.66 s | 2.9 s | 2.1 s | 204 MB | 0.97 MB |
| 50,000 (212,553) | 8,952 | 2.2 s | 1.5 s | 10.8 s | 2.9 s | 14.5 s | 9.6 s | 554 MB | 4.5 MB |

Two efficiency cores (a proxy for a low-end office PC, not a measurement on one): 10,000 employees —
match 8.9 s, package 7.6 s; 50,000 — import 9.2 s, match 44 s, record 11 s, package 38 s, peak 546 MB.
Five further matching runs changed process memory by 1–26 MB (no steady growth). Inbox query for 5,000
of 8,952 cases: 84 ms (329 ms on efficiency cores).
