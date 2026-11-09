# HRFlow Operations — implementation status (1.2.0-rc.1)

Legend: **Done** = implemented, tested, used in the real window · **Partial** = implemented with a stated
limit · **Not started** = not built in this release.

## Phases

| Phase | Status | Notes |
|---|---|---|
| 0 Baseline audit | Done | Started from `v1.1.0-rc.5` (branch `qa/final-release-gates`, 273 tests passing, no open QA defects). Branch `feature/hrflow-operations`. |
| 1 Local operation storage | Done | SQLite schema v1, versioned migrations, source-file fingerprints, runs, append-only decisions and audit log, purge. |
| 2 Resolution Center | Done | Cases, state machine, item-level corrections, batch-safe actions, history, filters, categories, search, pinned closing blockers. |
| 3 HRFlow Bridge | Done | Profiles, versioning, deterministic transformer, preview, validation, xlsx/csv export with read-back. |
| 4 Monthly Closing | Done | 10 gates, verified package, manifest, outdated-package detection and reopen, package history. |
| 5 Integrated payroll workflow | Done | End-to-end in the window; independent validation 26/26; 100k-row benchmark. |
| 6 Attendance and leave | Done | Same framework: proposed punches/cells, re-check, leave reconciliation in the same operation, validation 16/16. |
| 7 Hardening and delivery | Done (see QA report) | Arabic/English, light/dark screenshots, privacy notes, benchmarks, installer, CI, release candidate. |
| Third delivery (employee data, department mapping, expiry review, saved recurring operations) | **Not started** | Deliberately left for after review of the payroll and attendance flows. |

## Features (brief §3–§13)

| Feature | Status | Where |
|---|---|---|
| Monthly Operations area near the Dashboard, Dashboard entry point, command-palette entry | Done | sidebar *Monthly Operations*, Dashboard header button |
| Concise create form (month, operation, workspace, optional name, optional saved workflow) | Done | `ops_page.CreateForm` |
| Guided file cards, preview, mapping, payroll column check | Done | `ops_files.py` |
| Dataset reuse within the operation without silent substitution | Done | fingerprint check on every load; *Use the new version* is explicit |
| Engines reused: payroll pre-check, attendance audit, leave reconciliation | Done | `service.compute_all` |
| Cases with stable ID, operation, employee, source file and row, code, severity, values, reason, state, history, timestamps, output applicability | Done | `cases` table, details panel |
| Payroll actions: confirm, propose value, request review, defer; duplicate: keep record; invalid allowance: propose replacement | Done | |
| Attendance actions: proposed check-out/in time with reason; lateness: confirm with explanation / review / leave unresolved | Done | lateness is never corrected automatically |
| Employee-data cases (duplicates, missing fields, department names, dates, status) | Partial | payroll *missing field*, *missing ID*, *status conflict* and duplicates are cases; a separate employee-data operation (cleaning/validation engines) is **not started** |
| Batch actions only where safe | Done | confirm / review / defer / exception; critical refused |
| Uniform department-name correction as a batch | **Not started** | part of the third delivery |
| Audit: before/after state, timestamp, label, reason, record, version | Done | `decisions`, `audit_events`, `Change_Audit_Log.csv` |
| Bridge transformations listed in §6 | Done | rename, order, required/optional, types, date/time/decimal formats, constants, defaults, field selection, concatenation, value maps, leading zeros; record exclusion only through accepted cases |
| Bridge pre-export validation (§6) | Done | |
| Closing dashboard figures from recorded data | Done | Overview tiles |
| Configurable closing gates, controlled exceptions for non-critical items | Partial | gates are fixed in code (the safe defaults of §7); exceptions per case with a reason; gate configuration per company is not offered |
| Closing states and reopen logic | Done | |
| Closing package and manifest (§8), package validation (§8) | Done | |
| Motion (opening, stages, expanding details, filters, state changes, previews, package completion), Reduce Motion | Done | existing motion helpers; all honour Reduce Motion |
| English, Arabic RTL, dark, light | Done | screenshots in all three |
| Responsive Resolution Center | Partial | filter pane hides automatically below ~980 px and on demand; panels are resizable; minimum window 1080×660 |

## Limitations

* No authenticated approval: decisions are locally recorded with an optional name label.
* Attendance corrections set a time on the case's own day; an overnight shift whose check-out belongs to
  the next calendar day cannot be corrected this way (the gate refuses such a correction; record an
  exception and correct it in the source system).
* Gates are not configurable per company; non-critical items need a recorded reason, critical ones a
  resolving decision.
* The operations database is not encrypted (Windows profile protection only); see ARCHITECTURE.md.
* Bridge offers the common conversions only; no expressions, no multi-sheet destinations, no fixed-width
  text files.
* Package writing has a progress label but no cancel button; it is atomic (a failure leaves no partial
  folder).
* Performance measured on one PC (2 performance cores, and 2 efficiency cores as a low-end proxy), not on
  a physical low-end office computer.
