# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses semantic versioning.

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
