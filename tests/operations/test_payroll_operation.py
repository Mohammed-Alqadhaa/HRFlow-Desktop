"""Payroll monthly operation: acceptance scenarios A, B, E, F, G, H and the store guarantees.

Expected values are written out by hand from the synthetic files in ``helpers.py`` - they are not
computed with HRFlow code.
"""

from __future__ import annotations

import csv
import json
import re
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook

from hrflow.operations import cases as C
from hrflow.operations.closing import PackageError, evaluate, generate_package, stale_packages
from hrflow.operations.model import Action, CaseState, ClosingState
from hrflow.operations.service import SourceChangedError, fingerprint
from hrflow.operations.store import OperationStore, StaleVersionError
from tests.conftest import write_xlsx
from tests.operations.helpers import CURRENT, PAY_HEAD, case_of, make_operation, run, write_files


def _confirm_mapping(svc, op, datasets) -> None:
    review = svc.mapping_review(op, datasets, svc.store.mappings(op.id))
    assert not review.blocked
    if review.needs_confirmation:
        svc.store.save_mapping(
            op.id, "current", svc.store.mapping(op.id, "current"), review.fingerprint, "Tester"
        )


def _ready_operation(tmp_path: Path):
    svc, op, ds = make_operation(tmp_path)
    _confirm_mapping(svc, op, ds)
    run(svc, op, ds)
    return svc, svc.store.operation(op.id), ds


def _decide(svc, case, action, reason="", value=None, retain=None):
    return C.decide(
        svc.store, case.id, action, case.version, reason, "Tester", value=value, retain_row=retain
    )


def _resolve_rest(svc, op) -> None:
    """Confirm remaining critical cases and record exceptions for the rest (test convenience)."""
    for c in svc.cases_for(op):
        if c.resolved:
            continue
        if c.state == CaseState.PROPOSED:
            continue
        if c.critical:
            _decide(svc, c, Action.CONFIRM, "checked against the signed payroll sheet")
        else:
            _decide(svc, c, Action.EXCEPTION, "follow up next month")


def _sheet_rows(path: Path) -> list[list]:
    wb = load_workbook(path, read_only=True, data_only=True)
    rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    wb.close()
    return rows


# --------------------------------------------------------------------------- detection
def test_findings_become_stable_cases(tmp_path: Path) -> None:
    svc, op, ds = _ready_operation(tmp_path)
    codes = sorted((c.code, c.employee_key) for c in svc.cases_for(op))
    assert ("PAYROLL_UNEXPECTED_CHANGE", "E002") in codes
    assert ("PAYROLL_DUPLICATE", "E003") in codes
    assert ("PAYROLL_INVALID_AMOUNT", "E004") in codes
    dup = case_of(svc, op, "PAYROLL_DUPLICATE", "E003")
    assert dup.rows == [4, 5]  # both source rows stay traceable in one case
    change = case_of(svc, op, "PAYROLL_UNEXPECTED_CHANGE", "E002", "Basic Salary")
    assert change.original_value == "7500.00" and change.row == 3 and change.critical
    ids = {c.id for c in svc.cases_for(op)}
    # running the checks again updates the same cases instead of creating new ones
    run(svc, op, ds)
    assert {c.id for c in svc.cases_for(op)} == ids
    assert len(svc.store.cases(op.id)) == len(ids)


