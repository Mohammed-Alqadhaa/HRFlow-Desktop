"""Contract tests of the frontend host API, through the JSON boundary the QWebChannel uses.

Synthetic example files only. Each tool goes select -> configure -> run -> read -> evidence -> export, and
what crosses the boundary is compared with the engine run directly on the same inputs.
"""

from __future__ import annotations

import json
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from hrflow.webhost import contract as K
from hrflow.webhost.api import PROOF, HostApi
from hrflow.webhost.channel import dispatch
from tests.ui.desk_plan import DESKS

pytestmark = pytest.mark.timeout(240)


class Harness:
    def __init__(self, tmp_path: Path) -> None:
        self.events: list[dict[str, Any]] = []
        self.next_pick: list[str] = []
        self.save_to: str | None = None
        self.api = HostApi(self._pick, self._save, self.events.append, None, tmp_path / "settings.json")

    def _pick(self, _label: str, _multiple: bool) -> list[str]:
        return list(self.next_pick)

    def _save(self, _suggested: str, _ext: str) -> str | None:
        return self.save_to

    def call(self, method: str, req: dict[str, Any]) -> dict[str, Any]:
        return json.loads(dispatch(self.api, method, json.dumps(req)))

    def ok(self, method: str, req: dict[str, Any]) -> dict[str, Any]:
        r = self.call(method, req)
        assert r["ok"], r
        return r["value"]

    def read(self, tool: str | None = None, cursor: str | None = None) -> dict[str, Any]:
        return self.ok("read", {"version": 1, "route": "tools", "tool": tool, "cursor": cursor})

    def act(self, tool: str, op: str, fields: dict[str, Any], revision: str | None = None) -> dict[str, Any]:
        rev = revision if revision is not None else self.read(tool)["revision"]
        return self.call("act", {"version": 1, "route": "tools", "tool": tool, "revision": rev,
                                 "id": op, "operation": op, "fields": fields})  # fmt: skip

    def finish(self, qtbot: Any, job_id: str) -> dict[str, Any]:
        def state() -> str | None:
            mine = [e["job"] for e in self.events if e["type"] == "job" and e["job"]["id"] == job_id]
            return mine[-1]["state"] if mine else None

        qtbot.waitUntil(lambda: state() in ("completed", "failed", "cancelled"), timeout=120000)
        return [e["job"] for e in self.events if e["type"] == "job" and e["job"]["id"] == job_id][-1]


def _engine_result(tid: str, examples: Path) -> Any:
    """The same tool run directly on the engine (the reference for what crosses the boundary)."""
    from hrflow.app.tasks import TASKS, TaskInputs, payroll_review, run_task, suggest_mapping
    from hrflow.importers import load

    slots, options = DESKS[tid]
    spec = TASKS[tid]
    t = TaskInputs(options={**{o.id: o.default for o in spec.options}, **options})
    for s in spec.slots:
        if s.id in slots:
            t.datasets[s.id] = [load(examples / n) for n in slots[s.id]]
            t.mapping[s.id] = suggest_mapping(s, t.datasets[s.id][0])
    if tid == "payroll":
        t.extra["mapping_confirmed"] = payroll_review(t).fingerprint
    return run_task(tid, t)


