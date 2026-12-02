# HRFlow 1.3.0.dev6 against the approved Selvedge Studio v8 — investigation and evidence

Status 2026-12-02. Prompted by the owner's rejection of the installed dev6 visuals (the attendance-closing
dashboard screenshot). Nothing was installed, redesigned or changed in Astra's files; the owner's data was
only read (file names and case counts, read-only).

**Verdict: design fidelity to Studio v8 is not achieved.** The installed app runs Astra's delivered
frontend exactly, but that frontend is not a faithful production version of the Studio's screens, and for
monthly closings the backend did not supply the figures the Studio's central visual needs. The tool desks
keep their identities; the operational screens and the shared chrome do not.

## 1. Three different kinds of fidelity

| | What it asks | Result |
|---|---|---|
| Source integrity | Are Astra's delivered files unchanged in the installed app? | **Yes.** The 11 files under `…\HRFlow Desktop\_internal\hrflow\webui\frontend` match her `frontend.sha256` (revision `selvedge-caca2bb28f2a9c01`). |
| Host rendering parity | Does Qt WebEngine render that frontend like Edge? | **Yes.** At most 0.16 % of pixels differ on equivalent data (QUALIFICATION.md §4). |
| **Design fidelity** | Does the application match the approved Studio v8? | **No.** This report: §3 causes, §4 every screen, §6 corrections. |

The first two say only that what Astra delivered arrives intact and renders correctly. They do not say that
what Astra delivered is the Studio design.

## 2. What the installed application actually runs (verified)

- **Entry point:** `HRFlow.exe` → `hrflow.webhost.launch.run()`; the local log records
  `app started version=1.3.0.dev6 screens=web frontend=selvedge-caca2bb28f2a9c01` at every start. The native
  Qt screens start only with `--classic` or when the delivered files fail their check (logged); neither
  happened.
- **Resources:** `index.html` loads `selvedge.css` and nine scripts in this order: `identity.js`, `motion.js`,
  `dashboard.js`, `decision.js`, `palette-widgets.js`, `tool-visuals.js`, `evidence.js`, `screens.js`,
  `app.js`. The host injects Qt's `qwebchannel.js` and HRFlow's `bootstrap.js` (adapter, contract 1.2). Only
  files listed in Astra's manifest, with her bytes, are served; nothing else exists in the bundle's frontend
  folder. **No legacy frontend component is loaded.**
- **Modules initialise:** every route and all twelve desks render (screenshots §7); the adapter attaches;
  evidence popovers, decision previews, plates and the loom render where their data exists.
- **The approved Studio file used:** `HRFlow-Selvedge-Studio (1).html` is no longer in Downloads; the copy at
  `Documents\Codex\2026-11-26\new-chat-4\HRFlow-Selvedge-Studio.html` has SHA-256 `933ebdad…eb5f545`, exactly
  the Studio baseline Astra names in her package.
- **Method:** the Studio file rendered as it is (its own `lang`, `still`, `page` switches; desks opened with
  its own `openInstrument`, `sampleInput`, `sampleResult`), and the installed frontend files in the host of
  the installed commit (`6b95a03`; build `4fc65b4`, same code), both at 1500 × 920, dark Selvedge, motion
  still, Arabic and English. The production side runs on synthetic data equivalent to the owner's: a
  comparison, a payroll closing and an attendance & leave closing built from the same Horizon files as the
  owner's "QA Attendance October 2026" (`qa/horizon/data`). The Studio uses its own fixed sample records, so
  values differ by design; the comparison is of composition, hierarchy, typography and visual components.

## 3. Root causes (verified)

