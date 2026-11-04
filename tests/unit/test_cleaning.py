import pytest

from hrflow.cleaning.cleaner import CleaningConfig, clean, parse_mapping
from hrflow.core.errors import ConfigError
from hrflow.core.models import Severity

COLS = ["Employee ID", "Name", "Department", "Hire Date", "Salary", "Check In"]


def rows():
    return [
        ["001", "  Ahmed   Ali ", "HR", "2024-01-05", "5,000.50", "8:30"],
        ["002", "Sara", "hr ", "25/03/2022", "7000", "08:15 PM"],
        [None, None, None, None, None, None],
        ["002", "Sara", "Finance", "31/02/2022", "abc", "25:00"],
        [None, "Omar", "Finance", "١٤/٠٢/٢٠٢٤", "١٢٠٠", "9:00"],
        ["004", "Lina", "Finance", "2020-06-01", "4000", "08:00"],
        ["004", "Lina", "Finance", "2020-06-01", "4000", "08:00"],
    ]


def cfg(**kw):
    base = dict(
        date_columns=["Hire Date"],
        numeric_columns=["Salary"],
        time_columns=["Check In"],
        id_column="Employee ID",
        name_column="Name",
        department_column="Department",
    )
    base.update(kw)
    return CleaningConfig(**base)


def by_code(res, code):
    return [f for f in res.findings if f.code == code]


def test_safe_changes_applied(ds_factory):
    res = clean(ds_factory(COLS, rows()), cfg())
    out = res.output("out.cleaned_data")
    first = out.row(0, named=True)
    assert first["Name"] == "Ahmed Ali"
    assert first["Salary"] == "5000.50"
    assert first["Check In"] == "08:30"
    second = out.row(1, named=True)
    assert second["Hire Date"] == "2022-03-25"
    assert second["Check In"] == "20:15"
    omar = out.filter(out["Name"] == "Omar").row(0, named=True)
    assert omar["Hire Date"] == "2024-02-14"
    assert omar["Salary"] == "1200"
    assert all(c.kind in ("safe", "removed") for c in res.changes)


def test_empty_rows_removed_and_listed(ds_factory):
    res = clean(ds_factory(COLS, rows()), cfg())
    removed = [c for c in res.changes if c.kind == "removed"]
    assert [c.row for c in removed] == [4]
    assert res.stats["output_records"] == 6
    res2 = clean(ds_factory(COLS, rows()), cfg(remove_empty_rows=False))
    assert res2.stats["output_records"] == 7
    assert by_code(res2, "EMPTY_ROW")


def test_invalid_values_left_unchanged_and_reported(ds_factory):
    res = clean(ds_factory(COLS, rows()), cfg())
    out = res.output("out.cleaned_data")
    bad = out.filter(out["Source row"] == 5).row(0, named=True)
    assert bad["Hire Date"] == "31/02/2022"
    assert bad["Salary"] == "abc"
    assert bad["Check In"] == "25:00"
    assert {f.code for f in res.findings if f.severity == Severity.ERROR} >= {
        "INVALID_DATE",
        "INVALID_NUMBER",
        "INVALID_TIME",
        "MISSING_ID",
    }


def test_missing_id_never_filled(ds_factory):
    res = clean(ds_factory(COLS, rows()), cfg())
    out = res.output("out.cleaned_data")
    assert out.filter(out["Name"] == "Omar")["Employee ID"][0] is None
    assert by_code(res, "MISSING_ID")[0].row == 6


def test_duplicates_reported_not_deleted(ds_factory):
    res = clean(ds_factory(COLS, rows()), cfg())
    assert res.stats["output_records"] == 6
    dup_ids = {f.key for f in by_code(res, "DUPLICATE_ID")}
    assert dup_ids == {"002", "004"}
    assert len(by_code(res, "EXACT_DUPLICATE_ROW")) == 1
    assert by_code(res, "EXACT_DUPLICATE_ROW")[0].params["first_row"] == 7


def test_exact_duplicates_removed_only_when_opted_in(ds_factory):
    res = clean(ds_factory(COLS, rows()), cfg(remove_exact_duplicates=True))
    assert res.stats["output_records"] == 5
    assert any(c.rule == "CLEAN_DUPLICATE_ROW_REMOVED" and c.row == 8 for c in res.changes)


def test_conflicting_records(ds_factory):
    data = [
        ["1", "Ahmed", "HR", None, None, None],
        ["1", "Khalid", "HR", None, None, None],
        ["2", "Mona", "HR", None, None, None],
        ["3", "Mona", "IT", None, None, None],
    ]
    res = clean(ds_factory(COLS, data), cfg(date_columns=[], numeric_columns=[], time_columns=[]))
    assert len(by_code(res, "CONFLICTING_RECORD")) == 2
    same = by_code(res, "SAME_NAME_DIFFERENT_ID")
    assert len(same) == 1 and same[0].params["count"] == 2


def test_department_mapping_and_variants(ds_factory):
    data = [
        ["1", "A", "HR", None, None, None],
        ["2", "B", "hr ", None, None, None],
        ["3", "C", "HR Dept", None, None, None],
        ["4", "D", "HR", None, None, None],
    ]
    c = cfg(
        date_columns=[], numeric_columns=[], time_columns=[], department_map=parse_mapping("HR Dept = HR")
    )
    res = clean(ds_factory(COLS, data), c)
    out = res.output("out.cleaned_data")
    assert out["Department"].to_list() == ["HR", "hr", "HR", "HR"]
    variant = by_code(res, "DEPARTMENT_VARIANT")
    assert variant and variant[0].params["suggested"] == "HR" and variant[0].value == "hr"


def test_ambiguous_dates_not_changed(ds_factory):
    data = [["1", "A", "HR", "03/04/2024", None, None], ["2", "B", "HR", "05/06/2024", None, None]]
    res = clean(ds_factory(COLS, data), cfg(numeric_columns=[], time_columns=[]))
    assert res.output("out.cleaned_data")["Hire Date"].to_list() == ["03/04/2024", "05/06/2024"]
    assert len(by_code(res, "AMBIGUOUS_DATE")) == 2
    res2 = clean(ds_factory(COLS, data), cfg(numeric_columns=[], time_columns=[], date_format="dmy"))
    assert res2.output("out.cleaned_data")["Hire Date"].to_list() == ["2024-04-03", "2024-06-05"]


def test_sorting_keeps_source_rows(ds_factory):
    data = [
        ["10", "A", None, None, None, None],
        ["9", "B", None, None, None, None],
        ["100", "C", None, None, None, None],
    ]
    res = clean(
        ds_factory(COLS, data),
        cfg(date_columns=[], numeric_columns=[], time_columns=[], sort_by=["Employee ID"]),
    )
    out = res.output("out.cleaned_data")
    assert out["Employee ID"].to_list() == ["9", "10", "100"]
    assert out["Source row"].to_list() == [3, 2, 4]


def test_unknown_column_rejected(ds_factory):
    with pytest.raises(ConfigError):
        clean(ds_factory(COLS, rows()), cfg(date_columns=["Nope"]))


def test_mapping_syntax_error():
    with pytest.raises(ConfigError):
        parse_mapping("just text")
    assert parse_mapping("# comment\nHR Dept => Human Resources") == {"hr dept": "Human Resources"}
