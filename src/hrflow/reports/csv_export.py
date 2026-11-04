"""CSV export: UTF-8 with BOM (opens correctly in Excel, including Arabic) and formula-injection protection."""

from __future__ import annotations

import csv
from pathlib import Path

import polars as pl

from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.utils.sanitize import escape_formula


def write_csv(path: Path, df: pl.DataFrame, progress: Progress = NULL_PROGRESS, protect: bool = True) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, quoting=csv.QUOTE_MINIMAL)
        header = [str(c) for c in df.columns]
        w.writerow([escape_formula(h) for h in header] if protect else header)
        for i, row in enumerate(df.iter_rows(), start=1):
            out = []
            for v in row:
                if v is None:
                    out.append("")
                else:
                    s = str(v)
                    out.append((escape_formula(s) or "") if protect else s)
            w.writerow(out)
            if i % 10000 == 0:
                progress.update(i / max(df.height, 1), "stage.exporting")
    progress.update(1.0, "stage.exporting", force=True)
