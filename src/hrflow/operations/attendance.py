"""Attendance corrections: proposed punch times applied to a copy of the attendance file, then re-checked.

* Punch log (one row per punch): an accepted missing check-out/check-in case adds one new punch row,
  copied from that employee's first punch row of the day, with the proposed time and the file's own
  word for "out"/"in". Added rows have negative row numbers so they are never confused with source rows.
* Daily layout (check-in and check-out columns): the proposed time fills the empty cell of that row.

The original punch log is never modified. The proposed output is re-checked with the same attendance
engine, so the recalculated day (worked time, lateness, overtime) is what the corrected data says.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

import polars as pl

from hrflow.app.tasks import run_task
from hrflow.attendance.auditor import DEFAULT_IN, DEFAULT_OUT
from hrflow.core.models import ROW_COL, Dataset, TaskResult
from hrflow.operations.model import Case, CaseState, Correction
from hrflow.operations.output import AppliedChange, ProposedOutput

_DATE_PART = re.compile(r"^(\d{4}-\d{1,2}-\d{1,2})([ T])")


def _token(ds: Dataset, col: str | None, wanted: tuple[str, ...], fallback: str) -> str:
    """The file's own spelling of IN / OUT (most frequent value that means it)."""
    if not col or col not in ds.columns:
        return fallback
    vals = [v for v in ds.df[col].drop_nulls().to_list() if str(v).strip().lower() in wanted]
    return Counter(vals).most_common(1)[0][0] if vals else fallback


def layout_of(mapping: dict[str, Any]) -> str:
    if mapping.get("check_in") and mapping.get("check_out") and not mapping.get("time"):
        return "daily"
    return "punch_log"


def build_attendance_output(ds: Dataset, cases: list[Case], mapping: dict[str, Any]) -> ProposedOutput:
    df = ds.df
    out = ProposedOutput(df, source_rows=df.height)
    index = {r: i for i, r in enumerate(df[ROW_COL].to_list())}
    accepted = [
        c
        for c in cases
        if c.task.startswith("attendance")
        and c.state == CaseState.ACCEPTED
        and c.correction == Correction.TIME
        and c.role == "attendance"
    ]
    if not accepted:
        return out
    layout = layout_of(mapping)
    if layout == "daily":
        updates: dict[tuple[int, str], str] = {}
        for c in accepted:
            col = mapping.get("check_out") if c.code == "MISSING_CHECK_OUT" else mapping.get("check_in")
            if not col or c.row is None or c.row not in index or col not in df.columns:
                out.problems.append(("ops.out.target_missing", {"case": c.id}))
                continue
            current = df[col][index[c.row]]
            if current not in (None, ""):
                out.problems.append(("ops.out.source_differs", {"case": c.id}))
                continue
            if (c.row, col) in updates:
                out.problems.append(("ops.out.conflict", {"case": c.id, "column": col}))
                continue
            updates[(c.row, col)] = c.proposed_value or ""
            out.changes.append(
                AppliedChange(c.id, c.row, col, c.employee_key, None, c.proposed_value, c.code)
            )
        new = df
        for col in {k[1] for k in updates}:
            rows = [r for (r, cc) in updates if cc == col]
            lookup = pl.DataFrame(
                {ROW_COL: rows, "__v__": [updates[(r, col)] for r in rows]},
                schema={ROW_COL: pl.Int64, "__v__": pl.String},
            )
            new = (
                new.join(lookup, on=ROW_COL, how="left", maintain_order="left")
                .with_columns(pl.coalesce(pl.col("__v__"), pl.col(col)).alias(col))
                .drop("__v__")
            )
        out.df = new.select(df.columns)
        return out

    time_col, dir_col, date_col = mapping.get("time"), mapping.get("direction"), mapping.get("date")
    if not time_col or time_col not in df.columns:
        for c in accepted:
            out.problems.append(("ops.out.target_missing", {"case": c.id}))
        return out
    out_word = _token(ds, dir_col, DEFAULT_OUT, "OUT")
    in_word = _token(ds, dir_col, DEFAULT_IN, "IN")
    added: list[dict[str, Any]] = []
    seen: set[tuple[str | None, str | None, str]] = set()
    for k, c in enumerate(sorted(accepted, key=lambda c: c.id), start=1):
        if c.row is None or c.row not in index or not c.date:
            out.problems.append(("ops.out.target_missing", {"case": c.id}))
            continue
        key = (c.employee_key, c.date, c.code)
        if key in seen:
            out.problems.append(("ops.out.conflict", {"case": c.id, "column": time_col}))
            continue
        seen.add(key)
        template = df.row(index[c.row], named=True)
        rec = dict(template)
        raw_time = str(template.get(time_col) or "")
        m = _DATE_PART.match(raw_time)
        if m is not None:  # timestamp column: keep the file's "date time" form
            rec[time_col] = f"{c.date}{m.group(2)}{c.proposed_value}"
        elif date_col:  # separate date column (copied from the template row) and a time-only column
            rec[time_col] = c.proposed_value
        else:
            rec[time_col] = f"{c.date} {c.proposed_value}"
        if dir_col and dir_col in rec:
            rec[dir_col] = out_word if c.code == "MISSING_CHECK_OUT" else in_word
        rec[ROW_COL] = -k
        added.append(rec)
        out.changes.append(AppliedChange(c.id, -k, time_col, c.employee_key, None, rec[time_col], c.code))
    if added:
        extra = pl.DataFrame(added, schema=df.schema)
        out.df = pl.concat([df, extra], how="vertical")
    return out


def recheck_attendance(
    service: Any, op: Any, datasets: dict[str, Dataset], output: ProposedOutput
) -> TaskResult:
    """Run the attendance engine on the corrected punch data (pure; worker thread)."""
    att = datasets["attendance"]
    corrected = Dataset(output.df, att.source, [])
    data = dict(datasets)
    data["attendance"] = corrected
    return run_task("attendance", service.inputs(op, data, "attendance"))
