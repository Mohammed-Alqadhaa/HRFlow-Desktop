# HRFlow 1.3.0.dev6 — the packaged Windows app with Astra's frontend, qualified

Status 2026-12-02. Branch `integration/webengine-host` (commit in the handoff's `REVISION.txt`). Not
installed, not merged, not released: HRFlow 1.3.0.dev5 stays the installed build and the rollback.

- **Frontend:** Astra's revision `selvedge-caca2bb28f2a9c01` (manifest SHA-256 `caca2bb2…c098`), unchanged.
  Its 11 files match the manifest in her package, in the repository (`src/hrflow/webui`) and inside the
  built app, before and after every run.
- **App:** `dist\HRFlow\HRFlow.exe` from `scripts\build_windows.ps1` (PyInstaller bundle, frozen self-test,
  Inno Setup installer). Started the way a user starts it: no Chromium or Qt variables, no diagnostic flags.
- **Method:** isolated workspaces (`HRFLOW_HOME` scratch folders), synthetic files only, the window on the
  second monitor without taking focus. The app is driven through **Windows UI Automation**, the interface a
  screen reader uses: buttons are invoked, nothing is clicked. Page fields and selects take no value through
  UI Automation, so they are focused through it and typed with key messages posted to HRFlow's own window
  only (nothing reaches the desktop or other apps); Windows' own open and save dialogs are answered with
  window messages (file name text, OK). HRFlow never became the foreground window.
- **Tools:** `qa/integration/packaged_app.py`, `uia_plan.ps1`, `packaged_e2e.py`, `packaged_fidelity.py`,
  `packaged_perf.py`, `packaged_a11y.py`, `sandbox_probe.py`, `webengine_check.py`.

## 1. Build

| Item | Result |
|---|---|
| Installer | `HRFlow-Desktop-1.3.0.dev6-Setup.exe`, 142 MB (1.3.0.dev5: 66 MB); same AppId, per-user folder: an in-place upgrade |
| Installed size | 503 MB (Qt WebEngine core 194 MB, Polars runtime 159 MB) |
| Frontend in the bundle | the 11 files of Astra's manifest and the manifest; no dev harness, fixtures, screenshots or evidence |
| WebEngine resources | English and Arabic locales only; no developer tools or debug resources |
| Frozen self-test | 26/26 steps, including "web screens: engine and delivered frontend" |
| Classic screens | `HRFlow.exe --classic` starts the native screens on the same settings, history and store; they also start on their own, with a logged reason, if the web screens cannot |

## 2. Security of the packaged app

| Check | Result |
|---|---|
| Chromium renderer sandbox | on: the renderer runs at **Untrusted** integrity (the app at Medium), no `--no-sandbox`, no remote debugging (read from the processes, `sandbox_probe.py`) |
| Network | no connections from any HRFlow process, at start and through every run |
| Served files | only the manifest's files with their delivered bytes; an extra file in the folder, `../frontend.sha256`, `..`/`%2e%2e`/`..\` paths and other hosts are refused |
| Navigation, pop-ups, storage | `https:`/`file:` navigation blocked, `window.open` null, local storage off, CSP blocks `eval` and inline handlers; every request outside `hrflow://app/` blocked by the interceptor |
| Bridge | `read`, `act`, `event` only (plus QObject's own members); survives `deleteLater` from the page |
| Paths | none reach the page (engine messages name files by name); none in the app's own log |
| App log | one line per event (type, rows, seconds); no employee data, no paths |
| Input files | SHA-256 identical before and after every workflow |

## 3. End-to-end workflows in the packaged app

### 3.1 Every tool, fresh

For each of the 12 desks: choose the files in Windows' open dialog → type the options → apply the columns →
run → export view → save in Windows' save dialog → receipt. Each saved workbook was then compared **cell by
cell** with a workbook written by HRFlow's exporter from an independent engine run on the same files,
suggested columns and options (the values the page sends).

| Tool | Findings | Cells compared | Identical |
|---|---|---|---|
| Inspect file | 27 | 514 | yes |
| Logical validation (reference date typed) | 10 | 3,716 | yes |
| Clean employee data | 41 | 4,092 | yes |
| Compare two files | 0 | 2,478 | yes |
| Month-to-month changes | 311 | 8,364 | yes |
| Merge files (two files in one dialog) | 0 | 951 | yes |
| Attendance audit (period typed) | 1,336 | 64,431 | yes |
| Leave reconciliation | 34 | 1,144 | yes |
| Payroll pre-check | 32 | 859 | yes |
| Contract expiration (reference date typed) | 36 | 2,301 | yes |
| Document expiration (reference date typed) | 81 | 6,568 | yes |
| Department reports | 5 | 4,848 | yes |

All 12 runs: 7-16 s each including the dialogs; inputs unchanged; the app closed normally (exit 0).

### 3.2 Comparison, review, monthly closing, package

One fresh workspace, everything through Astra's page in the packaged app (35 steps, all passed; inputs
unchanged; exit 0). What the screens did was then read back from the operations store the app wrote:

| Step (through the page) | Read back from the store |
|---|---|
| Create a comparison (month and name typed), choose three files in Windows' open dialog | comparison "October 2026 QA comparison", 2026-10, files `employees.xlsx`, `payroll.xlsx`, `insurance.xlsx` |
| Edit a source's description ("Data as of" typed, Save the columns), confirm the three column checks, run matching | matching recorded; 10 cases (amount, rule, date, status, text, missing person) |
| Employee review: "Both are right" with a reason, Save decision | the case's decision recorded (`confirmed_correct`) |
| Create a monthly closing (month and name typed), choose the current, previous and master files, run the checks | payroll closing "October 2026 payroll QA", three files, three critical cases |
| View closing cases → inbox → Review employee case; decide each case with HRFlow's own answers | invalid amount: "Correct the value" 1750.00 + reason, then "Accept the correction" → `accepted_for_output`; duplicate: "Correct the value", record Row 4 + reason, then accept → `accepted_for_output`, row 4 kept; unexpected change: "The value is right — no change" + reason → `confirmed_correct`; 5 decisions |
| Check again, Prepare closing package, Astra's confirmation dialog → Confirm | package `valid`, its folder present; the screen: "Package written and verified" |
| Dashboard → Operation picker → the comparison | the dashboard shows "October 2026 QA comparison" (a previous operation reopened) |

Two problems this run found were fixed and re-run: actions on the comparison screen were refused once its
editable source fields appeared (the bridge accepted at most 64 fields; the page sends every field on
screen; now 512), and after the package the closing screen said "not checked yet" (now the package status).
The run also showed that new operations ignored the `HRFLOW_HOME` override and wrote their packages to
`Documents\HRFlow Operations` (fixed; see §7).

### 3.3 Settings

Motion set to Reduced and appearance to Light in Astra's settings panel, saved: `settings.json` in the
workspace then held `motion: reduced`, `reduce_motion: true`, `theme: light`; the app restarted on them.

### 3.4 Export cancellation

A 150,000-row workbook through Clean employee data, then Save export… and **Cancel** while the file was
being written (`packaged_e2e.py cancel`). The screen and the disk were compared afterwards:

| Case | Screen | Disk |
|---|---|---|
| A new file name | job cancelled, no receipt | no file, no temporary file left |
| Over an existing file of the user's (Windows' "replace?" confirmed) | job cancelled, no receipt | the user's file byte for byte as before; nothing else in the folder |

