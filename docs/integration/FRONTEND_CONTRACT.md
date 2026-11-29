# HRFlow frontend/backend contract v1.1 — technical response to Astra

Status 2026-11-29. Source: private repository `Mohammed-Alqadhaa/HRFlow-Desktop`, branch
`integration/webengine-host` (from `feature/ux-calm-ledger`, HRFlow 1.3.0.dev5, which stays the rollback).
Frontend reviewed: `HRFlow-Selvedge-Frontend-Components.zip` (supersedes the checkpoint), read in full.

Backend code: `src/hrflow/webhost/` — `contract.py` (schemas, validation, value encoding), `api.py` (host
API on the engine), `present.py` (engine results → your view model), `channel.py` (QWebChannel object),
`bootstrap.js` (injected adapter), `host.py` (Qt WebEngine window), `__main__.py` (`python -m hrflow.webhost
FRONTEND_DIR`, HRFlow's own file dialogs). Tests: `tests/webhost/` (32, real engine, synthetic files).
Reference harness: `qa/integration/reference_harness.py`; live host check against the reference browser:
`qa/integration/webengine_check.py`, results in `WEBENGINE_HOST_CHECK.md`.

HRFlow's existing `operations/bridge.py` (closing column mapping) is unrelated to this frontend bridge.

## 1. Decisions on your provisional adapter

Approved as the envelope: `window.attachHRFlow({version: 1, read, act})`, promises, the 13-operation
allowlist, escaped display text, revisions, the CSP in `index.html`. Your files are loaded unchanged.

Corrections and additions (all already implemented on the backend):

| # | Topic | Contract |
|---|---|---|
| 1 | Adapter | The host also passes `contract: "1.1"` and `subscribe(fn) → unsubscribe` (job and revision events). |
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

Common answer: `{version: 1, contract: "1.1", revision, preferences, workspace?, period?, sections, actions,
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
it (never estimated). One job per desk at a time (`job_active`). `cancelJob` cancels the desk's running job;
the engine stops at its next progress point. On window close every job is cancelled and no late callback
touches a closed store. Revision events: `{type: "revision", route, tool, revision}`.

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

## 8. Not wired yet (backend), and what the frontend needs

Backend, next step (engine functions identified, contract shaped like the desk): Inbox (`store.inbox`
pages, filters), Employee review (`ReconService.decide` with case versions), Compare files (sources,
`register_source`, `confirm`, `match`), Monthly closing (`OpsService` checks, stages, `closePeriod` with the
existing safeguards). Today these routes answer `not_implemented`; nothing is simulated.

Frontend requirements (please implement; the backend side is ready or noted):

1. **Review answers.** HRFlow's decision is not only "which source": the backend sends `review.answers:
   [{id, label, caption, requiresReason, valueKind?}]` (correct the other source, both are right, keep open;
   three-source cases change one source to a typed value) and may require a **reason** field. The decision
   box needs to render these answers and a reason input; the seal stays receipt-dependent as you specified.
2. **Multi-value column roles** (e.g. date columns to standardise) need a multi-select field (`multiple:
   true`, `value: [..]`). Until then those roles keep the engine's suggested columns.
3. **Cancel during a job.** app.js blocks every click while an `act` is pending; a running tool can only
   be cancelled if the cancel action stays clickable (or the client uses `subscribe` for progress).
4. **Action emphasis.** All actions render as filled buttons; the backend can send `emphasis: "primary"`
   on the one main action if the design wants a single filled button.
5. **Payroll column check.** `data.mappingReview` (fingerprint, needsConfirmation, issues) must be shown and
   confirmed (`confirmMapping` = fingerprint) before payroll runs when `needsConfirmation` is true; the
   engine refuses otherwise. (The synthetic files in the live check needed no confirmation.)
6. **Optional, performance.** In Qt WebEngine 6.12 the star particles (a new element animated with
   `element.animate()` for every star) produce the most renderer garbage; the host's collector keeps it in
   check, but reusing a fixed set of star elements with CSS animations would remove the load (a trivial CSS
   animation page measured flat). Your choice: nothing breaks without it.

## 9. Limitations found

- **Live host verified** (2026-11-29, Qt WebEngine 6.12 in a separate test environment): your unchanged
  files on the real backend match the reference browser element for element (0 px layout difference on
  every checked screen, English and Arabic, 100/125/150 %), at 60 fps. Details and figures:
  `WEBENGINE_HOST_CHECK.md`.
- Qt WebEngine 6.12 memory: without the host's periodic collection the renderer grows tens of MB per minute
  with motion on (Edge does not); with it, a small residual remains over 3-5 minute soaks. A longer soak and
  other PCs are still to be checked.
- Idle CPU with motion off is higher than the native build (about 7.5 % of one core against 1-3 %).
- Arabic digits: the backend's display strings use Western digits (HRFlow's existing convention, matching
  the source sheets); your `N()` formats with Arabic-Indic digits in Arabic. One convention should be chosen.
- Packaging: Qt WebEngine adds about 226 MB installed, about 68 MB to the installer (66 MB → about 134 MB).
  No packaged build has been made yet.
