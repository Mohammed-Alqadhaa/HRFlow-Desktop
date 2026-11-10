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

---

# Part 2 — HRFlow Reconcile and the Operations Inbox (development, 1.3.0.dev0)

Branch `feature/hrflow-reconcile`. Not released. Part 1 above (Monthly Operations, 1.2) is unchanged.

## Positioning

HRFlow is an **offline operational workbench** for the work that remains *between* a company's HR systems:
comparing what each system says about the same employee, deciding each difference, and leaving with lists
of what to change where. It does not replace the HR system, the payroll system or any government platform,
it does not connect to any of them, and it sends nothing anywhere. It works from files the company exported
itself.

## The task it removes

| Question | Answer |
|---|---|
| What task does it eliminate or simplify? | Comparing employee lists from several systems by hand (lookups in a combined workbook), keeping a side list of what to fix where, and re-checking after each new export |
| Who does it? | HR officer, payroll officer or government-relations officer in a company whose systems are not connected to each other (a hypothesis — see `docs/research/SAUDI_HR_OPERATIONAL_OPPORTUNITIES.md`) |
| What do they use today? | The employee master, the payroll workbook, and lists exported from platforms they are authorised to use |
| What must a person still decide? | Which column means what; whether two contradicting records are the same person; for every difference, which system needs a change — or that both values are right |
| What does HRFlow hand over? | A findings workbook, correction proposals, one action list per source, corrected copies of company files, the unresolved list, the decision history, a summary and a verified manifest |
| How do we know it saves work? | Not yet measured with practitioners. Measured so far: 1,000 employees in five files are matched and compared in under half a second, and a second export is reconciled against earlier decisions without re-reviewing unchanged cases (in the synthetic scenario 23 cases closed by themselves, one decided case was reopened because its value changed, and every other decision was kept) |

## Workflow

**Sources → Matching → Review → Deliverables**, with an Overview and the shared Operations Inbox.

1. **Sources.** Up to six files. For each one the user says what it is: a name, the kind of system (a
   descriptive label — never a claim that the file is an official export), who maintains it (company file or
   external platform), whether it lists all employees or only some, and the date the data is valid for.
   HRFlow suggests columns from the headers (English and Arabic) and then **checks the data** behind every
   choice: is the identifier filled and unique, do the dates parse, does a pay column hold amounts, does the
   header say "net" while the column is used as basic pay. The user confirms each source; matching is
   refused until then. A changed file or mapping withdraws the confirmation.
2. **Matching.** Records are linked only by identifiers the user allowed: employee ID, national / residence
   ID, or a source-specific number that two sources share under the same name. Identifiers are text:
   leading zeros matter. Names never link records. Records that cannot be one person without contradiction
   are **held** until a person decides.
3. **Review.** Every difference is a case in the shared case engine. The panel shows each source's value
   with its export date, file column and row, why the values were compared, the actions possible now and what
   each action leads to. HRFlow never marks a value as the wrong one.
4. **Deliverables.** A package can be written at any time once sources, columns and matching are in order.
   With open cases it is marked *interim* and contains only what was decided.

## What is compared

| Field | Rule |
|---|---|
| Presence | An employee missing from a source that is expected to list everyone. Not reported when the employee left (every status says so, or the newest export says so and the source where they are missing is at least as recent). Reported as information when the employee was hired after that source's export date. |
| Employment status | Active / left / on leave / suspended, from English and Arabic status words; unknown words compare as text. A termination between two exports, with a termination date on record, is information. |
| Hire date, termination date, contract dates | Compared as dates; unreadable or ambiguous dates are reported, never guessed |
| Department, job title, nationality | Compared as text (case, spacing, Arabic letter variants ignored). The user can record that two wordings mean the same; every such case then closes at the next run. |
| Pay | **Only columns given the same meaning** (basic, housing, transport, other allowances, gross, net, deductions, wage registered on a platform). A registered wage is never compared with basic, gross or net pay — unless the user switches on their own rule "registered wage = basic + housing", off by default and labelled as theirs. |
| Names | Never used to link. A link whose names share no word (same script) is flagged for a second look; a same-name record under another identifier is offered as a hint only. |
| Contracts | Contract ended before, or starts after, the period: listed for follow-up |

## Decisions

| Action | Effect |
|---|---|
| Both values are valid | Concluded with a reason; nothing changes anywhere |
| Reviewed — no change / Expected — no action | Concluded with a reason |
| Request investigation | Under review; follow-up label and due date can be set |
| Propose → Accept / Reject | A proposal names the source to change and the value. Accepted for a **company file**: the change appears in a corrected *copy* of that file and on its action list. Accepted for an **external platform**: an item on that platform's action list — HRFlow sends nothing. Rejected: recorded, applied nowhere, case stays open. |
| Register in this source / should not be in the other sources | Action-list items for the sources concerned |
| Same person — link / different people — keep apart | Applied by the next matching run; kept across later runs while the identifiers are unchanged |
| Defer, record exception (non-critical), reopen, batch confirm / review / defer / exception | As in Monthly Operations; batch actions refuse critical cases |

Critical cases (pay, status, presence, identity, repeated or missing identifiers) need an item-level
decision with a reason. A locally entered name is a label, not a verified identity; a decision here is not
an official approval.

## Deliverables

| File | Content |
|---|---|
| `Reconciliation_Findings.xlsx` | Summary; sources with fingerprints and mapped columns; where each employee was found; every difference with each source's value, state, conclusion, reason, follow-up |
| `Correction_Proposals.xlsx` | Accepted, awaiting and rejected proposals |
| `Action_List_<n>_<source>.xlsx` | Per source: what to change, register or end, with current and required value, reason, and blank *completed on* / *reference* columns |
| `Corrected_<n>_<source>.xlsx` | Company files only: a copy with accepted corrections, all cells as text, verified cell by cell |
| `Destination_<format>.xlsx/.csv` | Only when the user chose a Bridge destination format that validates against a company file. HRFlow invents no upload format. |
| `Unresolved_Exceptions.xlsx` | Everything open, with follow-up labels and dates |
| `Decision_History.csv` | Every decision in order |
| `Reconciliation_Summary.pdf` | One-page overview (English or Arabic) |
| `Package_Manifest.json` | File checksums, input fingerprints, options, counts, verification results — no employee identifiers or names |

## Operations Inbox

One queue for the cases of every operation — payroll closing, attendance closing and reconciliation — read
from the same case table. Views (needs a decision, proposals awaiting acceptance, under review, deferred,
concluded, all), filter by operation, critical only, search (case, employee, issue, follow-up label,
operation), follow-up label and due date, safe batch actions, export of the listed cases as an action list,
and *Open in its operation* — corrections are made there, where the files are loaded.

## Rules that do not bend (additions)

* No file is treated as an official export because of its name or layout; the user describes and confirms it.
* No identity is merged on names, and no ambiguous group is merged without a recorded decision.
* No value is declared wrong by HRFlow.
* Pay columns with different meanings are not compared unless the user's own rule says so.
* An external platform is never "corrected": it gets an action list.
* Nothing undecided is applied; an interim package says it is interim.
* National / residence IDs are shown and stored shortened; names are not stored.

## Out of scope (not built)

Government Operations Desk, employee lifecycle (onboarding / offboarding) and the audit package builder —
phases 5 to 7 of the mandate — are **not started**. Also not built: any connection to a platform, adding
missing employees to a corrected copy, editing or removing recorded equivalences in the window, more than
the one predefined pay rule, reconciliation figures on the Dashboard.
