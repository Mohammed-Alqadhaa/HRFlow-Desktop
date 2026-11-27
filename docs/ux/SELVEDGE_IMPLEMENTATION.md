# Selvedge / النسيج in the real application (1.3.0.dev5)

Branch `feature/ux-calm-ledger`. 1.3.0.dev4 (2026-11-27) brought the approved Selvedge prototype into the
PySide6 application; 1.3.0.dev5 (2026-11-28) completes it against the final references:

- `HRFlow-Selvedge-Studio (1).html`, the newest prototype revision (Astra 6.2);
- `HRFlow-Selvedge-Design-Handoff.html`, the implementation delta from prototype version 7 (rail, inbox,
  Compare files, Monthly closing, tool evidence, the evidence placement contract).

This file records how they are reproduced, what is real, and every remaining difference.

## 1. Reference and how it was compared

- The prototype's HTML, CSS and script were read in full; colours, sizes, path geometry, motion constants
  and the twelve plate geometries (`strandPlate`) are copied into code, not redrawn by eye. The handoff's
  text and its five before/after plates were read for the refinements.
- Reference screens: a local copy rendered by headless Edge at 1500 x 920 through a small URL hook that
  sets the prototype's state (page, language, light, desk, sample results, selected row).
- App screens: `qa/ux/selvedge_gallery.py` (every page) and `qa/ux/selvedge_desks.py` (all twelve tool
  desks after real runs on the synthetic examples) drive the real `MainWindow` and run the layout audit.
- Side-by-side sheets: `qa/ux/selvedge_compare.py` → `docs/ux/evidence/selvedge/compare_*.png`.
- Real Windows desktop: `qa/ux/selvedge_desktop_check.py` (section 6).

## 2. Shared presentation layer

| Module | What it reproduces |
| --- | --- |
| `ui/theme.py` | Six finishes x dark/light, derived tokens, older names kept as aliases. Georgia / Traditional Arabic titles, Segoe UI text, Consolas IDs. Control styles from the CSS; validation banners with a leading state edge; message boxes on the paper surface with the key top edge. |
| `ui/svgpath.py` | Reads the prototype's path strings; `wave()` is its `waveShape` ripple (endpoints and every x fixed). |
| `ui/weave.py` | The living weave: 24 frames per thread, period 7.6 s + 1.31 s per colour group, 380 ms blend-in, reveal (1.45 s; 0.64 s plate trace; keys only when only they changed), travelling light with a per-tool tempo, filled and hollow knots, `morph_to` (580 ms smoothstep glide, then the ripple resumes), hover targets on the resting geometry, keyboard access, right-to-left mirroring. Opaque when it paints its own ground; still layers cached; one shared clock paced by the measured paint cost (36 fps at most). |
| `ui/stars.py` | Crystalline stars: soft / static / off, only in empty bands. |
| `ui/probe.py` | The evidence contract (section 5). |
| `ui/plates.py` | The twelve tool plates, record detail and evidence (section 4). |
| `ui/desk.py` | The tool desk's source book and the chosen-row edge of its result tables. |
| `ui/decision.py` | The woven decision preview and the confirmation seal. |
| `ui/marks.py`, `ui/page.py`, `ui/ledger.py`, `ui/chrome.py`, `ui/looms.py`, `ui/appearance.py` | Emblems and navigation marks, page vocabulary (eyeline, sh(), legend knots, value cells), ledgers with group rows, the chrome bar, the reconciliation loom, the finish shelf. |
| `operations/summary.py` | The single source of truth for the figures the screens share (section 3). |

## 3. Real data, one definition per figure

`operations.summary.summarize(store, op)` reads the store once: the job's sources, the last match run, the
open cases with their recorded values and the engine's own Decimal difference (`RECON_AMOUNT_MISMATCH`:
max - min; `PAYROLL_UNEXPECTED_CHANGE`: current - previous and the engine's percentage against the previous
value). Derived once: open employees, cleared, variance (never cancelling, never estimated). The dashboard,
the rail, the popovers, the closing balance and the appearance preview read these values (tested: 8,000 →
8,500 = +500 SAR, 6.25 %). Tool plates read the tool's own result table row or finding (section 4).

## 4. The twelve tool plates

Each desk opens on its own result table (or, when there are errors or items to review, on Issues first,
as before); the selected record is drawn with the tool's prototype geometry in its family colour, the
record detail sits under the plate, and hovering or pinning the thread or its end point shows the same
record's evidence. Every value comes from the result; a record with no shape of its own (a status
conflict, a finding about a whole file) is told in words, never drawn decoratively.

