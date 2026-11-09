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


def _window_workflow(out: Path, files: dict[str, str]) -> dict[str, Any]:
    """Drive the real main window without showing it: payroll page, file cards, column check,
    Run, results and export - the same widgets a user operates, rendered off-screen."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # the off-screen platform has no font database of its own: use the Windows fonts
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
    from PySide6.QtCore import QCoreApplication, QElapsedTimer
    from PySide6.QtWidgets import QApplication

    from hrflow.app.history import History
    from hrflow.profiles.store import ProfileStore
    from hrflow.reports.exporter import export_result
    from hrflow.ui import motion
    from hrflow.ui.main_window import MainWindow
    from hrflow.utils.settings import Settings

    existing = QApplication.instance()
    app = (
        existing if isinstance(existing, QApplication) else QApplication(["HRFlow", "-platform", "offscreen"])
    )
    motion.set_reduce_motion(True)
    from hrflow.ui.theme import apply_theme

    apply_theme(app, "dark", "en")

    def wait(cond, ms: int = 120000) -> None:
        timer = QElapsedTimer()
        timer.start()
        while not cond():
            QCoreApplication.processEvents()
            if timer.elapsed() > ms:
                raise TimeoutError("window workflow timed out")

    home = out / "window"
    w = MainWindow(
        Settings(reduce_motion=True, theme="dark"),
        ProfileStore(home / "profiles"),
        History(home / "history.json"),
    )
    w.resize(1400, 860)
    w.show()
    try:
        p = w.open_task("payroll")
        for slot, key in (("current", "payroll_cur"), ("previous", "payroll_prev")):
            fs = p.slots[slot]
            fs.add_files([files[key]])
            wait(lambda fs=fs: bool(fs.datasets) and not fs.busy())
        card = p.review_card
        if card is None or not card.isVisible() or p._review is None or p._review.blocked:
            raise AssertionError("column check not shown or blocked")
        if p._review.needs_confirmation:
            card.confirm.setChecked(True)
        p.run()
        wait(lambda: p.result is not None and p._worker is None)
        result = p.result
        if result is None:
            raise AssertionError("no result")
        target = out / "exports" / "window_payroll.xlsx"
        target.parent.mkdir(parents=True, exist_ok=True)
        export_result(result, target, "en")
        grab = out / "window_payroll.png"
        w.grab().save(str(grab))
        return {
            "findings": len(result.findings),
            "export": target.name,
            "screenshot": grab.name,
            "platform": app.platformName(),
        }
    finally:
        w.close()
        app.processEvents()


def _operation_package(out: Path) -> dict[str, Any]:
    """A complete monthly payroll operation on fictional data: import, checks, decisions, package."""
    from hrflow.demo import synthetic as S
    from hrflow.importers.loader import ImportRequest
    from hrflow.operations import cases as C
    from hrflow.operations.closing import evaluate, generate_package
    from hrflow.operations.model import Action, Correction
    from hrflow.operations.service import OperationService, import_file
    from hrflow.operations.store import OperationStore

    base = out / "operation"
    base.mkdir(parents=True, exist_ok=True)
    head = [
        "Employee ID",
        "Employee Name",
        "Basic Salary",
        "Housing Allowance",
        "Transport Allowance",
        "Gross Pay",
    ]
    prev = [
        ["E1", "A", "5000", "1250", "500", "6750"],
        ["E2", "B", "6000", "1500", "500", "8000"],
        ["E3", "C", "4500", "1125", "400", "6025"],
    ]
    cur = [
        ["E1", "A", "5000", "1250", "500", "6750"],
        ["E2", "B", "7500", "1500", "500", "9500"],
        ["E3", "C", "4500", "1125", "400", "6025"],
        ["E3", "C", "4500", "1125", "400", "6025"],
    ]
    files = {
        "current": S.write_xlsx(base / "payroll_cur.xlsx", {"Payroll": S.Table(head, cur)}),
        "previous": S.write_xlsx(base / "payroll_prev.xlsx", {"Payroll": S.Table(head, prev)}),
        "master": S.write_xlsx(
            base / "master.xlsx",
            {
                "Staff": S.Table(
                    ["Employee ID", "Status"], [["E1", "Active"], ["E2", "Active"], ["E3", "Active"]]
                )
            },
        ),
    }
    store = OperationStore(base / "state" / "ops.db")  # never the user's own operations database
    try:
        svc = OperationService(store)
        op = svc.create("payroll", "2026-10", str(base / "workspace"), "Self-test closing", {})
        ds = {}
        for role, path in files.items():
            req = ImportRequest(str(path))
            d, size, digest = import_file(req)
            svc.register(op, role, req, d, size, digest, "self-test")
            ds[role] = d
            store.save_mapping(op.id, role, svc.suggest(op, role, d))
        op = store.operation(op.id)
        review = svc.mapping_review(op, ds, store.mappings(op.id))
        if review.needs_confirmation:
            store.save_mapping(op.id, "current", store.mapping(op.id, "current") or {}, review.fingerprint)
        op = store.operation(op.id)
        svc.record_run(op, ds, svc.compute_all(op, ds), svc.stamp())
        cases = svc.cases_for(op)
        for c in cases:
            if c.correction == Correction.RETAIN:
                c = C.decide(
                    store, c.id, Action.PROPOSE, c.version, "duplicate", "self-test", retain_row=c.rows[0]
                )
                C.decide(store, c.id, Action.ACCEPT, c.version, "", "self-test")
            elif c.critical:
                C.decide(store, c.id, Action.CONFIRM, c.version, "self-test", "self-test")
            else:
                C.decide(store, c.id, Action.EXCEPTION, c.version, "self-test", "self-test")
        report = evaluate(svc, store.operation(op.id), ds)
        if not report.ready:
            raise AssertionError("closing gates: " + ", ".join(c.id for c in report.blockers))
        pkg = generate_package(svc, store.operation(op.id), ds, "en", "self-test")
        if pkg.status != "valid":
            raise AssertionError("package verification failed")
        return {
            "cases": len(cases),
            "package_files": len(list(Path(pkg.folder).iterdir())),
            "verification_steps": len(pkg.verification["steps"]),
        }
    finally:
        store.close()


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

            def payroll() -> Any:
                from hrflow.app.tasks import payroll_review

                t = auto("payroll", {"current": ds["payroll_cur"], "previous": ds["payroll_prev"]})
                review = payroll_review(t)
                if review.blocked:
                    raise AssertionError("payroll column check blocked the suggested mapping")
                t.extra["mapping_confirmed"] = review.fingerprint
                return run_task("payroll", t)

            results["payroll"] = step("payroll with column check", payroll)

        def malformed_csv() -> str:
            from hrflow.core.errors import FileImportError

            bad = data / "broken.csv"
            bad.write_text('Employee ID,Name,Salary\n1,"Unclosed,5000\n2,Normal,6000\n', encoding="utf-8")
            try:
                load(bad)
            except FileImportError as exc:
                if exc.key != "err.csv_unclosed_quote":
                    raise
                return exc.key
            raise AssertionError("malformed CSV was imported")

        step("malformed CSV refused", malformed_csv)
        step("monthly operation: payroll closing package", lambda: _operation_package(out))
        if files:
            step("application window workflow (offscreen)", lambda: _window_workflow(out, files))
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
