"""Turn a stream of raw rows into a :class:`Dataset` with bounded memory.

Rows are accumulated column-wise in chunks; each chunk is converted to a Polars
frame so that at most ``CHUNK_ROWS`` rows exist as Python objects at any time.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator

import polars as pl

from hrflow.core.models import ROW_COL, Dataset, Finding, Severity, SourceInfo
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.utils.text import excel_column_letter

CHUNK_ROWS = 20_000
HEADER_SCAN_ROWS = 30

RawRow = tuple[int, list[str | None]]


def _non_empty(values: list[str | None]) -> int:
    return sum(1 for v in values if v is not None and v.strip() != "")


def detect_header_row(rows: list[RawRow]) -> int:
    """Pick the header row among the first rows of a sheet.

    Title lines ("Attendance report - January") usually occupy one or two cells,
    while the header fills most columns. The header is the first row whose number
    of filled cells is at least half of the widest row in the scanned block
    (and at least 2 cells when the sheet has more than one column).
    Returns the index into ``rows``.
    """
    counts = [_non_empty(v) for _, v in rows]
    if not counts or max(counts) == 0:
        return 0
    widest = max(counts)
    threshold = max(1 if widest == 1 else 2, (widest + 1) // 2)
    for i, c in enumerate(counts):
        if c >= threshold:
            return i
    return 0


def _make_headers(raw: list[str | None], width: int, notices: list[Finding], label: str) -> list[str]:
    headers: list[str] = []
    seen: dict[str, int] = {}
    for i in range(width):
        name = (raw[i] if i < len(raw) else None) or ""
        name = " ".join(name.split())
        if not name:
            name = f"Column {excel_column_letter(i)}"
            notices.append(
                Finding("IMPORT_EMPTY_HEADER", Severity.INFO, {"column": name}, label, column=name)
            )
        if name == ROW_COL:
            name = name + "_"
        key = name.casefold()
        if key in seen:
            seen[key] += 1
            new_name = f"{name} ({seen[key]})"
            while new_name.casefold() in seen:
                seen[key] += 1
                new_name = f"{name} ({seen[key]})"
            notices.append(
                Finding(
                    "IMPORT_DUPLICATE_HEADER",
                    Severity.REVIEW,
                    {"column": name, "renamed": new_name},
                    label,
                    column=new_name,
                )
            )
            name = new_name
        seen.setdefault(name.casefold(), 1)
        headers.append(name)
    return headers


def build_dataset(
    rows: Iterable[RawRow],
    source: SourceInfo,
    header_row: int | None = None,
    total_rows: int | None = None,
    progress: Progress = NULL_PROGRESS,
) -> Dataset:
    """Build a dataset. ``header_row`` is the 1-based source row of the header (None = detect)."""
    it: Iterator[RawRow] = iter(rows)
    notices: list[Finding] = []
    label = source.label

    head: list[RawRow] = []
    for r in it:
        head.append(r)
        if header_row is None and len(head) >= HEADER_SCAN_ROWS:
            break
        if header_row is not None and r[0] >= header_row:
            break

    if not head or all(_non_empty(v) == 0 for _, v in head):
        # Either nothing at all, or only empty rows in the scanned block: look further.
        rest_has_data = False
        for r in it:
            head.append(r)
            if _non_empty(r[1]):
                rest_has_data = True
                break
        if not rest_has_data:
            return Dataset(
                pl.DataFrame({ROW_COL: pl.Series([], dtype=pl.Int64)}),
                source,
                [Finding("IMPORT_NO_DATA", Severity.ERROR, {}, label)],
            )

    if header_row is None:
        # Skip leading empty rows before deciding.
        hidx = detect_header_row(head)
    else:
        hidx = next((i for i, (rn, _) in enumerate(head) if rn == header_row), len(head) - 1)
    header_rownum, header_values = head[hidx]
    skipped = [rn for rn, v in head[:hidx] if _non_empty(v)]
    if skipped:
        notices.append(
            Finding(
                "IMPORT_ROWS_ABOVE_HEADER",
                Severity.INFO,
                {"count": len(skipped), "header_row": header_rownum},
                label,
            )
        )

    header_width = 0
    for i, v in enumerate(header_values):
        if v is not None and v.strip():
            header_width = i + 1

    chunks: list[pl.DataFrame] = []
    cols: list[list[str | None]] = []
    rownums: list[int] = []
    pending_empty: list[RawRow] = []
    max_width = header_width

    def flush() -> None:
        nonlocal cols, rownums
        if not rownums:
            return
        data: dict[str, list] = {ROW_COL: rownums}
        for i, c in enumerate(cols):
            c.extend([None] * (len(rownums) - len(c)))
            data[f"c{i}"] = c
        chunks.append(
            pl.DataFrame(data, schema={ROW_COL: pl.Int64, **{f"c{i}": pl.String for i in range(len(cols))}})
        )
        cols = [[] for _ in cols]
        rownums = []

    def add(rn: int, values: list[str | None]) -> None:
        nonlocal max_width
        width = len(values)
        while width and (values[width - 1] is None or values[width - 1] == ""):
            width -= 1
        if width > len(cols):
            for _ in range(width - len(cols)):
                cols.append([None] * len(rownums))
        max_width = max(max_width, width)
        idx = len(rownums)
        rownums.append(rn)
        for i, col in enumerate(cols):
            v = values[i] if i < width else None
            if v == "":
                v = None
            if len(col) < idx:
                col.extend([None] * (idx - len(col)))
            col.append(v)
        if len(rownums) >= CHUNK_ROWS:
            flush()

    def feed(r: RawRow) -> None:
        if _non_empty(r[1]) == 0 and not any(v for v in r[1]):
            pending_empty.append(r)
            return
        for e in pending_empty:
            add(e[0], [])
        pending_empty.clear()
        add(*r)

    for r in head[hidx + 1 :]:
        feed(r)
    for n, r in enumerate(it, start=1):
        feed(r)
        if n % 2000 == 0:
            progress.update(r[0] / total_rows if total_rows else 0.5, "stage.reading")
    if pending_empty:
        notices.append(Finding("IMPORT_TRAILING_EMPTY", Severity.INFO, {"count": len(pending_empty)}, label))
    flush()

    width = max(max_width, header_width)
    headers = _make_headers(header_values, width, notices, label)
    df = (
        pl.concat(chunks, how="diagonal")
        if chunks
        else pl.DataFrame({ROW_COL: pl.Series([], dtype=pl.Int64)})
    )
    for i in range(width):
        if f"c{i}" not in df.columns:
            df = df.with_columns(pl.lit(None, dtype=pl.String).alias(f"c{i}"))
    df = df.select([ROW_COL, *[f"c{i}" for i in range(width)]])
    df = df.rename({f"c{i}": h for i, h in enumerate(headers)})

    # Drop columns that have neither a header nor any data (formatting leftovers).
    drop = [
        h
        for i, h in enumerate(headers)
        if i >= header_width and df.height and df[h].null_count() == df.height
    ]
    if drop:
        df = df.drop(drop)
        notices = [n for n in notices if n.column not in drop]
    if width > header_width and len(drop) < width - header_width:
        notices.append(
            Finding(
                "IMPORT_DATA_BEYOND_HEADER",
                Severity.REVIEW,
                {"count": width - header_width - len(drop)},
                label,
            )
        )

    src = SourceInfo(
        source.path,
        source.sheet,
        source.file_type,
        source.encoding,
        source.delimiter,
        header_rownum,
        source.size_bytes,
    )
    return Dataset(df, src, notices)
