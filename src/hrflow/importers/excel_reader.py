"""Excel import (.xlsx, .xlsm, .xls) using the calamine reader.

Security properties:
* calamine is a pure data reader written in Rust. It never runs VBA macros, never
  follows external links and never evaluates formulas: for formula cells the value
  cached by Excel is read.
* Cell formatting is not loaded, which keeps memory low for large workbooks.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import math
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import python_calamine as cal

from hrflow.core.errors import FileImportError
from hrflow.core.models import Dataset, Finding, Severity, SourceInfo
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.importers.filetype import has_external_links, has_macros
from hrflow.importers.table_builder import build_dataset


def cell_to_text(value: Any) -> str | None:
    """Deterministic text form of an Excel cell value.

    * whole numbers have no ``.0`` (``1234.0`` -> ``"1234"``),
    * other floats use the shortest exact representation without exponent,
    * dates become ISO ``YYYY-MM-DD`` (with `` HH:MM:SS`` when a time is present),
    * times become ``HH:MM:SS``.
    """
    if value is None:
        return None
    if isinstance(value, str):
        return value if value != "" else None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return format(Decimal(repr(value)), "f")
    if isinstance(value, dt.datetime):
        if value.time() == dt.time(0, 0):
            return value.date().isoformat()
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, dt.time):
        return value.strftime("%H:%M:%S")
    if isinstance(value, dt.timedelta):
        total = round(value.total_seconds())
        sign = "-" if total < 0 else ""
        total = abs(total)
        return f"{sign}{total // 3600}:{(total % 3600) // 60:02d}:{total % 60:02d}"
    return str(value)


def list_sheets(path: Path) -> list[tuple[str, bool]]:
    """Return ``[(sheet_name, visible)]`` for worksheets (chart sheets excluded)."""
    try:
        wb = cal.CalamineWorkbook.from_path(str(path))
    except Exception as exc:
        raise FileImportError("err.corrupted", file=path.name) from exc
    try:
        result: list[tuple[str, bool]] = []
        try:
            for meta in wb.sheets_metadata:
                typ = str(getattr(meta, "typ", "WorkSheet"))
                if "chart" in typ.lower():
                    continue
                visible = (
                    "visible" in str(getattr(meta, "visible", "Visible")).lower()
                    and "hidden" not in str(getattr(meta, "visible", "")).lower()
                )
                result.append((meta.name, visible))
        except Exception:
            result = [(n, True) for n in wb.sheet_names]
        return result
    finally:
        with contextlib.suppress(Exception):  # closing is best effort
            wb.close()


def read_excel(
    path: Path,
    sheet: str | None = None,
    header_row: int | None = None,
    file_type: str = "xlsx",
    progress: Progress = NULL_PROGRESS,
) -> Dataset:
    size = path.stat().st_size
    try:
        wb = cal.CalamineWorkbook.from_path(str(path))
    except Exception as exc:
        raise FileImportError("err.corrupted", file=path.name) from exc
    try:
        names = wb.sheet_names
        if not names:
            raise FileImportError("err.no_sheets", file=path.name)
        if sheet is None:
            visible = [n for n, v in list_sheets(path) if v]
            sheet = visible[0] if visible else names[0]
        if sheet not in names:
            raise FileImportError("err.sheet_missing", file=path.name, sheet=sheet)
        try:
            ws = wb.get_sheet_by_name(sheet)
        except Exception as exc:
            raise FileImportError("err.corrupted", file=path.name) from exc

        # calamine's iter_rows() starts at sheet row 1 (leading empty rows are yielded
        # as blanks) but at the first *used* column, so columns are re-padded here to keep
        # the original layout. Row numbers therefore equal Excel row numbers.
        total = int(getattr(ws, "total_height", 0) or 0)
        start_col = 0
        try:
            if ws.start:
                start_col = int(ws.start[1])
        except Exception:
            start_col = 0

        def rows() -> Iterator[tuple[int, list[str | None]]]:
            try:
                for i, raw in enumerate(ws.iter_rows()):
                    values: list[str | None] = [cell_to_text(v) for v in raw]
                    if start_col:
                        values = [*([None] * start_col), *values]
                    yield i + 1, values
            except FileImportError:
                raise
            except Exception as exc:
                raise FileImportError("err.corrupted", file=path.name) from exc

        source = SourceInfo(str(path), sheet, file_type, None, None, 1, size)
        ds = build_dataset(rows(), source, header_row=header_row, total_rows=total or None, progress=progress)
    finally:
        with contextlib.suppress(Exception):
            wb.close()

    if file_type in ("xlsx", "xlsm") and has_macros(path):
        ds.notices.append(Finding("IMPORT_MACROS_IGNORED", Severity.INFO, {}, ds.label))
    if file_type in ("xlsx", "xlsm") and has_external_links(path):
        ds.notices.append(Finding("IMPORT_EXTERNAL_LINKS_IGNORED", Severity.INFO, {}, ds.label))
    progress.update(1.0, "stage.reading", force=True)
    return ds
