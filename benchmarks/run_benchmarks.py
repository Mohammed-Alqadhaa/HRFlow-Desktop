"""Performance benchmarks on synthetic data (1k, 10k, 50k, 100k rows).

Each size runs in a fresh process restricted to 2 CPU cores and 2 Polars threads to
approximate a modest dual-core office PC. Peak memory is the process peak working set.

Usage:  python benchmarks/run_benchmarks.py [--sizes 1000,10000] [--cores 2]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "benchmarks" / "data"
RESULTS = ROOT / "benchmarks" / "results"
sys.path.insert(0, str(ROOT / "src"))


def prepare(n: int) -> dict[str, Path]:
    from hrflow.demo import synthetic as S

    DATA.mkdir(parents=True, exist_ok=True)
    kinds = (("master", "xlsx"), ("master_csv", "csv"), ("changed", "xlsx"), ("attendance", "xlsx"))
    files = {k: DATA / f"{k}_{n}.{ext}" for k, ext in kinds}
    if all(p.exists() for p in files.values()):
        return files
    emp = S.employees(n, seed=1)
    S.write_xlsx(files["master"], {"Employees": emp})
    S.write_csv(files["master_csv"], emp)
    changed = S.Table(emp.headers, [list(r) for r in emp.rows])
    for i in range(0, n, 20):  # 5 % of records modified
        changed.rows[i][3] = "Senior " + str(changed.rows[i][3])
    S.write_xlsx(files["changed"], {"Employees": changed})
    # punch log with about n rows: employees x working days x 2 punches
    n_emp = max(1, n // 42)
    att = S.attendance_log(S.employees(n_emp, seed=2), dt.date(2026, 10, 1), 30)
    S.write_xlsx(files["attendance"], {"Punches": att})
    return files


def _task(tid: str, slots: dict, **opts):
    from hrflow.app.tasks import TASKS, TaskInputs, run_task, suggest_mapping

    spec = TASKS[tid]
    ti = TaskInputs(options={o.id: o.default for o in spec.options})
    ti.options.update(opts)
    for s in spec.slots:
        if s.id in slots:
            ti.datasets[s.id] = [slots[s.id]]
            ti.mapping[s.id] = suggest_mapping(s, slots[s.id])
    return run_task(tid, ti)


def measure(n: int) -> dict:
    """Runs inside the child process."""
    import psutil

    from hrflow.importers import load
    from hrflow.reports.exporter import export_result

    files = prepare(n)
    proc = psutil.Process()
    out: dict = {"rows": n, "timings_s": {}}
    t = out["timings_s"]

    def timed(name, fn):
        t0 = time.perf_counter()
        r = fn()
        t[name] = round(time.perf_counter() - t0, 3)
        return r

    big = 2**31
    master = timed("import_xlsx", lambda: load(files["master"], max_bytes=big))
    timed("import_csv", lambda: load(files["master_csv"], max_bytes=big))
    changed = load(files["changed"], max_bytes=big)
    att = timed("import_attendance_xlsx", lambda: load(files["attendance"], max_bytes=big))
    out["attendance_rows"] = att.height
    timed("inspect", lambda: _task("inspect", {"data": master}))
    cleaned = timed("clean", lambda: _task("clean", {"data": master}))
    timed("validate", lambda: _task("validate", {"data": master}))
    cmp_ = timed("compare", lambda: _task("compare", {"old": master, "new": changed}))
    out["compare_changed_cells"] = cmp_.output("out.cell_changes").height
    timed(
        "attendance_audit",
        lambda: _task("attendance", {"attendance": att}, period_start="2026-10-01", period_end="2026-10-30"),
    )
    tmp = DATA / "out"
    tmp.mkdir(exist_ok=True)
    timed("export_xlsx_clean", lambda: export_result(cleaned, tmp / f"clean_{n}.xlsx", "en"))
    timed(
        "export_csv_clean",
        lambda: export_result(cleaned, tmp / f"clean_{n}.csv", "en", csv_table="out.cleaned_data"),
    )
    timed("export_pdf_clean", lambda: export_result(cleaned, tmp / f"clean_{n}.pdf", "en"))
    mem = proc.memory_info()
    out["peak_memory_mb"] = round(getattr(mem, "peak_wset", mem.rss) / 1024 / 1024, 1)
    return out


def ui_responsiveness(n: int) -> dict:
    """Largest event-loop gap while the clean task runs in the background (offscreen Qt)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QElapsedTimer, QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication

    from hrflow.app.tasks import TASKS, TaskInputs, run_task, suggest_mapping
    from hrflow.importers import load
    from hrflow.ui.workers import Worker, start

    app = QApplication.instance() or QApplication([])
    ds = load(prepare(n)["master"], max_bytes=2**31)
    spec = TASKS["clean"]
    ti = TaskInputs(
        datasets={"data": [ds]},
        mapping={"data": suggest_mapping(spec.slots[0], ds)},
        options={o.id: o.default for o in spec.options},
    )
    gaps: list[int] = []
    clock = QElapsedTimer()
    clock.start()
    last = [clock.elapsed()]

    def tick() -> None:
        now = clock.elapsed()
        gaps.append(now - last[0])
        last[0] = now

    timer = QTimer()
    timer.timeout.connect(tick)
    loop = QEventLoop()
    w = Worker(lambda p, t: run_task("clean", t, p), ti)
    w.signals.done.connect(loop.quit)
    w.signals.failed.connect(loop.quit)
    t0 = time.perf_counter()
    timer.start(16)
    start(w)
    loop.exec()
    timer.stop()
    del app
    gaps.sort()
    return {
        "rows": n,
        "task_seconds": round(time.perf_counter() - t0, 2),
        "ticks": len(gaps),
        "max_gap_ms": gaps[-1] if gaps else None,
        "p95_gap_ms": gaps[int(len(gaps) * 0.95)] if gaps else None,
        "timer_interval_ms": 16,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="1000,10000,50000,100000")
    ap.add_argument("--cores", type=int, default=2)
    ap.add_argument("--cpu-list", default="", help="explicit logical CPU ids, e.g. 12,13 (E-cores)")
    ap.add_argument("--profile", default="default", help="name used for the results file")
    ap.add_argument("--child", nargs=2)
    args = ap.parse_args()
    if args.child:
        n, kind = int(args.child[0]), args.child[1]
        res = measure(n) if kind == "engine" else ui_responsiveness(n)
        print("RESULT " + json.dumps(res))
        return

    import platform

    import psutil

    sizes = [int(s) for s in args.sizes.split(",")]
    cpus = [int(c) for c in args.cpu_list.split(",")] if args.cpu_list else list(range(args.cores))
    for n in sizes:
        prepare(n)
    env = dict(
        os.environ,
        POLARS_MAX_THREADS=str(len(cpus) if args.cpu_list else args.cores),
        PYTHONUTF8="1",
        HRFLOW_HOME=str(DATA / "home"),
    )
    report: dict = {
        "date": dt.datetime.now().isoformat(timespec="seconds"),
        "machine": {
            "cpu": platform.processor(),
            "logical_cpus": psutil.cpu_count(),
            "ram_gb": round(psutil.virtual_memory().total / 1024**3, 1),
            "os": platform.platform(),
            "python": platform.python_version(),
        },
        "profile": args.profile,
        "cpu_affinity": cpus,
        "polars_runtime": os.environ.get("POLARS_FORCE_PKG", "auto"),
        "engine": [],
        "ui": [],
    }
    for kind in ("engine", "ui"):
        for n in sizes:
            if kind == "ui" and n not in (10000, 100000) and len(sizes) > 1:
                continue
            cmd = [sys.executable, __file__, "--child", str(n), kind]
            p = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                psutil.Process(p.pid).cpu_affinity(cpus)
            except (psutil.Error, AttributeError):
                report["affinity_note"] = "could not restrict CPU affinity"
            stdout, stderr = p.communicate()
            line = next((ln for ln in stdout.splitlines() if ln.startswith("RESULT ")), None)
            if line is None:
                print(stderr[-3000:])
                raise SystemExit(f"benchmark {kind} {n} failed")
            res = json.loads(line[7:])
            report[kind].append(res)
            print(kind, n, res, flush=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"benchmarks_{args.profile}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
