"""Offline self-test used to verify an installed copy (``HRFlow.exe --self-test <dir>``).

It generates synthetic files, imports them, runs several tasks, exports Excel/CSV/PDF,
re-reads the exports, checks settings persistence and that no network access happens.
Results are written to ``<dir>/selftest.json``.
"""

from __future__ import annotations

import datetime as dt
import json
import socket
import time
import traceback
from pathlib import Path
from typing import Any


class _NoNetwork(socket.socket):
    def connect(self, *_a: Any, **_k: Any) -> None:  # pragma: no cover - only hit on violation
        raise RuntimeError("network access attempted")


def run_self_test(output_dir: str) -> int:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    steps: list[dict[str, Any]] = []
    original_socket = socket.socket
    socket.socket = _NoNetwork  # type: ignore[misc]

    def step(name: str, fn) -> Any:
        t0 = time.perf_counter()
        try:
            value = fn()
            steps.append(
                {
                    "step": name,
                    "ok": True,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "detail": value if isinstance(value, str | int | float | dict | list) else None,
                }
            )
            return value
        except Exception as exc:
            steps.append(
                {
                    "step": name,
                    "ok": False,
                    "error": type(exc).__name__,
                    "trace": traceback.format_exc(limit=4),
                }
            )
            return None

    try:
        from hrflow.app.tasks import TASKS, TaskInputs, run_task, suggest_mapping
        from hrflow.demo import synthetic as S
        from hrflow.importers import load
        from hrflow.reports.exporter import export_result

        emp = S.employees(500)
        data = out / "data"
        data.mkdir(exist_ok=True)
        files = step(
            "generate synthetic files",
            lambda: {
                "employees": str(
                    S.write_xlsx(data / "employees.xlsx", {"Employees": emp}, "Synthetic staff list")
                ),
                "attendance": str(
                    S.write_xlsx(
                        data / "attendance.xlsx", {"Punches": S.attendance_log(emp, dt.date(2026, 10, 1), 14)}
                    )
                ),
                "payroll_prev": str(S.write_xlsx(data / "payroll_prev.xlsx", {"Payroll": S.payroll(emp)[0]})),
                "payroll_cur": str(S.write_csv(data / "payroll_cur.csv", S.payroll(emp)[1])),
            },
        )
        ds = step("import files", lambda: {k: load(v) for k, v in (files or {}).items()})
        if isinstance(ds, dict):
            steps[-1]["detail"] = {k: [d.height, len(d.columns)] for k, d in ds.items()}

        def auto(task: str, slots: dict[str, Any]) -> TaskInputs:
            spec = TASKS[task]
            t = TaskInputs(options={o.id: o.default for o in spec.options})
            for s in spec.slots:
                if s.id in slots:
                    t.datasets[s.id] = [slots[s.id]]
                    t.mapping[s.id] = suggest_mapping(s, slots[s.id])
            return t

        results = {}
        if isinstance(ds, dict):
            results["clean"] = step(
                "clean", lambda: run_task("clean", auto("clean", {"data": ds["employees"]}))
            )
            results["compare"] = step(
                "compare",
                lambda: run_task(
                    "compare", auto("compare", {"old": ds["payroll_prev"], "new": ds["payroll_cur"]})
                ),
            )
            results["attendance"] = step(
                "attendance",
                lambda: run_task("attendance", auto("attendance", {"attendance": ds["attendance"]})),
            )
        exports = out / "exports"
        exports.mkdir(exist_ok=True)
        for name, res in results.items():
            if res is None:
                continue
            for ext in (".xlsx", ".csv", ".pdf"):
                step(
                    f"export {name}{ext}",
                    lambda r=res, e=ext, n=name: str(export_result(r, exports / f"{n}{e}", "en")),
                )

        def verify() -> dict[str, Any]:
            import openpyxl

            wb = openpyxl.load_workbook(exports / "clean.xlsx", read_only=True)
            sheets = wb.sheetnames
            wb.close()
            pdf_ok = (exports / "clean.pdf").read_bytes()[:5] == b"%PDF-"
            csv_lines = (exports / "clean.csv").read_text(encoding="utf-8-sig").count("\n")
            if not pdf_ok or csv_lines < 500 or len(sheets) < 3:
                raise AssertionError("export verification failed")
            return {"sheets": sheets, "csv_lines": csv_lines, "pdf": pdf_ok}

        step("verify exports", verify)

        def settings_roundtrip() -> str:
            from hrflow.utils.settings import load_settings, save_settings, settings_path

            existed = settings_path().exists()
            before = load_settings()
            probe = load_settings()
            probe.max_file_mb = 123
            save_settings(probe)
            again = load_settings()
            ok = again.max_file_mb == 123
            if existed:
                save_settings(before)
            else:
                settings_path().unlink(missing_ok=True)
            if not ok:
                raise AssertionError("settings not persisted")
            return str(settings_path())

        step("settings persistence", settings_roundtrip)
    finally:
        socket.socket = original_socket  # type: ignore[misc]

    from hrflow import __version__

    ok = all(s["ok"] for s in steps)
    report = {
        "version": __version__,
        "ok": ok,
        "network_blocked_during_test": True,
        "steps": steps,
        "finished": dt.datetime.now().isoformat(timespec="seconds"),
    }
    (out / "selftest.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if ok else 1
