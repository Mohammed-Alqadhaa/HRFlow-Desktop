"""Monthly closing: explicit gates, the closing package and its verification.

Every number comes from recorded local data. A gate is ``pass``, ``fail`` (blocks the package),
``exception`` (non-critical items covered by a recorded reason) or ``na``. A prepared package is a set
of proposed, reviewable files - never an approval or a payment instruction.
"""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import shutil
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import polars as pl
import xlsxwriter

from hrflow import APP_NAME, __version__
from hrflow.core.errors import HRFlowError
from hrflow.core.models import ROW_COL, Dataset
from hrflow.i18n import tr
from hrflow.operations.bridge import (
    BridgeProfile,
    BridgeResult,
    DestColumn,
    read_back,
    transform,
    write_output,
)
from hrflow.operations.model import Case, CaseState, Correction, Operation, OperationKind, Package
from hrflow.operations.output import ProposedOutput

PASS, FAIL, EXCEPTION, NA, PENDING = "pass", "fail", "exception", "na", "pending"

CHECK_IDS = (
    "files_present",
    "import_integrity",
    "mappings_verified",
    "processing_current",
    "critical_reviewed",
    "corrections_decided",
    "outstanding_recorded",
    "record_reconciliation",
    "output_recheck",
    "output_schema",
)


@dataclass
class Check:
    id: str
    status: str
    params: dict[str, Any] = field(default_factory=dict)
    blockers: list[str] = field(default_factory=list)  # case ids or file roles


@dataclass
class ClosingReport:
    checks: list[Check]
    output: ProposedOutput | None = None
    bridge: BridgeResult | None = None
    profile: BridgeProfile | None = None
    dependency_fp: str = ""  # what the report was computed on (files, mappings, policy, decisions, profile)

    @property
    def ready(self) -> bool:
        return all(c.status in (PASS, EXCEPTION, NA) for c in self.checks)

    @property
    def blockers(self) -> list[Check]:
        return [c for c in self.checks if c.status in (FAIL, PENDING)]

    def check(self, check_id: str) -> Check:
        return next(c for c in self.checks if c.id == check_id)


class PackageError(HRFlowError):
    pass


# ---------------------------------------------------------------------------- profiles
def source_layout_profile(op: Operation, columns: list[str], mapping: dict[str, Any]) -> BridgeProfile:
    """The 'keep the source layout' destination: same columns; money columns exact numbers."""
    money: set[str] = set()
    if op.kind == OperationKind.PAYROLL:
        for role in ("amount_columns", "components", "gross", "overtime_amount"):
            v = mapping.get(role)
            money.update(v if isinstance(v, list) else ([v] if v else []))
    cols = [DestColumn(name=c, source=c, type="number" if c in money else "text") for c in columns]
    # one record per employee in a payroll import file: blank or repeated IDs block the output
    key = mapping.get("employee_id") if op.kind == OperationKind.PAYROLL else None
    return BridgeProfile(
        name="source-layout",
        destination="source",
        columns=cols,
        id="source-layout",
        key_columns=[key] if isinstance(key, str) and key in columns else [],
        confirmed_roles=list(columns),
    )


def active_profile(service: Any, op: Operation, columns: list[str], mapping: dict[str, Any]) -> BridgeProfile:
    if op.profile_id:
        row = service.store.profile_row(op.profile_id)
        if row is not None:
            return BridgeProfile.from_dict(json.loads(row["definition_json"]), row["version"])
    return source_layout_profile(op, columns, mapping)


def output_role(op: Operation) -> str:
    return "current" if op.kind == OperationKind.PAYROLL else "attendance"


