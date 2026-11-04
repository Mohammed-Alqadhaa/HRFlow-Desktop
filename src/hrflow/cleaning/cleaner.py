"""Employee data cleaning (Feature 2).

Every modification is recorded as a :class:`Change` and classified:

* ``safe``    - formatting only, meaning unchanged (whitespace, digit forms,
                unambiguous date/time/number formats, configured department names).
                Applied to the output.
* ``review``  - a suggestion that may change meaning. **Not applied**; listed for a person.
* ``removed`` - a row left out of the output. Only entirely empty rows (option) and,
                when the user explicitly opts in, exact duplicate rows.

Problems that cannot be fixed safely (missing employee IDs, invalid dates...) are
reported as unresolved errors and the cell is left as it was.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import polars as pl

from hrflow.core.errors import ConfigError
from hrflow.core.helpers import blank, duplicate_groups, empty_row_mask, findings_from_rows
from hrflow.core.models import (
    ROW_COL,
    Change,
    Dataset,
    Finding,
    InputSummary,
    OutputTable,
    Severity,
    TaskResult,
)
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.utils.text import DIGIT_FROM, DIGIT_TO, collapse_ws
from hrflow.validation import values as V

MAX_CHANGES_RECORDED = 500_000


@dataclass
class CleaningConfig:
    remove_empty_rows: bool = True
    trim_whitespace: bool = True
    normalize_digits: bool = True
    date_columns: list[str] = field(default_factory=list)
    date_format: str = "auto"
    time_columns: list[str] = field(default_factory=list)
    numeric_columns: list[str] = field(default_factory=list)
    id_column: str | None = None
    name_column: str | None = None
    department_column: str | None = None
    department_map: dict[str, str] = field(default_factory=dict)
    sort_by: list[str] = field(default_factory=list)
    sort_descending: bool = False
    remove_exact_duplicates: bool = False
    include_source_row: bool = True


def parse_mapping(text: str | None) -> dict[str, str]:
    """Parse ``variant = canonical`` lines (also accepts ``=>``)."""
    mapping: dict[str, str] = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        sep = "=>" if "=>" in line else "="
        if sep not in line:
            raise ConfigError("err.mapping_syntax", line=line)
        variant, canonical = (p.strip() for p in line.split(sep, 1))
        if not variant or not canonical:
            raise ConfigError("err.mapping_syntax", line=line)
        mapping[_dept_key(variant)] = canonical
    return mapping


def _dept_key(value: str) -> str:
    return collapse_ws(value).casefold()


class _Recorder:
    def __init__(self, label: str) -> None:
        self.changes: list[Change] = []
        self.label = label
        self.truncated = False

    def record(self, df: pl.DataFrame, col: str, old: str, new: str, kind: str, rule: str) -> None:
        if len(self.changes) >= MAX_CHANGES_RECORDED:
            self.truncated = True
            return
        for r, o, n in df.select(ROW_COL, old, new).iter_rows():
            self.changes.append(Change(r, col, o, n, kind, rule, self.label))


def clean(ds: Dataset, cfg: CleaningConfig, progress: Progress = NULL_PROGRESS) -> TaskResult:
    cols = ds.columns
    wanted = [
        *cfg.date_columns,
        *cfg.time_columns,
        *cfg.numeric_columns,
        *cfg.sort_by,
        cfg.id_column,
        cfg.name_column,
        cfg.department_column,
    ]
    missing = [c for c in wanted if c and c not in cols]
    if missing:
        raise ConfigError("err.columns_missing", columns=", ".join(missing))

    label = ds.label
    res = TaskResult("clean", inputs=[InputSummary.of(ds)])
    rec = _Recorder(label)
    F = res.findings
    df = ds.df

    # 1. whitespace
    if cfg.trim_whitespace:
        for i, c in enumerate(cols):
            new = pl.col(c).str.replace_all(" ", " ").str.replace_all(r"\s+", " ").str.strip_chars()
            new = pl.when(new == "").then(None).otherwise(new)
            tmp = df.with_columns(new.alias("__new"))
            changed = tmp.filter(
                pl.col(c).is_not_null() & (pl.col("__new").is_null() | (pl.col("__new") != pl.col(c)))
            )
            if changed.height:
                rec.record(changed, c, c, "__new", "safe", "CLEAN_WHITESPACE")
                df = tmp.with_columns(pl.col("__new").alias(c)).drop("__new")
            progress.update(0.25 * (i + 1) / max(len(cols), 1), "stage.cleaning")

    # 2. digit normalisation in typed columns (Arabic-Indic -> ASCII)
    typed = list(
        dict.fromkeys(
            [
                *cfg.date_columns,
                *cfg.time_columns,
                *cfg.numeric_columns,
                *([cfg.id_column] if cfg.id_column else []),
            ]
        )
    )
    if cfg.normalize_digits:
        for c in typed:
            tmp = df.with_columns(pl.col(c).str.replace_many(DIGIT_FROM, DIGIT_TO).alias("__new"))
            changed = tmp.filter(pl.col("__new") != pl.col(c))
            if changed.height:
                rec.record(changed, c, c, "__new", "safe", "CLEAN_DIGITS")
                df = tmp.with_columns(pl.col("__new").alias(c)).drop("__new")
    progress.update(0.3, "stage.cleaning")

    # 3. dates -> ISO
    for c in cfg.date_columns:
        p = V.parse_dates(df[c], cfg.date_format)
        tmp = df.with_columns(p.dates.dt.strftime("%Y-%m-%d").alias("__new"), p.status.alias("__st"))
        ok = tmp.filter((pl.col("__st") == V.OK) & (pl.col("__new") != pl.col(c)))
        if ok.height:
            rec.record(ok, c, c, "__new", "safe", "CLEAN_DATE_FORMAT")
            df = df.with_columns(
                pl.when(tmp["__st"] == V.OK).then(tmp["__new"]).otherwise(pl.col(c)).alias(c)
            )
        for status, code, sev in (
            (V.INVALID, "INVALID_DATE", Severity.ERROR),
            (V.AMBIGUOUS, "AMBIGUOUS_DATE", Severity.REVIEW),
            (V.HIJRI_SUSPECT, "HIJRI_SUSPECT_VALUE", Severity.REVIEW),
        ):
            bad = tmp.filter(pl.col("__st") == status)
            F += findings_from_rows(bad, code, sev, label, c, cfg.id_column, c, params={"column": c})
        if len(p.detected) > 1:
            F.append(
                Finding(
                    "MIXED_DATE_FORMATS",
                    Severity.REVIEW,
                    {"column": c, "formats": ", ".join(p.detected)},
                    label,
                    column=c,
                )
            )
    progress.update(0.45, "stage.cleaning")

    # 4. times -> HH:MM (HH:MM:SS when seconds are present)
    for c in cfg.time_columns:
        tp = V.parse_times(df[c])
        secs = tp.seconds if tp.seconds is not None else pl.Series([0] * df.height)
        fmt = (
            pl.DataFrame({"m": tp.minutes, "s": secs})
            .select(
                pl.when(pl.col("m").is_null())
                .then(None)
                .when(pl.col("s") > 0)
                .then(
                    pl.format(
                        "{}:{}:{}",
                        (pl.col("m") // 60).cast(pl.String).str.zfill(2),
                        (pl.col("m") % 60).cast(pl.String).str.zfill(2),
                        pl.col("s").cast(pl.String).str.zfill(2),
                    )
                )
                .otherwise(
                    pl.format(
                        "{}:{}",
                        (pl.col("m") // 60).cast(pl.String).str.zfill(2),
                        (pl.col("m") % 60).cast(pl.String).str.zfill(2),
                    )
                )
                .alias("__new")
            )
            .to_series()
        )
        # Values carrying a date part (2024-01-05 08:00) are left unchanged: only pure times are reformatted.
        pure = df[c].str.contains(r"^\s*\d{1,2}:\d{2}").fill_null(False)
        tmp = df.with_columns(fmt.alias("__new"), tp.status.alias("__st"), pure.alias("__pure"))
        ok = tmp.filter((pl.col("__st") == V.OK) & pl.col("__pure") & (pl.col("__new") != pl.col(c)))
        if ok.height:
            rec.record(ok, c, c, "__new", "safe", "CLEAN_TIME_FORMAT")
            df = df.with_columns(
                pl.when((tmp["__st"] == V.OK) & tmp["__pure"])
                .then(tmp["__new"])
                .otherwise(pl.col(c))
                .alias(c)
            )
        bad = tmp.filter(pl.col("__st") == V.INVALID)
        F += findings_from_rows(
            bad, "INVALID_TIME", Severity.ERROR, label, c, cfg.id_column, c, params={"column": c}
        )
    progress.update(0.55, "stage.cleaning")

    # 5. numbers -> canonical (no thousands separators); invalid reported
    for c in cfg.numeric_columns:
        parsed = V.parse_numbers(df[c])
        canon = [None if d is None else format(d, "f") for d in parsed.values]
        tmp = df.with_columns(
            pl.Series("__new", canon, dtype=pl.String), pl.Series("__st", parsed.status, dtype=pl.String)
        )
        ok = tmp.filter((pl.col("__st") == V.OK) & (pl.col("__new") != pl.col(c)))
        if ok.height:
            rec.record(ok, c, c, "__new", "safe", "CLEAN_NUMBER_FORMAT")
            df = df.with_columns(
                pl.when(tmp["__st"] == V.OK).then(tmp["__new"]).otherwise(pl.col(c)).alias(c)
            )
        bad = tmp.filter(pl.col("__st") == V.INVALID)
        F += findings_from_rows(
            bad, "INVALID_NUMBER", Severity.ERROR, label, c, cfg.id_column, c, params={"column": c}
        )
    progress.update(0.6, "stage.cleaning")

    # 6. department names
    if cfg.department_column:
        _departments(df, cfg, F, label)
        if cfg.department_map:
            dc = cfg.department_column
            mapped = df[dc].map_elements(
                lambda v: cfg.department_map.get(_dept_key(v)) if v else None, return_dtype=pl.String
            )
            tmp = df.with_columns(mapped.alias("__new"))
            ch = tmp.filter(pl.col("__new").is_not_null() & (pl.col("__new") != pl.col(dc)))
            if ch.height:
                rec.record(ch, dc, dc, "__new", "safe", "CLEAN_DEPARTMENT_MAPPED")
                df = tmp.with_columns(pl.coalesce(pl.col("__new"), pl.col(dc)).alias(dc)).drop("__new")
    progress.update(0.7, "stage.cleaning")

    # 7. empty rows
    empty = empty_row_mask(df, cols)
    empty_df = df.filter(empty)
    if empty_df.height:
        if cfg.remove_empty_rows:
            for r in empty_df[ROW_COL].to_list():
                rec.changes.append(Change(r, "*", None, None, "removed", "CLEAN_EMPTY_ROW_REMOVED", label))
            df = df.filter(~empty)
        else:
            F += findings_from_rows(empty_df, "EMPTY_ROW", Severity.INFO, label)

    # 8. identifiers and duplicates (never deleted automatically)
    if cfg.id_column:
        idc = cfg.id_column
        F += findings_from_rows(
            df.filter(blank(idc)), "MISSING_ID", Severity.ERROR, label, idc, params={"column": idc}
        )
        dups = duplicate_groups(df, [idc])
        dups = dups.with_columns(pl.col(ROW_COL).min().over("__key__").alias("__first__"))
        F += findings_from_rows(
            dups,
            "DUPLICATE_ID",
            Severity.REVIEW,
            label,
            idc,
            "__key__",
            params={"column": idc},
            param_cols={"count": "__dup_count__", "first_row": "__first__"},
        )
        if cfg.name_column and dups.height:
            nc = cfg.name_column
            conflicts = dups.with_columns(
                pl.col(nc).str.to_lowercase().n_unique().over("__key__").alias("__names")
            ).filter(pl.col("__names") > 1)
            F += findings_from_rows(
                conflicts,
                "CONFLICTING_RECORD",
                Severity.REVIEW,
                label,
                nc,
                "__key__",
                nc,
                params={"id_column": idc, "column": nc},
            )
    if cfg.name_column and cfg.id_column:
        # Same person name under different IDs - possible duplicate identity.
        nc, idc = cfg.name_column, cfg.id_column
        tmp = df.filter(~blank(nc) & ~blank(idc)).with_columns(pl.col(nc).str.to_lowercase().alias("__n"))
        multi = (
            tmp.group_by("__n", maintain_order=True)
            .agg(
                pl.col(idc).str.strip_chars().unique(maintain_order=True).alias("__ids"),
                pl.col(ROW_COL).min().alias(ROW_COL),
                pl.col(nc).first().alias(nc),
            )
            .filter(pl.col("__ids").list.len() > 1)
        )
        # One finding per name (not per row): common names legitimately repeat.
        for item in multi.iter_rows(named=True):
            ids = item["__ids"]
            F.append(
                Finding(
                    "SAME_NAME_DIFFERENT_ID",
                    Severity.REVIEW,
                    {
                        "column": nc,
                        "ids": ", ".join(ids[:10]) + (" ..." if len(ids) > 10 else ""),
                        "count": len(ids),
                    },
                    label,
                    item[ROW_COL],
                    nc,
                    None,
                    item[nc],
                )
            )
    progress.update(0.8, "stage.cleaning")

    data_cols = [c for c in df.columns if c != ROW_COL]
    if data_cols and df.height:
        dup = df.with_columns(
            pl.len().over(data_cols).alias("__n"), pl.col(ROW_COL).min().over(data_cols).alias("__first__")
        )
        dup = dup.filter((pl.col("__n") > 1) & (pl.col(ROW_COL) != pl.col("__first__")))
        if cfg.remove_exact_duplicates:
            for r, first in dup.select(ROW_COL, "__first__").iter_rows():
                rec.changes.append(
                    Change(r, "*", None, str(first), "removed", "CLEAN_DUPLICATE_ROW_REMOVED", label)
                )
            df = df.filter(~pl.col(ROW_COL).is_in(dup[ROW_COL].to_list()))
        else:
            F += findings_from_rows(
                dup, "EXACT_DUPLICATE_ROW", Severity.REVIEW, label, param_cols={"first_row": "__first__"}
            )

    # 9. sort
    if cfg.sort_by:
        sort_keys: list[pl.Expr | pl.Series] = []
        for c in cfg.sort_by:
            num = V.numeric_series(df[c])
            if num.drop_nulls().len() >= 0.8 * max(df[c].drop_nulls().len(), 1) and num.drop_nulls().len():
                sort_keys.append(pl.Series("__num_" + c, num))
            sort_keys.append(pl.col(c))
        df = df.sort(sort_keys, descending=cfg.sort_descending, nulls_last=True, maintain_order=True)
        res.notes.append("note.sorted")
    progress.update(0.9, "stage.cleaning")

    if rec.truncated:
        res.notes.append("note.changes_truncated")
    res.changes = rec.changes
    out = df.rename({ROW_COL: "Source row"}) if cfg.include_source_row else df.drop(ROW_COL)
    if cfg.include_source_row:
        out = out.select(["Source row", *[c for c in out.columns if c != "Source row"]])
    res.outputs.append(OutputTable("out.cleaned_data", out, primary=True, user_data=True))

    safe = sum(1 for c in rec.changes if c.kind == "safe")
    removed = sum(1 for c in rec.changes if c.kind == "removed")
    err_rows = {f.row for f in F if f.severity == Severity.ERROR and f.row is not None}
    res.stats = {
        "input_records": ds.height,
        "output_records": out.height,
        "valid_records": out.height - len(err_rows & set(df[ROW_COL].to_list())),
        "invalid_records": len(err_rows),
        "duplicate_candidates": sum(1 for f in F if f.code in ("DUPLICATE_ID", "EXACT_DUPLICATE_ROW")),
        "missing_values": sum(1 for f in F if f.code == "MISSING_ID"),
        "proposed_changes": len(rec.changes),
        "unresolved": sum(1 for f in F if f.severity in (Severity.ERROR, Severity.REVIEW)),
    }
    res.extra_stats = [
        ("stat.safe_changes", safe),
        ("stat.rows_removed", removed),
        ("stat.review_items", sum(1 for f in F if f.severity == Severity.REVIEW)),
        ("stat.unresolved_errors", sum(1 for f in F if f.severity == Severity.ERROR)),
    ]
    res.rules = [
        ("rule.remove_empty_rows", cfg.remove_empty_rows),
        ("rule.trim_whitespace", cfg.trim_whitespace),
        ("rule.normalize_digits", cfg.normalize_digits),
        ("rule.date_columns", ", ".join(cfg.date_columns) or "-"),
        ("rule.date_format", cfg.date_format),
        ("rule.time_columns", ", ".join(cfg.time_columns) or "-"),
        ("rule.numeric_columns", ", ".join(cfg.numeric_columns) or "-"),
        ("rule.id_column", cfg.id_column or "-"),
        ("rule.department_mappings", len(cfg.department_map)),
        ("rule.sort_by", ", ".join(cfg.sort_by) or "-"),
        ("rule.remove_exact_duplicates", cfg.remove_exact_duplicates),
    ]
    changes_df = pl.DataFrame(
        {
            "source_row": [c.row for c in rec.changes],
            "column": [c.column for c in rec.changes],
            "before": [c.old for c in rec.changes],
            "after": [c.new for c in rec.changes],
            "type": [c.kind for c in rec.changes],
            "rule": [c.rule for c in rec.changes],
        },
        schema={
            "source_row": pl.Int64,
            "column": pl.String,
            "before": pl.String,
            "after": pl.String,
            "type": pl.String,
            "rule": pl.String,
        },
    )
    res.outputs.append(OutputTable("out.changes", changes_df))
    progress.update(1.0, "stage.cleaning", force=True)
    return res


def _departments(df: pl.DataFrame, cfg: CleaningConfig, F: list[Finding], label: str) -> None:
    """Suggest (never apply) merging department spellings that differ only in case/spacing."""
    dc = cfg.department_column
    assert dc is not None
    counts = (
        df.filter(pl.col(dc).is_not_null())
        .group_by(dc)
        .agg(pl.len().alias("n"), pl.col(ROW_COL).min().alias("first"))
    )
    groups: dict[str, list[tuple[str, int]]] = {}
    for value, n, _first in counts.iter_rows():
        if _dept_key(value) in cfg.department_map:
            continue
        groups.setdefault(_dept_key(value), []).append((value, n))
    for variants in groups.values():
        if len(variants) < 2:
            continue
        variants.sort(key=lambda x: (-x[1], x[0]))
        canonical = variants[0][0]
        for value, n in variants[1:]:
            F.append(
                Finding(
                    "DEPARTMENT_VARIANT",
                    Severity.REVIEW,
                    {"value": value, "suggested": canonical, "count": n},
                    label,
                    column=dc,
                    value=value,
                )
            )
