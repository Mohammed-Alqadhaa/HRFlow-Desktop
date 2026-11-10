"""Generate the *Najd Meridian Trading Co.* reconciliation QA company (100 % synthetic, ~1,000 employees).

Every file written to ``qa/reconcile/data`` is fictional test data: names are random combinations of
common first names and invented family names; identifiers, salaries and dates are random. The three
"export" files only *resemble* the kind of file a company might download from an external platform -
their column layouts were invented here and are NOT official formats of any government or commercial
system. Nothing comes from a real person or organisation.

The script plants discrepancies on purpose and writes ``qa/reconcile/expected/ground_truth.json``: the
cases a correct reconciliation must report, derived here from the planting plan with plain Python
(sets and arithmetic). It does not import or call any HRFlow code.

Files (data as of 2026-10-31 unless stated):
  01_hr_master.xlsx                              internal employee master
  02_payroll_2026-10.xlsx                        October payroll workbook
  03_insurance_export_FICTIONAL_2026-10-20.csv   social-insurance style export, taken on 20 October
  03_insurance_export_FICTIONAL_2026-11-05.csv   the same export taken again on 5 November
  04_contracts_export_FICTIONAL.xlsx             labour-platform style contract list, Arabic headers
  05_residency_export_FICTIONAL.xlsx             residency style list (non-Saudi employees only)

Run:  python qa/reconcile/generate.py [employees]
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import random
import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Font

HERE = Path(__file__).resolve().parent
SEED = 20261110
D = dt.date
PERIOD_END = D(2026, 10, 31)
INS_V1, INS_V2 = D(2026, 10, 20), D(2026, 11, 5)

FIRST = ["Mohammed", "Ahmed", "Abdullah", "Khalid", "Saad", "Fahad", "Salman", "Omar", "Yousef", "Ali", "Hassan", "Majed",
         "Tariq", "Noura", "Sara", "Reem", "Hind", "Mona", "Layla", "Fatima", "Huda", "Lina", "Dana", "Rana"]  # fmt: skip
FAMILY = ["Alnoori", "Alzaheri", "Almuneeri", "Alwadi", "Alsahli", "Albahri", "Aljabali", "Alrimali", "Alnakhli",
          "Alqamari", "Alfajri", "Alsaqri", "Alreefi", "Aldhahabi", "Alfidhi", "Alhareeri", "Almarjani", "Allului",
          "Alkhuzami", "Alyasmeeni", "Alrayhani", "Alnasseem", "Albustani", "Alghadeeri"]  # fmt: skip
FIRST_AR = ["محمد", "أحمد", "عبدالله", "خالد", "سعد", "فهد", "سلمان", "عمر", "يوسف", "علي", "حسن", "ماجد",
            "طارق", "نورة", "سارة", "ريم", "هند", "منى", "ليلى", "فاطمة", "هدى", "لينا", "دانة", "رنا"]  # fmt: skip
FAMILY_AR = ["النوري", "الزاهري", "المنيري", "الوادي", "السهلي", "البحري", "الجبلي", "الرملي", "النخلي",
             "القمري", "الفجري", "الصقري", "الريفي", "الذهبي", "الفضي", "الحريري", "المرجاني", "اللؤلؤي",
             "الخزامي", "الياسميني", "الريحاني", "النسيم", "البستاني", "الغديري"]  # fmt: skip
DEPTS = ["Finance", "Sales", "Marketing", "Operations", "Logistics", "Information Technology", "Procurement",
         "Customer Service", "Legal", "Administration"]  # fmt: skip
BRANCHES = ["Riyadh", "Jeddah", "Dammam", "Abha"]
TITLES = ["Officer", "Senior Officer", "Specialist", "Supervisor", "Coordinator", "Analyst", "Manager", "Assistant"]
EXPAT_NAT = ["Egyptian", "Indian", "Pakistani", "Filipino", "Jordanian", "Sudanese"]
RULE_COL = "rule:registered_wage=basic+housing"


def build(n: int = 1000, version: int = 1, seed: int = SEED) -> dict:
    """The whole scenario for one insurance-export version. Deterministic for a given size and seed."""
    R = random.Random(seed)
    k = max(n / 1000, 0.05)  # planted counts scale with the company size

    def cnt(x: int) -> int:
        return max(1, round(x * k))

    used_nid: set[str] = set()

    def new_nid(saudi: bool) -> str:
        while True:
            v = ("1" if saudi else "2") + "".join(R.choice("0123456789") for _ in range(9))
            if v not in used_nid:
                used_nid.add(v)
                return v

    emps: list[dict] = []
    for i in range(1, n + 1):
        saudi = R.random() < 0.6
        f = R.randrange(len(FIRST))
        g = R.randrange(len(FAMILY))
        f2 = R.randrange(len(FIRST))
        basic = R.randrange(8, 51) * 500
        hire = D(2012, 1, 1) + dt.timedelta(days=R.randrange(0, (D(2026, 9, 15) - D(2012, 1, 1)).days))
        emps.append(
            {
                "i": i,
                "emp": f"{i:06d}",
                "nid": new_nid(saudi),
                "saudi": saudi,
                "name": f"{FIRST[f]} {FIRST[f2]} {FAMILY[g]}",
                "name_ar": f"{FIRST_AR[f]} {FIRST_AR[f2]} {FAMILY_AR[g]}",
                "nat": "Saudi" if saudi else R.choice(EXPAT_NAT),
                "dept": R.choice(DEPTS),
                "branch": R.choice(BRANCHES),
                "title": R.choice(TITLES),
                "hire": hire,
                "basic": basic,
                "housing": basic // 4,
                "transport": R.choice([500, 600, 700, 800, 1000]),
                "status": "Active",
                "term": None,
            }
        )
    order = list(range(n))
    R.shuffle(order)
    pool = [emps[j] for j in order]

    def take(count: int, pred=None) -> list[dict]:
        out = []
        for e in list(pool):
            if len(out) == count:
                break
            if pred is None or pred(e):
                out.append(e)
                pool.remove(e)
        assert len(out) == count, "pool exhausted"
        return out

    # ---- people whose situation is normal but must not be reported as a problem --------------------
    t_old = take(cnt(45))  # left before the period
    for e in t_old:
        e["status"] = "Terminated"
        e["term"] = max(e["hire"] + dt.timedelta(days=90), D(2025, 1, 15)) + dt.timedelta(days=R.randrange(0, 200))
        e["term"] = min(e["term"], D(2026, 9, 28))
    new = take(cnt(12))  # hired after the first insurance export
    for e in new:
        e["hire"] = D(2026, 10, 21) + dt.timedelta(days=R.randrange(0, 11))
    left = take(cnt(6))  # left between the first insurance export and the end of the month
    for e in left:
        e["status"] = "Terminated"
        e["term"] = D(2026, 10, 22) + dt.timedelta(days=R.randrange(0, 9))

    # ---- planted discrepancies (each on its own employees) ----------------------------------------
    P = {
        "A1": take(cnt(8)),  # never registered in the insurance export
        "A4": take(cnt(6)),  # missing from the contracts list
        "B1": take(cnt(7)),  # insurance says excluded, master says active
        "B3": take(cnt(4)),  # contract list says ended, master says active
        "C2a": take(cnt(9)),  # payroll basic differs from the master
        "C2b": take(cnt(5)),  # payroll housing differs
        "C2c": take(cnt(3)),  # payroll transport differs
        "C3": take(cnt(10)),  # insurance wage differs from basic + housing (different definition!)
        "D1": take(cnt(3)),  # payroll lost the leading zeros of the employee number
        "D2a": take(cnt(4)),  # employee twice in the payroll
        "D2b": take(cnt(2)),  # employee twice in the master
        "D3a": take(cnt(3)),  # payroll row without employee number
        "D3b": take(cnt(2)),  # insurance row without ID number
        "D5a": take(cnt(2)),  # contract list: right employee number, unknown ID number
        "D5b": take(2),  # contract list: one row carries X's employee number and Y's ID number
        "E": take(cnt(8)),  # joining date differs
        "CE": take(cnt(11)),  # contract ended before the period end
        "CF": take(cnt(4)),  # contract starts after the period end
        "F1": take(cnt(20)),  # department wording: "Human Resources" vs "HR"
        "F2": take(cnt(5)),  # a different department in the payroll
        "F3": take(cnt(3), lambda e: not e["saudi"]),  # nationality differs in the residency list
        "H": take(cnt(2)),  # unreadable joining date
        "I": take(cnt(3)),  # a completely different name under the same ID number
    }
    for e in P["F1"]:
        e["dept"] = "Human Resources"
    twins = take(2 * cnt(6))  # different employees with exactly the same name: must stay separate
    for a, b in zip(twins[0::2], twins[1::2], strict=True):
        b["name"], b["name_ar"] = a["name"], a["name_ar"]
    ids = {key: {e["emp"] for e in group} for key, group in P.items()}
    ghosts = [f"9{j:05d}" for j in range(1, cnt(5) + 1)]  # paid, but not in the master
    ins_unknown = [new_nid(True) for _ in range(cnt(4))]  # in the insurance export only
    res_unknown = [new_nid(False) for _ in range(cnt(2))]  # in the residency list only
    d5a_nid = {e["emp"]: new_nid(e["saudi"]) for e in P["D5a"]}
    x5, y5 = P["D5b"]
    held = ids["D5a"] | ids["D5b"]
    as_of_ins = INS_V1 if version == 1 else INS_V2
    fixed_a1 = {e["emp"] for e in P["A1"][: cnt(3)]} if version == 2 else set()
    fixed_b1 = {e["emp"] for e in P["B1"][: cnt(2)]} if version == 2 else set()
    e_changed = P["E"][0]["emp"] if version == 2 else None

    exp: set[tuple] = set()

    def case(code: str, kind: str, key, role: str = "", column: str = "") -> None:
        exp.add((code, kind, key, role, column))

    # ---- 01 master ---------------------------------------------------------------------------------
    master_rows = []
    for e in emps:
        row = [e["emp"], e["nid"], e["name"], e["nat"], e["dept"], e["branch"], e["title"], e["status"],
               e["hire"].isoformat(), e["term"].isoformat() if e["term"] else None, e["basic"], e["housing"],
               e["transport"]]  # fmt: skip
        master_rows.append(row)
        if e["emp"] in ids["D2b"]:
            master_rows.append(list(row))
            case("RECON_DUPLICATE_ID", "emp", e["emp"], "s1", "employee_id")

    # ---- 02 payroll --------------------------------------------------------------------------------
    pay_rows: list[list] = []
    pay_sum: dict[str, int] = {}  # employee -> basic + housing, for rows that can be linked and compared
    for e in emps:
        if e["status"] != "Active" and e not in left:
            continue
        emp, dept = e["emp"], e["dept"]
        basic, housing, transport = e["basic"], e["housing"], e["transport"]
        if emp in ids["C2a"]:
            basic += 500
            case("RECON_AMOUNT_MISMATCH", "emp", emp, "", "amount:basic")
        if emp in ids["C2b"]:
            housing += 250
            case("RECON_AMOUNT_MISMATCH", "emp", emp, "", "amount:housing")
        if emp in ids["C2c"]:
            transport += 200
            case("RECON_AMOUNT_MISMATCH", "emp", emp, "", "amount:transport")
        if emp in ids["F1"]:
            dept = "HR"
            case("RECON_TEXT_MISMATCH", "emp", emp, "", "department")
        if emp in ids["F2"]:
            dept = next(d for d in DEPTS if d != e["dept"])
            case("RECON_TEXT_MISMATCH", "emp", emp, "", "department")
        shown = emp
        linked = True
        if emp in ids["D1"]:
            shown = emp.lstrip("0")
            linked = False
            case("RECON_NOT_IN_SOURCE", "emp", emp, "s2")
            for role in ("s1", "s3", "s4"):
                case("RECON_NOT_IN_SOURCE", "emp", shown, role)
        if emp in ids["D3a"]:
            shown = None
            linked = False
            case("RECON_NOT_IN_SOURCE", "emp", emp, "s2")
            case("RECON_MISSING_IDENTIFIER", "row", len(pay_rows) + 2, "s2", "employee_id")
        gross = basic + housing + transport
        row = [shown, e["name"], dept, basic, housing, transport, gross, gross - round(basic * 0.0975)]
        pay_rows.append(row)
        if emp in ids["D2a"]:
            pay_rows.append([*row[:7], row[7] - 300])
            linked = False  # which of the two rows is right is unknown: not compared
            case("RECON_DUPLICATE_ID", "emp", emp, "s2", "employee_id")
        if linked:
            pay_sum[emp] = basic + housing
    for g in ghosts:
        pay_rows.append([g, f"{R.choice(FIRST)} {R.choice(FAMILY)}", R.choice(DEPTS), 4000, 1000, 500, 5500, 5110])
        for role in ("s1", "s3", "s4"):
            case("RECON_NOT_IN_SOURCE", "emp", g, role)

    # ---- 03 insurance export -----------------------------------------------------------------------
    ins_rows: list[list] = []
    ins_wage: dict[str, int] = {}
    unreadable = 0
    for e in emps:
        emp = e["emp"]
        if e["hire"] > as_of_ins:
            case("RECON_NOT_IN_SOURCE_TIMING", "emp", emp, "s3")
            continue
        if e in t_old and e["i"] % 2:
            continue  # removed from the export after leaving: nothing to report
        if emp in ids["A1"] and emp not in fixed_a1:
            case("RECON_NOT_IN_SOURCE", "emp", emp, "s3")
            continue
        status = "Excluded" if e in t_old else "Active"
        if e in left:
            if version == 1:
                if emp not in held:
                    case("RECON_STATUS_TIMING", "emp", emp, "", "status")
            else:
                status = "Excluded"
        if emp in ids["B1"] and emp not in fixed_b1:
            status = "Excluded"
            case("RECON_STATUS_CONFLICT", "emp", emp, "", "status")
        joined = e["hire"].isoformat()
        if emp in ids["E"]:
            joined = (e["hire"] + dt.timedelta(days=60 if emp == e_changed else 30)).isoformat()
            case("RECON_DATE_MISMATCH", "emp", emp, "", "hire_date")
        if emp in ids["H"]:
            joined = "13/13/2020"
            unreadable += 1
        name = e["name"]
        if emp in ids["I"]:
            name = "Zaki Qudama Altayyibi"
            case("RECON_NAME_MISMATCH", "emp", emp, "", "name")
        wage = e["basic"] + e["housing"] + (1000 if emp in ids["C3"] else 0)
        nid: str | None = e["nid"]
        if emp in ids["D3b"]:
            nid = None
            case("RECON_NOT_IN_SOURCE", "emp", emp, "s3")
            case("RECON_MISSING_IDENTIFIER", "row", len(ins_rows) + 2, "s3", "national_id")
        else:
            ins_wage[emp] = wage
        ins_rows.append([nid, name, status, joined, wage])
    for v in ins_unknown:
        ins_rows.append([v, f"{R.choice(FIRST)} {R.choice(FAMILY)}", "Active", "2019-05-01", 7500])
        for role in ("s1", "s2", "s4"):
            case("RECON_NOT_IN_SOURCE", "nid", v, role)
    if unreadable:
        case("RECON_UNPARSED_VALUES", "count", unreadable, "s3", "hire_date")

    # ---- 04 contracts list (Arabic headers and names) ----------------------------------------------
    con_rows: list[list] = []
    for e in emps:
        emp = e["emp"]
        if e["status"] != "Active":
            continue
        if emp in ids["A4"]:
            case("RECON_NOT_IN_SOURCE", "emp", emp, "s4")
            continue
        if e is y5:
            continue  # this employee's own contract row is the crossed one below
        start = e["hire"] if e["hire"] >= D(2025, 11, 5) else D(2025, 11, 5) + dt.timedelta(days=R.randrange(0, 350))
        end = start + dt.timedelta(days=364)
        if emp in ids["CE"]:
            end = D(2026, 3, 1) + dt.timedelta(days=R.randrange(0, 220))
            start = end - dt.timedelta(days=364)
            case("RECON_CONTRACT_EXPIRED", "emp", emp, "", "contract_end")
        if emp in ids["CF"]:
            start = D(2026, 11, 15)
            end = start + dt.timedelta(days=364)
            case("RECON_CONTRACT_FUTURE", "emp", emp, "", "contract_start")
        status = "نشط"
        if emp in ids["B3"]:
            status = "منتهي"
            case("RECON_STATUS_CONFLICT", "emp", emp, "", "status")
        nid = e["nid"]
        if emp in d5a_nid:
            nid = d5a_nid[emp]
            case("RECON_IDENTITY_CONFLICT", "emp", emp, "", "identity")
        if e is x5:
            nid = y5["nid"]
            case("RECON_IDENTITY_CONFLICT", "emp", min(x5["emp"], y5["emp"]), "", "identity")
        con_rows.append([emp, nid, e["name_ar"], start.isoformat(), end.isoformat(), status])

    # ---- 05 residency list (non-Saudi employees only) ----------------------------------------------
    res_rows: list[list] = []
    for e in emps:
        if e["saudi"] or e["status"] != "Active":
            continue
        nat = e["nat"]
        if e["emp"] in ids["F3"]:
            nat = next(x for x in EXPAT_NAT if x != e["nat"])
            case("RECON_TEXT_MISMATCH", "emp", e["emp"], "", "nationality")
        expiry = D(2027, 1, 1) + dt.timedelta(days=R.randrange(0, 360))
        res_rows.append([e["nid"], e["name"], nat, expiry.isoformat()])
    for v in res_unknown:
        res_rows.append([v, f"{R.choice(FIRST)} {R.choice(FAMILY)}", R.choice(EXPAT_NAT), "2027-06-30"])
        for role in ("s1", "s2", "s3", "s4"):
            case("RECON_NOT_IN_SOURCE", "nid", v, role)

    # nothing is compared for employees whose identity is in question
    exp = {c for c in exp if not (c[1] == "emp" and c[2] in held and c[0] != "RECON_IDENTITY_CONFLICT")}

    # ---- the optional rule "registered wage = basic + housing" (the user's own rule) ---------------
    rule = set()
    for e in emps:
        emp = e["emp"]
        if emp in held or emp not in ins_wage:
            continue
        values = {ins_wage[emp]}
        if emp not in ids["D2b"]:
            values.add(e["basic"] + e["housing"])
        if emp in pay_sum:
            values.add(pay_sum[emp])
        if len(values) > 1:
            rule.add(("RECON_AMOUNT_RULE_MISMATCH", "emp", emp, "", RULE_COL))

    employees_not_held = n - len(held)
    stats = {
        "entities": employees_not_held + len(ghosts) + len(ins_unknown) + len(ids["D1"]) + len(res_unknown),
        "identity_conflicts": len(P["D5a"]) + 1,
        "duplicate_groups": len(P["D2a"]) + len(P["D2b"]),
        "no_identifier": len(P["D3a"]) + len(P["D3b"]),
    }
    return {
        "tables": {
            "master": (
                ["Employee ID", "National ID", "Employee Name", "Nationality", "Department", "Branch", "Job Title",
                 "Status", "Hire Date", "Termination Date", "Basic Salary", "Housing Allowance",
                 "Transport Allowance"],  # fmt: skip
                master_rows,
            ),
            "payroll": (["Emp No", "Name", "Dept", "Basic", "Housing", "Transport", "Gross", "Net Pay"], pay_rows),
            "insurance": (
                ["ID Number", "Subscriber Name", "Subscription Status", "Joining Date", "Contribution Wage"],
                ins_rows,
            ),
            "contracts": (
                ["رقم الموظف", "رقم الهوية", "اسم الموظف", "تاريخ بداية العقد", "تاريخ نهاية العقد", "حالة العقد"],
                con_rows,
            ),
            "residency": (["Residence ID", "Name", "Nationality", "Residence Expiry"], res_rows),
        },
        "expected": sorted(exp, key=str),
        "rule": sorted(rule, key=str),
        "stats": stats,
        "plan": {key: sorted(v) for key, v in ids.items()},
        "extra": {
            "ghost_payroll_ids": ghosts,
            "insurance_only_ids": ins_unknown,
            "residency_only_ids": res_unknown,
            "same_name_pairs": [[a["emp"], b["emp"]] for a, b in zip(twins[0::2], twins[1::2], strict=True)],
            "left_in_period": sorted(e["emp"] for e in left),
            "hired_after_first_export": sorted(e["emp"] for e in new),
            "left_before_period": len(t_old),
            "date_changed_in_second_export": P["E"][0]["emp"],
            "fixed_in_second_export": {
                "registered": sorted(e["emp"] for e in P["A1"][: cnt(3)]),
                "status_corrected": sorted(e["emp"] for e in P["B1"][: cnt(2)]),
            },
        },
        "as_of": {"s1": "2026-10-31", "s2": "2026-10-31", "s3": as_of_ins.isoformat(), "s4": "2026-10-31", "s5": "2026-10-31"},
    }


def write_xlsx(path: Path, sheet: str, header: list[str], rows: list[list], rtl: bool = False) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.sheet_view.rightToLeft = rtl
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(r)
    for col in ws.iter_cols(min_row=2, max_col=2):  # identifiers stay text (leading zeros)
        for c in col:
            c.number_format = "@"
    for col in ws.iter_cols(min_row=2, max_col=1):
        for c in col:
            c.number_format = "@"
    wb.save(path)


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])


FILES = {
    "s1": "01_hr_master.xlsx",
    "s2": "02_payroll_2026-10.xlsx",
    "s3": "03_insurance_export_FICTIONAL_2026-10-20.csv",
    "s3_later": "03_insurance_export_FICTIONAL_2026-11-05.csv",
    "s4": "04_contracts_export_FICTIONAL.xlsx",
    "s5": "05_residency_export_FICTIONAL.xlsx",
}


def write_all(folder: Path, n: int = 1000) -> tuple[dict, dict]:
    folder.mkdir(parents=True, exist_ok=True)
    v1, v2 = build(n, 1), build(n, 2)
    t = v1["tables"]
    write_xlsx(folder / FILES["s1"], "Employees", *t["master"])
    write_xlsx(folder / FILES["s2"], "Payroll", *t["payroll"])
    write_csv(folder / FILES["s3"], *t["insurance"])
    write_csv(folder / FILES["s3_later"], *v2["tables"]["insurance"])
    write_xlsx(folder / FILES["s4"], "العقود", *t["contracts"], rtl=True)
    write_xlsx(folder / FILES["s5"], "Residency", *t["residency"])
    for key in ("master", "payroll", "contracts", "residency"):
        assert v1["tables"][key] == v2["tables"][key], key  # only the insurance export was taken again
    return v1, v2


def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    data, expected = HERE / "data", HERE / "expected"
    v1, v2 = write_all(data, n)
    expected.mkdir(exist_ok=True)
    truth = {
        "company": "Najd Meridian Trading Co. (SYNTHETIC)",
        "note": "Computed by qa/reconcile/generate.py from the planting plan; no HRFlow code involved.",
        "employees": n,
        "period_end": PERIOD_END.isoformat(),
        "files": FILES,
        "first_export": {k: v1[k] for k in ("expected", "rule", "stats", "as_of")},
        "second_export": {k: v2[k] for k in ("expected", "rule", "stats", "as_of")},
        "plan": v1["plan"],
        "extra": v1["extra"],
    }
    (expected / "ground_truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=False), encoding="utf-8")
    counts: dict[str, int] = {}
    for c in v1["expected"]:
        counts[c[0]] = counts.get(c[0], 0) + 1
    print(f"{n} employees; expected cases (first export): {len(v1['expected'])}")
    for code, m in sorted(counts.items()):
        print(f"  {code}: {m}")
    print(f"  with the wage rule: +{len(v1['rule'])}; second export: {len(v2['expected'])} cases")


if __name__ == "__main__":
    main()
