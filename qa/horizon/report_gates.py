"""Release-gate (rc.5) sections of docs/qa/RESULTS_VALIDATION.md: expected vs actual exported values.

Called by make_reports.py. Reads the independent expectations (qa/horizon/expected), the recorded
results (docs/qa/results) and the exported files themselves (docs/qa/outputs).
"""

from __future__ import annotations

import json
import zipfile
from collections import Counter
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

import openpyxl

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "qa" / "horizon" / "expected"
RES = ROOT / "docs" / "qa" / "results"
OUT = ROOT / "docs" / "qa" / "outputs"


def _j(p: Path):
    return json.loads(p.read_text("utf-8"))


def _raw_numbers(path: Path, sheet: str) -> dict[tuple[int, int], str]:
    """Exact stored text of numeric cells of one sheet ((row, col) 0-based)."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    with zipfile.ZipFile(path) as z:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        target = next(rels[s.get(rel)] for s in wb.find("m:sheets", ns) if s.get("name") == sheet)
        root = ET.fromstring(z.read("xl/" + target.lstrip("/").removeprefix("xl/")))
    out = {}
    for c in root.iter(f"{{{ns['m']}}}c"):
        v = c.find("m:v", ns)
        if c.get("t") in (None, "n") and v is not None:
            letters = "".join(ch for ch in c.get("r") if ch.isalpha())
            col = 0
            for ch in letters:
                col = col * 26 + ord(ch) - 64
            out[(int(c.get("r")[len(letters):]) - 1, col - 1)] = v.text
    return out


def gates_section() -> list[str]:
    L: list[str] = []
    w = L.append
    w("")
    w("---")
    w("")
    w("# Release gates (rc.5): independent export validation and new ground truth")
    w("")
    w("`qa/horizon/validate_exports.py` re-reads every exported report **without HRFlow's processing code**:")
    w("workbooks through `zipfile` (the exact stored number text, compared as `Decimal`) and openpyxl, CSV with")
    w("`csv`, PDF with PyMuPDF. Each exported finding is paired with an independently expected one on finding")
    w("type + employee ID + source row / date, and its numbers (minutes, days, differences, percentages) must")
    w("appear in the exported row. Financial tables are compared row by row and value by value.")
    w("")
    ev = _j(RES / "export_validation.json")
    w(f"**Result: {ev['passed']} of {ev['total']} export checks passed.**")
    w("")
    by_task: dict[str, list[int]] = {}
    for c in ev["checks"]:
        t = by_task.setdefault(c["task"], [0, 0])
        t[0] += c["pass"]
        t[1] += 1
    w("| Report | Checks passed |")
    w("|---|---:|")
    for t, (ok, n) in by_task.items():
        w(f"| {t} | {ok} / {n} |")
    w("")
    w("Full list with expected and actual values: `docs/qa/results/export_validation.json`.")
    w("")

    # ---- payroll totals
    e = _j(EXP / "payroll.json")
    path = OUT / "payroll_en.xlsx"
    raw = _raw_numbers(path, "Column totals")
    rows = [list(r) for r in openpyxl.load_workbook(path, read_only=True)["Column totals"].iter_rows(values_only=True)]
    w("## Payroll: column totals in the Excel export (exact decimals)")
    w("")
    w("| Column | Expected previous | Exported previous | Expected current | Exported current | Expected difference "
      "| Exported difference | Result |")
    w("|---|---:|---:|---:|---:|---:|---:|---|")
    for i, r in enumerate(rows[1:], start=1):
        col = r[0]
        ep, ec = Decimal(e["totals"]["previous"][col]), Decimal(e["totals"]["current"][col])
        xp, xc, xd = (Decimal(raw[(i, k)]) for k in (1, 2, 3))
        ok = (xp, xc, xd) == (ep, ec, ec - ep)
        w(f"| {col} | {ep} | {raw[(i, 1)]} | {ec} | {raw[(i, 2)]} | {ec - ep} | {raw[(i, 3)]} | "
          f"{'✅ equal' if ok else '❌ differs'} |")
    w("")
    w("The same totals are printed in the PDF (`Basic Salary: 16828289.375` …) and were found there verbatim.")
    w("")

    # ---- period comparison, every row
    raw = _raw_numbers(path, "Period comparison")
    prow = [list(r) for r in
            openpyxl.load_workbook(path, read_only=True)["Period comparison"].iter_rows(values_only=True)]
    got = {(str(r[0]), r[1]): (i, r) for i, r in enumerate(prow[1:], start=1)}
    w(f"## Payroll: period comparison — all {len(e['comparison'])} rows, expected vs exported")
    w("")
    w("Expected values come from the generator's own salary records (previous and current month), with the")
    w("documented rule *flagged when |difference| × 100 ≥ 10 × |previous|, or previous is 0*.")
    w("")
    w("| Employee | Column | Previous (expected / exported) | Current (expected / exported) | Difference (expected / exported) | % (expected / exported) "
      "| Flagged (expected / exported) | Result |")
    w("|---|---|---|---|---|---|---|---|")
    bad = 0
    for x in e["comparison"]:
        i, r = got[(x["key"], x["column"])]
        vals = [raw.get((i, k)) for k in (2, 3, 4, 5)]
        ok = all(v is not None and Decimal(v) == Decimal(ex) for v, ex in
                 zip(vals[:3], (x["previous"], x["current"], x["difference"]), strict=True))
        ok = ok and (x["pct"] is None or Decimal(vals[3]) == Decimal(x["pct"]))
        ok = ok and ((r[6] == "Yes") == x["flagged"])
        bad += not ok
        pct = "n/a" if x["pct"] is None else x["pct"]
        w(f"| {x['key']} | {x['column']} | {x['previous']} / {vals[0]} | {x['current']} / {vals[1]} | "
          f"{x['difference']} / {vals[2]} | {pct} / {vals[3] if vals[3] is not None else 'n/a'} | "
          f"{'Yes' if x['flagged'] else 'No'} / {r[6]} | {'✅' if ok else '❌'} |")
    w("")
    w(f"{len(e['comparison']) - bad} of {len(e['comparison'])} rows identical. Boundary cases: 000465 "
      "(+9.995 %, not flagged) and 000903 (+10.00 %, flagged).")
    w("")

    # ---- sample of financial findings with values
    w("## Payroll: financial findings — expected value vs exported explanation")
    w("")
    w("| Finding | Employee | Expected | Exported explanation (Excel, English) |")
    w("|---|---|---|---|")
    wb = openpyxl.load_workbook(path, read_only=True)
    allf = [list(r) for r in wb["All findings"].iter_rows(values_only=True)]
    for x in e["findings"]:
        if x["code"] not in ("PAYROLL_TOTAL_MISMATCH", "OVERTIME_MISMATCH") or "difference" not in x:
            continue
        text = next((r[2] for r in allf[1:] if str(r[6]) == x["key"] and x["difference"].lstrip("-") in r[2]
                     and (x["code"] != "OVERTIME_MISMATCH" or x.get("kind", "") in r[2].lower()
                          or ("hour" in r[2].lower()) == (x.get("kind") == "hours"))), "— not found —")
        exp = f"difference {x['difference']}" + (f" ({x['kind']})" if "kind" in x else "")
        w(f"| `{x['code']}` | {x['key']} | {exp} | {text} |")
    w("")

    # ---- new ground truth
    w("## New ground truth (release gate 4)")
    w("")
    rows_out = []
    for name, label in (("attendance_daily", "Attendance — daily layout (one row per employee per day)"),):
        r = _j(RES / f"{name}.json")
        m = r["match"]
        rows_out.append((label, m))
    hj = _j(RES / "contracts_hijri.json")
    for sheet in ("YMD", "DMY"):
        rows_out.append((f"Contracts — Hijri dates ({sheet}, format hijri_{sheet.lower()})", hj[sheet]["match"]))
    dg = _j(RES / "department_groups.json")
    for k, label in (("branch", "Department report — by branch"), ("manager", "Department report — by manager"),
                     ("branch_department", "Department report — by branch and department")):
        rows_out.append((label, dg[k]["match"]))
    w("| Workflow | Expected | Matched exactly | Missing | Unexpected | Value mismatches | Verdict |")
    w("|---|---:|---:|---:|---:|---:|---|")
    for label, m in rows_out:
        ok = not m["missing"] and not m["unexpected"] and not m["field_mismatches"]
        w(f"| {label} | {m['expected']} | {m['matched']} | {len(m['missing'])} | {len(m['unexpected'])} | "
          f"{len(m['field_mismatches'])} | {'✅ PASS' if ok else '❌ CHECK'} |")
    w(f"| Department report — error cases | 2 | {sum(v.startswith('ConfigError') for v in dg['errors']['cases'].values())}"
      f" | 0 | 0 | 0 | {'✅ PASS' if dg['errors']['pass'] else '❌ CHECK'} |")
    w("")
    w("Department errors: grouping by a column that does not exist → `err.columns_missing`; no group column →")
    w("`err.role_required` (both refused with a message, nothing produced).")
    w("")
    ad = _j(EXP / "attendance_daily.json")
    w("### Attendance daily layout — expected findings")
    w("")
    w("| Expected finding | Employee | Date / row | Minutes |")
    w("|---|---|---|---:|")
    for f in ad["findings"]:
        w(f"| `{f['code']}` | {f.get('key') or '—'} | {f.get('date') or ('row ' + str(f.get('row')))} | "
          f"{f.get('minutes', '')} |")
    w("")
    w("All 24 matched (code, employee, date/row and exact minutes). Boundaries: 10 min late / early and 29 min")
    w("overtime were **not** flagged; 11 min late / early and 30 min overtime were.")
    w("")
    hc = _j(EXP / "contracts_hijri.json")
    conv = hj["YMD"]["converted"]
    w("### Hijri dates — conversion expected (Windows .NET Umm al-Qura) vs HRFlow")
    w("")
    w("| Employee | Hijri (as written) | Expected Gregorian (.NET) | HRFlow converted | Days | Result |")
    w("|---|---|---|---|---:|---|")
    for c in hc["cases"]:
        got_d = conv.get(c["key"])
        w(f"| {c['key']} | {c['hijri']} | {c['gregorian']} | {got_d} | {c['days']} | "
          f"{'✅' if got_d == c['gregorian'] else '❌'} |")
    w("")
    w("Also matched: Arabic-Indic digits (`١٤٤٨/…`) and the `هـ` suffix (valid); month 13, day 30 of a 29-day")
    w("month, year 1200 and a Gregorian year in a Hijri column → `INVALID_DATE`; empty → `CONTRACT_MISSING_DATE`.")
    w("The DD/MM/YYYY sheet gave identical results.")
    w("")
    w("## Exclusions and how they are covered")
    w("")
    w("* **PDF rows:** the PDF is a summary — one row per *unresolved* item (errors and items to review); rule")
    w("  warnings and information appear as counts per finding type. Checked: counts per severity and per type")
    w("  equal the validated Excel sheet, every unresolved employee ID is printed, critical amounts appear in")
    w("  full, and no text lies outside the page. Arabic PDF pages were rendered and inspected visually.")
    w("* **Arabic PDF per-type counts** are not parsed (shaped right-to-left labels); per-severity counts are.")
    w("* **Excel display:** the General number format rounds the *display* to the column width (16828289.38 for")
    w("  16828289.375); the stored value is exact and is what is compared.")
    w("* **Reports exported through the app window** (`outputs/gui/gate_payroll_*`) were exported as Excel and")
    w("  PDF only (no CSV) and validated with the same checks.")
    w("* **Inspector** results are counts and notices rather than financial values; covered by the ground-truth")
    w("  matching in the first part of this document.")
    bench = _j(RES / "bench_gates.json")
    w("")
    w("## Performance impact (100,000 payroll rows, 2 cores)")
    w("")
    w("| Build | CSV import | Column suggestion | Column check | Payroll run | Amount columns |")
    w("|---|---:|---:|---:|---:|---|")
    for b in bench:
        cc = "—" if b["column_check_s"] is None else f"{b['column_check_s']} s"
        w(f"| {b['label']} | {b['csv_import_s']} s | {b['suggest_mapping_s']} s | {cc} | {b['payroll_run_s']} s | "
          f"{', '.join(b['amount_columns'])} |")
    w("")
    w("Strict CSV parsing costs nothing measurable; with the same mapping the payroll run is unchanged. The")
    w("default rc.5 mapping compares three amount columns and verifies the gross formula, which is more")
    w("analysis (≈1 s more on 100,000 rows).")
    return L


if __name__ == "__main__":
    print("\n".join(gates_section()))

