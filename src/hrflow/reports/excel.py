"""Excel report writer.

* Every text cell is written with ``write_string``: text that looks like a formula
  (``=cmd|...``) is stored as text and can never execute (formula injection safe).
* Header rows are frozen, filters are enabled and column widths are sized to content.
* Arabic reports use right-to-left worksheets.
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any

import polars as pl
import xlsxwriter

from hrflow import APP_NAME, __version__
from hrflow.core.models import SEVERITY_ORDER, OutputTable, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.i18n import tr, value_text
from hrflow.reports.localize import column_title, localize_frame, localize_value, table_title
from hrflow.reports.review import build_review
from hrflow.utils.text import safe_sheet_name

EXCEL_MAX_ROWS = 1_048_576
EXCEL_MAX_CELL = 32_767
_NUMBER = re.compile(r"^-?(0|[1-9]\d*)(\.\d+)?$")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_safe_number(s: str) -> bool:
    if not _NUMBER.match(s):
        return False
    digits = len(s.replace("-", "").replace(".", "").lstrip("0"))
    return digits <= 15


class _Writer:
    def __init__(self, path: Path, lang: str, numbers: bool) -> None:
        self.wb = xlsxwriter.Workbook(
            str(path),
            {
                "strings_to_formulas": False,
                "strings_to_numbers": False,
                "strings_to_urls": False,
                "constant_memory": True,
                "default_date_format": "yyyy-mm-dd",
            },
        )
        self.lang = lang
        self.numbers = numbers
        self.used: set[str] = set()
        font = "Tahoma" if lang == "ar" else "Calibri"
        self.f_head = self.wb.add_format(
            {
                "bold": True,
                "bg_color": "#1F3A5F",
                "font_color": "#FFFFFF",
                "border": 1,
                "font_name": font,
                "text_wrap": True,
                "valign": "top",
            }
        )
        self.f_title = self.wb.add_format({"bold": True, "font_size": 16, "font_name": font})
        self.f_label = self.wb.add_format({"bold": True, "font_name": font})
        self.f_text = self.wb.add_format({"font_name": font})
        self.f_date = self.wb.add_format({"num_format": "yyyy-mm-dd", "font_name": font})
        self.f_warn = self.wb.add_format({"bold": True, "font_color": "#B00020", "font_name": font})
        self.f_ok = self.wb.add_format({"bold": True, "font_color": "#1B7F3B", "font_name": font})
        self.sev_fmt = {
            Severity.ERROR: self.wb.add_format({"font_color": "#B00020", "bold": True, "font_name": font}),
            Severity.REVIEW: self.wb.add_format({"font_color": "#9A6700", "bold": True, "font_name": font}),
            Severity.WARNING: self.wb.add_format({"font_color": "#0B5CAD", "font_name": font}),
            Severity.INFO: self.wb.add_format({"font_color": "#555555", "font_name": font}),
        }

    def sheet(self, name: str):
        ws = self.wb.add_worksheet(safe_sheet_name(name, self.used))
        if self.lang == "ar":
            ws.right_to_left()
        return ws

    def cell(self, ws, r: int, c: int, value: Any, fmt=None, convert: bool = True) -> None:
        if value is None:
            return
        if isinstance(value, bool):
            ws.write_string(r, c, value_text(value, self.lang), fmt or self.f_text)
            return
        if isinstance(value, int | float):
            ws.write_number(r, c, value, fmt or self.f_text)
            return
        if isinstance(value, dt.date):
            ws.write_datetime(r, c, dt.datetime.combine(value, dt.time()), self.f_date)
            return
        s = str(value)
        if convert and self.numbers:
            if _is_safe_number(s):
                ws.write_number(r, c, float(s), fmt or self.f_text)
                return
            if _ISO_DATE.match(s):
                try:
                    ws.write_datetime(r, c, dt.datetime.fromisoformat(s), self.f_date)
                    return
                except ValueError:
                    pass
        if len(s) > EXCEL_MAX_CELL:
            s = s[: EXCEL_MAX_CELL - 3] + "..."
        ws.write_string(r, c, s, fmt or self.f_text)

    def table(self, name: str, df: pl.DataFrame, progress: Progress | None = None) -> bool:
        """Write a frame with frozen header, filter and sized columns. Returns False if truncated."""
        ws = self.sheet(name)
        truncated = df.height > EXCEL_MAX_ROWS - 1
        if truncated:
            df = df.head(EXCEL_MAX_ROWS - 1)
        cols = df.columns
        widths = [min(max(len(str(c)) + 2, 8), 60) for c in cols]
        sample = df.head(300)
        for j, c in enumerate(cols):
            for v in sample[c].to_list():
                if v is not None:
                    widths[j] = min(max(widths[j], len(str(v)) + 2), 60)
        for j, w in enumerate(widths):
            ws.set_column(j, j, w)
        for j, c in enumerate(cols):
            ws.write_string(0, j, str(c), self.f_head)
        ws.freeze_panes(1, 0)
        if cols:
            ws.autofilter(0, 0, max(df.height, 1), len(cols) - 1)
        columns = [self._typed_column(df[c]) for c in cols]
        write_number, write_datetime, write_string = ws.write_number, ws.write_datetime, ws.write_string
        f_text, f_date = self.f_text, self.f_date
        for i in range(df.height):
            r = i + 1
            for j, (kind, values) in enumerate(columns):
                v = values[i]
                if v is None:
                    continue
                k = kind[i] if isinstance(kind, list) else kind
                if k == 1:
                    write_number(r, j, v, f_text)
                elif k == 2:
                    write_datetime(r, j, v, f_date)
                else:
                    write_string(
                        r, j, v if len(v) <= EXCEL_MAX_CELL else v[: EXCEL_MAX_CELL - 3] + "...", f_text
                    )
            if progress and r % 5000 == 0:
                progress.update(r / max(df.height, 1), "stage.exporting")
        return not truncated

    def _typed_column(self, s: pl.Series) -> tuple[int | list[int], list]:
        """Classify a column once (vectorised): 0 = text, 1 = number, 2 = date.

        Returns ``(kind, values)`` where kind is a single int for uniform columns or a
        per-row list, and values are already converted for xlsxwriter.
        """
        if s.dtype.is_numeric():
            return 1, s.cast(pl.Float64).to_list()
        if s.dtype == pl.Date:
            return 2, [None if d is None else dt.datetime.combine(d, dt.time()) for d in s.to_list()]
        text = s.cast(pl.String)
        if not self.numbers:
            return 0, text.to_list()
        digits = text.str.replace_all(r"[-.]", "").str.strip_chars_start("0").str.len_chars()
        is_num = (text.str.contains(_NUMBER.pattern) & (digits <= 15)).fill_null(False)
        as_date = text.str.to_date("%Y-%m-%d", strict=False)
        is_date = (text.str.contains(_ISO_DATE.pattern) & as_date.is_not_null()).fill_null(False)
        if not is_num.any() and not is_date.any():
            return 0, text.to_list()
        nums = text.cast(pl.Float64, strict=False).to_list()
        dates = as_date.to_list()
        strings = text.to_list()
        kinds = (is_num.cast(pl.Int8) + is_date.cast(pl.Int8) * 2).to_list()
        values = [
            nums[i] if k == 1 else (dt.datetime.combine(dates[i], dt.time()) if k == 2 else strings[i])
            for i, k in enumerate(kinds)
        ]
        return kinds, values

    def close(self) -> None:
        self.wb.close()


def _severity_label(sev: Severity, lang: str) -> str:
    return tr("sev." + sev.value, lang)


def findings_frame(result: TaskResult, lang: str, only_unresolved: bool = False) -> pl.DataFrame:
    fs = result.findings
    if only_unresolved:
        fs = [f for f in fs if f.severity in (Severity.ERROR, Severity.REVIEW)]
    fs = sorted(fs, key=lambda f: (SEVERITY_ORDER[f.severity], f.source, f.row or 0))
    return pl.DataFrame(
        {
            tr("col.severity", lang): [_severity_label(f.severity, lang) for f in fs],
            tr("col.finding", lang): [localize_value("code." + f.code, lang) for f in fs],
            tr("col.explanation", lang): [f.message(lang) for f in fs],
            tr("col.file", lang): [f.source for f in fs],
            tr("col.source_row", lang): [f.row for f in fs],
            tr("col.column", lang): [f.column for f in fs],
            tr("col.record", lang): [f.key for f in fs],
            tr("col.value", lang): [f.value for f in fs],
        },
        schema={
            tr("col.severity", lang): pl.String,
            tr("col.finding", lang): pl.String,
            tr("col.explanation", lang): pl.String,
            tr("col.file", lang): pl.String,
            tr("col.source_row", lang): pl.Int64,
            tr("col.column", lang): pl.String,
            tr("col.record", lang): pl.String,
            tr("col.value", lang): pl.String,
        },
    )


def changes_frame(result: TaskResult, lang: str) -> pl.DataFrame:
    ch = result.changes
    return pl.DataFrame(
        {
            tr("col.source_row", lang): [c.row for c in ch],
            tr("col.column", lang): [c.column for c in ch],
            tr("col.before", lang): [c.old for c in ch],
            tr("col.after", lang): [c.new for c in ch],
            tr("col.change_type", lang): [tr("kind." + c.kind, lang) for c in ch],
            tr("col.rule", lang): [tr("code." + c.rule, lang) for c in ch],
        },
        schema={
            tr("col.source_row", lang): pl.Int64,
            tr("col.column", lang): pl.String,
            tr("col.before", lang): pl.String,
            tr("col.after", lang): pl.String,
            tr("col.change_type", lang): pl.String,
            tr("col.rule", lang): pl.String,
        },
    )


def output_frame(o: OutputTable, lang: str) -> pl.DataFrame:
    return o.df if o.user_data else localize_frame(o.df, lang)


def write_excel(
    path: Path,
    result: TaskResult,
    lang: str = "en",
    tables: list[str] | None = None,
    numbers_as_numbers: bool = True,
    progress: Progress = NULL_PROGRESS,
    generated: dt.datetime | None = None,
) -> None:
    """Write the full report. ``tables`` limits which output tables are included (keys)."""
    generated = generated or dt.datetime.now()
    w = _Writer(path, lang, numbers_as_numbers)
    review = build_review(result)
    truncated: list[str] = []

    ws = w.sheet(tr("sheet.summary", lang))
    ws.set_column(0, 0, 38)
    ws.set_column(1, 1, 70)
    r = 0
    ws.write_string(r, 0, tr("task." + result.task, lang), w.f_title)
    r += 2

    def kv(label: str, value: Any, fmt=None) -> None:
        nonlocal r
        ws.write_string(r, 0, label, w.f_label)
        w.cell(
            ws, r, 1, value if not isinstance(value, bool) else value_text(value, lang), fmt, convert=False
        )
        r += 1

    kv(tr("rep.generated", lang), generated.strftime("%Y-%m-%d %H:%M"))
    kv(tr("rep.application", lang), f"{APP_NAME} {__version__}")
    status_fmt = w.f_ok if review.export_status == "export.clean" else w.f_warn
    kv(tr("rep.export_status", lang), tr(review.export_status, lang), status_fmt)
    r += 1
    ws.write_string(r, 0, tr("rep.input_files", lang), w.f_label)
    r += 1
    for inp in result.inputs:
        kv(
            tr("role." + inp.role, lang) if inp.role else tr("rep.file", lang),
            f"{inp.label} - {inp.rows} {tr('rep.rows', lang)}, {inp.columns} {tr('rep.columns', lang)}",
        )
    r += 1
    ws.write_string(r, 0, tr("rep.key_figures", lang), w.f_label)
    r += 1
    for k in (
        "input_records",
        "output_records",
        "valid_records",
        "invalid_records",
        "duplicate_candidates",
        "missing_values",
        "proposed_changes",
        "unresolved",
    ):
        if k in result.stats:
            kv(tr("stat." + k, lang), result.stats[k])
    for k, v in result.extra_stats:
        kv(localize_value(k, lang) or k, v)
    kv(tr("sev.error", lang), review.errors)
    kv(tr("sev.review", lang), review.reviews)
    kv(tr("sev.warning", lang), review.warnings)
    kv(tr("sev.info", lang), review.infos)
    r += 1
    ws.write_string(r, 0, tr("rep.rules", lang), w.f_label)
    r += 1
    for k, v in result.rules:
        kv(tr(k, lang), localize_value(v, lang) if isinstance(v, str) else v)
    if result.notes or review.warnings_text:
        r += 1
        ws.write_string(r, 0, tr("rep.notes", lang), w.f_label)
        r += 1
        for n in [*review.warnings_text, *result.notes]:
            ws.write_string(r, 0, tr(n, lang, errors=review.errors, reviews=review.reviews), w.f_text)
            r += 1
    progress.update(0.05, "stage.exporting")

    if not w.table(tr("sheet.unresolved", lang), findings_frame(result, lang, only_unresolved=True)):
        truncated.append("unresolved")
    if not w.table(tr("sheet.findings", lang), findings_frame(result, lang)):
        truncated.append("findings")
    if result.changes:
        w.table(tr("sheet.changes", lang), changes_frame(result, lang))
    outs = [o for o in result.outputs if tables is None or o.key in tables]
    for i, o in enumerate(outs):
        sub = progress.sub(0.1 + 0.85 * i / max(len(outs), 1), 0.1 + 0.85 * (i + 1) / max(len(outs), 1))
        if not w.table(table_title(o.key, lang), output_frame(o, lang), sub):
            truncated.append(o.key)
    w.close()
    if truncated:
        result.notes.append("note.excel_truncated")
    progress.update(1.0, "stage.exporting", force=True)


__all__ = ["changes_frame", "column_title", "findings_frame", "output_frame", "write_excel"]