# ---------------------------------------------------------------------------- evaluation
def evaluate(service: Any, op: Operation, datasets: dict[str, Dataset] | None) -> ClosingReport:
    store = service.store
    op = store.operation(op.id)
    task = service.task(op)
    checks: list[Check] = []
    files = store.active_files(op.id)

    missing = service.required_missing(op)
    checks.append(Check("files_present", FAIL if missing else PASS, {"count": len(files)}, missing))

    states = service.file_states(op)
    bad = [r for r, s in states.items() if s.status in ("changed", "missing")]
    checks.append(Check("import_integrity", FAIL if bad else (PASS if files else PENDING), {}, bad))

    if datasets is None or any(r not in datasets for r in files):
        checks.append(Check("mappings_verified", PENDING))
    else:
        miss_map = service.missing_mappings(op, datasets)
        review = service.mapping_review(op, datasets, store.mappings(op.id))
        if miss_map:
            checks.append(Check("mappings_verified", FAIL, {"reason": "ops.chk.map_missing"}, miss_map))
        elif review is not None and review.blocked:
            checks.append(Check("mappings_verified", FAIL, {"reason": "ops.chk.map_blocked"}, ["current"]))
        elif review is not None and not review.confirmed_by(store.confirmed_fp(op.id, "current")):
            checks.append(
                Check("mappings_verified", FAIL, {"reason": "ops.chk.map_unconfirmed"}, ["current"])
            )
        else:
            checks.append(Check("mappings_verified", PASS))

    run = store.last_run(op.id, task)
    if run is None:
        checks.append(Check("processing_current", FAIL, {"reason": "ops.chk.reason_not_run"}))
    elif not service.run_is_current(op, run):
        checks.append(Check("processing_current", FAIL, {"reason": "ops.chk.stale_run"}))
    else:
        checks.append(Check("processing_current", PASS, {"findings": run.findings}))

    if (
        datasets is not None
        and run is not None
        and output_role(op) in datasets
        and not any(c.status == FAIL for c in checks if c.id in ("import_integrity", "processing_current"))
    ):
        full, recheck = service.recheck_sync(op, datasets)
    else:
        full, recheck = None, None
    cases = [c for c in service.cases_for(op) if c.state != CaseState.CLOSED]
    crit = [c for c in cases if c.critical and not c.resolved]
    checks.append(
        Check("critical_reviewed", FAIL if crit else PASS, {"count": len(crit)}, [c.id for c in crit])
    )
    proposed = [c for c in cases if c.state == CaseState.PROPOSED]
    checks.append(
        Check(
            "corrections_decided",
            FAIL if proposed else PASS,
            {"count": len(proposed)},
            [c.id for c in proposed],
        )
    )
    nonc = [c for c in cases if not c.critical and not c.resolved and c.state != CaseState.PROPOSED]
    unexplained = [c for c in nonc if not c.exception_reason]
    if unexplained:
        checks.append(
            Check("outstanding_recorded", FAIL, {"count": len(unexplained)}, [c.id for c in unexplained])
        )
    elif nonc:
        checks.append(Check("outstanding_recorded", EXCEPTION, {"count": len(nonc)}))
    else:
        checks.append(Check("outstanding_recorded", PASS))

    report = ClosingReport(checks)
    role = output_role(op)
    if full is None or recheck is None or datasets is None:
        checks.append(Check("record_reconciliation", PENDING))
        checks.append(Check("output_recheck", PENDING))
        checks.append(Check("output_schema", PENDING))
        return report
    out = full
    report.output = out
    if out.reconciled:
        checks.append(
            Check(
                "record_reconciliation",
                PASS,
                {
                    "source": out.source_rows,
                    "output": out.output_rows,
                    "excluded": len({e.row for e in out.excluded}),
                },
            )
        )
    else:
        checks.append(
            Check(
                "record_reconciliation",
                FAIL,
                {"source": out.source_rows, "output": out.output_rows, "problems": len(out.problems)},
                [p[1].get("case", "") for p in out.problems],
            )
        )
    introduced = service.unresolved_in_output(op, datasets, recheck)
    ineffective = service.ineffective_corrections(op, datasets, recheck)
    blockers = introduced + ineffective
    checks.append(
        Check(
            "output_recheck",
            FAIL if blockers else PASS,
            {"count": len(introduced), "ineffective": len(ineffective)},
            blockers,
        )
    )
    profile = active_profile(
        service, op, [c for c in out.df.columns if c != ROW_COL], store.mappings(op.id).get(role, {})
    )
    report.profile = profile
    br = transform(out.df, profile)
    report.bridge = br
    if br.ok:
        checks.append(Check("output_schema", PASS, {"profile": profile.name, "rows": br.output_rows}))
    else:
        checks.append(
            Check(
                "output_schema",
                FAIL,
                {"profile": profile.name, "blocks": len(br.blocks), "confirm": len(br.confirmations)},
            )
        )
    report.dependency_fp = service.dependency_fp(op.id)
    return report


