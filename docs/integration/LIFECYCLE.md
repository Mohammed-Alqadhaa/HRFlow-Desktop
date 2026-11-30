# Task lifecycle and cancellation — contract 1.2

What happens between an `act` that starts work and the moment its result is visible, and how work is
cancelled. Implemented in `src/hrflow/webhost/api.py` (`_start_scoped`, `_cancel`, `shutdown`),
`src/hrflow/webhost/workflow.py` and `src/hrflow/webhost/bootstrap.js`; checked by `tests/webhost/`.

## 1. Which actions are jobs

| Screen | Jobs (answered with `job`, finished later) | Answered at once |
|---|---|---|
| Tool desks | `selectFiles` (with a slot index: choose and load), `configureSource` (structured form), `runTool`, `exportFile` | `mapColumns`, `prepareExport` |
| Compare files | `selectFiles` (id `file:<slot>`), `runComparison`, and `loadSources`, which the host starts itself when a comparison is opened and its files are not loaded yet | `configureSource` (id `create`), `mapColumns` (id `confirm:<slot>`) |
| Monthly closing | `checkClosing`, `closePeriod` | `saveDecision` (id `exceptions`) |
| Employee review | `loadSources`, started only when an answer must be checked against a source file (a new employee number must not already exist); the save is refused as retryable until the files are loaded | `saveDecision` |
| Settings | — | `savePreferences` |

Reads never wait for a job; the one read that starts a job is opening a comparison (`loadSources`).

## 2. States and events

`queued → running → completed | failed | cancelled`

The `act` answer carries the job as it starts:
`{accepted: true, job: {id: "job-7", operation: "runTool", state: "running", cancellable: true}}`.

Job event (through `subscribe`):

```
{type: "job", job: {id, operation, state, cancellable,
                    progress?: {fraction: 0..1, stage: "<the engine's own words, localized>"},
                    error?: {code: "engine_error" | "io_error", message}}}
```

- `progress` appears only when the engine reports it; it is never estimated.
- `error.code` is `engine_error` when HRFlow has a user-facing message for the problem (for example
  "Check and confirm the columns of: HR master file, Payroll, Social insurance."), and `io_error` with a
  general message otherwise; the technical detail then goes only to HRFlow's local log, never to the page.
- Revision event after a stored change: `{type: "revision", route, tool?, revision}`. Loading files for
  display (`loadSources`) changes nothing stored and does not change a revision.

## 3. What the adapter does (`bootstrap.js`)

- `act(request)` resolves with the `act` answer once the job **completed**; it rejects with an `Error`
  carrying `code` and `message` when the job **failed** (the engine's code and message) or was **cancelled**
  (`code: "cancelled"`). An `act` that starts no job resolves with its answer at once.
- A job that ends before its waiter is registered is still delivered (the adapter keeps finished jobs until
  their waiter arrives).
- `subscribe(fn)` returns `unsubscribe`; an error in one listener does not stop the others.

## 4. One job at a time per scope

Scopes: each tool desk (`tools:<tool>`), `compare`, `closing`, `review`. Different scopes run at the same
time. A second job in a busy scope is refused with `job_active` (retryable); on the operational screens the
message names the running job ("HRFlow is still working on this screen (Loading the files). Wait for it to
finish or cancel it.").

## 5. Cancellation

- Request: `act` with `operation: "cancelJob"` and `fields: {}` cancels the running job of the desk or screen
  the request is for (its `route` and `tool`); `fields: {job: "<id>"}` names a job.
- Refusals: `unknown_job`; `not_cancellable` when the job has already finished or cannot be cancelled.
- Effect: the job's cancel flag is set and the engine stops at its next progress point; the job then reports
  `cancelled`. A job that finishes after the cancel also reports `cancelled` and its result is discarded:
  no run, case, loaded file or receipt is recorded.
- Exception: an export that had already written its file when the cancel took effect leaves that file on
  disk; no receipt is shown for it.
- Not cancellable: `closePeriod`. Writing, verifying and recording the closing package is one step; it is
  answered with `cancellable: false`, no cancel action is offered, and `cancelJob` is refused.
- The screens offer a `cancelJob` action only while a cancellable job runs there.
- Creating a new comparison while the previous comparison's files are still loading stops that loading: the
  job no longer blocks the screen, reports `cancelled`, and its result is dropped. A job the user started is
  never stopped this way; the new comparison is refused (`job_active`) until it ends.

## 6. Closing the window

`shutdown()` cancels every running job. From then on no late result touches the store or the page, and
new actions are refused (`not_permitted`).

## 7. Stale requests

Every `act` carries the `revision` of the page it was built from and is refused with `stale_revision`
(retryable: read again, then retry) when that route's revision has changed:

| Route | Revision |
|---|---|
| Tool desk | `tools:<tool>:<n>` (each file, mapping, run or export view change) |
| Inbox, review, compare, closing | `<route>:<fingerprint of cases, decisions, files, runs and packages>:<n>` |
| Dashboard | `dashboard:<last job update>` |
| Settings | `settings:0` |

A review decision is also recorded against the case's own version; a case changed in the meantime is refused
(`stale_revision`) and nothing is recorded.
