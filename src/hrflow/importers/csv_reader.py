"""CSV import with explicit, never-silent encoding handling and strict record structure.

A malformed CSV must never turn into a plausible-looking but wrong employee table: quoting
errors, records with the wrong number of fields and records swallowed by an unclosed quote
are refused with the line number to fix (see :func:`_check_structure`)."""

from __future__ import annotations

import codecs
import csv
import io
import re
from array import array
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
    # Structure of every record, checked once the header is known (see module docstring):
    # field count, last non-empty field and the physical line where the record starts.
    raw_counts = array("I")
    filled = array("I")
    start_lines = array("I")
    multiline: list[tuple[int, int]] = []  # (record, delimiters inside its multi-line values)

    def rows() -> Iterator[tuple[int, list[str | None]]]:
        with path.open("rb") as raw:
            counting = _CountingReader(raw)
            text = io.TextIOWrapper(counting, encoding=encoding, errors="strict", newline="")  # type: ignore[type-var]
            # strict=True: text after a closing quote, or end of file inside quotes, is an error
            # instead of being silently glued into a value.
            reader = csv.reader(text, delimiter=delimiter, strict=True)
            n = 0
            last_line = 0
            try:
                for n, rec in enumerate(reader, start=1):
                    first_line = last_line + 1
                    if reader.line_num - last_line > 1:
                        delims = sum(v.count(delimiter) for v in rec if "\n" in v or "\r" in v)
                        multiline.append((n, delims))
                    last_line = reader.line_num
                    width = len(rec)
                    while width and rec[width - 1].strip() == "":
                        width -= 1
                    raw_counts.append(len(rec))
                    filled.append(width)
                    start_lines.append(first_line)
                    if n % 2000 == 0:
                        progress.update(counting.pos / size if size else 0.0, "stage.reading")
                    yield n, [v if v != "" else None for v in rec]
            except UnicodeDecodeError as exc:
                raise FileImportError("err.encoding_failed", file=path.name, encoding=encoding) from exc
            except csv.Error as exc:
                line = last_line + 1
                if "unexpected end of data" in str(exc):
                    raise FileImportError("err.csv_unclosed_quote", file=path.name, row=line) from exc
                raise FileImportError("err.csv_bad_quote", file=path.name, row=line) from exc

    ds = build_dataset(rows(), source, header_row=header_row, progress=progress)
    _check_structure(path.name, ds.source.header_row or 1, raw_counts, filled, start_lines, multiline)
    if multiline:
        # Multi-line text that passed the structure checks above: shown for information only.
        ds.notices.append(
            Finding(
                "CSV_MULTILINE_VALUE",
                Severity.INFO,
                {"count": len(multiline), "first_row": multiline[0][0]},
                ds.label,
                multiline[0][0],
            )
        )
    progress.update(1.0, "stage.reading", force=True)
    return ds


def _check_structure(
    file: str,
    header_record: int,
    raw_counts: array,
    filled: array,
    start_lines: array,
    multiline: list[tuple[int, int]],
) -> None:
    """Refuse a CSV whose records do not line up with its header.

    Policy (never guess, never silently merge or drop records):

    * every record after the header must have as many fields as the header. Empty lines are
      allowed, and so are extra *empty* trailing fields (a trailing delimiter);
    * a record with fewer fields, or with values beyond the header, means a value was split or
      shifted (unquoted delimiter or line break, missing quote) -> error with its line number;
    * a quoted value that spans several lines is accepted, unless it contains as many delimiters
      as a whole record would: that is what an unclosed quote looks like when the parser resumes
      at a later quote, swallowing whole records into one cell -> error.

    Rows above the header (report titles) are not checked; the header row itself is the reference.
    """
    if header_record < 1 or header_record > len(raw_counts):
        return
    h = header_record - 1
    expected = filled[h]
    if expected < 2:
        return  # a single-column file has no structure to check
    allowed_raw = max(raw_counts[h], expected)
    for i in range(h + 1, len(raw_counts)):
        width = filled[i]
        if width == 0:
            continue  # empty line
        if raw_counts[i] < expected or width > allowed_raw:
            raise FileImportError(
                "err.csv_field_count",
                file=file,
                row=start_lines[i],
                expected=expected,
                found=raw_counts[i] if raw_counts[i] < expected else width,
            )
    threshold = max(2, expected - 1)
    for record, delims in multiline:
        if record > header_record and delims >= threshold:
            raise FileImportError("err.csv_merged_records", file=file, row=start_lines[record - 1])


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
