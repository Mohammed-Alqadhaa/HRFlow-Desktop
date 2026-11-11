# HRFlow Operations — implementation status (1.2.0-rc.1)

Legend: **Done** = implemented, tested, used in the real window · **Partial** = implemented with a stated
limit · **Not started** = not built in this release.

## Phases

| Phase | Status | Notes |
|---|---|---|
| 0 Baseline audit | Done | Started from `v1.1.0-rc.5` (branch `qa/final-release-gates`, 273 tests passing, no open QA defects). Branch `feature/hrflow-operations`. |
| 1 Local operation storage | Done | SQLite schema v1, versioned migrations, source-file fingerprints, runs, append-only decisions and audit log, purge. |
| 2 Resolution Center | Done | Cases, state machine, item-level corrections, batch-safe actions, history, filters, categories, search, pinned closing blockers. |
| 3 HRFlow Bridge | Done | Profiles, versioning, deterministic transformer, preview, validation, xlsx/csv export with read-back. |
| 4 Monthly Closing | Done | 10 gates, verified package, manifest, outdated-package detection and reopen, package history. |
| 5 Integrated payroll workflow | Done | End-to-end in the window; independent validation 26/26; 100k-row benchmark. |
| 6 Attendance and leave | Done | Same framework: proposed punches/cells, re-check, leave reconciliation in the same operation, validation 16/16. |
| 7 Hardening and delivery | Done (see QA report) | Arabic/English, light/dark screenshots, privacy notes, benchmarks, installer, CI, release candidate. |
| Third delivery (employee data, department mapping, expiry review, saved recurring operations) | **Not started** | Deliberately left for after review of the payroll and attendance flows. |

## Features (brief §3–§13)

| Feature | Status | Where |
|---|---|---|
| Monthly Operations area near the Dashboard, Dashboard entry point, command-palette entry | Done | sidebar *Monthly Operations*, Dashboard header button |
| Concise create form (month, operation, workspace, optional name, optional saved workflow) | Done | `ops_page.CreateForm` |
| Guided file cards, preview, mapping, payroll column check | Done | `ops_files.py` |
| Dataset reuse within the operation without silent substitution | Done | fingerprint check on every load; *Use the new version* is explicit |
| Engines reused: payroll pre-check, attendance audit, leave reconciliation | Done | `service.compute_all` |
| Cases with stable ID, operation, employee, source file and row, code, severity, values, reason, state, history, timestamps, output applicability | Done | `cases` table, details panel |
| Payroll actions: confirm, propose value, request review, defer; duplicate: keep record; invalid allowance: propose replacement | Done | |
| Attendance actions: proposed check-out/in time with reason; lateness: confirm with explanation / review / leave unresolved | Done | lateness is never corrected automatically |
| Employee-data cases (duplicates, missing fields, department names, dates, status) | Partial | payroll *missing field*, *missing ID*, *status conflict* and duplicates are cases; a separate employee-data operation (cleaning/validation engines) is **not started** |
| Batch actions only where safe | Done | confirm / review / defer / exception; critical refused |
| Uniform department-name correction as a batch | **Not started** | part of the third delivery |
| Audit: before/after state, timestamp, label, reason, record, version | Done | `decisions`, `audit_events`, `Change_Audit_Log.csv` |
| Bridge transformations listed in §6 | Done | rename, order, required/optional, types, date/time/decimal formats, constants, defaults, field selection, concatenation, value maps, leading zeros; record exclusion only through accepted cases |
| Bridge pre-export validation (§6) | Done | |
| Closing dashboard figures from recorded data | Done | Overview tiles |
| Configurable closing gates, controlled exceptions for non-critical items | Partial | gates are fixed in code (the safe defaults of §7); exceptions per case with a reason; gate configuration per company is not offered |
| Closing states and reopen logic | Done | |
| Closing package and manifest (§8), package validation (§8) | Done | |
| Motion (opening, stages, expanding details, filters, state changes, previews, package completion), Reduce Motion | Done | existing motion helpers; all honour Reduce Motion |
| English, Arabic RTL, dark, light | Done | screenshots in all three |
| Responsive Resolution Center | Partial | filter pane hides automatically below ~980 px and on demand; panels are resizable; minimum window 1080×660 |

## Limitations

* No authenticated approval: decisions are locally recorded with an optional name label.
* Attendance corrections set a time on the case's own day; an overnight shift whose check-out belongs to
  the next calendar day cannot be corrected this way (the gate refuses such a correction; record an
  exception and correct it in the source system).
* Gates are not configurable per company; non-critical items need a recorded reason, critical ones a
  resolving decision.
* The operations database is not encrypted (Windows profile protection only); see ARCHITECTURE.md.
* Bridge offers the common conversions only; no expressions, no multi-sheet destinations, no fixed-width
  text files.
* Package writing has a progress label but no cancel button; it is atomic (a failure leaves no partial
  folder).
* Performance measured on one PC (2 performance cores, and 2 efficiency cores as a low-end proxy), not on
  a physical low-end office computer.

---

# Part 2 — HRFlow Reconcile and the Operations Inbox (development, 1.3.0.dev0)

Branch `feature/hrflow-reconcile`, started from `v1.2.0-rc.1` (`feature/hrflow-operations`, 306 tests
passing). Not released. Pushed to the private repository; CI runs 42978944998 and 42987020707 passed.

## Audit of the 1.2 baseline (Phase 0)

