# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses semantic versioning.

## [Unreleased] - development version 1.3.0.dev6 (branch `integration/webengine-host`)

### Web screens: Astra's Selvedge frontend in Qt WebEngine (1.3.0.dev6)

- The app starts Astra's frontend (revision `selvedge-caca2bb28f2a9c01`, 11 files pinned by her
  `frontend.sha256`) in Qt WebEngine on HRFlow's own engine; `HRFlow.exe --classic` starts the native
  screens on the same settings, history and operations store (the rollback), and they also start on their
  own if the web screens cannot (the reason goes to the local log).
- Frontend contract revision 1.3 (wire level 1.2): comparison sheet, encoding and editable column choices;
  stored comparisons and closings chosen by id; monthly closing creation, file intake, columns and run;
  closing cases in the employee review; the export action with outdated previews dropped and late export
  cancels reported truthfully; job scope; dashboard priorities, activity and operator label from stored
  data only. See `docs/integration/FRONTEND_CONTRACT.md`.
- Security: the engine runs with its normal renderer sandbox (inherited weakening variables are dropped),
  only the manifest's files with their delivered bytes are served, engine messages reach the page without
  paths, every request outside the app's private scheme is blocked.
- Fixed (native and web): a duplicate payroll record's message showed "{first_row}" instead of the row.
- No engine, calculation or stored-data format change.

## Earlier in this development line (1.3.0.dev5, branch `feature/ux-calm-ledger`)

### Selvedge completed against the final references (1.3.0.dev5)

Built against `HRFlow-Selvedge-Studio (1).html` and `HRFlow-Selvedge-Design-Handoff.html`; see
`docs/ux/SELVEDGE_IMPLEMENTATION.md`. No engine, calculation or stored-data change.

- Twelve individual tool plates, each with its own prototype geometry, drawing the selected record of the
  tool's real result (or finding), with the record detail (paired values, date, rule, source) and the
  evidence popover reading the same record. Records with no shape of their own are told in words.
- Tool desks in the handoff composition: source book (file tabs, file card, column mapping open while
  setting up and folded once results exist, options) beside the proof desk (plate, result strip, result
  table with the chosen row tinted and edged in the tool colour); errors and items to review still open first.
- Employee review: the woven decision preview (bundles glide to the value the chosen answer carries,
  nothing chosen in advance) and the confirmation seal, shown only after the store recorded the decision.
- Evidence placement contract: compact hover, full pinned record, safe placements tried in order, and a
  layout-owned bottom details panel when no place is safe; Escape closes a pinned record in the main window.
- Handoff refinements: rail (trailing woven mark, group rules, 42 px rows, 23 px glyphs), inbox (tinted
  selected row, category-coloured case pane, group headings by kind), Compare files sources (source
  edges, column alignment disclosure), Monthly closing (joined stages, current-stage rule, neutral tracks).
- Secondary screens in the Selvedge vocabulary: closing checks, closing case review, export preparation,
  validation banners and message boxes.
- Performance: opaque weaves, cached still layers, a frame clock paced by the measured paint cost.
- Fixes: a pending Inbox search no longer reloads after the window closed the store (b803351).
- Tests: twelve end-to-end desk runs (import, configure, process, inspect, export), decision preview and
  seal, evidence placement, inbox headings; `qa/ux/selvedge_desks.py`, `qa/ux/selvedge_desktop_check.py`.

### Selvedge / النسيج design in the real application (1.3.0.dev4)

The owner-approved Selvedge prototype (`HRFlow-Selvedge-Studio.html`) is reproduced on the existing
PySide6 engine; see `docs/ux/SELVEDGE_IMPLEMENTATION.md`. No engine, calculation or stored-data change.

- Six finishes (Selvedge, Obsidian, Sapphire, Amethyst, Emerald, Copper), each dark and light, with the
  prototype's colours; Georgia / Traditional Arabic titles, Segoe UI text, Consolas IDs.
- The Selvedge rail (groups, gliding woven thread, the job in hand, the local card), chrome bar with stars and
  the language and light/dark switches, page footer; Employee review and Tools are pages of their own.
- Dashboard: a living woven reconciliation flow drawn from the job's real sources, stages and open cases, with
  legend, value cells, review priorities and activity. Every figure comes from one place
  (`operations.summary`), and money from the engine's own Decimal differences.
