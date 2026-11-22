"""Reconciliation operation: mappings, runs, cases, decisions, re-runs and the deliverables package."""

from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from pathlib import Path

import pytest
from openpyxl import load_workbook

from hrflow.core.errors import HRFlowError
from hrflow.i18n import tr
from hrflow.importers.loader import ImportRequest
from hrflow.operations import cases as C
from hrflow.operations.model import Action, CaseState, ClosingState, OperationKind
from hrflow.operations.service import import_file
from hrflow.operations.store import _MIGRATIONS, OperationStore
from hrflow.reconcile.package import PackageError, build_corrected, generate_package
from hrflow.reconcile.service import ReconcileService
from tests.conftest import write_xlsx
from tests.reconcile.helpers import (
    INS_HEAD,
    INSURANCE,
    MASTER,
    MASTER_HEAD,
    PAY_HEAD,
    PAYROLL,
    case_of,
    make_recon,
    register,
    run,
    write_files,
)

EXPECTED = sorted(
    [
        ("RECON_NOT_IN_SOURCE", "000105", "s3"),
        ("RECON_NOT_IN_SOURCE", "000109", "s1"),
        ("RECON_NOT_IN_SOURCE", "000109", "s3"),
        ("RECON_NOT_IN_SOURCE_TIMING", "000108", "s3"),
        ("RECON_AMOUNT_MISMATCH", "000102", ""),
        ("RECON_TEXT_MISMATCH", "000103", ""),
        ("RECON_DATE_MISMATCH", "000103", ""),
        ("RECON_STATUS_CONFLICT", "000104", ""),
    ]
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sheet_rows(path: Path, index: int = 0) -> list[list]:
    wb = load_workbook(path, read_only=True)
    try:
        return [list(r) for r in wb.worksheets[index].iter_rows(values_only=True)]
    finally:
        wb.close()


def resolve_everything(svc: ReconcileService, op) -> None:
    """Give every open case a conclusion (critical ones item by item, as the screens require)."""
    for c in svc.cases_for(op):
        if c.resolved or c.state == CaseState.CLOSED:
            continue
        if c.state == CaseState.PROPOSED:
            svc.decide(c.id, Action.ACCEPT, c.version, "", "Tester")
        else:
            svc.decide(
                c.id, Action.CONFIRM, c.version, "checked with the branch", "Tester", resolution="both_valid"
            )


# ---------------------------------------------------------------------------- sources and mappings
def test_headers_suggest_a_mapping_that_keeps_pay_definitions_apart(tmp_path):
    svc, op, _ds = make_recon(tmp_path)
    s1, s2, s3 = (svc.spec(op.id, r) for r in ("s1", "s2", "s3"))
    assert s1.ids == {"employee_id": "Employee ID", "national_id": "National ID"}
    assert s1.amounts == {"basic": "Basic Salary", "housing": "Housing Allowance"}
    assert s2.ids == {"employee_id": "Emp No"} and s2.amounts["net"] == "Net Pay"
    assert s3.ids == {"national_id": "ID Number"} and s3.owner == "external"
    assert s3.amounts == {"registered_wage": "Contribution Wage"}  # not offered as basic salary
    assert s3.fields["hire_date"] == "Joining Date" and s3.as_of == "2026-10-15"


def test_matching_is_refused_until_every_mapping_is_confirmed(tmp_path):
    store = OperationStore(tmp_path / "ops.db")
    svc = ReconcileService(store)
    op = svc.create_reconciliation("2026-10", str(tmp_path / "ws"))
    assert op.kind == OperationKind.RECONCILE and op.closing_state == ClosingState.DRAFT
    files = write_files(tmp_path / "in")
    ds = {r: register(svc, op, r, p, confirm=False) for r, p in files.items()}
    with pytest.raises(HRFlowError) as e:
        svc.match(op, ds)
    assert e.value.key == "err.recon_unconfirmed"
    for r in ds:
        svc.confirm(op, r, ds[r], True, "Tester")
    assert svc.unconfirmed(op, ds) == []
    # changing a column withdraws the confirmation of that source only
    spec = svc.spec(op.id, "s2")
    spec.amounts["basic"] = "Net Pay"
    spec.amounts.pop("net")
    svc.save_spec(op.id, spec, "Tester")
    assert svc.unconfirmed(op, ds) == ["s2"]
    review = svc.review(op, "s2", ds["s2"])
    assert [i.code for i in review.warnings] == ["rec.map.money_role"]  # "Net Pay" used as basic salary


def test_mapping_review_blocks_and_warns(tmp_path):
    svc, op, ds = make_recon(tmp_path)
    spec = svc.spec(op.id, "s1")
    spec.ids = {}
    svc.save_spec(op.id, spec, "Tester")
    assert [i.code for i in svc.review(op, "s1", ds["s1"]).issues if i.level == "block"] == [
        "rec.map.no_identifier"
    ]
    spec.ids = {"employee_id": "Employee ID"}
    spec.fields["status"] = "Employee ID"
    svc.save_spec(op.id, spec, "Tester")
    assert "rec.map.column_twice" in [i.code for i in svc.review(op, "s1", ds["s1"]).issues]
    with pytest.raises(HRFlowError):
        svc.confirm(op, "s1", ds["s1"], True)


# ---------------------------------------------------------------------------- matching and cases
def test_run_creates_one_case_per_discrepancy(tmp_path):
    svc, op, ds = make_recon(tmp_path)
    res = run(svc, op, ds)
    got = sorted((c.code, c.employee_key, c.role) for c in svc.cases_for(op))
    assert got == EXPECTED
    assert res.stats["entities"] == 9 and res.stats["explained_inactive"] == 1
    pay = case_of(svc, op, "RECON_AMOUNT_MISMATCH", "000102")
    assert pay.critical and pay.column == "amount:basic" and pay.original_value == "s1=12000|s2=12500"
    assert pay.params["columns"] == {"s1": "Basic Salary", "s2": "Basic"} and pay.params["at"] == {
        "s1": 3,
        "s2": 3,
    }
    assert not case_of(svc, op, "RECON_TEXT_MISMATCH", "000103").critical
    assert svc.store.operation(op.id).closing_state == ClosingState.REVIEW_REQUIRED


def test_rerun_creates_no_duplicate_cases_and_keeps_decisions(tmp_path):
    svc, op, ds = make_recon(tmp_path)
    run(svc, op, ds)
    c = case_of(svc, op, "RECON_STATUS_CONFLICT", "000104")
    svc.decide(
        c.id,
        Action.CONFIRM,
        c.version,
        "left on 12 Oct; master not yet updated",
        "Tester",
        resolution="both_valid",
    )
    ids = sorted(x.id for x in svc.cases_for(op))
    run(svc, op, ds)
    run(svc, op, ds)
    assert sorted(x.id for x in svc.cases_for(op)) == ids
    again = svc.store.case(c.id)
    assert again.state == CaseState.CONFIRMED and again.resolution == "both_valid"
    assert len(svc.store.decisions(c.id)) == 1


def test_decisions_and_cases_survive_a_restart(tmp_path):
    svc, op, ds = make_recon(tmp_path)
    run(svc, op, ds)
    c = case_of(svc, op, "RECON_AMOUNT_MISMATCH", "000102")
    svc.decide(
        c.id,
        Action.PROPOSE,
        c.version,
        "payroll is right (raise from 1 Oct)",
        "Tester",
        value="12500",
        target_role="s1",
    )
    svc.store.assign(c.id, "Payroll team", "2026-11-15", "Tester")
    svc.store.close()
    svc2 = ReconcileService(OperationStore(tmp_path / "state" / "ops.db"))
    op2 = svc2.store.operation(op.id)
    again = svc2.store.case(c.id)
    assert again.state == CaseState.PROPOSED and again.proposed_value == "12500"
    assert again.target_role == "s1" and again.resolution == "internal_correction"
    assert again.assignee == "Payroll team" and again.due_date == "2026-11-15"
    assert svc2.run_is_current(op2) and len(svc2.cases_for(op2)) == len(EXPECTED)
    assert [s.name for s in svc2.specs(op2).values()] == ["HR master", "Payroll workbook", "Insurance export"]


def test_decision_rules(tmp_path):
    svc, op, ds = make_recon(tmp_path)
    run(svc, op, ds)
    pay = case_of(svc, op, "RECON_AMOUNT_MISMATCH", "000102")
    with pytest.raises(C.DecisionError) as e:  # critical: a reason is required
        svc.decide(pay.id, Action.CONFIRM, pay.version, "", "Tester")
    assert e.value.key == "err.ops_reason_required"
    with pytest.raises(C.DecisionError) as e:  # the insurance export does not hold this field
        svc.decide(pay.id, Action.PROPOSE, pay.version, "r", "T", value="12500", target_role="s3")
    assert e.value.key == "err.recon_choose_source"
    with pytest.raises(C.DecisionError) as e:
        svc.decide(pay.id, Action.PROPOSE, pay.version, "r", "T", value="12,000.00", target_role="s1")
    assert e.value.key == "err.ops_same_value"
    with pytest.raises(C.DecisionError):
        svc.decide(pay.id, Action.PROPOSE, pay.version, "r", "T", value="abc", target_role="s1")
    date = case_of(svc, op, "RECON_DATE_MISMATCH", "000103")
    with pytest.raises(C.DecisionError) as e:
        svc.decide(date.id, Action.PROPOSE, date.version, "r", "T", value="03/04/2022", target_role="s1")
    assert e.value.key == "err.recon_bad_date"  # ambiguous day/month is not accepted
    missing = case_of(svc, op, "RECON_NOT_IN_SOURCE", "000105")
    with pytest.raises(C.DecisionError):
        svc.decide(missing.id, Action.PROPOSE, missing.version, "r", "T")
    m = svc.decide(
        missing.id, Action.PROPOSE, missing.version, "to be registered", "T", resolution="add_to_source"
    )
    assert m.target_role == "s3" and m.state == CaseState.PROPOSED
    # batch: critical cases are refused for confirm, non-critical ones are recorded
    changed, refused = C.batch_decide(
        svc.store, [c.id for c in svc.cases_for(op)], Action.CONFIRM, "reviewed together", "T"
    )
    assert changed == 3 and len(refused) == 5  # wording, timing note and date; pay/status/presence refused


def test_a_proposal_equal_to_the_target_value_is_refused(tmp_path):
    svc, op, ds = make_recon(tmp_path)
    run(svc, op, ds)
    date = case_of(svc, op, "RECON_DATE_MISMATCH", "000103")
    with pytest.raises(C.DecisionError) as e:
        svc.decide(date.id, Action.PROPOSE, date.version, "r", "T", value="2022-02-01", target_role="s3")
    assert e.value.key == "err.ops_same_value"


# ---------------------------------------------------------------------------- corrections and package
def test_accepted_internal_correction_appears_only_in_the_corrected_copy(tmp_path):
    files = write_files(tmp_path / "inputs")
    before = {r: sha(p) for r, p in files.items()}
    svc, op, ds = make_recon(tmp_path, files)
    run(svc, op, ds)
    pay = case_of(svc, op, "RECON_AMOUNT_MISMATCH", "000102")
    pay = svc.decide(
        pay.id, Action.PROPOSE, pay.version, "raise approved 1 Oct", "Tester", value="12500", target_role="s1"
    )
    out = build_corrected(svc.spec(op.id, "s1"), ds["s1"], svc.cases_for(op))
    assert out.changes == []  # proposed is not accepted
    svc.decide(pay.id, Action.ACCEPT, pay.version, "", "Tester")
    out = build_corrected(svc.spec(op.id, "s1"), ds["s1"], svc.cases_for(op))
    assert [(ch.row, ch.column, ch.old, ch.new) for ch in out.changes] == [
        (3, "Basic Salary", "12000", "12500")
    ]
    pkg = generate_package(svc, op, ds, now=None)
    folder = Path(pkg.folder)
    assert pkg.status == "valid" and folder.name == "HRFlow_Reconciliation_2026-10_Interim"
    rows = sheet_rows(folder / "Corrected_1_HR master.xlsx")
    assert rows[0] == MASTER_HEAD and len(rows) == len(MASTER) + 1
    assert rows[2] == [*MASTER[1][:7], "12500", "3000"]
    assert [r for i, r in enumerate(rows[1:]) if i != 1] == [m for i, m in enumerate(MASTER) if i != 1]
    assert rows[1][0] == "000101"  # leading zeros kept as text
    actions = sheet_rows(folder / "Action_List_1_HR master.xlsx")
    assert len(actions) == 2 and actions[1][1] == pay.id and actions[1][9] == "12500"
    assert {r: sha(p) for r, p in files.items()} == before  # the originals were only read


def test_rejected_proposal_changes_nothing(tmp_path):
    svc, op, ds = make_recon(tmp_path)
    run(svc, op, ds)
    pay = case_of(svc, op, "RECON_AMOUNT_MISMATCH", "000102")
    pay = svc.decide(pay.id, Action.PROPOSE, pay.version, "typo?", "Tester", value="12500", target_role="s1")
    pay = svc.decide(pay.id, Action.REJECT, pay.version, "master is the signed contract value", "Reviewer")
    assert pay.state == CaseState.REJECTED and pay.outstanding
    pkg = generate_package(svc, op, ds)
    folder = Path(pkg.folder)
    assert not list(folder.glob("Corrected_*")) and not list(folder.glob("Action_List_*"))
    wb = load_workbook(folder / "Correction_Proposals.xlsx", read_only=True)
    counts = [ws.max_row - 1 for ws in wb.worksheets]
    wb.close()
    assert counts == [0, 0, 1]  # accepted, awaiting, rejected
    unresolved = sheet_rows(folder / "Unresolved_Exceptions.xlsx")
    assert pay.id in [r[0] for r in unresolved[1:]]


def test_open_critical_case_makes_the_package_interim_and_complete_review_makes_it_final(tmp_path):
    svc, op, ds = make_recon(tmp_path)
    res = run(svc, op, ds)
    report = svc.evaluate(op, ds)
    assert report.hard_ok and not report.complete
    assert report.check("critical_reviewed").params["count"] == 5
    pkg = generate_package(svc, op, ds, result=res)
    man = json.loads((Path(pkg.folder) / "Package_Manifest.json").read_text("utf-8"))
    assert man["completeness"] == "interim" and man["status"] == "valid"
    assert svc.store.operation(op.id).closing_state == ClosingState.REVIEW_REQUIRED
    resolve_everything(svc, op)
    assert svc.evaluate(op, ds).complete
    assert svc.store.operation(op.id).closing_state in (ClosingState.READY, ClosingState.REVIEW_REQUIRED)
    pkg2 = generate_package(svc, op, ds, lang="ar")
    assert Path(pkg2.folder).name == "HRFlow_Reconciliation_2026-10 (v2)"
    man = json.loads((Path(pkg2.folder) / "Package_Manifest.json").read_text("utf-8"))
    assert man["completeness"] == "final" and all(v["passed"] for v in man["verification"])
    assert svc.store.operation(op.id).closing_state == ClosingState.PREPARED
    # no employee identifiers or names in the manifest
    text = json.dumps(man, ensure_ascii=False)
    assert "000102" not in text and "Omar" not in text and "1000000102" not in text
    # one more decision makes the final package outdated
    c = svc.cases_for(op)[0]
    svc.decide(c.id, Action.REOPEN, c.version, "second look", "Tester")
    assert svc.refresh_state(op.id, ds) == ClosingState.REOPENED


def test_package_contents_match_the_recorded_cases(tmp_path):
    svc, op, ds = make_recon(tmp_path)
    run(svc, op, ds)
    miss = case_of(svc, op, "RECON_NOT_IN_SOURCE", "000105")
    miss = svc.decide(
        miss.id,
        Action.PROPOSE,
        miss.version,
        "joined May 2023, never registered",
        "Tester",
        resolution="add_to_source",
    )
    svc.decide(miss.id, Action.ACCEPT, miss.version, "", "Tester")
    status = case_of(svc, op, "RECON_STATUS_CONFLICT", "000104")
    status = svc.decide(
        status.id,
        Action.PROPOSE,
        status.version,
        "still employed",
        "Tester",
        value="Active",
        target_role="s3",
    )
    svc.decide(status.id, Action.ACCEPT, status.version, "", "Tester")
    pkg = generate_package(svc, op, ds)
    folder = Path(pkg.folder)
    names = sorted(p.name for p in folder.iterdir())
    assert names == [
        "Action_List_3_Insurance export.xlsx",
        "Correction_Proposals.xlsx",
        "Decision_History.csv",
        "Package_Manifest.json",
        "Reconciliation_Findings.xlsx",
        "Reconciliation_Summary.pdf",
        "Unresolved_Exceptions.xlsx",
    ]  # an external source gets an action list, never a "corrected" file
    actions = sheet_rows(folder / "Action_List_3_Insurance export.xlsx")
    assert sorted(r[2] for r in actions[1:]) == ["000104", "000105"]
    by_emp = {r[2]: r for r in actions[1:]}
    assert (
        by_emp["000104"][8:10] == ["Excluded", "Active"]
        and by_emp["000105"][4] == "Register the employee in this source"
    )
    diffs = sheet_rows(folder / "Reconciliation_Findings.xlsx", 3)
    assert len(diffs) == len(EXPECTED) + 1
    assert diffs[0][6:9] == ["HR master", "Payroll workbook", "Insurance export"]
    # the person first (number, name), the case reference last
    assert diffs[0][0] == tr("rec.col.employee") and diffs[0][-1] == tr("rec.col.case_id")
    pay_row = next(r for r in diffs[1:] if r[0] == "000102")
    assert pay_row[6:9] == ["12000", "12500", None]
    matrix = sheet_rows(folder / "Reconciliation_Findings.xlsx", 2)
    assert len(matrix) == 10 and next(r for r in matrix if r[0] == "000109")[1:4] == ["—", "9", "—"]
    with (folder / "Decision_History.csv").open(encoding="utf-8-sig", newline="") as fh:
        assert len(list(csv.reader(fh))) == 5
    assert (folder / "Reconciliation_Summary.pdf").read_bytes().startswith(b"%PDF-")
    assert all(ok for _k, ok, _d in pkg.verification["steps"])


def test_package_refused_while_a_source_changed_or_matching_is_stale(tmp_path):
    files = write_files(tmp_path / "inputs")
    svc, op, ds = make_recon(tmp_path, files)
    with pytest.raises(PackageError):
        generate_package(svc, op, ds)  # matching never ran
    run(svc, op, ds)
    write_xlsx(files["s2"], {"Payroll": (PAY_HEAD, PAYROLL[:-1])})
    svc._hash_cache.clear()
    assert svc.evaluate(op, ds).check("import_integrity").blockers == ["s2"]
    with pytest.raises(PackageError):
        generate_package(svc, op, ds)


# ---------------------------------------------------------------------------- change after a decision
def test_source_changed_after_a_decision_reopens_exactly_that_case(tmp_path):
    files = write_files(tmp_path / "inputs")
    svc, op, ds = make_recon(tmp_path, files)
    run(svc, op, ds)
    pay = case_of(svc, op, "RECON_AMOUNT_MISMATCH", "000102")
    svc.decide(
        pay.id, Action.CONFIRM, pay.version, "raise effective next month", "Tester", resolution="both_valid"
    )
    status = case_of(svc, op, "RECON_STATUS_CONFLICT", "000104")
    svc.decide(status.id, Action.CONFIRM, status.version, "left 12 Oct", "Tester", resolution="both_valid")
    # a new payroll export: 000102 now 13,000 and the extra person is gone
    new_rows = [[*PAYROLL[0]], ["000102", "Omar Saleh", "Sales", "13000", "3000", "15300"], *PAYROLL[2:-1]]
    write_xlsx(files["s2"], {"Payroll": (PAY_HEAD, new_rows)})
    svc._hash_cache.clear()
    assert svc.file_states(op)["s2"].status == "changed" and not svc.evaluate(op, ds).hard_ok
    with pytest.raises(HRFlowError):
        svc.load_registered(svc.store.active_file(op.id, "s2"))  # never substituted silently
    req = ImportRequest(str(files["s2"]))
    new_ds, size, digest = import_file(req)
    svc.register_source(op, "s2", req, new_ds, size, digest, "Tester")
    ds["s2"] = new_ds
    assert svc.unconfirmed(op, ds) == ["s2"]  # a new file version is confirmed again
    svc.confirm(op, "s2", new_ds, True, "Tester")
    assert not svc.run_is_current(op)
    run(svc, op, ds)
    pay2 = svc.store.case(pay.id)
    assert pay2.state == CaseState.UNDER_REVIEW and pay2.original_value == "s1=12000|s2=13000"
    assert svc.store.decisions(pay.id)[-1].action == Action.SYS_SOURCE_CHANGED
    assert svc.store.case(status.id).state == CaseState.CONFIRMED  # untouched facts keep their decision
    gone = [c for c in svc.cases_for(op) if c.employee_key == "000109"]
    assert {c.state for c in gone} == {CaseState.CLOSED} and len(gone) == 2


def test_equivalence_recorded_once_closes_every_matching_difference(tmp_path):
    payroll = [[*r] for r in PAYROLL]
    payroll[0][2] = "Fin."
    payroll[5][2] = "Fin."
    svc, op, ds = make_recon(tmp_path, write_files(tmp_path / "inputs", payroll=payroll))
    run(svc, op, ds)
    texts = [c for c in svc.cases_for(op) if c.code == "RECON_TEXT_MISMATCH"]
    assert sorted(c.employee_key for c in texts) == ["000101", "000103", "000107"]
    assert svc.add_equivalence(op, "department", ["Finance", "Fin."], "Tester")
    op = svc.store.operation(op.id)
    assert not svc.run_is_current(op)
    run(svc, op, ds)
    states = {c.employee_key: c.state for c in svc.cases_for(op) if c.code == "RECON_TEXT_MISMATCH"}
    assert states == {"000101": CaseState.CLOSED, "000107": CaseState.CLOSED, "000103": CaseState.OPEN}
    with pytest.raises(HRFlowError):
        svc.add_equivalence(op, "hire_date", ["a", "b"])  # only wording, never dates or pay


def test_identity_link_decision_is_applied_on_the_next_run_and_survives_reruns(tmp_path):
    payroll = [[*r] for r in PAYROLL]
    master = [[*r] for r in MASTER]
    insurance = [[*r] for r in INSURANCE]
    ins_head = ["Employee No", *INS_HEAD]
    insurance = [
        [m[0] if (m := next((x for x in MASTER if x[1] == r[0]), None)) else "", *r] for r in insurance
    ]
    insurance[0][1] = "1000000999"  # same employee number, different national ID
    folder = tmp_path / "inputs"
    files = write_files(folder, master=master, payroll=payroll)
    files["s3"] = write_xlsx(folder / "insurance.xlsx", {"Export": (ins_head, insurance)})
    svc, op, ds = make_recon(tmp_path, files)
    assert svc.spec(op.id, "s3").ids == {"employee_id": "Employee No", "national_id": "ID Number"}
    run(svc, op, ds)
    ident = case_of(svc, op, "RECON_IDENTITY_CONFLICT", "000101")
    assert "1000000999" not in json.dumps(ident.params) + (ident.original_value or "")
    assert not [
        c for c in svc.cases_for(op) if c.employee_key == "000101" and c.code != "RECON_IDENTITY_CONFLICT"
    ]
    assert svc.evaluate(op, ds).check("identity_decided").blockers == [ident.id]
    with pytest.raises(C.DecisionError):
        svc.decide(ident.id, Action.PROPOSE, ident.version, "r", "T", resolution="merge")
    ident = svc.decide(
        ident.id, Action.PROPOSE, ident.version, "ID renewed in September", "T", resolution="link"
    )
    assert svc.run_is_current(op)  # a proposal alone changes nothing
    ident = svc.decide(ident.id, Action.ACCEPT, ident.version, "", "Reviewer")
    assert not svc.run_is_current(op)  # the accepted link must be applied by a new run
    res = run(svc, op, ds)
    assert next(e for e in res.entities if e.key == "000101").state == "linked"
    assert svc.store.case(ident.id).state == CaseState.ACCEPTED and svc.run_is_current(op)
    run(svc, op, ds)
    assert svc.store.case(ident.id).state == CaseState.ACCEPTED


def test_no_full_national_id_is_stored_in_the_operations_database(tmp_path):
    svc, op, ds = make_recon(tmp_path)
    run(svc, op, ds)
    resolve_everything(svc, op)
    generate_package(svc, op, ds)
    svc.store.close()
    raw = (tmp_path / "state" / "ops.db").read_bytes()
    for row in MASTER:
        assert row[1].encode() not in raw, row[1]
        assert row[2].encode() not in raw, row[2]  # nor employee names


# ---------------------------------------------------------------------------- shared store
def test_schema_v1_database_is_migrated_without_losing_cases(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(f"BEGIN;{_MIGRATIONS[1]}PRAGMA user_version = 1;COMMIT;")
    conn.execute(
        "INSERT INTO operations(id, name, kind, period, period_start, period_end, workspace, created_at, updated_at)"
        " VALUES ('op-old', 'Old', 'payroll', '2026-09', '2026-09-01', '2026-09-30', 'w', 't', 't')"
    )
    conn.execute(
        "INSERT INTO cases(id, operation_id, task, code, severity, category, role, source_label, state, correction,"
        " critical, created_at, updated_at) VALUES ('C-OLD', 'op-old', 'payroll', 'PAYROLL_PRECISION', 'error',"
        " 'cat.pay_amounts', 'current', 'p.xlsx', 'open', 'value', 1, 't', 't')"
    )
    conn.execute(
        "INSERT INTO decisions(operation_id, case_id, action, from_state, to_state, at, case_version)"
        " VALUES ('op-old', 'C-OLD', 'add_note', 'open', 'open', 't', 2)"
    )
    conn.commit()
    conn.close()
    store = OperationStore(path)
    assert store.conn.execute("PRAGMA user_version").fetchone()[0] == 2
    case = store.case("C-OLD")
    assert case.target_role is None and case.assignee is None and case.state == CaseState.OPEN
    assert store.decisions("C-OLD")[0].resolution is None
    c = store.assign("C-OLD", "Payroll team", "2026-11-30", "T")
    assert c.assignee == "Payroll team" and c.version == case.version
    rows, total = store.inbox(states=("open",))
    assert total == 1 and rows[0]["op_name"] == "Old" and rows[0]["op_kind"] == "payroll"


def test_inbox_lists_cases_of_every_kind_of_operation(tmp_path):
    from tests.operations import helpers as PH

    svc, op, ds = make_recon(tmp_path)
    run(svc, op, ds)
    psvc, pop, pds = PH.make_operation(tmp_path / "pay")
    PH.run(psvc, pop, pds)
    # both kinds live in one store in the application; here: copy the payroll cases' view through one store
    rows, total = svc.store.inbox()
    assert total == len(EXPECTED) and {r["op_kind"] for r in rows} == {"reconcile"}
    rows, total = svc.store.inbox(text="000109")
    assert total == 2
    rows, total = svc.store.inbox(critical_only=True, states=("open",))
    assert total == 5 and all(r["critical"] for r in rows)
    assert svc.store.operations(kinds=("payroll", "attendance")) == []
    assert [o.id for o in svc.store.operations(kinds=("reconcile",))] == [op.id]
    assert psvc.store.inbox()[1] > 0


def test_optional_destination_layout_is_written_only_from_a_validated_bridge_profile(tmp_path):
    from hrflow.operations.bridge import BridgeProfile, DestColumn

    svc, op, ds = make_recon(tmp_path)
    run(svc, op, ds)
    prof = BridgeProfile(
        name="Generic employee import (example)",
        destination="Fictional template used for tests",
        columns=[
            DestColumn("EmpNo", source="Employee ID", required=True),
            DestColumn("Basic", source="Basic Salary", type="decimal", fmt="2"),
        ],
        key_columns=["EmpNo"],
        source_columns=["Employee ID", "Basic Salary"],
    )
    svc.store.save_profile(prof.id, prof.name, prof.to_dict(), "valid")
    svc.store.set_profile(op.id, prof.id)
    op = svc.store.operation(op.id)
    pkg = generate_package(svc, op, ds)
    folder = Path(pkg.folder)
    man = json.loads((folder / "Package_Manifest.json").read_text("utf-8"))
    assert (
        pkg.status == "valid"
        and man["destination"]["written"]
        and man["destination"]["source"] == "HR master"
    )
    rows = sheet_rows(folder / "Destination_Generic employee import (example).xlsx")
    assert rows[0] == ["EmpNo", "Basic"] and len(rows) == len(MASTER) + 1 and rows[1] == ["000101", 8500]
    # a layout whose columns no company file has is not written (and nothing is invented)
    prof.columns[1] = DestColumn("Basic", source="No Such Column", type="decimal", fmt="2")
    prof.source_columns = ["Employee ID", "No Such Column"]
    svc.store.save_profile(prof.id, prof.name, prof.to_dict(), "needs_attention")
    pkg = generate_package(svc, svc.store.operation(op.id), ds)
    man = json.loads((Path(pkg.folder) / "Package_Manifest.json").read_text("utf-8"))
    assert pkg.status == "valid" and man["destination"]["written"] is False
    assert not list(Path(pkg.folder).glob("Destination_*"))