In both runs the cancel arrived before the file was moved into place. The other outcome, a cancel that
arrives after the file is in place (the job then ends `completed` with `lateCancel: true` and the receipt,
never "not written"), is covered by `tests/webhost/test_contract13.py` and the adapter's Node test; it was
not provoked in the packaged app.

## 4. Rendering: the same frontend in Edge and in the host

Browser-to-host parity only: it says nothing about how the frontend compares with the Studio v8 design,
which is between Astra and the design owner.

### 4.1 The packaged app against Edge (same workspace, same 1500 × 920 page, motion off, still stars)

`packaged_fidelity.py`: the host check builds the synthetic workspace and renders the answers it received in
headless Edge; the packaged app then opens the same workspace, its page area set to exactly 1500 × 920, and
each screen is captured from the window (PrintWindow, client area). Tool desks are not compared: their
results live in one process's memory.

| Screen | Packaged vs Edge: pixels differing | after blur | Packaged vs the source host | after blur |
|---|---|---|---|---|
| Dashboard | 0.028 % | 0.000 % | 0.011 % | 0.000 % |
| Inbox | 0.027 % | 0.001 % | 0.004 % | 0.000 % |
| Employee review | 0.035 % | 0.000 % | 0.003 % | 0.000 % |
| Compare files | 0.041 % | 0.001 % | 0.004 % | 0.000 % |
| Monthly closing | 0.024 % | 0.001 % | 0.005 % | 0.000 % |
| Settings | 0.158 % | 0.000 % | 0.009 % | 0.000 % |

