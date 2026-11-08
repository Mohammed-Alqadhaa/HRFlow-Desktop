"""CSV structural integrity (release gate 1): valid CSV imports without false errors, malformed CSV
is refused with the line to fix, and no employee record is ever silently merged or dropped.

Safety policy (implemented in ``hrflow.importers.csv_reader``):

* strict CSV quoting: text after a closing quote or end of file inside quotes -> refused;
* every record after the header has the header's field count (empty lines and extra *empty*
  trailing fields allowed) -> otherwise refused;
* a quoted value spanning several lines is accepted unless it contains as many delimiters as a
  whole record (an unclosed quote resumed at a later quote) -> refused.

All data is synthetic.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from hrflow.core.errors import EncodingConfirmationRequired, FileImportError
from hrflow.core.models import ROW_COL
from hrflow.i18n import tr
from hrflow.importers.csv_reader import read_csv
from hrflow.importers.loader import load

HEADER = "Employee ID,Name,Department,Salary\n"


def _write(tmp_path: Path, name: str, text: str, encoding: str = "utf-8") -> Path:
    p = tmp_path / name
    p.write_bytes(text.encode(encoding))
    return p


def _refused(path: Path, **kw) -> FileImportError:
    with pytest.raises(FileImportError) as err:
        read_csv(path, **kw)
    return err.value


def _records(ds) -> list[list]:
    return [list(r) for r in ds.df.drop(ROW_COL).rows()]


# 1 ------------------------------------------------------------------ valid, no quotes
def test_valid_csv_without_quotes(tmp_path):
    ds = read_csv(_write(tmp_path, "a.csv", HEADER + "1001,Ali Hassan,HR,8500\n1002,Sara Omar,IT,9100\n"))
    assert _records(ds) == [["1001", "Ali Hassan", "HR", "8500"], ["1002", "Sara Omar", "IT", "9100"]]
    assert not [n for n in ds.notices if n.severity.value in ("error", "review")]


# 2 ------------------------------------------------------------------ quoted commas
def test_valid_quoted_commas(tmp_path):
    ds = read_csv(
        _write(tmp_path, "a.csv", HEADER + '1001,"Hassan, Ali","HR, Riyadh","8,500"\n1002,Sara,IT,9100\n')
    )
    assert _records(ds)[0] == ["1001", "Hassan, Ali", "HR, Riyadh", "8,500"]
    assert ds.height == 2


# 3 ------------------------------------------------------------------ quoted line breaks
def test_valid_quoted_line_breaks_are_accepted(tmp_path):
    text = (
        "Employee ID,Name,Department,Salary,Address\n"
        '1001,Ali,HR,8500,"Building 5\nKing Fahd Road"\n'
        '1002,Sara,IT,9100,"Villa 2, Al Olaya\r\nRiyadh"\n'
        "1003,Omar,Finance,7000,Jeddah\n"
    )
    ds = read_csv(_write(tmp_path, "a.csv", text))
    assert ds.height == 3
    assert ds.df["Address"].to_list()[:2] == ["Building 5\nKing Fahd Road", "Villa 2, Al Olaya\r\nRiyadh"]
    note = next(n for n in ds.notices if n.code == "CSV_MULTILINE_VALUE")
    assert note.severity.value == "info" and note.params == {"count": 2, "first_row": 2}
    assert ds.df[ROW_COL].to_list() == [2, 3, 4]  # record numbers stay continuous


# 4 ------------------------------------------------------------------ escaped quotes
def test_escaped_quotation_marks(tmp_path):
    ds = read_csv(_write(tmp_path, "a.csv", HEADER + '1001,"Ali ""Abu Omar"" Hassan",HR,8500\n'))
    assert _records(ds) == [["1001", 'Ali "Abu Omar" Hassan', "HR", "8500"]]


# 5 ------------------------------------------------------------------ unclosed quote
def test_unclosed_quote_at_end_is_refused(tmp_path):
    err = _refused(
        _write(tmp_path, "a.csv", HEADER + '1001,Ali,HR,8500\n1002,"Sara,IT,9100\n1003,Omar,IT,7000\n')
    )
    assert err.key == "err.csv_unclosed_quote" and err.params["row"] == 3


def test_unclosed_quote_resumed_by_a_later_quote_is_refused(tmp_path):
    # The parser closes the open quote at 10" in a later record: field counts look right, but
    # records 1002..1004 would be swallowed into one cell. This is the silent-merge case.
    text = (
        "Employee ID,Name,Department,Notes\n"
        '1001,Ali,HR,"Laptop 15 inch\n'
        "1002,Sara,IT,ok\n"
        "1003,Omar,Finance,ok\n"
        '1004,Huda,IT,Monitor 10"\n'
        "1005,Nora,HR,ok\n"
    )
    err = _refused(_write(tmp_path, "a.csv", text))
    assert err.key == "err.csv_merged_records" and err.params["row"] == 2


def test_unclosed_quote_resumed_mid_record_is_refused(tmp_path):
    text = HEADER + '1001,"Ali,HR,8500\n1002,Sara,IT,9100\n1003,Omar,"Finance",7000\n'
    err = _refused(_write(tmp_path, "a.csv", text))
    assert err.key in ("err.csv_bad_quote", "err.csv_field_count", "err.csv_merged_records")


# 6 ------------------------------------------------------------------ broken escaping
@pytest.mark.parametrize(
    "line",
    [
        '1001,"Ali "Abu Omar" Hassan",HR,8500\n',  # inner quotes not doubled
        '1001,"Ali"x,HR,8500\n',  # text after closing quote
        '1001,"Ali \\"Abu\\" Hassan",HR,8500\n',  # backslash escaping is not CSV
    ],
)
def test_broken_quote_escaping_is_refused(tmp_path, line):
    err = _refused(_write(tmp_path, "a.csv", HEADER + line + "1002,Sara,IT,9100\n"))
    assert err.key == "err.csv_bad_quote" and err.params["row"] == 2


# 7 ------------------------------------------------------------------ inconsistent field counts
@pytest.mark.parametrize(
    ("line", "found"),
    [
        ("1002,Sara,IT\n", 3),  # a field missing
        ("1002,Sara,IT,9,100\n", 5),  # unquoted thousands separator shifts the salary
        ("1002,Sara Omar\n", 2),  # unquoted line break split one record in two
    ],
)
def test_inconsistent_field_counts_are_refused(tmp_path, line, found):
    err = _refused(_write(tmp_path, "a.csv", HEADER + "1001,Ali,HR,8500\n" + line + "1003,Omar,IT,7000\n"))
    assert err.key == "err.csv_field_count"
    assert err.params == {"file": "a.csv", "row": 3, "expected": 4, "found": found}


def test_trailing_delimiter_and_blank_lines_are_allowed(tmp_path):
    ds = read_csv(_write(tmp_path, "a.csv", HEADER + "1001,Ali,HR,8500,\n\n1002,Sara,IT,9100\n\n"))
    ids = ds.df["Employee ID"].to_list()
    assert ids == ["1001", None, "1002"]  # interior empty line kept as an empty row (Inspector reports it)


def test_title_rows_above_the_header_are_not_checked(tmp_path):
    ds = read_csv(_write(tmp_path, "a.csv", "Payroll October 2026\n\n" + HEADER + "1001,Ali,HR,8500\n"))
    assert ds.height == 1 and ds.source.header_row == 3


# 8 ------------------------------------------------------------------ empty fields
def test_empty_fields_stay_empty(tmp_path):
    ds = read_csv(_write(tmp_path, "a.csv", HEADER + '1001,,HR,\n1002,"",,9100\n'))
    assert _records(ds) == [["1001", None, "HR", None], ["1002", None, None, "9100"]]


# 9 ------------------------------------------------------------------ Arabic UTF-8
def test_arabic_utf8_csv(tmp_path):
    text = 'رقم الموظف,الاسم,القسم,الراتب\n٠٠١٢,علي حسن,الموارد البشرية,٨٥٠٠\n0013,"سارة، عمر",تقنية المعلومات,9100\n'
    for enc, name in (("utf-8", "a.csv"), ("utf-8-sig", "b.csv")):
        ds = read_csv(_write(tmp_path, name, text, enc))
        assert ds.columns == ["رقم الموظف", "الاسم", "القسم", "الراتب"]
        assert _records(ds)[1] == ["0013", "سارة، عمر", "تقنية المعلومات", "9100"]


# 10 ----------------------------------------------------------------- Windows-1256
def test_windows_1256_csv_needs_confirmation_then_imports(tmp_path):
    text = "رقم الموظف;الاسم;القسم\n0012;علي حسن;الموارد البشرية\n0013;سارة عمر;المالية\n"
    p = _write(tmp_path, "a.csv", text, "cp1256")
    with pytest.raises(EncodingConfirmationRequired) as conf:
        read_csv(p)
    assert conf.value.suggested == "cp1256"
    ds = read_csv(p, encoding="cp1256")
    assert ds.source.delimiter == ";" and _records(ds)[0] == ["0012", "علي حسن", "الموارد البشرية"]


def test_windows_1256_malformed_is_refused(tmp_path):
    p = _write(tmp_path, "a.csv", 'رقم;الاسم;القسم\n1;علي;"الموارد\n2;سارة;المالية\n', "cp1256")
    assert _refused(p, encoding="cp1256").key == "err.csv_unclosed_quote"


# 11 ----------------------------------------------------------------- UTF-16
def test_utf16_csv(tmp_path):
    text = "Employee ID\tName\tSalary\n1001\tعلي\t8500\n1002\tSara\t9100\n"
    ds = read_csv(_write(tmp_path, "a.csv", text, "utf-16"))
    assert ds.source.delimiter == "\t" and _records(ds) == [["1001", "علي", "8500"], ["1002", "Sara", "9100"]]
    bad = _write(tmp_path, "b.csv", "Employee ID\tName\tSalary\n1001\tعلي\n", "utf-16")
    assert _refused(bad).key == "err.csv_field_count"


# 12 ----------------------------------------------------------------- large valid file
def _big(n: int) -> str:
    lines = [HEADER]
    for i in range(n):
        note = f'"Line one\nline two, {i}"' if i % 997 == 0 else f"Emp {i}"
        lines.append(f'{i:06d},{note},Dept {i % 8},"{5000 + i % 300}.50"\n')
    return "".join(lines)


def test_large_valid_csv_imports_completely(tmp_path):
    p = _write(tmp_path, "big.csv", _big(60_000))
    t0 = time.perf_counter()
    ds = read_csv(p)
    elapsed = time.perf_counter() - t0
    assert ds.height == 60_000
    ids = ds.df["Employee ID"].to_list()
    assert ids[0] == "000000" and ids[-1] == "059999" and len(set(ids)) == 60_000
    assert elapsed < 20  # generous bound; the measured figure is reported in docs/qa


# 13 ----------------------------------------------------------------- malformed near the end of a big file
@pytest.mark.parametrize(
    ("tail", "key"),
    [
        ('999998,"Unclosed,HR,8500\n999999,Last,IT,9000\n', "err.csv_unclosed_quote"),
        ("999998,Short,HR\n", "err.csv_field_count"),
        ('999998,"Bad"quote,HR,8500\n', "err.csv_bad_quote"),
    ],
)
def test_malformed_near_end_of_large_file_is_refused(tmp_path, tail, key):
    p = _write(tmp_path, "big.csv", _big(60_000) + tail)
    err = _refused(p)
    assert err.key == key
    # line of the bad record: header + 60,000 records + 60 embedded line breaks (i % 997 == 0)
    assert err.params["row"] == 1 + 60_000 + 61 + 1


# ------------------------------------------------------------------ via the loader and in both languages
def test_loader_reports_the_refusal_with_actionable_messages(tmp_path):
    p = _write(tmp_path, "staff.csv", HEADER + '1001,"Ali,HR,8500\n')
    with pytest.raises(FileImportError) as err:
        load(p)
    en = err.value.user_message("en")
    ar = err.value.user_message("ar")
    assert "staff.csv" in en and "line 2" in en and "quote" in en
    assert "staff.csv" in ar and "2" in ar and "علامة الاقتباس" in ar
    for key in (
        "err.csv_unclosed_quote",
        "err.csv_bad_quote",
        "err.csv_field_count",
        "err.csv_merged_records",
    ):
        params = {"file": "f.csv", "row": 7, "expected": 4, "found": 3}
        assert "{" not in tr(key, "en", **params) and "{" not in tr(key, "ar", **params)


def test_error_message_never_contains_cell_values(tmp_path):
    p = _write(tmp_path, "a.csv", HEADER + '1001,"SECRET-NAME,HR,123456\n')
    err = _refused(p)
    assert "SECRET" not in str(err) and "123456" not in err.user_message("en")
