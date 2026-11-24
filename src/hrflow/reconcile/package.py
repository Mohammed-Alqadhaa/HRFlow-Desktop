"""Reconciliation deliverables: written atomically, re-opened and verified, recorded with a manifest.

What is produced (all from recorded cases and the files as imported - never from what was merely viewed):

* ``Reconciliation_Findings.xlsx`` - summary, sources, the employee presence matrix, every difference
  with the value of each source side by side;
* ``Correction_Proposals.xlsx`` - accepted, awaiting and rejected proposals, employee by employee;
* ``Action_List_<source>.xlsx`` - one list per source of what has to be done there (HRFlow sends
  nothing anywhere; a person carries the list out in the system concerned);
* ``Corrected_<source>.xlsx`` - a *copy* of a company-maintained source with accepted corrections
  applied, verified cell by cell to differ from the original only where an accepted case says so;
* ``Unresolved_Exceptions.xlsx``, ``Decision_History.csv``, ``Reconciliation_Summary.pdf`` and
  ``Package_Manifest.json`` (file hashes, input fingerprints, verification results - no employee data).

A package can be written while cases are still open: it is then marked *interim*, and nothing that is
undecided is applied or listed as an action. The original files are never modified; their fingerprints
are checked again after writing.
"""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import json
import os
import re
import secrets
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl
import xlsxwriter

from hrflow import APP_NAME, __version__
from hrflow.core.errors import HRFlowError
from hrflow.core.models import ROW_COL, Dataset
from hrflow.i18n import tr
from hrflow.operations.bridge import BridgeProfile, read_back, transform, write_output
from hrflow.operations.closing import _last_reason, _sha, _unauthorised, _xlsx
from hrflow.operations.model import Case, CaseState, Correction, Operation, Package
from hrflow.operations.output import AppliedChange, Excluded, ProposedOutput
from hrflow.operations.service import fingerprint
from hrflow.reconcile.engine import ReconResult
from hrflow.reconcile.schema import FIELDS, ID_TYPES, SourceSpec
from hrflow.reconcile.service import ReconcileService, ReconReport, source_column
from hrflow.utils.paths import sanitize_filename


class PackageError(HRFlowError):
    pass


# ---------------------------------------------------------------------------- labels
def field_label(column: str | None, lang: str | None = None) -> str:
    if not column:
        return ""
    if column.startswith("amount:"):
        return tr(f"rec.amount.{column.split(':', 1)[1]}", lang)
    if column.startswith("rule:"):
        left, right = column[5:].split("=", 1)
        parts = " + ".join(tr(f"rec.amount.{d}", lang) for d in right.split("+"))
        return f"{tr(f'rec.amount.{left}', lang)} = {parts}"
    if column in ID_TYPES:
        return tr(f"rec.id.{column}", lang)
    if column in FIELDS or column in ("identity", "identifiers"):
        return tr(f"rec.field.{column}", lang)
    return column


def conclusion_label(case: Case, lang: str | None = None) -> str:
    if case.resolution:
        return tr(f"rec.res.{case.resolution}", lang)
    if case.state == CaseState.CONFIRMED:  # "The value is right" for several cases at once says the same
        return tr("rec.res.no_change", lang)
    return ""


def case_values(case: Case, lang: str | None = None) -> dict[str, str]:
    """The value each source holds for a case, by source role (as recorded at the last run)."""
    p = case.params
    if isinstance(p.get("values"), dict):
        return {r: "" if v is None else str(v) for r, v in p["values"].items()}
    if isinstance(p.get("entries"), list):
        out: dict[str, str] = {}
        for role, label, value in p["entries"]:
            # "الراتب الأساسي + بدل السكن: 7500", not the internal key "basic+housing" (UX-27)
            words = " + ".join(tr(f"rec.amount.{d}", lang) for d in str(label).split("+"))
            text = f"{words}: {value}"
            out[role] = f"{out[role]}; {text}" if role in out else text
        return out
    if isinstance(p.get("records"), dict):
        return {
            r: " / ".join(", ".join(f"{k}: {v}" for k, v in rec.items()) for rec in recs)
            for r, recs in p["records"].items()
        }
    return {}


def values_text(case: Case, specs: dict[str, SourceSpec], lang: str | None = None) -> str:
    vals = case_values(case)
    if vals:
        return " | ".join(f"{specs[r].name if r in specs else r}: {v}" for r, v in sorted(vals.items()))
    if case.code.startswith("RECON_NOT_IN_SOURCE"):
        present = ", ".join(specs[r].name if r in specs else r for r in case.params.get("present", []))
        return tr("rec.present_in", lang, sources=present)
    if case.code == "RECON_NAME_MISMATCH":
        # the case keeps only short fingerprints of the names (never the names); say it in words
        roles = case.params.get("roles", [])
        return tr(
            "rec.names_differ", lang, sources=", ".join(specs[r].name if r in specs else r for r in roles)
        )
    return case.original_value or ""


