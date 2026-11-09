# HRFlow Desktop

**Offline Windows tool that checks, cleans, compares and reconciles HR spreadsheets** — in English
and Arabic, with no internet connection, no account, no subscription and no AI. Every result
follows fixed, explainable rules and points to the exact file, row and column it came from.

![HRFlow Desktop — home](docs/screenshots/01_dashboard_dark_en.png)
![HRFlow Desktop — issues and details panel](docs/screenshots/04_inspector_en.png)

## The problem

HR teams spend hours scanning Excel exports from attendance devices, payroll and HR systems:
duplicated employees, missing IDs, dates typed three different ways, punches without check-outs,
leave that overlaps attendance, salary changes nobody approved, contracts and Iqamas about to
expire. HRFlow turns those checks into a guided, repeatable workflow:

**import Excel/CSV → confirm columns → run → review issues → export**, all in one workspace per task.

## Features

| Area | What it does |
|---|---|
| File Inspector | Rows/columns, column types, missing values, empty rows, duplicate candidates, invalid dates/numbers/times, leading-zero IDs, ambiguous or mixed date formats. |
| Logical validation | Definite errors (duplicate IDs, end before start, negative hours…), possible anomalies (status inconsistencies, unusual ages, outliers) and configurable business-rule ranges. |
| Data Cleaner | Safe formatting fixes with a full before/after log; suggestions and unresolved errors are reported, never applied silently. Records are never deleted automatically. |
| Attendance | Punch-log or daily files, configurable working days, shifts, per-employee schedules, grace periods, holidays, overnight shifts, duplicates, missing punches, overtime candidates; no-punch days are never assumed to be absences. |
| Leave reconciliation | Duplicate/overlapping leave, leave outside employment, unknown employees, status conflicts, attendance during approved leave. Approval is never assumed. |
| Payroll pre-check | Duplicates, invalid amounts, total ≠ components, unexpected changes vs. previous period, overtime vs. approved overtime, terminated employees on payroll — exact decimal arithmetic, amounts never changed. |
| File comparison | Added/removed/modified records by any (composite) key with old and new values; month-to-month HR change report. |
| File merger | Merge branches/departments/periods/sheets with automatic EN/AR column alignment, source tracking and duplicate/conflict reports. |
| Expiration checks | Contracts and documents (Iqama, passport, work permit, licences…) expired or expiring within 30/60/90 or custom days; Hijri (Umm al-Qura) dates when selected explicitly. |
| Reports | Per-department/branch/manager workbooks with combined and missing-data sheets; sensitive pay/ID columns excluded unless confirmed. |
| Pre-export review & reports | Counts, unresolved issues, files and rules used; Excel (frozen headers, filters, RTL for Arabic), CSV (formula-injection safe), PDF summary. |
| **Monthly Operations** | One operation per month: files imported once and fingerprinted, a **Resolution Center** where every finding becomes a case with proposed corrections, reasons and history, proposed outputs from accepted corrections only, **HRFlow Bridge** destination formats, and a verified **closing package** (payroll and attendance & leave). |
| Saved workflows | Reusable column mappings and options for recurring files; suggested automatically; *Quick run* from Home; never store employee data. |

Interface in **English and Arabic (right-to-left)**, **dark** (default) and **light** Fluent-style
themes, with a home dashboard of your recent work, a collapsible sidebar, Ctrl+K search, a details
panel for every issue and a *Reduce motion* setting. See [what's new in 1.2](docs/RELEASE_NOTES.md).

## Install

Download `HRFlow-Desktop-1.2.0-rc.1-Setup.exe` (release candidate) or `HRFlow-Desktop-1.0.0-Setup.exe` (stable) and run it. It installs for the current user
(no administrator rights), works offline and does not need Python. Windows 10/11 64-bit.
Example files are available from the Start menu (*HRFlow Desktop - Example files*).

> The installer is not code-signed, so Windows SmartScreen may ask for confirmation.

## Documentation

* [User guide (English)](docs/USER_GUIDE_EN.md) · [دليل المستخدم (العربية)](docs/USER_GUIDE_AR.md)
* [Product requirements](docs/PRODUCT_REQUIREMENTS.md) · [Architecture](docs/ARCHITECTURE.md) ·
  [Developer guide](docs/DEVELOPER_GUIDE.md)
* [Security & privacy model](SECURITY.md) · [Test report](docs/TEST_REPORT.md) ·
  [Benchmarks](docs/BENCHMARKS.md) · [Implementation status](docs/IMPLEMENTATION_STATUS.md) ·
  [Changelog](CHANGELOG.md)

## Quality

* 306 automated tests (unit, integration, security, property-based with Hypothesis, GUI with
  pytest-qt) — all passing; Ruff and mypy clean.
* 100,000-row files on two low-end-class CPU cores: import 2–8 s, clean 7 s, compare 1 s,
  attendance audit 5.5 s, UI never blocked more than 47 ms ([details](docs/BENCHMARKS.md)).
* Installer verified (on the development PC and on a fresh GitHub Actions Windows VM): install without
  admin rights → launch → offline self-test → uninstall; 1.0 → 1.1 upgrade in place.

## Build from source

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -e .[dev]
.venv\Scripts\python -m hrflow            # run
.venv\Scripts\python -m pytest            # test
powershell -File scripts\build_windows.ps1   # PyInstaller + Inno Setup installer
```

See the [developer guide](docs/DEVELOPER_GUIDE.md).

## Privacy

All data stays on the computer. No telemetry, analytics, accounts or network calls; logs contain
no employee data; original files are never modified. Example and test data are synthetic.

## License

MIT — see [LICENSE](LICENSE).
