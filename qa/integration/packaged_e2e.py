"""QA only: end-to-end workflows in the packaged HRFlow.exe, driven through UI Automation (no mouse, no
keyboard, no focus change), on an isolated workspace and synthetic files.

    python qa/integration/packaged_e2e.py tools|ops|cancel OUT_DIR [EXE]

tools: every tool desk, fresh: choose the files in Windows' own open dialog → set the options → apply the
columns → run → export view → save in Windows' own save dialog → the receipt. Each saved workbook is then
compared cell by cell with a workbook written from an independent engine run on the same files, columns and
options (the values the page sends). The input files' SHA-256 are compared before and after.
Writes OUT_DIR/tools.json.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.environ.setdefault("HRFLOW_HOME", str(Path(os.environ.get("TEMP", ".")) / "hrflow-e2e-reference"))

import packaged_app as P  # noqa: E402

EXE = ROOT / "dist" / "HRFlow" / "HRFlow.exe"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def setup(out: Path, lang: str = "en") -> tuple[Path, Path, Path]:
    shutil.rmtree(out, ignore_errors=True)
    if out.exists():
        raise RuntimeError(f"{out} is still in use (an earlier QA instance may be running)")
    home, inputs, outputs = out / "home", out / "inputs", out / "outputs"
    home.mkdir(parents=True)
    outputs.mkdir()
    shutil.copytree(ROOT / "examples", inputs)
    (home / "settings.json").write_text(json.dumps({"language": lang, "default_output_dir": str(outputs)}),
                                        encoding="utf-8")  # fmt: skip
    return home, inputs, outputs


def desk_steps(tool: str, inputs: Path) -> list[dict[str, Any]]:
    from tests.ui.desk_plan import DESKS

    from hrflow.app.tasks import TASKS
    from hrflow.i18n import tr

    spec = TASKS[tool]
    slots, options = DESKS[tool]
    title = tr(f"task.{tool}", "en")
    steps: list[dict[str, Any]] = [
        {"do": "invoke", "name": "Tools"},
        {"do": "invoke", "prefix": title + " "},
        {"do": "wait", "name": "Choose file…"},
    ]
    for sid, names in slots.items():
        slot = next(s for s in spec.slots if s.id == sid)
        steps.append({"do": "invoke", "prefix": tr(slot.label, "en") + " ", "optional": True})  # its tab
        steps.append({"do": "invoke", "name": "Choose file…"})
        paths = [str(inputs / n) for n in names]
        steps.append({"do": "open", "path": paths[0] if len(paths) == 1 else " ".join(f'"{p}"' for p in paths)})
        steps.append({"do": "wait", "type": "Any", "contains": names[0], "timeout": 90})
    steps += [
        {"do": "invoke", "name": "Apply columns", "optional": True},
        {"do": "sleep", "ms": 800},
    ]
    # options last: applying the columns re-renders the desk from the backend, which drops typed option values
    for oid, value in options.items():
        o = next(x for x in spec.options if x.id == oid)
        steps.append({"do": "set", "name": tr(o.label, "en"), "value": str(value)})
    steps += [
        {"do": "invoke", "name": "Run"},
        {"do": "wait", "name": "Export", "timeout": 180},
        {"do": "invoke", "name": "Export"},
        {"do": "wait", "prefix": "Save export", "timeout": 60},
        {"do": "invoke", "prefix": "Save export"},
        {"do": "save", "path": tool + ".xlsx"},
        {"do": "wait", "type": "Text", "prefix": "Saved ", "timeout": 180},
    ]
    return steps


def reference(tool: str, inputs: Path, path: Path) -> Any:
    """The same tool on the same files with an independent engine run, written by HRFlow's exporter."""
    from tests.ui.desk_plan import DESKS

    from hrflow.app.tasks import TASKS, TaskInputs, run_task, suggest_mapping
    from hrflow.importers import load
    from hrflow.reports.exporter import export_result
    from hrflow.webhost.api import _parse_option
    from hrflow.webhost.present import option_field

    spec = TASKS[tool]
    slots, chosen = DESKS[tool]
    datasets = {sid: [load(str(inputs / n)) for n in names] for sid, names in slots.items()}
    mapping = {sid: (suggest_mapping(next(s for s in spec.slots if s.id == sid), dss[0])
                     if next(s for s in spec.slots if s.id == sid).roles else {})
               for sid, dss in datasets.items()}  # fmt: skip
    options = {}
    for o in spec.options:  # what the page sends back: the rendered value, or the value the test typed
        text = str(chosen[o.id]) if o.id in chosen else option_field(o, o.default)["value"]
        options[o.id] = _parse_option(o, text)
    res = run_task(tool, TaskInputs(datasets=datasets, mapping=mapping, options=options))
    keys = sorted({o.key for o in res.outputs})
    primary = res.primary_output()
    export_result(res, path, "en", keys, primary.key if primary is not None else "findings", True)
    return res