def action_label(case: Case, lang: str | None = None) -> str:
    if case.correction == Correction.RETAIN:
        return tr("rec.act.keep_one", lang)
    if case.resolution in ("add_to_source", "remove_from_sources", "link", "separate"):
        return tr(f"rec.res.{case.resolution}", lang)
    if case.code == "RECON_MISSING_IDENTIFIER":
        return tr("rec.act.set_identifier", lang)
    if case.resolution == "source_needs_correction":
        return tr("rec.act.check_correct", lang)
    return tr("rec.act.change_value", lang)


# ---------------------------------------------------------------------------- corrected copy
def build_corrected(spec: SourceSpec, ds: Dataset, cases: list[Case]) -> ProposedOutput:
    """A copy of a company-maintained source with the accepted corrections addressed to it."""
    df = ds.df
    index = {r: i for i, r in enumerate(df[ROW_COL].to_list())}
    out = ProposedOutput(df, source_rows=df.height)
    updates: dict[str, dict[int, str | None]] = {}
    drop: set[int] = set()
    for c in cases:
        if (
            c.state != CaseState.ACCEPTED
            or c.target_role != spec.role
            or c.resolution != "internal_correction"
        ):
            continue
        if c.correction == Correction.RETAIN:
            if c.retain_row is None or c.retain_row not in c.rows:
                out.problems.append(("ops.out.no_retained", {"case": c.id}))
                continue
            for r in c.rows:
                if r == c.retain_row:
                    continue
                if r not in index:
                    out.problems.append(("ops.out.target_missing", {"case": c.id}))
                    continue
                drop.add(r)
                out.excluded.append(Excluded(c.id, r, c.employee_key, c.code))
            continue
        if c.correction != Correction.VALUE:
            continue
        at = c.params.get("at")
        row = at.get(spec.role) if isinstance(at, dict) else c.row
        column = source_column(spec, c.column)
        if row is None or column is None or row not in index or column not in df.columns:
            out.problems.append(("ops.out.target_missing", {"case": c.id}))
            continue
        current = df[column][index[row]]
        recorded = (c.params.get("values") or {}).get(spec.role) if c.params.get("values") else None
        if (current or "").strip() != (recorded or "").strip():
            out.problems.append(("ops.out.source_differs", {"case": c.id}))
            continue
        per_row = updates.setdefault(column, {})
        if row in per_row and per_row[row] != c.proposed_value:
            out.problems.append(("ops.out.conflict", {"case": c.id, "column": column}))
            continue
        per_row[row] = c.proposed_value
        out.changes.append(
            AppliedChange(c.id, row, column, c.employee_key, current, c.proposed_value, c.code)
        )
    for r in sorted({ch.row for ch in out.changes} & drop):
        out.problems.append(("ops.out.changed_and_excluded", {"row": r}))
    new = df
    for column, by_row in updates.items():
        lookup = pl.DataFrame(
            {ROW_COL: list(by_row), "__v__": list(by_row.values())},
            schema={ROW_COL: pl.Int64, "__v__": pl.String},
        )
        new = (
            new.join(lookup, on=ROW_COL, how="left", maintain_order="left")
            .with_columns(pl.coalesce(pl.col("__v__"), pl.col(column)).alias(column))
            .drop("__v__")
        )
    if drop:
        new = new.filter(~pl.col(ROW_COL).is_in(sorted(drop)))
    out.df = new.select(df.columns)
    return out


def _write_table(path: Path, columns: list[str], rows: list[tuple[Any, ...]], sheet: str = "Data") -> None:
    """A data table written as text cells only (identifiers keep leading zeros; never a formula)."""
    wb = xlsxwriter.Workbook(
        str(path),
        {
            "strings_to_formulas": False,
            "strings_to_numbers": False,
            "strings_to_urls": False,
            "constant_memory": True,
        },
    )
    ws = wb.add_worksheet(sheet[:31] or "Data")
    head = wb.add_format({"bold": True})
    text = wb.add_format({"num_format": "@"})
    for j, name in enumerate(columns):
        ws.write_string(0, j, name, head)
        ws.set_column(j, j, min(max(len(name) + 2, 10), 40), text)
    for i, row in enumerate(rows, start=1):
        for j, v in enumerate(row):
            if v is not None and v != "":
                ws.write_string(i, j, str(v), text)
    ws.freeze_panes(1, 0)
    wb.close()


