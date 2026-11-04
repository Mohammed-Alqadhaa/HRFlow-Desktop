"""Multi-file merging (Feature 13).

Columns from different files are aligned by name (case, spacing and Arabic letter
variants ignored) and by known HR column roles, then the user may correct the
alignment. All records are kept: duplicates and conflicting values are reported,
never resolved silently.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import polars as pl

from hrflow.core.errors import ConfigError
from hrflow.core.helpers import key_expr, key_missing_expr
from hrflow.core.models import ROW_COL, Dataset, Finding, InputSummary, OutputTable, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.core.roles import ROLE_SYNONYMS, match_score
from hrflow.utils.text import normalize_header

SOURCE_COL = "Source file"
SOURCE_ROW_COL = "Source row"

Alignment = dict[tuple[int, str], str | None]


@dataclass
class MergeConfig:
    alignment: Alignment | None = None
    key_columns: list[str] = field(default_factory=list)
    add_source_column: bool = True
    add_source_row: bool = True


def _group_of(header: str) -> str:
    best_role, best = None, 0
    for role in ROLE_SYNONYMS:
        s = match_score(role, header)
        if s > best:
            best_role, best = role, s
    if best >= 90 and best_role:
        return "role:" + best_role
    return "h:" + normalize_header(header)


def auto_align(datasets: list[Dataset]) -> Alignment:
    """Propose a target column name for every source column."""
    target_of_group: dict[str, str] = {}
    used_targets: set[str] = set()
    result: Alignment = {}
    for i, ds in enumerate(datasets):
        used_in_file: set[str] = set()
        for col in ds.columns:
            group = _group_of(col)
            if group in used_in_file:  # two columns of one file map to the same meaning
                group = "h:" + normalize_header(col)
            if group in used_in_file:
                group = f"x:{i}:{col}"
            used_in_file.add(group)
            if group not in target_of_group:
                name = col
                while name.casefold() in {t.casefold() for t in used_targets}:
                    name = f"{name} ({i + 1})"
                target_of_group[group] = name
                used_targets.add(name)
            result[(i, col)] = target_of_group[group]
    return result


def merge_datasets(
    datasets: list[Dataset], cfg: MergeConfig, progress: Progress = NULL_PROGRESS
) -> TaskResult:
    if len(datasets) < 2:
        raise ConfigError("err.merge_needs_two")
    alignment = cfg.alignment or auto_align(datasets)
    res = TaskResult("merge", inputs=[InputSummary.of(d) for d in datasets])
    F = res.findings

    targets: list[str] = []
    for i, ds in enumerate(datasets):
        for col in ds.columns:
            t = alignment.get((i, col))
            if t and t not in targets:
                targets.append(t)
    for k in cfg.key_columns:
        if k not in targets:
            raise ConfigError("err.columns_missing", columns=k)

    frames: list[pl.DataFrame] = []
    align_rows: list[list] = []
    for i, ds in enumerate(datasets):
        progress.update(i / len(datasets) * 0.6, "stage.merging")
        exprs: list[pl.Expr] = []
        seen: set[str] = set()
        for col in ds.columns:
            t = alignment.get((i, col))
            align_rows.append([ds.label, col, t or ""])
            if not t:
                F.append(
                    Finding("MERGE_COLUMN_EXCLUDED", Severity.WARNING, {"column": col}, ds.label, column=col)
                )
                continue
            if t in seen:
                raise ConfigError("err.merge_duplicate_target", file=ds.label, column=t)
            seen.add(t)
            exprs.append(pl.col(col).alias(t))
        for t in targets:
            if t not in seen:
                F.append(
                    Finding(
                        "MERGE_MISSING_COLUMN",
                        Severity.INFO,
                        {"column": t, "count": ds.height},
                        ds.label,
                        column=t,
                    )
                )
        frame = ds.df.select(
            pl.lit(ds.label).alias(SOURCE_COL),
            pl.col(ROW_COL).alias(SOURCE_ROW_COL),
            *exprs,
        )
        frames.append(frame)

    merged = pl.concat(frames, how="diagonal")
    merged = merged.select([SOURCE_COL, SOURCE_ROW_COL, *targets])
    total_in = sum(d.height for d in datasets)
    if merged.height != total_in:  # pragma: no cover - defensive integrity check
        raise RuntimeError("row count mismatch after merge")
    progress.update(0.7, "stage.merging")

    dup_table = pl.DataFrame()
    if cfg.key_columns:
        keyed = merged.with_row_index("__i").with_columns(key_expr(cfg.key_columns))
        missing = keyed.filter(key_missing_expr(cfg.key_columns))
        for rec in missing.select(SOURCE_COL, SOURCE_ROW_COL).iter_rows():
            F.append(
                Finding(
                    "MISSING_KEY", Severity.ERROR, {"columns": ", ".join(cfg.key_columns)}, rec[0], rec[1]
                )
            )
        keyed = keyed.filter(~key_missing_expr(cfg.key_columns))
        keyed = keyed.with_columns(pl.len().over("__key__").alias("__n"))
        dups = keyed.filter(pl.col("__n") > 1).sort(["__key__", "__i"])
        others = [t for t in targets if t not in cfg.key_columns]
        for key, grp in dups.group_by("__key__", maintain_order=True):
            k = key[0] if isinstance(key, tuple) else key
            sources = sorted(set(grp[SOURCE_COL].to_list()))
            conflict_cols = [
                c
                for c in others
                if grp.select(pl.col(c).str.strip_chars().drop_nulls().n_unique()).item() > 1
            ]
            for rec in grp.select(SOURCE_COL, SOURCE_ROW_COL).iter_rows():
                F.append(
                    Finding(
                        "MERGE_DUPLICATE",
                        Severity.REVIEW,
                        {"count": grp.height, "files": ", ".join(sources)},
                        rec[0],
                        rec[1],
                        key=str(k),
                    )
                )
            if conflict_cols:
                F.append(
                    Finding(
                        "MERGE_CONFLICT",
                        Severity.REVIEW,
                        {"columns": ", ".join(conflict_cols), "files": ", ".join(sources)},
                        "",
                        key=str(k),
                    )
                )
        dup_table = dups.select(
            pl.col("__key__").alias(" + ".join(cfg.key_columns)), SOURCE_COL, SOURCE_ROW_COL, *others
        )
    progress.update(0.9, "stage.merging")

    out = merged
    if not cfg.add_source_column:
        out = out.drop(SOURCE_COL)
    if not cfg.add_source_row:
        out = out.drop(SOURCE_ROW_COL)
    res.outputs = [
        OutputTable("out.merged_data", out, primary=True, user_data=True),
        OutputTable(
            "out.column_alignment",
            pl.DataFrame(
                align_rows,
                schema={"file": pl.String, "source_column": pl.String, "target_column": pl.String},
                orient="row",
            ),
        ),
    ]
    if dup_table.height:
        res.outputs.append(OutputTable("out.duplicates", dup_table, user_data=True))
    dup_rows = sum(1 for f in F if f.code == "MERGE_DUPLICATE")
    res.stats = {
        "input_records": total_in,
        "output_records": merged.height,
        "valid_records": merged.height - dup_rows,
        "invalid_records": sum(1 for f in F if f.code == "MISSING_KEY"),
        "duplicate_candidates": dup_rows,
        "missing_values": sum(f.params.get("count", 0) for f in F if f.code == "MERGE_MISSING_COLUMN"),
        "proposed_changes": 0,
        "unresolved": sum(1 for f in F if f.severity in (Severity.ERROR, Severity.REVIEW)),
    }
    res.extra_stats = [
        ("stat.files", len(datasets)),
        ("stat.columns", len(targets)),
        ("stat.conflicts", sum(1 for f in F if f.code == "MERGE_CONFLICT")),
    ]
    res.rules = [
        ("rule.key_columns", ", ".join(cfg.key_columns) or "-"),
        ("rule.add_source_column", cfg.add_source_column),
        ("rule.alignment", "auto" if cfg.alignment is None else "manual"),
    ]
    progress.update(1.0, "stage.merging", force=True)
    return res
