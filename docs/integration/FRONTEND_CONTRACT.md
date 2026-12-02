# HRFlow frontend/backend contract revision 1.4 (wire level 1.2) — technical response to Astra

Status 2026-12-02. Source: private repository `Mohammed-Alqadhaa/HRFlow-Desktop`, branch
`integration/webengine-host` (from `feature/ux-calm-ledger`, HRFlow 1.3.0.dev5, which stays the rollback).
Frontend checked: `HRFlow-Selvedge-Frontend-1.2.zip`, revision `selvedge-caca2bb28f2a9c01` (manifest
SHA-256 `caca2bb2…c098`), read in full; your 11 files are loaded unchanged and their checksums match before
and after every run.

Backend code: `src/hrflow/webhost/` — `contract.py` (schemas, validation, value encoding), `api.py` (host
API on the engine), `present.py` (engine results → your view model), `workflow.py` (inbox, review, compare,
closing), `channel.py` (QWebChannel object), `bootstrap.js` (injected adapter), `host.py` (Qt WebEngine
window), `__main__.py` (`python -m hrflow.webhost FRONTEND_DIR`, HRFlow's own file dialogs). Tests:
`tests/webhost/` (60, real engine and real operations, synthetic files; the adapter's own test runs in
Node against a fake QWebChannel). Live host check against the
reference browser: `qa/integration/webengine_check.py`, results in `WEBENGINE_HOST_CHECK.md`. Request/answer
examples produced by the real backend: `qa/integration/contract_examples.py` (in the handoff package as
`examples/*.json`).

HRFlow's existing `operations/bridge.py` (closing column mapping) is unrelated to this frontend bridge.

## 0. Revision 1.4 (since 1.3): data for the approved compositions, for every kind of job

Additive and backward compatible; `contract` stays `"1.2"`, `contractRevision` is now `"1.4"` (adapter and
every read answer). Everything below comes from stored figures, by the rules HRFlow's native Selvedge
dashboard already uses (`ui/dashboard.py`, `ui/looms.py`); nothing is estimated or invented. Found by the
design-fidelity investigation (`DESIGN_FIDELITY_REPORT.md`). Tests: `tests/webhost/test_contract14.py`.

**Dashboard flow for every kind of job (`data.flow`).** The living weave today needs `cleared` and
`unresolved`, which exist only for comparisons, so a payroll or attendance closing shows "No reconciliation
totals available". `data.flow` is present whenever the job has source files:

```
data.flow = {
  basis: "employees" | "cases",          // a comparison counts employees, a closing counts cases
  title,                                  // "Reconciliation flow" (the native title for every job)
  top:    {value: {kind:"int",raw,display}, label},   // comparison: cleared employees, "cleared"
                                                      // closing: decided cases, "decided"
  bottom: {value, label},                             // open employees / open cases, "open"
  stages: [4 labels],                     // Source registers, Employee ID, Field match (comparison) or
                                          // Checks (closing), Review: the weave's four dashed rules
  bands:  [{name, file, tone, rows, threads}],   // first three sources; threads 5..17 by rows (sqrt rule)
  openThreads: n,                         // one key thread per open employee (first 40 open cases)
  legend: [{label, tone}],                // the bands, then {Exceptions, "key"}
  endpointsNote,                          // "Endpoints count employees" / "Endpoints count cases"
  aria
}
```

`cleared` / `unresolved` stay as they were (comparisons only); do not reuse them for closings.

**The three value cells (`data.kpis`, and `metrics[]` in the view model).**

```
data.kpis = [
  {id:"ready",    label: "Cleared for closing" | "Decided cases", value, of, ofLabel: "of 240"},
  {id:"pending",  label: "Awaiting a decision", value},
  {id:"variance", label: "Open payroll variance" | "Open pay changes", value: money (raw null, display "—"
                  for a job without amounts, e.g. an attendance closing)}
]
metrics[] = [{label, value, detail?: "of 240", evidenceId}]   // the same three, ready to render
```

**Field names in the user's language (`priorities[]`, `blocking.cases[]`).** Each item adds
`fieldLabel` (a closing case's column given as the engine role it was mapped to, e.g. "الرقم الوظيفي" for an
"Employee ID" column; the column itself when it is one of several compared amounts; comparisons as before)
and `day` (the date an attendance case is about). `field` (the column as the file names it), `issue`,
`critical`, `difference` are unchanged.

**Period (`data.operation.periodLabel`)** on the dashboard: "October 2026" / "أكتوبر 2026" for the
editorial title and date line.

**Inbox count on every answer (`nav.inbox`)**: cases waiting for a decision across every job, for the rail's
Inbox badge.

**Inbox (`data.categories`, `results.rows[].group`)**: open cases per kind of check
`[{key: "payroll" | "attendance" | "leave" | "reconcile", label, open}]` (for "Payroll differences · 3
open" and the group headings); each row names its `group`.

**Review (`previousCursor`)**: the case before the current one in the same order (Previous; `nextCursor`
and `data.open` / `data.position` give Next and "1 / 5").

**Compare files (`data.sources[]`, `data.alignment`)**: each source adds `name` and `rows`;
`data.alignment = [{key, label, matching, columns: {<slot>: column | null}}]` lists every identifier, field
and amount at least one source maps (the Column alignment table; `matching` marks the matching keys).

**Monthly closing (`data.progress`, `data.blocking`)**: `progress = {complete, total}` (stages complete of
all stages: "2 of 5 checks complete"); `blocking = {total, critical, cases: [as priorities, critical first,
up to 10]}` (Cases blocking closing).

## 0a. Revision 1.3 (since 1.2): the six backend dependencies

Additive and backward compatible. The wire level your files check stays `contract: "1.2"` (adapter and every
read answer); the new marker `contractRevision: "1.3"` is on the adapter and on every read answer. Nothing
in 1.2 was removed or renamed. Real answers for every item: `examples/09_export.json` to
`examples/14_dashboard.json`; exact shapes: `schemas/`; tests: `tests/webhost/test_contract13.py`,
`tests/webhost/test_bootstrap.py`.

**A. Comparison sources (route `compare`).** All of these are revision-bound acts like any other.

| Need | Read (the question appears as a section) | Act |
|---|---|---|
| Sheet of a workbook with more than one data sheet | `selectFiles` id `file:<slot>` answers `{accepted: true, needs: "sheet"}` and starts no job. The next read has a section `{title: "<source>: sheet", note, fields: [{id: "intake.<slot>.sheet", value, required: true, options: [{id: sheet, label: sheet}]}]}` | `configureSource` id `sheet:<slot>`, fields `{"intake.<slot>.sheet": "<sheet>"}`: starts the import job. A registered workbook keeps the field, so its sheet can be chosen again. |
| Text encoding of a CSV that is not valid UTF-8 and is ambiguous | The import job ends `failed` (`engine_error`; the message names the file by name only). The next read has `intake.<slot>.encoding` (options = the importer's candidates, value = its suggestion) | `configureSource` id `encoding:<slot>`, fields `{"intake.<slot>.encoding": "<id>"}`: imports with that encoding. |
| Editable description and columns | Per loaded source a section `"<source>: description and columns"`: `src.<slot>.name` (text, required), `.system`, `.owner`, `.coverage`, `.date_format` (selects), `.as_of` (YYYY-MM-DD or empty), `.alt_key` (text), `.id.<type>`, `.field.<field>`, `.amount.<amount>` (select: `""` = not mapped, or a column of the loaded file) | `mapColumns` id `mapping:<slot>`, any subset of those fields (a field left out keeps its value). Saving withdraws the column confirmation: `confirm:<slot>` is needed again before matching. Errors: `invalid_field` naming the field (a column the file does not have, a date that is not a date, an empty name, a value outside the list). |

**B. Stored operations and the monthly closing.**

- `read` takes `operation` (a stored operation id) on `compare`, `closing` and `review`, not only on the
  dashboard. `compare` accepts comparisons, `closing` payroll or attendance closings, `review` any of them.
  An unknown id or the wrong kind is `invalid_field` with `field: "operation"`. The choice is kept for later
  reads of that screen until another is chosen or a new one is created.
- `data.operations: [{id, name, kind, period, updated}]` on `compare`, `closing` and `review` (newest first),
  for a picker. Your dashboard already has one (`data-dash-operation`); the other three need one (§8).
- **Create a closing:** section "New monthly operation" with `closing.kind` (`payroll` | `attendance`),
  `closing.period` (YYYY-MM), `closing.name` (optional); act `configureSource` id `create` answers
  `{accepted: true, operation: {id, name}}`. It is created in HRFlow's operations folder, as the native form
  does, and becomes the chosen closing.
- **File intake of a closing:** a "Files" table section (role, file name, rows, state) and per role the act
  `selectFiles` id `file:<role>` (host picker, then an import job). The sheet and encoding questions work
  as in A, with `intake.<role>.sheet` / `intake.<role>.encoding` and `sheet:<role>` / `encoding:<role>`.
- **Columns of a closing file:** per loaded role a section with `role.<role>.<roleId>`: a select, or for a
  role that takes several columns `multiple: true` with `value: [..]` (your multi-select). Act `mapColumns`
  id `mapping:<role>`. The payroll column check (`data.mappingReview`) asks for `mapColumns` id
  `confirm:current` when the engine needs a confirmation.
- **Run:** section "Check settings" with `opt.<option>` (the native options); act `runTool` id `process`
  starts a job that runs the closing's checks and records the run (the same calls as the native Process
  step). Then `checkClosing`, `saveDecision` (exceptions) and `closePeriod` work as in 1.2.
- `data` of `closing` adds `files: [{role, file, state, loaded, error}]`, `mappingReview: {fingerprint,
  needsConfirmation, blocked, confirmed} | null`, `run: {findings, at, current} | null`, `operations`.

**C. Closing cases in the employee review.** `read({route: "review", filters: {case: <id>}})` now opens
payroll and attendance cases (1.2 answered `not_permitted`), with the native case details' decisions:

```
sections: [critical note (an open critical case only),
           {title: the kind of case, note: the finding in words, table: [{fact, value}] (employee, day or
            field, original value, proposal, decision)},
           {title: "History", table} (when decisions exist),
           {title: "Your answer", note: who it is recorded as,
            fields: [decision.answer (select, nothing chosen in advance), decision.value (a new amount or a
                     time, when the answer asks for one), decision.row (the record to keep, for a duplicate),
                     decision.reason]}]
actions:  [{id: "save", operation: "saveDecision"}]
data.case: {id, code, state, version, critical, employee, day, column, original, proposed, rows,
            answers: [{id, label, caption, requiresReason, valueKind?: "value" | "time", choice?: "row"}]}
```

Answer ids are HRFlow's actions: `propose_correction`, `accept_for_output`, `reject_correction`,
`confirm_correct`, `request_review`, `defer`, `record_exception`, `reopen` (only those the case's state
allows; never `record_exception` for a critical case). After saving, the same case comes back with
`review.committed: true` and the answers its new state allows (for example `accept_for_output` after a
proposal). Errors name the field (`decision.reason`, `decision.value`, `decision.row`).

**D. Exports (tool desks).**

- While the desk's export view is current, `actions` contains `{id: "exportFile", operation: "exportFile",
  label, disabled}` (disabled while a job runs). Your `data-save-export` button keeps working.
- A new result, a column change or a new file drops the export view and its receipt (`export` and the
  `exportFile` action are absent until `prepareExport` again). A receipt never describes an older result.
- Cancel: a cancel that arrives before the file is in place ends the job `cancelled`, and the destination
  is untouched (written to a temporary file, then replaced in one step; a file that was already there stays
  as it was). A cancel that arrives after the file was written ends the job `completed` with
  `lateCancel: true` and the receipt; the backend never says "not written" for a file that exists.

**E. Jobs.**

- Every job carries `scope` (`"tools:<tool>"`, `"compare"`, `"closing"` or `"review"`), `route` and `tool`
  (`null` outside the tool desks), in act answers, `jobs` and events.
- The adapter keeps any number of waiters per job and remembers the last 200 finished jobs, so a job that a
  read started, an act answer that arrives after the job's terminal event, and a second caller waiting on
  the same job all settle. A job a newer request replaced ends `cancelled`.
- The host keeps the last 200 finished jobs; only one job per desk or screen runs at a time (`job_active`).

**F. Dashboard (from the native dashboard's own data; nothing synthesized).**

```
data.priorities:      up to 10 open cases, largest money difference first, then critical:
                      [{caseId, employee, name, field, issue, critical, difference, delta, percent}]
data.prioritiesTotal: all open cases behind that list
data.activity:        up to 12 events, newest first: [{at, kind: "file" | "run" | "decision", title, subject,
                      caseId?, action?, by?}]   (by = the label stored with that decision, or null)
data.operator:        {label}   the reviewer label from Settings, or null when none is set
```

**Host (no change to your files).** The installed app runs Chromium with its normal renderer sandbox; inherited
variables that would weaken it (sandbox off, remote debugging, extra Chromium flags) are dropped at start.
With your `frontend.sha256` beside the folder, only the 11 listed files are served, and only while their
bytes match the manifest. Engine messages reach the page with file names only, never paths.

## 0b. Changes in 1.2 (since the 1.1 response)

- **All seven routes answer.** Inbox, employee review, compare files and monthly closing are wired to HRFlow's
  operations store (§3 "inbox, review, compare, closing"); nothing is simulated. Operations they use:
  `saveDecision`, `configureSource` (id `create`), `selectFiles` (id `file:<slot>`), `mapColumns`
  (id `confirm:<slot>`), `runComparison`, `checkClosing`, `closePeriod`, `cancelJob`.
- **Review:** nothing is chosen in advance. The answer arrives as a `decision.answer` select with
  `decision.reason` (and `decision.value`); your radio previews only. After saving, the same case returns
  with `committed: true` (your seal); Next page moves on.
- **Settings:** the backend supplies the save action; `largeText` and the `slot` app.js adds are accepted.
- **Tool forms:** every option field can be sent back exactly as rendered (an empty amount keeps the default;
  working days are day names).
- **Jobs:** one job per desk and per screen; new job operations `loadSources`, `runComparison`,
  `checkClosing`, `closePeriod`; a busy screen answers `job_active` with the job's name.
- **Revisions** of the operational routes change with any stored change (cases, decisions, files, runs,
  packages), not when files are merely loaded for display.
- **Live host verified** in Qt WebEngine (§9 and `WEBENGINE_HOST_CHECK.md`); host fixes found that way: the
  private scheme now serves your files, the bridge ignores `deleteLater`, the host collects renderer garbage.
- **New frontend needs:** §8 items 1a-1d (review layouts, opening a case from the inbox, compare choices,
  choosing a comparison or closing).

## 1. Decisions on your provisional adapter

Approved as the envelope: `window.attachHRFlow({version: 1, read, act})`, promises, the 13-operation
allowlist, escaped display text, revisions, the CSP in `index.html`. Your files are loaded unchanged.

Corrections and additions (all already implemented on the backend):

| # | Topic | Contract |
|---|---|---|
| 1 | Adapter | The host also passes `contract: "1.2"`, `contractRevision: "1.3"` and `subscribe(fn) → unsubscribe` (job and revision events). |
| 2 | Long work | `act` for `selectFiles` (it loads the file), `runTool` and `exportFile` starts a job and resolves only when the job **completed**; it rejects with the engine's message when it **failed** or was **cancelled**. |
| 3 | Values | Every read also carries typed `data` with exact values (`{kind, raw, display, unit?}`, decimals as strings). Your view model uses the display strings; nothing is computed in the frontend. |
| 4 | Errors | A rejected promise is an `Error` with `code`, `message` (localized), optional `field`, `retryable`. |
| 5 | Evidence | Evidence entries are `{title, value, facts: [[label, value], …], suggestion?}` (pairs, as evidence.js reads them). Row and cell facts stay `[{label, value, evidenceId?}]`. |
| 6 | Files | The frontend never sees or sends a path. `selectFiles` opens the host's native picker. |

## 2. Transport and security

- Qt WebEngine page served from `hrflow://app/` (a private scheme): your files byte for byte, the
  page's own CSP enforced. Every other URL is blocked by a request interceptor (no network, no remote fonts,
  no `file://`). Navigation is locked to the app; pop-ups, plugins, local storage and WebGL are off; the
  profile is off-the-record.