def _same(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is None and b is None
    try:
        return Decimal(str(a).replace(",", "")) == Decimal(str(b).replace(",", ""))
    except ArithmeticError:
        return str(a) == str(b)


@pytest.mark.parametrize("tid", list(DESKS))
def test_tool_through_the_contract(tid: str, qtbot: Any, tmp_path: Path, examples: Path) -> None:
    h = Harness(tmp_path)
    listed = h.read()
    assert [t["id"] for t in listed["data"]["tools"]] == list(K.TOOLS)
    slots, options = DESKS[tid]
    # import: the host's own picker gives tokens, never paths
    for slot, names in slots.items():
        h.next_pick = [str(examples / n) for n in names]
        picked = h.act(tid, "selectFiles", {"slot": slot})
        assert picked["ok"] and all(f["token"].startswith("f-") for f in picked["value"]["files"])
        assert all("\\" not in f["name"] and "/" not in f["name"] for f in picked["value"]["files"])
        tokens = [f["token"] for f in picked["value"]["files"]]
        job = h.act(tid, "configureSource", {"slot": slot, "files": tokens})["value"]["job"]
        assert h.finish(qtbot, job["id"])["state"] == "completed"
    desk = h.read(tid)["data"]
    assert not desk["missing"]
    # configure: the suggested mapping is the engine's own suggestion
    for s in desk["slots"]:
        if s["id"] in slots:
            assert s["files"] and s["files"][0]["rows"] > 0
    fields: dict[str, Any] = {"options": options}
    if tid == "payroll":
        review = desk["mappingReview"]
        assert not review["blocked"] and (review["fingerprint"] or not review["needsConfirmation"])
        if review["needsConfirmation"]:  # unconfirmed: the engine refuses and the bridge reports it
            refused = h.act(tid, "runTool", {"options": options})
            assert h.finish(qtbot, refused["value"]["job"]["id"])["state"] == "failed"
            fields["confirmMapping"] = review["fingerprint"]  # the reviewer's tick, checked by the engine
    run = h.act(tid, "runTool", fields)
    assert run["ok"], run
    end = h.finish(qtbot, run["value"]["job"]["id"])
    assert end["state"] == "completed", end
    # inspect: what crosses the boundary is the engine's result
    ref = _engine_result(tid, examples)
    result = h.read(tid)["data"]["result"]
    s = result["summary"]
    assert s["inputRecords"]["raw"] == ref.stats.get("input_records")
    assert (s["errors"], s["review"]) == (len([f for f in ref.findings if f.severity.value == "error"]),
                                          len([f for f in ref.findings if f.severity.value == "review"]))  # fmt: skip
    assert result["findings"]["total"] == len(ref.findings)
    key = PROOF[tid]
    if key and ref.output(key) is not None:
        proof = result["proof"]
        df = ref.output(key)
        assert proof["total"] == df.height and len(proof["rows"]) == min(df.height, K.PAGE_SIZE)
        row0 = df.row(0, named=True)
        for col, cell in proof["rows"][0]["cells"].items():
            assert cell["kind"] == "invalid" or _same(cell["raw"], row0[col]), (tid, col, cell, row0[col])
        ev = h.act(tid, "getEvidence", {"output": key, "row": 0})["value"]["evidence"]
        assert ev["cells"] == proof["rows"][0]["cells"]
    else:
        f0 = result["findings"]["rows"][0]
        assert f0["code"] == ref.findings[0].code and f0["key"] == ref.findings[0].key
        ev = h.act(tid, "getEvidence", {"source": "finding", "index": 0})["value"]["evidence"]
        assert ev["finding"]["code"] == ref.findings[0].code
        if ref.findings[0].row is not None and ev["sourceRecord"] is not None:
            assert ev["sourceRecord"]["row"] == ref.findings[0].row  # provenance: the input row itself
    # export: the dialog's facts, then a real workbook holding the same record
    prep = h.act(tid, "prepareExport", {})["value"]["export"]
    assert prep["formats"] == ["xlsx", "pdf", "csv"] and len(prep["tables"]) == len(ref.outputs)
    h.save_to = str(tmp_path / f"{tid}.xlsx")
    job = h.act(tid, "exportFile", {"format": "xlsx", "language": "en"})["value"]["job"]
    assert h.finish(qtbot, job["id"])["state"] == "completed"
    assert Path(h.save_to).stat().st_size > 3000
    assert h.read(tid)["data"]["result"]["exported"] == f"{tid}.xlsx"


def test_requests_are_validated_before_anything_runs(qtbot: Any, tmp_path: Path, examples: Path) -> None:
    h = Harness(tmp_path)
    assert h.call("read", {"version": 2, "route": "tools"})["error"]["code"] == "unsupported_version"
    assert h.call("read", {"version": 1, "route": "admin"})["error"]["code"] == "unknown_route"
    assert (
        h.call("read", {"version": 1, "route": "tools", "tool": "shell"})["error"]["code"] == "unknown_tool"
    )
    bad = h.call("act", {"version": 1, "route": "tools", "tool": "inspect", "revision": "x", "operation": "eval",
                         "fields": {}})  # fmt: skip
    assert bad["error"]["code"] == "unknown_operation"
    assert json.loads(dispatch(h.api, "read", "{not json"))["error"]["code"] == "bad_request"
    assert json.loads(dispatch(h.api, "exec", "{}"))["error"]["code"] == "unknown_operation"
    assert h.act("inspect", "runTool", {}, revision="tools:inspect:9")["error"]["code"] == "stale_revision"
    assert h.act("inspect", "configureSource", {"slot": "data", "files": ["f-0000000000000000"]})["error"][
        "code"] == "unknown_file"  # fmt: skip
    assert h.act("inspect", "configureSource", {"slot": "data", "files": ["C:/Windows/win.ini"]})["error"][
        "code"] == "invalid_field"  # a path is never accepted, only the host's own tokens  # fmt: skip
    assert h.act("inspect", "runTool", {})["error"]["code"] == "missing_input"
    h.next_pick = [str(examples / "employees_master.xlsx")]
    tok = h.act("inspect", "selectFiles", {"slot": "data"})["value"]["files"][0]["token"]
    job = h.act("inspect", "configureSource", {"slot": "data", "files": [tok]})["value"]["job"]
    h.finish(qtbot, job["id"])
    assert h.act("inspect", "mapColumns", {"slot": "data", "mapping": {"employee_id": "Nope"}})["error"][
        "code"] == "invalid_field"  # fmt: skip
    assert h.act("inspect", "runTool", {"options": {"rm_rf": True}})["error"]["code"] == "invalid_field"
    assert h.call("act", {"version": 1, "route": "review", "revision": "r", "operation": "saveDecision",
                          "fields": {}})["error"]["code"] == "not_implemented"  # no operations store here  # fmt: skip


def test_one_job_per_desk_cancellation_and_shutdown(qtbot: Any, tmp_path: Path) -> None:
    h = Harness(tmp_path)
    desk = h.api.desks["inspect"]

    def slow(progress: Any) -> str:
        for i in range(400):
            progress.update(i / 400, "stage.reading")
            time.sleep(0.01)
        return "done"

    first = h.api._start(desk, "runTool", slow, lambda _r: None)["job"]
    with pytest.raises(K.ContractError) as dup:
        h.api._start(desk, "runTool", slow, lambda _r: None)
    assert dup.value.code == "job_active"  # never two runs of the same desk
    qtbot.waitUntil(
        lambda: any(e["job"].get("progress") for e in h.events if e["type"] == "job"), timeout=5000
    )
    progress = [
        e["job"]["progress"]["fraction"] for e in h.events if e["type"] == "job" and e["job"].get("progress")
    ]
    assert all(0 <= p <= 1 for p in progress)  # the engine's own fractions, nothing invented
    rev = h.read("inspect")["revision"]
    assert h.act("inspect", "cancelJob", {"job": first["id"]}, rev)["ok"]
    assert h.finish(qtbot, first["id"])["state"] == "cancelled"
    assert h.act("inspect", "cancelJob", {"job": first["id"]}, rev)["error"]["code"] == "not_cancellable"
    assert h.act("inspect", "cancelJob", {"job": "job-999"}, rev)["error"]["code"] == "unknown_job"
    # closing: running jobs are cancelled and late callbacks never touch the closed backend
    second = h.api._start(desk, "runTool", slow, lambda _r: pytest.fail("callback after shutdown"))["job"]
    h.api.shutdown()
    qtbot.wait(300)
    assert h.api.jobs[second["id"]].state in ("running", "queued")  # no state change after shutdown
    assert h.act("inspect", "runTool", {}, rev)["error"]["code"] == "not_permitted"


def test_preferences_round_trip_and_are_validated(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    req = {
        "version": 1,
        "route": "settings",
        "revision": "settings:0",
        "id": "p",
        "operation": "savePreferences",
    }
    prefs = h.ok("read", {"version": 1, "route": "settings"})["data"]["preferences"]
    assert prefs["locale"] in ("en", "ar") and prefs["theme"] == "selvedge"
    saved = h.ok(
        "act", {**req, "fields": {"locale": "ar", "theme": "copper", "motion": "reduced", "stars": "off"}}
    )
    assert saved["preferences"] | {} == saved["preferences"]
    again = h.ok("read", {"version": 1, "route": "settings"})["data"]["preferences"]
    assert (again["locale"], again["theme"], again["motion"], again["stars"]) == (
        "ar",
        "copper",
        "reduced",
        "off",
    )
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["finish"] == "copper"
    assert h.call("act", {**req, "fields": {"theme": "neon"}})["error"]["code"] == "invalid_field"
    assert h.call("act", {**req, "fields": {"default_output_dir": "C:/"}})["error"]["code"] == "invalid_field"
    # Astra's settings panel: the backend supplies the save action; app.js sends its fields flat, as text,
    # with the input index it adds to every action
    panel = h.ok("read", {"version": 1, "route": "settings"})
    assert [a["operation"] for a in panel["actions"]] == ["savePreferences"]
    flat = {"theme": "copper", "appearance": "light", "locale": "en", "largeText": "true", "motion": "off",
            "stars": "static", "slot": 0}  # fmt: skip
    after = h.ok("act", {**req, "fields": flat})["preferences"]
    assert (after["appearance"], after["largeText"], after["textScale"], after["motion"]) == (
        "light",
        True,
        115,
        "off",
    )
    assert (
        h.ok("act", {**req, "fields": {"largeText": "false", "slot": 0}})["preferences"]["textScale"] == 100
    )
    assert h.call("act", {**req, "fields": {"largeText": "maybe"}})["error"]["code"] == "invalid_field"


def test_values_are_exact_and_never_turn_unreadable_into_zero() -> None:
    assert K.value("8500.00", "money", "SAR") == {"kind": "money", "raw": "8500.00", "display": "8,500",
                                                  "unit": "SAR"}  # fmt: skip
    assert K.value("-2089.10", "money") == {"kind": "money", "raw": "-2089.10", "display": "−2,089.10"}
    assert K.value("10445.5", "money")["display"] == "10,445.50"  # the same text the facts and plate show
    assert K.value("0.125", "money")["display"] == "0.125"  # more decimals are kept, never rounded
    assert K.value("N/A", "money") == {"kind": "invalid", "raw": None, "display": "N/A"}
    assert K.value(None, "money") == {"kind": "money", "raw": None, "display": "—"}
    assert (
        K.value("6.25", "percent")["display"] == "6.25%" and K.value("-20.00", "percent")["display"] == "−20%"
    )
    assert K.value("31/02/2022", "date")["kind"] == "invalid"
    assert K.value("12", "int")["raw"] == 12 and K.value("1.5", "int")["kind"] == "invalid"


def _valid_diagram(k: str, v: dict[str, Any] | None) -> bool:
    """Astra's own validDiagram (screens.js), restated: the visual the frontend will actually draw."""
    unit = lambda x: isinstance(x, int | float) and 0 <= x <= 1  # noqa: E731
    if not v or not v.get("label") or not isinstance(v.get("values"), list):
        return False
    if k == "leave":
        return len(v.get("positions", [])) == 3 and all(unit(x) for x in v["positions"])
    if k == "payroll":
        return v.get("direction") in (-1, 0, 1)
    if k == "department":
        return isinstance(v.get("count"), int) and v["count"] >= 0
    if k in ("contracts", "documents"):
        ok = unit(v.get("position")) and all(unit(t["position"]) for t in v.get("ticks", []))
        return ok and (k != "documents" or unit(v.get("reference")))
    return isinstance(v.get("variant"), int) and 0 <= v["variant"] <= 2


@pytest.mark.parametrize("tid", list(DESKS))
def test_astra_desk_model_and_flat_actions(tid: str, qtbot: Any, tmp_path: Path, examples: Path) -> None:
    """The same work through the fields Astra's app.js sends (slot index, map.*, opt.*, export.*)."""
    from hrflow.app.tasks import TASKS

    h = Harness(tmp_path)
    slots, options = DESKS[tid]
    spec = TASKS[tid]
    for slot_id, names in slots.items():
        index = [s.id for s in spec.slots].index(slot_id)
        h.next_pick = [str(examples / n) for n in names]
        r = h.act(tid, "selectFiles", {"slot": index})  # choose = pick and load, as Astra's desk expects
        assert r["ok"], r
        assert h.finish(qtbot, r["value"]["job"]["id"])["state"] == "completed"
    model = h.read(tid)
    assert [i["name"] for i in model["inputs"]][: len(slots)] and all(
        model["inputs"][[s.id for s in spec.slots].index(sid)]["name"] for sid in slots)  # fmt: skip
    # what app.js sends: every rendered [data-field] value as text (a <select> falls back to its first
    # option), then the values a user would type for this check
    rendered = [f for sec in model["sections"] for f in sec.get("fields", [])] + model["inputs"][0]["fields"]
    fields = {}
    for f in rendered:
        ids = [o["id"] for o in f.get("options") or []]
        text = "" if f.get("value") is None else str(f["value"])
        fields[f["id"]] = text if not ids or text in ids else ids[0]
    fields.update({f"opt.{k}": str(v) for k, v in options.items()})
    if tid == "payroll" and model["data"].get("mappingReview", {}).get("needsConfirmation"):
        fields["confirmMapping"] = model["data"]["mappingReview"]["fingerprint"]
    r = h.act(tid, "runTool", {**fields, "slot": 0})
    assert r["ok"], r
    assert h.finish(qtbot, r["value"]["job"]["id"])["state"] == "completed"
    model = h.read(tid)
    res = model["results"]
    assert (
        res["rows"]
        and {"id"} <= set(res["rows"][0])
        and all(c["id"] in res["rows"][0] for c in res["columns"])
    )
    drawn = [row for row in res["rows"] if row.get("visual")]
    assert drawn, f"{tid}: no record carries a visual"
    for row in drawn:
        assert _valid_diagram(tid, row["visual"]), (tid, row["visual"])
        assert row["visual"]["evidenceId"] in model["evidence"]  # every drawn strand has its evidence
    ev = model["evidence"][drawn[0]["visual"]["evidenceId"]]
    assert ev["title"] and ev["value"] and all(isinstance(f, list) and len(f) == 2 for f in ev["facts"])
    # export through Astra's export view: the receipt appears only once the file exists
    assert h.act(tid, "prepareExport", {"slot": 0})["ok"]
    view = h.read(tid)["export"]
    assert view["fields"][0]["id"] == "export.format" and "receipt" not in view
    h.save_to = str(tmp_path / f"{tid}.csv")
    r = h.act(tid, "exportFile", {"export.format": "csv", "export.language": "en", "slot": 0})
    assert h.finish(qtbot, r["value"]["job"]["id"])["state"] == "completed" and Path(h.save_to).exists()
    assert h.read(tid)["export"]["receipt"] == tr_("webhost.saved", file=f"{tid}.csv")


def tr_(key: str, **kw: Any) -> str:
    from hrflow.i18n import tr

    return tr(key, **kw)


def test_working_days_are_shown_as_names_and_read_back() -> None:
    from hrflow.i18n import set_language
    from hrflow.webhost.api import days_text, parse_days

    set_language("en")
    assert days_text([6, 0, 1, 2, 3]) == "Sunday, Monday, Tuesday, Wednesday, Thursday"
    assert parse_days(days_text([6, 0, 1, 2, 3]), "opt.working_days") == [6, 0, 1, 2, 3]
    set_language("ar")
    try:
        assert parse_days(days_text([4, 5]), "opt.working_days") == [4, 5]
        assert parse_days("الأحد، الاثنين", "opt.working_days") == [6, 0]  # Arabic comma
    finally:
        set_language("en")
    assert parse_days("sun, Mon, 2", "opt.working_days") == [6, 0, 2]
    for bad in ("[6, 0]", "", "funday"):
        with pytest.raises(K.ContractError):
            parse_days(bad, "opt.working_days")


def test_host_serves_only_frontend_files(tmp_path: Path) -> None:
    """The private scheme resolves only files inside the frontend folder, of the allowed types."""
    from hrflow.webhost import host

    site = tmp_path / "site"
    site.mkdir()
    for name in ("index.html", "app.js", "selvedge.css", "notes.md"):
        (site / name).write_text("x", encoding="utf-8")
    (tmp_path / "secret.json").write_text("{}", encoding="utf-8")
    assert host.resolve(site, "/") == (site / "index.html").resolve()
    assert host.resolve(site, "/app.js") == (site / "app.js").resolve()
    assert host._MIME[".js"] == b"text/javascript"  # never the registry's guess
    for bad in ("/notes.md", "/../secret.json", r"/..\secret.json", "/missing.js", "/%2e%2e/secret.json"):
        assert host.resolve(site, bad) is None, bad


def test_the_page_cannot_delete_the_bridge(qtbot: Any, tmp_path: Path) -> None:
    """QWebChannel exposes QObject.deleteLater to the page; the bridge object ignores it."""
    from PySide6.QtCore import QCoreApplication, QEvent

    from hrflow.webhost.channel import make_channel_object

    h = Harness(tmp_path)
    obj = make_channel_object(h.api)
    obj.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()
    assert json.loads(obj.read(json.dumps({"version": 1, "route": "settings"})))["ok"]


def test_the_bridge_keeps_its_event_signal(qtbot: Any, tmp_path: Path) -> None:
    """Job and revision events reach the page through the bridge's ``event`` signal."""
    from hrflow.webhost.channel import make_channel_object

    h = Harness(tmp_path)
    obj = make_channel_object(h.api)
    got: list[str] = []
    obj.event.connect(got.append)
    h.api.emit({"type": "revision", "route": "tools", "tool": "inspect", "revision": "1"})
    assert got and json.loads(got[0])["type"] == "revision"
