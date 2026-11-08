# Product Requirements — HRFlow Desktop

## Purpose

HR employees process exports from HR, attendance and payroll systems in Excel. Reviewing
thousands of rows by hand is slow and error-prone. HRFlow Desktop provides guided, deterministic
checks so that a non-technical HR employee can import files, confirm columns, run a task, review
explained findings and export a report — fully offline.

## Users

* HR officers / HR operations specialists (primary) — comfortable with Excel, not with scripts.
* Payroll officers — pre-check payroll inputs before the payroll run.
* HR managers — receive the exported reports.

Languages: Arabic and English. Typical environment: corporate Windows 10/11 PC, ~4 GB RAM,
no admin rights, possibly no internet.

## Constraints (non-negotiable)

Offline; no AI/LLM, no cloud, no accounts, no subscription; no Python/Node needed on the user's
PC; deterministic and explainable results; original files never modified; no silent data loss;
no employee data in logs or profiles; exact arithmetic for money.

## Functional requirements and status

| # | Requirement | Priority | Status |
|---|---|---|---|
| F1 | Import & inspection: XLSX/CSV, multiple sheets/files, AR/EN headers, encodings with confirmation, drag & drop, preview, counts, missing values, duplicates, invalid dates/numbers, empty rows, type inference, leading zeros, progress, cancel, no macros/formulas/external links | P0 | Implemented & tested |
| F2 | Employee data cleaning with safe / review / unresolved separation and before/after preview; no automatic deletion of legitimate records; missing IDs never filled | P0 | Implemented & tested |
| F3 | Attendance auditing: check-in/out, multiple punches, overnight shifts, missing/duplicate punches, holidays, configurable weekends, grace, overtime, schedules; missing punches ≠ absence | P1 | Implemented & tested |
| F4 | Leave reconciliation against attendance and master data with source rows; no invented approvals; balances untouched | P1 | Implemented & tested |
| F5 | Payroll pre-check: duplicates, missing IDs, invalid values, required fields, unexpected changes, period differences, approved overtime, status conflicts; Decimal; thresholds; read-only | P1 | Implemented & tested |
| F6 | Universal comparison: added/removed/modified/unchanged, duplicate & missing keys, user-selected and composite keys, old/new values, Excel export | P0 | Implemented & tested |
| F7 | Saved file profiles: mappings, formats, keys, options; suggestion on similar files; confirmation on structure change; no employee data | P1 | Implemented & tested |
| F8 | Contract expiration: expired / 30 / 60 / 90 / custom, invalid & missing dates, explicit reference date | P2 | Implemented & tested |
| F9 | Document expiration: configurable types, per-type periods, duplicates, explicit Gregorian/Hijri, no ambiguous guessing, no government connection | P2 | Implemented & tested |
| F10 | Department reports: grouping by any column, per-group sheets, combined summary, missing data by group, sensitive-column protection | P2 | Implemented & tested (attendance exceptions and expiry status are also summarised by department inside those tasks) |
| F11 | Month-to-month comparison with HR classification; missing ≠ terminated unless confirmed | P2 | Implemented & tested |
| F12 | Logical validation: errors vs. anomalies vs. business-rule warnings, each explained | P0 | Implemented & tested |
| F13 | Multi-file merging: mapping, alignment, source identification, duplicates, missing columns, conflicts; nothing discarded silently | P1 | Implemented & tested |
| F14 | Pre-export review with counts, unresolved issues, files and rules; honest status | P0 | Implemented & tested |
| F15 | Reports: Excel (filters, frozen headers, widths, summary and exception sheets), CSV, PDF; Arabic support | P2 | Implemented & tested |

## Non-functional requirements

| Requirement | Target | Status |
|---|---|---|
| Responsiveness | No UI freeze during processing | Measured ≤ 47 ms event-loop gaps at 100k rows ([benchmarks](BENCHMARKS.md)) |
| Scale | 1k–100k rows benchmarked | Done; Excel report export at 100k rows is the slowest step (38 s on low-end proxy) |
| Memory | Suitable for 4 GB RAM | ~320–380 MB engine peak at 100k rows |
| Installer | Standalone, per-user, offline, uninstall | Verified on development PC and a fresh GitHub Actions Windows Server VM |
| Security | See [SECURITY.md](../SECURITY.md) | Security tests pass |
| Accessibility of language | Arabic RTL and English LTR | Implemented; Arabic report sheets are RTL |

## Out of scope

Payroll calculation or payment submission; legal deduction rules; leave balance management;
connection to government or HR systems; AI features; multi-user/server operation.