# --------------------------------------------------------------------------- scenario A
def test_scenario_a_salary_correction_end_to_end(tmp_path: Path) -> None:
    svc, op, ds = _ready_operation(tmp_path)
    src = Path(svc.store.active_file(op.id, "current").path)
    before = fingerprint(src)
    change = case_of(svc, op, "PAYROLL_UNEXPECTED_CHANGE", "E002", "Basic Salary")
    with pytest.raises(C.DecisionError):  # a reason is required
        _decide(svc, change, Action.PROPOSE, "", value="6600.00")
    with pytest.raises(C.DecisionError):  # money must be an exact amount with at most 2 decimals
        _decide(svc, change, Action.PROPOSE, "contract says 6,600", value="6600.005")
    change = _decide(svc, change, Action.PROPOSE, "Increase approved is 10 %, not 25 %", value="6,600.00")
    assert change.state == CaseState.PROPOSED and change.proposed_value == "6600.00"
    change = _decide(svc, change, Action.ACCEPT)
    assert change.state == CaseState.ACCEPTED

    # the corrected salary no longer equals the gross total: the re-check finds it and asks for a decision
    rep = evaluate(svc, op, ds)
    assert rep.check("output_recheck").status == "fail"
    gross = case_of(svc, op, "PAYROLL_TOTAL_MISMATCH", "E002", "Gross Pay")
    assert gross.task == "payroll.output" and gross.category == "cat.introduced"
    gross = _decide(svc, gross, Action.PROPOSE, "Gross follows the corrected basic salary", value="8600.00")
    _decide(svc, gross, Action.ACCEPT)
    # the other cases: retain the first duplicate, fix the allowance typo, confirm the rest
    dup = case_of(svc, op, "PAYROLL_DUPLICATE", "E003")
    _decide(svc, _decide(svc, dup, Action.PROPOSE, "same record exported twice", retain=4), Action.ACCEPT)
    bad = case_of(svc, op, "PAYROLL_INVALID_AMOUNT", "E004")
    _decide(svc, _decide(svc, bad, Action.PROPOSE, "letter O typed for zero", value="1750.00"), Action.ACCEPT)
    _resolve_rest(svc, op)

    rep = evaluate(svc, op, ds)
    assert rep.ready, [(c.id, c.status) for c in rep.checks]
    pkg = generate_package(svc, op, ds, "en", "Tester")
    assert pkg.status == "valid"
    folder = Path(pkg.folder)
    rows = _sheet_rows(folder / "Payroll_Proposed_For_Import.xlsx")
    assert rows[0] == PAY_HEAD
    body = {(r[0], i): r for i, r in enumerate(rows[1:])}
    e002 = next(r for (k, _i), r in body.items() if k == "E002")
    assert Decimal(str(e002[2])) == Decimal("6600.00")  # corrected basic salary, exact
    assert Decimal(str(e002[5])) == Decimal("8600.00")  # corrected gross
    assert [r[0] for r in rows[1:]] == [
        "E001",
        "E002",
        "E003",
        "E004",
        "0005",
    ]  # duplicate removed, zero kept
    e004 = next(r for r in rows[1:] if r[0] == "E004")
    assert Decimal(str(e004[3])) == Decimal("1750.00")
    # totals of the proposed file, written out by hand from the inputs and the accepted decisions
    assert sum(Decimal(str(r[2])) for r in rows[1:]) == Decimal("5000.00") + Decimal("6600.00") + Decimal(
        "4500.00"
    ) + Decimal("7000.00") + Decimal("5200.50")
    # the original payroll file is unchanged
    assert fingerprint(src) == before
    # the audit history keeps the decision with its reason and the reviewer label
    hist = svc.store.decisions(change.id)
    assert [d.action for d in hist] == ["propose_correction", "accept_for_output"]
    assert hist[0].reason == "Increase approved is 10 %, not 25 %" and hist[0].entered_by == "Tester"
    assert hist[0].from_state == "open" and hist[1].to_state == "accepted_for_output"
    changes = _sheet_rows(folder / "Payroll_Changes.xlsx")
    assert {(r[2], r[5], r[6], r[7]) for r in changes[1:]} >= {
        ("E002", "Basic Salary", "7500.00", "6600.00"),
        ("E002", "Gross Pay", "9500.00", "8600.00"),
        ("E004", "Housing Allowance", "1750.0O", "1750.00"),
    }
    manifest = json.loads((folder / "Package_Manifest.json").read_text("utf-8"))
    assert manifest["status"] == "valid"
    assert manifest["reconciliation"] == {
        "source_records": 6,
        "output_records": 5,
        "excluded_records": 1,
        "changed_cells": 3,
    }
    # fingerprints, ids and times are random or time-dependent and may contain any digits: leave them out
    text = re.sub(r"\d{4}-\d\d-\d\dT[\d:.+-]+|[0-9a-f]{8,}", "", json.dumps(manifest))
    for private in ("Omar Saleh", "6600", "7500", "Lina"):  # no employee data in the manifest
        assert private not in text
    for o in manifest["outputs"]:
        assert fingerprint(folder / o["file"])[1] == o["sha256"]
    assert svc.store.operation(op.id).closing_state == ClosingState.PREPARED


