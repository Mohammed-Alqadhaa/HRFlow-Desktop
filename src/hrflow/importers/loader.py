"""Single entry point for importing files."""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path

from hrflow.core.models import Dataset
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.importers.csv_reader import read_csv
from hrflow.importers.excel_reader import list_sheets, read_excel
from hrflow.importers.filetype import sniff_type
from hrflow.utils.paths import validate_input_path

log = logging.getLogger(__name__)

DEFAULT_MAX_BYTES = 300 * 1024 * 1024


@dataclass(frozen=True)
class ImportRequest:
    path: str
    sheet: str | None = None
    encoding: str | None = None
    delimiter: str | None = None
    header_row: int | None = None


def file_sheets(
    path: str | os.PathLike[str], max_bytes: int = DEFAULT_MAX_BYTES
) -> tuple[str, list[tuple[str, bool]]]:
    """Return ``(file_type, sheets)``; CSV files have a single unnamed sheet."""
    p = validate_input_path(path, max_bytes)
    kind = sniff_type(p)
    if kind == "csv":
        return kind, [("", True)]
    return kind, list_sheets(p)


def load(
    request: ImportRequest | str | os.PathLike[str],
    progress: Progress = NULL_PROGRESS,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> Dataset:
    """Import one sheet of one file. The source file is opened read-only and never modified."""
    if not isinstance(request, ImportRequest):
        request = ImportRequest(os.fspath(request))
    p = validate_input_path(request.path, max_bytes)
    kind = sniff_type(p)
    t0 = time.perf_counter()
    if kind == "csv":
        ds = read_csv(p, request.encoding, request.delimiter, request.header_row, progress)
    else:
        ds = read_excel(p, request.sheet or None, request.header_row, kind, progress)
    log.info(
        "import done type=%s rows=%d cols=%d secs=%.2f",
        kind,
        ds.height,
        len(ds.columns),
        time.perf_counter() - t0,
    )
    return ds


def load_all_sheets(
    path: str | os.PathLike[str], progress: Progress = NULL_PROGRESS, max_bytes: int = DEFAULT_MAX_BYTES
) -> list[Dataset]:
    kind, sheets = file_sheets(path, max_bytes)
    if kind == "csv":
        return [load(ImportRequest(os.fspath(path)), progress, max_bytes)]
    out = []
    for i, (name, _visible) in enumerate(sheets):
        sub = progress.sub(i / len(sheets), (i + 1) / len(sheets))
        out.append(load(ImportRequest(os.fspath(path), sheet=name), sub, max_bytes))
    return out


def same_file(a: str, b: str) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False
