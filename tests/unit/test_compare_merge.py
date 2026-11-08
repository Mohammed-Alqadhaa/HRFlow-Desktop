import datetime as dt

import pytest

from hrflow.comparison.compare import CompareConfig, compare_datasets
from hrflow.comparison.monthly import MonthlyConfig, compare_months
from hrflow.core.errors import ConfigError
from hrflow.merging.merge import MergeConfig, auto_align, merge_datasets

COLS = ["ID", "Branch", "Name", "Dept", "Salary"]


def old_new(ds_factory):
    old = ds_factory(
        COLS,
        [
            ["1", "R", "Ahmed", "HR", "1000"],
            ["2", "R", "Sara", "IT", "2000.00"],
            ["3", "R", "Omar", "IT", "3000"],
            ["4", "R", "Lina", "HR", "4000"],
        ],
        label="old.xlsx",
    )
    new = ds_factory(
        COLS,
        [
            ["1", "R", "Ahmed", "Finance", "1000"],
            ["2", "R", "Sara", "IT", "2000"],
            ["4", "R", "Lina ", "HR", "4500"],
            ["5", "R", "Huda", "HR", "5000"],
        ],
        label="new.xlsx",
    )
    return old, new


def test_added_removed_modified_unchanged(ds_factory):
    old, new = old_new(ds_factory)
    res = compare_datasets(old, new, CompareConfig(["ID"]))
    stats = dict(res.extra_stats)
    assert stats == {
        "stat.added": 1,
        "stat.removed": 1,
        "stat.modified": 2,
        "stat.unchanged": 1,
        "stat.changed_cells": 2,
    }
    cells = res.output("out.cell_changes")
    got = {
        (r["ID"], r["column"], r["old_value"], r["new_value"], r["old_row"], r["new_row"])
        for r in cells.iter_rows(named=True)
    }
    assert got == {("1", "Dept", "HR", "Finance", 2, 2), ("4", "Salary", "4000", "4500", 5, 4)}
    assert res.output("out.added_records")["ID"].to_list() == ["5"]
    assert res.output("out.removed_records")["ID"].to_list() == ["3"]


def test_strict_comparison_options(ds_factory):
    old, new = old_new(ds_factory)
    res = compare_datasets(old, new, CompareConfig(["ID"], trim=False, numeric_tolerant=False))
    cols = {(r["ID"], r["column"]) for r in res.output("out.cell_changes").iter_rows(named=True)}
    assert ("2", "Salary") in cols and ("4", "Name") in cols


def test_composite_keys(ds_factory):
    old = ds_factory(["ID", "Month", "Amount"], [["1", "Jan", "10"], ["1", "Feb", "20"]])
    new = ds_factory(["ID", "Month", "Amount"], [["1", "Jan", "10"], ["1", "Feb", "25"], ["1", "Mar", "5"]])
    res = compare_datasets(old, new, CompareConfig(["ID", "Month"]))
    cells = res.output("out.cell_changes")
    assert cells.row(0, named=True)["ID + Month"] == "1 | Feb"
    assert res.output("out.added_records").height == 1
    assert not [f for f in res.findings if f.code == "DUPLICATE_KEY"]


def test_duplicate_and_missing_keys_excluded(ds_factory):
    old = ds_factory(["ID", "V"], [["1", "a"], ["1", "b"], [None, "c"], ["2", "x"]])
    new = ds_factory(["ID", "V"], [["1", "z"], ["2", "y"]])
    res = compare_datasets(old, new, CompareConfig(["ID"]))
    dup = [f for f in res.findings if f.code == "DUPLICATE_KEY"]
    assert [f.row for f in dup] == [2, 3]
    assert [f.row for f in res.findings if f.code == "MISSING_KEY"] == [4]
    # QA-D02: a key duplicated in either file is excluded from matching in both files, so the
    # single "1" in the new file is not reported as added.
    assert res.output("out.added_records")["ID"].to_list() == []
    assert res.output("out.cell_changes")["ID"].to_list() == ["2"]


def test_name_only_key_warning(ds_factory):
    old, new = old_new(ds_factory)
    res = compare_datasets(old, new, CompareConfig(["Name"]))
    assert any(f.code == "KEY_IS_NAME" for f in res.findings)


