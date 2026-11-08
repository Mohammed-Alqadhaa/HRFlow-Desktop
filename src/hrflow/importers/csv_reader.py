"""CSV import with explicit, never-silent encoding handling."""

from __future__ import annotations

import codecs
import csv
import io
import re
from collections.abc import Iterator
from pathlib import Path

from hrflow.core.errors import EncodingConfirmationRequired, FileImportError
from hrflow.core.models import Dataset, Finding, Severity, SourceInfo
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.importers.table_builder import build_dataset

# Legacy encodings commonly produced by Arabic and Western Windows systems.
FALLBACK_ENCODINGS = ("cp1256", "cp1252", "iso-8859-6")
DELIMITERS = [",", ";", "\t", "|"]
_ARABIC = re.compile("[؀-ۿ]")

csv.field_size_limit(10 * 1024 * 1024)


def detect_encoding(
    path: Path, sample_bytes: int = 1024 * 1024
) -> tuple[str | None, dict[str, str], str | None]:
    """Return ``(encoding, candidates, suggested)``.

    * BOM present -> that encoding.
    * Whole file decodes as UTF-8 -> ``utf-8``.
    * Otherwise the encoding is ambiguous: ``encoding`` is None and ``candidates``
      contains a preview for each plausible legacy encoding. The caller must ask the
      user to confirm one.
    """
    with path.open("rb") as fh:
        head = fh.read(4)
    if head.startswith(codecs.BOM_UTF8):
        return "utf-8-sig", {}, None
    if head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16", {}, None

    decoder = codecs.getincrementaldecoder("utf-8")()
    ok = True
    with path.open("rb") as fh:
        while True:
            block = fh.read(1024 * 1024)
            try:
                decoder.decode(block, final=not block)
            except UnicodeDecodeError:
                ok = False
                break
            if not block:
                break
    if ok:
        return "utf-8", {}, None

    with path.open("rb") as fh:
        sample = fh.read(sample_bytes)
    candidates: dict[str, str] = {}
    scores: dict[str, int] = {}
    for enc in FALLBACK_ENCODINGS:
        try:
            text = sample.decode(enc)
        except UnicodeDecodeError:
            continue
        lines = text.splitlines()[:6]
        candidates[enc] = "\n".join(line[:160] for line in lines)
        scores[enc] = len(_ARABIC.findall(text))
    if not candidates:
        raise FileImportError("err.encoding_unknown", file=path.name)
    suggested = None
    if scores.get("cp1256", 0) > 0:
        suggested = "cp1256"
    elif "cp1252" in candidates:
        suggested = "cp1252"
    return None, candidates, suggested


def sniff_delimiter(text_sample: str) -> str:
    lines = [ln for ln in text_sample.splitlines()[:50] if ln.strip()]
    if not lines:
        return ","
    best, best_score = ",", -1.0
    for d in DELIMITERS:
        counts = [ln.count(d) for ln in lines]
        if not counts or max(counts) == 0:
            continue
        # Prefer delimiters that appear a consistent number of times per line.
        consistent = sum(1 for c in counts if c == counts[0]) / len(counts)
        score = consistent * 10 + min(counts[0], 50) / 50
        if score > best_score:
            best, best_score = d, score
    return best


def read_csv(
    path: Path,
    encoding: str | None = None,
    delimiter: str | None = None,
    header_row: int | None = None,
    progress: Progress = NULL_PROGRESS,
) -> Dataset:
    size = path.stat().st_size
    if encoding is None:
        detected, candidates, suggested = detect_encoding(path)
        if detected is None:
            raise EncodingConfirmationRequired(str(path), candidates, suggested)
        encoding = detected
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise FileImportError("err.encoding_unknown", file=path.name) from exc

    with path.open("r", encoding=encoding, errors="strict", newline="") as fh:
        try:
            sample = fh.read(64 * 1024)
        except UnicodeDecodeError as exc:
            raise FileImportError("err.encoding_failed", file=path.name, encoding=encoding) from exc
    delimiter = delimiter or sniff_delimiter(sample)

    source = SourceInfo(str(path), None, "csv", encoding, delimiter, 1, size)
    multiline: list[int] = []  # records whose quoted text spans several physical lines

    def rows() -> Iterator[tuple[int, list[str | None]]]:
        with path.open("rb") as raw:
            counting = _CountingReader(raw)
            text = io.TextIOWrapper(counting, encoding=encoding, errors="strict", newline="")  # type: ignore[type-var]
            reader = csv.reader(text, delimiter=delimiter)
            n = 0
            last_line = 0
            try:
                for n, rec in enumerate(reader, start=1):
                    if reader.line_num - last_line > 1:
                        multiline.append(n)
                    last_line = reader.line_num
                    if n % 2000 == 0:
                        progress.update(counting.pos / size if size else 0.0, "stage.reading")
                    yield n, [v if v != "" else None for v in rec]
            except UnicodeDecodeError as exc:
                raise FileImportError("err.encoding_failed", file=path.name, encoding=encoding) from exc
            except csv.Error as exc:
                raise FileImportError("err.csv_malformed", file=path.name, row=n + 1) from exc

    ds = build_dataset(rows(), source, header_row=header_row, progress=progress)
    if multiline:
        # Legitimate for multi-line text, but it is also exactly what an unclosed quote looks like:
        # every following record is swallowed into one cell. Never let that pass silently.
        ds.notices.append(
            Finding(
                "CSV_MULTILINE_VALUE",
                Severity.REVIEW,
                {"count": len(multiline), "first_row": multiline[0]},
                ds.label,
                multiline[0],
            )
        )
    progress.update(1.0, "stage.reading", force=True)
    return ds


class _CountingReader(io.RawIOBase):
    """Wraps a binary file to report how many bytes were consumed (for progress)."""

    def __init__(self, raw: io.BufferedReader) -> None:
        self._raw = raw
        self.pos = 0

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        data = self._raw.read(len(b))
        n = len(data)
        b[:n] = data
        self.pos += n
        return n
