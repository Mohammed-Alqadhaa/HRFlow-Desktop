# Task lifecycle and cancellation — contract revision 1.3 (wire level 1.2)

What happens between an `act` that starts work and the moment its result is visible, and how work is
cancelled. Implemented in `src/hrflow/webhost/api.py` (`_start_scoped`, `_cancel`, `shutdown`),
`src/hrflow/webhost/workflow.py`, `intake.py`, `closing_setup.py` and `src/hrflow/webhost/bootstrap.js`;
checked by `tests/webhost/` (the adapter by `tests/webhost/bootstrap_test.cjs` under Node). Changes since 1.2
are marked **1.3**.

## 1. Which actions are jobs

| Screen | Jobs (answered with `job`, finished later) | Answered at once |
|---|---|---|
| Tool desks | `selectFiles` (with a slot index: choose and load), `configureSource` (structured form), `runTool`, `exportFile` | `mapColumns`, `prepareExport` |
| Compare files | `selectFiles` (id `file:<slot>`; **1.3** answered at once with `needs: "sheet"` when the workbook has several data sheets), **1.3** `configureSource` ids `sheet:<slot>` / `encoding:<slot>` (the import with the answer), `runComparison`, and `loadSources`, which the host starts itself when a comparison is opened and its files are not loaded yet | `configureSource` (id `create`), `mapColumns` (ids `confirm:<slot>`, **1.3** `mapping:<slot>`) |
| Monthly closing | **1.3** `selectFiles` (id `file:<role>`), `configureSource` ids `sheet:<role>` / `encoding:<role>`, `runTool` (id `process`), `loadSources` when a closing with registered files is opened; `checkClosing`, `closePeriod` | **1.3** `configureSource` (id `create`), `mapColumns` (ids `mapping:<role>`, `confirm:current`); `saveDecision` (id `exceptions`) |
| Employee review | `loadSources`, started when a closing case is opened (**1.3**: its facts read the file) or when an answer must be checked against a source file (a new employee number must not already exist); that save is refused as retryable until the files are loaded | `saveDecision` |
| Settings | — | `savePreferences` |

Reads never wait for a job. Three reads can start one (`loadSources`): opening a comparison, opening a monthly
closing, and **1.3** opening a closing case in the review, each only when the files are not loaded yet.

## 2. States and events

`queued → running → completed | failed | cancelled`

The `act` answer carries the job as it starts:
`{accepted: true, job: {id: "job-7", operation: "runTool", state: "running", cancellable: true,
scope: "tools:payroll", route: "tools", tool: "payroll"}}`.

Job event (through `subscribe`):

```
{type: "job", job: {id, operation, state, cancellable,
                    scope, route, tool,                                  (1.3)
                    progress?: {fraction: 0..1, stage: "<the engine's own words, localized>"},
                    error?: {code: "engine_error" | "io_error", message},
                    lateCancel?: true}}                                  (1.3, see §5)
```

- **1.3** `scope` is `"tools:<tool>"`, `"compare"`, `"closing"` or `"review"`; `route` and `tool` are the
  screen it belongs to (`tool` is `null` outside the tool desks). They are present in `act` answers, in
  `jobs` on every read, and in events, so a page can ignore jobs of other screens.
- `progress` appears only when the engine reports it; it is never estimated.
- `error.code` is `engine_error` when HRFlow has a user-facing message for the problem (for example
  "Check and confirm the columns of: HR master file, Payroll, Social insurance."), and `io_error` with a
  general message otherwise; the technical detail then goes only to HRFlow's local log, never to the page.
  **1.3** A message that names a file names it by file name only, never by path.
- Revision event after a stored change: `{type: "revision", route, tool?, revision}`. Loading files for
  display (`loadSources`) changes nothing stored and does not change a revision.

## 3. What the adapter does (`bootstrap.js`)

- `act(request)` resolves once the job **completed**, with the `act` answer whose `job` is the finished job;
  it rejects with an `Error` carrying `code`, `message` and `job` when the job **failed** (the engine's code
  and message) or was **cancelled** (`code: "cancelled"`). An `act` that starts no job resolves with its
  answer at once.
- **1.3** Any number of callers can wait on the same job (the original action and a cancel request, or two
  views); all settle on its terminal event.
