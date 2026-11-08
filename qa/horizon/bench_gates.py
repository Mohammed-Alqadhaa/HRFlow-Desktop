"""Performance impact of the rc.5 release-gate changes (strict CSV import, payroll column check).

Runs the same synthetic workload against a given source tree (``--src``), pinned to two P-cores of
the test PC (the "2 cores" profile used throughout docs/qa). Compare rc.4 and rc.5 with:

    git worktree add <tmp>/rc4 v1.1.0-rc.4
    python qa/horizon/bench_gates.py --src <tmp>/rc4/src --label rc.4
    python qa/horizon/bench_gates.py --src src --label rc.5

Results are appended to docs/qa/results/bench_gates.json. Synthetic data only.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--rows", type=int, default=100_000)
    ap.add_argument("--rc4-mapping", action="store_true", help="use the rc.4 suggestion (basic + gross, no components)")
    a = ap.parse_args()
    import psutil

    psutil.Process().cpu_affinity([0, 1])
    sys.path.insert(0, str(Path(a.src).resolve()))
    import hrflow  # noqa: F401 - selects the Polars runtime
    from hrflow.app.tasks import TASKS, TaskInputs, run_task, suggest_mapping
    from hrflow.importers.csv_reader import read_csv

    tmp = Path(tempfile.mkdtemp(prefix="hrflow-bench-"))
    head = "Employee ID,Employee Name,Basic Salary,Housing Allowance,Transport Allowance,Overtime Hours," \
           "Overtime Amount,Gross Pay,Employment Status\n"

    def payroll_csv(path: Path, shift: int) -> Path:
        lines = [head]
        for i in range(a.rows):
            basic = 5000 + (i * 37 % 400) * 50 + (shift if i % 9 == 0 else 0)  # every 9th changes
            housing, transport, hours = basic // 4, 500, i % 5
            ot = hours * 62.5
            note = f'"Emp {i}, Riyadh"' if i % 50 == 0 else f"Emp {i}"
            lines.append(f"{i:06d},{note},{basic}.00,{housing}.00,{transport},{hours},{ot:.2f},"
                         f"{basic + housing + transport + ot:.2f},Active\n")
        path.write_text("".join(lines), "utf-8")
        return path

    cur, prev = payroll_csv(tmp / "cur.csv", 900), payroll_csv(tmp / "prev.csv", 0)

    def best(fn, n: int = 3) -> tuple[float, object]:
        times, out = [], None
        for _ in range(n):
            t0 = time.perf_counter()
            out = fn()
            times.append(time.perf_counter() - t0)
        return round(min(times), 3), out

    t_import, ds_cur = best(lambda: read_csv(cur))
    ds_prev = read_csv(prev)
    spec = TASKS["payroll"].slots[0]
    t_suggest, mapping = best(lambda: suggest_mapping(spec, ds_cur))
    if a.rc4_mapping:
        mapping = {**mapping, "amount_columns": ["Basic Salary", "Gross Pay"], "components": []}
    t = TaskInputs(datasets={"current": [ds_cur], "previous": [ds_prev]}, mapping={"current": mapping},
                   options={o.id: o.default for o in TASKS["payroll"].options})
    review_s = None
    try:
        from hrflow.app.tasks import payroll_review

        review_s, review = best(lambda: payroll_review(t))
        t.extra["mapping_confirmed"] = review.fingerprint
    except ImportError:
        pass  # rc.4 has no column check
    t_run, res = best(lambda: run_task("payroll", t), 2)
    out = {"label": a.label, "rows": a.rows, "csv_mb": round(cur.stat().st_size / 1e6, 1),
           "csv_import_s": t_import, "suggest_mapping_s": t_suggest, "column_check_s": review_s,
           "payroll_run_s": t_run, "findings": len(res.findings),
           "amount_columns": mapping.get("amount_columns"), "cores": "2 (P-cores 0-1)",
           "peak_rss_mb": round(psutil.Process().memory_info().peak_wset / 1e6)}
    print(json.dumps(out, indent=1))
    res_file = ROOT / "docs" / "qa" / "results" / "bench_gates.json"
    data = json.loads(res_file.read_text("utf-8")) if res_file.exists() else []
    data = [d for d in data if d["label"] != a.label] + [out]
    res_file.write_text(json.dumps(data, indent=1), "utf-8")


if __name__ == "__main__":
    main()
