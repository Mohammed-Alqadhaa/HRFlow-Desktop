import codecs
import datetime as dt
import zipfile

import openpyxl
import pytest

from hrflow.core.errors import EncodingConfirmationRequired, FileImportError, UnsafePathError
from hrflow.core.models import ROW_COL
from hrflow.importers import ImportRequest, file_sheets, load
from hrflow.importers.excel_reader import cell_to_text


def test_english_headers_and_values(xlsx_factory):
    p = xlsx_factory(
        "staff.xlsx",
        {
            "Staff": (
                ["Employee ID", "Name", "Hire Date", "Salary"],
                [["001", "Ahmed", dt.date(2024, 1, 5), 5000], ["002", "Sara", dt.date(2023, 3, 1), 6250.5]],
            )
        },
    )
    ds = load(p)
    assert ds.columns == ["Employee ID", "Name", "Hire Date", "Salary"]
    assert ds.df["Employee ID"].to_list() == ["001", "002"]  # leading zeros preserved
    assert ds.df["Hire Date"].to_list() == ["2024-01-05", "2023-03-01"]
    assert ds.df["Salary"].to_list() == ["5000", "6250.5"]
    assert ds.df[ROW_COL].to_list() == [2, 3]


def test_arabic_headers(xlsx_factory):
    p = xlsx_factory(
        "ar.xlsx",
        {"الموظفون": (["رقم الموظف", "اسم الموظف", "الإدارة"], [["0100", "أحمد علي", "الموارد البشرية"]])},
    )
    ds = load(p)
    assert ds.columns == ["رقم الموظف", "اسم الموظف", "الإدارة"]
    assert ds.df.row(0)[1:] == ("0100", "أحمد علي", "الموارد البشرية")
    assert ds.source.sheet == "الموظفون"


def test_multiple_worksheets(xlsx_factory):
    p = xlsx_factory("multi.xlsx", {"Riyadh": (["ID"], [["1"], ["2"]]), "Jeddah": (["ID"], [["3"]])})
    kind, sheets = file_sheets(p)
    assert kind == "xlsx"
    assert [s for s, _ in sheets] == ["Riyadh", "Jeddah"]
    assert load(ImportRequest(str(p), sheet="Jeddah")).df["ID"].to_list() == ["3"]
    assert load(p).source.sheet == "Riyadh"


def test_hidden_sheet_is_listed_but_not_default(tmp_path):
    wb = openpyxl.Workbook()
    wb.active.title = "Hidden"
    wb.active.sheet_state = "hidden"
    wb.active["A1"] = "x"
    ws = wb.create_sheet("Visible")
    ws.append(["ID"])
    ws.append(["7"])
    p = tmp_path / "h.xlsx"
    wb.save(p)
    _kind, sheets = file_sheets(p)
    assert ("Hidden", False) in sheets
    assert load(p).source.sheet == "Visible"


def test_title_rows_are_skipped_and_header_detected(xlsx_factory):
    p = xlsx_factory("t.xlsx", {"S": (["ID", "Name", "Dept"], [["1", "A", "HR"]])}, title="Report title")
    ds = load(p)
    assert ds.source.header_row == 3
    assert ds.columns == ["ID", "Name", "Dept"]
    assert any(n.code == "IMPORT_ROWS_ABOVE_HEADER" for n in ds.notices)


def test_header_row_override(xlsx_factory):
    p = xlsx_factory("t.xlsx", {"S": (["ID", "Name"], [["1", "A"]])}, title="Report title")
    ds = load(ImportRequest(str(p), header_row=1))
    assert ds.columns[0] == "Report title"