# ---------------------------------------------------------------------------- writers
def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


_ISO_TIME = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}(:\d{2})?)")


def _cell_text(v: Any) -> str:
    """Text of a cell; recorded times read "2026-11-19 23:52:35" rather than the ISO "T" form (UX-27)."""
    s = str(v)
    return _ISO_TIME.sub(r"\1 \2", s) if "T" in s else s


def _xlsx(path: Path, sheets: list[tuple[str, list[str], list[list[Any]]]], rtl: bool) -> None:
    """Workbooks of a package: identifiers stay text (leading zeros), counts are real numbers, and every
    column is as wide as what it holds (review findings D-26, UX-27)."""
    wb = xlsxwriter.Workbook(
        str(path), {"strings_to_formulas": False, "strings_to_numbers": False, "strings_to_urls": False}
    )
    head = wb.add_format({"bold": True, "bg_color": "#2A2350", "font_color": "#FFFFFF", "border": 1})
    for name, header, rows in sheets:
        ws = wb.add_worksheet(name[:31])
        if rtl:
            ws.right_to_left()
        widths = [len(h) + 4 for h in header]
        for j, h in enumerate(header):
            ws.write_string(0, j, h, head)
        for i, r in enumerate(rows, start=1):
            for j, v in enumerate(r):
                if v is None or v == "":
                    continue
                if isinstance(v, bool):
                    text = str(v)
                    ws.write_string(i, j, text)
                elif isinstance(v, int | float | Decimal):
                    text = str(v)
                    ws.write_number(i, j, float(v))  # a count or amount: a number Excel can add up
                else:
                    text = _cell_text(v)
                    ws.write_string(i, j, text)
                if i <= 400:
                    while len(widths) <= j:
                        widths.append(10)
                    widths[j] = max(widths[j], min(len(text), 70) + 2)
        for j, w in enumerate(widths):
            ws.set_column(j, j, max(10, min(w, 70)))
        ws.freeze_panes(1, 0)
        if header:
            ws.autofilter(0, 0, max(len(rows), 1), len(header) - 1)
    wb.close()


def _read_xlsx_rows(path: Path) -> dict[str, list[list[Any]]]:
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    finally:
        wb.close()


def _last_reason(decisions: list[Any]) -> tuple[str, str, str]:
    for d in reversed(decisions):
        if not d.action.startswith("system"):
            return d.reason, d.entered_by, d.at
    return ("", "", decisions[-1].at) if decisions else ("", "", "")


def _case_row(c: Case, store: Any, lang: str) -> list[Any]:
    reason, by, at = _last_reason(store.decisions(c.id))
    rows = ", ".join(str(r) for r in c.rows) if c.rows else ("" if c.row is None else str(c.row))
    return [
        c.id,
        tr(f"code.{c.code}", lang),
        tr(f"sev.{c.severity}", lang),
        tr("common.yes" if c.critical else "common.no", lang),
        c.employee_key or "",
        c.date or "",
        rows,
        c.column or "",
        c.original_value or "",
        tr(f"state.{c.state}", lang),
        c.proposed_value or ("" if c.retain_row is None else tr("ops.keep_row", lang, row=c.retain_row)),
        c.exception_reason or reason,
        by,
        at,
    ]


def _case_header(lang: str) -> list[str]:
    keys = (
        "case_id",
        "issue",
        "severity",
        "critical",
        "employee",
        "day",
        "rows",
        "column",
        "original",
        "state",
        "proposed",
        "reason",
        "entered_by",
        "decided_at",
    )
    return [tr(f"ops.col.{k}", lang) for k in keys]


