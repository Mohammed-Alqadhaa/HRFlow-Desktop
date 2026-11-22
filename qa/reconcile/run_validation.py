"""Independent end-to-end validation of HRFlow Reconcile on the synthetic Najd Meridian company.

What is compared with what:

* The expected cases come from ``expected/ground_truth.json`` (written by ``generate.py`` from its
  planting plan, without HRFlow code). HRFlow's cases must equal them exactly - nothing missing,
  nothing extra - for the first insurance export, for the optional wage rule, and again after the
  second export replaced the first.
* The deliverables are checked WITHOUT HRFlow code: the original files and the package files are read
  with openpyxl / csv, the expected corrected copies are rebuilt here from the raw cells plus this
  script's own list of intended changes, checksums are recomputed with hashlib.
* Decisions are recorded through ``ReconcileService.decide`` - the same call the buttons make.

Run:  .venv\\Scripts\\python qa\\reconcile\\run_validation.py
Writes docs/operations/results/reconcile_validation.json and keeps the generated packages (synthetic
data only) in docs/operations/outputs/reconcile/.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("HRFLOW_HOME", tempfile.mkdtemp(prefix="hrflow-qa-home-"))

from openpyxl import load_workbook  # noqa: E402

import hrflow  # noqa: E402  (selects the Polars runtime)
from hrflow.importers.loader import ImportRequest  # noqa: E402
from hrflow.operations import cases as C  # noqa: E402
from hrflow.operations.model import Action, CaseState, ClosingState  # noqa: E402
from hrflow.operations.service import import_file  # noqa: E402
from hrflow.operations.store import OperationStore  # noqa: E402
from hrflow.reconcile.engine import reconcile  # noqa: E402
from hrflow.reconcile.package import generate_package, stale_packages  # noqa: E402
from hrflow.reconcile.schema import SourceSpec  # noqa: E402
from hrflow.reconcile.service import ReconcileService  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
TRUTH = json.loads((HERE / "expected" / "ground_truth.json").read_text("utf-8"))
OUT = ROOT / "docs" / "operations"
FILES = TRUTH["files"]
PLAN, EXTRA = TRUTH["plan"], TRUTH["extra"]

SOURCES = {
    "s1": ("HR master", "hr_master", "full"),
    "s2": ("Payroll workbook", "payroll", "full"),
    "s3": ("Insurance export", "social_insurance", "full"),
    "s4": ("Contracts list", "labor_platform", "full"),
    "s5": ("Residency list", "residency", "partial"),
}
INTENDED = {
    "s1": {
        "ids": {"employee_id": "Employee ID", "national_id": "National ID"},
        "fields": {
            "name": "Employee Name",
            "nationality": "Nationality",
            "department": "Department",
            "job_title": "Job Title",
            "status": "Status",
            "hire_date": "Hire Date",
            "termination_date": "Termination Date",
        },
        "amounts": {"basic": "Basic Salary", "housing": "Housing Allowance", "transport": "Transport Allowance"},
    },
    "s2": {
        "ids": {"employee_id": "Emp No"},
        "fields": {"name": "Name", "department": "Dept"},
        "amounts": {"basic": "Basic", "housing": "Housing", "transport": "Transport", "gross": "Gross", "net": "Net Pay"},
    },
    "s3": {
        "ids": {"national_id": "ID Number"},
        "fields": {"name": "Subscriber Name", "status": "Subscription Status", "hire_date": "Joining Date"},
        "amounts": {"registered_wage": "Contribution Wage"},
    },
    "s4": {
        "ids": {"employee_id": "رقم الموظف", "national_id": "رقم الهوية"},
        "fields": {
            "name": "اسم الموظف",
            "status": "حالة العقد",
            "contract_start": "تاريخ بداية العقد",
            "contract_end": "تاريخ نهاية العقد",
        },
        "amounts": {},
    },
    "s5": {"ids": {"national_id": "Residence ID"}, "fields": {"name": "Name", "nationality": "Nationality"}, "amounts": {}},
}

CHECKS: list[dict] = []
TIMES: dict[str, float] = {}


def check(name: str, ok: bool, detail: str = "") -> bool:
    CHECKS.append({"check": name, "passed": bool(ok), "detail": detail})
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else ""))
    return bool(ok)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mask(value: str) -> str:
    """The documented short form of a sensitive identifier, re-implemented here."""
    code = hashlib.sha256(("hrflow-id:" + value).encode("utf-8")).hexdigest()[:4].upper()
    return f"•••{value[-4:]}·{code}"


def cell(v) -> str | None:
    if v is None or v == "":
        return None
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def xlsx_rows(path: Path, index: int = 0) -> list[list[str | None]]:
    wb = load_workbook(path, read_only=True)
    try:
        return [[cell(v) for v in r] for r in wb.worksheets[index].iter_rows(values_only=True)]
    finally:
        wb.close()


def csv_rows(path: Path) -> list[list[str | None]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return [[cell(v) for v in r] for r in csv.reader(fh)]


def expected_set(items: list[list]) -> set[tuple]:
    """Ground-truth tuples in the form HRFlow shows them (sensitive identifiers shortened)."""
    out = set()
    for code, kind, key, role, column in items:
        out.add((code, kind if kind in ("row", "count") else "key", mask(key) if kind == "nid" else key, role, column))
    return out


def case_set(cases) -> set[tuple]:
    out = set()
    for c in cases:
        if c.state == CaseState.CLOSED:
            continue
        if c.code == "RECON_UNPARSED_VALUES":
            out.add((c.code, "count", c.params["count"], c.role, c.column or ""))
        elif c.employee_key is None:
            out.add((c.code, "row", c.row, c.role, c.column or ""))
        else:
            out.add((c.code, "key", c.employee_key, c.role, c.column or ""))
    return out


def diff_note(got: set, want: set) -> str:
    missing, extra = sorted(want - got, key=str), sorted(got - want, key=str)
    return f"expected {len(want)}, got {len(got)}; missing {missing[:4]}; unexpected {extra[:4]}"


def timed(label: str):
    class _T:
        def __enter__(self):
            self.t = time.perf_counter()

        def __exit__(self, *_a):
            TIMES[label] = round(time.perf_counter() - self.t, 3)

    return _T()


def register(svc, op, role: str, path: Path, as_of: str, suggestion_log: dict | None = None):
    name, system, coverage = SOURCES[role]
    req = ImportRequest(str(path))
    ds, size, digest = import_file(req)
    svc.register_source(op, role, req, ds, size, digest, "QA", system=system, name=name)
    spec = svc.spec(op.id, role)
    if suggestion_log is not None:
        want = INTENDED[role]
        total = sum(len(want[k]) for k in want)
        right = sum(1 for k in want for f, col in want[k].items() if getattr(spec, k).get(f) == col)
        wrong = {
            f"{k}.{f}": col for k in ("ids", "fields", "amounts") for f, col in getattr(spec, k).items() if want[k].get(f) != col
        }
        suggestion_log[role] = {"wanted": total, "suggested_right": right, "suggested_but_not_wanted": wrong}
    spec = SourceSpec(
        role=role,
        name=name,
        system=system,
        owner=spec.owner,
        coverage=coverage,
        as_of=as_of,
        ids=dict(INTENDED[role]["ids"]),
        fields=dict(INTENDED[role]["fields"]),
        amounts=dict(INTENDED[role]["amounts"]),
    )
    svc.save_spec(op.id, spec, "QA")
    return ds


def run(svc, op, datasets):
    res = svc.match(op, datasets)
    svc.record_match(op, datasets, res, svc.stamp())
    return res


def find(svc, op, code: str, key=None, role: str | None = None, column: str | None = None, row: int | None = None):
    hits = [
        c
        for c in svc.cases_for(op)
        if c.code == code
        and (key is None or c.employee_key == key)
        and (role is None or c.role == role)
        and (column is None or c.column == column)
        and (row is None or c.row == row)
    ]
    assert len(hits) == 1, (code, key, role, column, row, len(hits))
    return hits[0]


def propose_accept(svc, case, reason: str, **kw):
    c = svc.decide(case.id, Action.PROPOSE, case.version, reason, "QA Reviewer", **kw)
    return svc.decide(c.id, Action.ACCEPT, c.version, "", "QA Lead")


def main() -> None:
    scratch = Path(tempfile.mkdtemp(prefix="hrflow-recon-qa-"))
    inputs = scratch / "inputs"
    shutil.copytree(DATA, inputs)
    before = {p.name: sha(p) for p in inputs.iterdir()}
    paths = {r: inputs / FILES[r] for r in ("s1", "s2", "s3", "s4", "s5")}
    truth1, truth2 = TRUTH["first_export"], TRUTH["second_export"]
    db = scratch / "state" / "ops.db"
    svc = ReconcileService(OperationStore(db))
    op = svc.create_reconciliation("2026-10", str(scratch / "workspace"), "October 2026 — Employee Records Reconciliation")

    # ------------------------------------------------------------------ 1. sources and mappings
    suggestions: dict = {}
    datasets = {}
    with timed("import_5_files_s"):
        for role in paths:
            datasets[role] = register(svc, op, role, paths[role], truth1["as_of"][role], suggestions)
    wanted = sum(v["wanted"] for v in suggestions.values())
    right = sum(v["suggested_right"] for v in suggestions.values())
    unwanted = {r: v["suggested_but_not_wanted"] for r, v in suggestions.items() if v["suggested_but_not_wanted"]}
    check("column suggestions offer the intended columns and nothing misleading", right == wanted and not unwanted, f"{right}/{wanted}")
    spec3 = svc.spec(op.id, "s3")
    check("insurance wage is mapped as a registered wage, never as basic salary", spec3.amounts == {"registered_wage": "Contribution Wage"} and spec3.owner == "external")
    try:
        svc.match(op, datasets)
        refused = False
    except Exception as exc:
        refused = getattr(exc, "key", "") == "err.recon_unconfirmed"
    check("matching refused before the columns are confirmed", refused)
    blocked = [r for r in paths if svc.review(op, r, datasets[r]).blocked]
    for role in paths:
        svc.confirm(op, role, datasets[role], True, "QA Reviewer")
    check("all five mappings pass the data check and are confirmed", not blocked and svc.unconfirmed(op, datasets) == [])
    check("Arabic headers imported and mapped (contracts list)", svc.spec(op.id, "s4").ids["employee_id"] == "رقم الموظف")

    # ------------------------------------------------------------------ 2. first run against the ground truth
    with timed("match_and_record_s"):
        res = run(svc, op, datasets)
    op = svc.store.operation(op.id)
    got, want = case_set(svc.cases_for(op)), expected_set(truth1["expected"])
    check("cases equal the ground truth (first export)", got == want, diff_note(got, want))
    by_code: dict[str, int] = {}
    for c in svc.cases_for(op):
        by_code[c.code] = by_code.get(c.code, 0) + 1
    st = truth1["stats"]
    check(
        "matching statistics equal the ground truth",
        all(res.stats[k] == v for k, v in st.items()),
        str({k: res.stats[k] for k in st}),
    )
    # every record of every file is accounted for (no unexplained record loss)
    file_rows = {
        "s1": len(xlsx_rows(paths["s1"])) - 1,
        "s2": len(xlsx_rows(paths["s2"])) - 1,
        "s3": len(csv_rows(paths["s3"])) - 1,
        "s4": len(xlsx_rows(paths["s4"])) - 1,
        "s5": len(xlsx_rows(paths["s5"])) - 1,
    }
    accounted = {r: res.source_stats[r]["no_id"] + sum(len(e.rows.get(r, [])) for e in res.entities) for r in paths}
    check("every record of every file is accounted for", accounted == file_rows, str(accounted))
    # no silently merged identities
    by_key = {e.key: e for e in res.entities}
    twins_ok = all(a in by_key and b in by_key and by_key[a] is not by_key[b] for a, b in EXTRA["same_name_pairs"])
    check("employees with identical names stay separate", twins_ok, f"{len(EXTRA['same_name_pairs'])} pairs")
    dup_ok = {(r, k) for k, e in by_key.items() for r, rr in e.rows.items() if len(rr) > 1 and not e.held}
    want_dup = {("s2", k) for k in PLAN["D2a"]} | {("s1", k) for k in PLAN["D2b"]}
    check("only the planted duplicates have two records in one source", dup_ok == want_dup)
    held = sorted(e.key for e in res.entities if e.held)
    check("ambiguous identities are held, not merged", len(held) == st["identity_conflicts"], str(held))
    zero_ok = all(
        "s2" not in by_key[k].rows and list(by_key[k.lstrip("0")].rows) == ["s2"] for k in PLAN["D1"]
    ) and all(find(svc, op, "RECON_NOT_IN_SOURCE", k, "s2").params.get("hint") == "leading_zeros" for k in PLAN["D1"])
    check("lost leading zeros are not matched, only hinted", zero_ok)
    pay = find(svc, op, "RECON_AMOUNT_MISMATCH", PLAN["C2a"][0], column="amount:basic")
    check(
        "a pay difference shows both values with their columns and no verdict",
        set(pay.params["values"]) == {"s1", "s2"} and pay.params["columns"] == {"s1": "Basic Salary", "s2": "Basic"},
    )
    no_wage_cases = not [c for c in svc.cases_for(op) if c.column and "registered_wage" in c.column]
    check("different pay definitions are not compared by default", no_wage_cases)

    # ------------------------------------------------------------------ 3. re-run: no duplicates
    ids_before = sorted(c.id for c in svc.cases_for(op))
    run(svc, op, datasets)
    check("re-running creates no duplicate cases", sorted(c.id for c in svc.cases_for(op)) == ids_before)

    # ------------------------------------------------------------------ 4. the user's own wage rule
    rule_opts = {**svc.options(op), "amount_rules": [{"left": "registered_wage", "right": ["basic", "housing"]}]}
    rres = reconcile(svc.tables(op, datasets), rule_opts, op.period_end)
    got_rule = {f.key for f in rres.findings if f.code == "RECON_AMOUNT_RULE_MISMATCH"}
    want_rule = {key for _c, _k, key, _r, _col in truth1["rule"]}
    other_same = len([f for f in rres.findings if f.code != "RECON_AMOUNT_RULE_MISMATCH"]) == len(res.findings)
    check("optional wage rule flags exactly the planted employees", got_rule == want_rule and other_same, f"{len(got_rule)}/{len(want_rule)}")

    # ------------------------------------------------------------------ 5. a wrong identifier column
    op2 = svc.create_reconciliation("2026-10", str(scratch / "workspace2"), "Wrong mapping scenario")
    d2 = {r: register(svc, op2, r, paths[r], "2026-10-31") for r in ("s1", "s2")}
    bad = svc.spec(op2.id, "s2")
    bad.ids = {"employee_id": "Dept"}
    bad.fields.pop("department")
    svc.save_spec(op2.id, bad, "QA")
    warn = [i.code for i in svc.review(op2, "s2", d2["s2"]).warnings]
    for r in d2:
        svc.confirm(op2, r, d2[r], True, "QA")
    wres = run(svc, op2, d2)
    wcodes = {c.code for c in svc.cases_for(op2)}
    check(
        "a wrong identifier column is warned about and flagged instead of flooding",
        "rec.map.id_not_unique" in warn
        and "RECON_MAPPING_SUSPECT" in wcodes
        and "RECON_NOT_IN_SOURCE" not in wcodes
        and wres.stats["suppressed_presence"] > 900,
        f"suppressed {wres.stats['suppressed_presence']}",
    )
    bad.ids = {"employee_id": "Emp No"}
    bad.amounts = {"basic": "Net Pay"}
    svc.save_spec(op2.id, bad, "QA")
    check(
        "net pay used as basic salary is warned about",
        "rec.map.money_role" in [i.code for i in svc.review(op2, "s2", d2["s2"]).warnings],
    )
    svc.store.delete_operation(op2.id)

    # ------------------------------------------------------------------ 6. identity decisions
    link_emp, sep_emp = PLAN["D5a"][0], PLAN["D5a"][1]
    c = find(svc, op, "RECON_IDENTITY_CONFLICT", link_emp)
    propose_accept(svc, c, "ID number renewed in September (copy on file)", resolution="link")
    c = find(svc, op, "RECON_IDENTITY_CONFLICT", sep_emp)
    propose_accept(svc, c, "Different person entered under this employee number", resolution="separate")
    check("an accepted identity decision makes the last run stale", not svc.run_is_current(op))
    res = run(svc, op, datasets)
    delta = {
        ("RECON_NOT_IN_SOURCE", "key", sep_emp, "s4", ""),
        *{("RECON_NOT_IN_SOURCE", "key", f"{sep_emp}~s4", r, "") for r in ("s1", "s2", "s3")},
    }
    got, want_now = case_set(svc.cases_for(op)), want | delta
    states = {e.key: e.state for e in res.entities}
    check(
        "identity decisions applied: linked records compared, separated record stands alone",
        got == want_now and states[link_emp] == "linked" and states[f"{sep_emp}~s4"] == "separated",
        diff_note(got, want_now),
    )
    run(svc, op, datasets)
    check(
        "identity decisions survive further runs",
        find(svc, op, "RECON_IDENTITY_CONFLICT", link_emp).state == CaseState.ACCEPTED and svc.run_is_current(op),
    )

    # ------------------------------------------------------------------ 7. review decisions
    master, payroll = xlsx_rows(paths["s1"]), xlsx_rows(paths["s2"])
    m_head, p_head = master[0], payroll[0]
    m_by = {r[0]: r for r in master[1:]}
    p_idx = {}
    for i, r in enumerate(payroll[1:], start=1):
        p_idx.setdefault(r[0], []).append(i)
    fix_master, reject_emp, fix_pay = PLAN["C2a"][0], PLAN["C2a"][1], PLAN["C2b"][0]
    pay_basic = payroll[p_idx[fix_master][0]][p_head.index("Basic")]
    c = find(svc, op, "RECON_AMOUNT_MISMATCH", fix_master, column="amount:basic")
    propose_accept(svc, c, "Raise effective 1 October (signed letter)", value=pay_basic, target_role="s1")
    c = find(svc, op, "RECON_AMOUNT_MISMATCH", reject_emp, column="amount:basic")
    c = svc.decide(c.id, Action.PROPOSE, c.version, "Payroll looks right", "QA Reviewer", value=payroll[p_idx[reject_emp][0]][3], target_role="s1")
    rejected = svc.decide(c.id, Action.REJECT, c.version, "Master matches the signed contract; payroll to be checked", "QA Lead")
    master_housing = m_by[fix_pay][m_head.index("Housing Allowance")]
    c = find(svc, op, "RECON_AMOUNT_MISMATCH", fix_pay, column="amount:housing")
    propose_accept(svc, c, "Housing allowance per contract", value=master_housing, target_role="s2")
    for emp in PLAN["B1"]:
        c = find(svc, op, "RECON_STATUS_CONFLICT", emp)
        propose_accept(svc, c, "Still employed; platform record to be reactivated", value="Active", target_role="s3")
    for emp in PLAN["A1"]:
        c = find(svc, op, "RECON_NOT_IN_SOURCE", emp, "s3")
        propose_accept(svc, c, "Never registered", resolution="add_to_source")
    ghost = EXTRA["ghost_payroll_ids"][0]
    c = find(svc, op, "RECON_NOT_IN_SOURCE", ghost, "s1")
    propose_accept(svc, c, "Not an employee: remove from the payroll", resolution="remove_from_sources")
    dup_emp = PLAN["D2a"][0]
    c = find(svc, op, "RECON_DUPLICATE_ID", dup_emp, "s2")
    propose_accept(svc, c, "Second line entered twice", retain_row=c.rows[0])
    blank_rows = sorted(r for _c, kind, r, role, _col in truth1["expected"] if kind == "row" and role == "s2")
    blank_emp = sorted(PLAN["D3a"])[0]
    c = find(svc, op, "RECON_MISSING_IDENTIFIER", role="s2", row=blank_rows[0])
    propose_accept(svc, c, "Employee number from the master", value=blank_emp)
    svc.add_equivalence(op, "department", ["Human Resources", "HR"], "QA Reviewer")
    op = svc.store.operation(op.id)
    changed_emp, kept_emp = EXTRA["date_changed_in_second_export"], [e for e in PLAN["E"] if e != EXTRA["date_changed_in_second_export"]][0]
    for emp in (changed_emp, kept_emp):
        c = find(svc, op, "RECON_DATE_MISMATCH", emp)
        svc.decide(c.id, Action.CONFIRM, c.version, "Platform shows the registration date, not the hire date", "QA Reviewer", resolution="both_valid")
    c = find(svc, op, "RECON_STATUS_CONFLICT", PLAN["B3"][0])
    svc.store.assign(c.id, "Legal team", "2026-11-20", "QA Reviewer")
    info = [x.id for x in svc.cases_for(op) if x.code in ("RECON_NOT_IN_SOURCE_TIMING", "RECON_STATUS_TIMING", "RECON_CONTRACT_FUTURE")]
    changed, refused = C.batch_decide(svc.store, info, Action.CONFIRM, "Explained by the export dates", "QA Reviewer")
    check("safe batch: information cases confirmed together", changed == len(info) and not refused, f"{changed}")
    crit = [x.id for x in svc.cases_for(op) if x.critical and x.outstanding][:10]
    _n, refused = C.batch_decide(svc.store, crit, Action.CONFIRM, "bulk", "QA Reviewer")
    check("batch confirm is refused for critical cases", len(refused) == len(crit))
    res = run(svc, op, datasets)
    f1_states = {svc.store.case(find(svc, op, "RECON_TEXT_MISMATCH", e, column="department").id).state for e in PLAN["F1"]}
    f2_open = all(find(svc, op, "RECON_TEXT_MISMATCH", e, column="department").state == CaseState.OPEN for e in PLAN["F2"])
    check("one recorded equivalence closes every case of that wording, real differences stay", f1_states == {CaseState.CLOSED} and f2_open, f"{len(PLAN['F1'])} closed")
    f1 = {("RECON_TEXT_MISMATCH", "key", e, "", "department") for e in PLAN["F1"]}
    want_now = (want | delta) - f1

    # ------------------------------------------------------------------ 8. interim package, checked independently
    rep = svc.evaluate(op, datasets)
    open_critical = [x for x in svc.cases_for(op) if x.critical and x.outstanding]
    check("unresolved critical cases keep the reconciliation from being final", rep.hard_ok and not rep.complete and len(open_critical) > 0, f"{len(open_critical)} open critical")
    with timed("interim_package_s"):
        pkg = generate_package(svc, op, datasets, "en", "QA Reviewer", result=res)
    folder = Path(pkg.folder)
    man = json.loads((folder / "Package_Manifest.json").read_text("utf-8"))
    check("interim package written and verified", pkg.status == "valid" and man["completeness"] == "interim" and folder.name.endswith("_Interim"), folder.name)
    check("operation is not marked as prepared by an interim package", svc.store.operation(op.id).closing_state == ClosingState.REVIEW_REQUIRED)
    # corrected master: the original cells plus exactly one intended change
    exp_master = [list(r) for r in master]
    row_i = next(i for i, r in enumerate(exp_master) if r[0] == fix_master)
    exp_master[row_i][m_head.index("Basic Salary")] = pay_basic
    got_master = xlsx_rows(folder / "Corrected_1_HR master.xlsx")
    check("corrected master copy = original cells + the one accepted change", got_master == exp_master, f"{len(got_master) - 1} rows")
    # corrected payroll: housing fixed, the repeated line removed, the blank employee number filled
    exp_pay = [list(r) for r in payroll]
    exp_pay[p_idx[fix_pay][0]][p_head.index("Housing")] = master_housing
    exp_pay[blank_rows[0] - 1][0] = blank_emp
    del exp_pay[p_idx[dup_emp][1]]
    got_pay = xlsx_rows(folder / "Corrected_2_Payroll workbook.xlsx")
    check("corrected payroll copy = original cells + three accepted changes", got_pay == exp_pay, f"{len(got_pay) - 1} rows")
    check("identifiers keep their leading zeros in the corrected copies", got_master[1][0] == master[1][0] and got_master[1][0].startswith("0"))
    act3 = xlsx_rows(folder / "Action_List_3_Insurance export.xlsx")
    refs = {r[2] for r in act3[1:]}
    b1_rows = [r for r in act3[1:] if r[2] in PLAN["B1"]]
    check(
        "insurance action list = accepted status updates + registrations",
        refs == set(PLAN["B1"]) | set(PLAN["A1"]) and all(r[9] == "Active" for r in b1_rows),
        f"{len(act3) - 1} items",
    )
    act2 = {r[2] for r in xlsx_rows(folder / "Action_List_2_Payroll workbook.xlsx")[1:]}
    act1 = {r[2] for r in xlsx_rows(folder / "Action_List_1_HR master.xlsx")[1:]}
    check("company-file action lists hold exactly the accepted items", act2 == {fix_pay, dup_emp, ghost, None} and act1 == {fix_master}, f"payroll {len(act2)}, master {len(act1)}")
    check("no 'corrected' file is produced for an external source", not list(folder.glob("Corrected_3*")) and not list(folder.glob("Corrected_4*")))
    wb = load_workbook(folder / "Correction_Proposals.xlsx", read_only=True)
    sheets = {ws.title: [[cell(v) for v in r] for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    wb.close()
    rej = [r[1] for r in sheets["Rejected"][1:]]
    check("the rejected proposal is listed as rejected and applied nowhere", rej == [reject_emp] and exp_master[next(i for i, r in enumerate(exp_master) if r[0] == reject_emp)] == got_master[next(i for i, r in enumerate(got_master) if r[0] == reject_emp)])
    unresolved = xlsx_rows(folder / "Unresolved_Exceptions.xlsx")
    open_ids = {x.id for x in svc.cases_for(op) if x.state != CaseState.CLOSED and not x.resolved}
    check("unresolved workbook lists exactly the open cases", {r[0] for r in unresolved[1:]} == open_ids and rejected.id in open_ids, f"{len(open_ids)}")
    diffs = xlsx_rows(folder / "Reconciliation_Findings.xlsx", 3)
    cid = len(diffs[0]) - 1  # the case reference is the last column (the person comes first)
    check("findings workbook lists every current case", {r[cid] for r in diffs[1:]} == {x.id for x in svc.cases_for(op) if x.state != CaseState.CLOSED})
    matrix = xlsx_rows(folder / "Reconciliation_Findings.xlsx", 2)
    check("employee sheet lists every identified employee", len(matrix) - 1 == len(res.entities), f"{len(matrix) - 1}")
    hist = csv_rows(folder / "Decision_History.csv")
    check("decision history has one line per recorded decision", len(hist) - 1 == len(svc.store.all_decisions(op.id)), f"{len(hist) - 1}")
    sums_ok = all(sha(folder / o["file"]) == o["sha256"] for o in man["outputs"])
    inputs_ok = {i["sha256"] for i in man["inputs"]} == {before[FILES[r]] for r in paths}
    check("manifest checksums and input fingerprints are correct", sums_ok and inputs_ok)
    text = json.dumps(man, ensure_ascii=False)
    leaks = [r[0] for r in master[1:50] if r[0] in text or (r[1] and r[1] in text) or (r[2] and r[2] in text)]
    check("manifest contains no employee identifiers or names", not leaks)
    check("summary PDF written", (folder / "Reconciliation_Summary.pdf").read_bytes().startswith(b"%PDF-"))

    # ------------------------------------------------------------------ 9. restart
    n_cases, n_dec = len(svc.cases_for(op)), len(svc.store.all_decisions(op.id))
    svc.store.close()
    svc = ReconcileService(OperationStore(db))
    op = svc.store.operation(op.id)
    again = svc.store.case(rejected.id)
    check(
        "after a restart the reconciliation, cases, decisions and package are unchanged",
        len(svc.cases_for(op)) == n_cases
        and len(svc.store.all_decisions(op.id)) == n_dec
        and again.state == CaseState.REJECTED
        and svc.run_is_current(op)
        and svc.store.packages(op.id)[0].status == "valid"
        and svc.store.case(find(svc, op, "RECON_STATUS_CONFLICT", PLAN["B3"][0]).id).assignee == "Legal team",
    )
    datasets = {r: svc.load_registered(sf) for r, sf in svc.store.active_files(op.id).items()}

    # ------------------------------------------------------------------ 10. the export is taken again
    later = inputs / FILES["s3_later"]
    req = ImportRequest(str(later))
    ds, size, digest = import_file(req)
    svc.register_source(op, "s3", req, ds, size, digest, "QA Reviewer")
    datasets["s3"] = ds
    spec = svc.spec(op.id, "s3")
    spec.as_of = truth2["as_of"]["s3"]
    svc.save_spec(op.id, spec, "QA Reviewer")
    op = svc.store.operation(op.id)
    check(
        "a new file version needs a fresh confirmation and makes run and package outdated",
        svc.unconfirmed(op, datasets) == ["s3"] and not svc.run_is_current(op) and len(stale_packages(svc, op)) == 1,
    )
    svc.confirm(op, "s3", ds, True, "QA Reviewer")
    with timed("rerun_after_new_export_s"):
        res = run(svc, op, datasets)
    want2 = (expected_set(truth2["expected"]) | delta) - f1
    got2 = case_set(svc.cases_for(op))
    check("cases equal the ground truth (second export)", got2 == want2, diff_note(got2, want2))
    fixed = EXTRA["fixed_in_second_export"]
    closed_ok = all(find(svc, op, "RECON_NOT_IN_SOURCE", e, "s3").state == CaseState.CLOSED for e in fixed["registered"]) and all(
        find(svc, op, "RECON_STATUS_CONFLICT", e).state == CaseState.CLOSED for e in fixed["status_corrected"]
    )
    check("cases whose difference was fixed in the new export are closed with their history", closed_ok)
    c_changed, c_kept = find(svc, op, "RECON_DATE_MISMATCH", changed_emp), find(svc, op, "RECON_DATE_MISMATCH", kept_emp)
    check(
        "a decision is reopened only where the reviewed value changed",
        c_changed.state == CaseState.UNDER_REVIEW
        and svc.store.decisions(c_changed.id)[-1].action == Action.SYS_SOURCE_CHANGED
        and c_kept.state == CaseState.CONFIRMED,
    )
    still = [e for e in PLAN["B1"] if e not in fixed["status_corrected"]]
    check("accepted decisions on unchanged facts are kept", all(find(svc, op, "RECON_STATUS_CONFLICT", e).state == CaseState.ACCEPTED for e in still), f"{len(still)}")

    # ------------------------------------------------------------------ 11. everything concluded: final package
    for x in svc.cases_for(op):
        if x.state == CaseState.CLOSED or x.resolved:
            continue
        if x.state == CaseState.PROPOSED:
            svc.decide(x.id, Action.ACCEPT, x.version, "", "QA Lead")
        else:
            svc.decide(x.id, Action.CONFIRM, x.version, "Reviewed with the branch HR officer", "QA Reviewer", resolution="no_change")
    rep = svc.evaluate(op, datasets)
    with timed("final_package_s"):
        final = generate_package(svc, op, datasets, "en", "QA Reviewer", result=res)
    fman = json.loads((Path(final.folder) / "Package_Manifest.json").read_text("utf-8"))
    check(
        "final package: complete, verified, operation marked prepared",
        rep.complete
        and final.status == "valid"
        and fman["completeness"] == "final"
        and all(v["passed"] for v in fman["verification"])
        and svc.store.operation(op.id).closing_state == ClosingState.PREPARED,
        f"{len(fman['verification'])} verification steps",
    )
    arabic = generate_package(svc, op, datasets, "ar", "QA Reviewer", result=res)
    ar_rows = xlsx_rows(Path(arabic.folder) / "Reconciliation_Findings.xlsx", 3)
    check("Arabic package written and verified", arabic.status == "valid" and "رقم الحالة" in ar_rows[0], Path(arabic.folder).name)
    after = {p.name: sha(p) for p in inputs.iterdir()}
    check("the source files are byte-for-byte unchanged", after == before, f"{len(after)} files")
    raw = db.read_bytes()
    wal = db.with_name(db.name + "-wal")
    raw += wal.read_bytes() if wal.exists() else b""
    leaked = [r[1] for r in master[1:] if r[1] and r[1].encode() in raw]
    names = [r[2] for r in master[1:] if r[2] and r[2].encode() in raw]
    check("no full national ID and no employee name is stored by the comparison itself", not leaked and not names, f"{len(leaked)} IDs, {len(names)} names")
    # names the screens keep (approved by the owner): only employees in cases, in their own table, nowhere else
    from hrflow.operations.names import collect

    case_keys = {x.employee_key for x in svc.cases_for(op) if x.employee_key}
    kept = collect(case_keys, datasets, {r: svc.store.mapping(op.id, r) for r in datasets})
    svc.store.set_names(op.id, kept)
    elsewhere = 0
    for (table,) in svc.store.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
        if table == "employee_names":
            continue
        blob = "\n".join(str(tuple(r)) for r in svc.store.conn.execute(f"SELECT * FROM {table}").fetchall())  # noqa: S608
        elsewhere += sum(1 for n in kept.values() if n in blob)
    check("kept names: only employees in cases, in their own table, nowhere else", bool(kept) and set(kept) <= case_keys and elsewhere == 0, f"{len(kept)} names")
    svc.store.clear_names(op.id)
    check("kept names can be cleared", svc.store.names(op.id) == {})
    c = next(x for x in svc.cases_for(op) if x.state in (CaseState.CONFIRMED, CaseState.ACCEPTED))
    svc.decide(c.id, Action.REOPEN, c.version, "Second look requested", "QA Lead")
    check("a later decision marks the final package as outdated", svc.refresh_state(op.id, datasets) == ClosingState.REOPENED)
    svc.store.close()

    # ------------------------------------------------------------------ results
    keep = OUT / "outputs" / "reconcile"
    if keep.exists():
        shutil.rmtree(keep)
    for label, src in (("interim", folder), ("final", Path(final.folder)), ("final_arabic", Path(arabic.folder))):
        shutil.copytree(src, keep / label)
    passed = sum(1 for c in CHECKS if c["passed"])
    result = {
        "company": TRUTH["company"],
        "employees": TRUTH["employees"],
        "hrflow_version": hrflow.__version__,
        "checks_passed": passed,
        "checks_total": len(CHECKS),
        "expected_cases_first_export": len(truth1["expected"]),
        "expected_cases_second_export": len(truth2["expected"]),
        "cases_by_code_first_run": dict(sorted(by_code.items())),
        "column_suggestions": suggestions,
        "timings_seconds": TIMES,
        "checks": CHECKS,
    }
    (OUT / "results").mkdir(parents=True, exist_ok=True)
    (OUT / "results" / "reconcile_validation.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\n{passed}/{len(CHECKS)} checks passed")
    shutil.rmtree(scratch, ignore_errors=True)
    sys.exit(0 if passed == len(CHECKS) else 1)


if __name__ == "__main__":
    main()