- Inbox queue index and roster; Employee review with value columns, the difference strip and a decision box;
  Monthly closing as a period loom whose steps follow the job's real state; Settings with the finish shelf,
  appearance preview, interaction motion (Full / Reduced / Off) and workspace stars (Soft / Static / Off).
- Tools directory (four families, twelve emblems) and tool desks with their emblem, description and a woven
  plate of the selected finding; evidence popovers (hover, pin, Escape, keyboard) on threads, cells and rows.
- New settings `finish`, `motion`, `stars` (older settings files keep working: `reduce_motion` maps to motion).
- Tests: `tests/ui/test_selvedge.py` (figures, ripple, probes, stars, popovers, six finishes, plates, screens);
  UI tests updated for the new navigation. Gallery: `qa/ux/selvedge_gallery.py`.

### Interrupted motion and one main button (1.3.0.dev3)

Fixes found with motion switched on (the default); each has a test that failed before the fix.

- Saving or skipping a case while the glide to its reason was still moving no longer scrolls the next
  case away from its name and values.
- The sidebar marker stays on its item when the menu folds or the window resizes during its glide.
- Reduced-motion and instant changes stop the animation already under way: a reset progress bar stays at
  0, and a page shown again mid-entrance lands where its layout puts it.
- Monthly closing Checks shows one main button: Run until the results are current, then the way on to
  the review.
- Test: an accepted closing correction keeps the reason given with its proposal.

### Reference-driven visual refinement (1.3.0.dev2)

Studied Linear, the Windows (Fluent) design guidance, PowerToys, Plane and QFluentWidgets; see
`docs/ux/REFERENCE_REFINEMENT.md`. No code, assets or fonts were copied and no dependency was added.

- Warm, low-chroma greys; the sidebar a step quieter than the work area; hairlines (`line`) separate rows and
  groups while control outlines (`stroke`) stay findable.
- One accent, filled only on the main button and on selection marks; counts, filters and tags are neutral.
  Accent text and icons use a lighter shade in the dark theme (contrast 7.4:1 instead of 3.3:1).
- Type: body 16 px (Settings > Text size 115% gives the earlier 18 px), semibold titles, Fluent corners
  (6 px controls, 8 px containers, 4 px tags), compact buttons and fields, air between icon and words.
- Today: the page name instead of a greeting; jobs, cases and new work each one bordered group of rows.
- Inbox: 40 px rows; the case facts as label / value pairs. Review: a colour dot before each source instead
  of a coloured bar, quieter values, the "One at a time / List" switch on the stage tab row.
- Settings: PowerToys-style headed groups of rows (name and description at the start, control at the end).
- Status shown as an icon and a word, not a filled pill; flat cards (no shadow, gradient or tinted icon
  tiles); flat chart bars.
- Motion: no counting figures and no staggered cascades; new content arrives as one short fade.
- Fixes: a button's icon follows it when it changes between primary and plain (it vanished in the light
  theme); "300 MB" reads left to right in Arabic; "1 case" instead of "1 cases".
- Removed: the greeting, the shadow and glow painting helpers, unused tokens and strings.

### Calm Ledger redesign and polish (1.3.0.dev1)

- Phase 0 trust fixes and the nine Calm Ledger work packages: one type scale, one decision pattern, employee
  names kept locally (optional, cleared in Settings), reviewer-named source to correct for wage-rule differences.
- Fixes from the live hands-on test: the year of a month is shown; every case opens at its name and values and
  the action bar keeps the employee and the Critical tag in sight; "Save proposal" for a proposed correction;
  a follow-up keeps the case on screen; no page scrolls sideways; name search in the case list; no name
  fingerprints shown; exports keep the proposal's reason; counted nouns instead of "(s)"; Friday–Saturday
  weekend; menus and tables in the interface font; file pickers open in the last folder.
- Python's garbage collector runs on the GUI thread only, so a background export can never free Qt objects.
- Unused functions, classes and constants removed.

## Earlier development version 1.3.0.dev0 (branch `feature/hrflow-reconcile`)

### Changed (design reset, concept A — in progress)

- New look across the app: near-black or warm-white ground, one violet accent, larger text (12.5 pt body),
  stronger secondary text and control borders, flat cards, no gradients or shadows, 48 px buttons.