**RC1 — Astra's operational screens are generic, not the Studio compositions (frontend).** For Inbox,
Compare files, Employee review, Monthly closing, Settings and parts of the Dashboard, `screens.js`
(`operational()`) builds the page from the backend's generic view model: `controls(m.filters)` (stacked
label + select pairs), `resultTable(m.results)` (whatever columns arrive), `facts(...)` (key/value lists),
`m.sections` (titled boxes with notes and fields), `m.actions` (a row of buttons). The Studio screens are
bespoke compositions (editorial headers, ledgers with groups and accent rails, selected-case panels, match
sheets, woven stage strips, closing balances). Astra's own `INTEGRATION.md` states that the Studio and
production differ and that "owner approval of these differences is outstanding".

**RC2 — Monthly closings lose the living weave (backend data + frontend + design).** `screens.js` draws the
loom only when `cleared` and `unresolved` are whole numbers, otherwise the note "No reconciliation totals
available". The backend sends those only for comparisons (they count matched employees, which a closing
does not have). The Studio v8 file contains a dashboard for a comparison only; it has no design state for a
payroll or attendance closing. HRFlow's own native Selvedge dashboard does have one (a weave of the source
files whose endpoints count decided and open cases, with a "Checks" stage), but the web contract never
carried those figures. **Backend fixed in 1.4** (`data.flow`, `data.kpis`); Astra must draw the weave from
`data.flow` for every kind of job, and the design owner should confirm the closing labels.

**RC3 — Data the screens show was raw or missing (backend; fixed in 1.4).** The priorities' Field column
sent a closing case's raw column header ("Employee ID", "Shift Start" from English source files) on an Arabic
screen → `fieldLabel` (the mapped role's name in the user's language). A closing's value cells were reduced
to "Open cases" → the native three cells (Decided of all, Awaiting a decision, pay changes). Also added:
period label, inbox count for the rail badge, inbox categories, previous-case cursor, compare row counts and
column alignment, closing progress and blocking cases (FRONTEND_CONTRACT.md §0, revision 1.4).

**RC4 — Frontend defects visible in the owner's screenshot.** File names are not direction-isolated, so in
Arabic `02_attendance_punches_2026-10.xlsx` displays as `attendance_punches_2026-10.xlsx_02`; the activity
section shows source registers although `data.activity` exists since 1.3; the reviewer identity is not drawn
although `data.operator` exists since 1.3; the closing's five stages wrap onto two rows; desks show four equal
primary buttons.

**Host:** no discrepancy is caused by the host or packaging (§1, row 2).

## 4. Screen by screen

Owner: **F** = Astra's frontend, **B** = backend data/contract (✓ = provided in 1.4), **D** = a design
decision for Astra and the design owner (the Studio has no answer), **S** = Studio-only prototype element
with no HRFlow feature behind it.

### 4.1 Shared chrome (every screen)

| Element | Studio v8 | Installed | Owner | Correction |
|---|---|---|---|---|
| Top bar | "Selvedge / Page" breadcrumb; English/العربية and Light/Dark switches on the right | the job's name, nothing else | F | Breadcrumb and the two switches (they map to `savePreferences` locale/appearance) |
| Page header | small kicker line (month or date) above a large serif title; primary action on the opposite side | serif title only ("Dashboard", "Inbox"…) | F (B✓ `periodLabel`) | Kicker + title + primary action per screen, as the Studio |
| Rail identity | "Riyadh office / Payroll operations" block | job name and kind | D | HRFlow has no office or team data; keep the job and kind, styled as the Studio block |
| Rail badge | Inbox count | none | F (B✓ `nav.inbox`) | Draw `nav.inbox` |
| Rail foot | reviewer avatar, name and role above Collapse | Collapse only | F (B: `data.operator.label` since 1.3) | Draw the label when set; never a name when `null` |
| Footer | "Local workspace · month" rule | none | F | As the Studio |

### 4.2 Dashboard

Evidence: `sheet_dashboard_attendance_*`, `sheet_dashboard_payroll_*`, `sheet_dashboard_reconcile_*`.

