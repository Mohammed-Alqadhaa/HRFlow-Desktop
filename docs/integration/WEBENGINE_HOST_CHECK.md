# Qt WebEngine host — live check of Astra's frontend on the real backend

Status 2026-11-30, with a 2026-12-02 note. Branch `integration/webengine-host`. Not installed, not merged,
not released; HRFlow 1.3.0.dev5 (native Qt) stays the installed build and the rollback.

> **2026-12-02:** the packaged app (1.3.0.dev6) with Astra's revision `selvedge-caca2bb2` has since been
> built and qualified: security with the renderer sandbox on, every workflow end to end through the page,
> rendering against Edge, performance and accessibility. See `QUALIFICATION.md`; this file records how the
> host was first checked (on the earlier frontend and contract 1.2) and the engine memory problem it found.

## 0. Verification on the delivered code (`5f1c941`, 30 November 2026)

Re-run in full on the delivered commit, with the same method as below (`measurements/host_check_*_5f1c941.json`
in the handoff package; screenshots from this run). The injected adapter reported contract `1.2`.

| Run | Screens | Max position difference | Text differences | Pixels differing | After blur |
|---|---|---|---|---|---|
| English, 1500 x 920, 100 % | dashboard, inbox, review, compare, closing, payroll, leave, contracts, settings (3,095 elements) | 0 px | 0 | 0.023-0.158 % | 0.000-0.002 % |
| Arabic, 100 % | dashboard, inbox, review, compare, closing, payroll, leave, settings | 0 px | 0 | 0.039-0.173 % | 0.000-0.001 % |
| 125 % | dashboard, payroll | 0 px | 0 | 0.24 % / 2.32 % | 0.06 % / 0.85 % |
| 150 % | dashboard, payroll | 0 px | 0 | 0.03 % / 0.05 % | 0.005 % / 0.008 % |

Live on the same run: the inbox "Critical only" filter through Astra's Apply button showed 7 rows (the
store's own count); a review answer saved through her decision section was recorded (case version 1 → 2,
"under review"), re-read as committed and sealed; choosing a file, running a tool, preparing an export,
running the payroll pre-check and saving settings worked. Security: `eval` and inline handlers blocked by
the CSP, local storage off, `window.open` null, `https:` and `file:` navigation blocked, https, http, file and
data loads blocked by the interceptor, no network connections, the bridge still answering after
`deleteLater`. Navigation 23-80 ms. The full regression suite passed on this commit: 541 tests.

The sections below record how the host was first measured (performance and memory figures come from the
code committed as `9032c5a`; the host code that animation, memory and startup depend on has not changed since).

## How it was run

- **Engine:** PySide6 6.12.0 + PySide6-Addons 6.12.0 + PySide6_WebEngine 6.12.0.140 (Chromium ~140, GPU:
  ANGLE Direct3D 11 on the RTX 4060), installed with the owner's approval into a separate test environment
  (`C:\CV Project\webengine-test-env`), not into the project `.venv` and not into the installed app.
- **Frontend:** Astra's production files from `HRFlow-Selvedge-Frontend-Components.zip`, copied byte for
  byte (SHA-256 checked, `dev/` excluded) and served from the host's private `hrflow://app/` scheme.
- **Backend:** the real engine through `HostApi` and the QWebChannel bridge; synthetic files only, an
  isolated `HRFLOW_HOME` per run.
- **Window:** a real Windows window on the second monitor (Odyssey G65B, 2560 x 1440, 100 %), opened without
  taking the keyboard focus; nothing on the desktop is clicked. Navigation and actions are Astra's own
  buttons clicked from script inside the page.
- **Reference:** the same files in headless Edge 158 (Chromium), replaying the exact answers the live host
  received, at the same viewport, device pixel ratio, language, theme and interface state.
- **Numbers:** process pinned to the performance cores (as a foreground app runs); efficiency cores used as
  a low-end proxy. Script: `qa/integration/webengine_check.py` (see its docstring for the options).

Evidence: `docs/integration/evidence/webengine/` (`*_pair_*.png` = live host | reference | differing pixels
in white; `en_host_*.png` = full-size host captures; `report_*.json` = every figure below; `startup.json`;
`report_verify_final_code.json` = actions, events and security re-run on the committed code).

## 1. Fidelity: host vs reference browser

Same files, same answers, same viewport (CSS px) and device pixel ratio, same language, theme and state.
"Layout" compares the position and size of every heading, paragraph, button, field, table cell, SVG and
section on the screen; "after blur" ignores anti-aliasing.