def compare_books(a: Path, b: Path) -> dict[str, Any]:
    from openpyxl import load_workbook

    wa, wb = load_workbook(a, read_only=True, data_only=True), load_workbook(b, read_only=True, data_only=True)
    out: dict[str, Any] = {"sheets_ui": wa.sheetnames, "sheets_engine": wb.sheetnames, "differences": []}
    cells = 0
    for name in wb.sheetnames:
        if name not in wa.sheetnames:
            out["differences"].append(f"missing sheet {name}")
            continue
        ra = [list(r) for r in wa[name].iter_rows(values_only=True)]
        rb = [list(r) for r in wb[name].iter_rows(values_only=True)]
        if len(ra) != len(rb):
            out["differences"].append(f"{name}: {len(ra)} rows vs {len(rb)}")
        for i, (x, y) in enumerate(zip(ra, rb, strict=False)):
            for j, (u, v) in enumerate(zip(x, y, strict=False)):
                cells += 1
                if u != v and not (_stamp(u) and _stamp(v)):
                    out["differences"].append(f"{name}!R{i + 1}C{j + 1}: {u!r} vs {v!r}")
    out["cells_compared"] = cells
    out["differences"] = out["differences"][:20]
    out["identical"] = not out["differences"]
    return out


def _stamp(v: Any) -> bool:
    """A generation time (it differs between two runs by design)."""
    if isinstance(v, dt.datetime):
        return True
    return isinstance(v, str) and len(v) >= 16 and v[:4].isdigit() and v[4] == "-" and ":" in v[10:16]


