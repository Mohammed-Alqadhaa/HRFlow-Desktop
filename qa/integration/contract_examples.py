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
        items = [shape(x) for x in v]  # records in a list are shaped by their fields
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


def _alts(x: Any) -> list[Any]:
    return list(x["oneOf"]) if isinstance(x, dict) and set(x) == {"oneOf"} else [x]


def _kind(x: Any) -> str:
    return "text" if isinstance(x, str) else "list" if isinstance(x, list) else "object"


def merge(a: Any, b: Any) -> Any:
    if a == b:
        return a
    if len(_alts(a)) > 1 or len(_alts(b)) > 1 or _kind(a) != _kind(b):  # a choice of kinds: one entry per kind
        kinds: dict[str, Any] = {}
        for x in _alts(a) + _alts(b):
            k = _kind(x)
            kinds[k] = merge(kinds[k], x) if k in kinds else x
        alts = list(kinds.values())
        return alts[0] if len(alts) == 1 else {"oneOf": alts}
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
    return {"oneOf": [a, b]}  # not reached: kinds differ above


WHOLE = {"sections", "actions", "fields", "answers", "operations", "options", "events"}  # structure, kept whole


def trim(v: Any, depth: int = 0, key: str = "") -> Any:
    """Keep the shape, drop the bulk: data lists to 3 items, dictionaries of records to 3 keys, long text cut
    (the page structure itself, sections, fields, actions and answers, is kept whole)."""
    if isinstance(v, list) and key in WHOLE:
        return [trim(x, depth + 1) for x in v]
    if isinstance(v, list):
        out = [trim(x, depth + 1) for x in v[:3]]
        if len(v) > 3:
            out.append(f"… {len(v) - 3} more")
        return out
    if isinstance(v, dict):
        keys = list(v)
        record_map = len(keys) > 6 and all(isinstance(v[k], dict) for k in keys)  # e.g. evidence by id
        kept = keys[:3] if record_map else keys
        out = {k: trim(v[k], depth + 1, k) for k in kept}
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


def field_of(view: dict[str, Any], fid: str) -> dict[str, Any] | None:
    return next((x for s in view["sections"] for x in s.get("fields", []) if x["id"] == fid), None)


