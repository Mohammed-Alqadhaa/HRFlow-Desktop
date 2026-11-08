"""Regression tests for the defects found by the 1.1 QA campaign (docs/qa/DEFECT_LOG.md).

Each test reproduces the original failure with small synthetic data and pins the
corrected behaviour. All data is fictional.
"""

from __future__ import annotations

import datetime as dt
import os
import time
from decimal import Decimal
from pathlib import Path

import pytest

from hrflow.app.tasks import TaskInputs, run_task
from hrflow.attendance.auditor import AttendanceConfig, audit_attendance
from hrflow.comparison.compare import CompareConfig, compare_datasets
from hrflow.comparison.monthly import MonthlyConfig, compare_months
from hrflow.core.errors import FileImportError, UnsafePathError
from hrflow.core.models import Severity
from hrflow.i18n.findings_catalog import MESSAGES, TITLES
from hrflow.importers.csv_reader import read_csv
from hrflow.payroll.precheck import PayrollConfig, precheck_payroll
from hrflow.reports.exporter import export_result
from hrflow.reports.localize import localize_frame, localize_value
from hrflow.utils import paths

SUN, MON, TUE, WED = (dt.date(2026, 10, 4), dt.date(2026, 10, 5), dt.date(2026, 10, 6), dt.date(2026, 10, 7))


# ---------------------------------------------------------------- QA-D01 payroll threshold rounding
def test_qa_d01_change_just_below_threshold_is_not_flagged(ds_factory):
    cols = ["Employee ID", "Basic"]
    prev = ds_factory(cols, [["1", "10000.00"], ["2", "8000.00"], ["3", "5000.00"]], "prev.xlsx")
    cur = ds_factory(cols, [["1", "10999.50"], ["2", "8800.00"], ["3", "5499.99"]], "cur.xlsx")
    res = precheck_payroll(
        cur, PayrollConfig("Employee ID", ["Basic"], change_threshold_pct=Decimal(10)), prev
    )
    flagged = {f.key: f.params["pct"] for f in res.findings if f.code == "PAYROLL_UNEXPECTED_CHANGE"}
    # +9.995 % is shown as 10.00 % but is below the 10 % threshold; exactly +10 % is flagged.
    assert flagged == {"2": "10.00"}
    table = {r["employee_id"]: r for r in res.output("out.period_changes").iter_rows(named=True)}
    assert table["1"]["change_pct"] == "10.00" and table["1"]["flagged"] == "common.no"
    assert table["2"]["flagged"] == "common.yes"


# ---------------------------------------------------------------- QA-D02 duplicated key on one side
def test_qa_d02_key_duplicated_in_new_file_is_not_reported_removed(ds_factory):
    old = ds_factory(["ID", "Dept"], [["1", "HR"], ["2", "IT"], ["3", "Ops"]], "old.xlsx")
    new = ds_factory(["ID", "Dept"], [["1", "HR"], ["2", "IT"], ["2", "IT"], ["4", "Sales"]], "new.xlsx")
    res = compare_datasets(old, new, CompareConfig(["ID"]))
    assert res.output("out.removed_records")["ID"].to_list() == ["3"]
    assert res.output("out.added_records")["ID"].to_list() == ["4"]
    assert [f.key for f in res.findings if f.code == "DUPLICATE_KEY"] == ["2", "2"]


def test_qa_d02_monthly_does_not_call_a_duplicated_employee_missing(ds_factory):
    prev = ds_factory(["ID", "Status"], [["1", "Active"], ["2", "Active"]], "sep.xlsx")
    cur = ds_factory(["ID", "Status"], [["1", "Active"], ["1", "Active"]], "oct.xlsx")
    res = compare_months(
        prev, cur, MonthlyConfig("ID", status_column="Status", period_end=dt.date(2026, 10, 31))
    )
    missing = [f.key for f in res.findings if f.code == "MONTHLY_MISSING_EMPLOYEE"]
    assert missing == ["2"]  # employee 1 is duplicated this month: reported as a duplicate, not missing


