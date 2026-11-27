# Selvedge / النسيج in the real application (1.3.0.dev4)

Branch `feature/ux-calm-ledger`, 2026-11-27 (from 1.3.0.dev3, commit 984f109). The owner approved the
Selvedge prototype (`HRFlow-Selvedge-Studio.html`, made with Astra 6.2) as the binding visual and
interaction reference. This file records how it is reproduced, what is real, and every deliberate difference.

## 1. Reference and how it was compared

- The prototype's HTML, CSS and script were read in full (814 CSS rules, about 100 KB of script). Its colours,
  sizes, path geometry and motion constants are copied into code, not redrawn by eye.
- Reference screens: a local copy rendered by headless Edge at 1500 x 920, the same size as the app shots,
  through a small URL hook that sets the prototype's state (page, language, light, finish, tool desk).
- App screens: `qa/ux/selvedge_gallery.py en|ar [light] [small|s125|s150] [finish=...]` drives the real
  `MainWindow` off-screen with synthetic files only and runs the layout audit on every screen.
- Side-by-side sheets: `qa/ux/selvedge_compare.py` → `docs/ux/evidence/selvedge/compare_*.png`.

## 2. Shared presentation layer

| Module | What it reproduces |
| --- | --- |
| `ui/theme.py` | Six finishes x dark/light (the prototype's `finishes` table), derived `line_hi`, `wash`, `nav_sel`; older token names kept as aliases. Georgia / Traditional Arabic titles, Segoe UI Variable Text / Segoe UI text, Consolas IDs. Control styles from the CSS (5 px corners, ledger header, tabset, key-filled action with ink text). |
| `ui/svgpath.py` | Reads the prototype's path strings; `wave()` is its `waveShape` ripple (endpoints and every x fixed). |
| `ui/weave.py` | The living weave: 24 frames per thread, one shared 36 fps clock, period 7.6 s + 1.31 s per colour group, 380 ms blend-in, reveal (loomArrival 1.45 s; only the exception threads, 0.48 s, when only they changed), travelling silk light, hover targets on the resting geometry, keyboard access (Tab, arrows, Enter, Escape), right-to-left mirroring. Runs only on screen and in Full motion. |
| `ui/stars.py` | Crystalline stars (prototype `starSlot`): 1.1-3.5 px, peak 28-63 %, life 3.2-8.7 s, drift, respawn; soft / static / off. Only in empty bands (chrome bar, chart strip, finish swatches). |
| `ui/probe.py` | Evidence popovers (`#selEvidence`): hover, click or Enter to pin, Escape or a click elsewhere to close; flips above, stays in the window; facts apart from a labelled suggested next step; an application-wide filter only while pinned. |
| `ui/marks.py` | Monogram, the seven navigation glyphs, the woven navigation thread, the twelve tool emblems (warp + weft), the four tool families. |
| `ui/page.py`, `ui/ledger.py`, `ui/chrome.py` | head(), eyeline, sh(), .foot, .headstrip, legend knots, value cells, identity cells, ledger tables and the roster delegate, the chrome bar. |
| `ui/looms.py`, `ui/plates.py`, `ui/appearance.py` | The purpose-specific weaves: reconciliation flow, matching bridge, finish fabric, tool plates; the finish shelf and the appearance preview. |
| `operations/summary.py` | The single source of truth for the figures the screens share (section 3). |

## 3. Real data, one definition per figure

`operations.summary.summarize(store, op)` reads the store once:

- sources: the job's active files (name, rows, received), each in the thread colour its role or name says
  (employees `sec`, payroll `iris`, attendance `gold`);
- found employees, in every register, comparisons, differences: the last recorded match run;
- open cases: every case in an outstanding state, with its recorded values per source and, for amount cases,
  the engine's own Decimal difference (`RECON_AMOUNT_MISMATCH`: max - min; `PAYROLL_UNEXPECTED_CHANGE`: the
  signed current - previous and the engine's percentage against the previous value, none when that was 0);
- derived once: open employees (distinct keys), cleared = found - employees with open cases, variance = the
  sum of the open differences (never cancelling, never estimated); an unreadable difference is shown with its
  case and never summed as 0. Closing jobs (no employee count) count decided and open cases, and say so.

The dashboard chart and cells, the rail's workspace line, the popovers, the closing balance and the appearance
preview all read these values. Tested in `tests/ui/test_selvedge.py` (e.g. 8,000 → 8,500 = +500 SAR, 6.25 %).

## 4. Screens

| Screen | Selvedge composition, from real data |
| --- | --- |
| Shell | Rail (groups, warp line, gliding woven thread, inbox count, collapse, local card with the optional reviewer label, workspace line = the job in hand), chrome bar with stars and the language and light/dark switches, page footer. Seven pages as in the prototype. |
| Dashboard | Date eyeline, the job as the title, "Review next case"; the living reconciliation flow (bands sized by each source's rows, one exception thread per open employee, real end counts), legend, three value cells, review priorities (largest engine differences), activity (files received, runs, decisions). Empty workspace: the same places say so. |
| Inbox | Month eyeline, open decisions, queue index per job (filters), the five views, search, roster (identity, field, finding, engine difference, decision diamond), selected-case profile with Review case and follow-up. |
| Compare files | Page title per stage, job eyeline; matching opens with the manifest (files and rows), the woven bridge and the match state. |
| Employee review | Eyeline (number, critical), the name in Georgia, field heading with state, value columns topped by each source's thread, the difference strip, the answers in the decision box. |
| Monthly closing | Period loom: status, four woven steps whose completion follows the job (files, checks current, cases decided, package), cases blocking closing, closing balance and the next step, activity. |
| Tools | Directory of four families and twelve emblems; each desk with return link, emblem, family, name, description, the run bar, and a woven plate of the selected finding. |
| Settings | Finish shelf (six swatches with fabric and a star), appearance preview on a real open case, rows for light/dark, language, text size, interaction motion, workspace stars, then the existing reports, privacy and about rows. |

## 5. Deliberate differences

- No fictional office or person: the rail shows the job in hand and the reviewer label from Settings (or
  "Works offline"); the prototype's "Riyadh office / Sara Al-Otaibi" and its five sample employees are demo data.
- Digits stay Western (0-9) in Arabic, as in the rest of HRFlow and the source sheets.
- Amounts are labelled SAR, as in the owner's brief and the prototype; values are never converted.
- The inbox keeps its five views and batch actions; the table has no group head rows (Qt table view).
- The tool desk keeps the file cards in a row above the results and the options panel beside them; the
  prototype's left source book and sample-workbook bar are not reproduced as such (the desks run real files).
- Tool plates draw the selected finding with three shapes (a change between two values, a date on a horizon,
  a value meeting its rule); the prototype draws twelve hand-made sample diagrams.
- The review keeps HRFlow's decision model (which source needs correcting, both right, keep open, reason);
  the prototype's "Decision preview" weave under the values is not drawn.
- The payroll tool's subtitle says "Amount comparison and checks" (the engine checks more than basic salary).
- Page transitions use HRFlow's slide-in (8 px, 360 ms); the prototype's view-transition morphs of names and
  rows between pages are not reproduced.

## 6. Verification (2026-11-27)

- Lint, format and type checks clean; full test suite (see the commit message for the count), including
  24 new tests in `tests/ui/test_selvedge.py`.
- Gallery: English dark, Arabic dark, English light, 0 layout problems on every screen.
- Frozen build: self-test 25/25.

## 7. Limits

- Screens were rendered off-screen with the Windows fonts; they were not checked on the owner's monitors.
- The prototype is still being refined by Astra; later revisions will need the same comparison.
- Compare files' sources step, the closing checks and resolution screens, dialogs and the export pages carry the
  Selvedge tokens and controls but not a prototype-specific layout.