| Tool | Reads | Drawing (prototype `strandPlate`) | Detail and evidence |
| --- | --- | --- | --- |
| Inspect file | column profile row | three neighbouring columns as warp pairs; the selected column's ties run as far as its values are filled and valid | type, missing of total, invalid, distinct values, file |
| Logical validation | finding | the value meets the rule line and drops into its notch; a duplicate joins it from below | the evidence value (e.g. `000021 × 2`, `2025-12-20 < 2025-12-30`), finding, column, file and row |
| Clean employee data | change row | original text, woven arrow, formatted text (spaces made visible) | original / formatted in mono, rule, row |
| Compare two files | cell change, added / removed / modified record | old and new records meet at the key and part into old and new values | both files' values, field, rows |
| Month-to-month changes | monthly change row | two month posts; present in both, new, or missing | previous / current values per file, difference, suggested check for a missing record |
| Merge files | merged row, duplicate | one thread per source file, the row's own source woven into the combined set | file and source row, rows from this file / total |
| Attendance audit | finding with the day's punches | the day on a time line from check-in to check-out with the shift marked; an open end when one is missing | punches, shift, recorded time, minutes, file |
| Leave reconciliation | attendance during leave row | the approved leave interval and the attendance day crossing it | leave interval and type, attendance date, both files |
| Payroll pre-check | period change row, unexpected change, overtime | the amount leaves its previous level and settles at the current one (the rise or fall grows with the change) | previous / current SAR, signed difference, change %, threshold |
| Contract expiry | contract row | days remaining on the 30 / 60 / 90 day horizon; an ended contract at the start in the exception colour | end date, days, status, reference date |
| Document expiry | document row | the expiry date against the reference date line | expiry, status, document type, reference date |
| Department report | group row | the department's records gathered into one strand | records, share of all records, fields with blanks |

## 5. Interaction

- **Decision preview (Employee review).** Under the values, five threads per source cross; the bundle of
  the value the picked answer carries glides on to it (580 ms smoothstep, then it keeps rippling) and the
  others fall away and fade. Nothing is chosen in advance: until an answer is picked each bundle rests on
  its own side and the value side says "No value chosen yet". "Both are right" carries no source value and
  says so; a typed correction shows the typed value. HRFlow's own answers, validation, proposed-correction
  workflow and history are unchanged.
- **Seal.** The diamond, then the tick, appear only after the store has recorded the decision (a new case
  version): in the decision box when the case stays (a proposed correction), in the saved notice when the
  review moves on. A refused save (stale version, missing reason) shows no seal.
- **Evidence contract.** Hover or focus shows the lead and the first two facts; click or Enter pins the
  full record with the labelled suggestion and action. Below, above, leading and trailing are tried with a
  10 px gutter and refused if they cover the anchor or anything protected (tables, values, headings,
  warnings, navigation, controls, charts). A pinned record with no safe place goes to the window's bottom
  details panel (layout-owned, at most 34 % of the height, scrolling inside); the anchor is scrolled back
  into view. A hover summary never moves the layout. Escape closes the record and gives the focus back.

## 6. Screens

| Screen | Selvedge composition, from real data |
| --- | --- |
| Shell | Rail with groups ending in thin rules, the selected row's darker field and its own trailing woven mark (mirrored in Arabic), 42 px rows and 23 px glyphs, inbox count, collapse; chrome bar; page footer; the bottom details panel. |
| Dashboard | Date eyeline, the job as title, the living reconciliation flow on its faint ground, legend, value cells, priorities, activity. |
| Inbox | Queue index, views, search, roster with the whole selected row tinted, group headings by kind of job when more than one kind is listed, the case pane headed in the category colour. |
| Compare files | Files: each source a manifest line with its colour edge and its file name in a mono run; "Column alignment" (column names and their purpose together) open until confirmed, folded once confirmed. Matching: manifest, woven bridge, match state. |
| Employee review | Eyeline, the name in Georgia, value columns topped by each source's thread, the difference strip, the decision preview, the decision box, the seal. |
| Monthly closing | Overview: joined stages, the current one with a leading key rule on a neutral track, completed stages woven, the count over "of 4 checks complete", blocking cases, closing balance. Checks: flat sections, severity knots, a findings ledger. Case review: eyeline, record serif, decision box with the key edge, flat facts. |
| Tools | Directory of four families and twelve emblems; each desk: source book beside the proof desk (plate, result strip, result table with the chosen row edged in the tool colour; the toolbar wraps when narrow). |
| Export | Preparation dialog: paper surface with the key top edge, eyeline, serif title, report head (file and real row count), key-value rows of the run, format, tables, report language; completion as the saved notice with "Open folder". |
| Settings | Finish shelf, appearance preview on a real open case, motion and stars rows. |