- Sidebar: plain line icons and labels, a quiet filled row for the current page, one count on Inbox (everything
  waiting, the same number Today shows). The top bar is gone; search stays on Ctrl+K.
- Today: the date, a greeting, the work in progress with one Continue button, the first three cases waiting,
  and three plain rows to start new work. Figures and charts of file checks are folded under "Earlier file checks".
- Review (one at a time): the employee, the issue in one line, the key values and the answers. No answer is
  chosen in advance and "Save and go to next" stays off until one is picked. Where each value comes from, the
  note, follow-up and history are under "Details" / "Add a note"; the queue of cases opens from "All cases".
- Review now matches the approved Arabic board: the employee's name (read from the loaded file, never stored)
  and number, one summary line, the key values, short answers ("Correct {file}", "Keep it open"), Skip and
  Save. One "Details" fold, closed by default, holds what HRFlow noticed, sources and rows, every value of the
  employee in each file, the note, follow-up and history. "More" and "Employee list" sit above the case.
- Inbox: search and filters open on request; the list shows issue, employee, field and operation, the rest is in
  the side panel. Files step: the intro paragraph is gone; file fingerprint, time and path moved to a tooltip.
- Not yet redesigned: the Files/Match/Finish steps' layout, Monthly closing layout, single-file tools, Settings.
- IBM Plex Sans and IBM Plex Sans Arabic (SIL Open Font License, licence text included) are bundled in
  `resources/fonts` and loaded at start; nothing is downloaded at run time.

HRFlow Reconcile and the Operations Inbox. Not released. See `docs/operations/` (Part 2 of each document),
`docs/operations/TEST_MATRIX.md`, `docs/operations/EVIDENCE_GALLERY.md` and
`docs/research/SAUDI_HR_OPERATIONAL_OPPORTUNITIES.md`.

### Changed (simpler screens, from the reviewed design canvas)
- **Navigation**: work comes first — Today, Inbox, Compare files, Monthly closing. The single-file tools are
  folded behind "All tools" and open when asked for. The Inbox item shows how many critical cases wait.
  ("Data Reconciliation" is now called "Compare files", "Operations Inbox" is "Inbox", "Monthly Operations"
  is "Monthly closing", the start screen is "Today". Nothing was removed.)
- **Today**: a Continue card names the operation in progress, how many decisions are left, and opens it.
- **Compare files**: the steps (Files, Match, Review, Finish) show a tick when done and Review says how many
  are left to decide. Review opens one case at a time (the table is still there as "List").
- **Files**: each file shows how its columns are read (meaning, column, first values; national IDs masked);
  the mapping controls are under "Change a column".
- **Inbox**: tabs with counts instead of a drop-down; taller rows.
- **Finish**: what is in order is one line; only what still needs someone is listed; the package contents
  sit beside the checklist.

- **Monthly closing**: one set of step buttons with ticks (the second row of steps is gone); Review says how
  many are left; on Finish, what still needs someone is listed first and passed checks fold into one line;
  filters with nothing in them are not listed. ("Resolve" is now "Review", "Closing" is "Finish".)
- **Single-file tools**: "Add a file" / "Choose file…" instead of "Drop" / "Browse"; a sentence under the
  files says what to do next (press Run, then Export).
- **Inbox**: the empty message sits in the middle of the page.
- Screens were captured and checked at 1280 × 720 (a small laptop, or 1920 × 1080 at 150% scaling).
  `docs/operations/evidence/gallery.html` shows the real screens with before/after pairs.

### Added
- **Data Reconciliation**: compare up to six employee files from different systems. Each source is
  described by the user (kind of system, company file or external platform, all employees or some, data-as-of
  date); columns are suggested from English and Arabic headers, checked against the data and confirmed
  before anything is compared.
- **Matching by identifiers only** (employee ID, national / residence ID, a source-specific number shared by
  name). Leading zeros are significant; names never link records; contradicting records are held until a
  *same person* / *different people* decision is recorded.
- **Field comparison with provenance**: presence, status, dates, department, job title, nationality,
  contract dates and pay — pay only between columns given the same meaning. Differences explained by export
  dates or by a "left" status are separated from real ones.
- **Cases and decisions** in the shared case engine: both values valid, investigate, propose a correction
  for a company file or an update for an external platform, accept / reject, register / end a record, keep
  one of two repeated records, defer; follow-up label and due date; recorded wording equivalences.