def _read_rows(path: Path) -> dict[str, list[list[Any]]]:
    from python_calamine import CalamineWorkbook

    wb = CalamineWorkbook.from_path(str(path))
    try:
        return {
            name: [list(r) for r in wb.get_sheet_by_name(name).to_python(skip_empty_area=False)]
            for name in wb.sheet_names
        }
    finally:
        wb.close()


# ---------------------------------------------------------------------------- content
@dataclass
class Verification:
    ok: bool
    steps: list[tuple[str, bool, str]]


def _case_block(c: Case, store: Any, specs: dict[str, SourceSpec], lang: str) -> list[Any]:
    reason, by, at = _last_reason(store.decisions(c.id))
    target = specs[c.target_role].name if c.target_role in specs else ""
    return [
        tr(f"focus.state.{c.state}", lang),  # the review screen's words: "Decided", not "Confirmed correct"
        conclusion_label(c, lang),
        target,
        c.proposed_value or ("" if c.retain_row is None else tr("ops.keep_row", lang, row=c.retain_row)),
        c.exception_reason or reason,
        by,
        at,
        c.assignee or "",
        c.due_date or "",
    ]


_BLOCK_KEYS = (
    "state",
    "conclusion",
    "addressed_to",
    "proposed",
    "reason",
    "entered_by",
    "decided_at",
    "assignee",
    "due",
)


def _block_header(lang: str) -> list[str]:
    return [tr(f"rec.col.{k}", lang) for k in _BLOCK_KEYS]


def _proposal_row(
    c: Case, store: Any, specs: dict[str, SourceSpec], lang: str, role: str | None = None
) -> list[Any]:
    reason, by, at = _last_reason(store.decisions(c.id))
    target_role = role or c.target_role
    spec = specs.get(target_role or "")
    at_map = c.params.get("at")
    if c.correction == Correction.RETAIN:
        row: Any = ", ".join(str(r) for r in c.rows if r != c.retain_row)
        current = tr("rec.duplicate_rows", lang, rows=", ".join(str(r) for r in c.rows))
        required = "" if c.retain_row is None else tr("ops.keep_row", lang, row=c.retain_row)
    else:
        located = at_map.get(target_role) if isinstance(at_map, dict) and target_role else c.row
        row = (
            ", ".join(str(r) for r in located)
            if isinstance(located, list)
            else ("" if located is None else located)
        )
        current = case_values(c).get(target_role or "", "")
        required = c.proposed_value or ""
    return [
        c.id,
        c.employee_key or "",
        spec.name if spec else "",
        action_label(c, lang),
        field_label(c.column, lang),
        (source_column(spec, c.column) or "") if spec else "",
        row,
        current,
        required,
        reason,
        by,
        at,
    ]


_PROPOSAL_KEYS = (
    "case_id",
    "employee",
    "addressed_to",
    "action",
    "field",
    "file_column",
    "source_row",
    "current",
    "required",
    "reason",
    "entered_by",
    "decided_at",
)


def actions_for(role: str, cases: list[Case]) -> list[Case]:
    """Accepted decisions that require something to be done in the source ``role``."""
    out = []
    for c in cases:
        if c.state == CaseState.CONFIRMED and c.resolution == "source_needs_correction":
            if c.target_role == role:
                out.append(c)  # the reviewer said this source must be checked and corrected
            continue
        if c.state != CaseState.ACCEPTED:
            continue
        if c.resolution == "remove_from_sources":
            if role in c.params.get("present", []):
                out.append(c)
        elif c.target_role == role and c.resolution in (
            "internal_correction",
            "external_update",
            "add_to_source",
        ):
            out.append(c)
    return out