| Run | Screen | Elements | Max position difference | Text differences | Pixels differing | After blur |
|---|---|---|---|---|---|---|
| English, 1500 x 920, 100 % | Dashboard | 25 | 0 px | 0 | 0.026 % | 0.000 % |
| | Payroll pre-check | 318 | 0 px | 0 | 0.052 % | 0.001 % |
| | Leave check | 329 | 0 px | 0 | 0.045 % | 0.001 % |
| | Contract dates | 2,067 | 0 px | 0 | 0.049 % | 0.001 % |
| | Settings | 50 | 0 px | 0 | 0.154 % | 0.000 % |
| Arabic (right to left), 100 % | Dashboard / Payroll / Leave / Settings | 25 / 318 / 329 / 50 | 0 px | 0 | 0.04-0.17 % | 0.000-0.001 % |
| 125 % | Dashboard / Payroll | 25 / 318 | 0 px | 0 | 0.23 % / 2.32 % | 0.05 % / 0.85 % |
| 150 % | Dashboard / Payroll | 25 / 318 | 0 px | 0 | 0.02 % / 0.05 % | 0.004 % / 0.007 % |

The remaining pixels are the randomly placed static stars, anti-aliasing of the emblem strokes and plate
curves, and the scrollbar. At 125 % the whole page sits 1-2 device pixels apart (the two Chromium versions
round a fractional scale differently); text, colour, weight and layout are the same. Scaling was emulated
with `QT_SCALE_FACTOR` / `--force-device-scale-factor`, not by changing the Windows display setting.

### Operational screens (inbox, employee review, compare files, monthly closing)

Wired on 2026-11-29 (`src/hrflow/webhost/workflow.py`) and checked the same way, on the real operations store
(a reconciliation and a payroll closing built from synthetic files): `report_operational_en.json`,
`report_operational_ar.json`, `en_pair_{inbox,review,compare,closing}.png`, `ar_pair_*.png`.

| Screen | Elements | Max position difference | Text differences | Pixels differing (EN / AR) |
|---|---|---|---|---|
| Inbox | 134 | 0 px | 0 | 0.027 % / 0.044 % |
| Employee review | 47 | 0 px | 0 | 0.146 % / 0.056 % |
| Compare files | 64 | 0 px | 0 | 0.040 % / 0.055 % |
| Monthly closing (after "Check again") | 61 | 0 px | 0 | 0.023 % / 0.039 % |

Live, through Astra's own controls: the inbox "Critical only" filter applied with her Apply button showed 7
rows, the store's own count; a review answer chosen in the decision section and saved recorded the decision
(case version 1 → 2, "under review"), the page re-read it as committed and drew the seal; the closing
checklist ran through her "Check again" button. Navigation to these screens took 30-54 ms.

## 2. Live behaviour through the bridge (real engine, Astra's buttons)

| Check | Result |
|---|---|
| Injected adapter attached under Astra's CSP | yes (`contract` "1.1"); CSP still blocks `eval` and inline handlers |
| Navigation between screens (click to rendered answer) | 24-67 ms |
| Choose file (host picker, file loaded as a job) | 203 ms, events `configureSource` running → completed with the engine's stage text |
| Run tool (contracts), result rows rendered | 217 ms, 200 rows (first page) |
| Run payroll pre-check from Astra's form values | 83 ms, no error |
| Prepare export → export view with format and language fields | 198 ms |
| Save settings from Astra's panel (motion full) | 44 ms; the page re-reads and applies `data-motion="full"` |

## 3. Performance (performance cores; efficiency cores as a low-end proxy)

| Check | Qt WebEngine host | Native dev5 (from SELVEDGE_IMPLEMENTATION.md) |
|---|---|---|
| Cold start, empty workspace: process start → first screen | 2.03-2.06 s (imports + Qt 1.0 s, window → screen 1.0 s) | not re-measured here |
| Memory at first screen (cold start) | 253-265 MB private, 335 MB working set (renderer 21-22 MB) | about 220 MB after start |
| Motion off, idle | 7.5 % of one core (renderer 4.4 %) | 1-3 % of one core |
| Full motion, dashboard / payroll / leave | 31 % / 45 % / 42 % of one core (2-3 % of the machine); 60 fps, frame p95 16.7 ms, longest 16.8 ms | 37 fps (paced), frame 27 ms |
| Full motion, efficiency cores | 60 fps, longest frame 33 ms, 83 % of one core | about 12 fps |
| Frames over 50 ms in every sample | 0 | — |

Animation runs in Chromium's renderer process, so the Python side (and engine work on its worker threads)
does not hold up frames.

## 4. Memory: a Qt WebEngine 6.12 problem found, and the host's fix

The first soak (5 min, dashboard, full motion) grew the renderer from 194 to 947 MB, about 2.6 MB/s; the
Python side stayed flat. Isolation:

| Test (60 s unless noted) | Renderer growth |
|---|---|
| Astra's page in Edge 158, real time, same answers (dashboard / payroll) | none: settles at 55-63 MB |
| Astra's page in the host: motion off | 0.4 MB/min |
| Astra's page in the host: payroll desk, full motion | 47-52 MB/min |
| The same page in a plain `QWebEngineView` over http (no HRFlow host code) | same growth |
| Host with `--disable-gpu`, `--disable-gpu-rasterization`, OpenGL instead of Direct3D, `--disable-threaded-animation` | same growth |
| Trivial pages, no HRFlow and no Astra code: static / CSS transform animation | 0 / 0.2 MB/min |
| Trivial page: elements created and animated with `element.animate()` (like the stars) | 60.9 MB/min |
| Trivial page: one SVG path rewritten every frame (like the weave) | 12.9 MB/min |
| The same pages after a forced full garbage collection | growth stops (+0.4 MB in 20 s) |

DOM size and JavaScript heap stay constant throughout: Qt WebEngine's renderer does not collect the garbage
that script-driven animation leaves (Edge does). **Fix in the host:** the engine starts with `gc` exposed and
the host runs a collection in its own script world every 5 s while the window is shown
(`host.COLLECT_EVERY_MS`). Measured with the fix in the full live flow:

| Soak (full motion) | Renderer |
|---|---|
| Dashboard with living stars, 5 min | 71.5 → 74.7 MB |
| Payroll desk, 3 min | 44.6 → 50.0 MB |

Frame pacing with the collector: 60 fps, no frame over 25 ms. A small residual remains (about 0.6-1.8 MB/min
in these windows); a soak of an hour or more has not been run. `qa/integration/webengine_memory_probe.py`
reproduces the engine problem on trivial pages for re-testing any newer Qt WebEngine.

## 5. Security of the running host

| Check | Result |
|---|---|
| Navigation to `https://…` or `file:///…` from the page | blocked; the page stays on `hrflow://app/` |
| `window.open` | returns null |
| Local storage | off |
| Requests outside `hrflow://app/` from a page without CSP in the same profile (https, http, file, data) | each blocked by the interceptor |
| `hrflow://app/../…`, `%2e%2e`, `..\`, another host, a file type outside the list | not served |
| Network connections of the host processes, sampled through the run | none |
| Channel members visible to the page | `read`, `act`, `event` plus QObject's own `objectNameChanged`, `destroyed`, `deleteLater` |
| `deleteLater` called from the page | first run: the bridge was deleted (reads stopped). **Fixed**: an event filter drops deferred deletion (the `event` signal is untouched); re-checked live on the committed code: still answering, job events still arrive |

## 6. Bugs the live run found (all fixed on this branch, with tests where they are testable without the engine)

1. The scheme handler replied with an unopened buffer: every file reached the page empty (blank window).
2. The scheme lacked `LocalAccessAllowed`: the page could not load its own scripts and styles.
3. MIME types came from the Windows registry: now a fixed table.
4. Settings had no save action, and Astra's `largeText` / `slot` fields were refused.
5. An empty optional amount was refused: the payroll pre-check failed from Astra's form.
6. Working days were rendered as a Python list (`[6, 0, 1, 2, 3]`) and could not be read back: attendance
   failed from Astra's form. Now day names in the user's language.
7. The page could delete the bridge through `deleteLater`.
8. Renderer memory growth with motion (section 4).

## 7. Packaging (estimate made before the build; the built figures are in QUALIFICATION.md §1)

Runtime needed beside today's files: `Qt6WebEngineCore.dll` (194 MB), `QtWebEngineProcess.exe`, `icudtl.dat`,
the resource and V8 snapshot files, the English and Arabic locale packs, Qt Quick/QML/WebChannel/
WebEngineWidgets modules: **about 226 MB installed, about 68 MB compressed** (LZMA). The dev5 installer is
66 MB, so roughly 134 MB with Qt WebEngine. The devtools and debug resource files are not needed. A frozen
(PyInstaller) build with Qt WebEngine has not been made yet.

## 8. Not covered yet (at the time; QUALIFICATION.md §7 is current)

- A soak of an hour or more with the collector; other PCs and GPUs (only this RTX 4060 PC).
- The real native file picker inside the host (the check's picker returns synthetic files), and a packaged
  build. `python -m hrflow.webhost FRONTEND_DIR` starts the integration build with HRFlow's own dialogs.
- Windows display scaling changed in Settings (emulated here), and the primary monitor (the owner asked for
  test windows on the other screen).
- On the operational screens, what Astra's files cannot express yet (opening a case from the inbox, review
  layouts for cases that are not two-source comparisons, sheet/encoding/mapping choices on Compare files,
  choosing among several comparisons or closings): FRONTEND_CONTRACT.md §8.
