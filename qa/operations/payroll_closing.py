"""Independent validation of a payroll monthly closing on the synthetic Horizon company (1,000 employees).

1. Copies the October/September payroll, the employee master and approved overtime to a scratch folder.
2. Runs a complete operation through HRFlow's service layer with a scripted, documented set of review
   decisions (corrections, a rejected correction, a duplicate decision, an exclusion, confirmations and
   recorded exceptions), resolving the issues the corrections introduce, then prepares the package.
3. Checks the package WITHOUT HRFlow code: the expected proposed payroll is built here from the raw
   spreadsheet cells (openpyxl) plus this script's own list of intended changes, and compared cell by
   cell (amounts as exact decimals); IDs, totals, the change file, pending/resolved files, audit log,
   manifest checksums (hashlib), the PDF text (PyMuPDF) and the untouched source files are verified.

Run:  .venv\\Scripts\\python qa\\operations\\payroll_closing.py
Writes docs/operations/results/payroll_validation.json and keeps the package in
docs/operations/outputs/payroll/ (synthetic data only).
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("HRFLOW_HOME", tempfile.mkdtemp(prefix="hrflow-qa-home-"))

from openpyxl import load_workbook  # noqa: E402

import hrflow  # noqa: E402,F401  (selects the Polars runtime)
from hrflow.importers.loader import ImportRequest  # noqa: E402
from hrflow.operations import cases as C  # noqa: E402
from hrflow.operations.closing import evaluate, generate_package  # noqa: E402
from hrflow.operations.model import Action, CaseState  # noqa: E402
from hrflow.operations.service import OperationService, import_file  # noqa: E402
from hrflow.operations.store import OperationStore  # noqa: E402

DATA = ROOT / "qa" / "horizon" / "data"
OUT = ROOT / "docs" / "operations"
FILES = {
    "current": "05_payroll_2026-10.xlsx",
    "previous": "06_payroll_2026-09.xlsx",
    "master": "01_employees_master.xlsx",
    "overtime": "07_overtime_approved_2026-10.xlsx",
}
MONEY = ["Basic Salary", "Housing Allowance", "Transport Allowance", "Overtime Amount", "Gross Pay"]
COMPONENTS = ["Basic Salary", "Housing Allowance", "Transport Allowance", "Overtime Amount"]
WHO = "QA script"
checks: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    checks.append({"check": name, "passed": bool(ok), "detail": detail})
    line = ("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail else "")
    print(line.encode("ascii", "replace").decode())


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def raw_rows(path: Path) -> tuple[list[str], list[list[str | None]]]:
    wb = load_workbook(path, read_only=True, data_only=True)
    rows = [[None if v is None else str(v) for v in r] for r in wb.worksheets[0].iter_rows(values_only=True)]
    wb.close()
    return [str(h) for h in rows[0]], rows[1:]


def D(v: object) -> Decimal:
    """Exact value of an amount cell; thousands separators ("1,250,000.75") are formatting, not value."""
    if v in (None, ""):
        return Decimal(0)
    s = str(v).strip()
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    return Decimal(s)


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="hrflow-ops-qa-"))
    inputs = work / "inputs"
    inputs.mkdir()
    for f in FILES.values():
        shutil.copy2(DATA / f, inputs / f)
    before = {r: sha(inputs / f) for r, f in FILES.items()}

    header, src = raw_rows(inputs / FILES["current"])
    _ph, prev = raw_rows(inputs / FILES["previous"])
    col = {h: i for i, h in enumerate(header)}
    prev_by_id = {r[0]: r for r in prev if r[0]}
    row_of = {}  # spreadsheet row number -> raw row
    for i, r in enumerate(src, start=2):
        row_of[i] = r

    store = OperationStore(work / "state" / "ops.db")
    svc = OperationService(store)
    op = svc.create(
        "payroll",
        "2026-10",
        str(work / "workspace"),
        "October 2026 — Payroll Closing (QA)",
        {"change_threshold_pct": "10", "max_decimals": 2},
        WHO,
    )
    ds = {}
    t0 = time.perf_counter()
    for role, f in FILES.items():
        req = ImportRequest(str(inputs / f))
        d, size, digest = import_file(req)
        svc.register(op, role, req, d, size, digest, WHO)
        ds[role] = d
        m = svc.suggest(op, role, d)
        if role == "current":
            m["required_columns"] = ["Employee Name"]  # company policy used by the QA ground truth
        store.save_mapping(op.id, role, m, None, WHO)
    op = store.operation(op.id)
    review = svc.mapping_review(op, ds, store.mappings(op.id))
    if review.needs_confirmation:
        store.save_mapping(op.id, "current", store.mapping(op.id, "current"), review.fingerprint, WHO)
    res = svc.compute(store.operation(op.id), ds)
    _run, _sync = svc.record_run(store.operation(op.id), ds, res, svc.stamp())
    t_checks = time.perf_counter() - t0
    cases = svc.cases_for(store.operation(op.id))
    check(
        "findings match the Horizon ground truth count",
        len(res.findings) == 84,
        f"{len(res.findings)} findings",
    )
    check("one case per finding (duplicate rows grouped)", len(cases) == 83, f"{len(cases)} cases")

    # ---------------------------------------------------------------- scripted decisions
    intended: dict[tuple[int, str], str] = {}  # (row, column) -> new value, maintained by this script
    excluded: set[int] = set()

    def find(code: str, key: str | None = None, column: str | None = None):
        for c in svc.cases_for(store.operation(op.id)):
            if (
                c.code == code
                and (key is None or c.employee_key == key)
                and (column is None or c.column == column)
            ):
                return c
        raise SystemExit(f"case not found {code} {key} {column}")

    def act(case, action, reason="", value=None, retain=None):
        return C.decide(store, case.id, action, case.version, reason, WHO, value=value, retain_row=retain)

    def correct(case, value: str, reason: str) -> None:
        c = act(case, Action.PROPOSE, reason, value=value)
        act(c, Action.ACCEPT)
        intended[(case.row, case.column)] = str(Decimal(value)) if case.code in C.MONEY_CODES else value

    # duplicate 000479: keep the first record (row 371); row 984 is left out after acceptance
    dup = find("PAYROLL_DUPLICATE", "000479")
    act(act(dup, Action.PROPOSE, "second export of the same line", retain=371), Action.ACCEPT)
    excluded.add(984)
    # missing employee ID on row 985
    mid = find("PAYROLL_MISSING_ID")
    existing = {r[0] for r in src if r[0]}
    new_id = "009999"
    assert new_id not in existing
    correct(mid, new_id, "ID confirmed by the branch office")
    # negative housing allowance -> positive value
    neg = find("PAYROLL_NEGATIVE_AMOUNT", "000211")
    correct(neg, str(abs(D(neg.original_value))), "sign typed wrongly")
    # invalid transport allowance -> last month's value
    inv = find("PAYROLL_INVALID_AMOUNT", "000195")
    correct(inv, prev_by_id["000195"][col["Transport Allowance"]], "restored from September payroll")
    # three decimals -> two decimals (rounded half up)
    for column in ("Basic Salary", "Gross Pay"):
        p = find("PAYROLL_PRECISION", "000504", column)
        correct(
            p, str(D(p.original_value).quantize(Decimal("0.01"), ROUND_HALF_UP)), "currency has 2 decimals"
        )
    # +50 % basic salary for 000575: back to the September value
    up = find("PAYROLL_UNEXPECTED_CHANGE", "000575", "Basic Salary")
    correct(up, prev_by_id["000575"][col["Basic Salary"]], "increase not approved")
    # a proposed correction that is rejected: the original value must stay in the output
    rej = find("PAYROLL_UNEXPECTED_CHANGE", "000059", "Basic Salary")
    rej = act(rej, Action.PROPOSE, "suspected typo", value=prev_by_id["000059"][col["Basic Salary"]])
    rej = act(rej, Action.REJECT, "promotion letter found")
    act(rej, Action.CONFIRM, "promotion approved 2026-09-25")
    # gross totals that do not add up: recompute two of them
    for key in ("000886", "000852"):
        t = find("PAYROLL_TOTAL_MISMATCH", key)
        r = row_of[t.row]
        total = sum((D(r[col[c]]) for c in COMPONENTS), Decimal(0))
        correct(t, str(total.quantize(Decimal("0.01"))), "gross recomputed from components")
    # a missing name is filled in
    mf = find("PAYROLL_MISSING_FIELD", "000544", "Employee Name")
    correct(mf, "Nadia Omar Saleh", "name from the employee master")
    # a terminated employee is left out of the proposed payroll
    term = find("PAYROLL_TERMINATED_EMPLOYEE", "000183")
    act(act(term, Action.PROPOSE, "terminated 2026-09-15; final settlement paid separately"), Action.ACCEPT)
    excluded.add(term.row)

    def settle_rest() -> None:
        for c in svc.cases_for(store.operation(op.id)):
            if c.resolved or c.state == CaseState.PROPOSED:
                continue
            if c.critical:
                act(c, Action.CONFIRM, "checked against the signed payroll register")
            elif not c.exception_reason:
                act(c, Action.EXCEPTION, "follow up with the branch next month")

    # introduced issues (corrected components no longer match gross): fix gross from the corrected values
    for _round in range(4):
        rep = evaluate(svc, store.operation(op.id), ds)
        introduced = [
            c for c in svc.cases_for(store.operation(op.id)) if c.task == "payroll.output" and c.outstanding
        ]
        for c in introduced:
            if c.code == "PAYROLL_TOTAL_MISMATCH":
                r = row_of[c.row]
                vals = [D(intended.get((c.row, k), r[col[k]])) for k in COMPONENTS]
                correct(
                    c,
                    str(sum(vals, Decimal(0)).quantize(Decimal("0.01"))),
                    "gross follows corrected components",
                )
        settle_rest()
        rep = evaluate(svc, store.operation(op.id), ds)
        if rep.ready:
            break
    check(
        "closing gates pass after the documented decisions",
        rep.ready,
        ", ".join(f"{c.id}={c.status}" for c in rep.checks if c.status not in ("pass", "exception")),
    )
    t1 = time.perf_counter()
    pkg = generate_package(svc, store.operation(op.id), ds, "en", WHO)
    t_pkg = time.perf_counter() - t1
    folder = Path(pkg.folder)
    check("package verified by HRFlow itself", pkg.status == "valid")

    # ---------------------------------------------------------------- independent verification
    exp_rows = []
    for rnum, r in row_of.items():
        if rnum in excluded:
            continue
        exp_rows.append([intended.get((rnum, h), r[i]) for i, h in enumerate(header)])
    got_header, got = raw_rows(folder / "Payroll_Proposed_For_Import.xlsx")
    check("proposed file has the source columns in order", got_header == header)
    check(
        "record count = source − accepted exclusions",
        len(got) == len(src) - len(excluded),
        f"{len(got)} = {len(src)} − {len(excluded)}",
    )
    mism = 0
    for g, e in zip(got, exp_rows, strict=False):
        for h, gv, ev in zip(header, g, e, strict=True):
            if h in MONEY:
                if D(gv) != D(ev):
                    mism += 1
            elif (gv or None) != (ev or None):
                mism += 1
    check(
        "every cell equals source + intended changes (amounts exact)",
        mism == 0 and len(got) == len(exp_rows),
        f"{mism} differing cells",
    )
    check(
        "employee IDs exact (leading zeros kept)",
        sorted(str(r[0]) for r in got if r[0]) == sorted(str(r[0]) for r in exp_rows if r[0]),
    )
    for h in MONEY:
        gt = sum((D(r[col[h]]) for r in got), Decimal(0))
        et = sum((D(r[col[h]]) for r in exp_rows), Decimal(0))
        check(f"total {h} exact", gt == et, f"{gt}")
    rej_row = rej.row
    got_by_row = dict(zip([n for n in row_of if n not in excluded], got, strict=True))
    kept, original = got_by_row[rej_row][col["Basic Salary"]], row_of[rej_row][col["Basic Salary"]]
    check("rejected correction not applied", D(kept) == D(original), f"{original} kept")
    _ch_header, ch = raw_rows(folder / "Payroll_Changes.xlsx")
    wb = load_workbook(folder / "Payroll_Changes.xlsx", read_only=True)
    sheets = [ws.title for ws in wb.worksheets]
    excl_rows = [list(r) for r in wb.worksheets[1].iter_rows(values_only=True)][1:]
    wb.close()
    applied = {(int(r[4]), r[5]): r[7] for r in ch}
    check(
        "change file lists exactly the intended changes",
        {k: (str(D(v)) if k[1] in MONEY else v) for k, v in applied.items()} == intended,
        f"{len(applied)} changes on sheet '{sheets[0]}'",
    )
    check(
        "exclusion sheet lists exactly the excluded rows",
        sorted(int(r[4]) for r in excl_rows) == sorted(excluded),
    )
    _h, pending = raw_rows(folder / "Exceptions_Pending.xlsx")
    _h, resolved = raw_rows(folder / "Exceptions_Resolved.xlsx")
    all_cases = svc.cases_for(store.operation(op.id))
    check(
        "pending + resolved files cover every case",
        len(pending) + len(resolved) == len(all_cases),
        f"{len(pending)} pending, {len(resolved)} resolved, {len(all_cases)} cases",
    )
    check("pending cases carry their recorded reason", all(r[11] for r in pending))
    with (folder / "Change_Audit_Log.csv").open(encoding="utf-8-sig", newline="") as fh:
        audit = list(csv.reader(fh))[1:]
    check(
        "audit log holds every decision",
        len(audit) == len(store.all_decisions(op.id)),
        f"{len(audit)} decisions",
    )
    check(
        "audit log keeps the rejected proposal",
        any(r[1] == rej.id and r[2] == "Correction rejected" for r in audit),
    )
    man = json.loads((folder / "Package_Manifest.json").read_text("utf-8"))
    hashes_ok = all(sha(folder / o["file"]) == o["sha256"] for o in man["outputs"])
    check("manifest checksums match the files", hashes_ok)
    check(
        "manifest input fingerprints = the source files",
        {i["role"]: i["sha256"] for i in man["inputs"]} == before,
    )
    text = json.dumps(man, ensure_ascii=False)
    leaked = [v for r in src[:200] for v in (r[0], r[1]) if v and len(v) > 3 and v in text]
    check("manifest contains no employee IDs or names", not leaked, f"{len(leaked)} found")
    try:
        import pymupdf

        doc = pymupdf.open(folder / "Monthly_Closing_Summary.pdf")
        pdf_text = "\n".join(p.get_text() for p in doc)
        check(
            "summary PDF renders and states its nature",
            doc.page_count >= 1 and "not a payment instruction" in pdf_text,
            f"{doc.page_count} page(s)",
        )
        check(
            "summary PDF reconciliation figures",
            f"{len(src)} in the source" in pdf_text and f"{len(got)} in the proposed output" in pdf_text,
        )
    except ImportError:
        check("summary PDF rendered (PyMuPDF not installed)", False)
    after = {r: sha(inputs / f) for r, f in FILES.items()}
    check("source files unchanged", after == before)

    # keep the generated package (synthetic data) as evidence
    keep = OUT / "outputs" / "payroll"
    if keep.exists():
        shutil.rmtree(keep)
    shutil.copytree(folder, keep)
    result = {
        "dataset": "qa/horizon (synthetic, 1,000 employees)",
        "operation": {
            "period": op.period,
            "cases": len(all_cases),
            "decisions": len(audit),
            "intended_changes": len(intended),
            "excluded_rows": sorted(excluded),
        },
        "timings_s": {"import_and_checks": round(t_checks, 2), "package_write_and_verify": round(t_pkg, 2)},
        "package_files": sorted(p.name for p in folder.iterdir()),
        "checks": checks,
        "passed": sum(c["passed"] for c in checks),
        "total": len(checks),
    }
    (OUT / "results").mkdir(parents=True, exist_ok=True)
    (OUT / "results" / "payroll_validation.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n{result['passed']}/{result['total']} checks passed")
    store.close()
    return 0 if result["passed"] == result["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