def test_data_offset_keeps_excel_row_and_column_positions(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["B3"], ws["C3"] = "ID", "Name"
    ws["B4"], ws["C4"] = "01", "A"
    p = tmp_path / "o.xlsx"
    wb.save(p)
    ds = load(p)
    assert ds.df[ROW_COL].to_list() == [4]
    assert "ID" in ds.columns and ds.df["ID"][0] == "01"


def test_duplicate_and_empty_headers(xlsx_factory):
    p = xlsx_factory("d.xlsx", {"S": (["Name", "Name", "", "ID"], [["a", "b", "c", "1"]])})
    ds = load(p)
    assert ds.columns == ["Name", "Name (2)", "Column C", "ID"]
    codes = {n.code for n in ds.notices}
    assert {"IMPORT_DUPLICATE_HEADER", "IMPORT_EMPTY_HEADER"} <= codes


def test_empty_xlsx_sheet(tmp_path):
    wb = openpyxl.Workbook()
    p = tmp_path / "empty.xlsx"
    wb.save(p)
    ds = load(p)
    assert ds.height == 0
    assert any(n.code == "IMPORT_NO_DATA" for n in ds.notices)


def test_empty_file_rejected(tmp_path):
    p = tmp_path / "empty.csv"
    p.write_bytes(b"")
    with pytest.raises(FileImportError) as e:
        load(p)
    assert e.value.key == "err.empty_file"


def test_corrupted_xlsx(tmp_path):
    p = tmp_path / "bad.xlsx"
    p.write_bytes(b"PK\x03\x04" + b"\x00" * 200)
    with pytest.raises(FileImportError) as e:
        load(p)
    assert e.value.key in ("err.corrupted", "err.unsafe_archive")


def test_truncated_xlsx(xlsx_factory, tmp_path):
    good = xlsx_factory("g.xlsx", {"S": (["ID"], [[str(i)] for i in range(500)])})
    data = good.read_bytes()
    p = tmp_path / "trunc.xlsx"
    p.write_bytes(data[: len(data) // 2])
    with pytest.raises(FileImportError):
        load(p)


def test_trailing_empty_rows_ignored_inner_empty_rows_kept(tmp_path):
    p = tmp_path / "e.csv"
    p.write_text("ID,Name\n1,A\n,\n2,B\n,\n,\n", encoding="utf-8")
    ds = load(p)
    assert ds.height == 3
    assert ds.df["ID"].to_list() == ["1", None, "2"]


def test_csv_utf8_bom_semicolon(tmp_path):
    p = tmp_path / "s.csv"
    p.write_bytes(codecs.BOM_UTF8 + "رقم;اسم\n007;منى\n".encode())
    ds = load(p)
    assert ds.source.delimiter == ";"
    assert ds.source.encoding == "utf-8-sig"
    assert ds.df.row(0)[1:] == ("007", "منى")


def test_csv_quoted_fields_and_newlines(tmp_path):
    p = tmp_path / "q.csv"
    p.write_bytes(b'ID,Note\n1,"line one\nline two"\n2,"a, b"\n')
    ds = load(p)
    assert ds.df["Note"].to_list() == ["line one\nline two", "a, b"]


def test_legacy_encoding_requires_confirmation(tmp_path):
    p = tmp_path / "ar.csv"
    p.write_bytes("رقم,اسم\n1,سارة\n".encode("cp1256"))
    with pytest.raises(EncodingConfirmationRequired) as e:
        load(p)
    assert e.value.suggested == "cp1256"
    assert "cp1256" in e.value.candidates
    ds = load(ImportRequest(str(p), encoding="cp1256"))
    assert ds.df["اسم"][0] == "سارة"


def test_utf16_csv(tmp_path):
    p = tmp_path / "u16.csv"
    p.write_text("ID\tName\n1\tA\n", encoding="utf-16")
    ds = load(p)
    assert ds.columns == ["ID", "Name"]


def test_unexpected_file_types(tmp_path):
    exe = tmp_path / "evil.xlsx"
    exe.write_bytes(b"MZ\x90\x00" + b"\x00" * 100)
    with pytest.raises(FileImportError):
        load(exe)
    renamed = tmp_path / "data.csv"
    with zipfile.ZipFile(renamed, "w") as zf:
        zf.writestr("a.txt", "x")
    with pytest.raises(FileImportError):
        load(renamed)
    with pytest.raises(UnsafePathError):
        load(tmp_path / "report.docx")


def test_original_file_is_not_modified(xlsx_factory):
    p = xlsx_factory("keep.xlsx", {"S": (["ID"], [["1"]])})
    before = (p.read_bytes(), p.stat().st_mtime_ns)
    load(p)
    assert (p.read_bytes(), p.stat().st_mtime_ns) == before


def test_cell_to_text_is_deterministic():
    assert cell_to_text(1234.0) == "1234"
    assert cell_to_text(0.1) == "0.1"
    assert cell_to_text(1e-7) == "0.0000001"
    assert cell_to_text(True) == "TRUE"
    assert cell_to_text(dt.datetime(2026, 1, 5, 0, 0)) == "2026-01-05"
    assert cell_to_text(dt.datetime(2026, 1, 5, 8, 30)) == "2026-01-05 08:30:00"
    assert cell_to_text(dt.time(7, 5)) == "07:05:00"
    assert cell_to_text(dt.timedelta(hours=26, minutes=3)) == "26:03:00"
    assert cell_to_text("") is None


def test_examples_import(examples):
    for name in ("employees_master.xlsx", "attendance_october.xlsx", "payroll_october.csv"):
        ds = load(examples / name)
        assert ds.height > 0
    with pytest.raises(EncodingConfirmationRequired):
        load(examples / "staff_arabic_windows1256.csv")


def test_progress_and_cancellation(xlsx_factory):
    from hrflow.core.progress import Cancelled, Progress

    p = xlsx_factory("big.xlsx", {"S": (["ID", "V"], [[str(i), "x"] for i in range(30000)])})
    seen = []
    prog = Progress(lambda f, s: seen.append(f), min_interval=0)
    load(p, prog)
    assert seen and seen[-1] == 1.0

    prog2 = Progress(min_interval=0)
    prog2.cancel()
    with pytest.raises(Cancelled):
        load(p, prog2)