## 7. Remaining differences

- No fictional office or person: the rail shows the job in hand and the optional reviewer label.
- Digits stay Western (0-9) in Arabic, as in the rest of HRFlow and the source sheets (the prototype writes
  Arabic-Indic digits in some Arabic labels).
- Amounts are labelled SAR; values are never converted.
- The desk keeps HRFlow's run bar (Workflows, Options, Run) and its four result figures as a slim strip
  under the plate; the prototype's sample-workbook bar is not reproduced (the desks run real files).
- Compare files keeps HRFlow's stages (Overview, Files, Match, Review, Finish) and the source details
  (owner, coverage, export date, preview, replace, remove); the prototype's single compare page is their
  composition, not a replacement for them.
- Employee review keeps HRFlow's answers ("correct the other source", "both are right", "keep it open").
- Page transitions use HRFlow's slide-in; the prototype's view-transition morphs between pages are not
  reproduced.
- Inbox group headings appear only when more than one kind of job is listed (with one kind, the queue
  index above already names it).

## 8. Verification (2026-11-28)

- Engine and exports unchanged: reconciliation validation 54/54, QA checks all PASS, export checks 286/286,
  payroll closing 26/26, attendance closing 16/16.
- Tests: the full suite (count in the commit message of the build), including the twelve end-to-end desk
  runs (`tests/ui/test_desks_e2e.py`: import through the file cards, configure, run, the plate and evidence
  carry the engine's values and the real file name, export, the same record in the workbook), the decision
  preview and seal (`test_decision_preview.py`), the evidence contract (`test_evidence_placement.py`) and
  the plates, inbox headings and slow-frame mode.
- Galleries: every page and all twelve desks in English and Arabic, dark and light: 0 layout problems.

## 9. Real Windows desktop check

`qa/ux/selvedge_desktop_check.py en|ar OUT_DIR [quick]` runs the branch build in a real window (Windows
platform plugin, native fonts, system scaling) with an isolated `HRFLOW_HOME` and synthetic files only. The
window opens without taking the keyboard focus and nothing on the desktop is clicked: hover, clicks and
keys go to HRFlow's own widgets. Measured on the development PC (i5-14400F, LC27G7xT 1920 x 1080), pinned
to the performance cores as a foreground app is, plus the efficiency cores as a low-end proxy:

| Check | 100 % (English) | 125 % (Arabic) |
| --- | --- | --- |
| Dashboard loom, Full motion | 37 fps, frame 27 ms (p95 29), longest loop pause 21-27 ms | 33 fps, frame 27 ms (p95 33) |
| Same, efficiency cores | about 12 fps (slow-frame mode), longest pause 66 ms | about 11 fps |
| Reduced / Off motion | no repaint, 1-3 % of one core | no repaint, 2-4 % of one core |
| Decision preview glide | 27 ms frames, longest pause 12 ms; the chosen value shown | same |
| Background tool run (payroll) | longest loop pause 52-71 ms | 67 ms |
| Large result (3,948 rows) | top to bottom and back in about 124 ms | 123 ms |
| Window sizes 1080 x 660 to 1920 x 1040 | 0 layout problems | 0 layout problems |
| Six finishes x dark/light | 37 fps, 0 layout problems | 32-37 fps, 0 layout problems |
| Export dialog | inside the screen, over its window | same |
| Focus chain / unnamed buttons | 15 distinct Tab stops / 0 | 15 / 0 |
| Pinned plate evidence | docked at the bottom, Escape closes it | same |

Memory: about 220 MB after start, about 480-520 MB after two jobs, a payroll run and a 3,948-row
attendance run in one session (the check keeps every result open).

The first real-window runs found what the off-screen tests could not: the loom repainted the page behind
it and the star fields repainted their bars on every frame (11 fps, 194 ms pauses). Both now paint
opaquely, the still layers are cached and the frame clock is paced by the measured paint cost.

## 10. Limits

- Synthetic mouse moves are not delivered to a window that was never activated, so hover in the real
  window was not exercised by the script; hover, pin and Escape are covered by the automated tests and
  the click/Escape path was exercised in the real window.
- One isolated 378 ms pause was seen once in the Arabic 125 % run (likely a garbage collection pass of the
  GUI-thread collector); the later English runs did not show it, and the Arabic run was not repeated after
  the final slow-frame change.
- Screen-reader output was not checked (accessible names were: no visible button without one).
- The check ran on the development PC only; other GPUs, drivers and scaling factors were not measured.
- The prototype keeps evolving with Astra; later revisions need the same comparison.
