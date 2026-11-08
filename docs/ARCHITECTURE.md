# Architecture

HRFlow Desktop is a **modular monolith**: one Python process with a Qt (PySide6) user interface
and a pure-Python/Polars processing engine. There is no server, database, browser front-end or
network component.

```
┌──────────────────────────── PySide6 UI (hrflow.ui) ────────────────────────────┐
│ MainWindow ─ Sidebar ─ Dashboard · GroupPage ─ TaskPanel (lazy, one per task)   │
│   setup rail: FileSlot · RoleMapper · OptionsForm (essential + advanced)        │
│   centre: Stepper · views (Data/Issues/Results/Changes) · ChipBar · DataTable   │
│     FrameModel / FindingsModel (lazy model/view) · Inspector (details panel)    │
│   PreExportDialog · CommandPalette · Toast · theme/icons/motion design system   │
│   Worker (QRunnable on QThreadPool) ── Progress(callback, cancel_event)         │
└───────────────┬────────────────────────────────────────────────┬───────────────┘
                │ TaskInputs (datasets, column mapping, options) │ TaskResult
┌───────────────▼────────────── Task registry (hrflow.app.tasks) ┴───────────────┐
│ TaskSpec: slots, column roles, options, run() → typed engine config            │
└───────┬───────────┬──────────┬──────────┬──────────┬──────────┬───────────────┘
        ▼           ▼          ▼          ▼          ▼          ▼
  importers   validation   cleaning   comparison  attendance  leave · payroll ·
  (calamine,  (values,     (cleaner)  (compare,   (auditor)   merging · expiration ·
   csv, table  inference,              monthly)               reports/department
   builder)    inspection,
               rules)
        └──────────────── core (models, helpers, roles, progress, errors) ────────┘
                                   │
                         reports (excel, csv, pdf, review, localize) · profiles · history · i18n · utils
```

## Key design decisions

| Decision | Reason |
|---|---|
| **All imported cells are text** (`pl.String`) plus a hidden `__row__` column with the source row number. | Identifiers keep leading zeros; nothing is converted silently; every finding can point to its source row. Typed parsing (dates, numbers, times) is an explicit, reported step. |
| **Engines return `TaskResult`** (inputs, rules, findings, changes, output tables, stats). | One generic UI, review dialog and report writer serve every feature. Findings carry a code + parameters, never final text, so they render in English or Arabic. |
| **Four severities**: error / needs review / rule warning / info. | Matches the requirement to separate definite errors, possible anomalies and configurable business-rule results. |
| **Deterministic rules only** (no AI, no fuzzy matching). | Reproducible and explainable; each finding has a message template documenting the rule. |
| **Exact decimals for money** (`decimal.Decimal`). | Payroll totals, differences and thresholds must not suffer floating-point error. |
| **Ambiguous dates are never guessed.** | Auto mode accepts only unambiguous dates; others are reported until the user picks a format. |
| **Polars** for vectorised checks, **python-calamine** for reading Excel, **xlsxwriter** for writing. | Calamine is fast, reads only values (no macros, no formula evaluation). xlsxwriter's `strings_to_formulas=False` prevents formula injection. |
| **Portable Polars runtime** selected at start-up (`hrflow/__init__.py`). | Runs on CPUs without AVX2 (common on low-cost office PCs); same speed for this workload. |
| **Background workers + cooperative cancellation** (`Progress.update()` raises `Cancelled`). | UI stays responsive; long operations can be cancelled between steps. |
| **Atomic exports** (temp file in destination folder + `os.replace`). | A failed or cancelled export never leaves a broken file or overwrites a good one. |
| **Profiles store structure only** (JSON). | Reusable configuration without ever persisting employee data. |

## Module overview