- **Deliverables**: findings workbook, correction proposals, one action list per source, corrected copies
  of company files (verified cell by cell), unresolved exceptions, decision history, summary PDF, manifest;
  interim and final packages; optional destination layout from a validated Bridge format.
- **Operations Inbox**: one queue for the cases of every operation, with search, filters, follow-up, safe
  batch actions, export and *Open in its operation*.
- Operations database schema v2 (migrates v1 in place): proposal target, kind of conclusion, follow-up
  label, due date.
- QA: `qa/reconcile/` — synthetic 1,000-employee company with an independent ground truth (52 checks),
  benchmarks to 50,000 employees, real-window screenshots (English, Arabic, light); 49 new tests (355 in
  total).
- Self-test: two reconciliation steps (25 in total) — package from three fictional files, and the
  reconciliation and inbox opened in the real window off-screen.

### Changed
- Sidebar: *Operations Inbox* and *Data Reconciliation* above *Monthly Operations*.
- A finding may describe several rows of one file; the Resolution Center's list model and details panel can
  be replaced per kind of operation.
- The installer name and its Windows entry follow the application version, read at build time.

### Not included
- Government Operations Desk, employee lifecycle, audit package builder (not started).
- No release: CI passed on the branch (355 tests, installer check on a clean runner with the self-test at
  25/25), but nobody has used the installed application by hand and no real export was tried.

## [1.2.0-rc.1] - 2026-11-09

HRFlow Operations: monthly payroll and attendance closing. See `docs/operations/`.

### Added
- **Monthly Operations** (sidebar and Dashboard): one operation per month and company — files with
  fingerprints, column mappings, settings, runs, cases, decisions, outputs and packages, stored locally in
  SQLite (schema v1, append-only decisions and audit log).
- **Resolution Center**: every finding becomes a persistent case with a stable ID and a state machine
  (Open, Under review, Correction proposed, Confirmed correct, Accepted for output, Deferred, Correction
  rejected, Closed); item-level corrections (amounts, IDs, fields, kept duplicate record, exclusion,
  punch times), safe batch actions, reasons, reviewer label, full history, stale-click protection.
- **Proposed outputs** from accepted corrections only, record reconciliation, and an output re-check with
  the same engine; issues introduced by corrections become cases.
- **HRFlow Bridge**: versioned destination formats (rename, order, types, date/time/decimal formats,
  constants, defaults, concatenation, value maps, zero padding, unique keys) with validation that never
  rounds or drops, money-role confirmation and xlsx/csv export with read-back.
- **Monthly Closing**: 10 gates from recorded data, verified closing package (proposed file, changes,
  resolved/pending exceptions, audit log CSV, PDF summary, manifest with checksums), outdated-package
  detection and reopen, package history.
- Attendance & leave operations: missing check-in/out corrections (punch log and daily layouts), leave
  reconciliation in the same operation, `Attendance_Corrections.xlsx`.
- Self-test step preparing a complete monthly payroll closing package (23 steps).
- QA: `qa/operations/` independent payroll (26 checks) and attendance (16 checks) validation, 100k-row
  benchmark, real-window screenshots (English, Arabic, light); 33 new tests (306 in total).

### Fixed
- Row selection in right-to-left tables (also the *show source row* jump in Arabic) (OPS-D04).

### Changed
- `payroll_config()` extracted from the payroll runner so outputs are re-checked with the same settings.
- Version 1.2.0.

## [1.1.0-rc.5] - 2026-11-08

Final release gates after the independent review of rc.4. See `docs/qa/QA_REPORT.md`.

### Added
- Payroll *Column check* (inline, block / confirm / info) with confirmation tied to the mapping and file
  layouts; enforced by the payroll run (`err.mapping_blocked`, `err.mapping_unconfirmed`).
- Payroll suggestions: gross total separate from components, components verified on the data, approved
  overtime columns, more English/Arabic header variants.
- Self-test: payroll with column check, malformed CSV refusal, main window driven off-screen.
- QA: independent export validator (286 checks), ground truth for daily layout, Hijri dates and department
  reports by branch / manager, GUI evidence script, rc.4 vs rc.5 benchmark; 50 new tests (273 in total).