| Element | Studio v8 | Installed — comparison | Installed — payroll / attendance closing | Owner | Correction |
|---|---|---|---|---|---|
| Living weave | three bands of threads, open threads in the key colour, cleared/open totals at the end | drawn | **absent**: "No reconciliation totals available" | B✓ + F + D | Draw the weave from `data.flow` for every job (bands, thread counts, open threads, stage labels, endpoint words); design owner confirms "decided / open cases" and "Checks" for closings |
| Weave legend | Employees · Payroll · Attendance · Exceptions; "Endpoints count employees" | absent | absent | F (B✓ `flow.legend`, `endpointsNote`) | Draw the legend row |
| Value cells | Cleared for closing **235** *of 240* · Awaiting a decision **5** · Open payroll variance **700 SAR** | Cleared 3 · Open cases 8 · Variance 500 SAR (no "of") | **one cell**: Open cases | B✓ + F | 1.4 sends the three native cells with `detail` ("of N"); draw `detail` small after the number |
| Priorities | name (bold) + EMP number, accent rail, localized field, difference in the accent colour, "All cases" link | employee numbers only, plain amounts | raw English column headers on Arabic screens, "—" in every difference cell, numbers for names | B✓ + F | Use `fieldLabel`; for jobs without amounts show `issue` and `day` instead of an empty Difference column; accent rail and colour; "All cases" → inbox |
| Activity | timeline: time · event · file | source registers in its place | source registers in its place | F (B: `data.activity` since 1.3) | Draw `data.activity`; move source registers elsewhere or drop them |
| Header | date kicker, "The November register", "Review next case" | "Dashboard" + operation select | same | F (B✓ `periodLabel`) | Editorial header; operation picker as a quiet control; primary action to the next case |
| File names (Arabic) | — | — | reversed: `…xlsx_02` | F | Wrap file names in `<bdi dir="ltr">` |

### 4.3 Inbox

Evidence: `sheet_inbox_*`.

| Element | Studio v8 | Installed | Owner | Correction |
|---|---|---|---|---|
| Summary line | "Payroll differences 3 open · Attendance differences 2 open" with diamonds | none | F (B✓ `data.categories`) | Draw from `data.categories` |
| Tool bar | Open / Reviewed / All tabs with counts, search box, sort select | four stacked label + select controls and an "Apply filters" link | F (B: `filters`, `data.counts`) | Tabs from `data.counts`; search and the other filters in one bar |
| Ledger | groups ("Payroll checks · 3 · Largest difference first"), name + number + department, field, source value, difference in accent, "◇ Review" | one flat table of 8 technical columns (operation, updated time, case ID) | F + B | Group rows by `group` (B✓); show employee, field, difference, decision; operation/time/case belong in the facts panel |
| Selected case | panel: name, field, large difference, values per source, "Review case" | key/value list | F | Studio panel; values come from the case's facts |
| Names | employee names | "Row 84", "Employee 000214" when no name is stored | B | Names appear when the job stored them (the owner's data has them); unchanged |

### 4.4 Compare files

Evidence: `sheet_compare_*`.

| Element | Studio v8 | Installed | Owner | Correction |
|---|---|---|---|---|
| Match sheet | each source: accent rail, label, monospace file name, row count; intake ribbon; "Sources ready" status with explanation and primary "Compare records" | source list without rows or rails, one-line status | F (B✓ `sources[].name`, `rows`) | Studio match sheet for 2–4 sources |
| Results | — (before matching) | a Measure/Count table | F | Show the counts as the Studio's statistic cells after matching |
| Column alignment | collapsible table: source column / other column / field role, monospace | ~20 select fields per source (editable form) | F + B✓ (`data.alignment`) | Read view from `data.alignment`; the editable form opens on demand |
| Source picker | select in the header | none | F (B: `data.operations` since 1.3) | Picker from `data.operations` |

### 4.5 Employee review

Evidence: `sheet_review_*`.

| Element | Studio v8 | Installed | Owner | Correction |
|---|---|---|---|---|
| Navigation | "Back to inbox", Previous · 1 / 5 · Next | "Next page" link at the bottom | F (B✓ `previousCursor`; `data.position`, `data.open`) | Studio navigation strip |
| Heading | EMP number · department kicker, large serif name | "Employee review" title, the number as a section bar, the case ID | F (B: department is not stored with cases) | Serif name from `review.name`; kicker with the number |
| Field strip | "Housing allowance — Open" with accent underline | stacked "Critical" and finding bars with sentences | F | Studio strip; the critical note as a tag |
| Source values | diamond-marked labels, monospace file names, the difference line "400 SAR below the source register", "+ Source rows" | values without the difference line or source rows | F (B: values and evidence exist) | Difference line and expander |
| Decision box | "Select the value to carry into closing", radio rows with values, primary button inside | radios without values, a separate Answer select, a long help paragraph, Save outside the box | F | HRFlow's answers in the box (Astra's §8 item 1); Save inside |

