"""Performance of a payroll monthly operation at 100,000 rows (synthetic), pinned to two P-cores.

Every 9th employee changes salary by 900 so the operation has ~11,000 cases (a deliberately heavy
month). Measures: import + fingerprint, checks + case creation, case list in the Resolution Center
model, single decisions, closing evaluation (with the output re-check) and the verified package.

Run:  .venv\\Scripts\\python qa\\operations\\bench_operations.py [--rows 100000]
Writes docs/operations/results/bench_operations.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("HRFLOW_HOME", tempfile.mkdtemp(prefix="hrflow-bench-home-"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=100_000)
    ap.add_argument("--ecores", action="store_true", help="pin to two efficiency cores (low-end PC proxy)")
    a = ap.parse_args()
    import psutil

    proc = psutil.Process()
    proc.cpu_affinity([12, 13] if a.ecores else [0, 1])
    import hrflow  # noqa: F401
    from hrflow.importers.loader import ImportRequest
    from hrflow.operations import cases as C
    from hrflow.operations.closing import evaluate, generate_package
    from hrflow.operations.model import Action
    from hrflow.operations.service import OperationService, import_file
    from hrflow.operations.store import OperationStore

    tmp = Path(tempfile.mkdtemp(prefix="hrflow-ops-bench-"))
    head = "Employee ID,Employee Name,Basic Salary,Housing Allowance,Transport Allowance,Gross Pay,Payroll Status\n"

    def payroll(path: Path, shift: int) -> Path:
        lines = [head]
        for i in range(a.rows):
            basic = 5000 + (i * 37 % 400) * 50 + (shift if i % 9 == 0 else 0)
            housing, transport = basic // 4, 500
            lines.append(
                f"{i:06d},Emp {i},{basic}.00,{housing}.00,{transport},{basic + housing + transport}.00,Active\n"
            )
        path.write_text("".join(lines), "utf-8")
        return path

    files = {"current": payroll(tmp / "cur.csv", 900), "previous": payroll(tmp / "prev.csv", 0)}
    master = tmp / "master.csv"
    master.write_text("Employee ID,Status\n" + "".join(f"{i:06d},Active\n" for i in range(a.rows)), "utf-8")
    files["master"] = master
    out: dict[str, object] = {"rows": a.rows, "cores": 2}
    rss0 = proc.memory_info().rss

    store = OperationStore(tmp / "ops.db")
    svc = OperationService(store)
    op = svc.create("payroll", "2026-10", str(tmp / "ws"), "Bench", {"change_threshold_pct": "10"})
    t0 = time.perf_counter()
    ds = {}
    for role, p in files.items():
        req = ImportRequest(str(p))
        d, size, digest = import_file(req)
        svc.register(op, role, req, d, size, digest)
        ds[role] = d
        store.save_mapping(op.id, role, svc.suggest(op, role, d))
    out["import_3_files_s"] = round(time.perf_counter() - t0, 2)
    op = store.operation(op.id)
    review = svc.mapping_review(op, ds, store.mappings(op.id))
    if review.needs_confirmation:
        store.save_mapping(op.id, "current", store.mapping(op.id, "current"), review.fingerprint)
    op = store.operation(op.id)
    t0 = time.perf_counter()
    res = svc.compute(op, ds)
    out["checks_s"] = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    _run, sync = svc.record_run(op, ds, res, svc.stamp())
    out["case_creation_s"] = round(time.perf_counter() - t0, 2)
    out["cases"] = sync.created
    t0 = time.perf_counter()
    _run2, _sync2 = svc.record_run(op, ds, res, svc.stamp())
    out["case_resync_s"] = round(time.perf_counter() - t0, 2)

    from PySide6.QtWidgets import QApplication

    _app = QApplication.instance() or QApplication([])
    from hrflow.ui.ops_resolve import FILTERS, CaseModel

    t0 = time.perf_counter()
    cases = svc.cases_for(op)
    model = CaseModel()
    model.set_cases(cases)
    model.apply(FILTERS[0][1], "", None)
    out["resolution_list_load_s"] = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    model.apply(FILTERS[0][1], "000900", None)
    out["resolution_search_s"] = round(time.perf_counter() - t0, 3)

    # 50 item-level decisions, timed individually (what a user waits for after a click)
    times = []
    for c in cases[:50]:
        t1 = time.perf_counter()
        C.decide(store, c.id, Action.CONFIRM, c.version, "bench", "bench")
        times.append(time.perf_counter() - t1)
    out["decision_ms_median"] = round(sorted(times)[len(times) // 2] * 1000, 1)
    out["decision_ms_max"] = round(max(times) * 1000, 1)
    # settle the rest without timing (a real month would be done by people over days)
    for c in svc.cases_for(op):
        if not c.resolved:
            C.decide(
                store, c.id, Action.CONFIRM if c.critical else Action.EXCEPTION, c.version, "bench", "bench"
            )
    t0 = time.perf_counter()
    rep = evaluate(svc, store.operation(op.id), ds)
    out["closing_evaluation_s"] = round(time.perf_counter() - t0, 2)
    out["ready"] = rep.ready
    t0 = time.perf_counter()
    pkg = generate_package(svc, store.operation(op.id), ds, report=rep)  # as the Prepare button does
    out["package_write_verify_s"] = round(time.perf_counter() - t0, 2)
    out["package_status"] = pkg.status
    out["peak_rss_mb_increase"] = round((proc.memory_info().rss - rss0) / 1e6)
    out["database_mb"] = round((tmp / "ops.db").stat().st_size / 1e6, 1)
    out["machine"] = "i5-14400F, " + ("2 E-cores pinned (low-end proxy)" if a.ecores else "2 P-cores pinned")
    print(json.dumps(out, indent=2))
    dest = ROOT / "docs" / "operations" / "results"
    dest.mkdir(parents=True, exist_ok=True)
    name = "bench_operations_ecores.json" if a.ecores else "bench_operations.json"
    (dest / name).write_text(json.dumps(out, indent=2), encoding="utf-8")
    store.close()


if __name__ == "__main__":
    main()
