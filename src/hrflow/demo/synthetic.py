"""Deterministic synthetic HR data for examples, tests and benchmarks.

All names, IDs and amounts are invented. No real person or organisation is represented.
"""

from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import xlsxwriter

FIRST_EN = [
    "Ahmed",
    "Sara",
    "Omar",
    "Lina",
    "Khalid",
    "Noura",
    "Yousef",
    "Huda",
    "Faisal",
    "Mona",
    "Tariq",
    "Reem",
    "Hassan",
    "Dana",
    "Majed",
    "Aisha",
    "Salem",
    "Layla",
    "Nasser",
    "Rana",
]
LAST_EN = [
    "Alharbi",
    "Alqahtani",
    "Alotaibi",
    "Alshehri",
    "Alzahrani",
    "Aldosari",
    "Almutairi",
    "Alghamdi",
    "Alsubaie",
    "Alanazi",
    "Hamdan",
    "Saleh",
    "Nasser",
    "Karim",
    "Haddad",
]
FIRST_AR = ["أحمد", "سارة", "عمر", "لينا", "خالد", "نورة", "يوسف", "هدى", "فيصل", "منى", "طارق", "ريم"]
LAST_AR = ["الحربي", "القحطاني", "العتيبي", "الشهري", "الزهراني", "الدوسري", "المطيري", "الغامدي"]
DEPARTMENTS = ["Human Resources", "Finance", "Operations", "Sales", "IT", "Procurement", "Customer Service"]
TITLES = ["Specialist", "Senior Specialist", "Officer", "Coordinator", "Analyst", "Supervisor", "Manager"]
BRANCHES = ["Riyadh", "Jeddah", "Dammam"]


@dataclass
class Table:
    headers: list[str]
    rows: list[list[Any]]


def employee_id(i: int) -> str:
    return f"{i:06d}"  # leading zeros on purpose


def employees(n: int, seed: int = 7, arabic_ratio: float = 0.3, ref: dt.date | None = None) -> Table:
    rnd = random.Random(seed)
    ref = ref or dt.date(2026, 10, 31)
    headers = [
        "Employee ID",
        "Employee Name",
        "Department",
        "Job Title",
        "Branch",
        "Status",
        "Hire Date",
        "Termination Date",
        "Contract Start",
        "Contract End",
        "Basic Salary",
        "Housing Allowance",
        "Transport Allowance",
        "Gross Salary",
        "Date of Birth",
    ]
    rows: list[list[Any]] = []
    for i in range(1, n + 1):
        if rnd.random() < arabic_ratio:
            name = f"{rnd.choice(FIRST_AR)} {rnd.choice(LAST_AR)}"
        else:
            name = f"{rnd.choice(FIRST_EN)} {rnd.choice(LAST_EN)}"
        hire = ref - dt.timedelta(days=rnd.randint(30, 3650))
        status = "Terminated" if rnd.random() < 0.05 else "Active"
        term = (ref - dt.timedelta(days=rnd.randint(1, 25))) if status == "Terminated" else None
        cstart = hire
        cend = ref + dt.timedelta(days=rnd.randint(-40, 700))
        basic = Decimal(rnd.randrange(400000, 2500000, 50)) / 100
        housing = (basic * Decimal("0.25")).quantize(Decimal("0.01"))
        transport = Decimal("500.00")
        gross = basic + housing + transport
        dob = dt.date(rnd.randint(1965, 2003), rnd.randint(1, 12), rnd.randint(1, 28))
        rows.append(
            [
                employee_id(i),
                name,
                rnd.choice(DEPARTMENTS),
                rnd.choice(TITLES),
                rnd.choice(BRANCHES),
                status,
                hire,
                term,
                cstart,
                cend,
                basic,
                housing,
                transport,
                gross,
                dob,
            ]
        )
    return Table(headers, rows)


def attendance_log(
    emp: Table,
    start: dt.date,
    days: int,
    seed: int = 11,
    shift: tuple[int, int] = (8 * 60, 17 * 60),
    working_days: set[int] | None = None,
) -> Table:
    """Punch log (Employee ID, Date, Time, Direction) with realistic irregularities."""
    rnd = random.Random(seed)
    working_days = working_days if working_days is not None else {6, 0, 1, 2, 3}
    rows: list[list[Any]] = []
    active = [r for r in emp.rows if r[5] == "Active"]
    for d in range(days):
        day = start + dt.timedelta(days=d)
        if day.weekday() not in working_days:
            continue
        for r in active:
            x = rnd.random()
            if x < 0.03:
                continue  # no punches
            tin = shift[0] + int(rnd.gauss(0, 8))
            tout = shift[1] + int(rnd.gauss(5, 15))
            if x > 0.97:
                rows.append([r[0], day, _hhmm(tin), "IN"])  # missing check-out
                continue
            rows.append([r[0], day, _hhmm(tin), "IN"])
            if x < 0.05:
                rows.append([r[0], day, _hhmm(tin + 1), "IN"])  # duplicate punch
            rows.append([r[0], day, _hhmm(tout), "OUT"])
    return Table(["Employee ID", "Date", "Time", "Direction"], rows)