def _pdf(
    path: Path,
    op: Operation,
    report: ReconReport,
    specs: dict[str, SourceSpec],
    files: dict[str, Any],
    result: ReconResult,
    cases: list[Case],
    outputs: list[tuple[str, str, int | None]],
    complete: bool,
    lang: str,
    generated: dt.datetime,
) -> None:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from hrflow.reports.pdf import _fonts, shape

    regular, bold = _fonts()
    align = TA_RIGHT if lang == "ar" else TA_LEFT
    st_t = ParagraphStyle("t", fontName=bold, fontSize=16, leading=20, alignment=align, spaceAfter=4)
    st_h = ParagraphStyle(
        "h", fontName=bold, fontSize=11, leading=14, alignment=align, spaceBefore=8, spaceAfter=4,
        textColor=colors.HexColor("#2A2350"),
    )  # fmt: skip
    st_p = ParagraphStyle("p", fontName=regular, fontSize=8.5, leading=11, alignment=align)
    st_c = ParagraphStyle("c", fontName=regular, fontSize=8, leading=10, alignment=align)

    def P(text: Any, style: ParagraphStyle = st_p) -> Paragraph:
        return Paragraph(escape(shape(text)), style)

    def table(rows: list[list[Any]], widths: list[float]) -> Table:
        data = [[P(v, st_c) for v in r] for r in rows]
        if lang == "ar":
            data = [list(reversed(r)) for r in data]
            widths = list(reversed(widths))
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C9C4E0")),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEBFA")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        return t

    by_cat: dict[str, list[int]] = {}
    for c in cases:
        k = by_cat.setdefault(c.category, [0, 0])
        k[0] += 1
        k[1] += int(not c.resolved)
    st = result.stats
    story: list[Any] = [
        P(tr("rec.pdf.title", lang), st_t),
        P(f"{op.name} · {op.period_start} – {op.period_end}"),
        P(
            tr(
                "ops.pdf.generated",
                lang,
                when=generated.strftime("%Y-%m-%d %H:%M"),
                app=f"{APP_NAME} {__version__}",
            )
        ),
        P(tr("rec.pdf.final" if complete else "rec.pdf.interim", lang)),
        Spacer(1, 4),
        P(tr("rec.pdf.disclaimer", lang)),
        P(tr("rec.pdf.sources", lang), st_h),
        table(
            [[tr(f"rec.col.{k}", lang) for k in ("source", "type", "owner", "as_of", "records")]]
            + [
                [
                    s.name,
                    tr(f"rec.system.{s.system}", lang),
                    tr(f"rec.owner.{s.owner}", lang),
                    s.as_of or "—",
                    files[r].rows if r in files else "",
                ]
                for r, s in specs.items()
            ],
            [52 * mm, 44 * mm, 34 * mm, 22 * mm, 18 * mm],
        ),
        P(tr("rec.pdf.matching", lang), st_h),
        table(
            [[tr("ops.col.measure", lang), tr("ops.col.count", lang)]]
            + [
                [tr(f"rec.stat.{k}", lang), st.get(k, 0)]
                for k in (
                    "entities",
                    "in_all",
                    "in_some",
                    "single_source",
                    "identity_conflicts",
                    "duplicate_groups",
                    "no_identifier",
                    "comparisons",
                )
            ],
            [120 * mm, 50 * mm],
        ),
        P(tr("rec.pdf.cases", lang), st_h),
        table(
            [[tr("rec.col.category", lang), tr("rec.col.cases", lang), tr("rec.col.open", lang)]]
            + [[tr(cat, lang), n, o] for cat, (n, o) in sorted(by_cat.items())],
            [100 * mm, 35 * mm, 35 * mm],
        ),
        P(tr("rec.pdf.checklist", lang), st_h),
        table(
            [[tr("ops.col.check", lang), tr("ops.col.status", lang)]]
            + [[tr(f"recon.chk.{c.id}", lang), tr(f"recon.status.{c.status}", lang)] for c in report.checks]
            + [[tr("ops.chk.export_verified", lang), tr("ops.status.after_writing", lang)]],
            [120 * mm, 50 * mm],
        ),
        P(tr("ops.pdf.files", lang), st_h),
        table(
            [[tr("ops.col.file", lang), tr("ops.col.file_rows", lang)]]
            + [[n, "" if r is None else r] for n, _k, r in outputs],
            [120 * mm, 50 * mm],
        ),
    ]
    SimpleDocTemplate(
        str(path), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
        bottomMargin=14 * mm, title=tr("rec.pdf.title", lang), author=APP_NAME,
    ).build(story)  # fmt: skip