- One QWebChannel object, `hrflow`, with `read(text)`, `act(text)` (JSON in, JSON out) and the `event`
  signal; QWebChannel also lists QObject's own `objectNameChanged`, `destroyed` and `deleteLater`, and the
  bridge ignores `deleteLater` (checked live). No evaluation, no generic call, no path or Python object
  crosses. Requests over 256 KB are refused before parsing; every field is validated (`contract.py`) before
  anything runs.
- `bootstrap.js` (with Qt's `qwebchannel.js`) is injected by the host into the main world, so `index.html`
  needs no extra script tag. Verified live: the adapter attaches under your CSP, which still blocks `eval`
  and inline handlers.
- The host also runs a renderer garbage collection every 5 s in its own script world (Qt WebEngine 6.12
  does not collect animation garbage on its own; see `WEBENGINE_HOST_CHECK.md` §4). Nothing in your files
  needs to change for it.

## 3. read

Request: `{version: 1, route, tool?, cursor?, filters?, operation?}` (`operation` = a job id for the
dashboard; `cursor` = the opaque `nextCursor`).

Common answer: `{version: 1, contract: "1.2", contractRevision: "1.3", revision, preferences, workspace?,
period?, sections, actions, evidence, nextCursor?, jobs, data}`. `operation` is accepted on `dashboard`,
`compare`, `closing` and `review` (§0 B).

### tools (directory) and tools/{tool} (desk)

```
inputs:   [{label, name|null, fields: [{id: "map.<role>", label, value, required, options: [{id, label}]}]}]
          one entry per input slot, in catalog order (your activeSlot index)
sections: [{title: "Options", fields: [{id: "opt.<option>", label, value, options?}]},
           {title: "Working", note: "Running the tool · 45% · Reading"}  // while a job runs (engine progress)
           {title: "Still needed", note: "..."}]                          // when an input is missing
results:  {title, columns: [{id, label}], rows: [{id: "row:N", <columnId>: display, facts?, visual?}],
           empty}                     // pages of 200; nextCursor when more
evidence: {"row:N": {title, value, facts: [[label, value]], suggestion?}}
actions:  selectFiles · mapColumns · runTool (disabled while inputs are missing or a job runs) ·
          cancelJob (only while a cancellable job runs) · prepareExport ·
          exportFile (1.3: in actions while the export view is current; §0 D)
export:   {title, fields: [export.format, export.language], summary: [{label, value}], preview: table,
           receipt?}                  // receipt only after the file exists
data:     {tool, slots, options, missing, mappingReview? (payroll), result: {summary, outputs, proof, findings}}
```

Visual per tool (built in `present.py` from the engine's record; each passes your `validDiagram`):

| Tool | visual |
|---|---|
| inspect | `variant` = selected column within the 3-column slice, `values` = the three column names |
| validate | `variant` 0 rule / 1 duplicate, `values[1]` = the evidence value |
| clean | `variant` 0, `values[1]` original, `values[2]` formatted (spaces shown as ·) |
| compare | `variant` 0, `values[1]` old, `values[2]` new |
| monthly | `variant` 0 changed / 1 new / 2 missing, `axis` |
| merge | `variant` 0 upper source / 2 lower source |
| attendance | `variant` 0 paired / 1 missing check-out, `values[1]`/`[2]` = in/out (hh:mm) |
| leave | `positions` [start, end, attendance] on a window two days either side, `pointLabel` (day), `axis` (month) |
| payroll | `direction` −1/0/1 from the engine's signed difference, `label` "−2,089.10 SAR" |
| contracts | `position` = days remaining / 90 (ended = 0), `ticks` 0/30/60/90, `axis` reference date |
| documents | `reference` 0.25, `position` (120 days → the end, 60 days back → the start), `referenceLabel` |
| department | `count` = the department's records, `label` "N records" |

Every visual carries `evidenceId` and `targets: [evidenceId]`. A record without the data a diagram needs
gets no `visual` (status findings, a leave record with no attendance inside it).

### dashboard

`cleared`, `unresolved` (integers only when the job has a matched employee count; omitted otherwise),
`metrics: [{label, value, evidenceId}]`, `flowTargets: [3 evidence ids]` (the three sources),
`workspace: {name, team}`, `period`, `evidence`, `data.operations` (to pick a job with `operation`),
and since 1.3 `data.priorities`, `data.prioritiesTotal`, `data.activity`, `data.operator` (§0 F).

### settings

`preferences: {locale, appearance, theme, largeText, textScale, motion, stars}` and
`actions: [{id: "save", operation: "savePreferences", label}]` (your panel renders its own controls; the
backend supplies the save action). `savePreferences` fields: `locale` en|ar, `appearance` dark|light, `theme`
one of the six finishes, `motion` full|reduced|off, `stars` soft|static|off, `largeText` "true"|"false"
(larger = HRFlow's 115 % step, or the user's existing larger step), `textScale` 100|115|130|150 (number or
text). The `slot` index app.js adds to every action is ignored here. Unknown keys or values are refused.
Saved to the user's existing `settings.json` (same file the installed app uses).

### inbox, review, compare, closing (`src/hrflow/webhost/workflow.py`)

The backend keeps the review position, the inbox filters and the chosen comparison and closing (chosen
with `read.operation` since 1.3, else the latest). All four read HRFlow's operations store (the same file the installed
app uses); every write goes through the same service calls and safeguards as the native screens. Their
`revision` changes with any case, decision, file, run or package (`<route>:<fingerprint>:<n>`).

**inbox** — every case of every job, as the native inbox lists them (critical first, then most recent).

```
filters:  [inbox.view (needs_action|proposed|under_review|resolved|all|deferred; labels carry counts),
           inbox.operation ("" = all, or a job id), inbox.search (text), inbox.critical ("false"|"true")]
          sent with your Apply button (read with filters); kept for paging and later reads; unknown keys refused
results:  {title, columns: employee, field, issue, difference, state, operation, updated, case,
           rows: [{id: case id, <column>: display, facts: [{label, value}]}], empty}   pages of 200, nextCursor
sections: [{title: "Open decisions · N", note: "N cases · M critical open"}]
actions:  []  (the inbox only reads)
data:     {filters, total, page, counts per view, cases}
```

**review** — one case at a time from the chosen comparison or closing (§0 C for closing cases), in the
native order (corrections waiting for
acceptance first, cases kept under review last). `read` without a cursor shows the current case (after a
decision it comes back with `committed: true`, so your seal appears); your Next page button (`nextCursor`)
moves to the next case; `read({route: "review", filters: {case: "<id>"}})` opens a given case.

```
review:   {id, name (employee name or number), committed (a decision is recorded), selected,
           sources: [two {id, label, file, value, evidenceId}] when the case compares two sources, else []}
evidence: {"source:<slot>": {title, value, facts: [[file], [row], [data as of]]}}
sections: [critical note (only for an open critical case),
           {title: headline, note: the finding, table?: values per source when there are three or more},
           {title: "Your answer", note: question + what each answer leads to,
            fields: [decision.answer (select; starts empty: nothing is chosen in advance),
                     decision.value (only when an answer asks for a typed value),
                     decision.reason]}]
actions:  [{id: "save", operation: "saveDecision", label: "Save decision", disabled}]
data.case: {id, code, state, version, critical, employee, values, answers: [{id, label, caption,
            requiresReason, valueKind?}]}
```

`saveDecision` fields: `decision.answer` (required), `decision.reason` (required for corrections,
deferrals, reopening and critical cases: the engine says which, the error names the field),
`decision.value`. Recorded with `ReconcileService.decide` and the case's current version; `sourceId` from your
radio is accepted and not used as the decision (it drives your preview; HRFlow never records a pre-selected
choice). Errors: `invalid_field` with `field` = `decision.answer` / `decision.reason` / `decision.value`;
`stale_revision` when the case changed meanwhile (nothing recorded).

**compare** — the latest comparison (reconciliation), or a new one.

```
inputs:   [{label: source name, name: file name or "No file yet", evidenceId: "source:<slot>"}]
          slots 1-3, then the next free slot once those have files
status:   one line: job progress / sources still needed / confirm the columns first / last match and whether
          files, columns or rules changed since
results:  matching results: employees identified, found in every source, missing from a source that should
          list them, in one source only, identity questions, repeated identifiers, without identifier, open cases
sections: per source the column check (problem to fix / to confirm / confirmed), and "New comparison" with
          compare.period (YYYY-MM) and compare.name
actions:  "file:<slot>" selectFiles (host picker; the file is hashed, imported and hashed again as a job),
          "confirm:<slot>" mapColumns (confirms the suggested columns; refused while the check is blocked),
          "match" runComparison (job; the service refuses it until every source is confirmed),
          "cancel" cancelJob while a job runs, "create" configureSource (period, name; created in HRFlow's
          default operations folder, with the usual wage rule, as the native form does);
          1.3: "sheet:<slot>" / "encoding:<slot>" configureSource, "mapping:<slot>" mapColumns (§0 A)
data:     {operation, operations, sources: [{role, file, loaded, confirmed, blocked, error}],
           run: {findings, current, stats} | null}
```

Opening a comparison loads its registered files (a `loadSources` job; a changed or missing file is reported,
never substituted).

**closing** — the latest monthly closing (payroll or attendance).

```
status:   one line (not checked yet / N matters to settle / ready / package written and verified)
stages:   Files, Checks, Review, Output, Finish — state complete | current | pending, detail = the first
          blocking check in words, evidenceId → the checks in that stage
results:  the closing checklist {check, result, detail} (blocking first), from closing.evaluate
metrics:  open cases, critical open, corrections waiting, closing state, latest package
closed:   true once the package is prepared, verified and still current
sections: "Record outstanding issues" with closing.exception_reason, only while open non-critical cases
          need a recorded reason
actions:  "check" checkClosing (job: loads the files, evaluates every gate), "exceptions" saveDecision
          (records the reason on the open non-critical cases; the service refuses critical ones),
          "close" closePeriod (with a confirm text; refused unless every gate passes; writes, verifies and
          records the package in the job's folder; input files are never changed), "cancel" cancelJob;
          1.3: "create", "file:<role>", "sheet:<role>", "encoding:<role>", "mapping:<role>",
          "confirm:current", "process" (§0 B)
```

## 4. act

Request: `{version: 1, route, tool?, revision, id, operation, fields}`. `fields` may carry every field on
screen, as your `fieldValues()` sends them (up to 512 per action since 1.3; 1.2 refused more than 64, which
blocked the comparison screen's actions once its editable source fields appeared). The fields your app.js
sends are accepted as they are: `slot` (index), `map.<role>`, `opt.<option>` (parsed by the option's type: bool
"true"/"false", int with its range, ISO date, decimal, list), `export.format`, `export.language`,
`recordId`, `sourceId`. Every option field can be sent back exactly as the backend rendered it: an empty
amount keeps the tool's default (as in the native form), and working days are shown and read as day names
("Sunday, Monday, …", English or Arabic, either comma). A stale `revision` is refused (`stale_revision`,
retryable: read and retry).

Answers: `{accepted: true, revision?, job?, files?, export?, evidence?, operation?, needs?}` or
`{accepted: false, cancelled: true}` (the user closed the picker or save dialog: nothing written).
`needs: "sheet"` means a question is waiting on the page (§0 A); `operation: {id, name}` answers `create`.

## 5. Jobs and events

States: `queued → running → completed | failed | cancelled`. Event: `{type: "job", job: {id, operation,
state, cancellable, scope, route, tool, progress?: {fraction, stage}, error?, lateCancel?}}` (`scope`,
`route`, `tool`, `lateCancel` since 1.3). `progress` appears only when the engine reports
it (never estimated). One job per desk, and one per operational screen (compare, closing, review), at a
time (`job_active`). `cancelJob` without a job id cancels the running job of the desk or screen it is sent
from; the engine stops at its next progress point. Job operations: the desk ones plus `loadSources`,
`selectFiles`, `runComparison`, `checkClosing`, `closePeriod`, and `runTool` (closing `process`). An
export cancelled after its file was written ends `completed` with `lateCancel: true`. On window close every job is cancelled and no
late callback touches a closed store. `closePeriod` is not cancellable (one recorded step). Revision events:
`{type: "revision", route, tool?, revision}`. The full specification is `LIFECYCLE.md`.

## 6. Error codes

`bad_request, unsupported_version, unknown_route, unknown_tool, unknown_operation, not_permitted,
invalid_field, missing_input, unknown_file, stale_revision, job_active, unknown_job, not_cancellable,
not_implemented, engine_error, io_error, cancelled`. Messages are localized (English/Arabic) by the backend.

## 7. Example (real answer, synthetic files)

```
read {version:1, route:"tools", tool:"payroll"} →
 results.rows[0] = {"id":"row:0","employee_id":"000022","column":"Basic Salary","previous":"10,445.50",
   "current":"8,356.40","difference":"−2,089.10","change_pct":"−20%","flagged":"Yes",
   "facts":[{"label":"Previous · SAR","value":"10,445.50"},{"label":"Current · SAR","value":"8,356.40"}],
   "visual":{"label":"−2,089.10 SAR","axis":"Basic Salary","direction":-1,"values":["","10445.5","8356.40"],
             "evidenceId":"row:0","targets":["row:0"]}}
 evidence["row:0"] = {"title":"Amount comparison","value":"−2,089.10 SAR","facts":[["Employee","000022"],
   ["payroll_september.xlsx","10,445.50 SAR"],["payroll_october.csv","8,356.40 SAR"],["Basic Salary change","−20%"]]}
act {operation:"runTool", fields:{"opt.change_threshold_pct":"10","slot":0}} → {accepted:true, job:{state:"running"}}
 … event {type:"job", job:{state:"completed"}} → the promise resolves; the client reads again.
```

## 8. What the frontend needs (for Astra; the backend side is done)

> **2026-12-02, design fidelity:** the owner rejected the installed dev6 visuals against Studio v8.
> `DESIGN_FIDELITY_REPORT.md` compares every screen and desk side by side, assigns each difference to the
> frontend, the backend or a design decision, and lists the corrections in order (§6). Its backend items are
> provided in revision 1.4 (§0 above). The list below remains valid.

Checked against revision `selvedge-caca2bb28f2a9c01`. Already handled by your files and verified live:
opening a case from the inbox (`data-open-case`), closing cases from the closing screen
(`data-closing-cases`), the dashboard operation picker, multi-select fields, the cancel button during a job,
the payroll column check consent, the `exportFile` save button, re-reading on job and revision events.

Needed to use what 1.3 adds (each works today only through your generic section and action rendering):

1. **Operation picker on compare, closing and review.** `data.operations: [{id, name, kind, period,
   updated}]` is on all three; read with `operation: <id>` (your `load(cursor, filters, operation)` already
   sends it). Today only the dashboard has a picker, so the other screens follow the backend's choice (the
   last chosen or created, else the latest).
2. **Closing creation and file intake.** The "New monthly operation" section, the files table, the per-role
   column fields and the `create`, `file:<role>`, `mapping:<role>`, `confirm:current` and `process` actions
   arrive as generic sections and buttons. A designed set-up stage is your decision; nothing needs to change
   for it to work.
3. **Sheet and encoding questions.** `selectFiles` can answer `{accepted: true, needs: "sheet"}` with no job:
   read again and the question is a section with one select (`intake.<slot>.sheet`) and its action. An
   ambiguous CSV encoding ends the import job `failed` with a message, then the same kind of question
   (`intake.<slot>.encoding`) appears. Both render today; a dedicated design is optional.
4. **Editable source mapping on compare.** `src.<slot>.*` fields and the `mapping:<slot>` action render as a
   long generic section (about 20 fields per source). A compact layout is welcome.
5. **Closing-case answers.** `syncAnswer` shows `decision.value` for `valueKind`; please also show and
   require `decision.row` when the chosen answer has `choice: "row"` (a duplicate record: which row to keep),
   and hide it otherwise. The backend ignores `decision.row` for every other answer, so nothing breaks
   meanwhile.
6. **Dashboard activity and operator.** `data.activity` (what happened, newest first, with `by` when a label
   was stored with a decision) and `data.operator.label` (from Settings, or `null`) are not drawn yet.
   `data.prioritiesTotal` says how many open cases stand behind the first ten priorities. Do not show a name
   when `by` or `label` is `null`: HRFlow has no user accounts and invents none.
7. **Late export cancel.** When an `exportFile` job ends `completed` with `lateCancel: true`, the file was
   already written; a short notice ("The file was already saved") would make that clear. The receipt is in
   the next read either way.
8. **Job events by scope (optional, efficiency).** `workEvents` re-reads the current screen for every job
   event; filtering on `job.route` / `job.tool` (new in 1.3) avoids reads for jobs of other screens.
9. **`contractRevision`.** Your adapter check (`contract === '1.2'`) stays correct. If a screen depends on
   a 1.3 field, check `contractRevision === '1.3'` (or the field's presence) rather than changing the
   `contract` check.
10. **Typed values survive a re-render.** A desk re-renders from the backend after any action (for
    example Apply columns), so option values typed but not yet sent are replaced by the stored ones; a user
    who types a reference date and then applies the columns runs with the old date. Found in the packaged
    app. Keeping unsent field values across a repaint of the same screen (or sending them with every action
    of that screen) would avoid it.
11. **Optional, performance.** In Qt WebEngine 6.12 the star particles (a new element animated with
    `element.animate()` for every star) produce the most renderer garbage; the host's collector keeps it in
    check, but reusing a fixed set of star elements with CSS animations would remove the load. Your choice:
    nothing breaks without it.

## 9. Limitations found

- **The packaged app is qualified** (`QUALIFICATION.md`): renderer sandbox on, every tool and the
  comparison, review, closing and package workflows end to end through your page with exports identical to
  independent engine runs, the packaged app against Edge within 0.16 % of pixels, performance, soak and
  accessibility, with its remaining limitations.
- **Browser-to-host rendering parity** (2026-12-01, Qt WebEngine 6.12, revision `caca2bb2`): your unchanged
  files on the real backend match headless Edge element for element on the nine checked screens (dashboard,
  inbox, review, compare, closing, three tool desks, settings; English, 1500×920, scale 1.0): identical
  structure, 0 px layout difference, at most 0.16 % of pixels differing (anti-aliasing). This is browser-to-
  host parity only; it says nothing about how closely the frontend matches the Studio v8 design, which is
  between you and the design owner. Details: `WEBENGINE_HOST_CHECK.md`.
- Qt WebEngine 6.12 memory: without the host's periodic collection the renderer grows tens of MB per minute
  with motion on (Edge does not); with it, a small residual remains over 3-5 minute soaks.
- Idle CPU with motion off is higher than the native build (about 7.5 % of one core against 1-3 %).
- Arabic digits: the backend's display strings use Western digits (HRFlow's existing convention, matching
  the source sheets); your `N()` uses `ar-SA-u-nu-latn`, which matches.
- A failed CSV encoding import reports `engine_error` with the importer's message; the question itself is
  the next read's section (there is no separate error code for "question waiting").
- The activity list shows the same three kinds of event as HRFlow's own dashboard: files taken in, runs and
  decisions. Closing checks and package preparation are not part of that list (they show on the closing screen).
