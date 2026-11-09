"""Proposed output datasets built from the imported source plus *accepted* corrections only.

The source dataset in memory is never modified: a new frame is built. Each applied change and each
excluded record is traced to the case that authorised it, and the record count is reconciled
(source records - accepted exclusions = output records). Anything else is a blocking problem.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import polars as pl

from hrflow.core.models import ROW_COL, Dataset
from hrflow.operations.model import Case, CaseState, Correction


@dataclass
class AppliedChange:
    case_id: str
    row: int
    column: str
    employee: str | None
    old: str | None
    new: str | None
    code: str


@dataclass
class Excluded:
    case_id: str
    row: int
    employee: str | None
    code: str


@dataclass
class ProposedOutput:
    df: pl.DataFrame  # source columns + ROW_COL (source row numbers)
    changes: list[AppliedChange] = field(default_factory=list)
    excluded: list[Excluded] = field(default_factory=list)
    problems: list[tuple[str, dict]] = field(default_factory=list)  # (message key, params) - blocking
    source_rows: int = 0

    @property
    def output_rows(self) -> int:
        return self.df.height

    def added_rows(self) -> int:
        """Records added by accepted cases (attendance: a proposed punch); they have negative row numbers."""
        return len({ch.row for ch in self.changes if ch.row < 0})

    @property
    def reconciled(self) -> bool:
        excluded = len({e.row for e in self.excluded})
        return not self.problems and self.source_rows - excluded + self.added_rows() == self.output_rows

    def export_frame(self) -> pl.DataFrame:
        return self.df.drop(ROW_COL)


def build_payroll_output(current: Dataset, cases: list[Case]) -> ProposedOutput:
    """Apply accepted payroll corrections to a copy of the current payroll."""
    df = current.df
    src_rows = df[ROW_COL].to_list()
    index = {r: i for i, r in enumerate(src_rows)}
    out = ProposedOutput(df, source_rows=df.height)
    updates: dict[str, dict[int, str | None]] = {}
    drop: set[int] = set()
    for c in cases:
        if not c.task.startswith("payroll") or c.state != CaseState.ACCEPTED or c.role != "current":
            continue
        if c.correction == Correction.VALUE:
            if c.row is None or c.column is None or c.row not in index or c.column not in df.columns:
                out.problems.append(("ops.out.target_missing", {"case": c.id}))
                continue
            current_value = df[c.column][index[c.row]]
            if (current_value or "") != (c.original_value or ""):
                out.problems.append(("ops.out.source_differs", {"case": c.id}))
                continue
            per_row = updates.setdefault(c.column, {})
            if c.row in per_row and per_row[c.row] != c.proposed_value:
                out.problems.append(("ops.out.conflict", {"case": c.id, "column": c.column}))
                continue
            per_row[c.row] = c.proposed_value
            out.changes.append(
                AppliedChange(c.id, c.row, c.column, c.employee_key, current_value, c.proposed_value, c.code)
            )
        elif c.correction == Correction.RETAIN:
            if c.retain_row is None or c.retain_row not in c.rows:
                out.problems.append(("ops.out.no_retained", {"case": c.id}))
                continue
            for r in c.rows:
                if r != c.retain_row:
                    if r not in index:
                        out.problems.append(("ops.out.target_missing", {"case": c.id}))
                        continue
                    drop.add(r)
                    out.excluded.append(Excluded(c.id, r, c.employee_key, c.code))
        elif c.correction == Correction.EXCLUDE:
            if c.row is None or c.row not in index:
                out.problems.append(("ops.out.target_missing", {"case": c.id}))
                continue
            drop.add(c.row)
            out.excluded.append(Excluded(c.id, c.row, c.employee_key, c.code))
    # a record that is both changed and excluded is contradictory
    changed_rows = {ch.row for ch in out.changes}
    for r in sorted(changed_rows & drop):
        out.problems.append(("ops.out.changed_and_excluded", {"row": r}))
    exprs: list[tuple[str, pl.DataFrame]] = []
    for col_name, by_row in updates.items():
        rows = list(by_row)
        vals = [by_row[r] for r in rows]
        lookup = pl.DataFrame({ROW_COL: rows, "__v__": vals}, schema={ROW_COL: pl.Int64, "__v__": pl.String})
        exprs.append((col_name, lookup))
    new = df
    for col, lookup in exprs:
        new = (
            new.join(lookup, on=ROW_COL, how="left", maintain_order="left")
            # proposed values are validated non-empty, so a null here means "not changed"
            .with_columns(pl.coalesce(pl.col("__v__"), pl.col(col)).alias(col))
            .drop("__v__")
        )
    if drop:
        new = new.filter(~pl.col(ROW_COL).is_in(sorted(drop)))
    out.df = new.select(df.columns)
    return out


def proposed_dataset(current: Dataset, output: ProposedOutput) -> Dataset:
    """The proposed output as a dataset (same source info) so the engines can re-check it."""
    return Dataset(output.df, current.source, [])