def _pdf(
    path: Path,
    op: Operation,
    report: ClosingReport,
    counts: Any,
    outputs: list[tuple[str, str, int | None]],
    outstanding: dict[str, int],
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
        "h",
        fontName=bold,
        fontSize=11,
        leading=14,
        alignment=align,
        spaceBefore=8,
        spaceAfter=4,
        textColor=colors.HexColor("#2A2350"),
    )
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

    story: list[Any] = [
        P(tr("ops.pdf.title", lang), st_t),
        P(f"{op.name} · {op.period_start} – {op.period_end}"),
        P(
            tr(
                "ops.pdf.generated",
                lang,
                when=generated.strftime("%Y-%m-%d %H:%M"),
                app=f"{APP_NAME} {__version__}",
            )
        ),
        Spacer(1, 4),
        P(tr("ops.pdf.disclaimer", lang)),
        P(tr("ops.pdf.checks", lang), st_h),
        table(
            [[tr("ops.col.check", lang), tr("ops.col.status", lang)]]
            + [[tr(f"ops.chk.{c.id}", lang), tr(f"ops.status.{c.status}", lang)] for c in report.checks]
            # the summary is written before the package is verified: say where the result is recorded
            + [[tr("ops.chk.export_verified", lang), tr("ops.status.after_writing", lang)]],
            [120 * mm, 50 * mm],
        ),
        P(tr("ops.pdf.cases", lang), st_h),
        table(
            [
                [tr("ops.col.measure", lang), tr("ops.col.count", lang)],
                [tr("ops.k.total", lang), counts.total],
                [tr("ops.k.resolved", lang), counts.resolved],
                [tr("ops.k.accepted", lang), counts.accepted],
                [tr("ops.k.open", lang), counts.open],
                [tr("ops.k.deferred", lang), counts.deferred],
                [tr("ops.k.closed", lang), counts.closed],
            ],
            [120 * mm, 50 * mm],
        ),
    ]
    if outstanding:
        story += [
            P(tr("ops.pdf.outstanding", lang), st_h),
            table(
                [[tr("ops.col.issue", lang), tr("ops.col.count", lang)]]
                + [[tr(f"code.{k}", lang), v] for k, v in sorted(outstanding.items())],
                [120 * mm, 50 * mm],
            ),
        ]
    story += [
        P(tr("ops.pdf.files", lang), st_h),
        table(
            [[tr("ops.col.file", lang), tr("ops.col.file_rows", lang)]]
            + [[n, "" if r is None else r] for n, _k, r in outputs],
            [120 * mm, 50 * mm],
        ),
    ]
    if report.output is not None:
        story += [
            Spacer(1, 6),
            P(
                tr(
                    "ops.pdf.reconciliation",
                    lang,
                    source=report.output.source_rows,
                    output=report.output.output_rows,
                    excluded=len({e.row for e in report.output.excluded}),
                    changed=len(report.output.changes),
                )
            ),
        ]
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=tr("ops.pdf.title", lang),
        author=APP_NAME,
    )
    doc.build(story)


# ---------------------------------------------------------------------------- package
@dataclass
class Verification:
    ok: bool
    steps: list[tuple[str, bool, str]]  # (step key, passed, detail)


def _num_equal(a: Any, b: Any) -> bool:
    if a == b:
        return True
    try:
        return a is not None and b is not None and Decimal(str(a)) == Decimal(str(b))
    except ArithmeticError:
        return False