# --------------------------------------------------------------------------- scenario B
def test_scenario_b_duplicate_row_needs_an_explicit_decision(tmp_path: Path) -> None:
    svc, op, ds = _ready_operation(tmp_path)
    out = svc.proposed_output(op, ds)
    assert out.output_rows == 6 and not out.excluded  # nothing excluded before a decision
    dup = case_of(svc, op, "PAYROLL_DUPLICATE", "E003")
    with pytest.raises(C.DecisionError):  # the kept record must be one of the duplicate rows
        _decide(svc, dup, Action.PROPOSE, "keep", retain=6)
    dup = _decide(svc, dup, Action.PROPOSE, "second export is the corrected one", retain=5)
    assert svc.proposed_output(op, ds).output_rows == 6  # a proposal alone changes nothing
    dup = _decide(svc, dup, Action.ACCEPT)
    out = svc.proposed_output(op, ds)
    assert out.output_rows == 5 and [e.row for e in out.excluded] == [4]
    assert out.reconciled
    assert 5 in out.df["__row__"].to_list() and 4 not in out.df["__row__"].to_list()
    # both source rows stay referenced in the decision history and the case
    assert svc.store.case(dup.id).rows == [4, 5]
    assert svc.store.decisions(dup.id)[0].retain_row == 5
    # batch actions can never accept or exclude
    with pytest.raises(C.DecisionError):
        C.batch_decide(svc.store, [dup.id], Action.ACCEPT, "x")


# --------------------------------------------------------------------------- scenario E
def test_scenario_e_unresolved_critical_cases_block_the_package(tmp_path: Path) -> None:
    svc, op, ds = _ready_operation(tmp_path)
    rep = evaluate(svc, op, ds)
    assert not rep.ready
    crit = rep.check("critical_reviewed")
    assert crit.status == "fail"
    expected = {c.id for c in svc.cases_for(op) if c.critical}
    assert set(crit.blockers) == expected
    with pytest.raises(PackageError):
        generate_package(svc, op, ds)
    assert svc.store.packages(op.id) == []
    # deferring a critical case does not make it harmless
    change = case_of(svc, op, "PAYROLL_UNEXPECTED_CHANGE", "E002")
    change = _decide(svc, change, Action.DEFER, "waiting for HR manager")
    assert change.id in evaluate(svc, op, ds).check("critical_reviewed").blockers
    with pytest.raises(C.DecisionError):  # no exception/override for a critical case
        _decide(svc, change, Action.EXCEPTION, "not important")
    # resolving the blockers updates readiness
    _decide(svc, change, Action.CONFIRM, "increase approved by letter 2026-09-28")
    dup = case_of(svc, op, "PAYROLL_DUPLICATE", "E003")
    _decide(svc, _decide(svc, dup, Action.PROPOSE, "dup", retain=4), Action.ACCEPT)
    bad = case_of(svc, op, "PAYROLL_INVALID_AMOUNT", "E004")
    _decide(svc, _decide(svc, bad, Action.PROPOSE, "typo", value="1750.00"), Action.ACCEPT)
    _resolve_rest(svc, op)
    rep = evaluate(svc, op, ds)
    assert rep.ready, [(c.id, c.status, c.blockers) for c in rep.checks]
    assert svc.refresh_state(op.id, ds) == ClosingState.READY
    assert generate_package(svc, op, ds).status == "valid"