def _hhmm(m: int) -> str:
    m = max(0, min(m, 1439))
    return f"{m // 60:02d}:{m % 60:02d}"


def leave_records(emp: Table, start: dt.date, seed: int = 13) -> Table:
    rnd = random.Random(seed)
    rows: list[list[Any]] = []
    for r in emp.rows:
        if rnd.random() < 0.15:
            s = start + dt.timedelta(days=rnd.randint(0, 20))
            e = s + dt.timedelta(days=rnd.randint(0, 4))
            status = rnd.choice(["Approved", "Approved", "Approved", "Pending", "Rejected"])
            rows.append([r[0], rnd.choice(["Annual", "Sick", "Emergency"]), s, e, status])
    return Table(["Employee ID", "Leave Type", "Start Date", "End Date", "Status"], rows)


def payroll(emp: Table, seed: int = 17, change_ratio: float = 0.05) -> tuple[Table, Table]:
    """(previous, current) payroll with some salary changes and one total mismatch."""
    rnd = random.Random(seed)
    headers = [
        "Employee ID",
        "Employee Name",
        "Basic Salary",
        "Housing Allowance",
        "Transport Allowance",
        "Overtime Hours",
        "Overtime Amount",
        "Gross Salary",
        "Status",
    ]
    prev: list[list[Any]] = []
    cur: list[list[Any]] = []
    for r in emp.rows:
        basic, housing, transport = r[10], r[11], r[12]
        prev.append(
            [
                r[0],
                r[1],
                basic,
                housing,
                transport,
                Decimal(0),
                Decimal("0.00"),
                basic + housing + transport,
                r[5],
            ]
        )
        nb = basic
        if rnd.random() < change_ratio:
            nb = (basic * Decimal(rnd.choice(["1.05", "1.20", "0.80", "1.50"]))).quantize(Decimal("0.01"))
        nh = (nb * Decimal("0.25")).quantize(Decimal("0.01"))
        ot_h = Decimal(rnd.choice([0, 0, 0, 2, 4, 8]))
        ot_a = (nb / Decimal(240) * Decimal("1.5") * ot_h).quantize(Decimal("0.01"))
        cur.append([r[0], r[1], nb, nh, transport, ot_h, ot_a, nb + nh + transport + ot_a, r[5]])
    return Table(headers, prev), Table(headers, cur)


def documents(emp: Table, ref: dt.date, seed: int = 19) -> Table:
    rnd = random.Random(seed)
    rows: list[list[Any]] = []
    for r in emp.rows:
        for dtype in ("Iqama", "Passport", "Work Permit"):
            if rnd.random() < 0.1:
                continue
            exp = ref + dt.timedelta(days=rnd.randint(-60, 900))
            rows.append([r[0], r[1], r[2], dtype, f"{rnd.randint(10**9, 10**10 - 1)}", exp])
    return Table(
        ["Employee ID", "Employee Name", "Department", "Document Type", "Document Number", "Expiry Date"],
        rows,
    )


def write_xlsx(path: Path, sheets: dict[str, Table], title_row: str | None = None) -> Path:
    wb = xlsxwriter.Workbook(str(path), {"strings_to_numbers": False, "strings_to_formulas": False})
    datef = wb.add_format({"num_format": "yyyy-mm-dd"})
    head = wb.add_format({"bold": True})
    for name, t in sheets.items():
        ws = wb.add_worksheet(name)
        r0 = 0
        if title_row:
            ws.write_string(0, 0, title_row, head)
            r0 = 2
        for j, h in enumerate(t.headers):
            ws.write_string(r0, j, h, head)
            ws.set_column(j, j, max(12, len(h) + 2))
        for i, row in enumerate(t.rows, start=r0 + 1):
            for j, v in enumerate(row):
                if v is None:
                    continue
                if isinstance(v, dt.date):
                    ws.write_datetime(i, j, dt.datetime.combine(v, dt.time()), datef)
                elif isinstance(v, Decimal | int | float) and not isinstance(v, bool):
                    ws.write_number(i, j, float(v))
                else:
                    ws.write_string(i, j, str(v))
    wb.close()
    return path


def write_csv(path: Path, t: Table, encoding: str = "utf-8-sig") -> Path:
    import csv

    with path.open("w", encoding=encoding, newline="") as fh:
        w = csv.writer(fh)
        w.writerow(t.headers)
        for row in t.rows:
            w.writerow(
                ["" if v is None else (v.isoformat() if isinstance(v, dt.date) else str(v)) for v in row]
            )
    return path
