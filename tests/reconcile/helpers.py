"""A small fictional company in three files, used by the reconciliation tests (all records invented)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hrflow.core.models import Dataset
from hrflow.importers.loader import ImportRequest
from hrflow.operations.model import Operation
from hrflow.operations.service import import_file
from hrflow.operations.store import OperationStore
from hrflow.reconcile.service import ReconcileService
from tests.conftest import write_xlsx

MASTER_HEAD = [
    "Employee ID",
    "National ID",
    "Employee Name",
    "Department",
    "Job Title",
    "Status",
    "Hire Date",
    "Basic Salary",
    "Housing Allowance",
]
MASTER = [
    ["000101", "1000000101", "Lina Haddad", "Finance", "Accountant", "Active", "2021-03-01", "8500", "2125"],
    ["000102", "1000000102", "Omar Saleh", "Sales", "Sales Lead", "Active", "2019-06-15", "12000", "3000"],
    ["000103", "2000000103", "Sara Nasser", "IT", "Developer", "Active", "2022-01-10", "9000", "2250"],
    [
        "000104",
        "1000000104",
        "Yousef Amin",
        "Operations",
        "Supervisor",
        "Active",
        "2018-09-01",
        "7000",
        "1750",
    ],
    ["000105", "2000000105", "Huda Karim", "HR", "HR Officer", "Active", "2023-05-20", "6500", "1625"],
    ["000106", "1000000106", "Fahad Nabil", "Sales", "Sales Rep", "Terminated", "2020-02-01", "5000", "1250"],
    ["000107", "1000000107", "Mona Zaid", "Finance", "Analyst", "Active", "2024-11-03", "7800", "1950"],
    ["000108", "2000000108", "Tariq Aziz", "IT", "Support", "Active", "2026-10-25", "5200", "1300"],
]
PAY_HEAD = ["Emp No", "Name", "Dept", "Basic", "Housing", "Net Pay"]
PAYROLL = [
    ["000101", "Lina Haddad", "Finance", "8500", "2125", "10000"],
    ["000102", "Omar Saleh", "Sales", "12500", "3000", "14800"],  # basic differs from the master
    ["000103", "Sara Nasser", "Information Technology", "9000", "2250", "10900"],  # department wording
    ["000104", "Yousef Amin", "Operations", "7000", "1750", "8400"],
    ["000105", "Huda Karim", "HR", "6500", "1625", "7900"],
    ["000107", "Mona Zaid", "Finance", "7800", "1950", "9300"],
    ["000108", "Tariq Aziz", "IT", "5200", "1300", "6300"],
    ["000109", "Extra Person", "Sales", "4000", "1000", "4800"],  # paid but not in the master
]
INS_HEAD = ["ID Number", "Subscriber Name", "Subscription Status", "Joining Date", "Contribution Wage"]
INSURANCE = [
    ["1000000101", "Lina Haddad", "Active", "2021-03-01", "10625"],
    ["1000000102", "Omar Saleh", "Active", "2019-06-15", "15000"],
    ["2000000103", "Sara Nasser", "Active", "2022-02-01", "11250"],  # joining date differs
    ["1000000104", "Yousef Amin", "Excluded", "2018-09-01", "8750"],  # status conflict
    # 000105 is missing from the insurance export; 000108 was hired after its export date
    ["1000000106", "Fahad Nabil", "Excluded", "2020-02-01", "6250"],
    ["1000000107", "Mona Zaid", "Active", "2024-11-03", "9000"],  # wage differs from basic + housing
]
AS_OF = {"s1": "2026-10-31", "s2": "2026-10-31", "s3": "2026-10-15"}
SYSTEM = {"s1": "hr_master", "s2": "payroll", "s3": "social_insurance"}
NAME = {"s1": "HR master", "s2": "Payroll workbook", "s3": "Insurance export"}


def write_files(folder: Path, **override: list[list[Any]]) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    return {
        "s1": write_xlsx(
            folder / "employees.xlsx", {"Employees": (MASTER_HEAD, override.get("master", MASTER))}
        ),
        "s2": write_xlsx(folder / "payroll.xlsx", {"Payroll": (PAY_HEAD, override.get("payroll", PAYROLL))}),
        "s3": write_xlsx(
            folder / "insurance.xlsx", {"Export": (INS_HEAD, override.get("insurance", INSURANCE))}
        ),
    }


def register(svc: ReconcileService, op: Operation, role: str, path: Path, confirm: bool = True) -> Dataset:
    req = ImportRequest(str(path))
    ds, size, sha = import_file(req)
    svc.register_source(op, role, req, ds, size, sha, "Tester", system=SYSTEM[role], name=NAME[role])
    spec = svc.spec(op.id, role)
    spec.as_of = AS_OF[role]
    svc.save_spec(op.id, spec, "Tester")
    if confirm:
        svc.confirm(op, role, ds, True, "Tester")
    return ds


def make_recon(
    tmp: Path, files: dict[str, Path] | None = None, options: dict[str, Any] | None = None
) -> tuple[ReconcileService, Operation, dict[str, Dataset]]:
    store = OperationStore(tmp / "state" / "ops.db")
    svc = ReconcileService(store)
    op = svc.create_reconciliation(
        "2026-10", str(tmp / "workspace"), "October 2026 — Employee Records", options
    )
    files = files or write_files(tmp / "inputs")
    datasets = {role: register(svc, op, role, path) for role, path in files.items()}
    return svc, store.operation(op.id), datasets


def run(svc: ReconcileService, op: Operation, datasets: dict[str, Dataset]):
    res = svc.match(op, datasets)
    svc.record_match(op, datasets, res, svc.stamp())
    return res


def case_of(
    svc: ReconcileService, op: Operation, code: str, key: str | None = None, column: str | None = None
):
    found = [
        c
        for c in svc.cases_for(op)
        if c.code == code
        and (key is None or c.employee_key == key)
        and (column is None or c.column == column)
    ]
    assert len(found) == 1, (
        code,
        key,
        column,
        [(c.code, c.employee_key, c.column) for c in svc.cases_for(op)],
    )
    return found[0]