The remaining differences are anti-aliasing and the star field's specks. (A first attempt compared an empty
workspace with a full one, and one capture was taken after UI Automation had scrolled the page to a lower
button; both were corrected and re-run.)

### 4.2 The host engine against Edge, by language, finish, appearance and scale

`webengine_check.py` (the same Qt WebEngine 6.12 build and host code, Astra's files served under the
manifest rule), answers recorded live and replayed through Astra's own adapter in headless Edge:

| Run | Screens | Same structure | Largest position difference | Text differences | Pixels differing (max) | After blur (max) |
|---|---|---|---|---|---|---|
| English, Selvedge dark, 100 % | 9 (all routes, 3 desks) | yes | 0 px | 0 | 0.16 % | 0.001 % |
| Arabic (RTL), Selvedge dark, 100 % | 9 | yes | 0 px | 0 | 0.17 % | 0.001 % |
| Selvedge, Obsidian, Sapphire, Amethyst, Emerald, Copper × dark and light | dashboard, payroll desk, review (each) | yes (12/12) | 0 px | 0 | 0.042-0.054 % | 0.001 % |
| 125 % scale | dashboard, payroll, inbox | yes | 0 px | 0 | 3.3 % | 1.1 % |
| 150 % scale | dashboard, payroll, inbox | yes | 0 px | 0 | 0.05 % | 0.007 % |

At 125 % the geometry is identical; the differing pixels are rasterisation at a fractional scale (text and
hairlines), as in the 1.2 check. Display scaling was emulated with `QT_SCALE_FACTOR` and Edge's device scale
factor; Windows' own scaling setting was not changed.

## 5. Performance of the packaged app

Measured on the packaged `HRFlow.exe`, its whole process tree (app and WebEngine processes), i5-14400F,
RTX 4060, the window shown on the second monitor (2560 × 1440, 100 %), synthetic workspace
(`packaged_perf.py`). Frame timing cannot be read inside the packaged page; it was measured by
`webengine_check.py` on the same Qt WebEngine build and host code (§5.2).

### 5.1 The packaged app

| Check | Result |
|---|---|
| Start to window | 1.5 s (three starts); first screen answered at once (no blank page) |
| Idle on the dashboard, motion **Full** (living stars and weaves) | 29 % of one core (1.8 % of the machine); 343 MB (renderer 84 MB) |
| Idle, motion **Reduced** | 0.7 % of one core; 334 MB |
| Idle, motion **Off** | 1.1 % of one core; 346 MB |
| 10 min soak, Full motion, memory every 15 s | total 336 → 341 MB (peak 350); the renderer alone 78 → 115 MB (about 4 MB/min) while the app side fell from 258 to 221 MB; CPU 30 % of one core |
| A 100,000-row workbook through Inspect file (open dialog → result) | 6.2 s; CPU mean 105 %, peak 140 % of one core (engine work on worker threads); 540 MB afterwards |
| Idle on that desk afterwards, Full motion | 51 % of one core; 538 MB |
| Each tool desk end to end (§3.1) | 7-16 s including both dialogs |

The renderer's residual growth in the soak is the Qt WebEngine 6.12 behaviour recorded in
`WEBENGINE_HOST_CHECK.md` §4: the host's periodic collection keeps it to a few MB per minute instead of
about 50, but does not stop it. A soak of an hour or more has not been run.

### 5.2 Frames (same engine build, host check)

`webengine_check.py --measure --soak 600` on Astra's files (rAF intervals inside the page; CPU of the process
tree; performance cores unless noted):