# ---------------------------------------------------------------- QA-D03 raw templates in status columns
def test_qa_d03_status_codes_show_titles_not_message_templates():
    assert localize_value("LATE_ARRIVAL", "en") == "Late arrival"
    assert localize_value("LATE_ARRIVAL, NO_PUNCHES", "en") == "Late arrival, No punches"
    assert "{" not in localize_value("ABSENCE_COVERED_BY_LEAVE", "ar")
    assert set(MESSAGES) <= set(TITLES), "every finding code needs a short title"


def test_qa_d03_attendance_daily_status_export_has_no_placeholders(ds_factory):
    att = ds_factory(
        ["Employee ID", "Date", "Time", "Direction"],
        [["1", SUN.isoformat(), "08:30", "IN"], ["1", SUN.isoformat(), "17:00", "OUT"]],
    )
    cfg = AttendanceConfig(
        "Employee ID",
        date_column="Date",
        time_column="Time",
        direction_column="Direction",
        period_start=SUN,
        period_end=SUN,
    )
    res = audit_attendance(att, cfg)
    shown = localize_frame(res.primary_output().df, "en")["Status"].to_list()
    assert shown == ["Late arrival"]


# ---------------------------------------------------------------- QA-D05 export folder without permission
def test_qa_d05_export_to_folder_without_permission_fails_fast(tmp_path, monkeypatch):
    real_open = os.open

    def deny(path, *a, **k):
        if ".~hrflow-" in str(path):
            raise PermissionError(13, "Access is denied")
        return real_open(path, *a, **k)

    monkeypatch.setattr(paths.os, "open", deny)
    t0 = time.perf_counter()
    with pytest.raises(UnsafePathError) as err, paths.atomic_write_path(tmp_path / "report.xlsx"):
        pass
    assert err.value.key == "err.folder_not_writable"
    assert time.perf_counter() - t0 < 2


def test_qa_d05_replacing_a_file_open_in_excel_gives_a_clear_message(tmp_path, monkeypatch):
    target = tmp_path / "report.xlsx"
    target.write_bytes(b"old")

    def locked(*_a, **_k):
        raise PermissionError(13, "The process cannot access the file")

    monkeypatch.setattr(paths.os, "replace", locked)
    with pytest.raises(UnsafePathError) as err, paths.atomic_write_path(target) as tmp:
        tmp.write_bytes(b"new")
    assert err.value.key == "err.file_in_use"
    assert target.read_bytes() == b"old"
    assert not list(tmp_path.glob(".~hrflow-*"))  # temporary file cleaned up


# ---------------------------------------------------------------- QA-D06 unclosed quote in CSV
def test_qa_d06_unclosed_csv_quote_is_refused(tmp_path: Path):
    # rc.4 imported this file as ONE record plus a review notice (the second employee was swallowed).
    # Since rc.5 (QA-D14) the file is refused: a merged employee table must never be produced.
    p = tmp_path / "broken.csv"
    p.write_text('ID,Name,Salary\n1,"Unclosed,5000\n2,Normal,6000\n', "utf-8")
    with pytest.raises(FileImportError) as err:
        read_csv(p)
    assert err.value.key == "err.csv_unclosed_quote" and err.value.params["row"] == 2
    ok = tmp_path / "ok.csv"
    ok.write_text("ID,Name\n1,A\n2,B\n", "utf-8")
    assert not read_csv(ok).notices