def verify_package(folder: Path, expected: dict[str, Any]) -> Verification:
    """Re-open everything that was written and compare it with what was meant to be written."""
    steps: list[tuple[str, bool, str]] = []

    def step(key: str, ok: bool, detail: str = "") -> None:
        steps.append((key, ok, detail))

    prof: BridgeProfile = expected["profile"]
    br: BridgeResult = expected["bridge"]
    main = folder / expected["main_file"]
    try:
        header, body = read_back(main, prof)
        step("ver.schema", header == [c.name for c in prof.columns])
        step("ver.rows", len(body) == br.output_rows, f"{len(body)}/{br.output_rows}")
        want = br.export_frame().rows()
        types = {c.name: c.type for c in prof.columns}
        mismatch = 0
        for got, exp in zip(body, want, strict=False):
            for name, g, e in zip(header, got, exp, strict=False):
                same = _num_equal(g, e) if types.get(name) in ("number", "decimal", "integer") else g == e
                if not same:
                    mismatch += 1
        step("ver.values", mismatch == 0 and len(body) == len(want), str(mismatch))
        key = expected.get("key_column")
        if key and key in header:
            j = header.index(key)
            ids = sorted(str(r[j]) for r in body if r[j] is not None)
            step("ver.ids", ids == expected["ids"], f"{len(ids)}")
        money = expected.get("money_columns", [])
        for col in money:
            if col in header:
                j = header.index(col)
                total = sum((Decimal(str(r[j])) for r in body if r[j] not in (None, "")), Decimal(0))
                step("ver.amounts", total == Decimal(expected["money_totals"][col]), f"{col}: {total}")
    except Exception as exc:
        step("ver.readable", False, type(exc).__name__)
    # the proposed output differs from the source only where accepted cases say so
    step("ver.authorised", expected["unauthorised"] == 0, str(expected["unauthorised"]))
    for name, rows in expected["row_counts"].items():
        p = folder / name
        try:
            if p.suffix == ".xlsx":
                sheets = _read_xlsx_rows(p)
                n = sum(max(len(v) - 1, 0) for v in sheets.values())
            elif p.suffix == ".csv":
                with p.open(encoding="utf-8-sig", newline="") as fh:
                    n = max(sum(1 for _ in csv.reader(fh)) - 1, 0)
            else:
                n = -1
            step("ver.file_rows", n == rows, f"{name}: {n}/{rows}")
        except Exception as exc:
            step("ver.file_rows", False, f"{name}: {type(exc).__name__}")
    pdf = folder / expected["pdf"]
    try:
        data = pdf.read_bytes()
        pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
        step("ver.pdf", data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:] and pages >= 1, f"{pages}")
    except OSError as exc:
        step("ver.pdf", False, type(exc).__name__)
    return Verification(all(ok for _k, ok, _d in steps), steps)