def test_key_must_exist(ds_factory):
    old, new = old_new(ds_factory)
    with pytest.raises(ConfigError):
        compare_datasets(old, new, CompareConfig(["Nope"]))
    with pytest.raises(ConfigError):
        compare_datasets(old, new, CompareConfig([]))


def test_month_to_month(ds_factory):
    cols = ["ID", "Name", "Dept", "Title", "Salary", "Status", "End"]
    prev = ds_factory(
        cols,
        [
            ["1", "A", "HR", "Officer", "1000", "Active", None],
            ["2", "B", "IT", "Analyst", "2000", "Active", None],
            ["3", "C", "IT", "Analyst", "3000", "Terminated", "2026-09-30"],
            ["4", "D", "HR", "Officer", "4000", "Active", None],
        ],
        label="sep.xlsx",
    )
    cur = ds_factory(
        cols,
        [
            ["1", "A", "Finance", "Senior Officer", "1200", "Active", None],
            ["2", "B", "IT", "Analyst", "2000", "On leave", None],
            ["5", "E", "HR", "Officer", "1500", "Active", None],
        ],
        label="oct.xlsx",
    )
    res = compare_months(
        prev,
        cur,
        MonthlyConfig(
            "ID", "Name", "Dept", "Title", "Status", "End", ["Salary"], period_end=dt.date(2026, 10, 31)
        ),
    )
    report = res.output("out.monthly_changes")
    kinds = {(r["ID"], r["change_type"]) for r in report.iter_rows(named=True)}
    assert kinds == {
        ("5", "change.new_employee"),
        ("3", "change.left_confirmed"),
        ("4", "change.missing"),
        ("1", "change.department"),
        ("1", "change.job_title"),
        ("1", "change.salary"),
        ("2", "change.status"),
    }
    salary = report.filter(report["change_type"] == "change.salary").row(0, named=True)
    assert salary["difference"] == "200"
    missing = [f for f in res.findings if f.code == "MONTHLY_MISSING_EMPLOYEE"]
    assert missing[0].severity.value == "review" and "Not assumed terminated" in missing[0].message()


def test_merge_aligns_columns_and_keeps_every_row(ds_factory):
    a = ds_factory(
        ["Emp No", "Employee Name", "Dept"], [["1", "A", "HR"], ["2", "B", "IT"]], label="riyadh.xlsx"
    )
    b = ds_factory(
        ["رقم الموظف", "اسم الموظف", "الإدارة", "Phone"],
        [["3", "ج", "الموارد", "050"], ["1", "A2", "HR", None]],
        label="jeddah.xlsx",
    )
    align = auto_align([a, b])
    assert align[(1, "رقم الموظف")] == "Emp No"
    assert align[(1, "اسم الموظف")] == "Employee Name"
    assert align[(1, "الإدارة")] == "Dept"
    res = merge_datasets([a, b], MergeConfig(key_columns=["Emp No"]))
    out = res.output("out.merged_data")
    assert out.height == 4
    assert out.columns == ["Source file", "Source row", "Emp No", "Employee Name", "Dept", "Phone"]
    assert out["Source file"].to_list() == ["riyadh.xlsx [Sheet1]"] * 2 + ["jeddah.xlsx [Sheet1]"] * 2
    assert len([f for f in res.findings if f.code == "MERGE_DUPLICATE"]) == 2
    conflict = [f for f in res.findings if f.code == "MERGE_CONFLICT"]
    assert conflict and "Employee Name" in conflict[0].params["columns"]
    assert any(f.code == "MERGE_MISSING_COLUMN" and f.column == "Phone" for f in res.findings)


def test_merge_manual_exclusion_is_reported(ds_factory):
    a = ds_factory(["ID", "X"], [["1", "a"]])
    b = ds_factory(["ID", "X"], [["2", "b"]])
    res = merge_datasets(
        [a, b], MergeConfig(alignment={(0, "ID"): "ID", (0, "X"): None, (1, "ID"): "ID", (1, "X"): "X"})
    )
    assert res.output("out.merged_data").height == 2
    assert any(f.code == "MERGE_COLUMN_EXCLUDED" for f in res.findings)
    with pytest.raises(ConfigError):
        merge_datasets([a], MergeConfig())
