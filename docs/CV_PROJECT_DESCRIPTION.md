# CV project description (English)

## Short version (2–3 lines)

**HRFlow Desktop — offline HR data-quality tool for Windows (Python, PySide6, Polars).**
Designed and built a bilingual (Arabic/English) desktop application that validates, cleans,
compares and reconciles HR Excel/CSV files across 12 guided workflows; shipped as a per-user
Windows installer with 185 automated tests and documented benchmarks up to 100,000 rows.

## Full version

**HRFlow Desktop** — Windows desktop application for HR operations · Personal project, 2026
*Python 3.12, PySide6 (Qt), Polars, python-calamine, xlsxwriter, ReportLab, pytest, Hypothesis,
pytest-qt, Ruff, mypy, PyInstaller, Inno Setup, GitHub Actions*

* Built a fully offline, deterministic tool that replaces manual review of HR spreadsheets:
  file inspection, logical validation, data cleaning, attendance auditing (incl. overnight shifts
  and per-employee schedules), leave reconciliation, payroll pre-checks, key-based file comparison,
  month-to-month change reports, multi-file merging, contract/document expiry tracking and
  department reports.
* Designed a traceable data model: cells imported as text with source-row tracking so identifiers
  keep leading zeros, every finding cites file/row/column, ambiguous dates are never guessed, and
  findings are separated into errors, items needing review and configurable rule warnings.
* Implemented exact `Decimal` arithmetic for payroll checks, explicit approval semantics for leave,
  and safe-change/suggestion separation in cleaning so no record is altered or deleted silently.
* Built a guided Qt interface (import → column mapping → options → run → review → export) with
  Arabic right-to-left and English layouts, dark/light themes, background workers with progress
  and cancellation, saved file profiles and a pre-export review.
* Produced Excel (RTL Arabic sheets, filters, frozen headers), CSV and PDF reports with atomic
  writes and protection against formula injection.
* Hardened security and privacy: content-based file-type detection, zip-bomb and path checks,
  no macro execution or formula evaluation, no network access, no employee data in logs.
* Redesigned the interface in v1.1 as a Fluent-style design system (tokens, semantic style-sheet
  properties, icons, motion with a reduce-motion setting): dashboard from local run history,
  collapsible sidebar, unified workspace with lazy model/view tables and a details panel, full RTL;
  cut start-up from 9.7 s to ~3 s by building workspaces lazily.
* Wrote 192 automated tests (unit, integration, security, property-based, GUI); measured
  performance on 1k–100k-row files on two low-end-class CPU cores (100k-row clean in 6.8 s,
  UI never blocked > 47 ms) and verified the installer end to end (install without admin rights,
  launch, offline self-test, uninstall).

## Keywords

Python · PySide6/Qt · Polars · Data validation · Data quality · ETL · Excel automation · HR
analytics · Arabic localisation (RTL) · pytest · Hypothesis · PyInstaller · Inno Setup · CI/CD