- **1.3** The adapter remembers the last 200 finished jobs, so a job that ended before its waiter arrived
  (a job a read started, an `act` answer that arrives after the terminal event, a late reply) settles at
  once. An `act` answer that already carries a terminal job settles at once too. Memory stays bounded.
- `subscribe(fn)` returns `unsubscribe`; an error in one listener does not stop the others.
- The adapter object is frozen: `{version: 1, contract: "1.2", contractRevision: "1.3", read, act,
  subscribe}`.

## 4. One job at a time per scope

Scopes: each tool desk (`tools:<tool>`), `compare`, `closing`, `review`. Different scopes run at the same
time. A second job in a busy scope is refused with `job_active` (retryable); on the operational screens the
message names the running job ("HRFlow is still working on this screen (Loading the files). Wait for it to
finish or cancel it."). A superseded job (§5) no longer counts as running. **1.3** The host keeps the last
200 finished jobs; older finished jobs are forgotten (running jobs never are).

## 5. Cancellation

- Request: `act` with `operation: "cancelJob"` and `fields: {}` cancels the running job of the desk or screen
  the request is for (its `route` and `tool`); `fields: {job: "<id>"}` names a job.
- Refusals: `unknown_job`; `not_cancellable` when the job has already finished or cannot be cancelled.
- Effect: the job's cancel flag is set and the engine stops at its next progress point; the job then reports
  `cancelled`. A job that finishes after the cancel also reports `cancelled` and its result is discarded:
  no run, case, loaded file or receipt is recorded.
- **1.3 Exports** are written to a temporary file next to the destination and moved into place in one step.
  A cancel that takes effect before that step ends the job `cancelled`; the destination is untouched (a file
  that was already there stays exactly as it was) and no receipt is shown. A cancel that arrives after the
  file is in place ends the job `completed` with `lateCancel: true`, and the receipt is shown: HRFlow never
  reports "not written" for a file that exists. (1.2 reported such a job as `cancelled` without a receipt.)
- Not cancellable: `closePeriod`. Writing, verifying and recording the closing package is one step; it is
  answered with `cancellable: false`, no cancel action is offered, and `cancelJob` is refused.
- The screens offer a `cancelJob` action only while a cancellable job runs there.
- Superseded: creating a new comparison while the previous comparison's files are still loading stops that
  loading: the job no longer blocks the screen, reports `cancelled`, and its result is dropped. A job the
  user started is never stopped this way; the new comparison is refused (`job_active`) until it ends.

## 6. Results that become outdated (1.3)

A desk's export view and its receipt describe one result. A new run, a column change (`mapColumns`) or a new
file or configuration (`configureSource`) drops them: `export` and the `exportFile` action are absent until
`prepareExport` runs again. A source's column confirmation is withdrawn when its description or columns are
saved (`mapping:<slot>`), so matching asks for it again.

## 7. Closing the window

`shutdown()` cancels every running job. From then on no late result touches the store or the page, and
new actions are refused (`not_permitted`).

## 8. Stale requests

Every `act` carries the `revision` of the page it was built from and is refused with `stale_revision`
(retryable: read again, then retry) when that route's revision has changed:

| Route | Revision |
|---|---|
| Tool desk | `tools:<tool>:<n>` (each file, mapping, run or export view change) |
| Inbox, review, compare, closing | `<route>:<fingerprint of cases, decisions, files, runs and packages>:<n>` (**1.3** also a waiting sheet or encoding question, a created operation, a saved mapping) |
| Dashboard | `dashboard:<last job update>` |
| Settings | `settings:0` |

A review decision is also recorded against the case's own version; a case changed in the meantime is refused
(`stale_revision`) and nothing is recorded.

## 9. Tested races (1.3)

`tests/webhost/test_bootstrap.py` (adapter, Node): two waiters on one job, a terminal event that arrives
before the `act` answer, a job started by a read, errors carrying code and job, a late cancel resolving as
completed, the bounded memory, listener isolation. `tests/webhost/test_contract13.py` and
`test_workflows.py` (backend): late and early export cancel (file present with receipt; existing file
untouched), export views dropped by a run and by a column change, a superseded load, a closing read that
starts a load while the checks stay disabled, `closePeriod` refusing cancel, operation selection by id
(wrong kind and unknown id refused), stale revisions. Rapid route changes on the page are covered by the
live host check (`WEBENGINE_HOST_CHECK.md`), which navigates all nine screens through your own buttons.
