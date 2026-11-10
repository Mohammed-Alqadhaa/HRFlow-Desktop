"""Performance of HRFlow Reconcile on synthetic companies of 100 to 50,000 employees (five files each).

For every size: generate the five files (``generate.build``), then measure through the service layer -
the code path the window uses - import + fingerprints, the column checks, matching and comparison,
recording the run and creating the cases, an unchanged re-run, an interim package with verification,
peak memory of the process and the size of the operations database. Five extra matching runs show
whether memory grows with repetition. With ``--gui`` the 10,000-employee matching is started from the
real window (off-screen) and the longest pause of the event loop is measured.

Run:  python qa/reconcile/bench_reconcile.py [--sizes 100,1000,10000,50000] [--cores 0,1] [--gui] [--tag name]
Writes docs/operations/results/recon_bench[_<tag>].json. Numbers are from this PC only.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("HRFLOW_HOME", tempfile.mkdtemp(prefix="hrflow-bench-home-"))

import psutil  # noqa: E402

import generate as GEN  # noqa: E402
import hrflow  # noqa: E402,F401
from hrflow.importers.loader import ImportRequest  # noqa: E402
from hrflow.operations.service import import_file  # noqa: E402
from hrflow.operations.store import OperationStore  # noqa: E402
from hrflow.reconcile.package import generate_package  # noqa: E402
from hrflow.reconcile.schema import SourceSpec  # noqa: E402
from hrflow.reconcile.service import ReconcileService  # noqa: E402
from run_validation import INTENDED, SOURCES  # noqa: E402

PROC = psutil.Process()


def rss_mb() -> float:
    return round(PROC.memory_info().rss / 1e6, 1)


def setup(svc: ReconcileService, folder: Path, name: str):
    op = svc.create_reconciliation("2026-10", str(folder / "workspace"), name)
    datasets = {}
    t_import = 0.0
    for role, (label, system, coverage) in SOURCES.items():
        req = ImportRequest(str(folder / GEN.FILES[role]))
        t = time.perf_counter()
        ds, size, digest = import_file(req)
        t_import += time.perf_counter() - t
        svc.register_source(op, role, req, ds, size, digest, "bench", system=system, name=label)
        owner = svc.spec(op.id, role).owner
        spec = SourceSpec(
            role=role, name=label, system=system, owner=owner, coverage=coverage,
            as_of="2026-10-20" if role == "s3" else "2026-10-31",
            ids=dict(INTENDED[role]["ids"]), fields=dict(INTENDED[role]["fields"]), amounts=dict(INTENDED[role]["amounts"]),
        )  # fmt: skip
        svc.save_spec(op.id, spec, "bench")
        datasets[role] = ds
    return op, datasets, t_import


def bench(n: int, scratch: Path) -> dict:
    folder = scratch / f"n{n}"
    t = time.perf_counter()
    GEN.write_all(folder, n)
    t_gen = time.perf_counter() - t
    gc.collect()
    base = rss_mb()
    peak = base
    svc = ReconcileService(OperationStore(folder / "state" / "ops.db"))
    op, datasets, t_import = setup(svc, folder, f"bench {n}")
    rows = sum(d.height for d in datasets.values())
    peak = max(peak, rss_mb())
    t = time.perf_counter()
    for role in datasets:
        svc.confirm(op, role, datasets[role], True, "bench")
    t_review = time.perf_counter() - t
    t = time.perf_counter()
    res = svc.match(op, datasets)
    t_match = time.perf_counter() - t
    peak = max(peak, rss_mb())
    t = time.perf_counter()
    svc.record_match(op, datasets, res, svc.stamp())
    t_record = time.perf_counter() - t
    t = time.perf_counter()
    res2 = svc.match(op, datasets)
    svc.record_match(op, datasets, res2, svc.stamp())
    t_rerun = time.perf_counter() - t
    cases = svc.cases_for(op)
    t = time.perf_counter()
    listed, total = svc.store.inbox(limit=5000)
    t_inbox = time.perf_counter() - t
    t = time.perf_counter()
    pkg = generate_package(svc, op, datasets, "en", "bench", result=res2)
    t_pkg = time.perf_counter() - t
    peak = max(peak, rss_mb())
    del res, res2
    gc.collect()
    before = rss_mb()
    for _ in range(5):
        r = svc.match(op, datasets)
        del r
    gc.collect()
    after = rss_mb()
    svc.store.close()  # closing folds the write-ahead log into the database file
    db_mb = round((folder / "state" / "ops.db").stat().st_size / 1e6, 2)
    out = {
        "employees": n,
        "rows_in_5_files": rows,
        "cases": len(cases),
        "generate_files_s": round(t_gen, 2),
        "import_and_fingerprint_s": round(t_import, 2),
        "column_checks_and_confirm_s": round(t_review, 2),
        "match_and_compare_s": round(t_match, 2),
        "record_run_and_create_cases_s": round(t_record, 2),
        "unchanged_rerun_s": round(t_rerun, 2),
        "inbox_query_ms": round(t_inbox * 1000, 1),
        "interim_package_with_verification_s": round(t_pkg, 2),
        "package_status": pkg.status,
        "memory_before_mb": base,
        "peak_memory_mb": peak,
        "memory_after_5_more_runs_delta_mb": round(after - before, 1),
        "database_mb": db_mb,
    }
    print(json.dumps(out))
    return out


def gui_gap(n: int, scratch: Path) -> dict:
    """Start the matching from the real window and measure the longest event-loop pause."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    from hrflow.app.history import History
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.main_window import MainWindow
    from hrflow.ui.theme import apply_theme
    from hrflow.utils.settings import Settings

    folder = scratch / f"n{n}"
    if not (folder / GEN.FILES["s1"]).exists():
        GEN.write_all(folder, n)
    store = OperationStore(folder / "state" / "gui.db")
    svc = ReconcileService(store)
    op, datasets, _t = setup(svc, folder, f"gui {n}")
    for role in datasets:
        svc.confirm(op, role, datasets[role], True, "bench")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    apply_theme(app, "dark", "en")
    w = MainWindow(Settings(reduce_motion=True), ProfileStore(), History())
    w.operations._store = store
    w.resize(1440, 900)
    w.show()
    w.navigate("reconcile")
    page = w.reconcile
    page.open_operation(op.id, "matching")

    def pump(until) -> float:
        worst, last = 0.0, time.perf_counter()
        while not until():
            QCoreApplication.processEvents()
            now = time.perf_counter()
            worst, last = max(worst, now - last), now
        return worst

    load_gap = pump(lambda: not page.busy())
    page.matching.run_btn.click()
    t = time.perf_counter()
    gap = pump(lambda: not page.busy())
    total = time.perf_counter() - t
    out = {
        "employees": n,
        "matching_from_the_window_s": round(total, 2),
        "longest_event_loop_pause_while_loading_files_ms": round(load_gap * 1000),
        "longest_event_loop_pause_while_matching_ms": round(gap * 1000),
        "cases": len(page.ctl.recon.cases_for(page.ctl.op)),
    }
    w.close()
    print(json.dumps(out))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="100,1000,10000,50000")
    ap.add_argument("--cores", default="")
    ap.add_argument("--gui", action="store_true")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    if a.cores:
        PROC.cpu_affinity([int(c) for c in a.cores.split(",")])
    scratch = Path(tempfile.mkdtemp(prefix="hrflow-recon-bench-"))
    result = {
        "hrflow_version": hrflow.__version__,
        "machine": platform.processor(),
        "cores_used": a.cores or "all",
        "python": platform.python_version(),
        "note": "Measured on the development PC only; not a physical low-end office computer.",
        "sizes": [bench(int(s), scratch) for s in a.sizes.split(",") if s],
    }
    if a.gui:
        result["window"] = gui_gap(10000, scratch)
    out = ROOT / "docs" / "operations" / "results" / f"recon_bench{'_' + a.tag if a.tag else ''}.json"
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    main()
