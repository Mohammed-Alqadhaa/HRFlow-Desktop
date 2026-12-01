"""Astra's inbox, employee review, compare files and monthly closing through the JSON boundary.

Real operations built from invented records (tests/reconcile and tests/operations helpers); every write goes
through the same services as the native screens, and the tests compare with those services directly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from hrflow.i18n import tr
from hrflow.operations import cases as C
from hrflow.operations.closing import evaluate
from hrflow.operations.model import Action, CaseState
from hrflow.operations.service import fingerprint
from hrflow.operations.store import OperationStore
from hrflow.reconcile import answers as A
from hrflow.reconcile.service import ReconcileService
from hrflow.webhost import workflow as W
from hrflow.webhost.api import HostApi
from hrflow.webhost.channel import dispatch
from tests.operations.helpers import case_of
from tests.operations.test_payroll_operation import _decide, _ready_operation
from tests.reconcile import helpers as R

TERMINAL = ("completed", "failed", "cancelled")


class Flow:
    def __init__(self, tmp: Path) -> None:
        self.events: list[dict[str, Any]] = []
        self.picks: list[str] = []
        self.store = OperationStore(tmp / "state" / "ops.db")
        self.api = HostApi(lambda _l, _m: list(self.picks), lambda _s, _e: None, self.events.append, self.store,
                           tmp / "settings.json")  # fmt: skip

    def call(self, method: str, req: dict[str, Any]) -> dict[str, Any]:
        return json.loads(dispatch(self.api, method, json.dumps(req)))

    def read(self, route: str, **kw: Any) -> dict[str, Any]:
        r = self.call("read", {"version": 1, "route": route, **kw})
        assert r["ok"], r
        return r["value"]

    def act(self, route: str, operation: str, fields: dict[str, Any] | None = None, aid: str = "x",
            revision: str | None = None) -> dict[str, Any]:  # fmt: skip
        rev = revision or self.api.flow.revision(route)
        return self.call("act", {"version": 1, "route": route, "revision": rev, "id": aid, "operation": operation,
                                 "fields": {**(fields or {}), "slot": 0}})  # fmt: skip

    def finish(self, qtbot: Any, job_id: str) -> dict[str, Any]:
        def ended() -> dict[str, Any] | None:
            return next((e["job"] for e in self.events if e["type"] == "job" and e["job"]["id"] == job_id
                         and e["job"]["state"] in TERMINAL), None)  # fmt: skip

        qtbot.waitUntil(lambda: ended() is not None, timeout=60000)
        out = ended()
        assert out is not None
        return out

    def job(self, qtbot: Any, r: dict[str, Any]) -> dict[str, Any]:
        assert r["ok"], r
        return self.finish(qtbot, r["value"]["job"]["id"])


def _recon(tmp: Path) -> tuple[ReconcileService, Any, dict[str, Any]]:
    svc, op, ds = R.make_recon(tmp)
    R.run(svc, op, ds)
    return svc, svc.store.operation(op.id), ds


# ---------------------------------------------------------------------------------------------- inbox
def test_inbox_lists_the_stores_cases_with_filters_and_pages(tmp_path: Path, monkeypatch: Any) -> None:
    from hrflow.ui.inbox_page import OPEN_STATES

    _recon(tmp_path)
    f = Flow(tmp_path)
    view = f.read("inbox")
    rows, total = f.store.inbox(OPEN_STATES)
    assert total > 3 and [r["id"] for r in view["results"]["rows"]] == [r["id"] for r in rows]
    assert view["results"]["columns"][0]["id"] == "employee"
    first = view["results"]["rows"][0]
    assert {"label": "Case", "value": first["id"]} in first["facts"] or any(
        x["value"] == first["id"] for x in first["facts"]
    )
    assert [x["id"] for x in view["filters"]] == [
        "inbox.view",
        "inbox.operation",
        "inbox.search",
        "inbox.critical",
    ]
    # filters: critical only, then a search; they stay applied for paging and later reads
    crit = f.read("inbox", filters={"inbox.critical": "true"})
    ids = [r["id"] for r in crit["results"]["rows"]]
    assert ids and all(f.store.case(i).critical for i in ids)
    assert [r["id"] for r in f.read("inbox")["results"]["rows"]] == ids
    found = f.read("inbox", filters={"inbox.search": "000102"})["results"]["rows"]
    assert found and all(f.store.case(r["id"]).employee_key == "000102" for r in found)
    for bad in ({"inbox.view": "everything"}, {"inbox.critical": "maybe"}, {"inbox.operation": "op-nope"},
                {"inbox.sql": "1"}):  # fmt: skip
        r = f.call("read", {"version": 1, "route": "inbox", "filters": bad})
        assert r["error"]["code"] == "invalid_field", bad
    # pages
    monkeypatch.setattr(W, "PAGE", 3)
    f.read("inbox", filters={"inbox.view": "all"})
    seen, cursor = [], None
    while True:
        page = f.read("inbox", **({"cursor": cursor} if cursor else {}))
        seen += [r["id"] for r in page["results"]["rows"]]
        cursor = page.get("nextCursor")
        if not cursor:
            break
    assert seen == [r["id"] for r in f.store.inbox(None)[0]]
    # the inbox only reads
    assert f.act("inbox", "saveDecision")["error"]["code"] == "not_permitted"


# ---------------------------------------------------------------------------------------------- review
def test_review_records_decisions_through_the_reconciliation_service(tmp_path: Path) -> None:
    svc, op, _ds = _recon(tmp_path)
    f = Flow(tmp_path)
    view = f.read("review")
    queue = W.Workflows._queue(svc.cases_for(op))
    case = f.store.case(view["review"]["id"])
    assert case.id == queue[0].id
    specs = svc.specs(op)
    expected = [a["key"] for a in A.options(case, specs, lambda r: specs[r].name, lambda _r, _n: "")]
    assert [a["id"] for a in view["data"]["case"]["answers"]] == expected
    answer = next(x for x in view["sections"][-1]["fields"] if x["id"] == "decision.answer")
    assert (
        answer["value"] == "" and [o["id"] for o in answer["options"]][1:] == expected
    )  # nothing pre-chosen
    if case.code == "RECON_AMOUNT_MISMATCH":  # two sources: Astra's comparison and decision path
        vals = case.params["values"]
        assert [s["id"] for s in view["review"]["sources"]] == list(vals)
        assert all(
            view["evidence"][s["evidenceId"]]["title"] == s["label"] for s in view["review"]["sources"]
        )
    rev = view["revision"]
    no = f.act("review", "saveDecision", {}, revision=rev)
    assert no["error"]["field"] == "decision.answer"
    propose = next(a for a in view["data"]["case"]["answers"] if a["requiresReason"])
    no = f.act("review", "saveDecision", {"decision.answer": propose["id"]}, revision=rev)
    assert no["error"]["field"] == "decision.reason" and f.store.case(case.id).version == case.version
    ok = f.act("review", "saveDecision", {"decision.answer": propose["id"], "decision.reason": "HR letter 12"},
               revision=rev)  # fmt: skip
    assert ok["ok"], ok
    after = f.store.case(case.id)
    assert after.version == case.version + 1 and after.state != CaseState.OPEN
    assert f.store.decisions(case.id)[-1].reason == "HR letter 12"
    # the same case comes back committed (Astra's seal); the old revision is refused
    again = f.read("review")
    assert again["review"]["id"] == case.id and again["review"]["committed"] is True
    assert (
        f.act("review", "saveDecision", {"decision.answer": "ask"}, revision=rev)["error"]["code"]
        == "stale_revision"
    )
    # next case, then open a given case
    nxt = f.read("review", cursor=again["nextCursor"])
    assert nxt["review"]["id"] != case.id and f.store.case(nxt["review"]["id"]).outstanding
    other = queue[-1].id
    assert f.read("review", filters={"case": other})["review"]["id"] == other
    assert f.call("read", {"version": 1, "route": "review", "filters": {"case": "C-NOPE"}})["error"][
        "code"
    ] == ("invalid_field")


# ---------------------------------------------------------------------------------------------- compare
def test_compare_creates_loads_confirms_and_matches(tmp_path: Path, qtbot: Any, monkeypatch: Any) -> None:
    import hrflow.ui.ops_page as ops_page

    monkeypatch.setattr(ops_page, "default_workspace", lambda: str(tmp_path / "workspace"))
    files = R.write_files(tmp_path / "inputs")
    before = {r: fingerprint(str(p)) for r, p in files.items()}
    f = Flow(tmp_path)
    empty = f.read("compare")
    assert empty["data"]["operation"] is None and [a["id"] for a in empty["actions"]] == ["create"]
    assert (
        f.act("compare", "configureSource", {"compare.period": "Oct"}, "create")["error"]["code"]
        == "invalid_field"
    )
    made = f.act(
        "compare",
        "configureSource",
        {"compare.period": "2026-10", "compare.name": "Test comparison"},
        "create",
    )
    assert made["ok"], made
    op_id = made["value"]["operation"]["id"]
    assert [i["name"] for i in f.read("compare")["inputs"]][:3] == ["No file yet"] * 3
    for role, path in files.items():
        f.picks[:] = [str(path)]
        assert f.job(qtbot, f.act("compare", "selectFiles", aid=f"file:{role}"))["state"] == "completed"
    view = f.read("compare")
    assert [i["name"] for i in view["inputs"][:3]] == ["employees.xlsx", "payroll.xlsx", "insurance.xlsx"]
    match = next(a for a in view["actions"] if a["operation"] == "runComparison")
    assert match["disabled"] is True  # columns not confirmed yet
    failed = f.job(qtbot, f.act("compare", "runComparison", aid="match"))  # the service refuses it as well
    assert failed["state"] == "failed" and failed["error"]["code"] == "engine_error"
    for role in files:
        r = f.act("compare", "mapColumns", aid=f"confirm:{role}")
        assert r["ok"], r
    view = f.read("compare")
    assert next(a for a in view["actions"] if a["operation"] == "runComparison")["disabled"] is False
    assert f.job(qtbot, f.act("compare", "runComparison", aid="match"))["state"] == "completed"
    op = f.store.operation(op_id)
    datasets = f.api.flow.datasets[op_id]
    direct = ReconcileService(f.store).match(op, datasets)
    run = f.store.last_run(op_id, "reconcile")
    assert run is not None and run.findings == len(direct.findings)
    view = f.read("compare")
    rows = {r["id"]: r["count"] for r in view["results"]["rows"]}
    assert rows["stat:entities"] == f"{direct.stats['entities']:,}"
    assert {r: fingerprint(str(p)) for r, p in files.items()} == before  # input files never modified
    # the review now opens this comparison's cases
    review = f.read("review")
    assert f.store.case(review["review"]["id"]).operation_id == op_id


# ---------------------------------------------------------------------------------------------- closing
def test_closing_checks_exceptions_and_package(tmp_path: Path, qtbot: Any) -> None:
    svc, op, _ds = _ready_operation(tmp_path)
    src = Path(f.store.active_file(op.id, "current").path) if (f := Flow(tmp_path)) else None
    assert src is not None
    before = fingerprint(str(src))
    view = f.read("closing")  # opening the closing loads its files (a job), as the native page does
    assert view["results"] is None and view["stages"][0]["state"] == "current"
    if f.api.flow._job("closing") is not None:  # while the files load, the checks cannot start
        assert next(a for a in view["actions"] if a["id"] == "check")["disabled"] is True
    qtbot.waitUntil(lambda: f.api.flow._job("closing") is None, timeout=60000)
    view = f.read("closing")
    close = next(a for a in view["actions"] if a["operation"] == "closePeriod")
    assert close["disabled"] is True and close["confirm"]
    assert f.job(qtbot, f.act("closing", "checkClosing", aid="check"))["state"] == "completed"
    view = f.read("closing")
    report = evaluate(svc, op, f.api.flow.datasets[op.id])
    assert [r["id"] for r in view["results"]["rows"]] == [
        f"check:{c.id}" for c in sorted(report.checks, key=lambda c: c.status == "pass")
    ]
    assert view["data"]["ready"] is False and {s["state"] for s in view["stages"]} <= {
        "complete",
        "current",
        "pending",
    }
    assert f.act("closing", "closePeriod", aid="close")["error"]["code"] == "not_permitted"  # the gates hold
    # settle the critical cases through the service, as a reviewer would (scenario E of the payroll tests):
    # keep one of the duplicate records, correct the typo, confirm the approved change
    _decide(svc, case_of(svc, op, "PAYROLL_UNEXPECTED_CHANGE", "E002"), Action.CONFIRM, "approved by letter")
    dup = case_of(svc, op, "PAYROLL_DUPLICATE", "E003")
    _decide(svc, _decide(svc, dup, Action.PROPOSE, "exported twice", retain=4), Action.ACCEPT)
    bad = case_of(svc, op, "PAYROLL_INVALID_AMOUNT", "E004")
    _decide(svc, _decide(svc, bad, Action.PROPOSE, "letter O for zero", value="1750.00"), Action.ACCEPT)
    for c in svc.cases_for(op):
        if c.critical and not c.resolved and c.state != CaseState.PROPOSED:
            C.decide(svc.store, c.id, Action.CONFIRM, c.version, "checked against the signed sheet", "Tester")
    assert f.job(qtbot, f.act("closing", "checkClosing", aid="check"))["state"] == "completed"
    view = f.read("closing")
    assert view["data"]["ready"] is True, [
        (r["check"], r["result"], r["detail"]) for r in view["results"]["rows"] if r["result"] != "Passed"
    ]
    assert next(a for a in view["actions"] if a["operation"] == "closePeriod")["disabled"] is False
    started = f.act("closing", "closePeriod", aid="close")
    assert started["ok"] and started["value"]["job"]["cancellable"] is False, started  # one recorded step
    refused = f.act("closing", "cancelJob", aid="cancel")
    assert refused["ok"] is False and refused["error"]["code"] in ("not_cancellable", "unknown_job")
    assert f.job(qtbot, started)["state"] == "completed"
    view = f.read("closing")
    assert view["closed"] is True and view["stages"][-1]["state"] == "complete"
    assert all(st["state"] == "complete" for st in view["stages"])  # not "not checked yet" after the package
    assert view["status"] != tr("webhost.closing_not_checked", operation=op.name)
    pkgs = f.store.packages(op.id)
    assert pkgs and pkgs[0].status == "valid" and Path(pkgs[0].folder).is_dir()
    assert fingerprint(str(src)) == before  # the payroll file itself is never modified


def test_review_opens_closing_cases_and_routes_validate_requests(tmp_path: Path) -> None:
    svc, op, _ds = _ready_operation(tmp_path)
    f = Flow(tmp_path)
    payroll_case = svc.cases_for(op)[0].id
    assert f.read("review")["data"]["operation"] is None  # no comparison yet: nothing invented
    r = f.read("review", filters={"case": payroll_case})  # 1.3: closing cases open with their own decisions
    assert (
        r["review"]["id"] == payroll_case
        and r["data"]["operation"]["id"] == op.id
        and r["data"]["case"]["answers"]
    )
    assert f.read("review")["review"]["id"] == payroll_case  # the review stays on the case it opened
    assert f.call("read", {"version": 1, "route": "review", "filters": {"case": "x" * 200}})["error"][
        "code"
    ] == ("invalid_field")
    assert f.act("compare", "runComparison", aid="match")["error"]["code"] == "missing_input"
    assert f.act("closing", "nonsense")["error"]["code"] in ("unknown_operation", "not_permitted")


@pytest.mark.parametrize("lang", ["ar"])
def test_operational_screens_answer_in_arabic(tmp_path: Path, lang: str) -> None:
    from hrflow.utils.settings import Settings, save_settings

    _recon(tmp_path)
    save_settings(Settings(language=lang).validate(), tmp_path / "settings.json")
    f = Flow(tmp_path)
    inbox = f.read("inbox")
    review = f.read("review")
    assert inbox["results"]["columns"][0]["label"] == "الموظف" or any(
        "؀" <= ch <= "ۿ" for ch in inbox["results"]["columns"][0]["label"]
    )
    assert any("؀" <= ch <= "ۿ" for ch in review["sections"][-1]["title"])


def test_closing_records_a_reason_for_open_non_critical_cases(tmp_path: Path, qtbot: Any) -> None:
    from tests.conftest import write_xlsx
    from tests.operations import test_attendance_operation as T

    files = {
        "attendance": write_xlsx(T._in(tmp_path) / "punches.xlsx", {"Punches": (T.PUNCH_HEAD, T.PUNCHES)}),
        "leave": write_xlsx(T._in(tmp_path) / "leave.xlsx", {"Leave": (T.LEAVE_HEAD, T.LEAVE)}),
    }
    svc, op, _ds, _res = T._op(tmp_path, files)
    f = Flow(tmp_path)
    assert f.job(qtbot, f.act("closing", "checkClosing", aid="check"))["state"] == "completed"
    view = f.read("closing")
    assert any(a["id"] == "exceptions" for a in view["actions"])  # open non-critical cases need a reason
    field = next(
        x for s in view["sections"] for x in s.get("fields", []) if x["id"] == "closing.exception_reason"
    )
    assert field["required"] is True
    r = f.act("closing", "saveDecision", {"closing.exception_reason": ""}, "exceptions")
    assert r["error"]["code"] == "invalid_field"
    open_before = [
        c.id for c in svc.cases_for(op) if not c.critical and c.outstanding and not c.exception_reason
    ]
    r = f.act(
        "closing", "saveDecision", {"closing.exception_reason": "follow up with the branch"}, "exceptions"
    )
    assert r["ok"] and r["value"]["recorded"] == len(open_before), r
    assert all(f.store.case(i).exception_reason == "follow up with the branch" for i in open_before)
    assert f.job(qtbot, f.act("closing", "checkClosing", aid="check"))["state"] == "completed"
    view = f.read("closing")
    rows = {r["id"]: r for r in view["results"]["rows"]}
    assert rows["check:outstanding_recorded"]["result"] != "Blocking"
    assert not any(a["id"] == "exceptions" for a in view["actions"])


def test_no_answer_carries_a_path(tmp_path: Path, qtbot: Any) -> None:
    """The frontend never sees a path: not in any route's answer, not in a confirmation text."""
    _recon(tmp_path / "r")
    _ready_operation(tmp_path / "r")
    f = Flow(tmp_path / "r")
    f.job(qtbot, f.act("closing", "checkClosing", aid="check"))
    texts = [json.dumps(f.read(route), ensure_ascii=False) for route in
             ("dashboard", "inbox", "review", "compare", "closing", "settings")]  # fmt: skip
    qtbot.waitUntil(lambda: f.api.flow._job("compare") is None, timeout=60000)
    texts.append(json.dumps(f.read("compare"), ensure_ascii=False))
    for text in texts:
        assert str(tmp_path) not in text and str(tmp_path).replace("\\", "/") not in text
        assert str(tmp_path).replace("\\", "\\\\") not in text


