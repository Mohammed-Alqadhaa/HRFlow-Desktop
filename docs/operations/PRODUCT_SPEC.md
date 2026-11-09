# HRFlow Operations — product specification (as implemented in 1.2.0-rc.1)

HRFlow Operations turns HRFlow from *import → analyse → report* into a monthly workflow that ends in
useful files:

`Import → Validate → Resolve → Transform → Review → Close → Deliver`

It is built on the existing engines (payroll pre-check, attendance audit, leave reconciliation), the
existing import, mapping and export code, and the existing design. The standalone tools are unchanged
and remain available from the sidebar.

## Who it is for

HR employees who prepare a month's payroll or attendance from Excel/CSV files exported by other
systems, and who today fix and reformat those files by hand before handing them on.

## What it does

| Step | What the user does | What HRFlow does |
|---|---|---|
| 1. Create | Picks the month, the operation (*Payroll closing* or *Attendance & leave closing*), a workspace folder, an optional name and optionally a saved workflow to start from. | Creates the operation in the local operations database (period start/end from the month). |
| 2. Import | Chooses files on guided cards: current payroll, previous payroll, employee master (required for payroll), approved overtime (optional) — or attendance (required), shift schedule, approved leave, employee master (optional). | Imports read-only, records SHA-256, size, rows and columns, previews the first 200 rows, suggests column mappings (payroll: the inline *Column check* with block / confirm / info). Files are reused for every check of the operation and re-verified by fingerprint each time; a changed file is never substituted silently. |
| 3. Check | Sets the few company settings that matter (payroll: change threshold, decimals, overtime tolerance; attendance: working days, shift, grace periods, overtime threshold, holidays) and presses *Run checks*. | Runs the existing engines (attendance operations also run leave reconciliation when a leave file is present) and turns every finding into a persistent case. Re-running updates the same cases. |
| 4. Resolve | In the **Resolution Center** filters cases, opens one, reviews the original value and proposes a replacement, picks the record to keep for a duplicate, records a reason, accepts or rejects a proposal, confirms a value as correct, requests review, defers, or records an exception for a non-critical case. | Validates every decision against the state machine and the case version, stores it with before/after state, reason, time and the optional reviewer label. No source file is touched. |
| 5. Output | Reviews the proposed output, re-checks it, and chooses a destination format (*keep the source layout* or a saved **Bridge** format). | Builds the proposed output from the source plus **accepted** decisions only, reconciles record counts, re-runs the same engine on it, converts it to the destination layout and validates every value. Issues introduced by corrections become cases of their own. |
| 6. Close | Opens the closing checklist; fixes each blocker; records reasons for any non-critical items left open; presses *Prepare closing package*. | Evaluates 10 gates from recorded data, writes the package to a temporary folder, re-opens and verifies every file, writes the manifest, then moves the folder into place (`HRFlow_Closing_YYYY-MM`, `(v2)`… for later versions). A later change to any input, mapping, setting, decision or destination format marks the package outdated and reopens the operation; earlier packages stay on disk and in the history. |

## Deliverables (closing package)

| File | Content |
|---|---|
| `Payroll_Proposed_For_Import.xlsx/csv` or `Attendance_Proposed_For_Import.xlsx/csv` | The proposed data in the chosen destination layout. Proposed, reviewable — never a payment instruction. |
| `Payroll_Changes.xlsx` / `Attendance_Corrections.xlsx` | Every accepted change (original → proposed, reason, label, time) and every record left out. |
| `Exceptions_Resolved.xlsx` | Cases confirmed correct, accepted for output, or closed because the finding is gone. |
| `Exceptions_Pending.xlsx` | Cases still open, with the recorded reason that allowed closing to continue. |
| `Change_Audit_Log.csv` | Every decision of the operation, including system events. |
| `Monthly_Closing_Summary.pdf` | Gates, case counts, outstanding issues, files, record reconciliation, and the statement that the package is not an approval or payment instruction. |
| `Package_Manifest.json` | Operation ID, period, input fingerprints, mapping versions, policy version, destination format version, processing runs, output checksums and row counts, validation results, blockers. No employee data. |

## Rules that do not bend

* Imported originals are never modified (verified by SHA-256 before and after in QA).
* Only accepted corrections reach an output; a proposal alone changes nothing.
* A record is left out only by an accepted duplicate or exclusion decision; record counts are reconciled.
* Financial corrections, exclusions and identity changes are decided one case at a time; batch actions
  are limited to confirm, request review, defer and record exception, and refuse critical cases where
  that would hide a financial issue.
* Critical findings (errors and financial findings) must be resolved; deferring them blocks closing and
  no exception can be recorded for them.
* A correction that does not resolve its finding, or introduces a new critical issue, blocks closing.
* A decision is a *locally recorded review decision*. The reviewer name is an optional label, not an
  authenticated identity. A prepared package is not an approval and not a payment instruction.
* Offline only: no AI, no cloud, no telemetry, no network, no database server.

## Out of scope (not built)

Integrations with named HR/payroll systems (none has been supplied and tested — Bridge is a generic,
template-driven converter), employee self-service, payment execution, authenticated approvals,
employee-data/department/expiry operations (third delivery: not started), saved recurring operations.
