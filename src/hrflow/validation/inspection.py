"""File inspection (Feature 1): structure, types and common data problems."""

from __future__ import annotations

import polars as pl

from hrflow.core.helpers import blank, duplicate_groups, empty_row_mask, findings_from_rows
from hrflow.core.models import ROW_COL, Dataset, Finding, InputSummary, OutputTable, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.core.roles import auto_map
from hrflow.validation import inference as I
from hrflow.validation import values as V

MAX_FINDINGS_PER_COLUMN = 5000


def inspect_dataset(
    ds: Dataset, progress: Progress = NULL_PROGRESS, id_column: str | None = None
) -> TaskResult:
    res = TaskResult("inspect", inputs=[InputSummary.of(ds)])
    res.findings.extend(ds.notices)
    df = ds.df
    cols = ds.columns
    label = ds.label

    if ds.height == 0:
        res.findings.append(Finding("INSPECT_NO_ROWS", Severity.ERROR, {}, label))

    # Empty rows
    empty = empty_row_mask(df, cols)
    empty_rows = df.filter(empty)
    res.findings += findings_from_rows(empty_rows, "EMPTY_ROW", Severity.INFO, label)
    progress.update(0.1, "stage.inspecting")

    # Exact duplicate rows (ignoring empty rows)
    non_empty = df.filter(~empty)
    if cols and non_empty.height:
        dup = non_empty.with_columns(
            pl.len().over(cols).alias("__n__"), pl.col(ROW_COL).min().over(cols).alias("__first__")
        )
        dup = dup.filter((pl.col("__n__") > 1) & (pl.col(ROW_COL) != pl.col("__first__")))
        res.findings += findings_from_rows(
            dup, "EXACT_DUPLICATE_ROW", Severity.REVIEW, label, param_cols={"first_row": "__first__"}
        )
    progress.update(0.25, "stage.inspecting")

    # Identifier duplicates
    if id_column is None:
        id_column = auto_map(cols, ["employee_id"]).get("employee_id")
    if id_column and id_column in cols:
        dups = duplicate_groups(df.filter(~empty), [id_column])
        dups = dups.with_columns(pl.col(ROW_COL).min().over("__key__").alias("__first__"))
        res.findings += findings_from_rows(
            dups,
            "DUPLICATE_ID",
            Severity.REVIEW,
            label,
            column=id_column,
            key_col="__key__",
            param_cols={"count": "__dup_count__", "first_row": "__first__"},
            params={"column": id_column},
        )
        missing_id = df.filter(~empty & blank(id_column))
        res.findings += findings_from_rows(
            missing_id, "MISSING_ID", Severity.ERROR, label, column=id_column, params={"column": id_column}
        )

    # Per-column profile
    profile_rows: list[list] = []
    total = max(len(cols), 1)
    for i, c in enumerate(cols):
        progress.update(0.3 + 0.65 * i / total, "stage.inspecting")
        series = df[c]
        ct = I.infer_column(series)
        missing = int(df.select(blank(c).sum()).item()) if df.height else 0
        unique = int(series.drop_nulls().n_unique()) if df.height else 0
        invalid = 0
        if ct.invalid_mask is not None:
            bad = df.filter(ct.invalid_mask)
            invalid = bad.height
            code = {
                I.INTEGER: "INVALID_NUMBER",
                I.DECIMAL: "INVALID_NUMBER",
                I.IDENTIFIER: "INVALID_IDENTIFIER",
                I.DATE: "INVALID_DATE",
                I.DATETIME: "INVALID_DATE",
                I.TIME: "INVALID_TIME",
                I.BOOLEAN: "INVALID_BOOLEAN",
            }.get(ct.type, "INVALID_VALUE")
            res.findings += findings_from_rows(
                bad.head(MAX_FINDINGS_PER_COLUMN),
                code,
                Severity.ERROR,
                label,
                column=c,
                value_col=c,
                params={"column": c, "type": ct.type},
            )
        if ct.type in (I.DATE, I.DATETIME):
            dp = V.parse_dates(series)
            if dp.ambiguous:
                n_amb = dp.count(V.AMBIGUOUS)
                res.findings.append(
                    Finding(
                        "AMBIGUOUS_DATE_FORMAT",
                        Severity.REVIEW,
                        {"column": c, "count": n_amb},
                        label,
                        column=c,
                    )
                )
            if dp.count(V.HIJRI_SUSPECT):
                res.findings.append(
                    Finding(
                        "HIJRI_SUSPECT",
                        Severity.REVIEW,
                        {"column": c, "count": dp.count(V.HIJRI_SUSPECT)},
                        label,
                        column=c,
                    )
                )
            if len([d for d in dp.detected if d != "dmy_or_mdy"]) + ("dmy_or_mdy" in dp.detected) > 1:
                res.findings.append(
                    Finding(
                        "MIXED_DATE_FORMATS",
                        Severity.REVIEW,
                        {"column": c, "formats": ", ".join(dp.detected)},
                        label,
                        column=c,
                    )
                )
            if ct.invalid_mask is not None:
                # values matching a date pattern but impossible (31/02/2024)
                pattern_ok = ~ct.invalid_mask & ~series.is_null()
                impossible = df.filter(pattern_ok & (dp.status == V.INVALID))
                res.findings += findings_from_rows(
                    impossible.head(MAX_FINDINGS_PER_COLUMN),
                    "INVALID_DATE",
                    Severity.ERROR,
                    label,
                    column=c,
                    value_col=c,
                    params={"column": c, "type": ct.type},
                )
                invalid += impossible.height
        if ct.type == I.TIME:
            tp = V.parse_times(series)
            pattern_ok = ~ct.invalid_mask if ct.invalid_mask is not None else pl.Series([True] * df.height)
            impossible = df.filter(pattern_ok & (tp.status == V.INVALID))
            res.findings += findings_from_rows(
                impossible.head(MAX_FINDINGS_PER_COLUMN),
                "INVALID_TIME",
                Severity.ERROR,
                label,
                column=c,
                value_col=c,
                params={"column": c, "type": ct.type},
            )
            invalid += impossible.height
        if ct.leading_zeros:
            res.findings.append(
                Finding("LEADING_ZEROS_PRESERVED", Severity.INFO, {"column": c}, label, column=c)
            )
        if missing and missing < df.height:
            res.findings.append(
                Finding(
                    "MISSING_VALUES",
                    Severity.INFO,
                    {"column": c, "count": missing, "total": df.height},
                    label,
                    column=c,
                )
            )
        elif df.height and missing == df.height:
            res.findings.append(Finding("EMPTY_COLUMN", Severity.INFO, {"column": c}, label, column=c))
        ws = (
            int(
                df.select((pl.col(c).is_not_null() & (pl.col(c) != pl.col(c).str.strip_chars())).sum()).item()
            )
            if df.height
            else 0
        )
        samples = [str(v) for v in series.drop_nulls().unique(maintain_order=True).head(3).to_list()]
        profile_rows.append(
            [
                c,
                ct.type,
                ct.non_empty,
                missing,
                unique,
                invalid,
                ws,
                "common.yes" if ct.leading_zeros else "",
                "; ".join(samples),
            ]
        )

    profile = pl.DataFrame(
        profile_rows,
        schema={
            "column": pl.String,
            "type": pl.String,
            "filled": pl.Int64,
            "missing": pl.Int64,
            "unique": pl.Int64,
            "invalid": pl.Int64,
            "extra_spaces": pl.Int64,
            "leading_zeros": pl.String,
            "examples": pl.String,
        },
        orient="row",
    )
    res.outputs.append(OutputTable("out.column_profile", profile, primary=True))

    total_missing = int(profile["missing"].sum()) if profile.height else 0
    rows_with_errors = {f.row for f in res.findings if f.severity == Severity.ERROR and f.row is not None}
    res.stats = {
        "input_records": ds.height,
        "output_records": ds.height,
        "valid_records": ds.height - len(rows_with_errors),
        "invalid_records": len(rows_with_errors),
        "duplicate_candidates": sum(
            1 for f in res.findings if f.code in ("EXACT_DUPLICATE_ROW", "DUPLICATE_ID")
        ),
        "missing_values": total_missing,
        "proposed_changes": 0,
        "unresolved": sum(1 for f in res.findings if f.severity in (Severity.ERROR, Severity.REVIEW)),
    }
    res.extra_stats = [
        ("stat.columns", len(cols)),
        ("stat.empty_rows", empty_rows.height),
        ("stat.header_row", ds.source.header_row),
    ]
    if ds.source.encoding:
        res.extra_stats.append(("stat.encoding", ds.source.encoding))
    res.rules = [("rule.type_threshold", f"{int(I.THRESHOLD * 100)}%"), ("rule.id_column", id_column or "-")]
    progress.update(1.0, "stage.inspecting", force=True)
    return res
