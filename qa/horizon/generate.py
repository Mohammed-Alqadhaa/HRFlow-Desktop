"""Generate the *Horizon Operations Group* QA company (100 % synthetic).

Every file written to ``qa/horizon/data`` is fictional test data. Names are random
combinations of common first names and invented family names; IDs, salaries and
document numbers are random. Nothing comes from a real person or organisation.

For every task the script also writes ``qa/horizon/expected/<task>.json``: the
ground truth computed here, independently of HRFlow, from the anomalies that were
planted on purpose and the documented company policy in ``policy.json``. It does
not import or call any HRFlow code.

Run:  python qa/horizon/generate.py
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import random
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import openpyxl
from openpyxl.styles import Font

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
EXP = HERE / "expected"
SEED = 20261101
R = random.Random(SEED)
D = dt.date
Q2 = Decimal("0.01")

POLICY = {
    "company": "Horizon Operations Group (SYNTHETIC)",
    "attendance": {
        "period_start": "2026-10-01",
        "period_end": "2026-10-31",
        "working_days": [6, 0, 1, 2, 3],  # Sun-Thu (Python weekday numbers)
        "default_shift": ["08:00", "17:00"],
        "grace_late": 10,
        "grace_early": 10,
        "overtime_threshold": 30,
        "duplicate_window": 2,
        "day_boundary": 240,
        "long_shift_minutes": 960,
        "holidays": ["2026-10-22"],
        "note": "Company-declared, fictional policy. No labour-law rules are assumed.",
    },
    "payroll": {
        "change_threshold_pct": "10",
        "max_decimals": 2,
        "overtime_tolerance": "0",
        "period_start": "2026-10-01",
        "amount_columns": ["Basic Salary", "Housing Allowance", "Transport Allowance"],
        "components": ["Basic Salary", "Housing Allowance", "Transport Allowance", "Overtime Amount"],
        "total": "Gross Pay",
    },
    "expiry": {"reference_date": "2026-11-01", "periods": [30, 60, 90], "type_periods": {"Passport": [180]}},
    "monthly": {"period_end": "2026-10-31"},
    "validation": {"reference_date": "2026-11-01", "ranges": {"Basic Salary": ["3000", "60000"]}},
}

FIRST_M = ["Omar", "Khalid", "Faisal", "Yousef", "Hassan", "Tariq", "Nasser", "Saeed", "Adel", "Majid",
           "Rami", "Ziad", "Hamza", "Bilal", "Karim", "Samir", "Walid", "Fahd", "Imran", "Rayan"]
FIRST_F = ["Layla", "Noura", "Huda", "Reem", "Sara", "Amal", "Dana", "Hala", "Lina", "Maha",
           "Rana", "Salma", "Yara", "Dima", "Farah", "Jana", "Lama", "Mona", "Nada", "Rasha"]
FAMILY = ["Alwardi", "Bensalem", "Qasimi", "Darwani", "Haddadi", "Kanaani", "Mansouri", "Nabhani",
          "Rashedi", "Sabbagh", "Tamimi", "Zahrani", "Faris", "Halabi", "Jaziri", "Khatibi", "Masri",
          "Najjar", "Omari", "Saadi", "Tahiri", "Yamani", "Zaidi", "Badawi", "Hijazi"]
AR_FIRST = {"Omar": "عمر", "Khalid": "خالد", "Faisal": "فيصل", "Yousef": "يوسف", "Hassan": "حسن",
            "Tariq": "طارق", "Nasser": "ناصر", "Saeed": "سعيد", "Adel": "عادل", "Majid": "ماجد",
            "Rami": "رامي", "Ziad": "زياد", "Hamza": "حمزة", "Bilal": "بلال", "Karim": "كريم",
            "Samir": "سمير", "Walid": "وليد", "Fahd": "فهد", "Imran": "عمران", "Rayan": "ريان",
            "Layla": "ليلى", "Noura": "نورة", "Huda": "هدى", "Reem": "ريم", "Sara": "سارة", "Amal": "أمل",
            "Dana": "دانة", "Hala": "هالة", "Lina": "لينا", "Maha": "مها", "Rana": "رنا", "Salma": "سلمى",
            "Yara": "يارا", "Dima": "ديما", "Farah": "فرح", "Jana": "جنى", "Lama": "لمى", "Mona": "منى",
            "Nada": "ندى", "Rasha": "رشا"}
BRANCHES = ["Riyadh HQ", "Jeddah", "Dammam", "Madinah"]
DEPTS = {
    "Human Resources": ["HR Officer", "HR Specialist", "Recruiter", "HR Manager"],
    "Finance": ["Accountant", "Senior Accountant", "Payroll Officer", "Finance Manager"],
    "Operations": ["Operator", "Shift Supervisor", "Operations Engineer", "Operations Manager"],
    "Sales": ["Sales Representative", "Account Manager", "Sales Manager"],
    "IT": ["Support Technician", "Systems Analyst", "Developer", "IT Manager"],
    "Logistics": ["Driver", "Warehouse Clerk", "Logistics Coordinator", "Logistics Manager"],
    "Customer Service": ["Service Agent", "Team Leader", "Service Manager"],
    "Procurement": ["Buyer", "Procurement Officer", "Procurement Manager"],
}
DEPT_WEIGHTS = [6, 7, 26, 14, 9, 18, 14, 6]


def mins(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def hm(m: int) -> str:
    m %= 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def money(lo: int, hi: int, step: int = 50) -> Decimal:
    return Decimal(R.randrange(lo, hi, step))


def write_xlsx(path: Path, header: list[str], rows: list[list], title_rows: list[list] | None = None,
               sheet: str = "Data", extra_sheets: dict[str, list[list]] | None = None) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    for tr in title_rows or []:
        ws.append(tr)
    ws.append(header)
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(r)
    for name, srows in (extra_sheets or {}).items():
        s2 = wb.create_sheet(name)
        for r in srows:
            s2.append(r)
    wb.properties.title = "SYNTHETIC TEST DATA - Horizon Operations Group (fictional)"
    wb.properties.creator = "HRFlow QA generator"
    wb.save(path)


def dump(name: str, obj: dict) -> None:
    (EXP / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), "utf-8")


# =============================================================================== employees
def build_employees() -> list[dict]:
    emps: list[dict] = []
    used_names: set[str] = set()
    for i in range(1, 1001):
        female = R.random() < 0.38
        while True:
            first = R.choice(FIRST_F if female else FIRST_M)
            fam = R.choice(FAMILY)
            name = f"{first} {R.choice(FIRST_M)} {fam}"
            if name not in used_names:
                used_names.add(name)
                break
        dept = R.choices(list(DEPTS), DEPT_WEIGHTS)[0]
        title = R.choice(DEPTS[dept][:-1])
        branch = R.choices(BRANCHES, [40, 25, 22, 13])[0]
        hire = D(2012, 1, 1) + dt.timedelta(days=R.randrange(0, 5000))
        hire = min(hire, D(2026, 6, 30))
        dob = D(1966, 1, 1) + dt.timedelta(days=R.randrange(0, 13500))  # ages 23-60 on 2026-11-01
        basic = money(4000, 26000)
        cstart = hire
        cend = D(2026, 12, 15) + dt.timedelta(days=R.randrange(0, 1200))
        emps.append({
            "id": f"{i:06d}", "name": name, "ar_name": f"{AR_FIRST[first]} {fam}", "branch": branch,
            "dept": dept, "title": title, "manager": None, "status": "Active", "hire": hire,
            "term": None, "cstart": cstart, "cend": cend, "dob": dob, "basic": basic,
            "housing": (basic * Decimal("0.25")).quantize(Q2), "transport": Decimal(R.choice([500, 750, 1000])),
            "shift": "Day",
        })
    # managers: one per (branch, dept), with the manager title
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for e in emps:
        groups[(e["branch"], e["dept"])].append(e)
    for (_b, dept), members in groups.items():
        mgr = members[0]
        mgr["title"] = DEPTS[dept][-1]
        mgr["basic"] = money(28000, 45000)
        mgr["housing"] = (mgr["basic"] * Decimal("0.25")).quantize(Q2)
        for m in members[1:]:
            m["manager"] = mgr["id"]
    # CEO with a very large salary (decimal precision / big numbers)
    ceo = emps[0]
    ceo.update(title="Chief Executive Officer", dept="Operations", basic=Decimal("1250000.75"), manager=None)
    ceo["housing"] = Decimal("312500.19")
    # 20 terminated: 12 before September, 8 during September 2026
    pool = [e for e in emps[1:] if e["manager"]]
    R.shuffle(pool)
    for e in pool[:12]:
        e["status"], e["term"] = "Terminated", D(2026, R.randint(1, 8), R.randint(1, 28))
    for e in pool[12:20]:
        e["status"], e["term"] = "Terminated", D(2026, 9, R.randint(1, 30))
    # 10 new hires starting 2026-10-01
    for e in pool[20:30]:
        e["hire"] = e["cstart"] = D(2026, 10, 1)
    # 5 employees with no department recorded (unassigned in reports)
    for e in pool[30:35]:
        e["dept_blank"] = True
    # night and early shifts
    ops = [e for e in emps if e["dept"] in ("Operations", "Logistics") and e["status"] == "Active"
           and e["hire"] < D(2026, 10, 1) and e is not ceo]
    for e in ops[:50]:
        e["shift"] = "Night"
    cs = [e for e in emps if e["dept"] == "Customer Service" and e["status"] == "Active"
          and e["hire"] < D(2026, 10, 1)]
    for e in cs[:30]:
        e["shift"] = "Early"
    return emps


SHIFTS = {"Day": (mins("08:00"), mins("17:00")), "Night": (mins("22:00"), mins("06:00")),
          "Early": (mins("07:00"), mins("15:00"))}


def master_file(emps: list[dict]) -> None:
    hdr = ["Employee ID", "Full Name", "Arabic Name", "Branch", "Department", "Job Title", "Manager ID",
           "Status", "Hire Date", "Termination Date", "Contract Start", "Contract End", "Date of Birth",
           "Basic Salary", "Housing Allowance", "Transport Allowance", "Shift"]
    rows = []
    for e in emps:
        rows.append([e["id"], e["name"], e["ar_name"], e["branch"], None if e.get("dept_blank") else e["dept"],
                     e["title"], e["manager"], e["status"], e["hire"], e["term"], e["cstart"],
                     e.get("cend_raw", e["cend"]), e["dob"], float(e["basic"]), float(e["housing"]),
                     float(e["transport"]), e["shift"]])
    write_xlsx(DATA / "01_employees_master.xlsx", hdr, rows, sheet="Employees")


# =============================================================================== attendance
def attendance(emps: list[dict]) -> dict:
    pol = POLICY["attendance"]
    start, end = D.fromisoformat(pol["period_start"]), D.fromisoformat(pol["period_end"])
    holidays = {D.fromisoformat(h) for h in pol["holidays"]}
    wd = set(pol["working_days"])
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    workdays = [d for d in days if d.weekday() in wd and d not in holidays]
    offdays = [d for d in days if d not in workdays]
    staff = [e for e in emps if e["status"] == "Active"]
    punches: list[dict] = []  # emp, date, time(min, may exceed 1440 for next day), dir
    exp: list[dict] = []
    plan: dict[tuple[str, D], str] = {}

    def P(emp: str, day: D, m: int, direction: str | None, tag: str = "") -> dict:
        p = {"emp": emp, "day": day, "m": m, "dir": direction, "tag": tag}
        punches.append(p)
        return p

    def E(code: str, emp: str, day: D, **params) -> None:
        exp.append({"code": code, "key": emp, "date": day.isoformat(), **params})

    def normal(e: dict, day: D, four: bool = False) -> None:
        s, f = SHIFTS[e["shift"]]
        fe = f if f > s else f + 1440
        tin = s + R.randint(-20, 10)
        tout = fe + R.randint(-10, 29)
        P(e["id"], day, tin, "IN")
        if four:
            P(e["id"], day, s + 240, "OUT")
            P(e["id"], day, s + 300, "IN")
        P(e["id"], day, tout, "OUT")

    # ---- leave plan (shared with leave reconciliation)
    leave_rows: list[dict] = []
    # choose employees for special cases, all day-shift unless stated
    day_staff = [e for e in staff if e["shift"] == "Day" and e["hire"] < D(2026, 10, 1)]
    night_staff = [e for e in staff if e["shift"] == "Night"]
    R.shuffle(day_staff)
    it = iter(day_staff)

    def take(n: int) -> list[dict]:
        return [next(it) for _ in range(n)]

    special: dict[tuple[str, D], str] = {}

    # approved leave (absent, covered)
    for e in take(25):
        s_i = R.randrange(0, 22)
        ln = R.randint(2, 5)
        ls, le = days[s_i], days[min(s_i + ln - 1, 30)]
        leave_rows.append({"emp": e["id"], "type": R.choice(["Annual", "Sick", "Emergency"]), "start": ls,
                           "end": le, "status": "Approved", "case": "approved_absent"})
    # Arabic approved status
    for e in take(2):
        ls = D(2026, 10, 11)
        leave_rows.append({"emp": e["id"], "type": "سنوية", "start": ls, "end": ls + dt.timedelta(days=2),
                           "status": "معتمدة", "case": "approved_absent"})
    # month boundaries
    e = take(1)[0]
    leave_rows.append({"emp": e["id"], "type": "Annual", "start": D(2026, 9, 28), "end": D(2026, 10, 2),
                       "status": "Approved", "case": "approved_absent"})
    e = take(1)[0]
    leave_rows.append({"emp": e["id"], "type": "Annual", "start": D(2026, 10, 29), "end": D(2026, 11, 3),
                       "status": "Approved", "case": "approved_absent"})
    # attended during approved leave (one day inside each leave)
    for e in take(4):
        ls = D(2026, 10, 18)
        leave_rows.append({"emp": e["id"], "type": "Annual", "start": ls, "end": D(2026, 10, 21),
                           "status": "Approved", "case": "attended_on", "attend": D(2026, 10, 19)})
    # rejected / pending leave: absent -> still NO_PUNCHES
    for e in take(3):
        leave_rows.append({"emp": e["id"], "type": "Annual", "start": D(2026, 10, 6), "end": D(2026, 10, 7),
                           "status": "Rejected", "case": "not_approved_absent"})
    for e in take(2):
        leave_rows.append({"emp": e["id"], "type": "Annual", "start": D(2026, 10, 13), "end": D(2026, 10, 13),
                           "status": "Pending", "case": "not_approved_absent"})
    # duplicate leave rows (approved, absent)
    for e in take(2):
        r = {"emp": e["id"], "type": "Sick", "start": D(2026, 10, 25), "end": D(2026, 10, 26),
             "status": "Approved", "case": "approved_absent"}
        leave_rows += [r, dict(r, case="duplicate_of_previous")]
    # overlapping approved leave
    e = take(1)[0]
    leave_rows += [
        {"emp": e["id"], "type": "Annual", "start": D(2026, 10, 4), "end": D(2026, 10, 7), "status": "Approved",
         "case": "approved_absent"},
        {"emp": e["id"], "type": "Sick", "start": D(2026, 10, 6), "end": D(2026, 10, 8), "status": "Approved",
         "case": "overlap_with_previous"},
    ]
    # same period, conflicting statuses (Approved then Rejected) - employee absent
    e = take(1)[0]
    leave_rows += [
        {"emp": e["id"], "type": "Annual", "start": D(2026, 10, 27), "end": D(2026, 10, 28),
         "status": "Approved", "case": "approved_absent"},
        {"emp": e["id"], "type": "Annual", "start": D(2026, 10, 27), "end": D(2026, 10, 28),
         "status": "Rejected", "case": "status_conflict"},
    ]
    # unknown status: not treated as approved, employee absent
    e = take(1)[0]
    leave_rows.append({"emp": e["id"], "type": "Annual", "start": D(2026, 10, 14), "end": D(2026, 10, 14),
                       "status": "Maybe", "case": "unknown_status_absent"})
    # invalid / unusable rows
    leave_rows.append({"emp": "009999", "type": "Annual", "start": D(2026, 10, 5), "end": D(2026, 10, 6),
                       "status": "Approved", "case": "unknown_employee"})
    leave_rows.append({"emp": "100500", "type": "Sick", "start": D(2026, 10, 12), "end": D(2026, 10, 12),
                       "status": "Approved", "case": "unknown_employee"})
    e = take(1)[0]
    leave_rows.append({"emp": e["id"], "type": "Annual", "start": D(2026, 10, 20), "end": D(2026, 10, 15),
                       "status": "Approved", "case": "end_before_start"})
    leave_rows.append({"emp": None, "type": "Annual", "start": D(2026, 10, 20), "end": D(2026, 10, 21),
                       "status": "Approved", "case": "missing_id"})
    e = take(1)[0]
    leave_rows.append({"emp": e["id"], "type": "Annual", "start": None, "end": D(2026, 10, 21),
                       "status": "Approved", "case": "missing_date"})
    hire_emp = next(x for x in emps if x["hire"] == D(2026, 10, 1))
    leave_rows.append({"emp": hire_emp["id"], "type": "Annual", "start": D(2026, 9, 29), "end": D(2026, 9, 30),
                       "status": "Approved", "case": "before_hire"})
    term_emp = next(x for x in emps if x["term"] and x["term"] < D(2026, 9, 1))
    leave_rows.append({"emp": term_emp["id"], "type": "Annual", "start": term_emp["term"],
                       "end": term_emp["term"] + dt.timedelta(days=3), "status": "Approved",
                       "case": "after_termination"})

    # leave lookup for attendance (approved = status approved/معتمدة, valid dates, known employee)
    def approved_cover(emp: str, day: D) -> dict | None:
        for i, lr in enumerate(leave_rows):
            if lr["emp"] != emp or lr["start"] is None or lr["end"] is None or lr["end"] < lr["start"]:
                continue
            if lr["status"] in ("Approved", "معتمدة") and lr["start"] <= day <= lr["end"]:
                return {"idx": i, **lr}
        return None

    for lr in leave_rows:
        if lr["emp"] is None or lr["start"] is None or lr["end"] is None or lr["end"] < lr["start"]:
            continue
        d = max(lr["start"], start)
        while d <= min(lr["end"], end):
            if lr["case"] == "attended_on" and d == lr.get("attend"):
                special[(lr["emp"], d)] = "attend_on_leave"
            elif (lr["emp"], d) not in special:
                special[(lr["emp"], d)] = "absent"
            d += dt.timedelta(days=1)

    # ---- planted punch anomalies on working days
    def pick_day(e: dict, pool: list[D]) -> D:
        for _ in range(100):
            d = R.choice(pool)
            if (e["id"], d) not in special:
                return d
        raise RuntimeError("no free day")

    cases = [("late", 40), ("late_grace_edge", 15), ("early", 25), ("early_grace_edge", 6), ("overtime", 30),
             ("ot_below", 6), ("missing_out", 18), ("missing_in", 12), ("dup", 7), ("dup_edge2", 3),
             ("not_dup3", 3), ("no_punch", 20), ("out_before_in", 3), ("long", 2), ("unknown_dir", 2),
             ("invalid_punch", 2), ("four_punch", 30)]
    for case, n in cases:
        for e in take(n):
            special[(e["id"], pick_day(e, workdays))] = case
    for e in take(10):
        special[(e["id"], R.choice([d for d in offdays if d not in holidays]))] = "weekend_work"
    for e in take(5):
        special[(e["id"], sorted(holidays)[0])] = "holiday_work"
    R.shuffle(night_staff)
    for e in night_staff[:6]:
        special[(e["id"], pick_day(e, workdays))] = "night_late"
    for e in night_staff[6:9]:
        special[(e["id"], pick_day(e, workdays))] = "night_missing_out"

    late_mins = [11, 11, 12, 15] + [R.randint(13, 120) for _ in range(36)]
    ot_mins = [30, 30, 31] + [R.randint(32, 150) for _ in range(27)]
    early_mins = [11, 12] + [R.randint(13, 180) for _ in range(23)]
    li = oi = ei = 0

    for e in staff:
        s, f = SHIFTS[e["shift"]]
        fe = f if f > s else f + 1440
        for d in days:
            case = special.get((e["id"], d))
            work = d in workdays
            if case is None:
                if work:
                    normal(e, d)
                continue
            if case == "absent":
                lv = approved_cover(e["id"], d)
                if lv and work:
                    E("ABSENCE_COVERED_BY_LEAVE", e["id"], d)
                elif work:
                    E("NO_PUNCHES", e["id"], d)
            elif case == "attend_on_leave":
                normal(e, d)
                E("ATTENDANCE_ON_LEAVE", e["id"], d)
            elif case == "late":
                lm = late_mins[li]
                li += 1
                P(e["id"], d, s + lm, "IN")
                P(e["id"], d, fe + R.randint(0, 20), "OUT")
                E("LATE_ARRIVAL", e["id"], d, minutes=lm)
            elif case == "late_grace_edge":
                P(e["id"], d, s + 10, "IN")
                P(e["id"], d, fe + 5, "OUT")
            elif case == "early":
                em = early_mins[ei]
                ei += 1
                P(e["id"], d, s - 5, "IN")
                P(e["id"], d, fe - em, "OUT")
                E("EARLY_DEPARTURE", e["id"], d, minutes=em)
            elif case == "early_grace_edge":
                P(e["id"], d, s - 5, "IN")
                P(e["id"], d, fe - 10, "OUT")
            elif case == "overtime":
                om = ot_mins[oi]
                oi += 1
                P(e["id"], d, s - 5, "IN")
                P(e["id"], d, fe + om, "OUT")
                E("OVERTIME_CANDIDATE", e["id"], d, minutes=om)
            elif case == "ot_below":
                P(e["id"], d, s - 5, "IN")
                P(e["id"], d, fe + 29, "OUT")
            elif case == "missing_out":
                P(e["id"], d, s - 3, "IN")
                E("MISSING_CHECK_OUT", e["id"], d)
            elif case == "missing_in":
                P(e["id"], d, fe + 2, "OUT")
                E("MISSING_CHECK_IN", e["id"], d)
            elif case == "dup":
                t = s - 6
                P(e["id"], d, t, "IN")
                P(e["id"], d, t + 1, "IN", "dup")
                P(e["id"], d, fe + 3, "OUT")
                E("DUPLICATE_PUNCH", e["id"], d, time=hm(t + 1))
            elif case == "dup_edge2":
                t = s - 6
                P(e["id"], d, t, "IN")
                P(e["id"], d, t + 2, "IN", "dup")
                P(e["id"], d, fe + 3, "OUT")
                E("DUPLICATE_PUNCH", e["id"], d, time=hm(t + 2))
            elif case == "not_dup3":
                t = s - 6
                P(e["id"], d, t, "IN")
                P(e["id"], d, t + 3, "IN")
                P(e["id"], d, fe + 3, "OUT")
            elif case == "no_punch":
                E("NO_PUNCHES", e["id"], d)
            elif case == "out_before_in":
                P(e["id"], d, s - 10, "OUT")
                P(e["id"], d, s + 5, "IN")
                E("OUT_BEFORE_IN", e["id"], d)
            elif case == "long":
                P(e["id"], d, s, "IN")
                P(e["id"], d, fe + 510, "OUT")  # 17:00 + 8.5 h = 01:30 next day, 17.5 h worked
                E("LONG_SHIFT", e["id"], d)
                E("OVERTIME_CANDIDATE", e["id"], d, minutes=510)
            elif case == "unknown_dir":
                normal(e, d)
                P(e["id"], d, s + 180, "BREAK")
                E("UNKNOWN_DIRECTION", e["id"], d)
            elif case == "invalid_punch":
                normal(e, d)
                P(e["id"], d, -1, "IN", "invalid")
                E("INVALID_PUNCH", e["id"], d)
            elif case == "four_punch":
                normal(e, d, four=True)
            elif case == "weekend_work":
                P(e["id"], d, s + 60, "IN")
                P(e["id"], d, s + 300, "OUT")
                E("WORK_ON_OFF_DAY", e["id"], d, kind="weekend")
            elif case == "holiday_work":
                P(e["id"], d, s, "IN")
                P(e["id"], d, s + 240, "OUT")
                E("WORK_ON_OFF_DAY", e["id"], d, kind="holiday")
            elif case == "night_late":
                P(e["id"], d, s + 30, "IN")
                P(e["id"], d, fe + 2, "OUT")
                E("LATE_ARRIVAL", e["id"], d, minutes=30)
            elif case == "night_missing_out":
                P(e["id"], d, s - 4, "IN")
                E("MISSING_CHECK_OUT", e["id"], d)
            else:
                raise AssertionError(case)
    # rows without an employee ID
    for d in (D(2026, 10, 5), D(2026, 10, 20)):
        P("", d, mins("08:01"), "IN", "missing_id")

    # ---- schedule file
    sched_rows = [[e["id"], hm(SHIFTS[e["shift"]][0]), hm(SHIFTS[e["shift"]][1])]
                  for e in staff if e["shift"] != "Day"]
    # repeated identical row (no conflict), and a conflicting second shift (first one is used)
    dup_e = next(e for e in staff if e["shift"] == "Early")
    sched_rows.append([dup_e["id"], "07:00", "15:00"])
    conf_e = next(e for e in staff if e["shift"] == "Night")
    sched_rows.append([conf_e["id"], "08:00", "17:00"])
    sched_rows.append(["", "08:00", "17:00"])
    bad_e = day_staff[-1]
    sched_rows.append([bad_e["id"], "8 o'clock", "17:00"])
    sched_exp = [
        {"code": "SCHEDULE_CONFLICT", "key": conf_e["id"]},
        {"code": "SCHEDULE_MISSING_ID", "key": None},
        {"code": "SCHEDULE_INVALID_TIME", "key": bad_e["id"]},
    ]

    # ---- write punch log (sorted like a clock export: date, time, employee)
    def stamp(p: dict) -> tuple[D, str]:
        if p["m"] < 0:
            return p["day"], "25:61"
        extra, m = divmod(p["m"], 1440)
        return p["day"] + dt.timedelta(days=extra), hm(m)

    rows = []
    for p in punches:
        d, t = stamp(p)
        rows.append((d, t, p["emp"], p["dir"], p))
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    names = {e["id"]: e["name"] for e in emps}
    depts = {e["id"]: (None if e.get("dept_blank") else e["dept"]) for e in emps}
    out_rows = []
    for i, (d, t, emp, direction, p) in enumerate(rows):
        p["row"] = i + 2
        out_rows.append([emp or None, names.get(emp), depts.get(emp), d, t, direction])
    write_xlsx(DATA / "02_attendance_punches_2026-10.xlsx",
               ["Employee ID", "Employee Name", "Department", "Date", "Time", "Direction"], out_rows,
               sheet="Punches")
    write_xlsx(DATA / "03_shift_schedule.xlsx", ["Employee ID", "Shift Start", "Shift End"], sched_rows,
               sheet="Schedule")
    for p in punches:
        if p["tag"] == "dup":
            for x in exp:
                if x["code"] == "DUPLICATE_PUNCH" and x["key"] == p["emp"] and x["date"] == p["day"].isoformat():
                    x["row"] = p["row"]
        if p["tag"] == "missing_id":
            exp.append({"code": "MISSING_ID", "key": None, "date": None, "row": p["row"]})

    # ---- leave file
    lrows = []
    for i, lr in enumerate(leave_rows):
        lr["row"] = i + 2
        lrows.append([lr["emp"], lr["type"], lr["start"], lr["end"], lr["status"]])
    write_xlsx(DATA / "04_leave_requests_2026-10.xlsx",
               ["Employee ID", "Leave Type", "Start Date", "End Date", "Status"], lrows, sheet="Leave")

    # attendance-task findings coming from the leave file parse (prepended by the task)
    for lr in leave_rows:
        if lr["case"] == "missing_id":
            exp.append({"code": "LEAVE_MISSING_EMPLOYEE_ID", "key": None, "date": None, "row": lr["row"]})
        elif lr["case"] == "missing_date":
            exp.append({"code": "LEAVE_MISSING_DATE", "key": lr["emp"], "date": None, "row": lr["row"]})
        elif lr["case"] == "end_before_start":
            exp.append({"code": "LEAVE_END_BEFORE_START", "key": lr["emp"], "date": None, "row": lr["row"]})
        elif lr["case"] == "unknown_status_absent":
            exp.append({"code": "LEAVE_STATUS_UNKNOWN", "key": lr["emp"], "date": None, "row": lr["row"]})
    exp += [dict(x, date=None) for x in sched_exp]

    # expected daily-summary size: every employee x every working day + off days with punches
    by_emp_days: dict[str, set[D]] = defaultdict(set)
    for p in punches:
        if p["emp"] and p["tag"] != "invalid":
            by_emp_days[p["emp"]].add(p["day"])
    n_emp = len(by_emp_days)
    off_with = sum(1 for emp, ds_ in by_emp_days.items() for d in ds_ if d in offdays)
    summary_rows = n_emp * len(workdays) + off_with
    # employees in the schedule with an invalid time fall back to the default shift; the conflicting
    # employee keeps the first (night) shift. Both are planned as such above.
    return {
        "leave_rows": leave_rows,
        "expected": {
            "task": "attendance",
            "policy": POLICY["attendance"],
            "files": ["02_attendance_punches_2026-10.xlsx", "03_shift_schedule.xlsx",
                      "04_leave_requests_2026-10.xlsx"],
            "findings": exp,
            "summary_rows": summary_rows,
            "employees": n_emp,
            "punch_rows": len(out_rows),
            "workdays": len(workdays),
            "notes": [
                "Late = minutes after shift start, flagged only when > grace (10).",
                "Early = minutes before shift end, flagged only when > grace (10).",
                "Overtime candidate when minutes after shift end >= threshold (30).",
                "Duplicate = same direction within <= 2 minutes; 3 minutes apart is not a duplicate.",
                "A working day with no punches is NO_PUNCHES (review), never absence; with approved leave it "
                "is ABSENCE_COVERED_BY_LEAVE (info). Rejected, pending and unknown-status leave do not cover.",
            ],
        },
        "punches": punches,
        "staff_ids": [e["id"] for e in staff],
    }


# =============================================================================== leave reconciliation
def leave_expected(leave_rows: list[dict], att: dict, emps: list[dict]) -> dict:
    master_ids = {e["id"] for e in emps}
    by_id = {e["id"]: e for e in emps}
    F: list[dict] = []
    for lr in leave_rows:
        c, row, emp = lr["case"], lr["row"], lr["emp"]
        if c == "missing_id":
            F.append({"code": "LEAVE_MISSING_EMPLOYEE_ID", "row": row, "key": None})
        elif c == "missing_date":
            F.append({"code": "LEAVE_MISSING_DATE", "row": row, "key": emp})
        elif c == "end_before_start":
            F.append({"code": "LEAVE_END_BEFORE_START", "row": row, "key": emp})
        elif c == "unknown_status_absent":
            F.append({"code": "LEAVE_STATUS_UNKNOWN", "row": row, "key": emp})
        elif c == "duplicate_of_previous":
            F.append({"code": "LEAVE_DUPLICATE", "row": row, "key": emp, "first_row": row - 1})
        elif c == "overlap_with_previous":
            F.append({"code": "LEAVE_OVERLAP", "row": row, "key": emp, "other_row": row - 1})
        elif c == "status_conflict":
            F.append({"code": "LEAVE_STATUS_CONFLICT", "row": row, "key": emp, "first_row": row - 1})
        elif c == "unknown_employee":
            F.append({"code": "LEAVE_UNKNOWN_EMPLOYEE", "row": row, "key": emp})
        elif c == "before_hire":
            F.append({"code": "LEAVE_BEFORE_HIRE", "row": row, "key": emp, "hire": by_id[emp]["hire"].isoformat()})
        elif c == "after_termination":
            F.append({"code": "LEAVE_AFTER_TERMINATION", "row": row, "key": emp,
                      "termination": by_id[emp]["term"].isoformat()})
    # attendance during approved leave: one finding per employee-day with punches
    for lr in leave_rows:
        if lr["case"] == "attended_on":
            F.append({"code": "ATTENDANCE_DURING_LEAVE", "key": lr["emp"], "date": lr["attend"].isoformat(),
                      "leave_row": lr["row"]})
    # unknown employees in the attendance file (none planted: every punch ID is in the master)
    punch_ids = {p["emp"] for p in att["punches"] if p["emp"]}
    assert punch_ids <= master_ids
    valid = [lr for lr in leave_rows if lr["case"] not in ("missing_id", "missing_date", "end_before_start")]
    return {
        "task": "leave",
        "files": ["04_leave_requests_2026-10.xlsx", "02_attendance_punches_2026-10.xlsx",
                  "01_employees_master.xlsx"],
        "findings": F,
        "leave_rows": len(leave_rows),
        "valid_records": len(valid),
        "approved": sum(1 for lr in valid if lr["status"] in ("Approved", "معتمدة")),
        "not_approved": sum(1 for lr in valid if lr["status"] in ("Rejected", "Pending")),
        "unknown_status": sum(1 for lr in valid if lr["status"] not in ("Approved", "معتمدة", "Rejected",
                                                                          "Pending")),
        "notes": ["Pending and rejected leave never count as approved.",
                  "Overlap is reported once per overlapping pair of non-rejected records."],
    }


# =============================================================================== payroll
def payroll(emps: list[dict]) -> dict:
    pol = POLICY["payroll"]
    thr = Decimal(pol["change_threshold_pct"])
    oct_staff = [e for e in emps if e["status"] == "Active"]
    sep_staff = [e for e in emps if e["status"] == "Active" and e["hire"] < D(2026, 10, 1)] + \
        [e for e in emps if e["term"] and e["term"] >= D(2026, 9, 1)]
    by_id = {e["id"]: e for e in emps}
    F: list[dict] = []

    def base(e: dict) -> dict:
        return {"id": e["id"], "name": e["name"], "basic": e["basic"], "housing": e["housing"],
                "transport": e["transport"], "ot_h": Decimal(0), "ot_a": Decimal(0), "status": "Active"}

    prev = {e["id"]: base(e) for e in sep_staff}
    for e in sep_staff:
        if e["term"]:
            prev[e["id"]]["status"] = "Final settlement"
    cur = {e["id"]: base(e) for e in oct_staff}
    pool = [e["id"] for e in oct_staff if e["id"] in prev and e["id"] != "000001"]
    R.shuffle(pool)
    it = iter(pool)

    def take(n: int) -> list[str]:
        return [next(it) for _ in range(n)]

    # forgotten in October
    forgotten = take(2)
    for i in forgotten:
        del cur[i]
    # salary changes (Basic Salary)
    changes: list[tuple[str, Decimal, Decimal]] = []
    for i, pct in zip(take(15), [Decimal(x) for x in
                                 ["12", "25", "10", "10", "15", "30", "11", "20", "50", "13", "18", "40", "14",
                                  "16", "22"]], strict=True):
        old = cur[i]["basic"]
        new = (old * (100 + pct) / 100).quantize(Q2, ROUND_HALF_UP)
        cur[i]["basic"] = new
        changes.append((i, old, new))
    for i in take(10):  # 5 % raise: below threshold
        old = cur[i]["basic"]
        cur[i]["basic"] = (old * Decimal("1.05")).quantize(Q2, ROUND_HALF_UP)
        changes.append((i, old, cur[i]["basic"]))
    # boundary: +9.995 % -> displayed as 10.00 % when rounded, but below the 10 % threshold
    b = take(1)[0]
    prev[b]["basic"] = Decimal("10000.00")
    cur[b]["basic"] = Decimal("10999.50")
    changes.append((b, Decimal("10000.00"), Decimal("10999.50")))
    # boundary: exactly +10.00 %
    b2 = take(1)[0]
    prev[b2]["basic"] = Decimal("8000.00")
    cur[b2]["basic"] = Decimal("8800.00")
    changes.append((b2, Decimal("8000.00"), Decimal("8800.00")))
    # decrease -15 %
    dcr = take(1)[0]
    old = cur[dcr]["basic"]
    cur[dcr]["basic"] = (old * Decimal("0.85")).quantize(Q2, ROUND_HALF_UP)
    changes.append((dcr, old, cur[dcr]["basic"]))
    # allowance from 0 (pct not computable -> flagged)
    z = take(1)[0]
    prev[z]["transport"] = Decimal(0)
    cur[z]["transport"] = Decimal(750)
    # overtime approvals
    ot_ids = take(120)
    approved: dict[str, tuple[Decimal, Decimal]] = {}
    for i in ot_ids:
        h = Decimal(R.randint(2, 30))
        rate = (cur[i]["basic"] / Decimal(240) * Decimal("1.5")).quantize(Q2, ROUND_HALF_UP)
        approved[i] = (h, (h * rate).quantize(Q2, ROUND_HALF_UP))
        cur[i]["ot_h"], cur[i]["ot_a"] = approved[i]
    ot_mis_amount = ot_ids[:4]
    for i in ot_mis_amount:
        cur[i]["ot_a"] += Decimal("150.00")
    ot_mis_hours = ot_ids[4:6]
    for i in ot_mis_hours:
        cur[i]["ot_h"] += Decimal(3)
    ot_unpaid = ot_ids[6:8]
    for i in ot_unpaid:
        cur[i]["ot_h"], cur[i]["ot_a"] = Decimal(0), Decimal(0)
    split = ot_ids[8]  # approval split over two rows in the overtime file
    invalid_ot = ot_ids[9]  # hours cell is "abc" in the approval file
    not_approved = take(3)
    for i in not_approved:
        cur[i]["ot_h"], cur[i]["ot_a"] = Decimal(6), Decimal("420.00")
    # terminated employees still paid in October (terminated in June or earlier)
    paid_term = [e for e in emps if e["term"] and e["term"] < D(2026, 7, 1)][:3]
    for e in paid_term:
        cur[e["id"]] = base(e)
    # status conflict: payroll says Active, master says Terminated -> covered by TERMINATED finding
    # employee not in master
    ghost = {"id": "777777", "name": "Test Person Ghost", "basic": Decimal(9000), "housing": Decimal(2250),
             "transport": Decimal(500), "ot_h": Decimal(0), "ot_a": Decimal(0), "status": "Active"}
    cur["777777"] = ghost

    # ---- write current payroll with planted cell-level problems
    order = sorted(cur)
    R.shuffle(order)
    special_cells: dict[str, dict] = {}
    pool2 = [i for i in order if i in prev and i not in {c[0] for c in changes} and i not in approved
             and i not in not_approved and i not in {e["id"] for e in paid_term} and i != "000001" and i != z]
    R.shuffle(pool2)
    it2 = iter(pool2)
    neg = next(it2)
    special_cells[neg] = {"housing": "-1250.00"}
    inv = next(it2)
    special_cells[inv] = {"transport": "4,5OO"}
    prec = next(it2)
    special_cells[prec] = {"basic": "15000.125"}
    mism = [next(it2) for _ in range(6)]
    mism_diff = [Decimal("100.00"), Decimal("0.01"), Decimal("-250.00"), Decimal("1000.00"), Decimal("-0.01"),
                 Decimal("37.50")]
    noname = [next(it2) for _ in range(2)]
    arabic_digits = next(it2)
    special_cells[arabic_digits] = {"transport": f"{cur[arabic_digits]['transport']:.0f}".translate(
        str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))}
    thousands = next(it2)
    dup = next(it2)

    def gross(r: dict, basic: Decimal | None = None, housing: Decimal | None = None) -> Decimal:
        return (basic if basic is not None else r["basic"]) + (housing if housing is not None else r["housing"]) \
            + r["transport"] + r["ot_a"]

    hdr = ["Employee ID", "Employee Name", "Basic Salary", "Housing Allowance", "Transport Allowance",
           "Overtime Hours", "Overtime Amount", "Gross Pay", "Payroll Status"]
    rows: list[list] = []
    rowno: dict[str, int] = {}
    cur_vals: dict[str, dict] = {}
    for i in order:
        r = cur[i]
        sc = special_cells.get(i, {})
        basic = sc.get("basic", str(r["basic"]))
        housing = sc.get("housing", str(r["housing"]))
        transport = sc.get("transport", str(r["transport"]))
        if i == thousands:
            basic = f"{r['basic']:,.2f}"
        g = gross(r, Decimal(sc["basic"]) if "basic" in sc else None,
                  Decimal(sc["housing"]) if "housing" in sc else None)
        if i in mism:
            g += mism_diff[mism.index(i)]
        if i == "000001":
            basic = "1,250,000.75"
        name = None if i in noname else r["name"]
        rows.append([i, name, basic, housing, transport, str(r["ot_h"]) if r["ot_h"] else "0",
                     str(r["ot_a"]) if r["ot_a"] else "0", str(g), r["status"]])
        rowno[i] = len(rows) + 1
        cur_vals[i] = {"basic": basic, "housing": housing, "transport": transport, "gross": g}
    # duplicate payroll line (same employee twice) and a line without an ID
    rows.append(list(rows[rowno[dup] - 2]))
    dup_row2 = len(rows) + 1
    rows.append([None, "Unknown Line", "5000", "1250", "500", "0", "0", "6750", "Active"])
    missing_id_row = len(rows) + 1
    write_xlsx(DATA / "05_payroll_2026-10.xlsx", hdr, rows, sheet="Payroll Oct 2026")

    # previous payroll (clean)
    prows = []
    prow: dict[str, int] = {}
    for i in sorted(prev):
        r = prev[i]
        prows.append([i, r["name"], str(r["basic"]), str(r["housing"]), str(r["transport"]), "0", "0",
                      str(r["basic"] + r["housing"] + r["transport"]), r["status"]])
        prow[i] = len(prows) + 1
    write_xlsx(DATA / "06_payroll_2026-09.xlsx", hdr, prows, sheet="Payroll Sep 2026")

    # overtime approvals
    orows = []
    for i in ot_ids:
        h, a = approved[i]
        if i == split:
            orows.append([i, str(h - 1), str(a - Decimal("10.00")), "2026-10"])
            orows.append([i, "1", "10.00", "2026-10"])
        elif i == invalid_ot:
            orows.append([i, "abc", str(a), "2026-10"])
        else:
            orows.append([i, str(h), str(a), "2026-10"])
    write_xlsx(DATA / "07_overtime_approved_2026-10.xlsx",
               ["Employee ID", "Approved Hours", "Approved Amount", "Month"], orows, sheet="Overtime")

    # ---------------- expected findings
    F.append({"code": "PAYROLL_DUPLICATE", "key": dup, "rows": [rowno[dup], dup_row2]})
    F.append({"code": "PAYROLL_MISSING_ID", "key": None, "row": missing_id_row})
    F.append({"code": "PAYROLL_NEGATIVE_AMOUNT", "key": neg, "column": "Housing Allowance"})
    F.append({"code": "PAYROLL_INVALID_AMOUNT", "key": inv, "column": "Transport Allowance"})
    F.append({"code": "PAYROLL_PRECISION", "key": prec, "column": "Basic Salary"})
    F.append({"code": "PAYROLL_PRECISION", "key": prec, "column": "Gross Pay"})  # gross inherits 3 decimals
    for i, dd in zip(mism, mism_diff, strict=True):
        F.append({"code": "PAYROLL_TOTAL_MISMATCH", "key": i, "difference": str(dd)})
    for i in noname:
        F.append({"code": "PAYROLL_MISSING_FIELD", "key": i, "column": "Employee Name"})
    cur_ids = set(cur)
    for i in sorted(cur_ids - set(prev)):
        F.append({"code": "PAYROLL_NEW_EMPLOYEE", "key": i})
    for i in sorted(set(prev) - cur_ids):
        F.append({"code": "PAYROLL_MISSING_EMPLOYEE", "key": i})
    # period-on-period changes (unrounded percentage compared with the threshold)
    def val(v: str) -> Decimal | None:
        t = v.replace(",", "").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
        try:
            return Decimal(t)
        except Exception:
            return None
    comp_rows = 0
    comparison: list[dict] = []
    for i in sorted(cur_ids & set(prev)):
        for col, k in (("Basic Salary", "basic"), ("Housing Allowance", "housing"),
                       ("Transport Allowance", "transport")):
            a = prev[i][k]
            bval = val(cur_vals[i][k])
            if bval is None or a == bval:
                continue
            comp_rows += 1
            diff = bval - a
            flagged = a == 0 or abs(diff) * 100 >= thr * abs(a)
            comparison.append({"key": i, "column": col, "previous": str(a), "current": str(bval),
                               "difference": str(diff),
                               "pct": None if a == 0 else str((diff / a * 100).quantize(Q2, ROUND_HALF_UP)),
                               "flagged": flagged})
            if flagged:
                pct = "n/a" if a == 0 else str((diff / a * 100).quantize(Q2, ROUND_HALF_UP))
                F.append({"code": "PAYROLL_UNEXPECTED_CHANGE", "key": i, "column": col, "difference": str(diff),
                          "pct": pct})
    # overtime
    for i in ot_mis_amount:
        F.append({"code": "OVERTIME_MISMATCH", "key": i, "kind": "amount", "difference": "150.00"})
    for i in ot_mis_hours:
        F.append({"code": "OVERTIME_MISMATCH", "key": i, "kind": "hours", "difference": "3"})
    for i in ot_unpaid:
        F.append({"code": "OVERTIME_MISMATCH", "key": i, "kind": "hours"})
        F.append({"code": "OVERTIME_MISMATCH", "key": i, "kind": "amount"})
    for i in not_approved:
        F.append({"code": "OVERTIME_NOT_APPROVED", "key": i, "kind": "hours"})
        F.append({"code": "OVERTIME_NOT_APPROVED", "key": i, "kind": "amount"})
    F.append({"code": "OVERTIME_INVALID_VALUE", "key": invalid_ot, "column": "Approved Hours"})
    F.append({"code": "OVERTIME_MISMATCH", "key": invalid_ot, "kind": "hours"})
    # master status
    for e in paid_term:
        F.append({"code": "PAYROLL_TERMINATED_EMPLOYEE", "key": e["id"]})
        # separate documented check: payroll status text differs from the master status
        F.append({"code": "PAYROLL_STATUS_CONFLICT", "key": e["id"]})
    F.append({"code": "PAYROLL_NOT_IN_MASTER", "key": "777777"})

    # totals (exact decimals; invalid cells count as 0, duplicates count once: first record)
    def tot(rowsrc: dict[str, dict], key: str) -> Decimal:
        s = Decimal(0)
        for i, r in rowsrc.items():
            v = val(r[key]) if isinstance(r[key], str) else r[key]
            s += v or Decimal(0)
        return s
    all_lines = {c: Decimal(0) for c in ("Basic Salary", "Housing Allowance", "Transport Allowance")}
    for r in rows:
        for c, j in (("Basic Salary", 2), ("Housing Allowance", 3), ("Transport Allowance", 4)):
            all_lines[c] += val(str(r[j])) or Decimal(0)
    totals = {
        "current_all_lines": {c: str(v) for c, v in all_lines.items()},
        "current": {c: str(tot(cur_vals, k)) for c, k in (("Basic Salary", "basic"), ("Housing Allowance", "housing"),
                                                          ("Transport Allowance", "transport"))},
        "previous": {c: str(sum((prev[i][k] for i in prev), Decimal(0))) for c, k in
                     (("Basic Salary", "basic"), ("Housing Allowance", "housing"), ("Transport Allowance",
                                                                                    "transport"))},
    }
    return {
        "task": "payroll",
        "policy": pol,
        "files": ["05_payroll_2026-10.xlsx", "06_payroll_2026-09.xlsx", "07_overtime_approved_2026-10.xlsx",
                  "01_employees_master.xlsx"],
        "findings": F,
        "totals": totals,
        "comparison_rows": comp_rows,
        "comparison": comparison,
        "current_rows": len(rows),
        "notes": [
            "Change flagged when |difference| x 100 >= threshold x |previous| (unrounded), or previous is 0.",
            "Employee 'boundary +9.995 %' (10000.00 -> 10999.50) must NOT be flagged at a 10 % threshold.",
            "Employee 'boundary +10.00 %' (8000.00 -> 8800.00) must be flagged.",
            f"+9.995 % case: {b}; exact 10 % case: {b2}.",
        ],
        "cases": {"boundary_9_995": b, "boundary_10": b2, "ceo": "000001", "arabic_digits": arabic_digits,
                  "thousands_separator": thousands},
    }


# =============================================================================== monthly / compare snapshots
def snapshots(emps: list[dict]) -> tuple[dict, dict]:
    pe = D.fromisoformat(POLICY["monthly"]["period_end"])
    hdr_prev = ["Employee ID", "Full Name", "Department", "Job Title", "Branch", "Status", "Termination Date",
                "Basic Salary"]
    sep = [e for e in emps if (e["status"] == "Active" and e["hire"] < D(2026, 10, 1))
           or (e["term"] and e["term"] >= D(2026, 9, 1))]
    prev = {e["id"]: {"Employee ID": e["id"], "Full Name": e["name"], "Department": e["dept"],
                      "Job Title": e["title"], "Branch": e["branch"],
                      "Status": "Terminated" if e["term"] else "Active",
                      "Termination Date": e["term"].isoformat() if e["term"] else None,
                      "Basic Salary": f"{e['basic']:.2f}"} for e in sep}
    cur = {e["id"]: {"Employee ID": e["id"], "Full Name": e["name"], "Department": e["dept"],
                     "Job Title": e["title"], "Branch": e["branch"], "Status": "Active",
                     "Termination Date": None, "Basic Salary": f"{e['basic']:.2f}"}
           for e in emps if e["status"] == "Active"}
    pool = sorted(set(prev) & set(cur) - {"000001"})
    R.shuffle(pool)
    it = iter(pool)

    def take(n: int) -> list[str]:
        return [next(it) for _ in range(n)]

    F: list[dict] = []
    cells: list[dict] = []  # expected cell changes (compare task)
    # missing without evidence (removed from current, previous says Active, no date)
    for i in take(3):
        del cur[i]
        F.append({"code": "MONTHLY_MISSING_EMPLOYEE", "key": i})
    # missing with a FUTURE termination date -> not confirmed
    i = take(1)[0]
    prev[i]["Termination Date"] = "2026-11-15"
    del cur[i]
    F.append({"code": "MONTHLY_MISSING_EMPLOYEE", "key": i})
    # resigned status without date -> confirmed by status
    i = take(1)[0]
    prev[i]["Status"] = "Resigned"
    del cur[i]
    F.append({"code": "MONTHLY_TERMINATION_CONFIRMED", "key": i})
    for e in emps:
        if e["term"] and e["term"] >= D(2026, 9, 1):
            assert e["term"] <= pe
            F.append({"code": "MONTHLY_TERMINATION_CONFIRMED", "key": e["id"]})
    for e in emps:
        if e["status"] == "Active" and e["hire"] == D(2026, 10, 1):
            F.append({"code": "MONTHLY_NEW_EMPLOYEE", "key": e["id"]})
    # department transfers
    for i in take(12):
        old = cur[i]["Department"]
        new = R.choice([d for d in DEPTS if d != old])
        cur[i]["Department"] = new
        F.append({"code": "MONTHLY_DEPARTMENT_CHANGE", "key": i, "old": old, "new": new})
        cells.append({"key": i, "column": "Department", "old": old, "new": new})
    for i in take(8):
        old = cur[i]["Job Title"]
        new = "Senior " + old
        cur[i]["Job Title"] = new
        F.append({"code": "MONTHLY_TITLE_CHANGE", "key": i, "old": old, "new": new})
        cells.append({"key": i, "column": "Job Title", "old": old, "new": new})
    for i in take(15):
        old = Decimal(cur[i]["Basic Salary"])
        new = (old + Decimal(R.choice([250, 500, 750, 1000, 1500, -300]))).quantize(Q2)
        cur[i]["Basic Salary"] = f"{new:.2f}"
        F.append({"code": "MONTHLY_SALARY_CHANGE", "key": i, "old": f"{old:.2f}", "new": f"{new:.2f}",
                  "difference": str(new - old)})
        cells.append({"key": i, "column": "Basic Salary", "old": f"{old:.2f}", "new": f"{new:.2f}"})
    for i in take(3):
        cur[i]["Status"] = "Suspended"
        F.append({"code": "MONTHLY_STATUS_CHANGE", "key": i, "old": "Active", "new": "Suspended"})
        cells.append({"key": i, "column": "Status", "old": "Active", "new": "Suspended"})
    for i in take(4):
        old = cur[i]["Full Name"]
        new = old.replace(" ", "  ", 1).replace("a", "aa", 1) if "a" in old else old + "h"
        new = " ".join(new.split())
        cur[i]["Full Name"] = new
        F.append({"code": "MONTHLY_DETAIL_CHANGE", "key": i, "column": "Full Name", "old": old, "new": new})
        cells.append({"key": i, "column": "Full Name", "old": old, "new": new})
    for i in take(3):
        old = cur[i]["Branch"]
        new = R.choice([b for b in BRANCHES if b != old])
        cur[i]["Branch"] = new
        F.append({"code": "MONTHLY_DETAIL_CHANGE", "key": i, "column": "Branch", "old": old, "new": new})
        cells.append({"key": i, "column": "Branch", "old": old, "new": new})
    # formatting-only differences that must NOT be reported
    no_change = {}
    for i in take(5):
        cur[i]["Basic Salary"] = str(Decimal(cur[i]["Basic Salary"]).normalize().quantize(Decimal(1))) \
            if Decimal(cur[i]["Basic Salary"]) == Decimal(cur[i]["Basic Salary"]).to_integral() else \
            cur[i]["Basic Salary"]
        no_change[i] = "salary without decimals"
    for i in take(5):
        cur[i]["Full Name"] = "  " + cur[i]["Full Name"] + "   "
        no_change[i] = "name with extra spaces"
    # ID written without leading zeros in October -> new + missing (not guessed as the same person)
    i = take(1)[0]
    rec = cur.pop(i)
    short = str(int(i))
    rec["Employee ID"] = short
    cur[short] = rec
    F.append({"code": "MONTHLY_MISSING_EMPLOYEE", "key": i})
    F.append({"code": "MONTHLY_NEW_EMPLOYEE", "key": short})
    # duplicated ID in October: cannot be matched -> DUPLICATE_KEY only (no added/removed/changed)
    dupid = take(1)[0]
    F.append({"code": "DUPLICATE_KEY", "key": dupid, "file": "new", "count": 2})  # one per duplicated row
    F.append({"code": "DUPLICATE_KEY", "key": dupid, "file": "new", "count": 2})

    def write(path: Path, data: dict, hdr: list[str], dup_of: str | None = None) -> dict[str, int]:
        ids = list(data)
        R.shuffle(ids)
        rows, rowmap = [], {}
        for k in ids:
            rows.append([data[k][h] for h in hdr])
            rowmap[k] = len(rows) + 1
        if dup_of:
            rows.append([data[dup_of][h] for h in hdr])
        write_xlsx(path, hdr, rows, sheet="Employees")
        return rowmap

    write(DATA / "08_employees_2026-09.xlsx", prev, hdr_prev)
    hdr_cur = ["Employee ID", "Basic Salary", "Status", "Full Name", "Job Title", "Department", "Branch",
               "Termination Date"]  # different column order
    write(DATA / "09_employees_2026-10.xlsx", cur, hdr_cur, dup_of=dupid)

    added = sorted(k for k in cur if k not in prev)
    removed = sorted(k for k in prev if k not in cur)
    monthly = {
        "task": "monthly",
        "files": ["08_employees_2026-09.xlsx", "09_employees_2026-10.xlsx"],
        "policy": POLICY["monthly"],
        "findings": F,
        "no_change_expected": no_change,
        "duplicate_id_in_current": dupid,
        "notes": ["A missing employee is 'terminated' only with a terminated status or a termination date "
                  "on/before the period end; otherwise it is review.",
                  "The ID duplicated in the current month cannot be matched: it must be reported as a duplicate "
                  "key and must NOT be reported as missing, terminated or changed."],
    }
    compare = {
        "task": "compare",
        "files": monthly["files"],
        "key": "Employee ID",
        "added": [k for k in added],
        "removed": [k for k in removed if k != dupid],
        "cells": cells,
        "duplicate_key": dupid,
        "rows_old": len(prev),
        "rows_new": len(cur) + 1,
        "notes": ["Columns are in a different order and rows are shuffled: no false differences allowed.",
                  "'8500' vs '8500.00' and extra spaces are not differences (numeric-tolerant, trimmed)."],
    }
    return monthly, compare


# =============================================================================== contracts & documents
def contracts(emps: list[dict]) -> dict:
    ref = D.fromisoformat(POLICY["expiry"]["reference_date"])
    periods = POLICY["expiry"]["periods"]
    edge_days = [-400, -30, -1, 0, 1, 29, 30, 31, 59, 60, 61, 89, 90, 91, 365]
    pool = list(emps[1:])
    R.shuffle(pool)
    it = iter(pool)
    for dd in edge_days:
        e = next(it)
        e["cend"] = ref + dt.timedelta(days=dd)
        e["edge"] = dd
    for _ in range(4):
        e = next(it)
        e["cend_raw"] = None
    e = next(it)
    e["cend_raw"] = "2026-02-30"
    e = next(it)
    e["cend_raw"] = "31/02/2027"
    e = next(it)
    e["cend_raw"] = "03/04/2027"  # ambiguous day/month in automatic mode
    e = next(it)
    e["cend_raw"] = "٢٠٢٧-٠٥-١٥"  # Arabic-Indic digits, valid
    for _ in range(2):  # end before start
        e = next(it)
        e["cend"] = e["cstart"] - dt.timedelta(days=10)
    F: list[dict] = []
    bands: dict[str, int] = defaultdict(int)
    for e in emps:
        raw = e.get("cend_raw", e["cend"])
        if "cend_raw" in e and raw is None:
            F.append({"code": "CONTRACT_MISSING_DATE", "key": e["id"]})
            bands["missing"] += 1
            continue
        if isinstance(raw, str):
            if raw == "03/04/2027":
                F.append({"code": "AMBIGUOUS_DATE", "key": e["id"]})
                bands["ambiguous"] += 1
                continue
            if raw in ("2026-02-30", "31/02/2027"):
                F.append({"code": "INVALID_DATE", "key": e["id"]})
                bands["invalid"] += 1
                continue
            raw = D(2027, 5, 15)
        days = (raw - ref).days
        if days < 0:
            F.append({"code": "CONTRACT_EXPIRED", "key": e["id"], "days": -days})
            bands["expired"] += 1
        else:
            for p in periods:
                if days <= p:
                    F.append({"code": "CONTRACT_EXPIRING", "key": e["id"], "days": days, "period": p})
                    bands[f"within_{p}"] += 1
                    break
            else:
                bands["later"] += 1
        if raw < e["cstart"]:
            F.append({"code": "END_BEFORE_START", "key": e["id"]})
    return {"task": "contracts", "files": ["01_employees_master.xlsx"], "reference_date": ref.isoformat(),
            "periods": periods, "findings": F, "bands": dict(bands), "rows": len(emps),
            "notes": ["Bands are exclusive: 0-30 -> 30, 31-60 -> 60, 61-90 -> 90; expiring today (0 days) is "
                      "within 30; yesterday (-1) is expired.",
                      "Automatic date mode: '03/04/2027' is ambiguous and must not be guessed."]}


def documents(emps: list[dict]) -> dict:
    ref = D.fromisoformat(POLICY["expiry"]["reference_date"])
    types = ["Iqama", "Passport", "Work Permit", "Driving Licence"]
    staff = [e for e in emps if e["status"] == "Active"][:300]
    rows: list[list] = []
    F: list[dict] = []
    bands: dict[str, int] = defaultdict(int)

    def periods_for(t: str) -> list[int]:
        return POLICY["expiry"]["type_periods"].get(t, POLICY["expiry"]["periods"])

    def add(e: dict, t: str, exp_raw, number: str | None = None) -> None:
        num = number or f"{t[:2].upper()}{R.randrange(10**7, 10**8)}"
        rows.append([e["id"], e["name"], t, num, exp_raw])
        row = len(rows) + 1
        if exp_raw is None:
            F.append({"code": "DOC_MISSING_DATE", "key": e["id"], "doc_type": t, "row": row})
            bands["missing"] += 1
            return
        if isinstance(exp_raw, str):
            F.append({"code": "INVALID_DATE", "key": e["id"], "doc_type": t, "row": row})
            bands["invalid"] += 1
            return
        days = (exp_raw - ref).days
        if days < 0:
            F.append({"code": "DOC_EXPIRED", "key": e["id"], "doc_type": t, "days": -days, "row": row})
            bands["expired"] += 1
            return
        for p in periods_for(t):
            if days <= p:
                F.append({"code": "DOC_EXPIRING", "key": e["id"], "doc_type": t, "days": days, "period": p,
                          "row": row})
                bands[f"{t}:within_{p}"] += 1
                return
        bands["later"] += 1

    edges = iter([-200, -1, 0, 30, 31, 60, 61, 90, 91, 179, 180, 181])
    for n, e in enumerate(staff):
        k = 1 + (n % 3)
        for t in types[:k]:
            if n < 12:
                dd = next(edges)
                t2 = "Passport" if dd in (179, 180, 181) else t
                add(e, t2, ref + dt.timedelta(days=dd))
                break
            add(e, t, ref + dt.timedelta(days=R.randint(-60, 900)))
    # missing / invalid / duplicate
    add(staff[20], "Iqama", None)
    add(staff[21], "Passport", None)
    add(staff[22], "Work Permit", "2026-13-01")
    # duplicate document type for one employee
    e = staff[23]
    first_row = next(i + 2 for i, r in enumerate(rows) if r[0] == e["id"] and r[2] == "Iqama")
    add(e, "Iqama", ref + dt.timedelta(days=400), number=rows[first_row - 2][3])  # same document twice
    F.append({"code": "DOC_DUPLICATE", "key": e["id"], "doc_type": "Iqama", "first_row": first_row,
              "row": len(rows) + 1})
    # same type, different number: treated as a separate document (not a duplicate) by design
    e2 = staff[24]
    add(e2, "Iqama", ref + dt.timedelta(days=500))
    write_xlsx(DATA / "10_employee_documents.xlsx",
               ["Employee ID", "Employee Name", "Document Type", "Document Number", "Expiry Date"], rows,
               sheet="Documents")
    return {"task": "documents", "files": ["10_employee_documents.xlsx"], "reference_date": ref.isoformat(),
            "periods": POLICY["expiry"]["periods"], "type_periods": POLICY["expiry"]["type_periods"],
            "findings": F, "bands": dict(bands), "rows": len(rows),
            "notes": ["Passport uses its own window (180 days): 180 -> expiring, 181 -> not flagged.",
                      "Reports must state that no government system was contacted."]}


# =============================================================================== department report
def department(emps: list[dict]) -> dict:
    groups: dict[str, int] = defaultdict(int)
    for e in emps:
        groups["" if e.get("dept_blank") else e["dept"]] += 1
    by_branch: dict[str, int] = defaultdict(int)
    for e in emps:
        by_branch[e["branch"]] += 1
    by_mgr: dict[str, int] = defaultdict(int)
    for e in emps:
        by_mgr[e["manager"] or ""] += 1
    by_branch_dept: dict[str, int] = defaultdict(int)
    for e in emps:
        by_branch_dept[e["branch"] + " | " + ("" if e.get("dept_blank") else e["dept"])] += 1
    return {"task": "department", "files": ["01_employees_master.xlsx"],
            "group_by": "Department", "groups": dict(groups), "unassigned": groups.get("", 0),
            "by_branch": dict(by_branch), "by_manager_count": len(by_mgr), "total": len(emps),
            "by_manager": dict(sorted(by_mgr.items())), "by_branch_department": dict(sorted(by_branch_dept.items())),
            "sensitive_columns": ["Basic Salary", "Housing Allowance", "Transport Allowance"],
            "notes": ["5 employees have no department; they must appear as an unassigned group, not vanish.",
                      "Pay columns must be excluded unless sensitive columns are explicitly allowed."]}


# =============================================================================== messy register (inspect / clean / validate)
def messy(emps: list[dict]) -> dict:
    """200 employees exported by a fictional legacy system with planted data-quality issues."""
    ref = D.fromisoformat(POLICY["validation"]["reference_date"])
    hdr = ["Employee ID", "Full Name", "Department", "Job Title", "Status", "Hire Date", "Termination Date",
           "Date of Birth", "Contract Start", "Contract End", "Basic Salary", "Daily Hours"]
    base = [e for e in emps if e["status"] == "Active"][100:300]
    recs: list[dict] = []
    for e in base:
        recs.append({"Employee ID": e["id"], "Full Name": e["name"], "Department": e["dept"],
                     "Job Title": e["title"], "Status": "Active",
                     "Hire Date": e["hire"].strftime("%d/%m/%Y"), "Termination Date": None,
                     "Date of Birth": e["dob"].strftime("%d/%m/%Y"),
                     "Contract Start": e["cstart"].strftime("%d/%m/%Y"),
                     "Contract End": max(e["cend"], e["cstart"] + dt.timedelta(days=730)).strftime("%d/%m/%Y"),
                     "Basic Salary": f"{min(e['basic'], Decimal(45000)):.0f}", "Daily Hours": "8"})
    plants: dict[str, list] = defaultdict(list)

    def P(kind: str, idx: int, **upd) -> None:
        recs[idx].update(upd)
        plants[kind].append(idx)

    # cleaning issues
    for k, idx in enumerate(range(0, 10)):
        nm = recs[idx]["Full Name"]
        P("whitespace", idx, **{"Full Name": ["  " + nm, nm + "  ", nm.replace(" ", "   ", 1)][k % 3]})
    for idx in (10, 11, 12):
        P("arabic_digits_id", idx, **{"Employee ID": recs[idx]["Employee ID"].translate(
            str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))})
    P("dept_variant_mapped", 13, Department="HR Dept")
    P("dept_variant_mapped", 14, Department="HR Dept")
    P("dept_variant_case", 15, Department="human resources")
    P("mixed_case_name", 16, **{"Full Name": recs[16]["Full Name"].upper()})
    P("mixed_case_name", 17, **{"Full Name": recs[17]["Full Name"].lower()})
    P("thousands_sep", 18, **{"Basic Salary": "12,500"})
    P("invalid_number", 19, **{"Basic Salary": "12,5OO"})
    P("invalid_date", 20, **{"Hire Date": "2026-13-01"})
    P("arabic_digit_date", 21, **{"Hire Date": "١٥/٠٣/٢٠٢٠"})
    P("missing_id", 22, **{"Employee ID": None})
    P("missing_id", 23, **{"Employee ID": " "})
    # same ID, same name, different department -> conflicting record
    P("dup_id_conflict", 24, **{"Employee ID": recs[25]["Employee ID"], "Full Name": recs[25]["Full Name"]})
    # same ID, different names
    P("dup_id_diff_name", 26, **{"Employee ID": recs[27]["Employee ID"]})
    # same name, different IDs
    P("same_name_diff_id", 28, **{"Full Name": recs[29]["Full Name"]})
    # logical validation issues
    P("negative_salary", 30, **{"Basic Salary": "-4500"})
    P("negative_salary", 31, **{"Basic Salary": "-1"})
    P("contract_end_before_start", 32, **{"Contract Start": "01/06/2026", "Contract End": "31/05/2026"})
    P("contract_end_before_start", 33, **{"Contract Start": "15/09/2025", "Contract End": "14/09/2024"})
    P("termination_before_hire", 34, Status="Terminated", **{"Hire Date": "20/05/2021",
                                                              "Termination Date": "19/05/2021"})
    P("termination_before_hire", 35, Status="Terminated", **{"Hire Date": "13/01/2023",
                                                              "Termination Date": "01/01/2020"})
    P("terminated_without_date", 36, Status="Terminated")
    P("terminated_without_date", 37, Status="Resigned")
    P("active_past_termination", 38, **{"Termination Date": "30/06/2026"})
    P("active_past_termination", 39, **{"Termination Date": "15/01/2026"})
    P("status_unknown", 40, Status="Actve")
    P("hours_exceed", 41, **{"Daily Hours": "26"})
    P("negative_hours", 42, **{"Daily Hours": "-2"})
    P("age_unusual", 43, **{"Date of Birth": "14/03/2015"})
    P("age_unusual", 44, **{"Date of Birth": "02/02/1930"})
    P("hire_far_future", 45, **{"Hire Date": "15/12/2028", "Contract Start": "15/12/2028",
                                "Contract End": "14/12/2030"})
    P("missing_name", 46, **{"Full Name": None})
    P("missing_name", 47, **{"Full Name": ""})
    P("out_of_range", 48, **{"Basic Salary": "2500"})
    P("out_of_range", 49, **{"Basic Salary": "75000"})
    P("leap_day_valid", 50, **{"Hire Date": "29/02/2024", "Contract Start": "29/02/2024"})
    P("leap_day_invalid", 51, **{"Date of Birth": "29/02/1990"})  # 1990 is not a leap year
    # build rows with title lines, empty rows and exact duplicates
    rows: list[list] = [[r[h] for h in hdr] for r in recs]
    # exact duplicate copies of rows 60 and 61 appended at the end; empty rows inserted after 100 and 150
    dup_src = [60, 61]
    rows.insert(150, [None] * len(hdr))
    rows.insert(100, [None] * len(hdr))
    rows.insert(50, [None] * len(hdr))
    rows += [list(rows[i]) for i in (60 + 1, 61 + 1)]  # +1: the empty row inserted at 50 shifts them
    title = [["Horizon Operations Group - Employee Register (SYNTHETIC TEST DATA)"],
             ["Exported 2026-11-01 from a fictional legacy HR system"]]
    write_xlsx(DATA / "11_employee_register_messy.xlsx", hdr, rows, title_rows=title, sheet="Register",
               extra_sheets={"Notes": [["This workbook is synthetic test data."], ["No real people."]]})
    header_row = 3
    first_data = header_row + 1

    pos = {}
    k = 0
    for i, r in enumerate(rows[:-2]):
        if all(v is None for v in r):
            continue
        pos[k] = first_data + i
        k += 1
    empty_rows = [first_data + i for i, r in enumerate(rows) if all(v is None for v in r)]
    dup_rows = [first_data + len(rows) - 2, first_data + len(rows) - 1]
    planted_rows = {kind: [pos[i] for i in idxs] for kind, idxs in plants.items()}
    return {
        "task": "inspect/clean/validate",
        "files": ["11_employee_register_messy.xlsx"],
        "header_row": header_row,
        "title_rows": 2,
        "data_rows": len(rows),
        "records": len(recs) + 2,
        "columns": len(hdr),
        "empty_rows": empty_rows,
        "exact_duplicate_rows": {str(dup_rows[0]): pos[dup_src[0]], str(dup_rows[1]): pos[dup_src[1]]},
        "planted_rows": planted_rows,
        "reference_date": ref.isoformat(),
        "ranges": POLICY["validation"]["ranges"],
        "id_of_dup_conflict": recs[25]["Employee ID"],
        "id_of_dup_diff_name": recs[27]["Employee ID"],
        "notes": ["Dates use dd/mm/yyyy and the file proves the order (days above 12 exist).",
                  "29/02/1990 does not exist and must be reported as an invalid date; 29/02/2024 is valid.",
                  "Cleaning must never fill a missing ID and must not delete valid records."],
    }


# =============================================================================== merge
def merge(emps: list[dict]) -> dict:
    staff = [e for e in emps if e["status"] == "Active"][400:500]
    riy, jed, dam = staff[:40], staff[40:75], staff[75:100]
    # Riyadh: UTF-8 with BOM, comma
    with (DATA / "12_branch_riyadh.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Employee ID", "Full Name", "Department", "Job Title", "Basic Salary"])
        for e in riy:
            w.writerow([e["id"], e["name"], e["dept"], e["title"], f"{e['basic']:.2f}"])
    # Jeddah: Excel, Arabic headers, different column order; 2 identical + 2 conflicting duplicates of Riyadh
    jrows = []
    for e in jed:
        jrows.append([e["title"], e["ar_name"], e["id"], f"{e['basic']:.2f}", e["dept"]])
    same = riy[:2]
    for e in same:
        jrows.append([e["title"], e["name"], e["id"], f"{e['basic']:.2f}", e["dept"]])
    conf = riy[2:4]
    for e in conf:
        jrows.append([e["title"], e["name"], e["id"], f"{e['basic'] + 500:.2f}", e["dept"]])
    write_xlsx(DATA / "13_branch_jeddah.xlsx", ["المسمى الوظيفي", "الاسم", "الرقم الوظيفي", "الراتب الأساسي",
                                                "القسم"], jrows, sheet="جدة")
    # Dammam: Windows-1256 (Arabic ANSI), semicolon, no job title column
    with (DATA / "14_branch_dammam.csv").open("w", encoding="cp1256", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["Emp No", "Name", "Dept", "Salary"])
        for e in dam:
            w.writerow([e["id"], e["ar_name"], e["dept"], f"{e['basic']:.2f}"])
    total = len(riy) + len(jrows) + len(dam)
    return {"task": "merge",
            "files": ["12_branch_riyadh.csv", "13_branch_jeddah.xlsx", "14_branch_dammam.csv"],
            "rows": {"riyadh": len(riy), "jeddah": len(jrows), "dammam": len(dam)},
            "total_rows": total, "key": "Employee ID",
            "duplicates_identical": [e["id"] for e in same],
            "duplicates_conflicting": [e["id"] for e in conf],
            "conflict_column": "Basic Salary",
            "missing_column_in_dammam": "Job Title",
            "notes": ["Every input row must be present exactly once in the merged output (100 + 4 = %d)." % total,
                      "Arabic headers and 'Emp No'/'Dept'/'Salary' should align to the same columns, or the "
                      "user must be shown the alignment to correct it."]}


# =============================================================================== edge cases
def edge_files() -> list[dict]:
    E = DATA / "edge"
    E.mkdir(exist_ok=True)
    out = []

    def note(name: str, expect: str) -> None:
        out.append({"file": f"edge/{name}", "expect": expect})

    wb = openpyxl.Workbook()
    wb.save(E / "e01_empty_workbook.xlsx")
    note("e01_empty_workbook.xlsx", "Clear message: no data; no crash.")
    write_xlsx(E / "e02_headers_only.xlsx", ["Employee ID", "Full Name", "Salary"], [])
    note("e02_headers_only.xlsx", "Imports with 0 rows; Inspector says the file has a header but no data rows.")
    write_xlsx(E / "e03_very_wide_400_columns.xlsx", [f"Col {i}" for i in range(400)],
               [[f"{r}-{i}" for i in range(400)] for r in range(50)])
    note("e03_very_wide_400_columns.xlsx", "400 columns x 50 rows import and inspect correctly.")
    write_xlsx(E / "e04_duplicate_headers.xlsx", ["Employee ID", "Name", "Name", "Salary", "Salary"],
               [["000001", "A", "B", "100", "200"], ["000002", "C", "D", "300", "400"]])
    note("e04_duplicate_headers.xlsx", "Repeated headers renamed and reported (IMPORT_DUPLICATE_HEADER).")
    long = "x" * 32000
    write_xlsx(E / "e05_long_text_unicode.xlsx", ["Employee ID", "Notes", "Arabic"],
               [["000001", long, "ملاحظة طويلة " * 200], ["000002", "emoji \U0001F600 and ‏ RLM", "نص"]])
    note("e05_long_text_unicode.xlsx", "32,000-character cell and Arabic/emoji text survive import and export.")
    (E / "e06_broken_quotes.csv").write_text('Employee ID,Name,Salary\n000001,"Unclosed quote,5000\n'
                                             '000002,Normal,6000\n', "utf-8")
    note("e06_broken_quotes.csv", "Either imports with a clear notice or fails with a useful message.")
    (E / "e07_not_really_excel.xlsx").write_text("this is plain text, not a workbook", "utf-8")
    note("e07_not_really_excel.xlsx", "Rejected with a message that the file is not a valid Excel file.")
    (E / "e08_random_bytes.xls").write_bytes(bytes(R.randrange(256) for _ in range(4096)))
    note("e08_random_bytes.xls", "Rejected gracefully (corrupted / unsupported).")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Employee ID", "Basic", "Housing", "Total"])
    ws.append(["000001", 5000, 1250, "=B2+C2"])
    ws.append(["000002", 6000, 1500, "=B3+C3"])
    wb.save(E / "e09_formulas_no_cached_values.xlsx")
    note("e09_formulas_no_cached_values.xlsx",
         "Formulas written by a non-Excel tool have no saved value: HRFlow reads stored values only, so the "
         "Total cells are empty and must be reported as missing, never recalculated or invented.")
    write_xlsx(E / "e10_leading_zero_ids.xlsx", ["Employee ID", "Name"],
               [["000123", "A"], ["0000004567", "B"], ["123", "C"], ["00123", "D"]])
    note("e10_leading_zero_ids.xlsx", "IDs keep leading zeros; '123' and '000123' are different IDs.")
    write_xlsx(E / "e11_ambiguous_dates.xlsx", ["Employee ID", "Hire Date"],
               [["000001", "01/02/2026"], ["000002", "03/04/2025"], ["000003", "05/06/2024"]])
    note("e11_ambiguous_dates.xlsx", "Every date is ambiguous (no day above 12): all reported, none guessed.")
    write_xlsx(E / "e12_leap_years.xlsx", ["Employee ID", "Date"],
               [["000001", "2024-02-29"], ["000002", "2026-02-29"], ["000003", "2000-02-29"],
                ["000004", "1900-02-29"], ["000005", "2026-12-31"]])
    note("e12_leap_years.xlsx", "2024-02-29 and 2000-02-29 valid; 2026-02-29 and 1900-02-29 invalid.")
    (E / "e13_utf16.csv").write_text("Employee ID,Name\n000001,سارة\n000002,Omar\n", "utf-16")
    note("e13_utf16.csv", "UTF-16 CSV detected and decoded.")
    (E / "e14_cp1256.csv").write_bytes("Employee ID;الاسم\n000001;سارة\n".encode("cp1256"))
    note("e14_cp1256.csv", "Windows-1256 Arabic CSV decoded correctly.")
    (E / "e15_formula_injection.csv").write_text(
        'Employee ID,Name,Note\n000001,"=HYPERLINK(""http://example.invalid"",""click"")",@SUM(A1)\n'
        '000002,+cmd,-2+3\n', "utf-8")
    note("e15_formula_injection.csv", "Formula-like text is neutralised in Excel and CSV exports.")
    return out


# =============================================================================== main
def _same_file(a: Path, b: Path) -> bool:
    """Equal content (xlsx: every part except the document properties, which carry timestamps)."""
    if a.suffix.lower() != ".xlsx":
        return a.read_bytes() == b.read_bytes()
    import zipfile

    try:
        with zipfile.ZipFile(a) as za, zipfile.ZipFile(b) as zb:
            na = sorted(n for n in za.namelist() if n != "docProps/core.xml")
            nb = sorted(n for n in zb.namelist() if n != "docProps/core.xml")
            return na == nb and all(za.read(n) == zb.read(n) for n in na)
    except zipfile.BadZipFile:  # deliberately broken edge-case files
        return a.read_bytes() == b.read_bytes()


def main() -> None:
    """Generate everything into a temporary folder, then replace only the data files whose content
    changed (re-running the generator is deterministic and does not rewrite unchanged workbooks)."""
    import shutil
    import tempfile

    global DATA
    final = DATA
    tmp = Path(tempfile.mkdtemp(prefix="horizon-gen-"))
    DATA = tmp
    try:
        _generate()
        for src in sorted(tmp.rglob("*")):
            if src.is_dir():
                continue
            dst = final / src.relative_to(tmp)
            if dst.exists() and _same_file(src, dst):
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            print("updated", dst.relative_to(HERE))
    finally:
        DATA = final
        shutil.rmtree(tmp, ignore_errors=True)


def _generate() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    EXP.mkdir(parents=True, exist_ok=True)
    emps = build_employees()
    con = contracts(emps)  # mutates contract end dates before the master is written
    master_file(emps)
    att = attendance(emps)
    dump("attendance", att["expected"])
    dump("leave", leave_expected(att["leave_rows"], att, emps))
    dump("payroll", payroll(emps))
    mon, cmp_ = snapshots(emps)
    dump("monthly", mon)
    dump("compare", cmp_)
    dump("contracts", con)
    dump("documents", documents(emps))
    dump("department", department(emps))
    dump("register", messy(emps))
    dump("merge", merge(emps))
    dump("edge", {"files": edge_files()})
    # release-gate datasets (own random generators: earlier files stay byte-for-byte the same)
    dump("attendance_daily", attendance_daily(emps))
    dump("contracts_hijri", hijri_contracts(emps))
    (HERE / "policy.json").write_text(json.dumps(POLICY, ensure_ascii=False, indent=1), "utf-8")
    print("generated", sorted(p.name for p in DATA.iterdir()))


# =============================================================================== daily attendance layout
def attendance_daily(emps: list[dict]) -> dict:
    """One row per employee per day (check-in / check-out), same company policy as the punch log."""
    rng = random.Random(SEED + 15)
    pol = POLICY["attendance"]
    start, end = D.fromisoformat(pol["period_start"]), D.fromisoformat(pol["period_end"])
    holidays = {D.fromisoformat(h) for h in pol["holidays"]}
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    work = [d for d in days if d.weekday() in pol["working_days"] and d not in holidays]
    staff = [e for e in emps if e["status"] == "Active" and not e["term"] and e["hire"] < start][:40]
    s_in, s_out = mins(pol["default_shift"][0]), mins(pol["default_shift"][1])
    grid: dict[tuple[int, D], list] = {}
    for k, e in enumerate(staff):
        for d in work:
            grid[(k, d)] = [hm(s_in + rng.randint(-15, 10)), hm(s_out + rng.randint(-10, 25))]
    F: list[dict] = []
    W = work

    def key(k: int) -> str:
        return staff[k]["id"]

    def plant(k: int, d: D, cin, cout) -> None:
        grid[(k, d)] = [cin, cout]

    cases = {}
    plant(0, W[2], hm(s_in + 11), hm(s_out))
    F.append({"code": "LATE_ARRIVAL", "key": key(0), "date": W[2].isoformat(), "minutes": 11})
    plant(0, W[3], hm(s_in + 10), hm(s_out))  # boundary: not flagged
    cases["late_10_not_flagged"] = [key(0), W[3].isoformat()]
    plant(1, W[4], hm(s_in + 45), hm(s_out))
    F.append({"code": "LATE_ARRIVAL", "key": key(1), "date": W[4].isoformat(), "minutes": 45})
    plant(2, W[5], hm(s_in), hm(s_out - 11))
    F.append({"code": "EARLY_DEPARTURE", "key": key(2), "date": W[5].isoformat(), "minutes": 11})
    plant(2, W[6], hm(s_in), hm(s_out - 10))  # boundary: not flagged
    plant(3, W[7], hm(s_in), hm(s_out - 120))
    F.append({"code": "EARLY_DEPARTURE", "key": key(3), "date": W[7].isoformat(), "minutes": 120})
    plant(4, W[8], hm(s_in), hm(s_out + 30))
    F.append({"code": "OVERTIME_CANDIDATE", "key": key(4), "date": W[8].isoformat(), "minutes": 30})
    plant(4, W[9], hm(s_in), hm(s_out + 29))  # boundary: not flagged
    plant(5, W[10], hm(s_in), hm(s_out + 95))
    F.append({"code": "OVERTIME_CANDIDATE", "key": key(5), "date": W[10].isoformat(), "minutes": 95})
    plant(6, W[11], hm(s_in), None)
    F.append({"code": "MISSING_CHECK_OUT", "key": key(6), "date": W[11].isoformat()})
    plant(7, W[12], None, hm(s_out))
    F.append({"code": "MISSING_CHECK_IN", "key": key(7), "date": W[12].isoformat()})
    plant(8, W[13], None, None)  # row present, both times empty
    F.append({"code": "NO_PUNCHES_IN_ROW", "key": key(8), "date": W[13].isoformat()})
    F.append({"code": "NO_PUNCHES", "key": key(8), "date": W[13].isoformat()})
    del grid[(9, W[14])]  # no row at all on a working day
    F.append({"code": "NO_PUNCHES", "key": key(9), "date": W[14].isoformat()})
    fri = next(d for d in days if d.weekday() == 4)
    grid[(10, fri)] = [hm(s_in), hm(s_out)]
    F.append({"code": "WORK_ON_OFF_DAY", "key": key(10), "date": fri.isoformat()})
    hol = sorted(holidays)[0]
    grid[(11, hol)] = [hm(s_in), hm(s_out)]
    F.append({"code": "WORK_ON_OFF_DAY", "key": key(11), "date": hol.isoformat()})
    plant(13, W[16], "25:10", hm(s_out))
    F.append({"code": "INVALID_PUNCH_TIME", "key": key(13), "date": None, "_row_of": [13, W[16]]})
    F.append({"code": "MISSING_CHECK_IN", "key": key(13), "date": W[16].isoformat()})
    plant(15, W[18], hm(360), hm(23 * 60))  # 17 h: long shift and 6 h overtime candidate
    F.append({"code": "LONG_SHIFT", "key": key(15), "date": W[18].isoformat()})
    F.append({"code": "OVERTIME_CANDIDATE", "key": key(15), "date": W[18].isoformat(), "minutes": 360})
    plant(16, W[19], "٠٨:٢٥", hm(s_out))  # Arabic-Indic digits
    F.append({"code": "LATE_ARRIVAL", "key": key(16), "date": W[19].isoformat(), "minutes": 25})

    # baseline rows can be late/early/overtime by chance only within the policy margins
    hdr = ["Employee ID", "Employee Name", "Date", "Check In", "Check Out"]
    rows: list[list] = []
    row_of: dict[tuple[int, D], int] = {}
    for (k, d), (cin, cout) in sorted(grid.items(), key=lambda x: (x[0][1], x[0][0])):
        row_of[(k, d)] = len(rows) + 2
        rows.append([key(k), staff[k]["name"], d, cin, cout])
    # duplicate record for the same day (identical times)
    dup_k, dup_d = 12, W[15]
    first = row_of[(dup_k, dup_d)]
    rows.append(list(rows[first - 2]))
    F.append({"code": "DUPLICATE_DAY_RECORD", "key": key(dup_k), "row": len(rows) + 1, "first_row": first})
    # documented rule: same direction within 2 minutes is a duplicate punch (check-in and check-out)
    F.append({"code": "DUPLICATE_PUNCH", "key": key(dup_k), "date": dup_d.isoformat()})
    F.append({"code": "DUPLICATE_PUNCH", "key": key(dup_k), "date": dup_d.isoformat()})
    # invalid date: employee 14 has no valid record on W[17]
    bad_row = row_of[(14, W[17])]
    rows[bad_row - 2][2] = "2026-10-32"
    F.append({"code": "INVALID_PUNCH_DATE", "key": key(14), "row": bad_row})
    F.append({"code": "NO_PUNCHES", "key": key(14), "date": W[17].isoformat()})
    # missing employee ID
    rows.append([None, "Unknown", W[1], hm(s_in), hm(s_out)])
    F.append({"code": "MISSING_ID", "key": None, "row": len(rows) + 1})
    for f in F:
        if "_row_of" in f:
            k, d = f.pop("_row_of")
            f["row"] = row_of[(k, d)]
    write_xlsx(DATA / "15_attendance_daily_2026-10.xlsx", hdr, rows, sheet="Daily")
    return {"task": "attendance_daily", "policy": pol, "files": ["15_attendance_daily_2026-10.xlsx"],
            "findings": F, "employees": len(staff), "rows": len(rows), "working_days": len(work),
            "cases": cases,
            "notes": ["Daily layout: one row per employee per day with check-in and check-out.",
                      "Same company policy as the punch log: grace 10 min (10 not flagged, 11 flagged), "
                      "overtime candidate from 30 min after shift end (29 not flagged).",
                      "A working day without a row, or a row without times, is a day without punches "
                      "(review), never absence.",
                      "An unusable time (25:10) or date (2026-10-32) is an error and is not used."]}


# =============================================================================== Hijri contract dates
def _umalqura(dates: list[D]) -> tuple[list[tuple[int, int, int]], dict[tuple[int, int], int]]:
    """Gregorian -> Umm al-Qura via the Windows .NET calendar (independent of HRFlow's library)."""
    import subprocess

    ps = ("$c = New-Object System.Globalization.UmAlQuraCalendar; "
          "$input | ForEach-Object { $d = [datetime]::ParseExact($_, 'yyyy-MM-dd', $null); "
          "'{0}/{1}/{2}/{3}' -f $c.GetYear($d), $c.GetMonth($d), $c.GetDayOfMonth($d), "
          "$c.GetDaysInMonth($c.GetYear($d), $c.GetMonth($d)) }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], input="\n".join(d.isoformat() for d in dates),
                         capture_output=True, text=True, check=True).stdout.split()
    hij, lengths = [], {}
    for line in out:
        y, m, d, n = (int(x) for x in line.split("/"))
        hij.append((y, m, d))
        lengths[(y, m)] = n
    return hij, lengths


def hijri_contracts(emps: list[dict]) -> dict:
    """Contract end dates written in the Hijri (Umm al-Qura) calendar, YYYY/MM/DD and DD/MM/YYYY."""
    ref = D.fromisoformat(POLICY["expiry"]["reference_date"])
    periods = POLICY["expiry"]["periods"]
    offsets = [-400, -30, -1, 0, 1, 29, 30, 31, 59, 60, 61, 89, 90, 91, 365, 900]
    greg = [ref + dt.timedelta(days=o) for o in offsets]
    hij, lengths = _umalqura(greg)
    staff = emps[200:240]
    rows_ymd: list[list] = []
    rows_dmy: list[list] = []
    F: list[dict] = []

    def expect(e: dict, days: int | None, code: str | None = None) -> None:
        if code:
            F.append({"code": code, "key": e["id"]})
        elif days < 0:
            F.append({"code": "CONTRACT_EXPIRED", "key": e["id"], "days": -days})
        else:
            for p in periods:
                if days <= p:
                    F.append({"code": "CONTRACT_EXPIRING", "key": e["id"], "days": days, "period": p})
                    break

    it = iter(staff)
    cases: list[dict] = []
    for o, (y, m, d) in zip(offsets, hij, strict=True):
        e = next(it)
        rows_ymd.append([e["id"], e["name"], f"{y}/{m:02d}/{d:02d}"])
        rows_dmy.append([e["id"], e["name"], f"{d:02d}/{m:02d}/{y}"])
        expect(e, o)
        cases.append({"key": e["id"], "hijri": f"{y}/{m:02d}/{d:02d}", "gregorian": (ref + dt.timedelta(days=o)).isoformat(),
                      "days": o})
    # Arabic-Indic digits and the "هـ" suffix, both valid
    ar = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
    y, m, d = hij[offsets.index(30)]
    e = next(it)
    rows_ymd.append([e["id"], e["name"], f"{y}/{m:02d}/{d:02d}".translate(ar)])
    rows_dmy.append([e["id"], e["name"], f"{d:02d}/{m:02d}/{y}".translate(ar)])
    expect(e, 30)
    e = next(it)
    y, m, d = hij[offsets.index(60)]
    rows_ymd.append([e["id"], e["name"], f"{y}/{m:02d}/{d:02d} هـ"])
    rows_dmy.append([e["id"], e["name"], f"{d:02d}/{m:02d}/{y} هـ"])
    expect(e, 60)
    # invalid: month 13, day 30 of a 29-day month, out-of-range year, Gregorian year, empty
    short = next((ym for ym, n in sorted(lengths.items()) if n == 29), None)
    assert short is not None, "no 29-day month among the generated dates"
    for raw_ymd, raw_dmy, code in (
        ("1448/13/01", "01/13/1448", "INVALID_DATE"),
        (f"{short[0]}/{short[1]:02d}/30", f"30/{short[1]:02d}/{short[0]}", "INVALID_DATE"),
        ("1200/01/01", "01/01/1200", "INVALID_DATE"),
        ("2027/01/15", "15/01/2027", "INVALID_DATE"),
        (None, None, "CONTRACT_MISSING_DATE"),
    ):
        e = next(it)
        rows_ymd.append([e["id"], e["name"], raw_ymd])
        rows_dmy.append([e["id"], e["name"], raw_dmy])
        expect(e, None, code)
    hdr = ["Employee ID", "Full Name", "Contract End (Hijri)"]
    write_xlsx(DATA / "16_contracts_hijri.xlsx", hdr, rows_ymd, sheet="YMD", extra_sheets={"DMY": [hdr, *rows_dmy]})
    return {"task": "contracts_hijri", "files": ["16_contracts_hijri.xlsx"], "reference_date": ref.isoformat(),
            "periods": periods, "findings": F, "rows": len(rows_ymd), "cases": cases,
            "month_lengths": {f"{k[0]}/{k[1]}": v for k, v in sorted(lengths.items())},
            "notes": ["Hijri dates were produced from chosen Gregorian dates with the Windows .NET "
                      "UmAlQuraCalendar, so the expected day counts do not depend on HRFlow's converter.",
                      "Sheets YMD (hijri_ymd) and DMY (hijri_dmy) contain the same dates in two orders.",
                      "Invalid: month 13, day 30 of a 29-day month, year 1200 (outside Umm al-Qura), a "
                      "Gregorian year in a Hijri column."]}


if __name__ == "__main__":
    main()
