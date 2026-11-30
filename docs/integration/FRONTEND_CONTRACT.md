# HRFlow frontend/backend contract v1.2 — technical response to Astra

Status 2026-11-30. Source: private repository `Mohammed-Alqadhaa/HRFlow-Desktop`, branch
`integration/webengine-host` (from `feature/ux-calm-ledger`, HRFlow 1.3.0.dev5, which stays the rollback).
Frontend reviewed: `HRFlow-Selvedge-Frontend-Components.zip` (supersedes the checkpoint), read in full; your
files are loaded unchanged.

Backend code: `src/hrflow/webhost/` — `contract.py` (schemas, validation, value encoding), `api.py` (host
API on the engine), `present.py` (engine results → your view model), `workflow.py` (inbox, review, compare,
closing), `channel.py` (QWebChannel object), `bootstrap.js` (injected adapter), `host.py` (Qt WebEngine
window), `__main__.py` (`python -m hrflow.webhost FRONTEND_DIR`, HRFlow's own file dialogs). Tests:
`tests/webhost/` (42, real engine and real operations, synthetic files). Live host check against the
reference browser: `qa/integration/webengine_check.py`, results in `WEBENGINE_HOST_CHECK.md`. Request/answer
examples produced by the real backend: `qa/integration/contract_examples.py` (in the handoff package as
`examples/*.json`).

HRFlow's existing `operations/bridge.py` (closing column mapping) is unrelated to this frontend bridge.

## 0. Changes in 1.2 (since the 1.1 response)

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
| 1 | Adapter | The host also passes `contract: "1.2"` and `subscribe(fn) → unsubscribe` (job and revision events). |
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

Common answer: `{version: 1, contract: "1.2", revision, preferences, workspace?, period?, sections, actions,
evidence, nextCursor?, jobs, data}`.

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
          cancelJob (only while a cancellable job runs) · prepareExport · exportFile (after prepareExport)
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
`workspace: {name, team}`, `period`, `evidence`, `data.operations` (to pick a job with `operation`).

### settings

`preferences: {locale, appearance, theme, largeText, textScale, motion, stars}` and
`actions: [{id: "save", operation: "savePreferences", label}]` (your panel renders its own controls; the
backend supplies the save action). `savePreferences` fields: `locale` en|ar, `appearance` dark|light, `theme`
one of the six finishes, `motion` full|reduced|off, `stars` soft|static|off, `largeText` "true"|"false"
(larger = HRFlow's 115 % step, or the user's existing larger step), `textScale` 100|115|130|150 (number or
text). The `slot` index app.js adds to every action is ignored here. Unknown keys or values are refused.
Saved to the user's existing `settings.json` (same file the installed app uses).

### inbox, review, compare, closing (`src/hrflow/webhost/workflow.py`)

Your adapter has no case or operation picker, so the backend keeps the review position, the inbox filters
and the open comparison and closing. All four read HRFlow's operations store (the same file the installed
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

**review** — one case at a time from the latest comparison, in the native order (corrections waiting for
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
          default operations folder, with the usual wage rule, as the native form does)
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
          records the package in the job's folder; input files are never changed), "cancel" cancelJob
```

## 4. act

Request: `{version: 1, route, tool?, revision, id, operation, fields}`. The fields your app.js sends are
accepted as they are: `slot` (index), `map.<role>`, `opt.<option>` (parsed by the option's type: bool
"true"/"false", int with its range, ISO date, decimal, list), `export.format`, `export.language`,
`recordId`, `sourceId`. Every option field can be sent back exactly as the backend rendered it: an empty
amount keeps the tool's default (as in the native form), and working days are shown and read as day names
("Sunday, Monday, …", English or Arabic, either comma). A stale `revision` is refused (`stale_revision`,
retryable: read and retry).

Answers: `{accepted: true, revision?, job?, files?, export?, evidence?}` or `{accepted: false, cancelled: true}`
(the user closed the picker or save dialog: nothing written).

## 5. Jobs and events

States: `queued → running → completed | failed | cancelled`. Event: `{type: "job", job: {id, operation,
state, cancellable, progress?: {fraction, stage}, error?}}`. `progress` appears only when the engine reports
it (never estimated). One job per desk, and one per operational screen (compare, closing, review), at a
time (`job_active`). `cancelJob` without a job id cancels the running job of the desk or screen it is sent
from; the engine stops at its next progress point. Job operations: the desk ones plus `loadSources`,
`selectFiles`, `runComparison`, `checkClosing`, `closePeriod`. On window close every job is cancelled and no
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

## 8. What the frontend needs

Every route is wired (dashboard, inbox, review, compare, closing, tools, settings); nothing is simulated.
What your current files cannot express yet (please implement; the backend side is ready or noted):

1. **Review answers.** HRFlow's decision is not only "which source": correct the other source, both are
   right, keep under review; three-source cases change one source to a typed value; missing-person,
   identity and duplicate cases have their own answers. Today they arrive as the `decision.answer` select
   plus `decision.reason` (and `decision.value`) in a section, which your files already render; a design for
   them inside the decision box is welcome (`data.case.answers` has label, caption, requiresReason and
   valueKind). The radio only previews; the seal stays receipt-dependent as you specified.
1a. **Review layout for cases that are not two-source comparisons.** Your review screen draws only when
   `review.sources` has two entries; for the other cases (three sources, missing from a source, identity,
   duplicate records) only the sections show. A layout for them is needed.
1b. **Open a case from the inbox.** `read` carries no case id; the backend accepts
   `read({route: "review", filters: {case: recordId}})`. The inbox needs a control that navigates to the
   review with that filter (today the review follows its own queue).
1c. **Compare files.** Choosing the sheet of a workbook with several data sheets, answering a file-encoding
   question and editing the column mapping need fields (the host takes the first data sheet, reports the
   encoding question as an error, and offers only confirming the suggested columns; the native screen does
   the rest). Opening a comparison loads its files as a `loadSources` job: the status line says "Loading"
   until the page reads again, so re-read when that job's `completed` event arrives (`subscribe`).
1d. **Which comparison / which closing.** Without a picker the backend shows the latest comparison and the
   latest monthly closing. Creating a monthly closing and importing its files stays in the native screen.
2. **Multi-value column roles** (e.g. date columns to standardise) need a multi-select field (`multiple:
   true`, `value: [..]`). Until then those roles keep the engine's suggested columns.
3. **Cancel during a job.** app.js blocks every click while an `act` is pending; a running tool can only
   be cancelled if the cancel action stays clickable (or the client uses `subscribe` for progress).
4. **Action emphasis (optional).** Every action renders the same way today. If the design wants one action
   marked as the main one, the backend could send a marker such as `emphasis: "primary"`; nothing is sent
   today.
5. **Payroll column check.** `data.mappingReview` (fingerprint, needsConfirmation, issues) must be shown and
   confirmed (`confirmMapping` = fingerprint) before payroll runs when `needsConfirmation` is true; the
   engine refuses otherwise. (The synthetic files in the live check needed no confirmation.)
6. **Optional, performance.** In Qt WebEngine 6.12 the star particles (a new element animated with
   `element.animate()` for every star) produce the most renderer garbage; the host's collector keeps it in
   check, but reusing a fixed set of star elements with CSS animations would remove the load (a trivial CSS
   animation page measured flat). Your choice: nothing breaks without it.

## 9. Limitations found

- **Live host verified** (2026-11-29, Qt WebEngine 6.12 in a separate test environment): your unchanged
  files on the real backend match the reference browser element for element on all nine checked screens
  (dashboard, inbox, review, compare, closing, three tool desks, settings; 0 px layout difference, English;
  Arabic for eight of them; 100/125/150 % for two), at 60 fps. An inbox filter and a review decision with the
  seal worked through your own controls. Details and figures: `WEBENGINE_HOST_CHECK.md`.
- Qt WebEngine 6.12 memory: without the host's periodic collection the renderer grows tens of MB per minute
  with motion on (Edge does not); with it, a small residual remains over 3-5 minute soaks. A longer soak and
  other PCs are still to be checked.
- Idle CPU with motion off is higher than the native build (about 7.5 % of one core against 1-3 %).
- Arabic digits: the backend's display strings use Western digits (HRFlow's existing convention, matching
  the source sheets); your `N()` formats with Arabic-Indic digits in Arabic. One convention should be chosen.
- Packaging: Qt WebEngine adds about 226 MB installed, about 68 MB to the installer (66 MB → about 134 MB).
  No packaged build has been made yet.
