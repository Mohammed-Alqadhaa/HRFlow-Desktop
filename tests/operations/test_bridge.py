"""HRFlow Bridge (scenario D): destination layouts, formats, validation and reuse. Expected values by hand."""

from __future__ import annotations

from pathlib import Path

import pytest

from hrflow.operations.bridge import BridgeProfile, DestColumn, read_back, transform, write_output
from hrflow.operations.store import OperationStore
from tests.conftest import make_ds

SRC_HEAD = ["Employee ID", "Date", "Check In", "Check Out", "Status", "Basic Salary"]


def _attendance_profile(output: str = "xlsx") -> BridgeProfile:
    return BridgeProfile(
        name="Time system import",
        destination="Generic time-attendance import template (fictional)",
        columns=[
            DestColumn("EmpNo", source="Employee ID", required=True, pad=6),
            DestColumn("WorkDate", source="Date", type="date", fmt="DD/MM/YYYY", required=True),
            DestColumn("TimeIn", source="Check In", type="time", fmt="HH:MM", required=True),
            DestColumn("TimeOut", source="Check Out", type="time", fmt="HH:MM", required=True),
            DestColumn("Code", source="Status", value_map={"Present": "P", "Absent": "A"}, map_strict=True),
            DestColumn("Company", kind="constant", constant="HOG"),
        ],
        key_columns=["EmpNo", "WorkDate"],
        source_columns=["Employee ID", "Date", "Check In", "Check Out", "Status"],
        output=output,
    )


def _month(rows: list[list[str]]):
    return make_ds(SRC_HEAD, rows).df


OCTOBER = [
    ["0042", "2026-10-01", "08:02", "17:05", "Present", "5000.00"],
    ["0042", "2026-10-02", "07:58", "16:59", "Present", "5000.00"],
    ["1043", "2026-10-01", "8:15", "17:30", "Present", "6100.50"],
]


def test_transform_formats_and_preview(tmp_path: Path) -> None:
    res = transform(_month(OCTOBER), _attendance_profile())
    assert res.ok, res.issues
    assert res.export_frame().rows() == [
        ("000042", "01/10/2026", "08:02", "17:05", "P", "HOG"),
        ("000042", "02/10/2026", "07:58", "16:59", "P", "HOG"),
        ("001043", "01/10/2026", "08:15", "17:30", "P", "HOG"),
    ]
    assert res.source_rows == res.output_rows == 3


def test_missing_mandatory_value_blocks_export(tmp_path: Path) -> None:
    rows = [list(r) for r in OCTOBER]
    rows[1][3] = ""  # no check-out
    res = transform(_month(rows), _attendance_profile())
    assert not res.ok
    assert [(i.code, i.column, i.row) for i in res.blocks] == [("bridge.required_missing", "TimeOut", 3)]
    with pytest.raises(ValueError):
        write_output(tmp_path / "out.xlsx", res, _attendance_profile())
    assert not (tmp_path / "out.xlsx").exists()


def test_unmapped_value_and_duplicate_key_block(tmp_path: Path) -> None:
    rows = [list(r) for r in OCTOBER] + [["0042", "2026-10-01", "08:00", "17:00", "Late", "5000.00"]]
    res = transform(_month(rows), _attendance_profile())
    codes = sorted(i.code for i in res.blocks)
    assert "bridge.unmapped_value" in codes
    assert codes.count("bridge.duplicate_key") == 2  # both rows of the repeated EmpNo + WorkDate


@pytest.mark.parametrize("output", ["xlsx", "csv"])
def test_export_and_read_back_exactly(tmp_path: Path, output: str) -> None:
    prof = _attendance_profile(output)
    res = transform(_month(OCTOBER), prof)
    path = write_output(tmp_path / f"out.{output}", res, prof)
    header, body = read_back(path, prof)
    assert header == ["EmpNo", "WorkDate", "TimeIn", "TimeOut", "Code", "Company"]
    assert [tuple(r) for r in body] == res.export_frame().rows()  # leading zeros kept as text


def test_profile_reused_next_month_and_revalidated(tmp_path: Path) -> None:
    store = OperationStore(tmp_path / "ops.db")
    prof = _attendance_profile()
    v1 = store.save_profile(prof.id, prof.name, prof.to_dict(), "valid")
    assert v1 == 1
    row = store.profile_row(prof.id)
    assert row is not None
    loaded = BridgeProfile.from_dict(__import__("json").loads(row["definition_json"]), row["version"])
    november = [["0042", "2026-11-01", "08:00", "17:00", "Present", "5000.00"]]
    res = transform(_month(november), loaded)
    assert res.ok and res.export_frame().rows() == [("000042", "01/11/2026", "08:00", "17:00", "P", "HOG")]
    # a later file without the "Check Out" column is refused before anything is converted
    renamed = make_ds(
        ["Employee ID", "Date", "Check In", "Out Time", "Status"],
        [["0042", "2026-11-01", "08:00", "17:00", "Present"]],
    ).df
    res = transform(renamed, loaded)
    assert {i.code for i in res.blocks} >= {"bridge.schema_changed", "bridge.source_missing"}
    # editing the profile raises its version; saving it unchanged does not
    assert store.save_profile(prof.id, prof.name, prof.to_dict(), "valid") == 1
    loaded.columns[5].constant = "HOG-2"
    assert store.save_profile(prof.id, prof.name, loaded.to_dict(), "valid") == 2
    store.close()


def test_decimals_are_never_rounded(tmp_path: Path) -> None:
    prof = BridgeProfile(
        name="Pay",
        columns=[
            DestColumn("EmpNo", source="Employee ID"),
            DestColumn("Basic", source="Basic Salary", type="decimal", fmt="2"),
        ],
    )
    ok = transform(_month(OCTOBER), prof)
    assert ok.ok and ok.export_frame()["Basic"].to_list() == ["5000.00", "5000.00", "6100.50"]
    assert ok.money_check == [("Basic", "16100.50", "16100.50")]
    rows = [list(r) for r in OCTOBER]
    rows[2][5] = "6100.505"
    bad = transform(_month(rows), prof)
    assert [(i.code, i.row) for i in bad.blocks] == [("bridge.would_round", 4)]
    path_prof = BridgeProfile(name="Pay", columns=prof.columns, output="xlsx")
    path = write_output(tmp_path / "pay.xlsx", ok, path_prof)
    _h, body = read_back(path, path_prof)
    assert [r[1] for r in body] == ["5000.00", "5000.00", "6100.50"]


def test_concat_and_formula_like_text(tmp_path: Path) -> None:
    prof = BridgeProfile(
        name="x",
        columns=[DestColumn("Ref", kind="concat", parts=["Employee ID", "Date"], separator="-")],
    )
    assert transform(_month(OCTOBER), prof).export_frame()["Ref"].to_list()[0] == "0042-2026-10-01"
    rows = [list(r) for r in OCTOBER]
    rows[0][4] = "=HYPERLINK(1)"
    p2 = BridgeProfile(name="x", columns=[DestColumn("S", source="Status")])
    assert [i.code for i in transform(_month(rows), p2).blocks] == ["bridge.formula_value"]


def test_structural_errors_are_reported_before_converting() -> None:
    prof = BridgeProfile(
        name="x",
        columns=[
            DestColumn("A", source="Employee ID"),
            DestColumn("A", source="Date", type="date", fmt="bogus"),
        ],
        key_columns=["Missing"],
    )
    codes = {i.code for i in transform(_month(OCTOBER), prof).blocks}
    assert {"bridge.duplicate_name", "bridge.bad_format", "bridge.key_unknown"} <= codes
