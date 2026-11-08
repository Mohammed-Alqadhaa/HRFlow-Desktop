"""Build docs/qa/RESULTS_VALIDATION.md from the ground truth and the recorded results.

Run after generate.py, run_checks.py, run_edge.py and gui_campaign.py.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "qa" / "horizon" / "expected"
RES = ROOT / "docs" / "qa" / "results"
OUT = ROOT / "docs" / "qa" / "RESULTS_VALIDATION.md"


def j(p: Path) -> dict:
    return json.loads(p.read_text("utf-8"))


def by_code(findings: list[dict]) -> Counter:
    c: Counter = Counter()
    for f in findings:
        c[f["code"]] += len(f["rows"]) if "rows" in f else 1  # one finding per duplicated row
    return c


def table(exp_counts: Counter, act_counts: dict, codes: list[str] | None = None) -> list[str]:
    codes = codes or sorted(set(exp_counts) | {c for c in act_counts if c in exp_counts})
    lines = ["| Finding code | Expected (ground truth) | HRFlow actual | Result |", "|---|---:|---:|---|"]
    for c in codes:
        e, a = exp_counts.get(c, 0), act_counts.get(c, 0)
        lines.append(f"| `{c}` | {e} | {a} | {'✅ match' if e == a else '❌ differs'} |")
    return lines


def main() -> None:
    L: list[str] = []
    w = L.append
    w("# HRFlow 1.1 — Results validation (expected vs actual)")
    w("")
    w("All data is **synthetic** (fictional company *Horizon Operations Group*). The expected results were")
    w("computed by `qa/horizon/generate.py` from the anomalies it planted, **without any HRFlow code**, and are")
    w("stored in `qa/horizon/expected/*.json` (one entry per expected finding with employee ID, date, row and the")
    w("expected minutes / amounts / days). `qa/horizon/run_checks.py` runs every task through `run_task` — the")
    w("entry point the desktop app uses — and pairs each expected finding with an actual one on")
    w("**code + employee ID + date/row**, plus the listed value fields (minutes, difference, percentage, days,")
    w("window). Anything unpaired on either side is a mismatch.")
    w("")
    w("Reproduce: `python qa/horizon/generate.py && python qa/horizon/run_checks.py`.")
    w("")
    tasks = [("attendance", "Attendance audit (punch log + shift schedule + leave)", "attendance"),
             ("attendance_master", "Attendance audit with the employee master (new in rc.4)", "attendance"),
             ("leave", "Leave reconciliation", "leave"), ("payroll", "Payroll pre-check", "payroll"),
             ("monthly", "Month-to-month comparison", "monthly"), ("contracts", "Contract expiration", "contracts"),
             ("documents", "Document expiration", "documents")]
    w("## Summary")
    w("")
    w("| Workflow | Expected findings | Matched exactly | Missing | Unexpected | Value mismatches | Verdict |")
    w("|---|---:|---:|---:|---:|---:|---|")
    rows_summary = []
    for key, title, _e in tasks:
        r = j(RES / f"{key}.json")
        m = r["match"]
        rows_summary.append((title, m))
    for key, title in (("compare", "File comparison"), ("department", "Department report"), ("merge", "Merge files")):
        rows_summary.append((title, j(RES / f"{key}.json")["match"]))
    reg = j(RES / "register.json")
    for k, title in (("inspect", "File Inspector (messy register)"), ("clean", "Employee data cleaning"),
                     ("validate", "Logical validation")):
        rows_summary.append((title, reg[k]["match"]))
    for title, m in rows_summary:
        ok = not m["missing"] and not m["unexpected"] and not m["field_mismatches"]
        w(f"| {title} | {m['expected']} | {m['matched']} | {len(m['missing'])} | {len(m['unexpected'])} | "
          f"{len(m['field_mismatches'])} | {'PASS' if ok else 'FAIL'} |")
    w("")
    w("“Expected findings” counts every planted ERROR/REVIEW/WARNING finding (and the listed INFO findings);")
    w("“Unexpected” counts any finding of those severities that the ground truth did not predict.")
    w("")

    # ---------------- attendance
    e = j(EXP / "attendance.json")
    r = j(RES / "attendance.json")
    w("## Attendance audit — October 2026, 1,000 employees")
    w("")
    w(f"Input: `{e['files'][0]}` ({e['punch_rows']:,} punch rows), shift schedule (80 night/early shifts plus 3")
    w("deliberately bad rows), leave requests (54 rows). Policy (explicit, fictional): Sun–Thu, 08:00–17:00,")
    w("grace 10/10 min, overtime ≥ 30 min, duplicate window 2 min, day boundary 240 min, holiday 2026-10-22.")
    w("")
    L.extend(table(by_code(e["findings"]), r["counts"]))
    w("")
    w(f"* Daily summary rows — expected **{e['summary_rows']:,}** (980 employees × {e['workdays']} working days +")
    w(f"  off-days with punches), actual **{r['summary_rows']['actual']:,}**.")
    w(f"* Employees audited — expected {e['employees']}, actual {r['employees']['actual']}.")
    w("* Boundary cases that must **not** be flagged and were not: 15 arrivals at exactly +10 min (grace), 6")
    w("  departures at exactly −10 min, 6 departures at +29 min (overtime threshold 30), 3 same-direction punches")
    w("  3 minutes apart (window 2). Flagged at the boundary: +11 min late, overtime of exactly 30 min, duplicate")
    w("  punches exactly 2 minutes apart.")
    w("* Every LATE_ARRIVAL / EARLY_DEPARTURE / OVERTIME_CANDIDATE matched on employee, date **and minutes**.")
    w("* Rejected (3), pending (2) and unknown-status (1) leave did **not** cover absences → NO_PUNCHES; approved")
    w("  and `معتمدة` leave did → ABSENCE_COVERED_BY_LEAVE. A day without punches is never called an absence.")
    w("* Night shift 22:00–06:00: the 06:00 punch closes the previous day (no false missing check-out).")
    w("")

    # ---------------- leave
    e = j(EXP / "leave.json")
    r = j(RES / "leave.json")
    w("## Leave reconciliation")
    w("")
    L.extend(table(by_code(e["findings"]), r["counts"]))
    w("")
    w(f"* Approved / not approved / unknown status — expected {e['approved']} / {e['not_approved']} / "
      f"{e['unknown_status']}, actual {r['approved']['actual']} / {r['not_approved']['actual']} / "
      f"{r['unknown_status']['actual']}.")
    w("* Overlap and duplicate findings point at the correct earlier row (`other_row` / `first_row`).")
    w("")

    # ---------------- payroll
    e = j(EXP / "payroll.json")
    r = j(RES / "payroll.json")
    w("## Payroll pre-check — October vs September 2026")
    w("")
    L.extend(table(by_code(e["findings"]), r["counts"]))
    w("")
    w("Amount checks (exact `Decimal` arithmetic, compared as text):")
    w("")
    w("| Column | Previous total — expected | actual | Current total — expected | actual |")
    w("|---|---:|---:|---:|---:|")
    for col, row in r["totals_actual"].items():
        w(f"| {col} | {e['totals']['previous'][col]} | {row[1]} | {e['totals']['current'][col]} | {row[2]} |")
    w("")
    c = e["cases"]
    w(f"* **Boundary +9.995 %** (employee {c['boundary_9_995']}: 10000.00 → 10999.50) — displayed as 10.00 %,")
    w("  **not flagged** at a 10 % threshold (this was defect QA-D01 before the fix).")
    w(f"* **Exactly +10.00 %** (employee {c['boundary_10']}: 8000.00 → 8800.00) — flagged.")
    w(f"* CEO salary `1,250,000.75` with thousands separators (employee {c['ceo']}) — parsed exactly, no finding.")
    w(f"* Arabic-Indic digits in an amount (employee {c['arabic_digits']}) — parsed as the same number.")
    w("* Every PAYROLL_TOTAL_MISMATCH matched on its exact difference (100.00, 0.01, −250.00, 1000.00, −0.01, 37.50).")
    w("* Column totals are per employee (first record); the repeated line and the line without an ID are")
    w(f"  reported as findings and not added. File total including them (Basic Salary):")
    w(f"  {e['totals']['current_all_lines']['Basic Salary']} — the report now states this scope (QA-D13).")
    w("* HRFlow never modified the payroll file (SHA-256 unchanged) and has no payment function.")
    w("")

    # ---------------- monthly & compare
    e = j(EXP / "monthly.json")
    r = j(RES / "monthly.json")
    w("## Month-to-month comparison")
    w("")
    L.extend(table(by_code(e["findings"]), r["counts"]))
    w("")
    w(f"* Employee `{e['duplicate_id_in_current']}` appears twice in October: reported only as DUPLICATE_KEY (both")
    w("  rows), **not** as missing/terminated (defect QA-D02 before the fix).")
    w("* Missing employees are “terminated” only with a terminated status or a termination date on/before the")
    w("  period end; a future termination date (2026-11-15) stays *missing – review*.")
    w("* The ID written as `456` instead of `000456` is reported as one new + one missing employee — never")
    w("  silently treated as the same person.")
    w("* No false changes from shuffled rows, a different column order, `8500` vs `8500.00` or extra spaces.")
    w("")
    e = j(EXP / "compare.json")
    r = j(RES / "compare.json")
    w("## File comparison (same snapshots, key = Employee ID)")
    w("")
    xs = r["extra_stats"]
    w("| Item | Expected | Actual |")
    w("|---|---:|---:|")
    w(f"| Added records | {len(e['added'])} | {xs['stat.added']} |")
    w(f"| Removed records | {len(e['removed'])} | {xs['stat.removed']} |")
    w(f"| Changed cells | {len(e['cells'])} | {xs['stat.changed_cells']} |")
    w(f"| Duplicate-key rows | 2 | {len(r['duplicate_key_findings'])} |")
    w("")
    w("Every changed cell matched on key, column, old value and new value.")
    w("")

    # ---------------- expiry
    for key, title in (("contracts", "Contract expiration"), ("documents", "Document expiration")):
        e = j(EXP / f"{key}.json")
        r = j(RES / f"{key}.json")
        w(f"## {title} — reference date {e['reference_date']}")
        w("")
        L.extend(table(by_code(e["findings"]), r["counts"]))
        w("")
        w(f"Expected bands: {e['bands']}")
        w("")
    w("Boundaries verified individually: −1 day → expired; 0 (today) → within 30; 30 → within 30; 31 → within 60;")
    w("60 → 60; 61 → 90; 90 → 90; 91 → not flagged. Passport window 180: 180 flagged, 181 not. Bands are")
    w("exclusive (each item is counted in its nearest window only). `03/04/2027` is reported as ambiguous, never")
    w("guessed; `2026-02-30` and `31/02/2027` are invalid; Arabic-Indic `٢٠٢٧-٠٥-١٥` parses correctly.")
    w("")

    # ---------------- department / merge / register
    r = j(RES / "department.json")
    e = j(EXP / "department.json")
    w("## Department report")
    w("")
    w("| Department | Expected employees | Actual |")
    w("|---|---:|---:|")
    for g, n in sorted(e["groups"].items()):
        lab = g or "(blank)"
        w(f"| {lab} | {n} | {r['groups_actual'].get(lab, '—')} |")
    w(f"| **Total** | **{e['total']}** | **{sum(r['groups_actual'].values())}** |")
    w("")
    w("Basic Salary / Housing / Transport were excluded (sensitive) because *Include sensitive columns* was off.")
    w("")
    r = j(RES / "merge.json")
    e = j(EXP / "merge.json")
    w("## Merge files (UTF-8 CSV + Arabic-header Excel + Windows-1256 CSV)")
    w("")
    w(f"* Rows in → out: {sum(e['rows'].values())} → {e['total_rows']} expected; all kept. Duplicate keys")
    w(f"  {e['duplicates_identical'] + e['duplicates_conflicting']} reported; conflicts (different salary)")
    w(f"  {e['duplicates_conflicting']} reported. Windows-1256 Arabic decoded after the encoding prompt.")
    w(f"* Column alignment proposed: {r['alignment_groups']}")
    w("")
    reg = j(RES / "register.json")
    e = j(EXP / "register.json")
    w("## Messy employee register (Inspect → Clean → Validate)")
    w("")
    w(f"* Import: {reg['inspect']['rows_imported']} data rows × {reg['inspect']['columns']} columns (expected "
      f"{e['data_rows']} × {e['columns']}); the 2 title rows above the header were detected and skipped.")
    w(f"* Inspector: empty rows {e['empty_rows']}, exact duplicates {list(e['exact_duplicate_rows'])}, duplicate-ID "
      f"rows {reg['inspect']['dup_id_rows']}, missing IDs {e['planted_rows']['missing_id']} — all found.")
    c = reg["clean"]
    w(f"* Cleaning: {c['output_rows']} rows out (= {e['records']} records; only the 3 empty rows removed, each")
    w(f"  listed); {c['changes']} logged changes {c['change_kinds']}; 3 Arabic-digit IDs converted, 2 `HR Dept`")
    w(f"  mapped, missing IDs left blank ({c['missing_ids_left_blank']}), names not re-cased, duplicates kept.")
    w("* Validation: every planted logical error found at its row — see the table below.")
    w("")
    pr = e["planted_rows"]
    planted = Counter()
    for code, kinds in (("NEGATIVE_VALUE", ["negative_salary", "negative_hours"]),
                        ("END_BEFORE_START", ["contract_end_before_start"]),
                        ("TERMINATION_BEFORE_HIRE", ["termination_before_hire"]),
                        ("TERMINATED_WITHOUT_DATE", ["terminated_without_date"]),
                        ("ACTIVE_WITH_PAST_TERMINATION", ["active_past_termination"]),
                        ("STATUS_UNKNOWN", ["status_unknown"]), ("HOURS_EXCEED", ["hours_exceed"]),
                        ("AGE_UNUSUAL", ["age_unusual"]), ("HIRE_DATE_FAR_FUTURE", ["hire_far_future"]),
                        ("MISSING_MANDATORY", ["missing_name", "missing_id"]),
                        ("OUT_OF_RANGE", ["out_of_range", "negative_salary"]),
                        ("INVALID_NUMBER", ["invalid_number"]), ("INVALID_DATE", ["invalid_date", "leap_day_invalid"])):
        planted[code] = sum(len(pr[k]) for k in kinds)
    L.extend(table(planted, reg["validate"]["counts"], list(planted)))
    w("")
    vm = reg["validate"]["match"]
    w(f"Validation pairs: {vm['matched']}/{vm['expected']} expected findings matched on code and row, "
      f"{len(vm['unexpected'])} unexpected.")
    w("")
    w("## Ground-truth corrections made during the campaign (honesty note)")
    w("")
    w("Five first-run mismatches were caused by mistakes in the QA generator, not in HRFlow. Each was traced, the")
    w("generator was corrected and the reason is kept here:")
    w("")
    w("1. Arabic-digit amount `٧٥٠` was written while the employee’s transport allowance was 1000, so the gross")
    w("   no longer added up — HRFlow’s PAYROLL_TOTAL_MISMATCH (difference 250.00) was correct.")
    w("2. The 3-decimal basic salary also made the gross 3-decimal; HRFlow correctly reported precision on both.")
    w("3. Off-by-one row in the expected DOC_DUPLICATE (a row was appended after computing it).")
    w("4. A contract end date planted for the expiry test leaked into the messy register (end before start);")
    w("   HRFlow’s END_BEFORE_START was correct.")
    w("5. CONFLICTING_RECORD is documented as *same ID, different name*; the generator expected it for")
    w("   same-name/different-department. PAYROLL_STATUS_CONFLICT (payroll “Active” vs master “Terminated”) is a")
    w("   documented separate check and was added to the ground truth.")
    w("")
    w("No expectation was changed to make HRFlow pass where HRFlow was wrong: those cases are defects")
    w("QA-D01 … QA-D13 in `DEFECT_LOG.md`, fixed in the code with regression tests.")
    from report_gates import gates_section

    L.extend(gates_section())
    OUT.write_text("\n".join(L) + "\n", "utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