### Changed
- CSV import is strict: malformed files are refused with the line to fix (`err.csv_unclosed_quote`,
  `err.csv_bad_quote`, `err.csv_field_count`, `err.csv_merged_records`); valid multi-line text is an
  information notice only (QA-D14, supersedes the rc.4 review notice of QA-D06).

### Fixed
- Payroll mapping safety (QA-D15); saved workflows silently dropping missing columns (QA-D18).
- Arabic PDF crash on Unicode isolate marks (QA-D16); signed numbers / ISO dates reordered in Arabic PDF text
  (QA-D17); column-check redraw (QA-D19); duplicate finding title (QA-D20).

## [1.1.0-rc.4] - 2026-11-08

Real-world QA campaign on rc.3 (synthetic company, independent ground truth). See `docs/qa/`.

### Added
- Attendance: optional *Employee master data* file (expected employees, hire/termination dates,
  `ATTENDANCE_OUTSIDE_EMPLOYMENT`, unknown employees).
- CSV import notice `CSV_MULTILINE_VALUE` for quoted line breaks (unclosed quotes).
- Clear messages `err.folder_not_writable`, `err.file_in_use`, `err.encrypted_workbook`.
- Dashboard tooltips listing the runs behind *Open items* and *Errors*.
- QA toolkit `qa/horizon/` (generator, ground truth, engine/edge/GUI campaigns, reports) and 18 regression
  tests (223 in total).

### Fixed
- Compare / month-to-month: a key duplicated in one file no longer makes the other file's record added/removed
  or the employee "missing" (QA-D02).
- Status / issue columns showed message templates instead of titles in the UI and exports (QA-D03).
- Export hung in folders without write permission (`tempfile.mkstemp` retries on Windows) (QA-D05).
- Payroll change threshold compared a rounded percentage (QA-D01); totals scope stated (QA-D13).
- Table search ignored displayed text (QA-D10); RTL file names reordered (QA-D11); layout rule and blank
  department labels (QA-D12, QA-D04); password-protected workbook message (QA-D08); unclosed CSV quote (QA-D06).

## [1.1.0-rc.3] - 2026-11-08

Simplified design after product-owner feedback on rc.2 (behaviour, rules and reports unchanged).

### Added
- Top bar with search, Settings and a light/dark switch that keeps the current page.
- Elegant Sidebar (`ui/nav.py`): pages grouped by Files, People, Pay & reports; a colour per page;
  a selection band that glides and changes colour; live status pills from the latest run.
- Result cards on every task page (rows checked, errors, to review, warnings; click to filter).
- Dashboard *Recent runs* table with task filter, *Activity* chart with 7/30-day period and hover
  card, *Findings* donut by severity.
- 5 GUI tests (205 in total).

### Changed
- Night Violet theme: near-black surfaces, one violet accent, hairline borders, no table striping.
- Dashboard reduced to title, four stat cards, two charts and one table (hero band, timeline and
  quick-action grid removed).
- Task pages: header actions (Workflows, Options, Run), input files as cards in a row, full-width
  results, options in a closable card; step bar and result banner removed (banner kept for
  incomplete runs).
- Settings and card headings without icon badges; simpler empty states.
- The dashboard is rebuilt when it is next shown, not after every run (35–38 ms instead of
  97–119 ms longest pause when results appear).

### Fixed
- Collapsed sidebar items pushed out of view at small sizes (button minimum width).
- Arabic menu labels aligned to the wrong edge (absolute text alignment).

## [1.1.0-rc.2] - 2026-11-08

Visual redesign of the 1.1 interface (behaviour, rules and reports unchanged).

### Added
- "Midnight Indigo" design system: new dark and light tokens, painted surfaces with soft shadows,
  inner highlights and hover lift (`ui/paint.py`), animated charts (`ui/charts.py`).
- Dashboard centrepiece: hero band, scoped KPI cards with count-up, runs-per-day, issue-type and
  expiry-window charts from local history, attention list, recent-activity timeline, quick actions;
  first-run layout with all tasks and "how it works".
- Motion system: staged entrances, count-up, gliding sidebar selection, page slide-fade, toast and
  palette drop-ins; disabled by Reduce motion. `scripts/record_motion.py` records GIFs and timing.
- History records finding-code counts (codes only, never values) for the issue-type chart.
- 8 GUI/unit tests for the redesign (200 in total).