# ---------------------------------------------------------------- QA-D07 attendance employee list
def test_qa_d07_attendance_reports_listed_employees_without_punches(ds_factory):
    att = ds_factory(
        ["Employee ID", "Date", "Time", "Direction"],
        [
            ["1", MON.isoformat(), "08:00", "IN"],
            ["1", MON.isoformat(), "17:00", "OUT"],
            ["9", MON.isoformat(), "08:00", "IN"],
            ["9", MON.isoformat(), "17:00", "OUT"],
            ["3", SUN.isoformat(), "08:00", "IN"],
            ["3", SUN.isoformat(), "17:00", "OUT"],
        ],
        "punches.xlsx",
    )
    master = ds_factory(
        ["Employee ID", "Hire Date", "Termination Date"],
        [
            ["1", "2020-01-01", None],
            ["2", "2020-01-01", None],
            ["3", "2026-10-05", None],
            ["4", "2020-01-01", "2026-10-04"],
        ],
        "master.xlsx",
    )
    ti = TaskInputs(
        datasets={"attendance": [att], "master": [master]},
        mapping={
            "attendance": {
                "employee_id": "Employee ID",
                "date": "Date",
                "time": "Time",
                "direction": "Direction",
            },
            "master": {
                "employee_id": "Employee ID",
                "hire_date": "Hire Date",
                "termination_date": "Termination Date",
            },
        },
        options={
            "period_start": SUN.isoformat(),
            "period_end": MON.isoformat(),
            "grace_late": 0,
            "grace_early": 0,
            "working_days": [6, 0, 1, 2, 3],
        },
    )
    res = run_task("attendance", ti)
    by = {(f.code, f.key, f.params.get("date")) for f in res.findings}
    assert ("NO_PUNCHES", "2", SUN.isoformat()) in by and ("NO_PUNCHES", "2", MON.isoformat()) in by
    assert ("NO_PUNCHES", "1", SUN.isoformat()) in by
    assert ("ATTENDANCE_OUTSIDE_EMPLOYMENT", "3", SUN.isoformat()) in by  # punched before the hire date
    assert not any(
        c == "NO_PUNCHES" and k == "4" and d == MON.isoformat() for c, k, d in by
    )  # left on Sunday
    assert ("NO_PUNCHES", "4", SUN.isoformat()) in by
    assert any(f.code == "ATTENDANCE_UNKNOWN_EMPLOYEE" and f.key == "9" for f in res.findings)
    assert dict(res.rules)["rule.expected_employees"] == 4


def test_qa_d07_without_employee_list_behaviour_is_unchanged(ds_factory):
    att = ds_factory(
        ["Employee ID", "Date", "Time", "Direction"],
        [["1", MON.isoformat(), "08:00", "IN"], ["1", MON.isoformat(), "17:00", "OUT"]],
    )
    ti = TaskInputs(
        datasets={"attendance": [att]},
        mapping={
            "attendance": {
                "employee_id": "Employee ID",
                "date": "Date",
                "time": "Time",
                "direction": "Direction",
            }
        },
        options={"period_start": MON.isoformat(), "period_end": MON.isoformat()},
    )
    res = run_task("attendance", ti)
    assert not [f for f in res.findings if f.severity != Severity.INFO]
    assert dict(res.rules)["rule.expected_employees"] == "-"


# ---------------------------------------------------------------- exports stay readable after the fixes
def test_qa_exports_of_attendance_are_template_free(ds_factory, tmp_path):
    import openpyxl

    att = ds_factory(
        ["Employee ID", "Date", "Time", "Direction"],
        [["1", SUN.isoformat(), "08:45", "IN"], ["1", SUN.isoformat(), "16:00", "OUT"]],
    )
    cfg = AttendanceConfig(
        "Employee ID",
        date_column="Date",
        time_column="Time",
        direction_column="Direction",
        period_start=SUN,
        period_end=SUN,
    )
    res = audit_attendance(att, cfg)
    out = export_result(res, tmp_path / "att.xlsx")
    wb = openpyxl.load_workbook(out, read_only=True)
    cells = [
        c for ws in wb.worksheets if ws.title != "Summary" for r in ws.iter_rows(values_only=True) for c in r
    ]
    wb.close()
    assert not [c for c in cells if isinstance(c, str) and "{" in c and "}" in c]