def generate_package(
    service: Any,
    op: Operation,
    datasets: dict[str, Dataset],
    lang: str = "en",
    entered_by: str = "",
    now: dt.datetime | None = None,
    report: ClosingReport | None = None,
) -> Package:
    """Write, verify and record a closing package. Refuses while any gate fails.

    A report evaluated just before is reused only if nothing it depends on has changed since.
    """
    store = service.store
    op = store.operation(op.id)
    if report is None or not report.dependency_fp or report.dependency_fp != service.dependency_fp(op.id):
        report = evaluate(service, op, datasets)
    if not report.ready:
        raise PackageError("err.ops_not_ready", count=len(report.blockers))
    assert report.output is not None and report.bridge is not None and report.profile is not None
    generated = now or dt.datetime.now()
    role = output_role(op)
    rtl = lang == "ar"
    workspace = Path(op.workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    tmp = workspace / f".~hrflow-package-{secrets.token_hex(5)}"
    tmp.mkdir()
    try:
        out, br, prof = report.output, report.bridge, report.profile
        cases = service.cases_for(op)
        decisions = store.all_decisions(op.id)
        prefix = "Payroll" if op.kind == OperationKind.PAYROLL else "Attendance"
        main_name = f"{prefix}_Proposed_For_Import.{prof.output}"
        write_output(tmp / main_name, br, prof)
        artifacts: list[tuple[str, str, int | None]] = [(main_name, "proposed_output", br.output_rows)]
        row_counts: dict[str, int] = {}

        # accepted changes and exclusions (what differs from the source, and why)
        change_name = (
            "Payroll_Changes.xlsx" if op.kind == OperationKind.PAYROLL else "Attendance_Corrections.xlsx"
        )
        by_case = {c.id: c for c in cases}
        ch_header = [
            tr(f"ops.col.{k}", lang)
            for k in (
                "case_id",
                "issue",
                "employee",
                "day",
                "rows",
                "column",
                "original",
                "proposed",
                "reason",
                "entered_by",
                "decided_at",
            )
        ]
        ch_rows: list[list[Any]] = []
        for ch in out.changes:
            c = by_case[ch.case_id]
            reason, by, at = _last_reason(store.decisions(c.id))
            ch_rows.append(
                [
                    c.id,
                    tr(f"code.{c.code}", lang),
                    ch.employee or "",
                    c.date or "",
                    ch.row,
                    ch.column,
                    ch.old or "",
                    ch.new or "",
                    reason,
                    by,
                    at,
                ]
            )
        ex_rows: list[list[Any]] = []
        for e in out.excluded:
            c = by_case[e.case_id]
            reason, by, at = _last_reason(store.decisions(c.id))
            ex_rows.append(
                [
                    c.id,
                    tr(f"code.{c.code}", lang),
                    e.employee or "",
                    c.date or "",
                    e.row,
                    "",
                    "",
                    tr("ops.excluded_record", lang),
                    reason,
                    by,
                    at,
                ]
            )
        _xlsx(
            tmp / change_name,
            [
                (tr("ops.sheet.changes", lang), ch_header, ch_rows),
                (tr("ops.sheet.excluded", lang), ch_header, ex_rows),
            ],
            rtl,
        )
        artifacts.append((change_name, "changes", len(ch_rows) + len(ex_rows)))
        row_counts[change_name] = len(ch_rows) + len(ex_rows)

        live = [c for c in cases]
        resolved = [c for c in live if c.resolved]
        pending = [c for c in live if not c.resolved]
        for name, group, kind in (
            ("Exceptions_Resolved.xlsx", resolved, "resolved"),
            ("Exceptions_Pending.xlsx", pending, "pending"),
        ):
            _xlsx(
                tmp / name,
                [
                    (
                        tr(f"ops.sheet.{kind}", lang),
                        _case_header(lang),
                        [_case_row(c, store, lang) for c in group],
                    )
                ],
                rtl,
            )
            artifacts.append((name, kind, len(group)))
            row_counts[name] = len(group)

        audit_name = "Change_Audit_Log.csv"
        with (tmp / audit_name).open("w", encoding="utf-8-sig", newline="") as fh:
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
                        "kept_row",
                        "reason",
                        "entered_by",
                        "decided_at",
                        "version",
                    )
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
                        "" if d.retain_row is None else d.retain_row,
                        tr(d.reason, lang) if d.reason.startswith("sys.") else d.reason,
                        d.entered_by,
                        d.at,
                        d.case_version,
                    ]
                )
        artifacts.append((audit_name, "audit_log", len(decisions)))
        row_counts[audit_name] = len(decisions)

        counts = service.case_counts(op)
        outstanding: dict[str, int] = {}
        for c in pending:
            outstanding[c.code] = outstanding.get(c.code, 0) + 1
        pdf_name = "Monthly_Closing_Summary.pdf"
        _pdf(tmp / pdf_name, op, report, counts, artifacts, outstanding, lang, generated)
        artifacts.append((pdf_name, "summary", None))

        # independent "no unauthorised change" comparison: source vs proposed, cell by cell
        src = datasets[role].df
        allowed_cells = {(ch.row, ch.column) for ch in out.changes}
        excluded = {e.row for e in out.excluded}
        unauthorised = _unauthorised(src, out.df, allowed_cells, excluded)
        mapping = store.mappings(op.id).get(role, {})
        key_column = _key_dest(prof, mapping.get("employee_id"))
        ids = (
            sorted(str(v) for v in br.export_frame()[key_column].to_list() if v is not None)
            if key_column
            else []
        )
        money_cols = [c.name for c in prof.columns if c.type in ("number", "decimal") and c.kind == "column"]
        expected = {
            "profile": prof,
            "bridge": br,
            "main_file": main_name,
            "row_counts": row_counts,
            "pdf": pdf_name,
            "unauthorised": unauthorised,
            "key_column": key_column,
            "ids": ids,
            "money_columns": money_cols,
            "money_totals": {n: t for n, _s, t in br.money_check},
        }
        ver = verify_package(tmp, expected)

        files = store.active_files(op.id)
        runs = [r for r in store.runs(op.id) if r.purpose == "source"]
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
            "status": "valid" if ver.ok else "invalid",
            "nature": "proposed files prepared for HR review; locally recorded decisions; not an approval or a"
            " payment instruction",
            "inputs": [
                {
                    "role": r,
                    "file": f.file_name,
                    "sheet": f.sheet,
                    "sha256": f.sha256,
                    "rows": f.rows,
                    "columns": len(f.columns),
                }
                for r, f in sorted(files.items())
            ],
            "mapping_versions": store.mapping_versions(op.id),
            "policy": {"version": op.policy_version, "options": op.options},
            "bridge_profile": {
                "id": prof.id,
                "name": prof.name,
                "version": prof.version,
                "fingerprint": prof.fingerprint(),
            },
            "processing": [
                {"run": r.id, "finished_at": r.finished_at, "findings": r.findings, "counts": r.counts}
                for r in runs[-3:]
            ],
            "cases": counts.__dict__,
            "outstanding_by_code": outstanding,
            "reconciliation": {
                "source_records": out.source_rows,
                "output_records": out.output_rows,
                "excluded_records": len(excluded),
                "changed_cells": len(out.changes),
            },
            "outputs": [
                {"file": n, "kind": k, "rows": rows, "sha256": _sha(tmp / n)} for n, k, rows in artifacts
            ],
            "validation": {
                "checks": [{"id": c.id, "status": c.status} for c in report.checks],
                "verification": [{"step": k, "passed": ok} for k, ok, _d in ver.steps],
            },
            "blockers": [c.id for c in report.blockers],
        }
        man_path = tmp / "Package_Manifest.json"
        man_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=False), encoding="utf-8"
        )
        # hashes in the manifest must match the files on disk
        recheck = all(_sha(tmp / o["file"]) == o["sha256"] for o in manifest["outputs"])
        ver.steps.append(("ver.manifest", recheck, ""))
        ver.ok = ver.ok and recheck
        if not ver.ok:
            manifest["status"] = "invalid"
            man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        man_sha = _sha(man_path)

        base = f"HRFlow_Closing_{op.period}" + ("" if ver.ok else "_INVALID")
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
        "valid" if ver.ok else "invalid",
        service.dependency_fp(op.id),
        man_sha,
        {"steps": [[k, ok, d] for k, ok, d in ver.steps]},
        [(n, k, _sha(final / n), r) for n, k, r in artifacts]
        + [("Package_Manifest.json", "manifest", man_sha, None)],
    )
    store.audit(
        op.id,
        "package.verified" if ver.ok else "package.invalid",
        "package",
        str(pkg.id),
        after={"steps": sum(1 for _k, ok, _d in ver.steps if ok), "of": len(ver.steps)},
        entered_by=entered_by,
    )
    store.touch(op.id, "closing")
    service.refresh_state(op.id)
    return pkg