| Item | Finding |
|---|---|
| Monthly Operations, Resolution Center, Bridge, closing package (payroll and attendance) | **Implemented and verified**: 306 tests passed on this PC before any change; the code matches Part 1 of this document |
| Employee-data operation, uniform department-name batch, saved recurring operations ("third delivery") | **Documented as not started** in 1.2 and confirmed absent |
| Open QA defects in 1.2 | None recorded (`QA_REPORT.md` Part 1: OPS-D01…D05 fixed) |
| Reusable for the new direction | Operation store, case engine, decision history, package verification, Resolution Center widget, Bridge — all reused (see `ARCHITECTURE.md` Part 2) |

## Phases of the mandate

| Phase | Status | Notes |
|---|---|---|
| 0 Baseline verification | Done | New branch; baseline suite green |
| 1 Reconciliation foundation | Done | Operation kind, six source slots, described and confirmed mappings, as-of dates, fingerprints, identifier-only matching, field comparison with provenance |
| 2 Actionable resolution | Done | Cases in the shared engine, decisions with target and conclusion, per-source action lists, proposals, audit trail, re-run invalidation, identity decisions fed back into matching |
| 3 Useful outputs | Done | Corrected copies of company files, findings workbook, unresolved workbook, optional validated destination layout (Bridge), manifest, verification |
| 4 End-to-end practical QA | Done on synthetic data | 1,000-employee company, independent ground truth 52/52, real-window run with screenshots in English, Arabic and light theme, benchmarks to 50,000 employees; GitHub Actions green incl. installer check. **Not done:** real files, hands-on use of the installed application |
| Shared Operations Inbox | Done | One queue over every operation's cases |
| 5 Government Operations Desk | **Not started** | Deliberately: phases 1–4 first |
| 6 Employee lifecycle | **Not started** | |
| 7 Audit package builder | **Not started** | |
| Research document | Done, limited | `docs/research/SAUDI_HR_OPERATIONAL_OPPORTUNITIES.md`; three web searches, no practitioner input, no official Mudad / Muqeem page read |

## Features

| Feature (mandate §5–§6) | Status | Where |
|---|---|---|
| Source recognition: name, import date, as-of date, record count, column preview, mapped identifiers, missing fields, data-quality warnings | Done | Sources stage |
| Generic source types instead of assumed official formats | Done | ten descriptive types; all layouts user-mapped |
| Configurable identity matching (employee ID, national / residence ID, source-specific number by explicit name) | Done | Matching stage |
| No merge on names; ambiguous matches detected and held; leading zeros kept | Done | engine |
| Sensitive identifiers minimised | Done | shortened in cases, screens and reports; names never stored |
| Field-level reconciliation (status, dates, department, job title, nationality, contract dates, pay by definition, presence) | Done | engine |
| Different pay definitions not equated | Done | same definition only; one optional user rule |
| Snapshot dates recognised | Done | hired after an export; termination between exports |
| Persistent case per discrepancy with values, definitions, source dates and reason for comparison | Done | Review stage |
| Actions: both valid, investigate, propose internal correction, external update required, defer, reviewed without change | Done | plus register / end record, link / keep apart, keep one record, set identifier |
| Reasons required for sensitive conclusions | Done | critical confirm, propose, reject, defer, reopen |
| Deliverables: findings, proposals, per-source action lists, unresolved, decision history, summary, validated package | Done | Deliverables stage |
| Destination-specific import file only from a supplied and verified schema | Done (optional) | a saved Bridge format; tested with a fictional layout only |
| Inbox: case ID, operation, employee, source, category, severity, action, status, reason, values, reviewer label, timestamps, deadline, history | Done | history is shown in the operation, not in the inbox panel |
| Inbox: search, filter, review, decisions, safe batch actions, next steps, export, reopening of stale cases | Done | corrections and acceptances are made in the operation |
| Navigation: Operations Inbox, Data Reconciliation, Monthly Operations; standalone utilities unchanged | Done | "Employee Operations" is not in the menu because it does not exist yet |
| Arabic RTL, English, dark, light, Reduce Motion | Done | screenshots in all three; window test in Arabic |
| Offline, no telemetry, no AI, originals never modified | Done | no network code added; fingerprints re-checked after every package |

## Limitations

* **Synthetic data only.** No real export of any platform or HR system was seen. The three "export" layouts
  are invented. Real files may have identifier formats, date formats (including Hijri) or structures this
  version handles poorly.
* **No hands-on use of the installed application.** CI builds, installs, launches and self-tests it, and
  the self-test includes a small reconciliation and opens it in the real window, but always off-screen;
  nobody has operated the installed window by hand on a display.
* A corrected copy changes cells, removes a repeated record and fills a missing identifier. It does not add
  an employee who is missing from a file — that is an action-list item.
* An ambiguous group with two records in one source cannot be linked in HRFlow; fix the source or keep the
  records apart.
* A record without identifier is tracked by its row number: if rows shift in a new export, its case is
  closed and a new one created (its earlier decision is in the closed case's history).
* Recorded equivalences ("these wordings mean the same") cannot be listed or removed in the window yet.
* One predefined pay rule; the engine accepts others, the window does not offer them.
* Names in different scripts are not compared; the name check is a heuristic for a second look.
* The inbox lists at most 5,000 cases at a time (the count shows the total).
* The Dashboard does not show reconciliation figures.
* The operations database is not encrypted (Windows profile protection only) and holds flagged pay values.
* Performance was measured on one PC; efficiency cores are a proxy, not a low-end office computer.
* The research behind the next phases is thin (see the research document).