def test_a_new_comparison_stops_the_automatic_loading(tmp_path: Path, qtbot: Any, monkeypatch: Any) -> None:
    import hrflow.ui.ops_page as ops_page

    monkeypatch.setattr(ops_page, "default_workspace", lambda: str(tmp_path / "workspace-2"))
    _recon(tmp_path)
    f = Flow(tmp_path)
    f.read("compare")  # opening the comparison starts loading its files
    assert f.api.flow._job("compare") is not None
    made = f.act("compare", "configureSource", {"compare.period": "2026-11"}, "create")
    assert made["ok"], made  # not refused by the previous comparison's loading
    files = R.write_files(tmp_path / "inputs-2")
    f.picks[:] = [str(files["s1"])]
    first = f.act("compare", "selectFiles", aid="file:s1")
    assert first["ok"], first
    again = f.act("compare", "selectFiles", aid="file:s2")
    assert again["error"]["code"] == "job_active" and "screen" in again["error"]["message"]
    f.finish(qtbot, first["value"]["job"]["id"])


def test_loading_files_does_not_make_the_page_stale(tmp_path: Path, qtbot: Any) -> None:
    """Opening a comparison loads its files; an action built on the page shown meanwhile is not refused."""
    _recon(tmp_path)
    f = Flow(tmp_path)
    shown = f.read("compare")
    qtbot.waitUntil(lambda: f.api.flow._job("compare") is None, timeout=60000)
    r = f.act("compare", "configureSource", {"compare.period": "Oct"}, "create", revision=shown["revision"])
    assert r["error"]["code"] == "invalid_field"  # judged on its content, not refused as stale
