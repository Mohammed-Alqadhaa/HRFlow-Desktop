"""Contract 1.3: source configuration, operation selection, closing set-up and case review, exports, job
scope, dashboard information, and the host's serving rule. Real services, synthetic files."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from hrflow.operations.model import CaseState
from hrflow.operations.service import OperationService, fingerprint
from tests.conftest import write_xlsx
from tests.reconcile import helpers as R
from tests.webhost.test_workflows import Flow, _recon


def _workspace(monkeypatch: Any, tmp_path: Path) -> None:
    import hrflow.ui.ops_page as ops_page

    monkeypatch.setattr(ops_page, "default_workspace", lambda: str(tmp_path / "operations"))


def _wait_idle(f: Flow, qtbot: Any, scope: str) -> None:
    qtbot.waitUntil(lambda: f.api.flow._job(scope) is None, timeout=60000)


# ---------------------------------------------------------------------------------------------- the wire
def test_wire_level_stays_1_2_and_announces_1_3(tmp_path: Path) -> None:
    f = Flow(tmp_path)
    for route in ("dashboard", "settings", "tools", "inbox"):
        answer = f.read(route)
        assert answer["contract"] == "1.2" and answer["contractRevision"] == "1.4"


# ---------------------------------------------------------------------------------------------- E: job scope
def test_jobs_carry_their_scope_and_finished_jobs_are_bounded(tmp_path: Path, qtbot: Any) -> None:
    _recon(tmp_path)
    f = Flow(tmp_path)
    f.read("compare")  # opening the comparison loads its files: a job started by a read
    jobs = [e["job"] for e in f.events if e["type"] == "job"]
    assert (
        jobs and jobs[0]["scope"] == "compare" and jobs[0]["route"] == "compare" and jobs[0]["tool"] is None
    )
    assert (
        any(j["scope"] == "compare" for j in f.read("compare")["jobs"]) or f.api.flow._job("compare") is None
    )
    _wait_idle(f, qtbot, "compare")
    api = f.api
    from hrflow.webhost.api import Job

    for i in range(api.JOBS_KEPT + 30):
        api.jobs[f"old-{i}"] = Job(id=f"old-{i}", operation="x", scope="tools:inspect", state="completed")
    api._prune_jobs()
    assert (
        sum(1 for j in api.jobs.values() if j.state in ("completed", "failed", "cancelled")) == api.JOBS_KEPT
    )


# ---------------------------------------------------------------------------------------------- D: exports
def _desk_with_result(tmp_path: Path, qtbot: Any) -> tuple[Any, str]:
    from tests.conftest import EXAMPLES
    from tests.webhost.test_host_api import Harness

    h = Harness(tmp_path)
    h.next_pick = [str(EXAMPLES / "employees_master.xlsx")]
    r = h.act("inspect", "selectFiles", {"slot": 0})
    h.finish(qtbot, r["value"]["job"]["id"])
    r = h.act("inspect", "runTool", {"slot": 0})
    h.finish(qtbot, r["value"]["job"]["id"])
    assert h.act("inspect", "prepareExport", {"slot": 0})["ok"]
    return h, "inspect"


def test_export_action_and_stale_views_are_dropped(tmp_path: Path, qtbot: Any) -> None:
    h, tool = _desk_with_result(tmp_path, qtbot)
    model = h.read(tool)
    assert "export" in model and any(
        a["operation"] == "exportFile" and not a.get("disabled") for a in model["actions"]
    )
    r = h.act(tool, "runTool", {"slot": 0})  # a new result: the old preview is not shown as current
    h.finish(qtbot, r["value"]["job"]["id"])
    model = h.read(tool)
    assert "export" not in model and not any(a["operation"] == "exportFile" for a in model["actions"])
    assert h.act(tool, "prepareExport", {"slot": 0})["ok"]
    h.save_to = str(tmp_path / "out.csv")
    r = h.act(tool, "exportFile", {"export.format": "csv", "export.language": "en", "slot": 0})
    h.finish(qtbot, r["value"]["job"]["id"])
    assert h.read(tool)["export"]["receipt"]
    cols = h.read(tool)["inputs"][0]["fields"]
    if cols:  # a mapping change drops the export view and its receipt
        assert h.act(tool, "mapColumns", {cols[0]["id"]: cols[0]["value"], "slot": 0})["ok"]
        assert "export" not in h.read(tool)


def test_a_late_cancel_after_writing_reports_the_file(tmp_path: Path, qtbot: Any, monkeypatch: Any) -> None:
    import hrflow.reports.exporter as exporter

    h, tool = _desk_with_result(tmp_path, qtbot)
    target = tmp_path / "late.csv"
    h.save_to = str(target)

    def write_then_wait(res: Any, path: str, *_a: Any, **_k: Any) -> Path:
        Path(path).write_text("written", encoding="utf-8")  # the file is in place
        progress = _a[-1] if _a else _k.get("progress")
        end = time.monotonic() + 10
        while not progress._cancel.is_set() and time.monotonic() < end:  # the cancel arrives after writing
            time.sleep(0.01)
        return Path(path)

    monkeypatch.setattr(exporter, "export_result", write_then_wait)
    r = h.act(tool, "exportFile", {"export.format": "csv", "export.language": "en", "slot": 0})
    assert r["ok"], r
    job_id = r["value"]["job"]["id"]
    qtbot.waitUntil(lambda: target.exists(), timeout=10000)
    cancel = h.call("act", {"version": 1, "route": "tools", "tool": tool, "revision": "x", "id": "cancel",
                            "operation": "cancelJob", "fields": {}})  # fmt: skip
    assert cancel["ok"], cancel
    end = h.finish(qtbot, job_id)
    assert end["state"] == "completed" and end.get("lateCancel") is True  # never "not written"
    assert target.read_text(encoding="utf-8") == "written"
    assert h.read(tool)["export"]["receipt"]


def test_an_early_cancel_leaves_an_existing_file_untouched(
    tmp_path: Path, qtbot: Any, monkeypatch: Any
) -> None:
    import hrflow.reports.exporter as exporter
    from hrflow.core.progress import Cancelled

    h, tool = _desk_with_result(tmp_path, qtbot)
    target = tmp_path / "existing.csv"
    target.write_text("the user's own file", encoding="utf-8")
    h.save_to = str(target)
    started: list[bool] = []

    def wait_for_cancel(res: Any, path: str, *_a: Any, **_k: Any) -> Path:
        progress = _a[-1] if _a else _k.get("progress")
        started.append(True)
        end = time.monotonic() + 10
        while not progress._cancel.is_set() and time.monotonic() < end:
            time.sleep(0.01)
        raise Cancelled()  # stopped at a progress point, before anything replaced the file

    monkeypatch.setattr(exporter, "export_result", wait_for_cancel)
    r = h.act(tool, "exportFile", {"export.format": "csv", "export.language": "en", "slot": 0})
    qtbot.waitUntil(lambda: bool(started), timeout=10000)
    h.call("act", {"version": 1, "route": "tools", "tool": tool, "revision": "x", "id": "cancel",
                   "operation": "cancelJob", "fields": {}})  # fmt: skip
    end = h.finish(qtbot, r["value"]["job"]["id"])
    assert end["state"] == "cancelled" and not end.get("lateCancel")
    assert target.read_text(encoding="utf-8") == "the user's own file"
    assert "receipt" not in h.read(tool)["export"]


# ---------------------------------------------------------------------------------------------- B: selection
def test_stored_operations_are_selected_by_id(tmp_path: Path, qtbot: Any, monkeypatch: Any) -> None:
    from tests.operations.test_payroll_operation import _ready_operation

    _workspace(monkeypatch, tmp_path)
    _svc, first, _ds = _recon(tmp_path)
    _ready_operation(tmp_path)
    f = Flow(tmp_path)
    made = f.act("compare", "configureSource", {"compare.period": "2026-11"}, "create")
    assert made["ok"], made
    _wait_idle(f, qtbot, "compare")
    assert f.read("compare")["data"]["operation"]["id"] == made["value"]["operation"]["id"]
    chosen = f.read("compare", operation=first.id)
    assert chosen["data"]["operation"]["id"] == first.id
    assert {o["id"] for o in chosen["data"]["operations"]} >= {first.id, made["value"]["operation"]["id"]}
    _wait_idle(f, qtbot, "compare")
    assert f.read("compare")["data"]["operation"]["id"] == first.id  # the choice stays
    closing = f.read("closing")
    assert closing["data"]["operations"] and closing["data"]["operation"]["kind"] == "payroll"
    for route, bad in (
        ("compare", closing["data"]["operation"]["id"]),
        ("closing", first.id),
        ("compare", "op-none"),
    ):
        r = f.call("read", {"version": 1, "route": route, "operation": bad})
        assert r["error"]["code"] == "invalid_field", (route, bad)
    review = f.read("review", operation=first.id)
    assert review["data"]["operation"]["id"] == first.id
    assert {o["id"] for o in review["data"]["operations"]} >= {first.id, closing["data"]["operation"]["id"]}


# ---------------------------------------------------------------------------------------------- A: sources
def test_comparison_sheet_encoding_and_editable_columns(tmp_path: Path, qtbot: Any, monkeypatch: Any) -> None:
    _workspace(monkeypatch, tmp_path)
    f = Flow(tmp_path)
    assert f.act("compare", "configureSource", {"compare.period": "2026-10"}, "create")["ok"]
    # a workbook with two data sheets: the sheet is asked for before importing
    book = write_xlsx(tmp_path / "two_sheets.xlsx", {"Notes": (["Remark"], [["internal"]]),
                                                     "Employees": (R.MASTER_HEAD, R.MASTER)})  # fmt: skip
    f.picks[:] = [str(book)]
    asked = f.act("compare", "selectFiles", aid="file:s1")
    assert asked["ok"] and asked["value"]["needs"] == "sheet" and "job" not in asked["value"]
    view = f.read("compare")
    field = next(x for s in view["sections"] for x in s.get("fields", []) if x["id"] == "intake.s1.sheet")
    assert [o["id"] for o in field["options"]] == ["Notes", "Employees"]
    wrong = f.act("compare", "configureSource", {"intake.s1.sheet": "Elsewhere"}, "sheet:s1")
    assert wrong["error"]["field"] == "intake.s1.sheet"
    f.job(qtbot, f.act("compare", "configureSource", {"intake.s1.sheet": "Employees"}, "sheet:s1"))
    op_id = f.read("compare")["data"]["operation"]["id"]
    assert f.store.active_file(op_id, "s1").sheet == "Employees"
    # a CSV in Windows-1256: the encoding is asked for, then the file is read with the choice
    text = "رقم الموظف;الاسم;القسم\n000101;Lina Haddad;Finance\n000102;Omar Saleh;Sales\n"
    csv = tmp_path / "arabic.csv"
    csv.write_bytes(text.encode("cp1256"))
    f.picks[:] = [str(csv)]
    first = f.job(qtbot, f.act("compare", "selectFiles", aid="file:s2"))
    assert first["state"] == "failed"
    assert (
        str(tmp_path) not in first["error"]["message"] and "arabic.csv" in first["error"]["message"]
    )  # no path
    view = f.read("compare")
    enc = next(x for s in view["sections"] for x in s.get("fields", []) if x["id"] == "intake.s2.encoding")
    assert enc["value"] == "cp1256" and any(o["id"] == "cp1256" for o in enc["options"])
    f.job(qtbot, f.act("compare", "configureSource", {"intake.s2.encoding": "cp1256"}, "encoding:s2"))
    assert f.store.active_file(op_id, "s2").encoding == "cp1256"
    # the description and columns are editable; a change withdraws the confirmation
    svc = f.api.flow.recon
    ds = f.api.flow.datasets[op_id]["s1"]
    svc.confirm(svc.store.operation(op_id), "s1", ds, True, "Tester")
    assert svc.store.confirmed_fp(op_id, "s1")
    view = f.read("compare")
    ids = {x["id"] for s in view["sections"] for x in s.get("fields", [])}
    assert {
        "src.s1.name",
        "src.s1.system",
        "src.s1.id.employee_id",
        "src.s1.field.department",
        "src.s1.amount.basic",
    } <= ids
    bad = f.act("compare", "mapColumns", {"src.s1.field.department": "No Such Column"}, "mapping:s1")
    assert bad["error"]["field"] == "src.s1.field.department"
    ok = f.act("compare", "mapColumns", {"src.s1.name": "HR master", "src.s1.field.department": "",
                                         "src.s1.as_of": "2026-10-31"}, "mapping:s1")  # fmt: skip
    assert ok["ok"], ok
    spec = svc.spec(op_id, "s1")
    assert spec.name == "HR master" and "department" not in spec.fields and spec.as_of == "2026-10-31"
    assert svc.store.confirmed_fp(op_id, "s1") is None  # checked again before matching


# ---------------------------------------------------------------------------------------------- B + C: closing
def test_closing_created_filled_checked_and_its_cases_reviewed(
    tmp_path: Path, qtbot: Any, monkeypatch: Any
) -> None:
    from tests.operations.helpers import write_files

    _workspace(monkeypatch, tmp_path)
    files = write_files(tmp_path / "inputs")
    before = {r: fingerprint(str(p)) for r, p in files.items()}
    f = Flow(tmp_path)
    empty = f.read("closing")
    assert [a["id"] for a in empty["actions"]] == ["create"]
    made = f.act("closing", "configureSource", {"closing.kind": "payroll", "closing.period": "2026-10",
                                                 "closing.name": "October payroll"}, "create")  # fmt: skip
    assert made["ok"], made
    op_id = made["value"]["operation"]["id"]
    for role, path in files.items():
        f.picks[:] = [str(path)]
        assert f.job(qtbot, f.act("closing", "selectFiles", aid=f"file:{role}"))["state"] == "completed"
    _wait_idle(f, qtbot, "closing")
    view = f.read("closing")
    ids = {x["id"] for s in view["sections"] for x in s.get("fields", [])}
    assert any(i.startswith("role.current.") for i in ids) and "opt.change_threshold_pct" in ids
    if any(a["id"] == "confirm:current" for a in view["actions"]):
        assert f.act("closing", "mapColumns", aid="confirm:current")["ok"]
    view = f.read("closing")
    run = next(a for a in view["actions"] if a["id"] == "process")
    assert run["disabled"] is False
    assert (
        f.job(qtbot, f.act("closing", "runTool", {"opt.change_threshold_pct": "10"}, "process"))["state"]
        == "completed"
    )
    op = f.store.operation(op_id)
    direct = OperationService(f.store).compute_all(op, f.api.flow.datasets[op_id])
    assert f.store.last_run(op_id, "payroll").findings == sum(len(r.findings) for r in direct.values())
    cases = OperationService(f.store).cases_for(op)
    assert cases
    # closing cases open in the review (no longer refused) with the native decisions
    value_case = next(c for c in cases if c.code == "PAYROLL_INVALID_AMOUNT")
    review = f.read("review", filters={"case": value_case.id})
    answers = {a["id"]: a for a in review["data"]["case"]["answers"]}
    assert (
        answers["propose_correction"]["valueKind"] == "value"
        and answers["propose_correction"]["requiresReason"]
    )
    no = f.act(
        "review", "saveDecision", {"decision.answer": "propose_correction", "decision.value": "1750.00"}
    )
    assert no["error"]["field"] == "decision.reason"
    done = f.act("review", "saveDecision", {"decision.answer": "propose_correction", "decision.value": "1750.00",
                                            "decision.reason": "letter O typed for zero"})  # fmt: skip
    assert done["ok"], done
    assert f.store.case(value_case.id).state == CaseState.PROPOSED
    again = f.read("review")
    assert again["review"]["id"] == value_case.id and again["review"]["committed"] is True
    assert any(a["id"] == "accept_for_output" for a in again["data"]["case"]["answers"])
    assert f.act("review", "saveDecision", {"decision.answer": "accept_for_output"})["ok"]
    assert f.store.case(value_case.id).state == CaseState.ACCEPTED
    dup = next(c for c in cases if c.code == "PAYROLL_DUPLICATE")
    review = f.read("review", filters={"case": dup.id})
    assert "{first_row}" not in json.dumps(
        review, ensure_ascii=False
    )  # the first record is named, as numbered
    assert (
        next(a for a in review["data"]["case"]["answers"] if a["id"] == "propose_correction").get("choice")
        == "row"
    )
    row_field = next(x for s in review["sections"] for x in s.get("fields", []) if x["id"] == "decision.row")
    assert len(row_field["options"]) == len(dup.rows) + 1
    assert f.act("review", "saveDecision", {"decision.answer": "propose_correction", "decision.row": "999",
                                            "decision.reason": "x"})["error"]["field"] == "decision.row"  # fmt: skip
    assert {r: fingerprint(str(p)) for r, p in files.items()} == before  # input files never modified


# ---------------------------------------------------------------------------------------------- F: dashboard
def test_dashboard_priorities_activity_and_operator(tmp_path: Path) -> None:
    from hrflow.operations import cases as C
    from hrflow.operations.model import Action
    from hrflow.utils.settings import Settings, save_settings

    svc, op, _ds = _recon(tmp_path)
    f = Flow(tmp_path)
    data = f.read("dashboard", operation=op.id)["data"]
    assert data["operator"] == {"label": None}  # no label set: none invented
    diffs = [p["difference"]["raw"] for p in data["priorities"] if p["difference"]["raw"] is not None]
    assert diffs == sorted(
        diffs, key=lambda d: -float(d)
    )  # largest differences first, as the native dashboard
    assert data["prioritiesTotal"] >= len(data["priorities"])
    kinds = [a["kind"] for a in data["activity"]]
    assert "file" in kinds and "run" in kinds
    case = next(c for c in svc.cases_for(op) if c.outstanding)
    save_settings(Settings(reviewer_label="Payroll desk").validate(), tmp_path / "settings.json")
    C.decide(svc.store, case.id, Action.REVIEW, case.version, "", "Payroll desk")
    data = f.read("dashboard", operation=op.id)["data"]
    assert data["operator"] == {"label": "Payroll desk"}
    decision = next(a for a in data["activity"] if a["kind"] == "decision")
    assert decision["caseId"] == case.id and decision["by"] == "Payroll desk"
    times = [a["at"] for a in data["activity"]]
    assert times == sorted(times, reverse=True)


# ---------------------------------------------------------------------------------------------- host rules
def test_engine_settings_ignore_inherited_weakening_variables(monkeypatch: Any) -> None:
    import os

    from hrflow.webhost import host

    monkeypatch.setattr(host, "register_scheme", lambda: None)
    monkeypatch.setenv("QTWEBENGINE_DISABLE_SANDBOX", "1")
    monkeypatch.setenv("QTWEBENGINE_REMOTE_DEBUGGING", "9222")
    monkeypatch.setenv("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --remote-debugging-port=9222")
    host.configure_engine()
    assert (
        "QTWEBENGINE_DISABLE_SANDBOX" not in os.environ and "QTWEBENGINE_REMOTE_DEBUGGING" not in os.environ
    )
    assert os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] == "--js-flags=--expose-gc"
    host.configure_engine(("--disable-gpu",))  # a test process may ask for a diagnostic flag explicitly
    assert os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] == "--js-flags=--expose-gc --disable-gpu"


def test_only_manifest_files_with_their_bytes_are_served(tmp_path: Path) -> None:
    import hashlib

    from hrflow.webhost import host

    root = tmp_path / "pkg"
    front = root / "frontend"
    front.mkdir(parents=True)
    (front / "index.html").write_text("<p>ok</p>", encoding="utf-8")
    (front / "app.js").write_text("1", encoding="utf-8")
    (front / "extra.js").write_text("2", encoding="utf-8")
    lines = [
        f"{hashlib.sha256((front / n).read_bytes()).hexdigest()}  frontend/{n}"
        for n in ("index.html", "app.js")
    ]
    (root / "frontend.sha256").write_text("\n".join(lines), encoding="utf-8")
    manifest = host.load_manifest(front)
    assert manifest is not None and set(manifest) == {"index.html", "app.js"}
    assert host.served_bytes(front, manifest, "/index.html") == b"<p>ok</p>"
    assert host.served_bytes(front, manifest, "/extra.js") is None  # not listed
    (front / "app.js").write_text("changed", encoding="utf-8")
    assert host.served_bytes(front, manifest, "/app.js") is None  # not the delivered bytes
    assert host.served_bytes(front, manifest, "/../frontend.sha256") is None
    assert (
        host.served_bytes(front, None, "/extra.js") == b"2"
    )  # without a manifest (QA copies): the type rule


@pytest.mark.parametrize("route", ["inbox", "review", "compare", "closing", "dashboard"])
def test_operational_answers_are_json_and_carry_no_path(tmp_path: Path, route: str) -> None:
    _recon(tmp_path)
    f = Flow(tmp_path)
    text = json.dumps(f.read(route), ensure_ascii=False)
    assert str(tmp_path) not in text and str(tmp_path).replace("\\", "\\\\") not in text


def test_engine_messages_reach_the_page_without_paths() -> None:
    from hrflow.core.errors import EncodingConfirmationRequired, FileImportError
    from hrflow.webhost.contract import engine_text

    text = engine_text(
        EncodingConfirmationRequired(r"C:\Users\someone\Payroll\march.csv", {"cp1256": "x"}, None)
    )
    assert "march.csv" in text and "Users" not in text and "\\" not in text
    gone = engine_text(FileImportError("err.file_not_found", file="/home/someone/march.xlsx"))
    assert gone.startswith("march.xlsx") and "/home/" not in gone
    assert engine_text(ValueError("C:/secret/x")) == engine_text(RuntimeError())  # not an engine message


def test_comparison_actions_accept_every_field_the_page_sends(
    tmp_path: Path, qtbot: Any, monkeypatch: Any
) -> None:
    """Astra's page sends all the fields on screen with every action: a confirm must still confirm."""
    _workspace(monkeypatch, tmp_path)
    f = Flow(tmp_path)
    assert f.act("compare", "configureSource", {"compare.period": "2026-10"}, "create")["ok"]
    for i, path in enumerate(R.write_files(tmp_path / "inputs").values(), start=1):
        f.picks[:] = [str(path)]
        f.job(qtbot, f.act("compare", "selectFiles", aid=f"file:s{i}"))
    _wait_idle(f, qtbot, "compare")

    def on_screen() -> dict[str, Any]:
        view = f.read("compare")
        return {x["id"]: x["value"] for s in view["sections"] for x in s.get("fields", [])}

    for role in ("s1", "s2", "s3"):
        r = f.act("compare", "mapColumns", on_screen(), f"confirm:{role}")
        assert r["ok"], r
    op_id = f.read("compare")["data"]["operation"]["id"]
    assert all(f.store.confirmed_fp(op_id, r) for r in ("s1", "s2", "s3"))
    saved = f.act("compare", "mapColumns", {**on_screen(), "src.s1.as_of": "2026-10-31"}, "mapping:s1")
    assert saved["ok"], saved
    assert f.store.confirmed_fp(op_id, "s1") is None  # a saved change is checked again


def test_an_action_may_carry_every_field_on_screen_but_not_without_bound(tmp_path: Path) -> None:
    from hrflow.webhost.contract import MAX_FIELDS

    f = Flow(tmp_path)

    def save(fields: dict[str, Any]) -> dict[str, Any]:
        return f.call("act", {"version": 1, "route": "settings", "revision": "settings:0", "id": "save",
                              "operation": "savePreferences", "fields": fields})  # fmt: skip

    assert save({f"x{i}": "" for i in range(200)})["error"]["code"] == "invalid_field"  # the handler decides
    assert save({f"x{i}": "" for i in range(MAX_FIELDS + 1)})["error"]["code"] == "bad_request"