# --------------------------------------------------------------------------- scenario F
def test_scenario_f_changed_source_makes_results_stale(tmp_path: Path) -> None:
    svc, op, ds = _ready_operation(tmp_path)
    change = case_of(svc, op, "PAYROLL_UNEXPECTED_CHANGE", "E002")
    _decide(svc, change, Action.CONFIRM, "approved")
    dup = case_of(svc, op, "PAYROLL_DUPLICATE", "E003")
    _decide(svc, _decide(svc, dup, Action.PROPOSE, "dup", retain=4), Action.ACCEPT)
    bad = case_of(svc, op, "PAYROLL_INVALID_AMOUNT", "E004")
    _decide(svc, _decide(svc, bad, Action.PROPOSE, "typo", value="1750.00"), Action.ACCEPT)
    _resolve_rest(svc, op)
    first = generate_package(svc, op, ds)
    first_folder = Path(first.folder)
    assert svc.store.operation(op.id).closing_state == ClosingState.PREPARED

    # someone edits the current payroll after the package was generated
    edited = [list(r) for r in CURRENT]
    edited[0][2], edited[0][5] = "5100.00", "6850.00"  # basic +2 % and the matching gross
    write_xlsx(Path(svc.store.active_file(op.id, "current").path), {"Payroll": (PAY_HEAD, edited)})
    states = svc.file_states(svc.store.operation(op.id))
    assert states["current"].status == "changed"
    with pytest.raises(SourceChangedError):  # never substituted silently
        svc.load_registered(svc.store.active_file(op.id, "current"))
    rep = evaluate(svc, svc.store.operation(op.id), None)
    assert rep.check("import_integrity").status == "fail" and not rep.ready
    # the earlier package stays on disk and in the history
    assert first_folder.is_dir() and (first_folder / "Package_Manifest.json").exists()
    assert [p.id for p in svc.store.packages(op.id)] == [first.id]

    # accepting the new version: the package is stale and the operation is reopened
    from hrflow.importers.loader import ImportRequest
    from hrflow.operations.service import import_file

    req = ImportRequest(svc.store.active_file(op.id, "current").path)
    new_ds, size, sha = import_file(req)
    svc.register(svc.store.operation(op.id), "current", req, new_ds, size, sha, "Tester")
    op = svc.store.operation(op.id)
    assert op.closing_state == ClosingState.REOPENED
    assert [p.id for p in stale_packages(svc, op)] == [first.id]
    ds["current"] = new_ds
    rep = evaluate(svc, op, ds)
    assert rep.check("processing_current").status == "fail"  # results must be regenerated
    _confirm_mapping(svc, op, ds)  # a new file version is checked again before it can run
    run(svc, svc.store.operation(op.id), ds)
    # E001 now changed by 2 % (below the threshold): nothing new; earlier decisions still apply
    rep = evaluate(svc, svc.store.operation(op.id), ds)
    assert rep.ready, [
        (c.id, c.status, c.params, c.blockers) for c in rep.checks if c.status not in ("pass", "na")
    ]
    second = generate_package(svc, svc.store.operation(op.id), ds)
    assert second.version == 2 and Path(second.folder) != first_folder and first_folder.is_dir()
    assert svc.store.operation(op.id).closing_state == ClosingState.PREPARED


def test_changed_value_reopens_a_decided_case(tmp_path: Path) -> None:
    svc, op, ds = _ready_operation(tmp_path)
    bad = case_of(svc, op, "PAYROLL_INVALID_AMOUNT", "E004")
    bad = _decide(svc, _decide(svc, bad, Action.PROPOSE, "typo", value="1750.00"), Action.ACCEPT)
    edited = [list(r) for r in CURRENT]
    edited[4][3] = "17S0.00"  # a different invalid value: the accepted fix no longer refers to it
    files = write_files(tmp_path / "v2", edited)
    from hrflow.importers.loader import ImportRequest
    from hrflow.operations.service import import_file

    req = ImportRequest(str(files["current"]))
    new_ds, size, sha = import_file(req)
    svc.register(op, "current", req, new_ds, size, sha, "Tester")
    ds["current"] = new_ds
    _confirm_mapping(svc, svc.store.operation(op.id), ds)
    run(svc, svc.store.operation(op.id), ds)
    again = svc.store.case(bad.id)
    assert again.state == CaseState.UNDER_REVIEW
    assert svc.store.decisions(bad.id)[-1].action == "system_source_changed"


