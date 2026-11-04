import datetime as dt
import json

import pytest

from hrflow.core.errors import ConfigError
from hrflow.core.models import Severity
from hrflow.expiration.checks import (
    ContractConfig,
    DocumentConfig,
    check_contracts,
    check_documents,
    parse_periods,
    parse_type_periods,
)
from hrflow.profiles.store import Profile, ProfileStore
from hrflow.reports.department import DepartmentReportConfig, department_report

REF = dt.date(2026, 11, 4)


def test_contract_buckets(ds_factory):
    cols = ["ID", "Name", "Dept", "Start", "End"]
    rows = [
        ["1", "A", "HR", "2020-01-01", "2026-11-01"],  # expired 3 days ago
        ["2", "B", "HR", "2020-01-01", "2026-11-04"],  # expires today -> within 30
        ["3", "C", "IT", "2020-01-01", "2026-12-04"],  # 30 days -> within 30
        ["4", "D", "IT", "2020-01-01", "2026-12-05"],  # 31 -> within 60
        ["5", "E", "IT", "2020-01-01", "2027-02-02"],  # 90 -> within 90
        ["6", "F", "IT", "2020-01-01", "2027-02-03"],  # 91 -> ok
        ["7", "G", "IT", "2020-01-01", None],  # missing
        ["8", "H", "IT", "2020-01-01", "2026-02-30"],  # invalid
        ["9", "I", "IT", "2027-01-01", "2026-12-31"],
    ]  # end before start
    res = check_contracts(ds_factory(cols, rows), ContractConfig("End", "ID", "Name", "Dept", "Start", REF))
    rep = res.output("out.contract_expiry")
    status = dict(zip(rep["employee_id"].to_list(), rep["expiry_status"].to_list(), strict=True))
    days = dict(zip(rep["employee_id"].to_list(), rep["days_remaining"].to_list(), strict=True))
    assert status == {
        "1": "expiry.expired",
        "2": "expiry.within:30",
        "3": "expiry.within:30",
        "4": "expiry.within:60",
        "5": "expiry.within:90",
        "6": "expiry.ok",
        "7": "expiry.missing",
        "8": "expiry.invalid",
        "9": "expiry.within:60",
    }
    assert days["1"] == -3 and days["2"] == 0 and days["6"] == 91
    c = {(f.code, f.key) for f in res.findings}
    assert ("CONTRACT_EXPIRED", "1") in c and ("CONTRACT_MISSING_DATE", "7") in c
    assert ("INVALID_DATE", "8") in c and ("END_BEFORE_START", "9") in c
    assert res.output("out.expiry_summary") is not None
    assert ("rule.reference_date", "2026-11-04") in res.rules


def test_custom_periods_and_open_ended(ds_factory):
    ds = ds_factory(["ID", "End"], [["1", "2026-11-20"], ["2", None]])
    res = check_contracts(
        ds, ContractConfig("End", "ID", reference_date=REF, periods=[7, 14, 21], blank_is_open_ended=True)
    )
    st = res.output("out.contract_expiry")["expiry_status"].to_list()
    assert sorted(st) == ["expiry.open_ended", "expiry.within:21"]
    assert parse_periods("90, 30,60") == [30, 60, 90]
    with pytest.raises(ConfigError):
        parse_periods("soon")


def test_documents_long_layout_with_duplicates_and_type_periods(ds_factory):
    cols = ["ID", "Type", "No", "Expiry"]
    rows = [
        ["1", "Iqama", "111", "2026-12-20"],
        ["1", "Passport", "P1", "2027-03-01"],
        ["1", "Iqama", "111", "2026-12-20"],
        ["2", "Work Permit", "W", "2026-10-01"],
        ["3", "Iqama", "9", None],
    ]
    res = check_documents(
        ds_factory(cols, rows),
        DocumentConfig(
            "ID",
            type_column="Type",
            number_column="No",
            expiry_column="Expiry",
            reference_date=REF,
            type_periods=parse_type_periods("Passport: 180"),
        ),
    )
    c = {(f.code, f.key, f.row) for f in res.findings}
    assert ("DOC_DUPLICATE", "1", 4) in c
    assert ("DOC_EXPIRED", "2", 5) in c
    assert ("DOC_MISSING_DATE", "3", 6) in c
    assert ("DOC_EXPIRING", "1", 3) in c  # passport 117 days, within 180 for passports only
    assert "note.documents_not_verified" in res.notes