# ---------------------------------------------------------------------------- package
def generate_package(
    service: ReconcileService,
    op: Operation,
    datasets: dict[str, Dataset],
    lang: str = "en",
    entered_by: str = "",
    now: dt.datetime | None = None,
    result: ReconResult | None = None,
) -> Package:
    """Write, verify and record the reconciliation deliverables.

    Refuses while a source, a mapping or the matching run is not in order. Open cases do not block:
    the package is then *interim* and contains only what has been decided.
    """
    store = service.store
    op = store.operation(op.id)
    report = service.evaluate(op, datasets)
    if not report.hard_ok:
        raise PackageError("err.recon_not_ready", count=sum(1 for c in report.checks if c.status == "fail"))
    if result is None:
        result = service.match(op, datasets)
    complete = report.complete
    generated = now or dt.datetime.now()
    rtl = lang == "ar"
    specs = service.specs(op)
    files = store.active_files(op.id)
    cases = [c for c in service.cases_for(op) if c.state != CaseState.CLOSED]
    decisions = store.all_decisions(op.id)
    workspace = Path(op.workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    tmp = workspace / f".~hrflow-package-{secrets.token_hex(5)}"
    tmp.mkdir()
    steps: list[tuple[str, bool, str]] = []
    try:
        artifacts: list[tuple[str, str, int | None]] = []
        expect_rows: dict[str, dict[str, int]] = {}  # file -> sheet title -> data rows

        def sheet_book(name: str, kind: str, sheets: list[tuple[str, list[str], list[list[Any]]]]) -> None:
            _xlsx(tmp / name, sheets, rtl)
            expect_rows[name] = {title[:31]: len(rows) for title, _h, rows in sheets}
            artifacts.append((name, kind, sum(len(rows) for _t, _h, rows in sheets)))

        roles = list(specs)
        names = [specs[r].name for r in roles]

        # ---- findings workbook
        counts = service.case_counts(op)
        st = result.stats
        summary_rows: list[list[Any]] = [
            [tr("rec.sum.operation", lang), op.name],
            [tr("rec.sum.period", lang), f"{op.period_start} – {op.period_end}"],
            [tr("rec.sum.generated", lang), generated.strftime("%Y-%m-%d %H:%M")],
            [tr("rec.sum.status", lang), tr("rec.pdf.final" if complete else "rec.pdf.interim", lang)],
            [tr("rec.sum.sources", lang), len(specs)],
            *[
                [tr(f"rec.stat.{k}", lang), st.get(k, 0)]
                for k in (
                    "entities",
                    "in_all",
                    "in_some",
                    "single_source",
                    "identity_conflicts",
                    "duplicate_groups",
                    "no_identifier",
                    "comparisons",
                    "explained_inactive",
                    "explained_timing",
                )
            ],
            [tr("ops.k.total", lang), counts.total - counts.closed],
            [tr("ops.k.resolved", lang), counts.resolved - counts.closed],
            [tr("ops.k.open", lang), counts.open],
            [tr("rec.sum.note", lang), tr("rec.pdf.disclaimer", lang)],
        ]
        source_rows = [
            [
                r,
                s.name,
                tr(f"rec.system.{s.system}", lang),
                tr(f"rec.owner.{s.owner}", lang),
                tr(f"rec.coverage.{s.coverage}", lang),
                s.as_of or "",
                files[r].file_name,
                files[r].sheet or "",
                files[r].rows,
                files[r].sha256,
                ", ".join(f"{tr(f'rec.id.{k}', lang)}: {v}" for k, v in s.ids.items()),
                ", ".join(
                    [f"{tr(f'rec.field.{k}', lang)}: {v}" for k, v in s.fields.items()]
                    + [f"{tr(f'rec.amount.{k}', lang)}: {v}" for k, v in s.amounts.items()]
                ),
            ]
            for r, s in specs.items()
        ]
        matrix_rows = [
            [
                e.key,
                *[", ".join(str(x) for x in e.rows[r]) if r in e.rows else "—" for r in roles],
                tr(f"rec.link.{e.state}", lang),
            ]
            for e in result.entities
        ]
        kept_names = service.store.names(op.id)
        # the person first, the case reference last (review finding UX-27)
        diff_header = [
            tr(f"rec.col.{k}", lang) for k in ("employee", "name", "issue", "category", "critical", "field")
        ]
        diff_rows = []
        for c in cases:
            vals = case_values(c, lang)
            if c.code.startswith("RECON_NOT_IN_SOURCE"):
                present = set(c.params.get("present", []))
                vals = {
                    r: tr(
                        "rec.present" if r in present else ("rec.absent" if r == c.role else "rec.na"), lang
                    )
                    for r in roles
                }
            diff_rows.append(
                [
                    c.employee_key or (tr("ops.res.row", lang, row=c.row) if c.row is not None else ""),
                    kept_names.get(c.employee_key or "", ""),
                    tr(f"code.{c.code}", lang),
                    tr(c.category, lang),
                    tr("common.yes" if c.critical else "common.no", lang),
                    field_label(c.column, lang),
                    *[vals.get(r, "") for r in roles],
                    *_case_block(c, store, specs, lang),
                    c.id,
                ]
            )
        sheet_book(
            "Reconciliation_Findings.xlsx",
            "findings",
            [
                (
                    tr("rec.sheet.summary", lang),
                    [tr("ops.col.measure", lang), tr("rec.col.value", lang)],
                    summary_rows,
                ),
                (
                    tr("rec.sheet.sources", lang),
                    [
                        tr(f"rec.col.{k}", lang)
                        for k in (
                            "slot",
                            "source",
                            "type",
                            "owner",
                            "coverage",
                            "as_of",
                            "file",
                            "sheet",
                            "records",
                            "sha256",
                            "identifiers",
                            "compared_columns",
                        )
                    ],
                    source_rows,
                ),
                (
                    tr("rec.sheet.employees", lang),
                    [tr("rec.col.employee", lang), *names, tr("rec.col.link", lang)],
                    matrix_rows,
                ),
                (
                    tr("rec.sheet.differences", lang),
                    [*diff_header, *names, *_block_header(lang), tr("rec.col.case_id", lang)],
                    diff_rows,
                ),
            ],
        )

        # ---- proposals
        head = [tr(f"rec.col.{k}", lang) for k in _PROPOSAL_KEYS]
        with_proposal = [
            c for c in cases if c.correction != Correction.NONE and c.resolution not in (None, "")
        ]
        groups = {
            "accepted": [c for c in with_proposal if c.state == CaseState.ACCEPTED],
            "awaiting": [c for c in with_proposal if c.state == CaseState.PROPOSED],
            "rejected": [c for c in with_proposal if c.state == CaseState.REJECTED],
        }
        sheet_book(
            "Correction_Proposals.xlsx",
            "proposals",
            [
                (tr(f"rec.sheet.{k}", lang), head, [_proposal_row(c, store, specs, lang) for c in group])
                for k, group in groups.items()
            ],
        )

        # ---- per-source action lists (accepted decisions only)
        action_counts: dict[str, int] = {}
        for i, (role, spec) in enumerate(specs.items(), start=1):
            items = actions_for(role, cases)
            action_counts[role] = len(items)
            if not items:
                continue
            name = f"Action_List_{i}_{sanitize_filename(spec.name, 'source')[:40]}.xlsx"
            rows = [
                [n, *_proposal_row(c, store, specs, lang, role), "", ""] for n, c in enumerate(items, start=1)
            ]
            sheet_book(
                name,
                "action_list",
                [
                    (
                        tr("rec.sheet.actions", lang),
                        [
                            tr("rec.col.no", lang),
                            *head,
                            tr("rec.col.completed_on", lang),
                            tr("rec.col.reference", lang),
                        ],
                        rows,
                    )
                ],
            )

        # ---- corrected copies of company-maintained sources
        corrected: list[dict[str, Any]] = []
        for i, (role, spec) in enumerate(specs.items(), start=1):
            if spec.owner != "internal" or role not in datasets:
                continue
            out = build_corrected(spec, datasets[role], cases)
            if out.problems:
                steps.append(("ver.corrections_apply", False, f"{spec.name}: {len(out.problems)}"))
                continue
            if not out.changes and not out.excluded:
                continue
            name = f"Corrected_{i}_{sanitize_filename(spec.name, 'source')[:40]}.xlsx"
            frame = out.export_frame()
            _write_table(tmp / name, frame.columns, frame.rows())
            artifacts.append((name, "corrected_data", frame.height))
            corrected.append({"name": name, "role": role, "out": out, "frame": frame})

        # ---- optional destination layout (a Bridge profile the user supplied and validated)
        bridge_note: dict[str, Any] | None = None
        if op.profile_id:
            row = store.profile_row(op.profile_id)
            if row is not None:
                prof = BridgeProfile.from_dict(json.loads(row["definition_json"]), row["version"])
                bridge_note = {"profile": prof.name, "version": prof.version, "written": False}
                for role, spec in specs.items():
                    if spec.owner != "internal" or role not in datasets:
                        continue
                    if not set(
                        prof.source_columns or [c for col in prof.columns for c in col.sources()]
                    ) <= set(datasets[role].columns):
                        continue
                    built = next((c["out"] for c in corrected if c["role"] == role), None)
                    frame_in = built.df if built is not None else datasets[role].df
                    br = transform(frame_in, prof)
                    bridge_note.update(
                        {"source": spec.name, "blocks": len(br.blocks), "confirm": len(br.confirmations)}
                    )
                    if br.ok:
                        name = f"Destination_{sanitize_filename(prof.name, 'format')[:40]}.{prof.output}"
                        write_output(tmp / name, br, prof)
                        header, body = read_back(tmp / name, prof)
                        same = header == [c.name for c in prof.columns] and len(body) == br.output_rows
                        steps.append(("ver.destination", same, f"{len(body)}/{br.output_rows}"))
                        artifacts.append((name, "destination", br.output_rows))
                        bridge_note["written"] = True
                    break

        # ---- unresolved exceptions
        pending = [c for c in cases if not c.resolved]
        sheet_book(
            "Unresolved_Exceptions.xlsx",
            "unresolved",
            [
                (
                    tr("ops.sheet.pending", lang),
                    [
                        *[
                            tr(f"rec.col.{k}", lang)
                            for k in ("case_id", "issue", "critical", "employee", "field", "values")
                        ],
                        *_block_header(lang),
                    ],
                    [
                        [
                            c.id,
                            tr(f"code.{c.code}", lang),
                            tr("common.yes" if c.critical else "common.no", lang),
                            c.employee_key
                            or (tr("ops.res.row", lang, row=c.row) if c.row is not None else ""),
                            field_label(c.column, lang),
                            values_text(c, specs, lang),
                            *_case_block(c, store, specs, lang),
                        ]
                        for c in pending
                    ],
                )
            ],
        )

        # ---- decision history
        hist = "Decision_History.csv"
        with (tmp / hist).open("w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(
                [
                    tr(f"ops.col.{k}", lang)
                    for k in (
                        "decision_id",
                        "case_id",
                        "action",
                        "from_state",
                        "to_state",
                        "proposed",
                        "previous",
                    )
                ]
                + [tr("rec.col.conclusion", lang), tr("rec.col.addressed_to", lang)]
                + [
                    tr(f"ops.col.{k}", lang)
                    for k in ("kept_row", "reason", "entered_by", "decided_at", "version")
                ]
            )
            for d in decisions:
                w.writerow(
                    [
                        d.id,
                        d.case_id,
                        tr(f"act.{d.action}", lang),
                        tr(f"state.{d.from_state}", lang),
                        tr(f"state.{d.to_state}", lang),
                        d.proposed_value or "",
                        d.previous_proposed or "",
                        tr(f"rec.res.{d.resolution}", lang) if d.resolution else "",
                        specs[d.target_role].name if d.target_role in specs else "",
                        "" if d.retain_row is None else d.retain_row,
                        tr(d.reason, lang) if d.reason.startswith("sys.") else d.reason,
                        d.entered_by,
                        d.at,
                        d.case_version,
                    ]
                )
        artifacts.append((hist, "decision_history", len(decisions)))

        pdf_name = "Reconciliation_Summary.pdf"
        _pdf(tmp / pdf_name, op, report, specs, files, result, cases, artifacts, complete, lang, generated)
        artifacts.append((pdf_name, "summary", None))

        # ---- verification: re-open what was written and compare with what was meant
        for name, sheets in expect_rows.items():
            try:
                got = {k: max(len(v) - 1, 0) for k, v in _read_rows(tmp / name).items()}
                steps.append(
                    ("ver.file_rows", got == sheets, f"{name}: {sum(got.values())}/{sum(sheets.values())}")
                )
            except Exception as exc:
                steps.append(("ver.file_rows", False, f"{name}: {type(exc).__name__}"))
        for item in corrected:
            out, frame = item["out"], item["frame"]
            try:
                body = next(iter(_read_rows(tmp / item["name"]).values()))
                want = [[None if v == "" else v for v in r] for r in frame.rows()]
                got_rows = [
                    [None if v == "" else v for v in r] + [None] * (len(frame.columns) - len(r))
                    for r in body[1:]
                ]
                same = body[0] == frame.columns and got_rows == want
                steps.append(("ver.values", same, f"{item['name']}: {len(got_rows)}/{len(want)}"))
            except Exception as exc:
                steps.append(("ver.values", False, f"{item['name']}: {type(exc).__name__}"))
            allowed = {(ch.row, ch.column) for ch in out.changes}
            bad = _unauthorised(datasets[item["role"]].df, out.df, allowed, {x.row for x in out.excluded})
            steps.append(("ver.authorised", bad == 0, f"{item['name']}: {bad}"))
        try:
            with (tmp / hist).open(encoding="utf-8-sig", newline="") as fh:
                n = max(sum(1 for _ in csv.reader(fh)) - 1, 0)
            steps.append(("ver.file_rows", n == len(decisions), f"{hist}: {n}/{len(decisions)}"))
        except OSError as exc:
            steps.append(("ver.file_rows", False, f"{hist}: {type(exc).__name__}"))
        try:
            data = (tmp / pdf_name).read_bytes()
            pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
            steps.append(
                ("ver.pdf", data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:] and pages >= 1, str(pages))
            )
        except OSError as exc:
            steps.append(("ver.pdf", False, type(exc).__name__))
        # the recorded cases are exactly what the current files and mappings produce
        from hrflow.operations import cases as C

        role_of = {s.name: r for r, s in specs.items()}
        expected_ids = set(C.case_ids(op.id, "reconcile", result.findings, role_of))
        steps.append(
            ("ver.cases_current", expected_ids == {c.id for c in cases}, f"{len(cases)}/{len(expected_ids)}")
        )
        # the original files were only read
        untouched = True
        for sf in files.values():
            try:
                size, digest = fingerprint(sf.path)
                untouched = untouched and digest == sf.sha256 and size == sf.size
            except OSError:
                untouched = False
        steps.append(("ver.sources_untouched", untouched, str(len(files))))

        ok = all(s[1] for s in steps)
        by_code: dict[str, dict[str, int]] = {}
        for c in cases:
            k = by_code.setdefault(c.code, {"cases": 0, "open": 0})
            k["cases"] += 1
            k["open"] += int(not c.resolved)
        manifest = {
            "manifest_version": 1,
            "application": f"{APP_NAME} {__version__}",
            "operation": {
                "id": op.id,
                "kind": str(op.kind),
                "period": op.period,
                "period_start": op.period_start,
                "period_end": op.period_end,
            },
            "generated_at": generated.isoformat(timespec="seconds"),
            "status": "valid" if ok else "invalid",
            "completeness": "final" if complete else "interim",
            "nature": "reconciliation working papers prepared for HR review from files the company exported"
            " itself; locally recorded decisions; not an official record, not an approval and not evidence of"
            " compliance; nothing was sent to any external system",
            "inputs": [
                {
                    "slot": r,
                    "system": specs[r].system,
                    "owner": specs[r].owner,
                    "coverage": specs[r].coverage,
                    "as_of": specs[r].as_of,
                    "file": f.file_name,
                    "sheet": f.sheet,
                    "sha256": f.sha256,
                    "rows": f.rows,
                    "columns": len(f.columns),
                    "mapped": {
                        "identifiers": sorted(specs[r].ids),
                        "fields": sorted(specs[r].fields),
                        "amounts": sorted(specs[r].amounts),
                    },
                }
                for r, f in sorted(files.items())
            ],
            "mapping_versions": store.mapping_versions(op.id),
            "options": {
                "version": op.policy_version,
                **{k: v for k, v in service.options(op).items() if k != "equivalents"},
            },
            "equivalence_groups": {k: len(v) for k, v in service.options(op)["equivalents"].items()},
            "matching": dict(result.stats),
            "cases": counts.__dict__,
            "cases_by_code": by_code,
            "actions_by_source": action_counts,
            "corrected_copies": [
                {
                    "file": c["name"],
                    "slot": c["role"],
                    "changed_cells": len(c["out"].changes),
                    "records_left_out": len({x.row for x in c["out"].excluded}),
                    "source_records": c["out"].source_rows,
                    "output_records": c["out"].output_rows,
                }
                for c in corrected
            ],
            "destination": bridge_note,
            "outputs": [
                {"file": n, "kind": k, "rows": rows, "sha256": _sha(tmp / n)} for n, k, rows in artifacts
            ],
            "checklist": [
                {"id": c.id, "status": c.status, "count": c.params.get("count")} for c in report.checks
            ],
            "verification": [{"step": k, "passed": passed} for k, passed, _d in steps],
        }
        man_path = tmp / "Package_Manifest.json"
        man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        # the manifest on disk lists exactly the files on disk, with their real checksums
        written = {o["file"]: o["sha256"] for o in json.loads(man_path.read_text("utf-8"))["outputs"]}
        recheck = set(written) == {n_ for n_, _k, _r in artifacts} and all(
            (tmp / name).is_file() and _sha(tmp / name) == digest for name, digest in written.items()
        )
        steps.append(("ver.manifest", recheck, ""))
        ok = ok and recheck
        if not ok:
            manifest["status"] = "invalid"
            manifest["verification"] = [{"step": k, "passed": passed} for k, passed, _d in steps]
            man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        man_sha = _sha(man_path)
        base = (
            f"HRFlow_Reconciliation_{op.period}"
            + ("" if complete else "_Interim")
            + ("" if ok else "_INVALID")
        )
        n = len(store.packages(op.id)) + 1
        final = workspace / (base if n == 1 else f"{base} (v{n})")
        i = n
        while final.exists():
            i += 1
            final = workspace / f"{base} (v{i})"
        os.replace(tmp, final)
    except BaseException:
        with contextlib.suppress(OSError):
            shutil.rmtree(tmp)
        raise
    pkg = store.add_package(
        op.id,
        str(final),
        "valid" if ok else "invalid",
        service.dependency_fp(op.id),
        man_sha,
        {"steps": [[k, passed, d] for k, passed, d in steps], "complete": complete},
        [(n_, k, _sha(final / n_), r) for n_, k, r in artifacts]
        + [("Package_Manifest.json", "manifest", man_sha, None)],
    )
    store.audit(
        op.id,
        "package.verified" if ok else "package.invalid",
        "package",
        str(pkg.id),
        after={"steps": sum(1 for _k, passed, _d in steps if passed), "of": len(steps), "complete": complete},
        entered_by=entered_by,
    )
    store.touch(op.id, "deliverables")
    service.refresh_state(op.id, datasets)
    return pkg


def stale_packages(service: ReconcileService, op: Operation) -> list[Package]:
    fp = service.dependency_fp(op.id)
    return [p for p in service.store.packages(op.id) if p.dependency_fp != fp]
