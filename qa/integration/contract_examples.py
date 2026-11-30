"""Representative request/response pairs for every route of the frontend contract, produced by the real
HRFlow backend on synthetic files (all records invented), for the frontend developer.

Run:  python qa/integration/contract_examples.py OUT_DIR [SCHEMA_DIR]
Builds a reconciliation and a payroll closing from the test fixtures in an isolated HRFLOW_HOME, then sends
each request through the same JSON boundary the QWebChannel uses (``channel.dispatch``) and writes one JSON
file per topic: the request, the answer (long lists trimmed, marked "…"), and the job events it caused.
SCHEMA_DIR receives the exact shapes of the untrimmed answers (per route, per action, per event and error;
"key?" = present only in some answers) and the contract's constants.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
os.environ["HRFLOW_HOME"] = tempfile.mkdtemp(prefix="hrflow-examples-")  # never the user's own data

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

TERMINAL = ("completed", "failed", "cancelled")
MAPS = {"evidence", "values", "counts", "stats", "options", "slots", "mapping"}  # keyed by ids, not by fields


def shape(v: Any, parent: str = "") -> Any:
    """The structure of a JSON value: field names kept, values replaced by their JSON type."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        items = [shape(x, parent) for x in v]
        if not items:
            return []
        merged = items[0]
        for x in items[1:]:
            merged = merge(merged, x)
        return [merged]
    if parent in MAPS and v:
        merged = None
        for x in v.values():
            sx = shape(x)
            merged = sx if merged is None else merge(merged, sx)
        return {"<id>": merged}
    return {k: shape(x, k) for k, x in v.items()}


def merge(a: Any, b: Any) -> Any:
    if a == b:
        return a
    if isinstance(a, dict) and isinstance(b, dict):
        da = {k.rstrip("?"): (v, k.endswith("?")) for k, v in a.items()}
        db = {k.rstrip("?"): (v, k.endswith("?")) for k, v in b.items()}
        out: dict[str, Any] = {}
        for k in dict.fromkeys([*da, *db]):
            if k in da and k in db:
                v, optional = merge(da[k][0], db[k][0]), da[k][1] or db[k][1]
            else:
                v, optional = (da.get(k) or db[k])[0], True
            out[k + ("?" if optional else "")] = v
        return out
    if isinstance(a, list) and isinstance(b, list):
        if not a or not b:
            return a or b
        return [merge(a[0], b[0])]
    if isinstance(a, str) and isinstance(b, str):
        return "|".join(sorted(set(a.split("|")) | set(b.split("|"))))
    return {"oneOf": [a, b]}


def trim(v: Any, depth: int = 0) -> Any:
    """Keep the shape, drop the bulk: lists to 3 items, dictionaries of records to 3 keys, long text cut."""
    if isinstance(v, list):
        out = [trim(x, depth + 1) for x in v[:3]]
        if len(v) > 3:
            out.append(f"… {len(v) - 3} more")
        return out
    if isinstance(v, dict):
        keys = list(v)
        record_map = len(keys) > 6 and all(isinstance(v[k], dict) for k in keys)  # e.g. evidence by id
        kept = keys[:3] if record_map else keys
        out = {k: trim(v[k], depth + 1) for k in kept}
        if record_map:
            out["…"] = f"{len(keys) - 3} more"
        return out
    if isinstance(v, str) and len(v) > 400:
        return v[:400] + "…"
    return v


