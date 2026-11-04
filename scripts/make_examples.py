"""Create the synthetic example files shipped in examples/ (no real data)."""

from __future__ import annotations

import csv
import datetime as dt
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hrflow.demo import synthetic as S

OUT = Path(__file__).resolve().parents[1] / "examples"
REF = dt.date(2026, 10, 31)


def messy_master(emp: S.Table) -> S.Table:
    """Employee master with the problems HR files typically contain."""
    rows = [list(r) for r in emp.rows]
    rows[3][1] = "  " + rows[3][1] + "   "  # extra spaces
    rows[5][2] = "human resources "  # department variant
    rows[6][2] = "HR Dept"  # department needing a mapping
    rows[8][6] = "25/03/2021"  # text date (unambiguous d/m/y)
    rows[9][6] = "31/02/2022"  # impossible date
    rows[10][0] = None  # missing employee ID
    rows[11][10] = "٤٥٠٠"  # Arabic-Indic digits
    rows[12][10] = "5,250.75"  # thousands separator
    rows[13][10] = "N/A"  # invalid number
    rows[14][9] = rows[14][8] - dt.timedelta(days=10)  # contract end before start
    rows[15][5] = "Terminated"  # terminated without date
    rows[15][7] = None
    rows[16][13] = Decimal(-100)  # negative gross
    dup = list(rows[20])
    rows.append(dup)  # exact duplicate row
    conflict = list(rows[21])
    conflict[1] = "Different Person"
    rows.append(conflict)  # same ID, different name
    rows.insert(30, [None] * len(emp.headers))  # empty row
    return S.Table(emp.headers, rows)


def write_cp1256_csv(path: Path, t: S.Table) -> None:
    with path.open("w", encoding="cp1256", newline="", errors="replace") as fh:
        w = csv.writer(fh)
        w.writerow(t.headers)
        for r in t.rows:
            w.writerow(
                ["" if v is None else (v.isoformat() if isinstance(v, dt.date) else str(v)) for v in r]
            )


def main() -> None:
    OUT.mkdir(exist_ok=True)
    emp = S.employees(200, seed=7, ref=REF)
    S.write_xlsx(
        OUT / "employees_master.xlsx",
        {"Employees": messy_master(emp)},
        title_row="Employee master data - SYNTHETIC EXAMPLE",
    )

    start = dt.date(2026, 10, 1)
    S.write_xlsx(OUT / "attendance_october.xlsx", {"Punches": S.attendance_log(emp, start, 31)})
    daily_rows = []
    for r in emp.rows[:40]:
        for d in range(10):
            day = start + dt.timedelta(days=d)
            if day.weekday() in (4, 5):
                continue
            daily_rows.append(
                [r[0], r[1], day.isoformat(), "08:05" if d % 3 else "08:25", "17:10" if d % 4 else "16:30"]
            )
    daily_rows.append([emp.rows[0][0], emp.rows[0][1], "2026-10-12", "22:00", "06:05"])  # overnight shift
    daily_rows.append([emp.rows[1][0], emp.rows[1][1], "2026-10-12", "", "17:00"])  # missing check-in
    with (OUT / "attendance_daily.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Employee ID", "Employee Name", "Date", "Check In", "Check Out"])
        w.writerows(daily_rows)
    S.write_xlsx(
        OUT / "shift_schedule.xlsx",
        {
            "Shifts": S.Table(
                ["Employee ID", "Shift Start", "Shift End"],
                [[emp.rows[0][0], "22:00", "06:00"], [emp.rows[2][0], "07:00", "15:00"]],
            )
        },
    )

    S.write_xlsx(OUT / "leave_records.xlsx", {"Leave": S.leave_records(emp, start)})
    prev, cur = S.payroll(emp)
    S.write_xlsx(OUT / "payroll_september.xlsx", {"Payroll": prev})
    S.write_csv(OUT / "payroll_october.csv", cur)
    ot_rows = [[r[0], r[5]] for r in cur.rows if r[5] > 0][:-3]  # last three paid overtime is not approved
    S.write_xlsx(
        OUT / "approved_overtime.xlsx", {"Overtime": S.Table(["Employee ID", "Overtime Hours"], ot_rows)}
    )
    S.write_xlsx(OUT / "employee_documents.xlsx", {"Documents": S.documents(emp, REF)})

    # Two branch files with different headers, for the merger.
    riy = S.Table(
        ["Emp No", "Employee Name", "Dept", "Basic Salary"],
        [[r[0], r[1], r[2], r[10]] for r in emp.rows if r[4] == "Riyadh"],
    )
    jed = S.Table(
        ["رقم الموظف", "اسم الموظف", "الإدارة", "الراتب الأساسي"],
        [[r[0], r[1], r[2], r[10]] for r in emp.rows if r[4] == "Jeddah"] + [list(riy.rows[0])],
    )
    S.write_xlsx(OUT / "branch_riyadh.xlsx", {"Riyadh": riy})
    S.write_xlsx(OUT / "branch_jeddah.xlsx", {"Jeddah": jed})
    arabic = S.employees(30, seed=3, arabic_ratio=1.0, ref=REF)
    write_cp1256_csv(
        OUT / "staff_arabic_windows1256.csv",
        S.Table(["رقم الموظف", "اسم الموظف", "الإدارة"], [[r[0], r[1], r[2]] for r in arabic.rows]),
    )
    (OUT / "README.md").write_text(
        "# Example files (synthetic)\n\nAll names, IDs, dates and amounts in this folder are randomly generated."
        " They do not describe real people.\n\n"
        "| File | Use with |\n|---|---|\n"
        "| employees_master.xlsx | File Inspector, Logical validation, Data Cleaner, Contracts, Department reports |\n"
        "| attendance_october.xlsx | Attendance (punch log layout), Leave reconciliation |\n"
        "| attendance_daily.csv | Attendance (daily layout, includes an overnight shift) |\n"
        "| shift_schedule.xlsx | Attendance (optional per-employee shifts) |\n"
        "| leave_records.xlsx | Leave reconciliation, Attendance |\n"
        "| payroll_september.xlsx + payroll_october.csv | Payroll pre-check, File comparison, Month-to-month |\n"
        "| approved_overtime.xlsx | Payroll pre-check (approved overtime) |\n"
        "| employee_documents.xlsx | Document expiration |\n"
        "| branch_riyadh.xlsx + branch_jeddah.xlsx | File merger (different and Arabic headers) |\n"
        "| staff_arabic_windows1256.csv | Encoding confirmation (legacy Arabic CSV) |\n",
        encoding="utf-8",
    )
    print("examples written to", OUT)


if __name__ == "__main__":
    main()