# --------------------------------------------------------------------------- scenario G
def test_scenario_g_restart_keeps_decisions_and_ignores_repeated_clicks(tmp_path: Path) -> None:
    svc, op, _ds = _ready_operation(tmp_path)
    change = case_of(svc, op, "PAYROLL_UNEXPECTED_CHANGE", "E002")
    proposed = _decide(svc, change, Action.PROPOSE, "contract", value="6600.00")
    # a second click from the same (now outdated) screen records nothing
    with pytest.raises(StaleVersionError):
        _decide(svc, change, Action.PROPOSE, "contract", value="6600.00")
    # proposing the same value again on the current version changes nothing either
    same = C.decide(
        svc.store, proposed.id, Action.PROPOSE, proposed.version, "contract", "Tester", value="6600.00"
    )
    assert same.version == proposed.version
    assert len(svc.store.decisions(change.id)) == 1
    db = svc.store.path
    svc.store.close()

    store2 = OperationStore(db)  # the application is started again
    assert store2.integrity_ok()
    op2 = store2.operation(op.id)
    assert op2.name == op.name
    c2 = store2.case(change.id)
    assert c2.state == CaseState.PROPOSED and c2.proposed_value == "6600.00"
    assert len(store2.decisions(change.id)) == 1
    others = [c for c in store2.cases(op.id) if c.id != change.id]
    assert all(c.state == CaseState.OPEN for c in others)
    store2.close()


def test_history_is_append_only(tmp_path: Path) -> None:
    svc, op, _ds = _ready_operation(tmp_path)
    change = case_of(svc, op, "PAYROLL_UNEXPECTED_CHANGE", "E002")
    _decide(svc, change, Action.CONFIRM, "approved")
    with pytest.raises(sqlite3.DatabaseError):
        svc.store.conn.execute("UPDATE decisions SET reason = 'changed'")
    with pytest.raises(sqlite3.DatabaseError):
        svc.store.conn.execute("DELETE FROM decisions")
    with pytest.raises(sqlite3.DatabaseError):
        svc.store.conn.execute("DELETE FROM audit_events")
    # deleting the whole operation is the one way to remove its history
    svc.store.delete_operation(op.id)
    assert svc.store.conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 0
    assert svc.store.operations() == []


def test_invalid_transitions_are_refused(tmp_path: Path) -> None:
    svc, op, _ds = _ready_operation(tmp_path)
    change = case_of(svc, op, "PAYROLL_UNEXPECTED_CHANGE", "E002")
    with pytest.raises(C.DecisionError):
        _decide(svc, change, Action.ACCEPT)  # nothing proposed yet
    new = case_of(svc, op, "PAYROLL_INVALID_AMOUNT", "E004")
    with pytest.raises(C.DecisionError):
        _decide(svc, new, Action.CONFIRM, "")  # a critical confirmation needs a reason
    with pytest.raises(C.DecisionError):
        _decide(svc, new, Action.PROPOSE, "same", value="1750.0O")  # identical to the original


def test_batch_refuses_critical_and_allows_safe_actions(tmp_path: Path) -> None:
    svc, op, _ds = _ready_operation(tmp_path)
    ids = [c.id for c in svc.cases_for(op)]
    changed, refused = C.batch_decide(svc.store, ids, Action.CONFIRM, "reviewed together")
    crit = {c.id for c in svc.cases_for(op) if c.critical}
    assert set(refused) >= crit
    assert changed == len(ids) - len(refused)
    changed, refused = C.batch_decide(svc.store, ids, Action.REVIEW, "")
    assert all(svc.store.case(i).state in (CaseState.UNDER_REVIEW, CaseState.CONFIRMED) for i in ids)


# --------------------------------------------------------------------------- scenario H
def test_scenario_h_gross_into_basic_salary_needs_review(tmp_path: Path) -> None:
    from hrflow.operations.bridge import BridgeProfile, DestColumn, transform

    _svc, _op, ds = _ready_operation(tmp_path)
    prof = BridgeProfile(
        name="Generic import",
        columns=[
            DestColumn("EmpNo", source="Employee ID", required=True),
            DestColumn("BasicSalary", source="Gross Pay", type="decimal", fmt="2", required=True),
        ],
        key_columns=["EmpNo"],
    )
    res = transform(ds["current"].df, prof)
    assert [i.code for i in res.confirmations] == ["bridge.money_role_mismatch"]
    assert not res.ok  # a misleading financial file is never produced silently
    prof.confirmed_roles = ["BasicSalary"]
    assert not transform(ds["current"].df, prof).confirmations


