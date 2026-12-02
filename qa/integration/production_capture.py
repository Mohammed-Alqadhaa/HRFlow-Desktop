"""QA only: the production frontend (the installed app's own files) in the real host on synthetic data, every
screen and every tool desk, for side-by-side comparison with the approved Studio.

    python qa/integration/production_capture.py FRONTEND_DIR HOME_DIR OUT_DIR --lang ar|en [--size 1500x920]

HOME_DIR becomes the workspace (``HRFLOW_HOME``): on the first run it receives a comparison (the test
fixtures), a payroll closing and an attendance & leave closing built from the synthetic Horizon company files
(``qa/horizon/data``, the files of the owner's "QA Attendance October 2026"), through HRFlow's own services.
The same folder can then be opened by the installed app. Tool desks are filled through the bridge with the
desk plan's example files and run. Motion is off and the stars still, as in the Studio's ``still`` mode.
Writes OUT_DIR/prod_<state>_<lang>.png and prod_index.json.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "qa" / "horizon" / "data"
ATT = {"attendance": "02_attendance_punches_2026-10.xlsx", "schedule": "03_shift_schedule.xlsx",
       "leave": "04_leave_requests_2026-10.xlsx", "master": "01_employees_master.xlsx"}  # fmt: skip
PAY = {"current": "05_payroll_2026-10.xlsx", "previous": "06_payroll_2026-09.xlsx",
       "master": "01_employees_master.xlsx", "overtime": "07_overtime_approved_2026-10.xlsx"}  # fmt: skip
TOOLS = ["inspect", "validate", "clean", "compare", "monthly", "merge", "attendance", "leave", "payroll",
         "contracts", "documents", "department"]  # fmt: skip


def build_store(home: Path) -> dict[str, str]:
    """The three operations, once per workspace. Answers {kind: operation id}."""
    from hrflow.importers.loader import ImportRequest
    from hrflow.operations.service import OperationService, import_file
    from hrflow.operations.store import OperationStore
    from hrflow.reconcile.service import ReconcileService
    from tests.reconcile import helpers as R

    marker = home / "built.json"
    if marker.exists():
        return json.loads(marker.read_text(encoding="utf-8"))
    store = OperationStore()  # the default place under HRFLOW_HOME, where the installed app looks
    rsvc = ReconcileService(store)
    rop = rsvc.create_reconciliation("2026-10", str(home / "HRFlow Operations"), "October 2026 — Employee records", None)
    files = R.write_files(home / "inputs" / "comparison")
    ds = {role: R.register(rsvc, rop, role, path) for role, path in files.items()}
  # register() confirms each source's columns
    R.run(rsvc, store.operation(rop.id), ds)
    svc = OperationService(store)
    ids = {"reconcile": rop.id}
    policy = json.loads((ROOT / "qa" / "horizon" / "policy.json").read_text("utf-8"))["attendance"]
    att_opts = {"working_days": policy["working_days"], "shift_start": policy["default_shift"][0],
                "shift_end": policy["default_shift"][1], "grace_late": policy["grace_late"],
                "grace_early": policy["grace_early"], "overtime_threshold": policy["overtime_threshold"],
                "duplicate_window": policy["duplicate_window"], "day_boundary": policy["day_boundary"],
                "holidays": "\n".join(policy["holidays"]), "report_missing_days": True}  # fmt: skip
    for kind, name, plan, opts in (("payroll", "QA Payroll October 2026", PAY, {}),
                                   ("attendance", "QA Attendance October 2026", ATT, att_opts)):  # fmt: skip
        inputs = home / "inputs" / kind
        inputs.mkdir(parents=True, exist_ok=True)
        op = svc.create(kind, "2026-10", str(home / "HRFlow Operations"), name, opts, "QA")
        dss = {}
        for role, f in plan.items():
            shutil.copy2(DATA / f, inputs / f)
            req = ImportRequest(str(inputs / f))
            d, size, digest = import_file(req)
            svc.register(op, role, req, d, size, digest, "QA")
            dss[role] = d
            store.save_mapping(op.id, role, svc.suggest(op, role, d), None, "QA")
        op = store.operation(op.id)
        svc.record_run(op, dss, svc.compute_all(op, dss), svc.stamp())
        ids[kind] = op.id
    marker.write_text(json.dumps(ids), encoding="utf-8")
    return ids


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("frontend", type=Path)
    ap.add_argument("home", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--lang", default="ar")
    ap.add_argument("--size", default="1500x920")
    args = ap.parse_args()
    args.home.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    os.environ["HRFLOW_QA_HOME"] = str(args.home)
    os.environ["HRFLOW_HOME"] = str(args.home)
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT))
    os.environ["QT_QPA_PLATFORM"] = "windows"
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    import reference_harness as H
    from hrflow.webhost.host import build_window, configure_engine

    configure_engine()
    app = QApplication([sys.argv[0]])
    from tests.conftest import EXAMPLES
    from tests.ui.desk_plan import DESKS
    from webengine_check import Page, pump

    from hrflow.operations.store import OperationStore
    from hrflow.utils.settings import Settings, save_settings
    from hrflow.webhost.api import HostApi

    ids = build_store(args.home)
    save_settings(Settings(language=args.lang, motion="off", stars="static").validate(), args.home / "settings.json")
    events: list[dict[str, Any]] = []
    picks: list[str] = []
    api = HostApi(lambda _l, _m: list(picks), lambda _s, _e: None, events.append, OperationStore(),
                  args.home / "settings.json")  # fmt: skip

    def act(tool: str, op: str, fields: dict[str, Any]) -> dict[str, Any]:
        rev = api.read({"version": 1, "route": "tools", "tool": tool})["revision"]
        return api.act({"version": 1, "route": "tools", "tool": tool, "revision": rev, "id": op, "operation": op,
                        "fields": fields})  # fmt: skip

    def finished(job: dict[str, Any]) -> bool:
        return any(e["type"] == "job" and e["job"]["id"] == job["id"] and e["job"]["state"] in
                   ("completed", "failed", "cancelled") for e in events)  # fmt: skip

    for tool in TOOLS:  # every desk with its example files and a result, as a person would leave it
        slots, options = DESKS[tool]
        for slot, names in slots.items():
            picks[:] = [str(EXAMPLES / n) for n in names]
            tokens = [f["token"] for f in act(tool, "selectFiles", {"slot": slot})["files"]]
            job = act(tool, "configureSource", {"slot": slot, "files": tokens})["job"]
            H.pump_until(lambda j=job: finished(j))
        desk = api.read({"version": 1, "route": "tools", "tool": tool})["data"]
        fields: dict[str, Any] = {"options": options}
        if desk.get("mappingReview", {}).get("needsConfirmation"):
            fields["confirmMapping"] = desk["mappingReview"]["fingerprint"]
        job = act(tool, "runTool", fields)["job"]
        H.pump_until(lambda j=job: finished(j))
    site = args.home / "frontend_copy" / "frontend"
    H.copy_frontend(args.frontend, site, manifest=True)
    w, h = (int(x) for x in args.size.split("x"))
    win = build_window(site, api, manifest_required=True)
    win.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    win.resize(w, h)
    H.place(win, app)
    win.show()
    view = win.centralWidget()
    pg = Page(view)
    pg.wait_ready()
    index: dict[str, Any] = {"lang": args.lang, "operations": ids, "states": []}

    def shot(state: str) -> None:
        pg.js("scrollTo(0,0)")
        pump(0.8)
        name = f"prod_{state}_{args.lang}.png"
        view.grab().save(str(args.out / name))
        index["states"].append({"state": state, "png": name})
        print(name, flush=True)

    for kind in ("attendance", "payroll", "reconcile"):
        pg.go("dashboard", api)
        pg.js("(()=>{const s=document.querySelector('[data-dash-operation]');if(!s)return false;"
              f"s.value={json.dumps(ids[kind])};s.dispatchEvent(new Event('change',{{bubbles:true}}));return true}})()")  # fmt: skip
        H.pump_until(lambda: pg.js("!loading&&model&&model.data&&model.data.operation&&model.data.operation.id") == ids[kind], 30)
        shot(f"dashboard_{kind}")
    for state in ("inbox", "review", "compare", "settings"):
        pg.go(state, api)
        shot(state)
    # the closing as a person sees it after running its checks (the Studio shows a checked period)
    pg.go("closing", api)
    H.pump_until(lambda: api.flow._job("closing") is None, 120)
    rev = api.flow.revision("closing")
    started = api.act({"version": 1, "route": "closing", "revision": rev, "id": "check", "operation": "checkClosing",
                       "fields": {}})  # fmt: skip
    job = (started.get("value") or started).get("job") if isinstance(started, dict) else None
    if job:
        H.pump_until(lambda: api.jobs[job["id"]].state in ("completed", "failed", "cancelled"), 1500)
    pg.js("document.querySelector(\"button[data-route='dashboard']\").click()")
    pg.wait_ready("dashboard", None)
    pg.go("closing", api)
    shot("closing")
    pg.js("document.querySelector(\"button[data-route='tools']\").click()")
    pg.wait_ready("tools", None)
    shot("tools")
    for tool in TOOLS:
        pg.js("document.querySelector(\"button[data-route='tools']\").click()")
        pg.wait_ready("tools", None)
        pg.js(f"document.querySelector(\"button[data-tool='{tool}']\").click()")
        pg.wait_ready("tools", tool)
        shot(f"desk_{tool}")
    (args.out / f"prod_index_{args.lang}.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    win.close()
    api.shutdown()


if __name__ == "__main__":
    main()