| Package | Responsibility |
|---|---|
| `hrflow.core` | `Dataset`, `Finding`, `Change`, `TaskResult`, `Severity`; progress/cancellation; column-role synonyms (EN/AR) and auto-mapping; vectorised helpers (duplicates, blanks, keys). |
| `hrflow.importers` | Content sniffing and archive safety checks, CSV encoding detection (BOM / UTF-8 / confirmation for legacy code pages), delimiter sniffing, calamine Excel reader, header-row detection and chunked table building. |
| `hrflow.validation` | Text→value parsers (dates incl. Hijri Umm al-Qura, times incl. ص/م, decimals incl. Arabic-Indic digits), column type inference, file inspection, logical validation rules. |
| `hrflow.cleaning` | Safe formatting changes, suggestions, unresolved errors, change log. |
| `hrflow.comparison` | Key-based comparison (composite keys, duplicate/missing key handling); month-to-month HR classification. |
| `hrflow.merging` | Column alignment (names + roles, EN/AR), merge with source columns, duplicate/conflict reporting. |
| `hrflow.attendance` | Punch-log and daily layouts, day assignment with configurable boundary (overnight shifts), schedules, leave, holidays, rules. |
| `hrflow.leave` | Leave parsing with explicit approval semantics; reconciliation with attendance and master data. |
| `hrflow.payroll` | Payroll input pre-check with Decimal arithmetic. |
| `hrflow.expiration` | Contract and document expiry classification. |
| `hrflow.reports` | Department reports, pre-export review, localisation of result tables, Excel/CSV/PDF writers, export entry point. |
| `hrflow.profiles` | Saved file profiles (JSON) and structure matching. |
| `hrflow.i18n` | English/Arabic catalogs for UI text and finding explanations. |
| `hrflow.ui` | Qt widgets, models over Polars frames, theme (dark/light), workers. |
| `hrflow.app` | Entry point, task registry, installed-app self-test. |

## Data flow of one task

1. `FileSlot` validates the path (`utils.paths`), sniffs the type, and imports in a `Worker`.
   `table_builder` detects the header row, de-duplicates headers and builds a frame in chunks.
2. `suggest_mapping()` proposes columns per role (synonyms, or inferred types for multi-column roles).
3. `run_task()` checks required inputs, converts UI values to a typed config and calls the engine.
4. The engine returns a `TaskResult`; `ResultsView` shows it; `build_review()` summarises it.
5. `export_result()` validates the destination (never an input file), writes atomically, and the
   writers localise result tables while leaving the user's own columns untouched.

## Threading model

Only the worker thread touches the engine. Results travel back through Qt signals (queued to the
GUI thread). Polars releases the GIL for most operations; pure-Python loops yield the GIL every
5 ms, so the event loop keeps running (measured: ≤ 47 ms gaps at 100,000 rows on two efficiency cores).

## User interface (v1.1)

* **Painted components** (`hrflow/ui/paint.py`, `charts.py`): style sheets cannot draw shadows or
  animate, so cards (`Surface`), icon chips, empty-state art and charts paint themselves with
  QPainter — layered gradients, a few translucent shadow rects, no blur or offscreen effects —
  and animate through one `QVariantAnimation` each (`motion.HoverProgress`, `tween`). Charts only
  receive counts from the run history.

* **Design system** (`hrflow/ui/theme.py`, `icons.py`, `motion.py`, `components.py`): colour,
  spacing and type tokens for dark and light themes, exposed to Qt style sheets through semantic
  dynamic properties (`variant`, `role`, `surface`, `tone`) instead of per-widget styles; a small
  line-icon set recoloured per theme and mirrored for right-to-left; 100–220 ms animations that are
  skipped entirely when *Reduce motion* is on.
* **Shell** (`main_window.py`, `nav.py`): top bar (search, settings, light/dark switch), collapsible
  sidebar with the seven task groups (`app/tasks.py::GROUPS`) arranged in three categories — painted
  `NavItem`s with a colour per page, a `NavIndicator` that glides and changes colour, and status pills
  computed from the run history — dashboard (rebuilt when shown), settings, Ctrl+K command palette
  and window-level shortcuts that act on the current task.
* **Workspace** (`task_panel.py`): one `TaskPanel` per task, built the first time the task is opened
  (keeps start-up at ~3 s). Its Workflows / Options / Run buttons sit in the page header; input files
  are cards in a row; result cards, the results table and the `Inspector` follow, with column
  matching and options in a closable card. Tables use `QTableView` with lazy models (`models.py`): `FrameModel` formats only the
  visible block of a Polars frame, highlights cells with findings, and filters/searches with Polars
  expressions; `FindingsModel` filters by severity, finding code and text.
* **Recent work** (`app/history.py`): after each run a `RunRecord` with file paths, sheets, mapping,
  options and counts (never cell values) is appended to `history.json`; the dashboard reads it to show
  recent work, open items and expiry summaries, and can reload and re-run a record.
* **Bidirectional text**: file names, IDs and paths are wrapped in Unicode isolates
  (`utils/text.isolate`) so they stay readable inside Arabic sentences.

