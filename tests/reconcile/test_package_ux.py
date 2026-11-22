"""Exports of the Calm Ledger redesign (WP7): workbooks people can hand on (findings D-26, UX-27)."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from hrflow.i18n import set_language, tr
from hrflow.operations.model import Action
from hrflow.reconcile.package import generate_package
from tests.reconcile.helpers import make_recon
from tests.reconcile.test_service import run

RULE = {"amount_rules": [{"left": "registered_wage", "right": ["basic", "housing"]}]}


def test_findings_workbook_reads_well(tmp_path) -> None:
    set_language("en")
    svc, op, ds = make_recon(tmp_path, options=RULE)
    res = run(svc, op, ds)
    c = next(x for x in svc.cases_for(op) if x.code == "RECON_AMOUNT_MISMATCH")
    svc.decide(c.id, Action.REVIEW, c.version, "Checking with payroll", "Tester")
    svc.store.set_names(op.id, {"000102": "Omar Saleh"})
    pkg = generate_package(svc, svc.store.operation(op.id), ds, "en", "Tester", result=res)
    wb = load_workbook(Path(pkg.folder) / "Reconciliation_Findings.xlsx")
    summary = wb.worksheets[0]
    counts = [r[1].value for r in summary.iter_rows(min_row=2) if r[0].value == tr("rec.stat.entities")]
    assert counts and isinstance(counts[0], int | float)  # a number Excel can add up, not text
    assert summary.column_dimensions["A"].width >= len(tr("rec.stat.explained_inactive"))  # nothing cut off
    diffs = wb.worksheets[3]
    header = [cell.value for cell in diffs[1]]
    assert header[0] == tr("rec.col.employee") and header[1] == tr("rec.col.name")
    assert header[-1] == tr("rec.col.case_id")  # the case reference last
    rows = [[cell.value for cell in r] for r in diffs.iter_rows(min_row=2)]
    omar = next(r for r in rows if r[0] == "000102" and r[2] == tr("code.RECON_AMOUNT_MISMATCH"))
    assert omar[1] == "Omar Saleh"
    text = " ".join(str(v) for r in rows for v in r if v)
    assert "basic+housing" not in text and "registered_wage" not in text  # values in the user's words
    decided = [v for r in rows for v in r if isinstance(v, str) and v.startswith("20") and ":" in v]
    assert decided and all("T" not in v for v in decided)  # "2026-11-20 10:15:02", not the ISO "T" form
