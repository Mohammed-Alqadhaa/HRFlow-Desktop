"""Contract 1.4: the data the approved Selvedge compositions need, for every kind of job, from stored figures
only (the native dashboard's own rules). Real services, synthetic files."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from hrflow.i18n import set_language, tr
from tests.operations.test_payroll_operation import _ready_operation
from tests.webhost.test_workflows import Flow, _recon


def _dash(f: Flow, op_id: str) -> dict[str, Any]:
    return f.read("dashboard", operation=op_id)


def test_a_closing_has_its_flow_and_value_cells(tmp_path: Path) -> None:
    svc, op, _ds = _ready_operation(tmp_path)
    f = Flow(tmp_path)
    answer = _dash(f, op.id)
    data = answer["data"]
    flow = data["flow"]
    cases = svc.cases_for(op)
    open_n = sum(1 for c in cases if c.outstanding)
    assert flow["basis"] == "cases"  # a closing counts cases, never "cleared employees"
    assert flow["top"]["value"]["raw"] == len(cases) - open_n and flow["top"]["label"] == tr(
        "dash.decided_word"
    )
    assert flow["bottom"]["value"]["raw"] == open_n and flow["bottom"]["label"] == tr("dash.open_word")
    assert flow["stages"][2] == tr("dash.stage.checks") and len(flow["stages"]) == 4
    assert 1 <= len(flow["bands"]) <= 3 and all(5 <= b["threads"] <= 17 for b in flow["bands"])
    assert flow["legend"][-1] == {"label": tr("dash.legend.exceptions"), "tone": "key"}
    assert flow["endpointsNote"] == tr("dash.endpoints_cases")
    assert 0 < flow["openThreads"] <= open_n
    ready, pending, money = data["kpis"]
    assert ready["label"] == tr("dash.v.decided") and ready["of"]["raw"] == len(cases)
    assert pending["value"]["raw"] == open_n and money["label"] == tr("dash.v.changes")
    assert [m["label"] for m in answer["metrics"]] == [ready["label"], pending["label"], money["label"]]
    assert answer["metrics"][0]["detail"] == tr("dash.of_n", n=str(len(cases)))
    assert "cleared" not in answer  # the comparison-only loom input is not faked for a closing
    assert data["operation"]["periodLabel"] == "October 2026"


def test_a_comparison_keeps_its_employee_flow(tmp_path: Path) -> None:
    _svc, op, _ds = _recon(tmp_path)
    f = Flow(tmp_path)
    answer = _dash(f, op.id)
    flow, (ready, _pending, money) = answer["data"]["flow"], answer["data"]["kpis"]
    assert flow["basis"] == "employees" and flow["stages"][2] == tr("dash.stage.fields")
    assert flow["top"]["value"]["raw"] == answer["cleared"] and flow["top"]["label"] == tr(
        "dash.cleared_word"
    )
    assert ready["label"] == tr("dash.v.cleared") and ready["of"]["raw"] == answer["data"]["entities"]["raw"]
    assert money["label"] == tr("dash.v.variance")


def test_money_is_not_shown_for_an_attendance_closing(tmp_path: Path) -> None:
    from hrflow.webhost.api import HostApi

    api = HostApi(lambda _l, _m: [], lambda _s, _e: None, None, None, tmp_path / "settings.json")
    s = SimpleNamespace(counts_employees=False, resolved=2, cases_total=9, open_count=7, kind="attendance",
                        variance=0, cleared=None, entities=None)  # fmt: skip
    money = api._kpis(s)[2]
    assert money["value"]["raw"] is None and money["value"]["display"] == "—"


def test_priorities_name_the_field_in_the_users_language(tmp_path: Path) -> None:
    from hrflow.utils.settings import Settings, save_settings

    svc, op, _ds = _ready_operation(tmp_path)
    save_settings(Settings(language="ar").validate(), tmp_path / "settings.json")
    f = Flow(tmp_path)
    items = {p["caseId"]: p for p in _dash(f, op.id)["data"]["priorities"]}
    dup = next(c for c in svc.cases_for(op) if c.code == "PAYROLL_DUPLICATE")
    item = items[dup.id]
    assert item["field"] == dup.column  # the column as the file names it, kept
    set_language("ar")
    assert item["fieldLabel"] != dup.column and item["fieldLabel"] == tr("role.employee_id", "ar")
    amount = next(c for c in svc.cases_for(op) if c.code == "PAYROLL_INVALID_AMOUNT")
    assert items[amount.id]["fieldLabel"] == amount.column  # one of several compared amounts: its own name
    assert {"issue", "day", "critical"} <= set(item)
    set_language("en")


def test_compare_lists_rows_names_and_the_column_alignment(tmp_path: Path) -> None:
    _svc, op, _ds = _recon(tmp_path)
    f = Flow(tmp_path)
    data = f.read("compare", operation=op.id)["data"]
    loaded = [s for s in data["sources"] if s["file"]]
    assert loaded and all(s["name"] and int(s["rows"]["raw"]) > 0 for s in loaded)
    key = next(a for a in data["alignment"] if a["key"] == "ids.employee_id")
    assert key["matching"] is True and set(key["columns"]) == {s["role"] for s in loaded}
    assert all(isinstance(v, str | type(None)) for a in data["alignment"] for v in a["columns"].values())


def test_closing_reports_progress_and_the_cases_blocking_it(tmp_path: Path, qtbot: Any) -> None:
    svc, op, _ds = _ready_operation(tmp_path)
    f = Flow(tmp_path)
    f.read("closing")
    qtbot.waitUntil(lambda: f.api.flow._job("closing") is None, timeout=60000)
    data = f.read("closing")["data"]
    open_cases = [c for c in svc.cases_for(op) if c.outstanding]
    assert data["progress"]["total"] == 5 and 0 <= data["progress"]["complete"] <= 5
    blocking = data["blocking"]
    assert blocking["total"] == len(open_cases) and blocking["critical"] == sum(
        1 for c in open_cases if c.critical
    )
    assert (
        blocking["cases"]
        and blocking["cases"][0]["critical"] is True
        and "fieldLabel" in blocking["cases"][0]
    )


def test_every_answer_carries_the_inbox_count(tmp_path: Path) -> None:
    svc, op, _ds = _recon(tmp_path)
    f = Flow(tmp_path)
    open_n = sum(1 for c in svc.cases_for(op) if c.outstanding)
    for route in ("dashboard", "inbox", "settings", "tools", "closing"):
        assert f.read(route)["nav"] == {"inbox": open_n}, route


def test_inbox_counts_open_cases_by_kind_and_rows_name_their_group(tmp_path: Path) -> None:
    svc, op, _ds = _recon(tmp_path)
    f = Flow(tmp_path)
    data = f.read("inbox")["data"]
    open_n = sum(1 for c in svc.cases_for(op) if c.outstanding)
    assert sum(c["open"] for c in data["categories"]) == open_n and all(
        c["label"] for c in data["categories"]
    )
    rows = f.read("inbox")["results"]["rows"]
    assert rows and {r["group"] for r in rows} <= {c["key"] for c in data["categories"]} | {
        c.task for c in svc.cases_for(op)
    }


def test_review_offers_the_previous_case(tmp_path: Path) -> None:
    _recon(tmp_path)
    f = Flow(tmp_path)
    first = f.read("review")
    assert "previousCursor" not in first and first.get("nextCursor")
    second = f.read("review", cursor=first["nextCursor"])
    assert second["previousCursor"] == str(second["data"]["position"] - 1)
    back = f.read("review", cursor=second["previousCursor"])
    assert back["review"]["id"] == first["review"]["id"]