### Changed
- Sidebar: brand mark, search field with shortcut hint, section label, animated hover.
- Workspaces: branded headers, icon chips, illustrated empty states, eliding file names, softer
  banners, refined tables and controls; settings section icons; deeper command palette.
- Arabic labels that start with a Latin word now lay out right-to-left.

### Fixed
- "1 errors" wording on the dashboard; file details clipped in narrow setup panels.

## [1.1.0] - 2026-11-08 (release candidate 1)

Complete redesign of the user interface. Processing rules, results and report formats are unchanged.

### Added
- Home dashboard built from your own work: *Inspect a file*, *Quick run* for saved workflows,
  runs in the last 7 days, open items, *Needs attention*, *Expiring soon* and *Recent work*
  (reopen = reload the same files and settings and run again). Empty states instead of sample data.
- Recent-work list (`history.json`): file paths, mappings, options and counts only — never cell
  values; can be switched off and cleared in Settings ▸ Privacy.
- Collapsible sidebar with seven task groups; Ctrl+K command palette; shortcuts for open, run,
  export, search, details panel, setup panel and groups.
- Unified workspace per task: step bar (Import → Configure → Run → Review → Export), setup panel,
  central table with Data / Issues / Results / Changes views, issue-type and severity chips, search,
  and a details panel (finding, row or column) with *Show in data* that jumps to the highlighted row.
- Problem cells highlighted in the original data; "rows with issues" filter.
- *Quick run*: choose next month's file, the saved workflow is applied and the task runs.
- Settings: Reduce motion, privacy section, auto-save.
- 7 new GUI tests (navigation and RTL, sidebar, dashboard reopen, quick run, command palette,
  inline missing-input message) and 3 recent-work tests — 192 tests in total.

### Changed
- Fluent/Windows 11-style design system for dark and light themes (tokens, Segoe UI Variable,
  line icons, 100–220 ms animations); Arabic layout mirrored, with file names, IDs and paths kept
  readable inside Arabic text.
- Options split into essential and *Advanced options*; long explanations moved into ⓘ tooltips.
- Plain-language status line (e.g. *Errors: 3 · To review: 12*) instead of long result paragraphs;
  missing inputs are named next to the Run button instead of in a dialog.
- Pre-export review redesigned (format tiles, collapsible files and rules); after export a
  notification offers *Open folder*.
- "Profiles" are now called "saved workflows".
- Task workspaces are built on first use, so start-up stays close to v1.0 (installed copy, same PC:
  warm start 2.2–2.5 s vs 2.0–2.1 s, first start 4.1 s vs 7.0 s) with less memory (~160 MB vs ~194 MB).

### Removed
- The old results page (`ui/results.py`), replaced by the workspace views and details panel.

## [1.0.0] - 2026-11-04

First release.

### Added
- Guided desktop workflow (import → preview → column mapping → options → run → review → export)
  for 12 tasks, English and Arabic (RTL) interface, dark and light themes.
- File import for XLSX/XLSM/XLS/CSV: content-based type detection, multiple sheets and files,
  automatic header-row detection, duplicate/empty header handling, legacy encoding confirmation,
  leading-zero preservation, bounded-memory chunked loading, progress and cancellation.
- File inspection and logical validation (errors / anomalies / business-rule warnings).
- Data cleaning with safe changes, suggestions and unresolved errors, plus a before/after change log.
- Attendance auditing (punch-log and daily layouts, schedules, overnight shifts, holidays, leave).
- Leave reconciliation, payroll pre-check (exact decimals), file comparison (composite keys),
  month-to-month changes, multi-file merging with EN/AR column alignment.
- Contract and document expiration checks (30/60/90/custom days, explicit Hijri support).
- Department reports with sensitive-column protection.
- Pre-export review; Excel (RTL for Arabic), CSV (formula-injection safe) and PDF reports;
  atomic exports that never overwrite source files.
- Saved file profiles with automatic suggestion and structure-change confirmation.
- Privacy-preserving logging, no network access, per-user installer (Inno Setup) with an
  offline self-test (`HRFlow.exe --self-test <folder>`).
- 185 automated tests (unit, integration, security, Hypothesis, pytest-qt), benchmarks for
  1k–100k rows, synthetic example files, user guides in English and Arabic.