def test_documents_wide_layout_hijri(ds_factory):
    ds = ds_factory(["ID", "Iqama Expiry", "Passport Expiry"], [["1", "1448-06-01", "1450-01-01"]])
    res = check_documents(
        ds,
        DocumentConfig(
            "ID",
            layout="wide",
            expiry_columns=["Iqama Expiry", "Passport Expiry"],
            reference_date=REF,
            date_format="hijri_ymd",
        ),
    )
    rep = res.output("out.document_expiry")
    assert set(rep["document_type"].to_list()) == {"Iqama Expiry", "Passport Expiry"}
    assert "expiry_hijri" in rep.columns and rep["expiry_date"].null_count() == 0


def test_ambiguous_document_dates_are_not_guessed(ds_factory):
    ds = ds_factory(["ID", "Type", "Expiry"], [["1", "Iqama", "03/04/2027"], ["2", "Iqama", "1449-01-01"]])
    res = check_documents(
        ds, DocumentConfig("ID", type_column="Type", expiry_column="Expiry", reference_date=REF)
    )
    assert [f.code for f in res.findings] == ["AMBIGUOUS_DATE", "AMBIGUOUS_DATE"]
    assert all(f.severity == Severity.REVIEW for f in res.findings)


def test_department_report_excludes_sensitive_columns(ds_factory):
    ds = ds_factory(
        ["ID", "Name", "Department", "Basic Salary", "IBAN", "Phone"],
        [
            ["1", "A", "HR", "1000", "SA00", None],
            ["2", "B", "IT", "2000", "SA01", "05"],
            ["3", "C", None, "3000", "SA02", "06"],
        ],
    )
    res = department_report(ds, DepartmentReportConfig(["Department"]))
    combined = res.output("out.combined_report")
    assert "Basic Salary" not in combined.columns and "IBAN" not in combined.columns
    assert combined.height == 3
    groups = [o.key for o in res.outputs if o.key.startswith("group:")]
    assert groups == ["group:(blank)", "group:HR", "group:IT"]
    assert {f.column for f in res.findings if f.code == "SENSITIVE_COLUMN_EXCLUDED"} == {
        "Basic Salary",
        "IBAN",
    }
    allowed = department_report(ds, DepartmentReportConfig(["Department"], allow_sensitive=True))
    assert "Basic Salary" in allowed.output("out.combined_report").columns
    missing = res.output("out.missing_by_group")
    assert missing.filter(missing["Department"] == "HR")["Phone"][0] == 1


def test_profiles_store_no_employee_data(tmp_path, ds_factory):
    store = ProfileStore(tmp_path)
    ds = ds_factory(["Employee ID", "Date", "Time"], [["SECRET-001", "2026-01-01", "08:00"]])
    p = store.save(
        Profile(
            "Monthly attendance",
            "attendance",
            {"attendance": ds.columns},
            {"attendance": {"employee_id": "Employee ID", "date": "Date"}},
            {"grace_late": 10, "holidays": "2026-03-30", "period_start": dt.date(2026, 1, 1)},
        )
    )
    raw = (tmp_path / f"{p.id}.json").read_text(encoding="utf-8")
    assert "SECRET-001" not in raw
    assert json.loads(raw)["options"]["period_start"] == "2026-01-01"
    loaded = store.get(p.id)
    assert loaded.mappings["attendance"]["employee_id"] == "Employee ID"
    m = store.match("attendance", "attendance", ["Employee ID", "Date", "Time"])
    assert m and m[0].exact
    changed = store.match("attendance", "attendance", ["Employee ID", "Date", "Time", "Device"])
    assert changed and not changed[0].exact and changed[0].unexpected == ["Device"]
    assert store.match("attendance", "attendance", ["A", "B"]) == []
    assert store.match("payroll", "attendance", ["Employee ID", "Date", "Time"]) == []


def test_profile_ids_cannot_escape_folder(tmp_path):
    store = ProfileStore(tmp_path)
    with pytest.raises(ConfigError):
        store.get("../../settings")
    (tmp_path / "abcdef12.json").write_text("{not json", encoding="utf-8")
    assert store.profiles() == []
