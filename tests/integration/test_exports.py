import csv
import datetime as dt

import openpyxl
import pytest
from pypdf import PdfReader

from hrflow.cleaning.cleaner import CleaningConfig, clean
from hrflow.core.errors import UnsafePathError
from hrflow.importers import load
from hrflow.reports.exporter import export_result

COLS = ["Employee ID", "Name", "Department", "Hire Date", "Salary", "Notes"]
ROWS = [
    ["001", "أحمد علي", "HR", "2024-01-05", "5000.50", '=HYPERLINK("http://x","click")'],
    ["002", "Sara", "IT", "25/03/2022", "7000", "+cmd|' /C calc'!A0"],
    ["003", "Omar", "IT", "2023-07-01", "-150", "@SUM(1,1)"],
    [None, "Lina", "IT", "bad date", "x", "-2+3"],
]


@pytest.fixture
def result(xlsx_factory):
    src = xlsx_factory("source.xlsx", {"Staff": (COLS, ROWS)})
    ds = load(src)
    return clean(
        ds, CleaningConfig(date_columns=["Hire Date"], numeric_columns=["Salary"], id_column="Employee ID")
    ), src


def test_excel_report_structure_and_values(result, tmp_path):
    res, _src = result
    out = export_result(res, tmp_path / "report.xlsx", "en")
    wb = openpyxl.load_workbook(out)
    assert wb.sheetnames[:3] == ["Summary", "Unresolved", "All findings"]
    assert "Cleaned data" in wb.sheetnames and "Change log" in wb.sheetnames
    ws = wb["Cleaned data"]
    assert ws.max_row - 1 == res.stats["output_records"] == 4
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref is not None
    header = [c.value for c in ws[1]]
    assert header == ["Source row", *COLS]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    assert rows[0][1] == "001"  # leading zeros kept as text
    assert rows[0][2] == "أحمد علي"
    assert rows[0][4] == dt.datetime(2024, 1, 5)  # ISO date written as a real date
    assert rows[0][5] == 5000.5
    assert rows[1][4] == dt.datetime(2022, 3, 25)
    # Findings sheet row count equals findings
    assert wb["All findings"].max_row - 1 == len(res.findings)
    unresolved = sum(1 for f in res.findings if f.severity.value in ("error", "review"))
    assert wb["Unresolved"].max_row - 1 == unresolved


def test_no_formula_is_ever_written(result, tmp_path):
    res, _ = result
    out = export_result(res, tmp_path / "report.xlsx", "en")
    wb = openpyxl.load_workbook(out)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                assert c.data_type != "f", f"formula in {ws.title}!{c.coordinate}"
    notes = [r[6] for r in wb["Cleaned data"].iter_rows(min_row=2, values_only=True)]
    assert notes[0].startswith("=HYPERLINK")  # stored as plain text


def test_csv_export_escapes_formulas_and_keeps_numbers(result, tmp_path):
    res, _ = result
    out = export_result(res, tmp_path / "clean.csv", "en", csv_table="out.cleaned_data")
    raw = out.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(out.read_text(encoding="utf-8-sig").splitlines()))
    assert rows[0] == ["Source row", *COLS]
    notes = [r[6] for r in rows[1:]]
    assert notes[0].startswith("'=") and notes[1].startswith("'+") and notes[2].startswith("'@")
    assert notes[3] == "'-2+3"
    assert rows[3][5] == "-150"  # plain negative number not altered
    assert len(rows) - 1 == 4


def test_pdf_summary_is_valid_and_contains_key_text(result, tmp_path):
    res, _ = result
    out = export_result(res, tmp_path / "summary.pdf", "en")
    assert out.read_bytes()[:5] == b"%PDF-"
    reader = PdfReader(str(out))
    text = "".join(p.extract_text() for p in reader.pages)
    assert "Clean employee data" in text and "Input records" in text and "Export status" in text
    ar = export_result(res, tmp_path / "summary_ar.pdf", "ar")
    assert len(PdfReader(str(ar)).pages) >= 1


def test_arabic_excel_report_is_rtl(result, tmp_path):
    res, _ = result
    out = export_result(res, tmp_path / "ar.xlsx", "ar")
    wb = openpyxl.load_workbook(out)
    assert wb.sheetnames[0] == "الملخص"
    assert wb.worksheets[0].sheet_view.rightToLeft


def test_never_overwrites_source_and_writes_atomically(result, tmp_path, monkeypatch):
    res, src = result
    with pytest.raises(UnsafePathError):
        export_result(res, src.with_suffix(".xlsx"), "en")
    with pytest.raises(UnsafePathError):
        export_result(res, tmp_path / "x.exe", "en")
    target = tmp_path / "keep.xlsx"
    target.write_bytes(b"previous good report")

    import hrflow.reports.exporter as exp

    def boom(*_a, **_k):
        raise RuntimeError("disk full")

    monkeypatch.setattr(exp, "write_excel", boom)
    with pytest.raises(RuntimeError):
        export_result(res, target, "en")
    assert target.read_bytes() == b"previous good report"
    assert not list(tmp_path.glob(".~hrflow-*"))


def test_selected_tables_only(result, tmp_path):
    res, _ = result
    out = export_result(res, tmp_path / "t.xlsx", "en", tables=["out.cleaned_data"])
    names = openpyxl.load_workbook(out).sheetnames
    assert "Cleaned data" in names and "Change log" not in names
