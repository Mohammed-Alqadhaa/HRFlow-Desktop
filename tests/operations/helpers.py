"""Small synthetic payroll operation used by the operations tests (all records are fictional)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hrflow.core.models import Dataset
from hrflow.importers.loader import ImportRequest
from hrflow.operations.model import Operation
from hrflow.operations.service import OperationService, import_file
from hrflow.operations.store import OperationStore
from tests.conftest import write_xlsx

PAY_HEAD = [
    "Employee ID",
    "Employee Name",
    "Basic Salary",
    "Housing Allowance",
    "Transport Allowance",
    "Gross Pay",
    "Payroll Status",
]

# previous month (September)
PREVIOUS = [
    ["E001", "Lina Haddad", "5000.00", "1250.00", "500.00", "6750.00", "Active"],
    ["E002", "Omar Saleh", "6000.00", "1500.00", "500.00", "8000.00", "Active"],
    ["E003", "Sara Nasser", "4500.00", "1125.00", "400.00", "6025.00", "Active"],
    ["E004", "Yousef Amin", "7000.00", "1750.00", "600.00", "9350.00", "Active"],
    ["0005", "Huda Karim", "5200.50", "1300.00", "500.00", "7000.50", "Active"],
]
# current month (October): E002 salary jumps 6000 -> 7500 (+25 %); E003 appears twice; E004 has an
# invalid housing allowance; 0005 keeps its leading zero.
CURRENT = [
    ["E001", "Lina Haddad", "5000.00", "1250.00", "500.00", "6750.00", "Active"],
    ["E002", "Omar Saleh", "7500.00", "1500.00", "500.00", "9500.00", "Active"],
    ["E003", "Sara Nasser", "4500.00", "1125.00", "400.00", "6025.00", "Active"],
    ["E003", "Sara Nasser", "4500.00", "1125.00", "400.00", "6025.00", "Active"],
    ["E004", "Yousef Amin", "7000.00", "1750.0O", "600.00", "9350.00", "Active"],
    ["0005", "Huda Karim", "5200.50", "1300.00", "500.00", "7000.50", "Active"],
]
MASTER_HEAD = ["Employee ID", "Status", "Termination Date"]
MASTER = [
    ["E001", "Active", ""],
    ["E002", "Active", ""],
    ["E003", "Active", ""],
    ["E004", "Active", ""],
    ["0005", "Active", ""],
]


def write_files(folder: Path, current: list[list[Any]] | None = None) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    files = {
        "current": write_xlsx(folder / "payroll_2026-10.xlsx", {"Payroll": (PAY_HEAD, current or CURRENT)}),
        "previous": write_xlsx(folder / "payroll_2026-09.xlsx", {"Payroll": (PAY_HEAD, PREVIOUS)}),
        "master": write_xlsx(folder / "employees.xlsx", {"Employees": (MASTER_HEAD, MASTER)}),
    }
    return files


def make_operation(
    tmp: Path, files: dict[str, Path] | None = None
) -> tuple[OperationService, Operation, dict[str, Dataset]]:
    store = OperationStore(tmp / "state" / "ops.db")
    svc = OperationService(store)
    op = svc.create("payroll", "2026-10", str(tmp / "workspace"), options={"change_threshold_pct": "10"})
    files = files or write_files(tmp / "inputs")
    datasets: dict[str, Dataset] = {}
    for role, path in files.items():
        req = ImportRequest(str(path))
        ds, size, sha = import_file(req)
        svc.register(op, role, req, ds, size, sha, "Tester")
        datasets[role] = ds
        mapping = svc.suggest(op, role, ds)
        if role == "current":
            mapping["required_columns"] = ["Employee Name"]
        store.save_mapping(op.id, role, mapping, None, "Tester")
    return svc, store.operation(op.id), datasets


def run(svc: OperationService, op: Operation, datasets: dict[str, Dataset]):
    res = svc.compute(op, datasets)
    return svc.record_run(op, datasets, res, svc.stamp())


def case_of(
    svc: OperationService, op: Operation, code: str, key: str | None = None, column: str | None = None
):
    for c in svc.cases_for(op):
        if (
            c.code == code
            and (key is None or c.employee_key == key)
            and (column is None or c.column == column)
        ):
            return c
    raise AssertionError(f"no case {code} {key} {column}")
