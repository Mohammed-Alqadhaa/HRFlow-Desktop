"""Independent validation of an attendance & leave monthly closing on the synthetic Horizon punch log.

Runs the operation through HRFlow's service layer with the company policy of qa/horizon/policy.json,
proposes check-out times for the first 5 missing check-outs (and check-in times for the first 3
missing check-ins), records the other decisions, prepares the package and then verifies it WITHOUT
HRFlow code: the expected corrected punch log is the raw source rows (openpyxl) plus this script's
own list of added punches; it is compared row by row; the engine's re-check must have lost exactly
those missing-punch findings; the change file, manifest checksums and untouched sources are checked.

Run:  .venv\\Scripts\\python qa\\operations\\attendance_closing.py
Writes docs/operations/results/attendance_validation.json and docs/operations/outputs/attendance/.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("HRFLOW_HOME", tempfile.mkdtemp(prefix="hrflow-qa-home-"))

from openpyxl import load_workbook  # noqa: E402

import hrflow  # noqa: E402,F401
from hrflow.importers.loader import ImportRequest  # noqa: E402
from hrflow.operations import cases as C  # noqa: E402
from hrflow.operations.closing import evaluate, generate_package  # noqa: E402
from hrflow.operations.model import Action, CaseState  # noqa: E402
from hrflow.operations.service import OperationService, import_file  # noqa: E402
from hrflow.operations.store import OperationStore  # noqa: E402

DATA = ROOT / "qa" / "horizon" / "data"
OUT = ROOT / "docs" / "operations"
FILES = {
    "attendance": "02_attendance_punches_2026-10.xlsx",
    "schedule": "03_shift_schedule.xlsx",
    "leave": "04_leave_requests_2026-10.xlsx",
    "master": "01_employees_master.xlsx",
}
WHO = "QA script"
checks: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    checks.append({"check": name, "passed": bool(ok), "detail": detail})
    print(
        (("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail else ""))
        .encode("ascii", "replace")
        .decode()
    )


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cell(v: object) -> str | None:
    if v is None or v == "":
        return None
    if isinstance(v, dt.datetime):
        return v.date().isoformat() if v.time() == dt.time() else v.isoformat(sep=" ")
    return str(v)


def raw(path: Path) -> tuple[list[str], list[list[str | None]]]:
    wb = load_workbook(path, read_only=True, data_only=True)
    rows = [[cell(v) for v in r] for r in wb.worksheets[0].iter_rows(values_only=True)]
    wb.close()
    return [str(h) for h in rows[0]], rows[1:]


def main() -> int:
    policy = json.loads((ROOT / "qa" / "horizon" / "policy.json").read_text("utf-8"))["attendance"]
    work = Path(tempfile.mkdtemp(prefix="hrflow-ops-att-"))
    inputs = work / "inputs"
    inputs.mkdir()
    for f in FILES.values():
        shutil.copy2(DATA / f, inputs / f)
    before = {r: sha(inputs / f) for r, f in FILES.items()}
    expected_gt = json.loads((ROOT / "qa" / "horizon" / "expected" / "attendance.json").read_text("utf-8"))

    store = OperationStore(work / "state" / "ops.db")
    svc = OperationService(store)
    options = {
        "working_days": policy["working_days"],
        "shift_start": policy["default_shift"][0],
        "shift_end": policy["default_shift"][1],
        "grace_late": policy["grace_late"],
        "grace_early": policy["grace_early"],
        "overtime_threshold": policy["overtime_threshold"],
        "duplicate_window": policy["duplicate_window"],
        "day_boundary": policy["day_boundary"],
        "holidays": "\n".join(policy["holidays"]),
        "report_missing_days": True,
    }
    op = svc.create(
        "attendance", "2026-10", str(work / "ws"), "October 2026 — Attendance & Leave (QA)", options, WHO
    )
    ds = {}
    for role, f in FILES.items():
        req = ImportRequest(str(inputs / f))
        d, size, digest = import_file(req)
        svc.register(op, role, req, d, size, digest, WHO)
        ds[role] = d
        store.save_mapping(op.id, role, svc.suggest(op, role, d), None, WHO)
    op = store.operation(op.id)
    results = svc.compute_all(op, ds)
    svc.record_run(op, ds, results, svc.stamp())
    check(
        "attendance findings match the Horizon ground truth",
        len(results["attendance"].findings) == len(expected_gt["findings"]),
        f"{len(results['attendance'].findings)} / {len(expected_gt['findings'])}",
    )
    check(
        "leave reconciliation ran in the same operation",
        "leave" in results,
        f"{len(results.get('leave').findings) if 'leave' in results else 0} leave findings",
    )
    cases = svc.cases_for(store.operation(op.id))
    check(
        "cases created for both engines",
        {c.task for c in cases} >= {"attendance", "leave"},
        f"{len(cases)} cases",
    )

    header, src = raw(inputs / FILES["attendance"])
    col = {h: i for i, h in enumerate(header)}
    by_row = dict(enumerate(src, start=2))
    added: dict[str, list[str | None]] = {}  # case id -> this script's expectation of the new punch row
    fixed: dict[str, tuple[str, str, str]] = {}
    outs = sorted(
        (c for c in cases if c.code == "MISSING_CHECK_OUT"), key=lambda c: (c.employee_key, c.date)
    )[:5]
    ins = sorted((c for c in cases if c.code == "MISSING_CHECK_IN"), key=lambda c: (c.employee_key, c.date))[
        :3
    ]
    for c in outs + ins:
        t = "17:00" if c.code == "MISSING_CHECK_OUT" else "08:00"
        c = C.decide(store, c.id, Action.PROPOSE, c.version, "supervisor confirmed the time", WHO, value=t)
        C.decide(store, c.id, Action.ACCEPT, c.version, "", WHO)
        tmpl = list(by_row[c.row])
        tmpl[col["Time"]] = t
        tmpl[col["Direction"]] = "OUT" if c.code == "MISSING_CHECK_OUT" else "IN"
        added[c.id] = tmpl
        fixed[c.id] = (c.code, c.employee_key or "", c.date or "")
    for c in svc.cases_for(store.operation(op.id)):
        if c.resolved or c.state == CaseState.PROPOSED:
            continue
        C.decide(
            store,
            c.id,
            Action.CONFIRM if c.critical else Action.EXCEPTION,
            c.version,
            "reviewed with the department manager",
            WHO,
        )
    rep = evaluate(svc, store.operation(op.id), ds)

    # Night shifts (check-in in the evening): a 17:00 check-out on the same day does not close the shift.
    # Expected independently from the raw rows: the corrected day's existing punch is after the proposed time.
    def evening_in(cid: str) -> bool:
        code, key, day = fixed[cid]
        times = [r[col["Time"]] for r in src if r[col["Employee ID"]] == key and r[col["Date"]] == day]
        proposed = added[cid][col["Time"]] or ""
        return code == "MISSING_CHECK_OUT" and any((t or "") > proposed for t in times)

    expected_ineffective = sorted(cid for cid in fixed if evening_in(cid))
    gate = rep.check("output_recheck")
    check(
        "gate refuses corrections that do not resolve their finding",
        sorted(gate.blockers) == expected_ineffective and gate.status == "fail",
        f"{len(gate.blockers)} refused: night-shift days",
    )
    for cid in gate.blockers:  # reopened and kept open with a reason; the added punch disappears
        c = store.case(cid)
        c = C.decide(
            store, cid, Action.REOPEN, c.version, "overnight shift: check-out belongs to the next day", WHO
        )
        C.decide(
            store, cid, Action.EXCEPTION, c.version, "corrected in the time system for the next day", WHO
        )
        added.pop(cid, None)
        fixed.pop(cid, None)
    for c in svc.cases_for(store.operation(op.id)):  # anything the corrections introduced is reviewed too
        if c.outstanding and c.state != CaseState.PROPOSED and not c.exception_reason:
            C.decide(
                store,
                c.id,
                Action.CONFIRM if c.critical else Action.EXCEPTION,
                c.version,
                "reviewed after correction",
                WHO,
            )
    rep = evaluate(svc, store.operation(op.id), ds)
    check(
        "closing gates pass",
        rep.ready,
        ", ".join(f"{c.id}={c.status}" for c in rep.checks if c.status not in ("pass", "exception")),
    )
    pkg = generate_package(svc, store.operation(op.id), ds, "en", WHO)
    folder = Path(pkg.folder)
    check("package verified by HRFlow itself", pkg.status == "valid")

    got_header, got = raw(folder / "Attendance_Proposed_For_Import.xlsx")
    check("corrected punch log keeps the source columns", got_header == header)
    check(
        "record count = source + accepted punches",
        len(got) == len(src) + len(added),
        f"{len(got)} = {len(src)} + {len(added)}",
    )
    check("source rows unchanged, in order", got[: len(src)] == src)
    check(
        "added punches exactly as intended",
        sorted(map(tuple, got[len(src) :])) == sorted(map(tuple, added.values())),
    )
    out = svc.proposed_output(store.operation(op.id), ds)
    recheck = svc.recheck(store.operation(op.id), ds, out)
    still = {
        (f.code, f.key or "", str(f.params.get("date")))
        for f in recheck.findings
        if f.code in ("MISSING_CHECK_OUT", "MISSING_CHECK_IN")
    }
    check(
        "recalculated: the corrected days no longer miss a punch",
        not (set(fixed.values()) & still),
        f"{len(fixed)} days fixed",
    )
    before_n = sum(
        1 for f in results["attendance"].findings if f.code in ("MISSING_CHECK_OUT", "MISSING_CHECK_IN")
    )
    check(
        "missing-punch findings drop by exactly the corrections",
        len(still) == before_n - len(fixed),
        f"{before_n} -> {len(still)}",
    )
    wb = load_workbook(folder / "Attendance_Corrections.xlsx", read_only=True)
    corr = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)][1:]
    wb.close()
    check(
        "corrections file lists every added punch",
        len(corr) == len(added) and {(r[2], r[3]) for r in corr} == {(k, d) for _c, k, d in fixed.values()},
    )
    man = json.loads((folder / "Package_Manifest.json").read_text("utf-8"))
    check(
        "manifest checksums match the files",
        all(sha(folder / o["file"]) == o["sha256"] for o in man["outputs"]),
    )
    check(
        "manifest input fingerprints = the source files",
        {i["role"]: i["sha256"] for i in man["inputs"]} == before,
    )
    check("source files unchanged", {r: sha(inputs / f) for r, f in FILES.items()} == before)
    keep = OUT / "outputs" / "attendance"
    if keep.exists():
        shutil.rmtree(keep)
    shutil.copytree(folder, keep)
    result = {
        "dataset": "qa/horizon (synthetic punch log)",
        "cases": len(svc.cases_for(store.operation(op.id))),
        "added_punches": len(added),
        "package_files": sorted(p.name for p in folder.iterdir()),
        "checks": checks,
        "passed": sum(c["passed"] for c in checks),
        "total": len(checks),
    }
    (OUT / "results").mkdir(parents=True, exist_ok=True)
    (OUT / "results" / "attendance_validation.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n{result['passed']}/{result['total']} checks passed")
    store.close()
    return 0 if result["passed"] == result["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