def contract13(rec: Recorder, api: Any, tmp: Path, picks: list[str]) -> None:
    """The additions of contract revision 1.3, on the same synthetic store."""
    from tests.conftest import write_xlsx
    from tests.operations.helpers import write_files as closing_files
    from tests.reconcile import helpers as R

    rev = api.flow.revision
    # B: stored operations chosen by id (compare, closing, review)
    c = rec.read("10_operations", "Compare files: data.operations lists the stored comparisons", "compare")
    first = c["data"]["operations"][-1]["id"]
    rec.read("10_operations", "Compare files with a chosen comparison (read.operation)", "compare", operation=first)
    k = rec.read("10_operations", "Monthly closing: data.operations lists the stored closings", "closing")
    closing_id = k["data"]["operation"]["id"]
    rec.read("10_operations", "Monthly closing with a chosen closing", "closing", operation=closing_id)
    rec.read("10_operations", "Employee review limited to one stored operation", "review", operation=first)
    rec.call("10_operations", "A closing id on the compare screen (refused)", "read",
             {"version": 1, "route": "compare", "operation": closing_id})  # fmt: skip

    # A: a new comparison; a workbook with two data sheets, a Windows-1256 CSV, editable columns
    rec.act("11_sources", "Create a comparison", "compare", "configureSource",
            {"compare.period": "2026-12", "compare.name": "December 2026 — Sources", "slot": 0}, "create",
            rev("compare"))  # fmt: skip
    (tmp / "inputs-3").mkdir(exist_ok=True)
    book = write_xlsx(tmp / "inputs-3" / "hr_two_sheets.xlsx", {"Notes": (["Remark"], [["prepared by HR"]]),
                      "Employees": (R.MASTER_HEAD, R.MASTER)})  # fmt: skip
    picks[:] = [str(book)]
    rec.act("11_sources", "Choose a workbook with two data sheets: the sheet is asked first (no job yet)",
            "compare", "selectFiles", {"slot": 0}, "file:s1", rev("compare"))  # fmt: skip
    rec.read("11_sources", "The sheet question (intake.s1.sheet) and its action sheet:s1", "compare")
    rec.act("11_sources", "Answer a sheet that is not in the workbook (refused)", "compare", "configureSource",
            {"intake.s1.sheet": "Payroll", "slot": 0}, "sheet:s1", rev("compare"))  # fmt: skip
    rec.act("11_sources", "Answer the sheet: the file is read as a job", "compare", "configureSource",
            {"intake.s1.sheet": "Employees", "slot": 0}, "sheet:s1", rev("compare"))  # fmt: skip
    csv = tmp / "inputs-3" / "payroll_cp1256.csv"
    text = "رقم الموظف;الاسم;القسم\n000101;Lina Haddad;Finance\n000102;Omar Saleh;Sales\n"
    csv.write_bytes(text.encode("cp1256"))
    picks[:] = [str(csv)]
    rec.act("11_sources", "Choose a CSV whose encoding cannot be decided: the job fails asking for it", "compare",
            "selectFiles", {"slot": 0}, "file:s2", rev("compare"))  # fmt: skip
    v = rec.read("11_sources", "The encoding question (intake.s2.encoding) with the suggested encoding", "compare")
    enc = field_of(v, "intake.s2.encoding")
    rec.act("11_sources", "Answer the encoding: the file is read with it", "compare", "configureSource",
            {"intake.s2.encoding": (enc or {}).get("value") or "cp1256", "slot": 0}, "encoding:s2",
            rev("compare"))  # fmt: skip
    rec.read("11_sources", "Editable source description and columns (src.<slot>.*, action mapping:<slot>)",
             "compare")  # fmt: skip
    rec.act("11_sources", "Map a column the file does not have (refused, names the field)", "compare",
            "mapColumns", {"src.s1.field.department": "Cost centre", "slot": 0}, "mapping:s1", rev("compare"))  # fmt: skip
    rec.act("11_sources", "Save the description and columns (the column confirmation is withdrawn)", "compare",
            "mapColumns", {"src.s1.name": "HR master — December", "src.s1.as_of": "2026-12-31", "slot": 0},
            "mapping:s1", rev("compare"))  # fmt: skip
    rec.read("11_sources", "After saving: the columns are confirmed again before matching", "compare")

    # B: a new monthly closing, its files, its columns, the payroll check and the run
    rec.act("12_closing_setup", "Create a monthly closing", "closing", "configureSource",
            {"closing.kind": "payroll", "closing.period": "2026-12", "closing.name": "December 2026 payroll",
             "slot": 0}, "create", rev("closing"))  # fmt: skip
    files = closing_files(tmp / "inputs-4")
    for role, path in files.items():
        picks[:] = [str(path)]
        rec.act("12_closing_setup", f"Choose the {role} file (host picker; read as a job)", "closing",
                "selectFiles", {"slot": 0}, f"file:{role}", rev("closing"))  # fmt: skip
    v = rec.read("12_closing_setup", "Files, column fields per role, the payroll check and the check settings",
                 "closing")  # fmt: skip
    col = next((x for s in v["sections"] for x in s.get("fields", []) if x["id"].startswith("role.current.")), None)
    if col is not None:
        rec.act("12_closing_setup", "Save the columns of the current payroll (as rendered)", "closing",
                "mapColumns", {col["id"]: col["value"], "slot": 0}, "mapping:current", rev("closing"))  # fmt: skip
    v = rec.read("12_closing_setup", "Before the payroll column check", "closing")
    if any(a["id"] == "confirm:current" for a in v["actions"]):
        rec.act("12_closing_setup", "Confirm the payroll columns", "closing", "mapColumns", {"slot": 0},
                "confirm:current", rev("closing"))  # fmt: skip
    rec.act("12_closing_setup", "Run the checks of this closing (job)", "closing", "runTool",
            {"opt.change_threshold_pct": "10", "slot": 0}, "process", rev("closing"))  # fmt: skip
    k = rec.read("12_closing_setup", "The closing after its run: stages, counts and its cases", "closing")

    # C: a closing case in the employee review, with the native decisions
    from hrflow.operations.service import OperationService

    op = api.flow.store.operation(k["data"]["operation"]["id"])
    cases = OperationService(api.flow.store).cases_for(op)
    case = next((x for x in cases if x.code == "PAYROLL_INVALID_AMOUNT"), cases[0])
    v = rec.read("13_case_review", "A closing case in the review: facts, history and data.case.answers",
                 "review", filters={"case": case.id})  # fmt: skip
    rec.act("13_case_review", "Propose a corrected amount without a reason (refused)", "review", "saveDecision",
            {"decision.answer": "propose_correction", "decision.value": "1750.00", "slot": 0}, "save",
            v["revision"])  # fmt: skip
    rec.act("13_case_review", "Propose a corrected amount with a reason (recorded)", "review", "saveDecision",
            {"decision.answer": "propose_correction", "decision.value": "1750.00",
             "decision.reason": "Letter O typed for zero", "slot": 0}, "save", v["revision"])  # fmt: skip
    v = rec.read("13_case_review", "The same case, committed, with the next answers", "review")
    rec.act("13_case_review", "Accept the proposal for the output", "review", "saveDecision",
            {"decision.answer": "accept_for_output", "slot": 0}, "save", v["revision"])  # fmt: skip
    dup = next((x for x in cases if x.code == "PAYROLL_DUPLICATE"), None)
    if dup is not None:
        rec.read("13_case_review", "A duplicate: the correction is a row choice (decision.row)", "review",
                 filters={"case": dup.id})  # fmt: skip

    # F: dashboard priorities, activity and operator
    from hrflow.utils.settings import Settings, save_settings

    rec.read("14_dashboard", "Dashboard without an operator label (none is invented)", "dashboard",
             operation=op.id)  # fmt: skip
    save_settings(Settings(reviewer_label="Payroll desk").validate(), api.settings_path)
    rec.read("14_dashboard", "Dashboard with the reviewer label from settings", "dashboard", operation=op.id)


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
    saves: list[str] = []  # what the host's save dialog answers (empty: the user cancelled it)
    api = HostApi(lambda _l, _m: list(picks), lambda _s, _e: saves.pop(0) if saves else None, None,
                  OperationStore(tmp / "state" / "ops.db"), tmp / "settings.json")  # fmt: skip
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
    # 1.3 (D): the desk itself returns the exportFile action while its export view is current
    d = rec.read("09_export", "Desk with a current export view: the exportFile action is in actions", "tools",
                 tool="payroll")  # fmt: skip
    (tmp / "exports").mkdir(exist_ok=True)
    saves[:] = [str(tmp / "exports" / "payroll-review.xlsx")]
    rec.act("09_export", "Save the export (host save dialog; written as a job, receipt afterwards)", "tools",
            "exportFile", {"export.format": "xlsx", "export.language": "en", "slot": 0}, "exportFile",
            d["revision"], "payroll")  # fmt: skip
    rec.read("09_export", "Desk after saving: the receipt (file name only, never a path)", "tools", tool="payroll")
    d = rec.read("09_export", "Desk before running again", "tools", tool="payroll")
    rec.act("09_export", "Run again: a new result drops the old export view and receipt", "tools", "runTool",
            {**fields, "slot": 0}, "run", d["revision"], "payroll")  # fmt: skip
    rec.read("09_export", "Desk after the new run: no export view, no exportFile action", "tools", tool="payroll")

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

    contract13(rec, api, tmp, picks)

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
        "contractVersion": K.CONTRACT_VERSION, "contract": K.CONTRACT_REVISION,
        "contractRevision": K.CONTRACT_ADDITIONS, "routes": list(K.ROUTES),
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
