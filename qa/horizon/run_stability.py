"""Repeat demanding workloads in one process and watch memory (leak / growth check).

Runs the 1,000-employee attendance month (39,036 punches) and the payroll pre-check
ten times each, exporting to Excel every time, and records the process working set
after each iteration. Also verifies that no network connection is opened while the
work runs and that the source files are unchanged.
"""

from __future__ import annotations

import gc
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import psutil  # noqa: E402

import run_checks as rc  # noqa: E402
from hrflow.reports.exporter import export_result  # noqa: E402

PROC = psutil.Process()


def mb() -> float:
    m = PROC.memory_info()
    return round(m.rss / 1024 / 1024, 1)


def main() -> None:
    files = sorted(rc.DATA.glob("*.*"))
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    tmp = Path(tempfile.mkdtemp())
    series: dict[str, list] = {"attendance": [], "payroll": []}
    conns: list = []
    t0 = time.perf_counter()
    # use the engine directly (no evidence files) for the loop
    from hrflow.app.tasks import TaskInputs, run_task

    pol = rc.POLICY["attendance"]
    att = rc.ds("02_attendance_punches_2026-10.xlsx")
    sched, leave = rc.ds("03_shift_schedule.xlsx"), rc.ds("04_leave_requests_2026-10.xlsx")
    for i in range(10):
        ti = TaskInputs(
            datasets={"attendance": [att], "schedule": [sched], "leave": [leave]},
            mapping={"attendance": {"employee_id": "Employee ID", "date": "Date", "time": "Time",
                                    "direction": "Direction", "name": "Employee Name"},
                     "schedule": {"employee_id": "Employee ID", "shift_start": "Shift Start",
                                  "shift_end": "Shift End"},
                     "leave": {"employee_id": "Employee ID", "leave_start": "Start Date", "leave_end": "End Date",
                               "leave_type": "Leave Type", "leave_status": "Status"}},
            options={"working_days": pol["working_days"], "grace_late": 10, "grace_early": 10,
                     "holidays": "2026-10-22", "period_start": pol["period_start"], "period_end": pol["period_end"]},
        )
        s = time.perf_counter()
        res = run_task("attendance", ti)
        export_result(res, tmp / f"att_{i}.xlsx")
        conns += [c for c in PROC.net_connections(kind="inet")]
        del res
        gc.collect()
        series["attendance"].append({"iteration": i + 1, "seconds": round(time.perf_counter() - s, 2),
                                     "rss_mb": mb()})
    pay = rc.POLICY["payroll"]
    cur, prev = rc.ds("05_payroll_2026-10.xlsx"), rc.ds("06_payroll_2026-09.xlsx")
    for i in range(10):
        ti = TaskInputs(datasets={"current": [cur], "previous": [prev]},
                        mapping={"current": {"employee_id": "Employee ID", "amount_columns": pay["amount_columns"],
                                             "gross": "Gross Pay", "components": pay["components"],
                                             "overtime_amount": "Overtime Amount"}},
                        options={"change_threshold_pct": "10"})
        s = time.perf_counter()
        res = run_task("payroll", ti)
        export_result(res, tmp / f"pay_{i}.pdf")
        conns += [c for c in PROC.net_connections(kind="inet")]
        del res
        gc.collect()
        series["payroll"].append({"iteration": i + 1, "seconds": round(time.perf_counter() - s, 2), "rss_mb": mb()})
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    a = series["attendance"]
    out = {
        "series": series,
        "attendance_rss_growth_mb_iter2_to_10": round(a[-1]["rss_mb"] - a[1]["rss_mb"], 1),
        "payroll_rss_growth_mb_iter2_to_10": round(series["payroll"][-1]["rss_mb"] - series["payroll"][1]["rss_mb"], 1),
        "network_connections_seen": len(conns),
        "sources_unchanged": before == after,
        "total_seconds": round(time.perf_counter() - t0, 1),
    }
    (ROOT / "docs" / "qa" / "results" / "stability.json").write_text(json.dumps(out, indent=1), "utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "series"}, indent=1))
    print("attendance", [x["rss_mb"] for x in a])
    print("payroll", [x["rss_mb"] for x in series["payroll"]])


if __name__ == "__main__":
    main()