def _key_dest(prof: BridgeProfile, id_column: str | None) -> str | None:
    if not id_column:
        return None
    for c in prof.columns:
        if c.kind == "column" and c.source == id_column:
            return c.name
    return None


def _unauthorised(
    src: pl.DataFrame, out: pl.DataFrame, allowed: set[tuple[int, str]], excluded: set[int]
) -> int:
    """Cells of the proposed output that differ from the source without an accepted case, plus lost rows.

    Rows added by accepted cases (negative row numbers) must each be backed by an applied change.
    """
    cols = [c for c in src.columns if c != ROW_COL]
    added = out.filter(pl.col(ROW_COL) < 0)
    allowed_added = {r for r, _c in allowed if r < 0}
    stray = sum(1 for r in added[ROW_COL].to_list() if r not in allowed_added)
    out = out.filter(pl.col(ROW_COL) >= 0)
    if stray:
        return stray
    s = src.filter(~pl.col(ROW_COL).is_in(sorted(excluded))) if excluded else src
    if s.height != out.height or s[ROW_COL].to_list() != out[ROW_COL].to_list():
        return abs(s.height - out.height) or 1
    bad = 0
    rows = s[ROW_COL]
    for c in cols:
        if c not in out.columns:
            bad += s.height
            continue
        differs = s[c].ne_missing(out[c])  # null-aware: an emptied or filled cell counts as a change
        if differs.any():
            bad += sum(1 for r in rows.filter(differs).to_list() if (r, c) not in allowed)
    return bad


def stale_packages(service: Any, op: Operation) -> list[Package]:
    """Packages whose inputs, mappings, policy, decisions or profile changed since they were written."""
    fp = service.dependency_fp(op.id)
    return [p for p in service.store.packages(op.id) if p.dependency_fp != fp]


def correction_kinds(cases: list[Case]) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in cases:
        if c.state == CaseState.ACCEPTED and c.correction != Correction.NONE:
            out[str(c.correction)] = out.get(str(c.correction), 0) + 1
    return out
