from hrflow.app.history import History, InputRef, record_from_result
from hrflow.cleaning.cleaner import CleaningConfig, clean


def test_history_round_trip_without_cell_values(tmp_path, ds_factory):
    secret = "SENTINEL-Noura-445566"
    ds = ds_factory(["Employee ID", "Name"], [[secret, secret], [None, "x"]])
    res = clean(ds, CleaningConfig(id_column="Employee ID"))
    h = History(tmp_path / "history.json")
    rec = h.add(
        record_from_result(
            "clean",
            res,
            [InputRef("data", "C:/data/staff.xlsx", "Sheet1", None, None, "staff.xlsx [Sheet1]")],
            {"data": {"employee_id": "Employee ID"}},
            {"trim_whitespace": True},
        )
    )
    raw = (tmp_path / "history.json").read_text(encoding="utf-8")
    assert secret not in raw
    loaded = h.load()
    assert len(loaded) == 1 and loaded[0].id == rec.id
    assert loaded[0].counts["error"] == res.count(res.findings[0].severity.__class__("error"))
    assert loaded[0].unresolved == loaded[0].counts["error"] + loaded[0].counts["review"]
    assert loaded[0].missing_files() == ["staff.xlsx [Sheet1]"]
    # per-issue-type counts power the dashboard chart: codes and counts only, never values
    assert loaded[0].codes and all(isinstance(n, int) for n in loaded[0].codes.values())
    assert sum(loaded[0].codes.values()) <= len(res.findings)
    h.mark_exported(rec.id, "C:/out/report.xlsx")
    assert h.get(rec.id).exported == "C:/out/report.xlsx"
    h.clear()
    assert h.load() == []


def test_history_is_capped_and_newest_first(tmp_path, ds_factory):
    from hrflow.app import history as H

    ds = ds_factory(["ID"], [["1"]])
    res = clean(ds, CleaningConfig())
    h = History(tmp_path / "h.json")
    for i in range(H.MAX_RECORDS + 5):
        h.add(record_from_result("clean", res, [InputRef("data", f"C:/f{i}.csv")], {}, {}))
    recs = h.load()
    assert len(recs) == H.MAX_RECORDS and recs[0].inputs[0].path == f"C:/f{H.MAX_RECORDS + 4}.csv"


def test_corrupt_history_is_ignored(tmp_path):
    p = tmp_path / "h.json"
    p.write_text("{broken", encoding="utf-8")
    assert History(p).load() == []


def test_unknown_history_fields_are_ignored(tmp_path):
    import json

    path = tmp_path / "history.json"
    path.write_text(
        json.dumps([{"task": "clean", "inputs": [], "counts": {}, "future_field": 1}]), encoding="utf-8"
    )
    loaded = History(path).load()
    assert len(loaded) == 1 and loaded[0].task == "clean" and loaded[0].codes == {}