| State | fps | Frame p50 / p95 / longest | Frames over 50 ms | CPU (one core) |
|---|---|---|---|---|
| Dashboard, motion Off | 60.3 | 16.7 / 16.7 / 16.8 ms | 0 | 7.0 % |
| Dashboard, motion Full | 60.1 | 16.7 / 16.7 / 16.8 ms | 0 | 33.9 % |
| Payroll desk, Full | 60.1 | 16.7 / 16.7 / 16.8 ms | 0 | 51.3 % |
| Leave desk, Full | 60.1 | 16.7 / 16.7 / 16.8 ms | 0 | 50.1 % |
| Dashboard, Full, efficiency cores (low-end proxy) | 59.7 | 16.7 / 16.7 / 66.6 ms | 1 | 83.4 % |

10 min soak, Full motion, dashboard: renderer private memory 46.5 → 100.5 MB (about 5 MB/min), the
JavaScript heap constant at 10 MB, the host process flat. (Motion Off measures higher CPU here than in the
packaged app because this harness process also holds the native QA window and its jobs.)

## 6. Accessibility

Read through Windows UI Automation from the packaged app (`packaged_a11y.py`, a populated workspace) and
the page's own focus (`tab_probe.py`, posting Tab to the host window):

| Screen | Interactive controls | Without an accessible name | Announced as | Tab: distinct stops in 40 presses |
|---|---|---|---|---|
| Dashboard | 12 | 0 | buttons, 1 select | 13 (then wraps to the start) |
| Inbox | 24 | 0 | buttons, 3 selects, 1 field | 22 |
| Compare files | 104 | 0 | 21 buttons, 11 fields, 72 selects | 18 distinct kinds (about 20 column selects per source) |
| Employee review | 18 | 0 | buttons, 2 radio buttons, 1 select, 1 field | 17 |
| Monthly closing | 31 | 0 | buttons, 4 selects, 5 fields | 24 |
| Payroll desk | — | — | — | 30 |
| Settings | 20 | 0 | 15 buttons (finishes), 5 selects | 21 |

- Every control has a name; the navigation is a named landmark; tables expose their column headers.
- Tab order is logical everywhere: the navigation, then the screen's own fields and actions; no keyboard trap.
- **Host-side findings (not in Astra's files):** Qt's accessibility bridge announces HTML selects as "Menu"
  rather than a combo box, and headings as plain text; page fields and selects do not accept a value
  through UI Automation's value interface (typing works). These come from Qt WebEngine 6.12's bridge.
- **For Astra:** the comparison screen's ~20 column selects per source make a long Tab path (§8 item 4).
- Not done: speech output with Narrator or NVDA; high-contrast mode.

## 7. Not verified, and limitations

- **Not installed here.** The upgrade is built and verified but, as instructed, not installed on this PC.
  The installer was verified on a clean Windows runner by CI (install, installed self-test, uninstall).
- **A folder left in Documents by this qualification.** Before the `HRFLOW_HOME` fix, the operational runs
  created `Documents\HRFlow Operations` (01:41 on 2 December) holding two synthetic closing packages
  (`HRFlow_Closing_2026-10`, `… (v2)`). Moving it away was refused by this session's permissions, so it is
  still there; it contains only synthetic records and can be deleted.
- **Memory over long sessions.** With Full motion the renderer still grows about 4 MB/min (10 min soak);
  the app's total stayed flat in that window. No soak of an hour or more; one PC and GPU only.
- **Display scaling** was emulated (`QT_SCALE_FACTOR`, Edge's device scale factor), not changed in
  Windows Settings; all runs were on the second monitor at 100 %, as the owner asked.
- **Arabic** was checked for rendering (all nine screens against Edge) but the packaged end-to-end runs used
  English labels.
- **Screen readers:** checked through UI Automation (names, roles, Tab order); Narrator or NVDA speech was
  not run. Qt's bridge announces selects as "Menu" and headings as text, and page fields and selects cannot
  be set through UI Automation's value interface (keyboard input works).
- **Late export cancel** (file already written) was not provoked in the packaged app; it is covered by tests.
- **Design parity** with Studio v8 is not assessed here (Astra and the design owner).
- **What Astra's files do not use yet** (FRONTEND_CONTRACT.md §8): operation pickers on compare, closing and
  review; the duplicate's row choice in `syncAnswer`; drawing activity and the operator label; a late-cancel
  notice; typed values lost when another action repaints a desk.
- **Size:** the installer grows from 66 MB to 142 MB and the installed app to 503 MB (Qt WebEngine).
- **Qt patch level:** the local build uses PySide6 6.12.0; CI resolved 6.12.1 (both within the pinned 6.12).
