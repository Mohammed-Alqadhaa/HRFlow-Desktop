"""QA only: CPU and memory of the packaged HRFlow.exe (its whole process tree, the WebEngine processes
included), driven through UI Automation on an isolated workspace with synthetic files.

    python qa/integration/packaged_perf.py OUT_DIR [--soak SECONDS] [--rows N]

- idle on the dashboard for each motion mode (Full, Reduced, Off: a fresh start each, as a user would after
  saving the setting), CPU over 30 s, memory;
- a long soak with Full motion on the dashboard, memory sampled every 15 s;
- a large file (N synthetic employees) through the Inspect desk: time to result and CPU while it runs.
Frame timing cannot be read inside the packaged page; it is measured by webengine_check.py on the same
engine build. Writes OUT_DIR/packaged_perf.json.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import packaged_app as P  # noqa: E402
import psutil  # noqa: E402

EXE = ROOT / "dist" / "HRFlow" / "HRFlow.exe"


def tree(pid: int) -> list[Any]:
    root = psutil.Process(pid)
    return [root, *root.children(recursive=True)]


def cpu_seconds(pid: int) -> float:
    total = 0.0
    for p in tree(pid):
        try:
            t = p.cpu_times()
            total += t.user + t.system
        except psutil.Error:
            pass
    return total


def memory_mb(pid: int) -> dict[str, float]:
    rss = {"total": 0.0}
    for p in tree(pid):
        try:
            mb = p.memory_info().rss / 2**20
        except psutil.Error:
            continue
        rss["total"] += mb
        key = "renderer" if "--type=renderer" in " ".join(p.cmdline()) else ("app" if p.pid == pid else "other")
        rss[key] = rss.get(key, 0.0) + mb
    return {k: round(v) for k, v in rss.items()}


def idle(pid: int, seconds: float) -> dict[str, Any]:
    c0, t0 = cpu_seconds(pid), time.perf_counter()
    time.sleep(seconds)
    pct = (cpu_seconds(pid) - c0) / (time.perf_counter() - t0) * 100
    return {"cpu_pct_of_one_core": round(pct, 1), "cpu_pct_of_machine": round(pct / psutil.cpu_count(), 2),
            "memory_mb": memory_mb(pid)}  # fmt: skip


def write_settings(home: Path, out: Path, motion: str, stars: str = "soft") -> None:
    (home / "settings.json").write_text(json.dumps({"language": "en", "default_output_dir": str(out / "outputs"),
                                                    "motion": motion, "stars": stars}), encoding="utf-8")  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--soak", type=int, default=600)
    ap.add_argument("--rows", type=int, default=100000)
    ap.add_argument("--exe", type=Path, default=EXE)
    args = ap.parse_args()
    out: Path = args.out
    shutil.rmtree(out, ignore_errors=True)
    home = out / "home"
    home.mkdir(parents=True)
    (out / "outputs").mkdir()
    report: dict[str, Any] = {"machine": {"logical_cpus": psutil.cpu_count(), "soak_s": args.soak, "rows": args.rows},
                              "idle": {}}  # fmt: skip
    for motion in ("full", "reduced", "off"):
        write_settings(home, out, motion)
        app = P.App(args.exe, home)
        try:
            app.plan([{"do": "wait", "name": "Dashboard", "timeout": 90}], out / f"start_{motion}.log")
            time.sleep(5)
            report["idle"][motion] = {"window_s": app.window_s, **idle(app.pid, 30)}
        finally:
            app.close()
        print("idle", motion, report["idle"][motion], flush=True)
    # the soak: Full motion, memory every 15 s
    write_settings(home, out, "full")
    app = P.App(args.exe, home)
    try:
        app.plan([{"do": "wait", "name": "Dashboard", "timeout": 90}], out / "start_soak.log")
        samples = []
        c0, t0 = cpu_seconds(app.pid), time.perf_counter()
        while time.perf_counter() - t0 < args.soak:
            samples.append({"t": round(time.perf_counter() - t0), **memory_mb(app.pid)})
            time.sleep(15)
        report["soak"] = {"samples": samples, "cpu_pct_of_one_core": round((cpu_seconds(app.pid) - c0) / args.soak * 100, 1),
                          "first_mb": samples[0]["total"], "last_mb": samples[-1]["total"],
                          "max_mb": max(s["total"] for s in samples)}  # fmt: skip
        print("soak", {k: v for k, v in report["soak"].items() if k != "samples"}, flush=True)
        # a large file through the Inspect desk
        from hrflow.demo import synthetic as S

        (out / "inputs").mkdir(exist_ok=True)
        big = S.write_xlsx(out / "inputs" / "big_staff.xlsx", {"Employees": S.employees(args.rows)}, "Synthetic staff")
        busy: list[float] = []
        stop = threading.Event()

        def sample() -> None:
            last, lt = cpu_seconds(app.pid), time.perf_counter()
            while not stop.is_set():
                time.sleep(1)
                now, nt = cpu_seconds(app.pid), time.perf_counter()
                busy.append((now - last) / (nt - lt) * 100)
                last, lt = now, nt

        th = threading.Thread(target=sample, daemon=True)
        th.start()
        t1 = time.perf_counter()
        log = app.plan([
            {"do": "invoke", "name": "Tools"}, {"do": "invoke", "prefix": "Inspect file "},
            {"do": "invoke", "name": "Choose file…"}, {"do": "open", "path": str(big)},
            {"do": "wait", "type": "Any", "contains": "big_staff.xlsx", "timeout": 600},
            {"do": "wait", "name": "Cancel", "gone": True, "timeout": 600},
            {"do": "invoke", "name": "Run"}, {"do": "wait", "name": "Export", "timeout": 900},
        ], out / "big.log", timeout=1800)  # fmt: skip
        stop.set()
        th.join()
        report["large_file"] = {"ok": all(x.get("ok") for x in log), "seconds_to_result": round(time.perf_counter() - t1, 1),
                                "cpu_pct_of_one_core_mean": round(sum(busy) / max(len(busy), 1), 1),
                                "cpu_pct_of_one_core_max": round(max(busy or [0]), 1),
                                "memory_mb_after": memory_mb(app.pid),
                                "steps": [{k: x.get(k) for k in ("do", "ok", "ms", "detail")} for x in log]}  # fmt: skip
        print("large", {k: v for k, v in report["large_file"].items() if k != "steps"}, flush=True)
        time.sleep(10)
        report["after_large_idle"] = idle(app.pid, 20)
    finally:
        report["exit_code"] = app.close()
    (out / "packaged_perf.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