### 4.6 Monthly closing

Evidence: `sheet_closing_*` (after the checks ran).

| Element | Studio v8 | Installed | Owner | Correction |
|---|---|---|---|---|
| Period status | "Awaiting review" serif headline, "2 of 4 checks complete" | one status sentence | F (B✓ `progress`) | Headline + "N of M" |
| Stages | 4 woven bars, done ones ticked, the current one in the accent colour | 5 woven bars (passed in the secondary colour, the current one in the accent colour with its blocking reason); the fifth (Finish) wraps to a second row | F + D | HRFlow has five stages (Files, Checks, Review, Output, Finish) — the native page has them too; lay out five in one row, or the design owner merges Output into Finish |
| Cases blocking closing | ledger: name, field, difference | absent: the full checklist table (check, result, details) and a "View closing cases" link | F (B✓ `blocking`) | Ledger from `data.blocking.cases`; the checklist moves behind the stages' evidence |
| Closing balance | Cleared records 235 of 240, variance, primary "Review open cases" | key/value list (Open cases, Critical open, Corrections waiting, Closing state) | F | Studio panel |
| Due date | "Due 30 November" | — | D | HRFlow stores no due date; omit or use the period end with the design owner's agreement |
| Set-up forms | — | files table and column forms on the same page | F + D | A separate set-up stage (Astra's §8 item 2) |

### 4.7 Tools directory

| Element | Studio v8 | Installed | Owner | Correction |
|---|---|---|---|---|
| Rows | emblem, title, short identity line ("Column profile", "Rule findings", "Punch chronology"…) | emblem, title, full description (rows twice as tall, list runs below the fold) | F | Use the identity lines (they are in Astra's own files) |
| Header | kicker "Riyadh office · Payroll workspace", "Export discrepancy report" | title only | F / S | Kicker; the export button is a Studio-only feature |

### 4.8 Settings

| Element | Studio v8 | Installed | Owner | Correction |
|---|---|---|---|---|
| Rows | each setting: title + description, control on the right, rules between rows | bare label + select pairs | F | Studio rows |
| Preview | "Appearance preview" panel: sample person, woven preview, values, legend | none | F | Studio panel (sample text as in the Studio) |
| Saving | applies on change | "Save settings" button | F | Save on change (the backend accepts `savePreferences` at any time) |
| Finish tiles | check mark on the chosen finish | outline only | F | Check mark |

### 4.9 The twelve tool desks

Evidence: `sheet_desk_<tool>_*`, `contact_desks_1_en.png`, `contact_desks_2_en.png`.

All twelve keep their identity: family kicker, emblem, title, description, input-file tabs, the tool's plate
(signed difference, chronology, horizon, intersections, keyed differences, formatting proof…), value pair and
ledger. Differences common to all:

| Element | Studio v8 | Installed | Owner | Correction |
|---|---|---|---|---|
| Action bar | one quiet control ("Reset example") | Choose file, Apply columns, Run, Export as four equal primary buttons | F | One primary action at a time (Run, then Export); the others secondary |
| Result title | identity title ("Formatting proofs", "Keyed differences", "Movement between registers", "Source register", "Basic salary comparison") | engine titles ("Change log", "Changed values", "Monthly changes", "Merged data", "Period comparison") | F | Use the identity titles from Astra's files for the panel heading |
| Ledger | 3 curated columns | all engine columns (8–11) | D | Choose the curated columns per tool; the rest in the evidence popover |
| Sample bar | "Fictional workbook example" | — | S | Studio-only |
| Department plate | "3 records" | "1 records" (the first row is "(blank)") | F | Plural with `Intl.PluralRules`; select the first named group |

## 5. Backend: what 1.4 provides, and what does not exist to provide

Provided now (FRONTEND_CONTRACT.md §0, tests `tests/webhost/test_contract14.py`): `data.flow` and
`data.kpis` for every job; `fieldLabel` and `day` on priorities; `periodLabel`; `nav.inbox`;
`data.categories` and row `group` in the inbox; `previousCursor` in the review; `sources[].name/rows` and
`data.alignment` in Compare files; `data.progress` and `data.blocking` in the closing; the dashboard's three
metric cells follow the native rule (for a closing: Decided of all, Awaiting a decision, pay changes).

Not provided, because HRFlow holds no such data (showing it would mean inventing it): an office or team
name, a reviewer's name or role unless the user types a label in Settings, an employee's department on a
case, a closing due date, Studio's sample records. Studio-only controls ("Export discrepancy report",
"Fictional workbook example", "Reset example") have no HRFlow feature behind them.

## 6. Corrections for Astra, in order

1. **Dashboard weave for every job** from `data.flow` (bands with their thread counts, `openThreads`, the four
   stage labels, the endpoint words); keep `cleared`/`unresolved` for comparisons only. Legend row with
   `flow.legend` and `flow.endpointsNote`.
2. **Dashboard cells and lists:** the three `metrics` with `detail`; priorities with `fieldLabel`, and `issue`
   + `day` when there is no amount; draw `data.activity` in the Activity position; the editorial header with
   `periodLabel` and a "Review next case" primary action.
3. **Shared chrome:** breadcrumb, language/appearance switches, kicker + title + primary action per screen,
   rail badge (`nav.inbox`), reviewer label (`data.operator.label`, nothing when `null`), footer.
4. **Inbox composition:** summary line (`data.categories`), tabs/search/sort bar, grouped ledger (`group`),
   selected-case panel; technical columns move to the facts.
5. **Employee review composition:** Back/Previous/Next strip (`previousCursor`, `nextCursor`, `position`,
   `open`), serif name, field strip, difference line, source rows, HRFlow's answers inside the decision box.
6. **Monthly closing composition:** period status + "N of M" (`progress`), five-stage strip without wrapping,
   Cases blocking closing (`blocking`), Closing balance panel; set-up forms in their own stage.
7. **Compare files composition:** match sheet with rows (`sources[].rows`), status + primary action, Column
   alignment from `data.alignment`, source picker (`data.operations`).
8. **Settings composition:** described rows, preview panel, apply on change, check mark on the finish.
9. **Desks:** one primary action at a time, identity result titles, curated ledger columns, plural for
   records.
10. **Arabic:** isolate every file name, number-with-unit and identifier with `<bdi>` (the reversed
    `…xlsx_02` in the owner's screenshot).
11. **Design decisions to settle with the owner:** the closing dashboard labels (decided/open cases,
    "Checks"), five closing stages against the Studio's four, the rail identity block without an office name,
    the due date.

When these are implemented, the same capture tools (`qa/integration/studio_capture.py`,
`production_capture.py`, `design_sheets.py`) produce the new side-by-side sheets for acceptance.

## 7. Evidence

`design/studio/` (39 Studio renders), `design/prod/` (the installed frontend on equivalent data: 21 states ×
2 languages), `design/sheets/` (42 side-by-side sheets, Studio left, installed right), and the owner's own
screenshot reproduced on synthetic data (`prod_dashboard_attendance_ar.png`).