# ---------------------------------------------------------------- QA-D08 password-protected workbook
def test_qa_d08_password_protected_workbook_gets_a_clear_message(tmp_path: Path):
    from hrflow.core.errors import FileImportError
    from hrflow.importers.filetype import OLE_MAGIC, sniff_type

    # Excel saves an encrypted .xlsx as an OLE container with an "EncryptedPackage" stream.
    p = tmp_path / "protected.xlsx"
    p.write_bytes(OLE_MAGIC + b"\x00" * 600 + "EncryptedPackage".encode("utf-16-le") + b"\x00" * 600)
    with pytest.raises(FileImportError) as err:
        sniff_type(p)
    assert err.value.key == "err.encrypted_workbook"
    other = tmp_path / "renamed.xlsx"
    other.write_bytes(OLE_MAGIC + b"\x00" * 1200)  # an old .xls renamed to .xlsx
    with pytest.raises(FileImportError) as err:
        sniff_type(other)
    assert err.value.key == "err.content_mismatch"


# ---------------------------------------------------------------- QA-D04 / QA-D13 report wording
def test_qa_d04_exceptions_by_department_label_missing_department(ds_factory):
    att = ds_factory(
        ["Employee ID", "Department", "Date", "Time", "Direction"],
        [["1", None, SUN.isoformat(), "09:00", "IN"], ["1", None, SUN.isoformat(), "17:00", "OUT"]],
    )
    cfg = AttendanceConfig(
        "Employee ID",
        date_column="Date",
        time_column="Time",
        direction_column="Direction",
        department_column="Department",
        period_start=SUN,
        period_end=SUN,
    )
    res = audit_attendance(att, cfg)
    assert res.output("out.exceptions_by_department")["department"].to_list() == ["(blank)"]


def test_qa_d13_payroll_report_states_the_scope_of_column_totals(ds_factory):
    cur = ds_factory(["ID", "Basic"], [["1", "100"], ["1", "100"], [None, "50"]])
    res = precheck_payroll(cur, PayrollConfig("ID", ["Basic"]))
    assert dict(res.rules)["rule.totals_scope"] == "rule.totals_scope_value"
    totals = res.output("out.column_totals")
    assert totals.row(0)[2] == "100"  # one record per employee; the repeat and the ID-less line are findings
    assert {f.code for f in res.findings} >= {"PAYROLL_DUPLICATE", "PAYROLL_MISSING_ID"}


# ---------------------------------------------------------------- QA-D16 Arabic PDF crashed on isolate marks
def test_qa_d16_arabic_pdf_accepts_unicode_isolate_marks(ds_factory, tmp_path: Path):
    from hrflow.reports.pdf import shape
    from hrflow.validation.inspection import inspect_dataset

    # text copied from Windows / Word can carry isolate marks (U+2066..U+2069) around file names
    assert "file.xlsx" in shape("الملف ⁨file.xlsx⁩ هنا")
    ds = ds_factory(["الرقم", "الملاحظة"], [["1", "انظر ⁨report.xlsx⁩ ⁦ABC⁩"], ["1", "x"]])
    out = tmp_path / "ar.pdf"
    export_result(inspect_dataset(ds), out, lang="ar")
    assert out.read_bytes()[:4] == b"%PDF"


# ---------------------------------------------------------------- QA-D17 Arabic PDF minus sign and dates
def test_qa_d17_arabic_pdf_keeps_signed_numbers_and_iso_dates_left_to_right():
    from hrflow.reports.pdf import shape

    assert "-250.00" in shape("الفرق -250.00 يساوي") and "250.00-" not in shape("الفرق -250.00 يساوي")
    assert "-146.73%" in shape("نسبة -146.73% من")
    assert "2026-10-05" in shape("التاريخ 2026-10-05 هنا")
    assert "1,250.75" in shape("بقيمة 1,250.75 فقط")
    assert shape("English -5 on 2026-01-02") == "English -5 on 2026-01-02"  # non-Arabic text untouched