def run_tools(out: Path, exe: Path) -> dict[str, Any]:
    from hrflow.app.tasks import TASKS

    home, inputs, outputs = setup(out)
    before = {p.name: sha(p) for p in inputs.iterdir() if p.is_file()}
    report: dict[str, Any] = {"exe": str(exe), "started": dt.datetime.now().isoformat(timespec="seconds"), "tools": {}}
    app = P.App(exe, home)
    try:
        _desks(app, report, out, inputs, outputs, TASKS)
    finally:
        report["exit_code"] = app.close()
    after = {p.name: sha(p) for p in inputs.iterdir() if p.is_file()}
    report["inputs_unchanged"] = before == after
    log_file = home / "logs" / "hrflow.log"
    report["app_log"] = log_file.read_text(encoding="utf-8") if log_file.exists() else ""
    (out / "tools.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return report


def _desks(app: Any, report: dict[str, Any], out: Path, inputs: Path, outputs: Path, tasks: Any) -> None:
    report["window_s"] = app.window_s
    report["start"] = app.plan([{"do": "wait", "name": "Tools", "timeout": 90}], out / "start.log")
    for tool in tasks:
        t0 = time.perf_counter()
        log = app.plan(desk_steps(tool, inputs), out / f"{tool}.log", timeout=900)
        entry: dict[str, Any] = {"seconds": round(time.perf_counter() - t0, 1), "steps": len(log),
                                 "ok": bool(log) and all(x.get("ok") for x in log)}  # fmt: skip
        if not entry["ok"]:
            entry["failed_step"] = next((x for x in log if not x.get("ok")), log[-1] if log else None)
        saved = next((x["detail"][len("Saved "):] for x in reversed(log) if x.get("do") == "wait"
                      and str(x.get("detail", "")).startswith("Saved ")), None)  # fmt: skip
        entry["receipt"] = saved
        if saved and (outputs / saved).is_file():
            ref = out / "engine" / f"{tool}.xlsx"
            ref.parent.mkdir(exist_ok=True)
            res = reference(tool, inputs, ref)
            entry["engine_findings"] = len(res.findings)
            entry["comparison"] = compare_books(outputs / saved, ref)
        report["tools"][tool] = entry
        print(tool, json.dumps({k: entry.get(k) for k in ("ok", "seconds", "receipt")}), flush=True)
        if not entry["ok"]:
            app.plan([{"do": "dump", "file": str(out / f"{tool}_failed_tree.txt")}], out / f"{tool}_dump.log")
            app.plan([{"do": "invoke", "name": "Cancel", "optional": True}], out / f"{tool}_cancel.log")


# ------------------------------------------------------------------------------------------------ operations
class Failed(Exception):
    pass


def run(app: Any, out: Path, tag: str, steps: list[dict[str, Any]], trail: list[Any]) -> list[dict[str, Any]]:
    log = app.plan(steps, out / f"{tag}.log", timeout=900)
    trail.append({"tag": tag, "ok": bool(log) and all(x.get("ok") for x in log), "log": log})
    if not trail[-1]["ok"]:
        app.plan([{"do": "dump", "file": str(out / f"{tag}_failed_tree.txt")}], out / f"{tag}_dump.log")
        raise Failed(tag)
    return log


def tree(app: Any, out: Path, tag: str) -> list[tuple[str, str, bool]]:
    f = out / f"tree_{tag}.txt"
    app.plan([{"do": "dump", "file": str(f)}], out / f"tree_{tag}.log")
    rows = []
    for line in f.read_text(encoding="utf-8-sig").splitlines():
        parts = [x.strip() for x in line.split(" | ")]
        if len(parts) >= 3:
            rows.append((parts[0], parts[1], parts[2].endswith("True")))
    return rows


def names(rows: list[tuple[str, str, bool]], kind: str = "Button") -> list[str]:
    return [n for t, n, e in rows if t == kind and e]


def choose(app: Any, out: Path, tag: str, options: list[str], trail: list[Any], name: str = "Answer") -> str:
    """Pick the first of ``options`` the select offers (a page select is stepped and read back)."""
    for i, opt in enumerate(options):
        log = app.plan([{"do": "select", "name": name, "option": opt}], out / f"{tag}_{i}.log")
        if log and log[0].get("ok"):
            trail.append({"tag": f"{tag}: {name} = {opt}", "ok": True, "log": log})
            return opt
    raise Failed(f"{tag}: none of {options} offered")


def review_case(app: Any, out: Path, n: int, trail: list[Any], policy: dict[str, Any]) -> str:
    """Decide the case on screen by its kind: the answers, value, row and reason a reviewer would give."""
    rows = tree(app, out, f"case{n}")
    texts = [x for t, x, _e in rows if t == "Text"]
    kind = next((k for k in policy if any(k in x for x in texts)), "other")
    for step in policy.get(kind, policy["other"]):
        choose(app, out, f"case{n}_{len(trail)}", step["answers"], trail)
        steps: list[dict[str, Any]] = []
        if "value" in step:
            steps.append({"do": "set", "name": "Proposed replacement", "value": step["value"]})
        if "row" in step:
            steps.append({"do": "select", "name": "Record to keep in the proposed output", "option": step["row"],
                          "optionPrefix": True})  # fmt: skip
        steps += [{"do": "set", "name": "Reason (required for corrections, deferrals and critical cases)",
                   "value": step.get("reason", "")},
                  {"do": "invoke", "name": "Save decision"}, {"do": "sleep", "ms": 1500}]  # fmt: skip
        run(app, out, f"case{n}_save{len(trail)}", steps, trail)
    return kind


def run_ops(out: Path, exe: Path) -> dict[str, Any]:
    from tests.operations.helpers import write_files as closing_files
    from tests.reconcile import helpers as R

    home, inputs, _outputs = setup(out)
    recon = R.write_files(inputs / "comparison")
    closing = closing_files(inputs / "closing")
    every = [p for p in inputs.rglob("*") if p.is_file()]
    before = {str(p): sha(p) for p in every}
    trail: list[Any] = []
    report: dict[str, Any] = {"exe": str(exe), "started": dt.datetime.now().isoformat(timespec="seconds")}
    app = P.App(exe, home)
    try:
        run(app, out, "start", [{"do": "wait", "name": "Compare files", "timeout": 90}], trail)
        # 1. a fresh comparison: create, three files in Windows' open dialog, edit a source, confirm, match
        run(app, out, "compare_create", [
            {"do": "invoke", "name": "Compare files"}, {"do": "wait", "name": "Create the comparison"},
            {"do": "set", "name": "Month", "value": "2026-10"},
            {"do": "set", "name": "Name (optional)", "value": "October 2026 QA comparison"},
            {"do": "invoke", "name": "Create the comparison"},
            {"do": "wait", "prefix": "Choose file for Source 1", "timeout": 60}], trail)  # fmt: skip
        for i, path in enumerate(recon.values(), start=1):
            run(app, out, f"compare_file{i}", [
                {"do": "invoke", "prefix": f"Choose file for Source {i}"}, {"do": "open", "path": str(path)},
                {"do": "wait", "type": "Any", "contains": path.name, "timeout": 120}, {"do": "sleep", "ms": 800}], trail)  # fmt: skip
        run(app, out, "compare_edit_source", [
            {"do": "wait", "name": "Cancel", "gone": True, "timeout": 120},
            {"do": "set", "name": "Data as of (year-month-day)", "value": "2026-10-31"},
            {"do": "invoke", "prefix": "Save the columns of"}, {"do": "sleep", "ms": 1500}], trail)  # fmt: skip
        for k in range(6):  # every source's column check, as the buttons offer them
            confirm = [x for x in names(tree(app, out, f"confirm{k}")) if x.startswith("Confirm columns of")]
            if not confirm:
                break
            run(app, out, f"compare_confirm{k}", [{"do": "invoke", "name": confirm[0]}, {"do": "sleep", "ms": 1200}], trail)
        run(app, out, "compare_match", [
            {"do": "invoke", "name": "Run matching"}, {"do": "sleep", "ms": 1000},
            {"do": "wait", "name": "Cancel", "gone": True, "timeout": 300}, {"do": "sleep", "ms": 1000}], trail)  # fmt: skip
        report["compare_screen"] = [x for t, x, _e in tree(app, out, "compare_done") if t == "Text"][:80]
        # 2. a comparison case in the employee review: an answer with a reason, saved
        run(app, out, "review_open", [{"do": "invoke", "name": "Employee review"},
                                      {"do": "wait", "name": "Save decision", "timeout": 60}], trail)  # fmt: skip
        recon_answer = choose(app, out, "recon_answer", ["Both are right", "Yes, accept it", "Keep it open"], trail)
        run(app, out, "recon_save", [
            {"do": "set", "name": "Reason (required for corrections, deferrals and critical cases)",
             "value": "Checked against the signed contract"},
            {"do": "invoke", "name": "Save decision"}, {"do": "sleep", "ms": 1500}], trail)  # fmt: skip
        report["recon_answer"] = recon_answer
        # 3. a fresh monthly closing: create, its files, its checks
        run(app, out, "closing_create", [
            {"do": "invoke", "name": "Monthly closing"}, {"do": "wait", "name": "Create operation", "timeout": 60},
            {"do": "set", "name": "Month", "value": "2026-10"},
            {"do": "set", "name": "Name", "value": "October 2026 payroll QA"},
            {"do": "invoke", "name": "Create operation"},
            {"do": "wait", "prefix": "Choose file for Current payroll", "timeout": 60}], trail)  # fmt: skip
        labels = {"current": "Current payroll", "previous": "Previous payroll", "master": "Employee master"}
        for role, path in closing.items():
            run(app, out, f"closing_file_{role}", [
                {"do": "invoke", "prefix": f"Choose file for {labels[role]}"}, {"do": "open", "path": str(path)},
                {"do": "wait", "type": "Any", "contains": path.name, "timeout": 120}, {"do": "sleep", "ms": 800}], trail)  # fmt: skip
        run(app, out, "closing_loaded", [{"do": "wait", "name": "Cancel", "gone": True, "timeout": 120}], trail)
        extra = [x for x in names(tree(app, out, "closing_setup")) if x.startswith("Confirm")]
        if extra:
            run(app, out, "closing_confirm_columns", [{"do": "invoke", "name": extra[0]}, {"do": "sleep", "ms": 1200}], trail)
        run(app, out, "closing_process", [
            {"do": "invoke", "name": "Run checks"}, {"do": "sleep", "ms": 1000},
            {"do": "wait", "name": "Cancel", "gone": True, "timeout": 300}, {"do": "sleep", "ms": 1000}], trail)  # fmt: skip
        # 4. its cases through the inbox and the employee review, with the native decisions
        run(app, out, "closing_cases", [
            {"do": "invoke", "name": "View closing cases"}, {"do": "wait", "name": "Review employee case", "timeout": 60},
            {"do": "invoke", "name": "Review employee case"}, {"do": "wait", "name": "Save decision", "timeout": 60}], trail)  # fmt: skip
        policy = {
            "Invalid amount": [{"answers": ["Correct the value"], "value": "1750.00", "reason": "Letter O typed for zero"},
                               {"answers": ["Accept the correction"], "reason": ""}],
            "Duplicate payroll record": [{"answers": ["Correct the value"], "row": "Row 4", "reason": "Exported twice"},
                                         {"answers": ["Accept the correction"], "reason": ""}],
            "Unexpected change": [{"answers": ["The value is right — no change"], "reason": "Approved by letter"}],
            "other": [{"answers": ["The value is right — no change", "Keep it open"], "reason": "Checked against the signed sheet"}],
        }  # fmt: skip
        decided = []
        for n in range(8):
            decided.append(review_case(app, out, n, trail, policy))
            if "Next page" not in names(tree(app, out, f"next{n}")):
                break
            run(app, out, f"next_case{n}", [{"do": "invoke", "name": "Next page"}, {"do": "sleep", "ms": 1500}], trail)
        report["closing_cases_decided"] = decided
        # 5. the checks again, and the closing package (Astra's confirmation dialog)
        run(app, out, "closing_check", [
            {"do": "invoke", "name": "Monthly closing"}, {"do": "wait", "name": "Check again", "timeout": 60},
            {"do": "invoke", "name": "Check again"}, {"do": "sleep", "ms": 1000},
            {"do": "wait", "name": "Cancel", "gone": True, "timeout": 300}, {"do": "sleep", "ms": 1000}], trail)  # fmt: skip
        if "Record for all" in names(tree(app, out, "closing_gates")):
            run(app, out, "closing_exceptions", [
                {"do": "set", "name": "Reason, e.g. follow up with the branch next month", "value": "Follow up next month"},
                {"do": "invoke", "name": "Record for all"}, {"do": "sleep", "ms": 1500},
                {"do": "invoke", "name": "Check again"}, {"do": "sleep", "ms": 1000},
                {"do": "wait", "name": "Cancel", "gone": True, "timeout": 300}], trail)  # fmt: skip
        run(app, out, "closing_package", [
            {"do": "wait", "name": "Prepare closing package", "enabled": True, "timeout": 60},
            {"do": "invoke", "name": "Prepare closing package"}, {"do": "wait", "name": "Confirm", "timeout": 30},
            {"do": "invoke", "name": "Confirm"}, {"do": "sleep", "ms": 2000},
            {"do": "wait", "type": "Text", "name": "Package prepared", "timeout": 300},
            {"do": "wait", "type": "Text", "name": "Verified", "timeout": 60}], trail)  # fmt: skip
        report["closing_screen"] = [x for t, x, _e in tree(app, out, "closing_done") if t == "Text"][:60]
        # 6. a previous operation reopened from the dashboard's picker
        run(app, out, "previous_operation", [
            {"do": "invoke", "name": "Dashboard"}, {"do": "wait", "name": "Operation", "type": "Menu", "timeout": 60},
            {"do": "select", "name": "Operation", "option": "October 2026 QA comparison"}, {"do": "sleep", "ms": 2000},
            {"do": "wait", "type": "Text", "contains": "October 2026 QA comparison", "timeout": 30}], trail)  # fmt: skip
        report["completed"] = True
    except Failed as exc:
        report["completed"] = False
        report["failed_at"] = str(exc)
    finally:
        report["exit_code"] = app.close()
    report["trail"] = [{"tag": t["tag"], "ok": t["ok"]} for t in trail]
    report["inputs_unchanged"] = before == {str(p): sha(p) for p in every}
    report["store"] = verify_store(home)
    log_file = home / "logs" / "hrflow.log"
    report["app_log"] = log_file.read_text(encoding="utf-8") if log_file.exists() else ""
    (out / "ops.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return report


def verify_store(home: Path) -> dict[str, Any]:
    """What the UI did, read back from the operations store the app wrote (not from the screen)."""
    from hrflow.operations.store import OperationStore

    db = home / "operations" / "hrflow_operations.db"  # where the app keeps it under HRFLOW_HOME
    if not db.exists():
        return {"error": "no operations store"}
    store = OperationStore(db)
    out: dict[str, Any] = {}
    for op in store.operations():
        kind = str(op.kind)
        entry: dict[str, Any] = {"name": op.name, "period": op.period,
                                 "files": sorted(f.file_name for f in store.active_files(op.id).values())}  # fmt: skip
        cases = store.cases(op.id)
        entry["cases"] = sorted(f"{c.code}:{c.employee_key}:{c.state}" + (f":row{c.retain_row}" if c.retain_row else "")
                                for c in cases)  # fmt: skip
        entry["decisions"] = sum(len(store.decisions(c.id)) for c in cases)
        try:
            entry["packages"] = [{"status": p.status, "folder_exists": Path(p.folder).is_dir()} for p in store.packages(op.id)]
        except Exception as exc:  # noqa: BLE001
            entry["packages"] = repr(exc)
        out[f"{kind}:{op.id}"] = entry
    return out


# ------------------------------------------------------------------------------------------------ cancel
def run_cancel(out: Path, exe: Path, rows: int = 150000) -> dict[str, Any]:
    """Export cancellation on a large result: the screen and the disk must tell the same story.

    a) a new file: cancel while writing → either cancelled (no file, no leftover) or completed with the
       receipt (the file exists); b) over an existing file of the user's: cancel while writing → the existing
       file is either untouched (cancelled) or replaced by the complete export (completed); never deleted."""
    from hrflow.demo import synthetic as S

    home, inputs, outputs = setup(out)
    big = S.write_xlsx(inputs / "big_staff.xlsx", {"Employees": S.employees(rows)}, "Synthetic staff")
    mine = outputs / "my_own_report.xlsx"
    mine.write_bytes(b"the user's own file - must never be deleted")
    report: dict[str, Any] = {"rows": rows, "cases": {}}
    app = P.App(exe, home)
    trail: list[Any] = []
    try:
        run(app, out, "cancel_setup", [
            {"do": "wait", "name": "Tools", "timeout": 90}, {"do": "invoke", "name": "Tools"},
            {"do": "invoke", "prefix": "Clean employee data "}, {"do": "invoke", "name": "Choose file…"},
            {"do": "open", "path": str(big)}, {"do": "wait", "type": "Any", "contains": "big_staff.xlsx", "timeout": 600},
            {"do": "wait", "name": "Cancel", "gone": True, "timeout": 600},
            {"do": "invoke", "name": "Run"}, {"do": "wait", "name": "Export", "timeout": 900},
            {"do": "invoke", "name": "Export"}, {"do": "wait", "prefix": "Save export", "timeout": 120}], trail)  # fmt: skip
        for case, target, replace in (("new_file", outputs / "cancelled_export.xlsx", False), ("existing_file", mine, True)):
            before = sha(target) if target.exists() else None
            t0 = time.perf_counter()
            log = app.plan([
                {"do": "invoke", "prefix": "Save export"},
                {"do": "save", "path": str(target), "replace": replace},
                {"do": "invoke", "name": "Cancel", "timeout": 20},
                {"do": "sleep", "ms": 1500},
                {"do": "wait", "name": "Cancel", "gone": True, "timeout": 600}, {"do": "sleep", "ms": 1500},
                {"do": "dump", "file": str(out / f"cancel_{case}.txt")}], out / f"cancel_{case}.log", timeout=900)  # fmt: skip
            texts = [x.split(" | ")[1].strip() for x in (out / f"cancel_{case}.txt").read_text(encoding="utf-8-sig").splitlines()
                     if " | " in x and x.strip().startswith("Text |")]  # fmt: skip
            receipt = next((t for t in texts if t.startswith("Saved ")), None)
            after = sha(target) if target.exists() else None
            leftovers = sorted(p.name for p in outputs.iterdir() if p.name not in (target.name, mine.name, "cancelled_export.xlsx"))
            entry = {"steps_ok": all(x.get("ok") for x in log), "seconds": round(time.perf_counter() - t0, 1),
                     "receipt_shown": receipt, "file_exists": target.exists(), "file_changed": before != after,
                     "other_files_in_folder": leftovers,
                     "failed_step": next((x for x in log if not x.get("ok")), None)}  # fmt: skip
            if case == "new_file":
                entry["consistent"] = (receipt is None and not target.exists()) or (receipt is not None and target.exists())
            else:
                entry["consistent"] = target.exists() and ((receipt is None and not entry["file_changed"]) or
                                                           (receipt is not None and entry["file_changed"]))  # fmt: skip
                entry["user_file_kept"] = target.exists()
            report["cases"][case] = entry
            print(case, json.dumps(entry, default=str)[:400], flush=True)
    except Failed as exc:
        report["failed_at"] = str(exc)
    finally:
        report["exit_code"] = app.close()
    (out / "cancel.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    return report


def main() -> None:
    what, out = sys.argv[1], Path(sys.argv[2])
    exe = Path(sys.argv[3]) if len(sys.argv) > 3 else EXE
    if what == "tools":
        r = run_tools(out, exe)
        print(json.dumps({t: (e["ok"], (e.get("comparison") or {}).get("identical")) for t, e in r["tools"].items()}))
        print("inputs unchanged:", r["inputs_unchanged"], "exit:", r["exit_code"])
    elif what == "cancel":
        r = run_cancel(out, exe)
        print(json.dumps(r, indent=1, default=str)[:2000])
    elif what == "ops":
        r = run_ops(out, exe)
        print(json.dumps({k: r.get(k) for k in ("completed", "failed_at", "inputs_unchanged", "exit_code")}))
        print(json.dumps(r["store"], indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