class Recorder:
    def __init__(self, api: Any) -> None:
        self.api = api
        self.events: list[dict[str, Any]] = []
        api.emit = self.events.append
        self.topics: dict[str, list[dict[str, Any]]] = {}
        self.shapes: dict[str, Any] = {}

    def call(
        self, topic: str, title: str, method: str, req: dict[str, Any], wait: bool = True
    ) -> dict[str, Any]:
        from hrflow.webhost.channel import dispatch

        n0 = len(self.events)
        answer = json.loads(dispatch(self.api, method, json.dumps(req)))
        job = (answer.get("value") or {}).get("job") if answer.get("ok") else None
        if wait and job and job.get("state") not in TERMINAL:
            end = time.monotonic() + 120
            while time.monotonic() < end and not any(
                e["type"] == "job" and e["job"]["id"] == job["id"] and e["job"]["state"] in TERMINAL
                for e in self.events[n0:]
            ):
                QCoreApplication.processEvents()
                time.sleep(0.005)
        end = time.monotonic() + 120  # jobs a read starts (opening a comparison loads its files)
        while time.monotonic() < end and any(
            j.state in ("queued", "running") for j in self.api.jobs.values()
        ):
            QCoreApplication.processEvents()
            time.sleep(0.005)
        if answer.get("ok"):
            route = req.get("route", "")
            key = (f"read.{route}" + (".desk" if req.get("tool") else ".directory" if route == "tools" else "")
                   if method == "read" else f"act.{req.get('operation')}")  # fmt: skip
            self._keep(key, answer["value"])
        else:
            self._keep("error", answer["error"])
        for e in self.events[n0:]:
            self._keep(f"event.{e['type']}", e)
        entry: dict[str, Any] = {"title": title, "method": method, "request": req, "answer": trim(answer)}
        events = self.events[n0:]
        if events:
            jobs = [e for e in events if e["type"] == "job"]
            entry["events"] = (
                trim(jobs[:2] + jobs[-1:] if len(jobs) > 3 else jobs)
                + [e for e in events if e["type"] == "revision"][:1]
            )
        self.topics.setdefault(topic, []).append(entry)
        return answer

    def _keep(self, key: str, value: Any) -> None:
        sv = shape(value)
        self.shapes[key] = sv if key not in self.shapes else merge(self.shapes[key], sv)

    def read(self, topic: str, title: str, route: str, **kw: Any) -> dict[str, Any]:
        r = self.call(topic, title, "read", {"version": 1, "route": route, **kw})
        assert r["ok"], r
        return r["value"]

    def act(self, topic: str, title: str, route: str, operation: str, fields: dict[str, Any], aid: str,
            revision: str, tool: str | None = None) -> dict[str, Any]:  # fmt: skip
        req = {"version": 1, "route": route, **({"tool": tool} if tool else {}), "revision": revision, "id": aid,
               "operation": operation, "fields": fields}  # fmt: skip
        return self.call(topic, title, "act", req)


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    QApplication.instance() or QApplication(sys.argv[:1])
    from tests.conftest import EXAMPLES
    from tests.operations.test_payroll_operation import _ready_operation
    from tests.reconcile import helpers as R
    from tests.ui.desk_plan import DESKS

    import hrflow.ui.ops_page as ops_page
    from hrflow.operations.store import OperationStore
    from hrflow.webhost.api import HostApi

    tmp = Path(os.environ["HRFLOW_HOME"])
    ops_page.default_workspace = lambda: str(tmp / "comparisons")  # type: ignore[assignment]
    svc, op, ds = R.make_recon(tmp)
    R.run(svc, op, ds)
    _ready_operation(tmp)  # a payroll closing in the same operations file
    picks: list[str] = []
    api = HostApi(lambda _l, _m: list(picks), lambda _s, _e: None, None, OperationStore(tmp / "state" / "ops.db"),
                  tmp / "settings.json")  # fmt: skip
    rec = Recorder(api)

    # dashboard and settings
    rec.read("01_dashboard", "Dashboard of the latest job", "dashboard")
    s = rec.read("02_settings", "Settings panel", "settings")
    rec.act("02_settings", "Save preferences exactly as app.js sends them", "settings", "savePreferences",
            {"theme": "selvedge", "appearance": "dark", "locale": "en", "largeText": "false", "motion": "full",
             "stars": "soft", "slot": 0}, "save", s["revision"])  # fmt: skip

    # a tool desk: choose the files (each choice loads the file as a job), run, prepare the export
    rec.read("03_tools", "Tool directory", "tools")
    slots, options = DESKS["payroll"]
    from hrflow.app.tasks import TASKS

    order = [x.id for x in TASKS["payroll"].slots]
    for slot_id, names in slots.items():
        picks[:] = [str(EXAMPLES / n) for n in names]
        d = rec.read("03_tools", f"Payroll desk before choosing '{slot_id}'", "tools", tool="payroll")
        rec.act("03_tools", f"Choose the '{slot_id}' file (host picker; the file loads as a job)", "tools",
                "selectFiles", {"slot": order.index(slot_id)}, "choose", d["revision"], "payroll")  # fmt: skip
    d = rec.read("03_tools", "Payroll desk with its files", "tools", tool="payroll")
    fields = {x["id"]: x["value"] for sec in d["sections"] for x in sec.get("fields", [])}
    fields.update({f"opt.{k}": str(v) for k, v in options.items()})
    if d["data"].get("mappingReview", {}).get("needsConfirmation"):
        fields["confirmMapping"] = d["data"]["mappingReview"]["fingerprint"]
    rec.act("03_tools", "Run the tool with the form values app.js sends", "tools", "runTool", {**fields, "slot": 0},
            "run", d["revision"], "payroll")  # fmt: skip
    d = rec.read("03_tools", "Payroll desk with results, visuals and evidence", "tools", tool="payroll")
    rec.act("03_tools", "Prepare the export view", "tools", "prepareExport", {"slot": 0}, "export", d["revision"],
            "payroll")  # fmt: skip

    # inbox
    rec.read("04_inbox", "Inbox, default view", "inbox")
    rec.read("04_inbox", "Inbox with filters applied (Apply button)", "inbox",
             filters={"inbox.view": "needs_action", "inbox.operation": "", "inbox.search": "",
                      "inbox.critical": "true"})  # fmt: skip

    # employee review
    v = rec.read("05_review", "Review: the current case", "review")
    rec.act("05_review", "Save without an answer (refused, names the field)", "review", "saveDecision",
            {"decision.answer": "", "decision.reason": "", "sourceId": "s1", "slot": 0}, "save", v["revision"])  # fmt: skip
    needs = next((a["id"] for a in v["data"]["case"]["answers"] if a["requiresReason"]), None)
    if needs:
        rec.act("05_review", "An answer that needs a reason, without one (refused)", "review", "saveDecision",
                {"decision.answer": needs, "decision.reason": "", "slot": 0}, "save", v["revision"])  # fmt: skip
        rec.act("05_review", "The same answer with a reason (recorded)", "review", "saveDecision",
                {"decision.answer": needs, "decision.reason": "Checked against the signed contract", "slot": 0},
                "save", v["revision"])  # fmt: skip
        rec.act("05_review", "The old revision again (refused: stale)", "review", "saveDecision",
                {"decision.answer": "ask", "slot": 0}, "save", v["revision"])  # fmt: skip
    v = rec.read("05_review", "Review after saving: the same case, committed (the seal)", "review")
    if v.get("nextCursor"):
        rec.read("05_review", "Next case (your Next page button)", "review", cursor=v["nextCursor"])

    # compare files: a new comparison, its sources, the column check and the match
    c = rec.read("06_compare", "Compare files: the latest comparison", "compare")
    rec.act("06_compare", "Create a comparison with a bad month (refused)", "compare", "configureSource",
            {"compare.period": "October", "compare.name": "", "slot": 0}, "create", c["revision"])  # fmt: skip
    rec.act("06_compare", "Create a comparison", "compare", "configureSource",
            {"compare.period": "2026-11", "compare.name": "November 2026 — Employee records", "slot": 0},
            "create", api.flow.revision("compare"))  # fmt: skip
    files = R.write_files(tmp / "inputs-2")
    for role, path in files.items():
        picks[:] = [str(path)]
        rec.act("06_compare", f"Choose the file for {role} (host picker; imported as a job)", "compare",
                "selectFiles", {"slot": 0}, f"file:{role}", api.flow.revision("compare"))  # fmt: skip
    rec.read("06_compare", "Sources chosen, columns to confirm", "compare")
    rec.act("06_compare", "Match before confirming (the service refuses it; the job fails with its message)",
            "compare", "runComparison", {"slot": 0}, "match", api.flow.revision("compare"))  # fmt: skip
    for role in files:
        rec.act("06_compare", f"Confirm the columns of {role}", "compare", "mapColumns", {"slot": 0},
                f"confirm:{role}", api.flow.revision("compare"))  # fmt: skip
    rec.act("06_compare", "Match (a job with the engine's progress)", "compare", "runComparison", {"slot": 0},
            "match", api.flow.revision("compare"))  # fmt: skip
    rec.read("06_compare", "Compare files after matching", "compare")

    # monthly closing
    k = rec.read("07_closing", "Monthly closing before the checks run", "closing")
    rec.act("07_closing", "Run the closing checks (job)", "closing", "checkClosing", {"slot": 0}, "check",
            k["revision"])  # fmt: skip
    k = rec.read("07_closing", "Closing checklist, stages and counts", "closing")
    rec.act("07_closing", "Prepare the package while gates fail (refused)", "closing", "closePeriod", {"slot": 0},
            "close", k["revision"])  # fmt: skip

    # errors
    rec.call("08_errors", "Unknown route", "read", {"version": 1, "route": "admin"})
    rec.call("08_errors", "Unsupported version", "read", {"version": 2, "route": "dashboard"})
    rec.call("08_errors", "An inbox filter that does not exist", "read",
             {"version": 1, "route": "inbox", "filters": {"inbox.sql": "1"}})  # fmt: skip
    rec.call("08_errors", "A path where a file token is expected", "act",
             {"version": 1, "route": "tools", "tool": "inspect", "revision": "tools:inspect:0", "id": "x",
              "operation": "configureSource", "fields": {"slot": "data", "files": ["C:/Windows/win.ini"]}})  # fmt: skip

    for topic, entries in rec.topics.items():
        (out / f"{topic}.json").write_text(
            json.dumps(entries, indent=1, ensure_ascii=False), encoding="utf-8"
        )
    schemas = Path(sys.argv[2]) if len(sys.argv) > 2 else out.parent / "schemas"
    schemas.mkdir(parents=True, exist_ok=True)
    for key, sv in sorted(rec.shapes.items()):
        (schemas / f"{key}.json").write_text(json.dumps(sv, indent=1, ensure_ascii=False), encoding="utf-8")
    from hrflow.webhost import contract as K
    from hrflow.webhost import workflow as W
    from hrflow.webhost.channel import MAX_REQUEST

    constants = {
        "contractVersion": K.CONTRACT_VERSION, "contractRevision": K.CONTRACT_REVISION, "routes": list(K.ROUTES),
        "operationalRoutes": list(W.ROUTES), "tools": list(K.TOOLS), "operations": list(K.OPERATIONS),
        "jobStates": list(K.JOB_STATES), "pageSize": K.PAGE_SIZE, "maxPageSize": K.MAX_PAGE_SIZE,
        "errorCodes": list(K.ERROR_CODES), "maxRequestBytes": MAX_REQUEST,
        "patterns": {"id": K._ID.pattern, "fileToken": K._TOKEN.pattern, "cursor": K._CURSOR.pattern},
    }  # fmt: skip
    (schemas / "constants.json").write_text(json.dumps(constants, indent=1), encoding="utf-8")
    api.shutdown()
    print(json.dumps({t: len(e) for t, e in rec.topics.items()}))


if __name__ == "__main__":
    main()
