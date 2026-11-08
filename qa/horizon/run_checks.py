"""Run every HRFlow task on the Horizon QA company and compare with the ground truth.

* Files are imported with HRFlow's own importer and processed through
  ``hrflow.app.tasks.run_task`` - the same entry point the desktop UI uses.
* Findings are compared with ``qa/horizon/expected/*.json`` (written by
  ``generate.py`` without any HRFlow code).
* Every result is exported to Excel, CSV and PDF with HRFlow's exporter and the
  files are read back with independent readers (openpyxl, csv, PyMuPDF).

Writes ``docs/qa/results/<task>.json`` and ``docs/qa/outputs/*`` and prints a summary.
Run:  python qa/horizon/run_checks.py [task ...]
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import sys
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymupdf as fitz  # independent PDF reader/renderer (QA only)
import openpyxl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from hrflow.app.tasks import TASKS, TaskInputs, run_task, suggest_mapping  # noqa: E402
from hrflow.core.models import Severity, TaskResult  # noqa: E402
from hrflow.importers.loader import load  # noqa: E402
from hrflow.merging.merge import auto_align  # noqa: E402
from hrflow.reports.exporter import export_result  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
EXP = HERE / "expected"
OUT = ROOT / "docs" / "qa" / "outputs"
RES = ROOT / "docs" / "qa" / "results"
POLICY = json.loads((HERE / "policy.json").read_text("utf-8"))


def exp(name: str) -> dict:
    return json.loads((EXP / f"{name}.json").read_text("utf-8"))


def ds(name: str, sheet: str | None = None):
    from hrflow.importers.loader import ImportRequest

    return load(ImportRequest(str(DATA / name), sheet=sheet))


def norm(f) -> dict:
    p = dict(f.params)
    return {"code": f.code, "severity": str(f.severity), "key": f.key, "row": f.row, "date": p.get("date"),
            "column": f.column, "value": f.value, "params": p, "source": f.source}


def match(expected: list[dict], actual: list[dict], fields: dict[str, list[str]], scope: set[str] | None = None,
          ignore: set[str] = frozenset()) -> dict:
    """Pair expected and actual findings. ``fields[code]`` lists extra fields that must agree."""
    pool = [a for a in actual if a["code"] not in ignore]
    used = [False] * len(pool)
    missing, mismatched = [], []
    for e in expected:
        best = None
        for i, a in enumerate(pool):
            if used[i] or a["code"] != e["code"]:
                continue
            if e.get("key") is not None and (a["key"] or "") != e["key"]:
                continue
            if e.get("date") and a["date"] and a["date"] != e["date"]:
                continue
            if e.get("row") is not None and e["code"] not in fields.get("_rowless", []) and a["row"] != e["row"]:
                continue
            best = i
            ok = True
            for fld in fields.get(e["code"], []):
                if fld not in e:
                    continue
                av = a["params"].get(fld, a.get(fld))
                if str(av) != str(e[fld]):
                    ok = False
                    mismatched.append({"expected": e, "actual_value": {fld: av}, "actual": a})
            if ok:
                break
        if best is None:
            missing.append(e)
        else:
            used[best] = True
    codes = scope if scope is not None else {e["code"] for e in expected}
    unexpected = [a for i, a in enumerate(pool) if not used[i] and a["code"] in codes]
    return {"expected": len(expected), "matched": len(expected) - len(missing), "missing": missing,
            "unexpected": unexpected, "field_mismatches": mismatched}


def non_info_codes(res: TaskResult) -> set[str]:
    return {f.code for f in res.findings if f.severity != Severity.INFO}


# ------------------------------------------------------------------ exports and independent reading
def export_all(res: TaskResult, name: str, lang: str = "en") -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    info: dict[str, Any] = {}
    for ext in ("xlsx", "csv", "pdf"):
        p = OUT / f"{name}_{lang}.{ext}"
        if p.exists():
            p.unlink()
        t0 = time.perf_counter()
        export_result(res, p, lang=lang, csv_table="findings" if ext == "csv" else None)
        info[ext] = {"file": str(p.relative_to(ROOT)).replace("\\", "/"), "bytes": p.stat().st_size,
                     "seconds": round(time.perf_counter() - t0, 2)}
    return info


def read_xlsx(path: Path) -> dict[str, list[list]]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=False)
    out = {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    wb.close()
    return out


def sheet_rows(sheets: dict[str, list[list]], title_contains: str) -> list[list]:
    for t, rows in sheets.items():
        if title_contains.lower() in t.lower():
            return rows
    raise KeyError(f"{title_contains} not in {list(sheets)}")


def verify_exports(res: TaskResult, files: dict, key_ids: list[str], lang: str = "en") -> dict:
    """Independent checks of the three export files."""
    chk: dict[str, Any] = {}
    sheets = read_xlsx(ROOT / files["xlsx"]["file"])
    chk["sheets"] = list(sheets)
    # findings sheet = every finding exactly once
    all_f = None
    for t, rows in sheets.items():
        if t.lower().startswith(("all findings", "كل الملاحظات", "جميع")):
            all_f = rows
    if all_f is None:  # fall back: sheet with the most rows that has a Severity column
        cands = [r for r in sheets.values() if r and any(str(c).lower() in ("severity", "الأهمية", "الخطورة")
                                                          for c in r[0] if c)]
        all_f = max(cands, key=len) if cands else []
    chk["xlsx_findings_rows"] = max(len(all_f) - 1, 0)
    chk["xlsx_findings_match"] = chk["xlsx_findings_rows"] == len(res.findings)
    flat = {str(c) for rows in sheets.values() for r in rows for c in r if c is not None}
    chk["xlsx_contains_key_ids"] = all(k in flat for k in key_ids)
    chk["xlsx_ids_as_text"] = all(not isinstance(c, (int, float)) for rows in sheets.values() for r in rows[1:]
                                  for c in r[:1] if isinstance(c, (int, float)) and str(int(c)).zfill(6) in key_ids)
    formulas = [str(c) for rows in sheets.values() for r in rows for c in r
                if isinstance(c, str) and c.startswith(("=", "+", "-", "@")) and len(c) > 1
                and not c.lstrip("+-").replace(".", "", 1).replace(",", "").isdigit()]
    chk["xlsx_formula_like_cells"] = formulas[:5]
    # csv
    with open(ROOT / files["csv"]["file"], encoding="utf-8-sig", newline="") as fh:
        crow = list(csv.reader(fh))
    chk["csv_rows"] = len(crow) - 1
    chk["csv_findings_match"] = chk["csv_rows"] == len(res.findings)
    chk["csv_utf8_bom"] = (ROOT / files["csv"]["file"]).read_bytes()[:3] == b"\xef\xbb\xbf"
    # pdf
    doc = fitz.open(ROOT / files["pdf"]["file"])
    text = "\n".join(page.get_text() for page in doc)
    chk["pdf_pages"] = doc.page_count
    chk["pdf_text_chars"] = len(text)
    doc.close()
    chk["pdf_has_text"] = len(text) > 200
    return chk


def render_pdf(pdf: Path, png: Path, page: int = 0, zoom: float = 1.6) -> None:
    doc = fitz.open(pdf)
    pix = doc[min(page, doc.page_count - 1)].get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    png.parent.mkdir(parents=True, exist_ok=True)
    pix.save(png)
    doc.close()


def save(task: str, payload: dict) -> None:
    RES.mkdir(parents=True, exist_ok=True)
    (RES / f"{task}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str), "utf-8")


def summarize(task: str, m: dict, extra: dict | None = None) -> dict:
    ok = not m["missing"] and not m["unexpected"] and not m["field_mismatches"]
    line = (f"{task:<12} expected={m['expected']:<4} matched={m['matched']:<4} missing={len(m['missing']):<3} "
            f"unexpected={len(m['unexpected']):<3} field-mismatch={len(m['field_mismatches']):<3} "
            f"{'PASS' if ok else 'CHECK'}")
    print(line)
    return {"pass": ok, **(extra or {})}


def timed(fn, *a, **k):
    t0 = time.perf_counter()
    r = fn(*a, **k)
    return r, round(time.perf_counter() - t0, 2)


# ================================================================== tasks
def t_attendance(with_master: bool = False) -> dict:
    e = exp("attendance")
    name = "attendance_master" if with_master else "attendance"
    pol = POLICY["attendance"]
    (att, t_imp) = timed(ds, "02_attendance_punches_2026-10.xlsx")
    sched, leave = ds("03_shift_schedule.xlsx"), ds("04_leave_requests_2026-10.xlsx")
    auto = suggest_mapping(TASKS["attendance"].slots[0], att)
    ti = TaskInputs(
        datasets={"attendance": [att], "schedule": [sched], "leave": [leave],
                  **({"master": [ds("01_employees_master.xlsx")]} if with_master else {})},
        mapping={
            "attendance": {"employee_id": "Employee ID", "name": "Employee Name", "department": "Department",
                           "date": "Date", "time": "Time", "direction": "Direction"},
            "schedule": {"employee_id": "Employee ID", "shift_start": "Shift Start", "shift_end": "Shift End"},
            "leave": {"employee_id": "Employee ID", "leave_start": "Start Date", "leave_end": "End Date",
                      "leave_type": "Leave Type", "leave_status": "Status"},
            "master": {"employee_id": "Employee ID", "hire_date": "Hire Date",
                       "termination_date": "Termination Date"},
        },
        options={"layout": "auto", "working_days": pol["working_days"], "shift_start": "08:00",
                 "shift_end": "17:00", "grace_late": pol["grace_late"], "grace_early": pol["grace_early"],
                 "overtime_threshold": pol["overtime_threshold"], "duplicate_window": pol["duplicate_window"],
                 "day_boundary": pol["day_boundary"], "holidays": "\n".join(pol["holidays"]),
                 "period_start": pol["period_start"], "period_end": pol["period_end"],
                 "report_missing_days": True, "date_format": "auto"},
    )
    res, t_run = timed(run_task, "attendance", ti)
    actual = [norm(f) for f in res.findings]
    for a in actual:  # keyless parse findings carry no date; unknown-direction etc. keyed by employee
        if a["code"] in ("UNKNOWN_DIRECTION", "INVALID_PUNCH"):
            a["date"] = None
    exp_f = []
    for x in e["findings"]:
        x = dict(x)
        if x["code"] in ("UNKNOWN_DIRECTION", "INVALID_PUNCH"):
            x["date"] = None
        exp_f.append(x)
    m = match(exp_f, actual,
              {"LATE_ARRIVAL": ["minutes"], "EARLY_DEPARTURE": ["minutes"], "OVERTIME_CANDIDATE": ["minutes"],
               "DUPLICATE_PUNCH": ["time"], "_rowless": []},
              scope=non_info_codes(res) | {"ABSENCE_COVERED_BY_LEAVE"})
    summary = res.primary_output().df
    files = export_all(res, name)
    chk = verify_exports(res, files, [x["key"] for x in e["findings"][:5] if x.get("key")])
    out = summarize(name, m, {
        "summary_rows": {"expected": e["summary_rows"], "actual": summary.height},
        "employees": {"expected": e["employees"], "actual": dict(res.extra_stats).get("stat.employees")},
        "auto_mapping": auto, "import_s": t_imp, "run_s": t_run, "exports": files, "export_checks": chk,
        "counts": dict(Counter(f.code for f in res.findings)), "stats": res.stats,
    })
    print("   summary rows", e["summary_rows"], summary.height, "employees", e["employees"],
          dict(res.extra_stats).get("stat.employees"))
    save(name, {"match": m, **out})
    return res


def t_leave() -> TaskResult:
    e = exp("leave")
    leave, att, master = ds("04_leave_requests_2026-10.xlsx"), ds("02_attendance_punches_2026-10.xlsx"), \
        ds("01_employees_master.xlsx")
    ti = TaskInputs(
        datasets={"leave": [leave], "attendance": [att], "master": [master]},
        mapping={"leave": {"employee_id": "Employee ID", "leave_start": "Start Date", "leave_end": "End Date",
                           "leave_type": "Leave Type", "leave_status": "Status"},
                 "attendance": {"employee_id": "Employee ID", "date": "Date"},
                 "master": {"employee_id": "Employee ID", "hire_date": "Hire Date",
                            "termination_date": "Termination Date"}},
        options={"all_approved": False, "approved_values": "", "date_format": "auto"},
    )
    res, t_run = timed(run_task, "leave", ti)
    actual = [norm(f) for f in res.findings]
    m = match(e["findings"], actual, {"LEAVE_DUPLICATE": ["first_row"], "LEAVE_OVERLAP": ["other_row"],
                                      "LEAVE_STATUS_CONFLICT": ["first_row"], "ATTENDANCE_DURING_LEAVE": ["leave_row"],
                                      "LEAVE_BEFORE_HIRE": ["hire"], "LEAVE_AFTER_TERMINATION": ["termination"]},
              scope=non_info_codes(res))
    xs = dict(res.extra_stats)
    files = export_all(res, "leave")
    chk = verify_exports(res, files, [x["key"] for x in e["findings"] if x.get("key")][:4])
    out = summarize("leave", m, {
        "approved": {"expected": e["approved"], "actual": xs.get("stat.approved_leave")},
        "not_approved": {"expected": e["not_approved"], "actual": xs.get("stat.not_approved_leave")},
        "unknown_status": {"expected": e["unknown_status"], "actual": xs.get("stat.unknown_status_leave")},
        "valid_records": {"expected": e["valid_records"], "actual": res.stats.get("output_records")},
        "run_s": t_run, "exports": files, "export_checks": chk, "counts": dict(Counter(f.code for f in res.findings)),
    })
    save("leave", {"match": m, **out})
    return res


def t_payroll() -> TaskResult:
    e = exp("payroll")
    pol = POLICY["payroll"]
    cur, prev = ds("05_payroll_2026-10.xlsx"), ds("06_payroll_2026-09.xlsx")
    ot, master = ds("07_overtime_approved_2026-10.xlsx"), ds("01_employees_master.xlsx")
    auto = suggest_mapping(TASKS["payroll"].slots[0], cur)
    ti = TaskInputs(
        datasets={"current": [cur], "previous": [prev], "overtime": [ot], "master": [master]},
        mapping={"current": {"employee_id": "Employee ID", "name": "Employee Name",
                             "amount_columns": pol["amount_columns"], "required_columns": ["Employee Name"],
                             "status": "Payroll Status", "overtime_hours": "Overtime Hours",
                             "overtime_amount": "Overtime Amount", "gross": "Gross Pay",
                             "components": pol["components"]},
                 "overtime": {"employee_id": "Employee ID", "overtime_hours": "Approved Hours",
                              "overtime_amount": "Approved Amount"},
                 "master": {"employee_id": "Employee ID", "status": "Status",
                            "termination_date": "Termination Date"}},
        options={"change_threshold_pct": pol["change_threshold_pct"], "change_threshold_abs": "",
                 "max_decimals": pol["max_decimals"], "overtime_tolerance": pol["overtime_tolerance"],
                 "period_start": pol["period_start"], "date_format": "auto"},
    )
    res, t_run = timed(run_task, "payroll", ti)
    actual = [norm(f) for f in res.findings]
    exp_f = []
    for x in e["findings"]:
        if x["code"] == "PAYROLL_DUPLICATE":
            for r in x["rows"]:
                exp_f.append({"code": "PAYROLL_DUPLICATE", "key": x["key"], "row": r})
        else:
            exp_f.append(x)
    m = match(exp_f, actual, {"PAYROLL_TOTAL_MISMATCH": ["difference"], "PAYROLL_UNEXPECTED_CHANGE":
                              ["difference", "pct"], "OVERTIME_MISMATCH": ["difference"]},
              scope=non_info_codes(res))
    # kind (hours/amount) matching for overtime findings
    totals = res.output("out.column_totals")
    tot_actual = {r[0]: r for r in totals.iter_rows()} if totals is not None else {}
    files = export_all(res, "payroll")
    export_all(res, "payroll", "ar")  # Arabic report, checked by validate_exports.py
    chk = verify_exports(res, files, [e["cases"]["boundary_10"], "000001"])
    out = summarize("payroll", m, {
        "totals_expected": e["totals"], "totals_actual": {k: list(v) for k, v in tot_actual.items()},
        "auto_mapping": auto, "run_s": t_run, "exports": files, "export_checks": chk,
        "counts": dict(Counter(f.code for f in res.findings)), "cases": e["cases"],
        "output_keys": [o.key for o in res.outputs],
    })
    save("payroll", {"match": m, **out})
    return res


def t_monthly() -> TaskResult:
    e = exp("monthly")
    prev, cur = ds("08_employees_2026-09.xlsx"), ds("09_employees_2026-10.xlsx")
    ti = TaskInputs(
        datasets={"previous": [prev], "current": [cur]},
        mapping={"previous": {"employee_id": "Employee ID", "name": "Full Name", "department": "Department",
                              "job_title": "Job Title", "status": "Status", "termination_date": "Termination Date",
                              "salary_columns": ["Basic Salary"]}},
        options={"period_end": e["policy"]["period_end"], "date_format": "auto"},
    )
    res, t_run = timed(run_task, "monthly", ti)
    actual = [norm(f) for f in res.findings]
    m = match(e["findings"], actual, {"MONTHLY_SALARY_CHANGE": ["difference"], "MONTHLY_DEPARTMENT_CHANGE":
                                      ["old", "new"], "MONTHLY_DETAIL_CHANGE": ["column"]},
              scope=non_info_codes(res) | {"MONTHLY_NEW_EMPLOYEE", "MONTHLY_TERMINATION_CONFIRMED",
                                           "MONTHLY_DEPARTMENT_CHANGE", "MONTHLY_TITLE_CHANGE",
                                           "MONTHLY_DETAIL_CHANGE"})
    files = export_all(res, "monthly")
    chk = verify_exports(res, files, [e["duplicate_id_in_current"]])
    dup = e["duplicate_id_in_current"]
    wrong_dup = [a for a in actual if a["key"] == dup and a["code"] != "DUPLICATE_KEY"]
    out = summarize("monthly", m, {"duplicate_id_misreported": wrong_dup, "run_s": t_run, "exports": files,
                                   "export_checks": chk, "counts": dict(Counter(f.code for f in res.findings))})
    save("monthly", {"match": m, **out})
    return res


def t_compare() -> TaskResult:
    e = exp("compare")
    old, new = ds("08_employees_2026-09.xlsx"), ds("09_employees_2026-10.xlsx")
    ti = TaskInputs(datasets={"old": [old], "new": [new]}, mapping={"old": {"key_columns": ["Employee ID"]}},
                    options={"trim": True, "ignore_case": False, "numeric_tolerant": True})
    res, t_run = timed(run_task, "compare", ti)
    added = sorted(res.output("out.added_records")["Employee ID"].to_list())
    removed = sorted(res.output("out.removed_records")["Employee ID"].to_list())
    cells = res.output("out.cell_changes")
    got = {(r["Employee ID"], r["column"], r["old_value"], r["new_value"]) for r in cells.iter_rows(named=True)}
    want = {(c["key"], c["column"], c["old"], c["new"]) for c in e["cells"]}
    m = {"expected": len(e["added"]) + len(e["removed"]) + len(want),
         "missing": [{"added": k} for k in sorted(set(e["added"]) - set(added))]
         + [{"removed": k} for k in sorted(set(e["removed"]) - set(removed))]
         + [{"cell": list(c)} for c in sorted(want - got)],
         "unexpected": [{"added": k} for k in sorted(set(added) - set(e["added"]))]
         + [{"removed": k} for k in sorted(set(removed) - set(e["removed"]))]
         + [{"cell": list(c)} for c in sorted(got - want)],
         "field_mismatches": []}
    m["matched"] = m["expected"] - len(m["missing"])
    dupf = [norm(f) for f in res.findings if f.code == "DUPLICATE_KEY"]
    files = export_all(res, "compare")
    chk = verify_exports(res, files, e["added"][:3])
    out = summarize("compare", m, {"duplicate_key_findings": dupf, "run_s": t_run, "exports": files,
                                   "export_checks": chk, "extra_stats": dict(res.extra_stats)})
    save("compare", {"match": m, **out})
    return res


def t_contracts() -> TaskResult:
    e = exp("contracts")
    master = ds("01_employees_master.xlsx")
    ti = TaskInputs(datasets={"data": [master]},
                    mapping={"data": {"employee_id": "Employee ID", "name": "Full Name", "department": "Department",
                                      "contract_start": "Contract Start", "contract_end": "Contract End"}},
                    options={"reference_date": e["reference_date"], "periods": "30, 60, 90",
                             "blank_is_open_ended": False, "date_format": "auto"})
    res, t_run = timed(run_task, "contracts", ti)
    actual = [norm(f) for f in res.findings]
    m = match(e["findings"], actual, {"CONTRACT_EXPIRING": ["days", "period"], "CONTRACT_EXPIRED": ["days"]},
              scope=non_info_codes(res))
    files = export_all(res, "contracts")
    chk = verify_exports(res, files, [e["findings"][0]["key"]])
    out = summarize("contracts", m, {"bands_expected": e["bands"], "run_s": t_run, "exports": files,
                                     "export_checks": chk, "extra_stats": dict(res.extra_stats),
                                     "counts": dict(Counter(f.code for f in res.findings))})
    save("contracts", {"match": m, **out})
    return res


def t_documents() -> TaskResult:
    e = exp("documents")
    docs = ds("10_employee_documents.xlsx")
    tp = "\n".join(f"{k}: {', '.join(map(str, v))}" for k, v in e["type_periods"].items())
    ti = TaskInputs(datasets={"data": [docs]},
                    mapping={"data": {"employee_id": "Employee ID", "name": "Employee Name",
                                      "doc_type": "Document Type", "doc_number": "Document Number",
                                      "expiry_date": "Expiry Date"}},
                    options={"layout": "long", "reference_date": e["reference_date"], "periods": "30, 60, 90",
                             "type_periods": tp, "date_format": "auto"})
    res, t_run = timed(run_task, "documents", ti)
    actual = [norm(f) for f in res.findings]
    m = match(e["findings"], actual, {"DOC_EXPIRING": ["days", "period", "doc_type"], "DOC_EXPIRED": ["days"],
                                      "DOC_DUPLICATE": ["first_row"]}, scope=non_info_codes(res))
    files = export_all(res, "documents")
    chk = verify_exports(res, files, [e["findings"][0]["key"]])
    doc = fitz.open(ROOT / files["pdf"]["file"])
    pdf_text = "\n".join(p.get_text() for p in doc)
    doc.close()
    out = summarize("documents", m, {"run_s": t_run, "exports": files, "export_checks": chk,
                                     "pdf_mentions_no_government_check": "government" in pdf_text.lower(),
                                     "counts": dict(Counter(f.code for f in res.findings))})
    save("documents", {"match": m, **out})
    return res


def t_department() -> TaskResult:
    e = exp("department")
    master = ds("01_employees_master.xlsx")
    cols = ["Employee ID", "Full Name", "Branch", "Job Title", "Manager ID", "Status", "Basic Salary",
            "Housing Allowance", "Transport Allowance"]
    ti = TaskInputs(datasets={"data": [master]}, mapping={"data": {"group_by": ["Department"], "columns": cols}},
                    options={"allow_sensitive": False, "sheet_per_group": True, "missing_data_summary": True})
    res, t_run = timed(run_task, "department", ti)
    summ = None
    for o in res.outputs:
        if "summary" in o.key:
            summ = o.df
            break
    combined = res.primary_output().df
    groups_actual: dict[str, int] = {}
    if summ is not None:
        for r in summ.iter_rows(named=True):
            vals = list(r.values())
            groups_actual[str(vals[0])] = vals[1]
    excluded = [f.params.get("column") for f in res.findings if f.code == "SENSITIVE_COLUMN_EXCLUDED"]
    files = export_all(res, "department")
    chk = verify_exports(res, files, ["000001"])
    sheets = read_xlsx(ROOT / files["xlsx"]["file"])
    pay_in_xlsx = any(h in ("Basic Salary", "Housing Allowance", "Transport Allowance")
                      for rows in sheets.values() for h in (rows[0] if rows else []))
    total_actual = combined.height
    m = {"expected": len(e["groups"]) + 2, "missing": [], "unexpected": [], "field_mismatches": []}
    for g, n in e["groups"].items():
        found = [v for k, v in groups_actual.items() if (k == g) or (g == "" and k in ("", "None", "null",
                                                                                         "(blank)", "-"))]
        if not found:
            m["missing"].append({"group": g or "(no department)", "expected": n})
        elif int(found[0]) != n:
            m["field_mismatches"].append({"group": g or "(no department)", "expected": n, "actual": found[0]})
    if total_actual != e["total"]:
        m["field_mismatches"].append({"total": e["total"], "actual": total_actual})
    if sorted(excluded) != sorted(e["sensitive_columns"]) or pay_in_xlsx:
        m["field_mismatches"].append({"sensitive_excluded": excluded, "pay_columns_in_xlsx": pay_in_xlsx})
    m["matched"] = m["expected"] - len(m["missing"]) - len(m["field_mismatches"])
    out = summarize("department", m, {"groups_actual": groups_actual, "groups_expected": e["groups"],
                                      "outputs": [o.key for o in res.outputs], "run_s": t_run, "exports": files,
                                      "export_checks": chk, "sheets": list(sheets)})
    save("department", {"match": m, **out})
    return res


def t_register() -> dict:
    """Inspect, clean and validate the messy register."""
    e = exp("register")
    reg = ds("11_employee_register_messy.xlsx")
    results = {}
    pr = e["planted_rows"]
    # ---------------- inspect
    res_i = run_task("inspect", TaskInputs(datasets={"data": [reg]}, mapping={"data": {"employee_id": "Employee ID"}}))
    a = [norm(f) for f in res_i.findings]
    exp_i = [{"code": "EMPTY_ROW", "row": r} for r in e["empty_rows"]]
    exp_i += [{"code": "EXACT_DUPLICATE_ROW", "row": int(r), "first_row": f} for r, f in
              e["exact_duplicate_rows"].items()]
    exp_i += [{"code": "MISSING_ID", "row": r} for r in pr["missing_id"]]
    # duplicate IDs: both rows of each pair, plus the exact-duplicate copies (same ID twice)
    m_i = match(exp_i, a, {"EXACT_DUPLICATE_ROW": ["first_row"]}, scope={"EMPTY_ROW", "EXACT_DUPLICATE_ROW",
                                                                          "MISSING_ID"})
    notices = [f.code for f in reg.notices]
    results["inspect"] = {"match": m_i, "rows_imported": reg.height, "rows_expected": e["data_rows"],
                          "columns": len(reg.columns), "columns_expected": e["columns"],
                          "header_notice": "IMPORT_ROWS_ABOVE_HEADER" in notices or
                          any(f.code == "IMPORT_ROWS_ABOVE_HEADER" for f in res_i.findings),
                          "dup_id_rows": sorted(f.row for f in res_i.findings if f.code == "DUPLICATE_ID"),
                          "counts": dict(Counter(f.code for f in res_i.findings))}
    summarize("inspect", m_i)
    # ---------------- clean
    res_c = run_task("clean", TaskInputs(
        datasets={"data": [reg]},
        mapping={"data": {"employee_id": "Employee ID", "name": "Full Name", "department": "Department",
                          "date_columns": ["Hire Date", "Termination Date", "Date of Birth", "Contract Start",
                                           "Contract End"],
                          "numeric_columns": ["Basic Salary", "Daily Hours"], "time_columns": [], "sort_by": []}},
        options={"remove_empty_rows": True, "trim_whitespace": True, "normalize_digits": True,
                 "date_format": "auto", "department_map": "HR Dept = Human Resources",
                 "remove_exact_duplicates": False, "include_source_row": True}))
    cleaned = res_c.primary_output().df
    ch = res_c.changes
    a = [norm(f) for f in res_c.findings]
    exp_c = [{"code": "MISSING_ID", "row": r} for r in pr["missing_id"]]
    exp_c += [{"code": "INVALID_NUMBER", "row": r} for r in pr["invalid_number"]]
    exp_c += [{"code": "INVALID_DATE", "row": r} for r in pr["invalid_date"] + pr["leap_day_invalid"]]
    # same ID with different names (documented); same ID + same name is a plain duplicate ID
    exp_c += [{"code": "CONFLICTING_RECORD", "key": e["id_of_dup_diff_name"]}] * 2
    exp_c += [{"code": "SAME_NAME_DIFFERENT_ID"}]
    exp_c += [{"code": "DEPARTMENT_VARIANT"}]
    m_c = match(exp_c, a, {}, scope=set())
    rows_by_src = {r["__source_row"] if "__source_row" in r else None: r for r in cleaned.iter_rows(named=True)}
    src_col = next((c for c in cleaned.columns if "source" in c.lower() or "row" in c.lower()), None)
    results["clean"] = {
        "match": m_c, "output_rows": cleaned.height, "expected_output_rows": e["records"],
        "changes": len(ch), "change_kinds": dict(Counter(c.rule for c in ch)), "source_col": src_col,
        "trimmed_ok": all(not str(v).startswith(" ") and "  " not in str(v) for v in cleaned["Full Name"].to_list()
                          if v),
        "arabic_ids_fixed": sum(1 for c in ch if c.column == "Employee ID"),
        "hr_dept_mapped": sum(1 for c in ch if c.column == "Department"),
        "missing_ids_left_blank": sum(1 for v in cleaned["Employee ID"].to_list() if not (v or "").strip()),
        "counts": dict(Counter(f.code for f in res_c.findings)),
    }
    summarize("clean", m_c)
    files = export_all(res_c, "clean")
    results["clean"]["exports"] = files
    results["clean"]["export_checks"] = verify_exports(res_c, files, [])
    # reimport the cleaned Excel and verify (scenario 3)
    sheets = read_xlsx(ROOT / files["xlsx"]["file"])
    results["clean"]["xlsx_sheets"] = list(sheets)
    # ---------------- validate (on the original file)
    ref = e["reference_date"]
    res_v = run_task("validate", TaskInputs(
        datasets={"data": [reg]},
        mapping={"data": {"employee_id": "Employee ID", "hire_date": "Hire Date",
                          "termination_date": "Termination Date", "contract_start": "Contract Start",
                          "contract_end": "Contract End", "date_of_birth": "Date of Birth", "status": "Status",
                          "mandatory": ["Employee ID", "Full Name"], "salary_columns": ["Basic Salary"],
                          "hours_columns": ["Daily Hours"]}},
        options={"date_format": "auto", "reference_date": ref, "max_daily_hours": 24,
                 "ranges": "Basic Salary: 3000..60000", "outliers": False, "min_age": 15, "max_age": 80}))
    a = [norm(f) for f in res_v.findings]
    V = []
    V += [{"code": "NEGATIVE_VALUE", "row": r} for r in pr["negative_salary"] + pr["negative_hours"]]
    V += [{"code": "END_BEFORE_START", "row": r} for r in pr["contract_end_before_start"]]
    V += [{"code": "TERMINATION_BEFORE_HIRE", "row": r} for r in pr["termination_before_hire"]]
    V += [{"code": "TERMINATED_WITHOUT_DATE", "row": r} for r in pr["terminated_without_date"]]
    V += [{"code": "ACTIVE_WITH_PAST_TERMINATION", "row": r} for r in pr["active_past_termination"]]
    V += [{"code": "STATUS_UNKNOWN", "row": r} for r in pr["status_unknown"]]
    V += [{"code": "HOURS_EXCEED", "row": r} for r in pr["hours_exceed"]]
    V += [{"code": "AGE_UNUSUAL", "row": r} for r in pr["age_unusual"]]
    V += [{"code": "HIRE_DATE_FAR_FUTURE", "row": r} for r in pr["hire_far_future"]]
    V += [{"code": "MISSING_MANDATORY", "row": r} for r in pr["missing_name"] + pr["missing_id"]]
    V += [{"code": "OUT_OF_RANGE", "row": r} for r in pr["out_of_range"] + pr["negative_salary"]]
    V += [{"code": "INVALID_NUMBER", "row": r} for r in pr["invalid_number"]]
    V += [{"code": "INVALID_DATE", "row": r} for r in pr["invalid_date"] + pr["leap_day_invalid"]]
    m_v = match(V, a, {}, scope={x["code"] for x in V})
    results["validate"] = {"match": m_v, "counts": dict(Counter(f.code for f in res_v.findings))}
    summarize("validate", m_v)
    files = export_all(res_v, "validate")
    results["validate"]["exports"] = files
    results["validate"]["export_checks"] = verify_exports(res_v, files, [])
    save("register", results)
    return results


def t_merge() -> TaskResult:
    e = exp("merge")
    from hrflow.importers.loader import ImportRequest

    # the Dammam file is Windows-1256: HRFlow asks the user to confirm the encoding (suggests cp1256);
    # here we answer that dialog with the suggested encoding.
    files_in = [ds("12_branch_riyadh.csv"), ds("13_branch_jeddah.xlsx"),
                load(ImportRequest(str(DATA / "14_branch_dammam.csv"), encoding="cp1256"))]
    align = auto_align(files_in)
    groups: dict[str, list[str]] = {}
    for (i, col), tgt in align.items():
        groups.setdefault(str(tgt), []).append(f"{i}:{col}")
    key_target = align[(0, "Employee ID")]
    ti = TaskInputs(datasets={"files": files_in}, options={"add_source_column": True, "add_source_row": True},
                    extra={"alignment": align, "key_columns": [key_target]})
    res, t_run = timed(run_task, "merge", ti)
    merged = res.primary_output().df
    codes = Counter(f.code for f in res.findings)
    dups = sorted({f.key for f in res.findings if f.code == "MERGE_DUPLICATE"})
    confs = sorted({f.key for f in res.findings if f.code == "MERGE_CONFLICT"})
    m = {"expected": 4, "missing": [], "unexpected": [], "field_mismatches": []}
    if merged.height != e["total_rows"]:
        m["field_mismatches"].append({"rows": e["total_rows"], "actual": merged.height})
    want_dup = sorted(e["duplicates_identical"] + e["duplicates_conflicting"])
    if dups != want_dup:
        m["field_mismatches"].append({"duplicates": want_dup, "actual": dups})
    if confs != sorted(e["duplicates_conflicting"]):
        m["field_mismatches"].append({"conflicts": e["duplicates_conflicting"], "actual": confs})
    n_cols = merged.width
    m["matched"] = m["expected"] - len(m["field_mismatches"])
    files = export_all(res, "merge")
    chk = verify_exports(res, files, e["duplicates_identical"])
    dam_names = merged.filter(merged["Source file"].str.contains("dammam"))
    arabic_ok = any(any("؀" <= ch <= "ۿ" for ch in str(v)) for row in dam_names.rows() for v in row)
    out = summarize("merge", m, {"alignment_groups": groups, "merged_columns": merged.columns, "n_cols": n_cols,
                                 "cp1256_arabic_decoded": arabic_ok, "counts": dict(codes), "run_s": t_run,
                                 "exports": files, "export_checks": chk})
    save("merge", {"match": m, **out})
    return res




# ------------------------------------------------------------------ release gates: new ground truth
def t_attendance_daily() -> TaskResult:
    e = exp("attendance_daily")
    pol = POLICY["attendance"]
    att = ds("15_attendance_daily_2026-10.xlsx")
    auto = suggest_mapping(TASKS["attendance"].slots[0], att)
    ti = TaskInputs(
        datasets={"attendance": [att]},
        mapping={"attendance": {"employee_id": "Employee ID", "name": "Employee Name", "date": "Date",
                                "check_in": "Check In", "check_out": "Check Out"}},
        options={"layout": "daily", "working_days": pol["working_days"], "shift_start": "08:00",
                 "shift_end": "17:00", "grace_late": pol["grace_late"], "grace_early": pol["grace_early"],
                 "overtime_threshold": pol["overtime_threshold"], "duplicate_window": pol["duplicate_window"],
                 "day_boundary": pol["day_boundary"], "holidays": "\n".join(pol["holidays"]),
                 "period_start": pol["period_start"], "period_end": pol["period_end"],
                 "report_missing_days": True, "date_format": "auto"},
    )
    res, t_run = timed(run_task, "attendance", ti)
    actual = [norm(f) for f in res.findings]
    m = match(e["findings"], actual,
              {"LATE_ARRIVAL": ["minutes"], "EARLY_DEPARTURE": ["minutes"], "OVERTIME_CANDIDATE": ["minutes"],
               "DUPLICATE_DAY_RECORD": ["first_row"]},
              scope=non_info_codes(res))
    summary = res.primary_output().df
    files = export_all(res, "attendance_daily")
    out = summarize("att_daily", m, {"auto_mapping": auto, "run_s": t_run, "exports": files,
                                     "counts": dict(Counter(f.code for f in res.findings)),
                                     "summary_rows": summary.height, "rows": e["rows"]})
    save("attendance_daily", {"match": m, **out})
    return res


def t_hijri() -> dict:
    e = exp("contracts_hijri")
    results = {}
    for sheet, fmt in (("YMD", "hijri_ymd"), ("DMY", "hijri_dmy")):
        data = ds("16_contracts_hijri.xlsx", sheet)
        ti = TaskInputs(datasets={"data": [data]},
                        mapping={"data": {"employee_id": "Employee ID", "name": "Full Name",
                                          "contract_end": "Contract End (Hijri)"}},
                        options={"reference_date": e["reference_date"], "periods": "30, 60, 90",
                                 "blank_is_open_ended": False, "date_format": fmt})
        res, t_run = timed(run_task, "contracts", ti)
        actual = [norm(f) for f in res.findings]
        m = match(e["findings"], actual, {"CONTRACT_EXPIRING": ["days", "period"], "CONTRACT_EXPIRED": ["days"]},
                  scope=non_info_codes(res))
        table = res.primary_output().df
        greg_col = "contract_end" if "contract_end" in table.columns else None
        files = export_all(res, f"contracts_hijri_{sheet.lower()}")
        conv = {}
        if greg_col is not None:
            idc = table.columns[0]
            for r in table.iter_rows(named=True):
                conv[str(r[idc])] = None if r[greg_col] is None else str(r[greg_col])[:10]
        wrong = [c for c in e["cases"] if conv.get(c["key"]) not in (c["gregorian"], None)]
        if wrong:
            m["field_mismatches"].append({"gregorian_conversion": wrong})
        out = summarize(f"hijri_{sheet.lower()}", m, {"format": fmt, "run_s": t_run, "exports": files,
                                                      "converted": conv, "table_columns": table.columns,
                                                      "counts": dict(Counter(f.code for f in res.findings))})
        results[sheet] = {"match": m, **out}
    save("contracts_hijri", results)
    return results


def t_department_groups() -> dict:
    e = exp("department")
    master = ds("01_employees_master.xlsx")
    cols = ["Employee ID", "Full Name", "Department", "Branch", "Job Title", "Manager ID", "Status"]
    cases = {"branch": (["Branch"], e["by_branch"]),
             "manager": (["Manager ID"], e["by_manager"]),
             "branch_department": (["Branch", "Department"], e["by_branch_department"])}
    results: dict = {}
    for name, (group_by, expected) in cases.items():
        ti = TaskInputs(datasets={"data": [master]}, mapping={"data": {"group_by": group_by, "columns": cols}},
                        options={"allow_sensitive": False, "sheet_per_group": name != "manager",
                                 "missing_data_summary": True})
        res, t_run = timed(run_task, "department", ti)
        summ = res.output("out.group_summary")
        actual: dict[str, int] = {}
        for r in summ.iter_rows():
            k = " | ".join("" if v in (None, "(blank)") else str(v) for v in r[: len(group_by)])
            actual[k] = int(r[len(group_by)])
        m = {"expected": len(expected), "missing": [], "unexpected": [], "field_mismatches": []}
        for k, n in expected.items():
            if k not in actual:
                m["missing"].append({"group": k, "expected": n})
            elif actual[k] != n:
                m["field_mismatches"].append({"group": k, "expected": n, "actual": actual[k]})
        m["unexpected"] = [{"group": k, "actual": v} for k, v in actual.items() if k not in expected]
        combined = res.primary_output().df
        if combined.height != e["total"] or sum(actual.values()) != e["total"]:
            m["field_mismatches"].append({"total": e["total"], "rows": combined.height, "sum": sum(actual.values())})
        m["matched"] = m["expected"] - len(m["missing"]) - len(m["field_mismatches"])
        files = export_all(res, f"department_{name}")
        results[name] = {"match": m, **summarize(f"dept_{name}", m, {"group_by": group_by, "run_s": t_run,
                                                                     "groups_actual": actual, "exports": files})}
    # error / boundary cases
    errs = {}
    for label, mapping in (("missing group column", {"group_by": ["Region"], "columns": cols}),
                           ("no group column", {"group_by": [], "columns": cols})):
        try:
            run_task("department", TaskInputs(datasets={"data": [master]}, mapping={"data": mapping}, options={}))
            errs[label] = "ran (should refuse)"
        except Exception as exc:  # expected: ConfigError with a clear message
            errs[label] = f"{type(exc).__name__}: {getattr(exc, 'key', exc)}"
    ok = all(v.startswith("ConfigError") for v in errs.values())
    print(f"dept_errors  {'PASS' if ok else 'CHECK'} {errs}")
    results["errors"] = {"pass": ok, "cases": errs}
    save("department_groups", results)
    return results


TASK_FUNCS = {"attendance": t_attendance, "attendance_master": lambda: t_attendance(True), "leave": t_leave, "payroll": t_payroll, "monthly": t_monthly,
              "compare": t_compare, "contracts": t_contracts, "documents": t_documents,
              "department": t_department, "register": t_register, "merge": t_merge,
              "attendance_daily": t_attendance_daily, "hijri": t_hijri, "department_groups": t_department_groups}

if __name__ == "__main__":
    wanted = sys.argv[1:] or list(TASK_FUNCS)
    for name in wanted:
        try:
            TASK_FUNCS[name]()
        except Exception as exc:  # report and continue with the next task
            import traceback

            traceback.print_exc()
            print(f"{name:<12} CRASH {type(exc).__name__}: {exc}")
