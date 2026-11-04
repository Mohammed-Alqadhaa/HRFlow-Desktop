"""Export entry point: validates the destination and writes atomically."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from pathlib import Path

from hrflow.core.models import TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.reports.csv_export import write_csv
from hrflow.reports.excel import findings_frame, output_frame, write_excel
from hrflow.reports.pdf import write_pdf
from hrflow.utils.paths import atomic_write_path, validate_output_path

log = logging.getLogger(__name__)


def export_result(
    result: TaskResult,
    path: str | Path,
    lang: str = "en",
    tables: list[str] | None = None,
    csv_table: str | None = None,
    numbers_as_numbers: bool = True,
    protected: Iterable[str] = (),
    progress: Progress = NULL_PROGRESS,
) -> Path:
    """Write ``result`` to ``path`` (.xlsx, .csv or .pdf).

    ``protected`` lists the imported source files; exporting over one of them is
    refused. Output is written to a temporary file first and moved into place only
    after it is complete.
    """
    target = validate_output_path(path, [*protected, *(i.path for i in result.inputs)])
    ext = target.suffix.lower()
    t0 = time.perf_counter()
    with atomic_write_path(target) as tmp:
        if ext == ".xlsx":
            write_excel(tmp, result, lang, tables, numbers_as_numbers, progress)
        elif ext == ".pdf":
            write_pdf(tmp, result, lang, progress)
        elif ext == ".csv":
            if csv_table == "findings":
                df = findings_frame(result, lang)
            else:
                out = next((o for o in result.outputs if o.key == csv_table), None) or result.primary_output()
                df = output_frame(out, lang) if out else findings_frame(result, lang)
            write_csv(tmp, df, progress)
        else:  # pragma: no cover - validate_output_path restricts extensions
            raise ValueError(ext)
    log.info("export done type=%s secs=%.2f", ext, time.perf_counter() - t0)
    return target