def test_mapping_that_conflicts_blocks_the_run(tmp_path: Path) -> None:
    svc, op, ds = make_operation(tmp_path)
    m = svc.store.mapping(op.id, "current")
    m["components"] = [*m.get("components", []), "Gross Pay"]  # gross as its own component
    svc.store.save_mapping(op.id, "current", m)
    review = svc.mapping_review(op, ds, svc.store.mappings(op.id))
    assert review.blocked
    from hrflow.core.errors import ConfigError

    with pytest.raises(ConfigError):
        svc.compute(svc.store.operation(op.id), ds)
    assert evaluate(svc, svc.store.operation(op.id), ds).check("mappings_verified").status == "fail"


def test_audit_log_csv_matches_decisions(tmp_path: Path) -> None:
    svc, op, ds = _ready_operation(tmp_path)
    dup = case_of(svc, op, "PAYROLL_DUPLICATE", "E003")
    _decide(svc, _decide(svc, dup, Action.PROPOSE, "dup", retain=4), Action.ACCEPT)
    bad = case_of(svc, op, "PAYROLL_INVALID_AMOUNT", "E004")
    _decide(svc, _decide(svc, bad, Action.PROPOSE, "typo", value="1750.00"), Action.ACCEPT)
    _resolve_rest(svc, op)
    pkg = generate_package(svc, op, ds)
    with (Path(pkg.folder) / "Change_Audit_Log.csv").open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    assert len(rows) - 1 == len(svc.store.all_decisions(op.id))
    assert any(r[1] == dup.id and r[7] == "4" for r in rows[1:])


def test_ops_d02_accepted_value_that_leaves_the_issue_blocks_closing(tmp_path: Path) -> None:
    current = [list(r) for r in CURRENT]
    current[0][5] = "6800.00"  # E001 gross does not equal 5000 + 1250 + 500
    svc, op, ds = make_operation(tmp_path, write_files(tmp_path / "in2", current))
    m = svc.store.mapping(op.id, "current") or {}
    m.update(gross="Gross Pay", components=["Basic Salary", "Housing Allowance", "Transport Allowance"])
    svc.store.save_mapping(op.id, "current", m)
    _confirm_mapping(svc, op, ds)  # the formula holds for fewer rows: the column check asks to confirm
    run(svc, svc.store.operation(op.id), ds)
    op = svc.store.operation(op.id)
    total = case_of(svc, op, "PAYROLL_TOTAL_MISMATCH", "E001")
    total = _decide(
        svc, _decide(svc, total, Action.PROPOSE, "typo", value="6790.00"), Action.ACCEPT
    )  # still wrong
    dup = case_of(svc, op, "PAYROLL_DUPLICATE", "E003")
    _decide(svc, _decide(svc, dup, Action.PROPOSE, "dup", retain=4), Action.ACCEPT)
    bad = case_of(svc, op, "PAYROLL_INVALID_AMOUNT", "E004")
    _decide(svc, _decide(svc, bad, Action.PROPOSE, "typo", value="1750.00"), Action.ACCEPT)
    _resolve_rest(svc, op)
    gate = evaluate(svc, op, ds).check("output_recheck")
    assert gate.status == "fail" and gate.blockers == [total.id] and gate.params["ineffective"] == 1
    fixed = _decide(svc, svc.store.case(total.id), Action.REOPEN, "wrong total entered")
    _decide(svc, _decide(svc, fixed, Action.PROPOSE, "5000 + 1250 + 500", value="6750.00"), Action.ACCEPT)
    assert evaluate(svc, op, ds).ready


def test_ops_d05_summary_pdf_does_not_claim_a_verification_that_runs_later(tmp_path: Path) -> None:
    from pypdf import PdfReader

    svc, op, ds = _ready_operation(tmp_path)
    dup = case_of(svc, op, "PAYROLL_DUPLICATE", "E003")
    _decide(svc, _decide(svc, dup, Action.PROPOSE, "dup", retain=4), Action.ACCEPT)
    bad = case_of(svc, op, "PAYROLL_INVALID_AMOUNT", "E004")
    _decide(svc, _decide(svc, bad, Action.PROPOSE, "typo", value="1750.00"), Action.ACCEPT)
    _resolve_rest(svc, op)
    pkg = generate_package(svc, op, ds)
    text = " ".join(
        p.extract_text() for p in PdfReader(Path(pkg.folder) / "Monthly_Closing_Summary.pdf").pages
    )
    text = " ".join(text.split())
    assert "Export contents verified (after writing) Checked after this summary was written" in text
    assert "not a payment instruction" in text
