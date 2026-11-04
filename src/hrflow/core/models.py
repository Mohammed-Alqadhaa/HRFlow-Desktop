"""Shared data structures used by every processing module.

Design rules:
* Imported cell values are kept as text (``pl.String``) so that identifiers keep
  leading zeros and nothing is converted silently. Typed interpretation (dates,
  numbers, times) happens in explicit, reported parsing steps.
* Every dataset carries ``ROW_COL`` - the row number in the original file - so any
  finding can be traced back to its source record.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import polars as pl

ROW_COL = "__row__"
"""Name of the hidden column holding the 1-based row number in the source file."""


class Severity(StrEnum):
    ERROR = "error"
    """Definite error: the data is impossible or invalid (e.g. end date before start date)."""
    REVIEW = "review"
    """Possible anomaly or unresolved exception that a person must review."""
    WARNING = "warning"
    """Result of a configurable business rule (late arrival, contract expiring soon...)."""
    INFO = "info"
    """Informational: a safe change that was applied or a neutral observation."""


SEVERITY_ORDER = {Severity.ERROR: 0, Severity.REVIEW: 1, Severity.WARNING: 2, Severity.INFO: 3}


@dataclass(frozen=True, slots=True)
class SourceInfo:
    path: str
    sheet: str | None
    file_type: str
    encoding: str | None = None
    delimiter: str | None = None
    header_row: int = 1
    size_bytes: int = 0

    @property
    def file_name(self) -> str:
        return Path(self.path).name

    @property
    def label(self) -> str:
        if self.sheet and self.file_type in ("xlsx", "xlsm", "xls"):
            return f"{self.file_name} [{self.sheet}]"
        return self.file_name


@dataclass(slots=True)
class Finding:
    code: str
    severity: Severity
    params: dict[str, Any] = field(default_factory=dict)
    source: str = ""
    row: int | None = None
    column: str | None = None
    key: str | None = None
    value: str | None = None

    def message(self, lang: str | None = None) -> str:
        from hrflow.i18n import finding_message

        return finding_message(self.code, self.params, lang)


@dataclass(slots=True)
class Change:
    """A proposed or applied modification to a single cell or row."""

    row: int
    column: str
    old: str | None
    new: str | None
    kind: str  # "safe" | "review" | "removed"
    rule: str
    source: str = ""


@dataclass
class Dataset:
    df: pl.DataFrame
    source: SourceInfo
    notices: list[Finding] = field(default_factory=list)

    @property
    def columns(self) -> list[str]:
        return [c for c in self.df.columns if c != ROW_COL]

    @property
    def height(self) -> int:
        return self.df.height

    @property
    def label(self) -> str:
        return self.source.label

    def data_only(self) -> pl.DataFrame:
        return self.df.select(self.columns)


@dataclass(frozen=True, slots=True)
class InputSummary:
    label: str
    path: str
    sheet: str | None
    rows: int
    columns: int
    role: str = ""

    @staticmethod
    def of(ds: Dataset, role: str = "") -> InputSummary:
        return InputSummary(ds.label, ds.source.path, ds.source.sheet, ds.height, len(ds.columns), role)


@dataclass
class OutputTable:
    key: str
    """Message key for the table/worksheet title."""
    df: pl.DataFrame
    primary: bool = False
    """The primary output is the processed dataset (e.g. the cleaned file)."""
    user_data: bool = False
    """Holds the user's own columns: headers and values are exported exactly as they are."""


STAT_KEYS = (
    "input_records",
    "output_records",
    "valid_records",
    "invalid_records",
    "duplicate_candidates",
    "missing_values",
    "proposed_changes",
    "unresolved",
)


@dataclass
class TaskResult:
    task: str
    inputs: list[InputSummary] = field(default_factory=list)
    rules: list[tuple[str, Any]] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)
    outputs: list[OutputTable] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)
    extra_stats: list[tuple[str, Any]] = field(default_factory=list)
    complete: bool = True
    notes: list[str] = field(default_factory=list)

    def count(self, severity: Severity) -> int:
        return sum(1 for f in self.findings if f.severity == severity)

    def findings_by_code(self, code: str) -> list[Finding]:
        return [f for f in self.findings if f.code == code]

    def output(self, key: str) -> pl.DataFrame | None:
        for o in self.outputs:
            if o.key == key:
                return o.df
        return None

    def primary_output(self) -> OutputTable | None:
        for o in self.outputs:
            if o.primary:
                return o
        return self.outputs[0] if self.outputs else None


def text_frame(columns: list[str], rows: list[list[Any]] | None = None) -> pl.DataFrame:
    """Build a DataFrame whose columns are all text (used for report tables)."""
    rows = rows or []
    data = {c: [None if r[i] is None else str(r[i]) for r in rows] for i, c in enumerate(columns)}
    return pl.DataFrame(data, schema={c: pl.String for c in columns})
