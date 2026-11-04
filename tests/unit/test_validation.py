import datetime as dt
from decimal import Decimal

from hrflow.core.models import Severity
from hrflow.validation.inspection import inspect_dataset
from hrflow.validation.rules import ValidationConfig, parse_ranges, validate

COLS = [
    "ID",
    "Name",
    "Status",
    "Hire Date",
    "Termination Date",
    "Contract Start",
    "Contract End",
    "Salary",
    "Hours",
    "DOB",
]
REF = dt.date(2026, 10, 31)


def data():
    return [
        ["1", "A", "Active", "2020-01-01", None, "2020-01-01", "2027-01-01", "5000", "8", "1990-01-01"],
        ["2", "B", "Active", "2021-01-01", None, "2022-01-01", "2021-06-01", "-10", "-2", "1990-01-01"],
        ["2", "C", "Terminated", "2021-01-01", None, "2021-01-01", "2026-01-01", "abc", "30", "2015-01-01"],
        ["4", None, "Active", "2023-05-01", "2022-01-01", "2023-05-01", "2027-01-01", "0", "7", "1980-02-02"],
        [
            "5",
            "E",
            "On secondment",
            "2024-01-01",
            "2026-01-01",
            "2024-01-01",
            "2027-01-01",
            "999999",
            "8",
            "1985-01-01",
        ],
    ]


def cfg(**kw):
    base = dict(
        id_column="ID",
        mandatory=["Name"],
        hire_date="Hire Date",
        termination_date="Termination Date",
        contract_start="Contract Start",
        contract_end="Contract End",
        date_of_birth="DOB",
        status="Status",
        salary_columns=["Salary"],
        hours_columns=["Hours"],
        reference_date=REF,
        outliers=False,
    )
    base.update(kw)
    return ValidationConfig(**base)


def codes(res, sev=None):
    return [(f.code, f.row) for f in res.findings if sev is None or f.severity == sev]


def test_definite_errors(ds_factory):
    res = validate(ds_factory(COLS, data()), cfg())
    errors = set(codes(res, Severity.ERROR))
    assert ("DUPLICATE_ID", 3) in errors and ("DUPLICATE_ID", 4) in errors
    assert ("END_BEFORE_START", 3) in errors
    assert ("TERMINATION_BEFORE_HIRE", 5) in errors
    assert ("NEGATIVE_VALUE", 3) in errors  # salary -10 and hours -2
    assert ("INVALID_NUMBER", 4) in errors
    assert ("HOURS_EXCEED", 4) in errors
    assert ("MISSING_MANDATORY", 5) in errors


def test_possible_anomalies_are_review_not_errors(ds_factory):
    res = validate(ds_factory(COLS, data()), cfg())
    reviews = set(codes(res, Severity.REVIEW))
    assert ("ZERO_AMOUNT", 5) in reviews
    assert ("TERMINATED_WITHOUT_DATE", 4) in reviews
    assert ("STATUS_UNKNOWN", 6) in reviews
    assert ("ACTIVE_WITH_PAST_TERMINATION", 5) in reviews
    assert ("AGE_UNUSUAL", 4) in reviews  # born 2015


def test_business_rule_warnings(ds_factory):
    res = validate(ds_factory(COLS, data()), cfg(ranges=parse_ranges("Salary: 3000..60000")))
    warn = set(codes(res, Severity.WARNING))
    assert ("OUT_OF_RANGE", 6) in warn
    assert ("OUT_OF_RANGE", 2) not in warn


def test_every_finding_has_explanation(ds_factory):
    res = validate(ds_factory(COLS, data()), cfg())
    for f in res.findings:
        msg = f.message("en")
        assert msg and "{" not in msg
        assert f.message("ar") and "{" not in f.message("ar")


def test_outliers_flagged_for_review_only(ds_factory):
    rows = [
        [str(i), "N", "Active", "2020-01-01", None, None, None, str(5000 + i), "8", None] for i in range(40)
    ]
    rows.append(["99", "N", "Active", "2020-01-01", None, None, None, "900000", "8", None])
    res = validate(
        ds_factory(COLS, rows),
        cfg(outliers=True, contract_start=None, contract_end=None, date_of_birth=None, termination_date=None),
    )
    out = [f for f in res.findings if f.code == "OUTLIER"]
    assert len(out) == 1 and out[0].severity == Severity.REVIEW and out[0].key == "99"


def test_validated_output_keeps_all_rows(ds_factory):
    ds = ds_factory(COLS, [*data(), [None] * len(COLS)])
    res = validate(ds, cfg())
    out = res.output("out.validated_data")
    assert out.height == ds.height
    assert out["validation"].to_list()[-1] == "empty row"
    assert res.stats["input_records"] == 6


def test_max_daily_hours_config(ds_factory):
    res = validate(ds_factory(COLS, data()), cfg(max_daily_hours=Decimal(7)))
    assert ("HOURS_EXCEED", 2) in codes(res)


def test_inspection_reports(ds_factory):
    cols = ["Employee ID", "Name", "Join Date", "Amount"]
    rows = [
        ["001", "A", "2024-01-01", "10"],
        ["002", "B", "2024-13-01", "20"],
        ["002", "B", "2024-13-01", "20"],
        [None, None, None, None],
        ["003", "C", "05/01/2024", "x"],
        ["004", "D", "2024-02-02", "30"],
        ["005", "E", "2024-02-03", "40"],
        ["006", "F", "2024-02-04", "50"],
    ]
    res = inspect_dataset(ds_factory(cols, rows))
    c = {f.code for f in res.findings}
    assert {
        "EMPTY_ROW",
        "EXACT_DUPLICATE_ROW",
        "DUPLICATE_ID",
        "INVALID_DATE",
        "INVALID_NUMBER",
        "LEADING_ZEROS_PRESERVED",
        "MIXED_DATE_FORMATS",
    } <= c
    prof = res.output("out.column_profile")
    types = dict(zip(prof["column"].to_list(), prof["type"].to_list(), strict=True))
    assert types == {"Employee ID": "identifier", "Name": "text", "Join Date": "date", "Amount": "integer"}
