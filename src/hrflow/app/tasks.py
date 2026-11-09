"""Task registry: describes every feature for the guided UI.

Each :class:`TaskSpec` lists the files it needs (slots), the column roles to map
in each file, the options to configure and a ``run`` function that converts the
UI values into the typed engine configuration.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from hrflow.attendance.auditor import AttendanceConfig, Shift, audit_attendance, load_schedule
from hrflow.cleaning.cleaner import CleaningConfig, clean, parse_mapping
from hrflow.comparison.compare import CompareConfig, compare_datasets
from hrflow.comparison.monthly import MonthlyConfig, compare_months
from hrflow.core.errors import ConfigError
from hrflow.core.models import ROW_COL, Dataset, Finding, InputSummary, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.core.roles import auto_map
from hrflow.expiration.checks import (
    ContractConfig,
    DocumentConfig,
    check_contracts,
    check_documents,
    parse_periods,
    parse_type_periods,
)
from hrflow.leave.periods import LeaveColumns, leave_index, parse_date_list, parse_leave
from hrflow.leave.reconcile import AttendanceColumns, LeaveReconConfig, reconcile_leave
from hrflow.leave.reconcile import MasterColumns as LeaveMaster
from hrflow.merging.merge import MergeConfig, merge_datasets
from hrflow.payroll.mapping_review import review_payroll_mapping, suggest_payroll_current
from hrflow.payroll.precheck import MasterColumns as PayMaster
from hrflow.payroll.precheck import OvertimeColumns, PayrollConfig, precheck_payroll
from hrflow.reports.department import DepartmentReportConfig, department_report
from hrflow.validation import inference as I
from hrflow.validation import values as V
from hrflow.validation.inspection import inspect_dataset
from hrflow.validation.rules import (
    DEFAULT_ACTIVE,
    DEFAULT_TERMINATED,
    ValidationConfig,
    parse_list,
    parse_ranges,
    validate,
)
from hrflow.validation.values import parse_decimal

DATE_FORMAT_CHOICES = [
    ("auto", "fmt.auto"),
    ("iso", "fmt.iso"),
    ("dmy", "fmt.dmy"),
    ("mdy", "fmt.mdy"),
    ("ymd_slash", "fmt.ymd_slash"),
    ("hijri_ymd", "fmt.hijri_ymd"),
    ("hijri_dmy", "fmt.hijri_dmy"),
]


@dataclass(frozen=True)
class RoleSpec:
    id: str
    label: str
    required: bool = False
    multi: bool = False
    auto: str | None = None  # "role:<name>", "roles:<a,b>", "type:<t1,t2>" or None


@dataclass(frozen=True)
class SlotSpec:
    id: str
    label: str
    required: bool = True
    multiple: bool = False
    roles: tuple[RoleSpec, ...] = ()
    help: str = ""
    suggest: str = ""  # task-specific suggester ("payroll"), applied over the generic one


@dataclass(frozen=True)
class OptionSpec:
    id: str
    label: str
    kind: str  # bool|int|decimal|text|multiline|choice|date|optdate|time|days
    default: Any = None
    choices: tuple[tuple[str, str], ...] = ()
    minimum: int = 0
    maximum: int = 100000
    help: str = ""
    confirm: str = ""  # message key shown before enabling (destructive / sensitive options)


@dataclass
class TaskInputs:
    datasets: dict[str, list[Dataset]] = field(default_factory=dict)
    mapping: dict[str, dict[str, Any]] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)

    def one(self, slot: str) -> Dataset | None:
        lst = self.datasets.get(slot) or []
        return lst[0] if lst else None

    def col(self, slot: str, role: str) -> str | None:
        v = self.mapping.get(slot, {}).get(role)
        return v if isinstance(v, str) and v else None

    def cols(self, slot: str, role: str) -> list[str]:
        v = self.mapping.get(slot, {}).get(role)
        if isinstance(v, list):
            return [c for c in v if c]
        return [v] if isinstance(v, str) and v else []

    def opt(self, name: str, default: Any = None) -> Any:
        v = self.options.get(name, default)
        return default if v is None else v


@dataclass(frozen=True)
class TaskSpec:
    id: str
    title: str
    description: str
    slots: tuple[SlotSpec, ...]
    options: tuple[OptionSpec, ...]
    run: Callable[[TaskInputs, Progress], TaskResult]
    custom: str = ""  # name of a custom configuration panel ("merge")


def suggest_mapping(spec: SlotSpec, ds: Dataset) -> dict[str, Any]:
    """Automatic column suggestions for a slot (always shown to the user for confirmation)."""
    cols = ds.columns
    single_roles = [r for r in spec.roles if not r.multi and (r.auto or "role:" + r.id).startswith("role:")]
    role_names = [(r.auto or "role:" + r.id).split(":", 1)[1] for r in single_roles]
    found = auto_map(cols, role_names)
    out: dict[str, Any] = {}
    for r, name in zip(single_roles, role_names, strict=True):
        out[r.id] = found.get(name)
    types: dict[str, I.ColumnType] | None = None
    for r in spec.roles:
        if r.id in out:
            continue
        auto = r.auto or ""
        if auto.startswith("type:"):
            if types is None:
                types = I.infer_types(ds.df.head(2000), cols)
            wanted = set(auto[5:].split(","))
            out[r.id] = [c for c in cols if types[c].type in wanted]
        elif auto.startswith("roles:"):
            names = auto[6:].split(",")
            m = auto_map(cols, names)
            picks = [m[n] for n in names if m.get(n)]
            out[r.id] = picks if r.multi else (picks[0] if picks else None)
        elif r.multi:
            out[r.id] = []
        else:
            out[r.id] = None
    if spec.suggest == "payroll":
        out.update(suggest_payroll_current(ds))
    return out


def _date(v: Any) -> dt.date | None:
    if v is None or v == "":
        return None
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v))
    except ValueError as exc:
        raise ConfigError("err.date_option", value=str(v)) from exc


def _dec(v: Any, default: Decimal | None) -> Decimal | None:
    if v is None or str(v).strip() == "":
        return default
    d = parse_decimal(str(v))
    if d is None:
        raise ConfigError("err.number_option", value=str(v))
    return d


def _need(ds: Dataset | None, slot: str) -> Dataset:
    if ds is None:
        raise ConfigError("err.file_required", slot=slot)
    return ds


def _need_col(c: str | None, role: str) -> str:
    if not c:
        raise ConfigError("err.role_required", role=role)
    return c


# --------------------------------------------------------------------------- runners
def run_inspect(t: TaskInputs, p: Progress) -> TaskResult:
    return inspect_dataset(_need(t.one("data"), "slot.data"), p, t.col("data", "employee_id"))


def run_validate(t: TaskInputs, p: Progress) -> TaskResult:
    ds = _need(t.one("data"), "slot.data")
    cfg = ValidationConfig(
        id_column=t.col("data", "employee_id"),
        mandatory=t.cols("data", "mandatory"),
        hire_date=t.col("data", "hire_date"),
        termination_date=t.col("data", "termination_date"),
        contract_start=t.col("data", "contract_start"),
        contract_end=t.col("data", "contract_end"),
        date_of_birth=t.col("data", "date_of_birth"),
        status=t.col("data", "status"),
        salary_columns=t.cols("data", "salary_columns"),
        hours_columns=t.cols("data", "hours_columns"),
        active_values=parse_list(t.opt("active_values")) or list(DEFAULT_ACTIVE),
        terminated_values=parse_list(t.opt("terminated_values")) or list(DEFAULT_TERMINATED),
        max_daily_hours=_dec(t.opt("max_daily_hours"), Decimal(24)) or Decimal(24),
        ranges=parse_ranges(t.opt("ranges")),
        outliers=bool(t.opt("outliers", True)),
        min_age=int(t.opt("min_age", 15)),
        max_age=int(t.opt("max_age", 80)),
        date_format=t.opt("date_format", "auto"),
        reference_date=_date(t.opt("reference_date")) or dt.date.today(),
    )
    return validate(ds, cfg, p)


def run_clean(t: TaskInputs, p: Progress) -> TaskResult:
    ds = _need(t.one("data"), "slot.data")
    cfg = CleaningConfig(
        remove_empty_rows=bool(t.opt("remove_empty_rows", True)),
        trim_whitespace=bool(t.opt("trim_whitespace", True)),
        normalize_digits=bool(t.opt("normalize_digits", True)),
        date_columns=t.cols("data", "date_columns"),
        date_format=t.opt("date_format", "auto"),
        time_columns=t.cols("data", "time_columns"),
        numeric_columns=t.cols("data", "numeric_columns"),
        id_column=t.col("data", "employee_id"),
        name_column=t.col("data", "name"),
        department_column=t.col("data", "department"),
        department_map=parse_mapping(t.opt("department_map")),
        sort_by=t.cols("data", "sort_by"),
        sort_descending=bool(t.opt("sort_descending", False)),
        remove_exact_duplicates=bool(t.opt("remove_exact_duplicates", False)),
        include_source_row=bool(t.opt("include_source_row", True)),
    )
    return clean(ds, cfg, p)


def run_compare(t: TaskInputs, p: Progress) -> TaskResult:
    old, new = _need(t.one("old"), "slot.old"), _need(t.one("new"), "slot.new")
    keys = t.cols("old", "key_columns")
    if not keys:
        raise ConfigError("err.no_key")
    cfg = CompareConfig(
        keys,
        t.cols("old", "compare_columns") or None,
        bool(t.opt("trim", True)),
        bool(t.opt("ignore_case", False)),
        bool(t.opt("numeric_tolerant", True)),
    )
    return compare_datasets(old, new, cfg, p)


def run_monthly(t: TaskInputs, p: Progress) -> TaskResult:
    prev, cur = _need(t.one("previous"), "slot.previous"), _need(t.one("current"), "slot.current")
    cfg = MonthlyConfig(
        id_column=_need_col(t.col("previous", "employee_id"), "role.employee_id"),
        name_column=t.col("previous", "name"),
        department_column=t.col("previous", "department"),
        job_title_column=t.col("previous", "job_title"),
        status_column=t.col("previous", "status"),
        termination_date_column=t.col("previous", "termination_date"),
        salary_columns=t.cols("previous", "salary_columns"),
        terminated_values=parse_list(t.opt("terminated_values")) or list(DEFAULT_TERMINATED),
        period_end=_date(t.opt("period_end")),
        date_format=t.opt("date_format", "auto"),
    )
    return compare_months(prev, cur, cfg, p)


def run_merge(t: TaskInputs, p: Progress) -> TaskResult:
    files = t.datasets.get("files") or []
    cfg = MergeConfig(
        alignment=t.extra.get("alignment"),
        key_columns=list(t.extra.get("key_columns") or []),
        add_source_column=bool(t.opt("add_source_column", True)),
        add_source_row=bool(t.opt("add_source_row", True)),
    )
    return merge_datasets(files, cfg, p)


def _leave_records(t: TaskInputs, slot: str, all_approved: bool, fmt: str):
    ds = t.one(slot)
    if ds is None:
        return [], [], None
    cols = LeaveColumns(
        _need_col(t.col(slot, "employee_id"), "role.employee_id"),
        _need_col(t.col(slot, "leave_start"), "role.leave_start"),
        _need_col(t.col(slot, "leave_end"), "role.leave_end"),
        t.col(slot, "leave_type"),
        t.col(slot, "leave_status"),
    )
    recs, findings = parse_leave(
        ds, cols, parse_list(t.opt("approved_values")) or None, None, None, all_approved, fmt
    )
    return recs, findings, ds


def _employee_list(
    t: TaskInputs, mds: Dataset, fmt: str
) -> tuple[list[str], dict[str, tuple[dt.date | None, dt.date | None]], list[Finding]]:
    """Employee IDs and employment periods from the optional employee list of the attendance task."""
    idc = _need_col(t.col("master", "employee_id"), "role.employee_id")
    hc, tc = t.col("master", "hire_date"), t.col("master", "termination_date")
    for c in (idc, hc, tc):
        if c and c not in mds.columns:
            raise ConfigError("err.columns_missing", columns=c)
    hires = V.parse_dates(mds.df[hc], fmt) if hc else None
    terms = V.parse_dates(mds.df[tc], fmt) if tc else None
    ids: list[str] = []
    employment: dict[str, tuple[dt.date | None, dt.date | None]] = {}
    findings: list[Finding] = []
    for i, (row, raw) in enumerate(mds.df.select(ROW_COL, idc).iter_rows()):
        emp = (raw or "").strip()
        if not emp:
            continue
        for parsed, col in ((hires, hc), (terms, tc)):
            if parsed is not None and col and parsed.status[i] not in (V.OK, V.EMPTY):
                findings.append(
                    Finding(
                        "INVALID_DATE",
                        Severity.ERROR,
                        {"column": col},
                        mds.label,
                        row,
                        col,
                        emp,
                        mds.df[col][i],
                    )
                )
        if emp not in employment:
            ids.append(emp)
            employment[emp] = (
                hires.dates[i] if hires is not None else None,
                terms.dates[i] if terms is not None else None,
            )
    return ids, employment, findings


def run_attendance(t: TaskInputs, p: Progress) -> TaskResult:
    ds = _need(t.one("attendance"), "slot.attendance")
    layout = t.opt("layout", "auto")
    if layout == "auto":
        daily = t.col("attendance", "check_in") and t.col("attendance", "check_out")
        layout = "daily" if daily and not t.col("attendance", "time") else "punch_log"
    fmt = t.opt("date_format", "auto")
    days = t.opt("working_days", [6, 0, 1, 2, 3])
    schedule: dict[str, Shift] = {}
    pre: list = []
    extra_inputs: list[InputSummary] = []
    sds = t.one("schedule")
    if sds is not None:
        schedule, sf = load_schedule(
            sds,
            _need_col(t.col("schedule", "employee_id"), "role.employee_id"),
            _need_col(t.col("schedule", "shift_start"), "role.shift_start"),
            _need_col(t.col("schedule", "shift_end"), "role.shift_end"),
        )
        pre += sf
        extra_inputs.append(InputSummary.of(sds, "schedule"))
    expected: list[str] | None = None
    employment: dict[str, tuple[dt.date | None, dt.date | None]] = {}
    mds = t.one("master")
    if mds is not None:
        expected, employment, mf = _employee_list(t, mds, fmt)
        pre += mf
        extra_inputs.append(InputSummary.of(mds, "master"))
    recs, lf, lds = _leave_records(t, "leave", bool(t.opt("leave_all_approved", False)), fmt)
    pre += lf
    if lds is not None:
        extra_inputs.append(InputSummary.of(lds, "leave"))
    cfg = AttendanceConfig(
        id_column=_need_col(t.col("attendance", "employee_id"), "role.employee_id"),
        layout=layout,
        date_column=t.col("attendance", "date"),
        time_column=t.col("attendance", "time"),
        direction_column=t.col("attendance", "direction"),
        check_in_column=t.col("attendance", "check_in"),
        check_out_column=t.col("attendance", "check_out"),
        name_column=t.col("attendance", "name"),
        department_column=t.col("attendance", "department"),
        date_format=fmt,
        working_days=set(days),
        shift=Shift.parse(t.opt("shift_start", "08:00"), t.opt("shift_end", "17:00")),
        grace_late=int(t.opt("grace_late", 0)),
        grace_early=int(t.opt("grace_early", 0)),
        overtime_threshold=int(t.opt("overtime_threshold", 30)),
        duplicate_window=int(t.opt("duplicate_window", 2)),
        day_boundary=int(t.opt("day_boundary", 240)),
        holidays=parse_date_list(t.opt("holidays")),
        period_start=_date(t.opt("period_start")),
        period_end=_date(t.opt("period_end")),
        schedule=schedule,
        leave=leave_index(recs),
        expected_employees=expected,
        employment=employment,
        report_missing_days=bool(t.opt("report_missing_days", True)),
    )
    res = audit_attendance(ds, cfg, p, extra_inputs)
    res.findings = pre + res.findings
    return res


def run_leave(t: TaskInputs, p: Progress) -> TaskResult:
    ds = _need(t.one("leave"), "slot.leave")
    att, master = t.one("attendance"), t.one("master")
    cfg = LeaveReconConfig(
        leave=LeaveColumns(
            _need_col(t.col("leave", "employee_id"), "role.employee_id"),
            _need_col(t.col("leave", "leave_start"), "role.leave_start"),
            _need_col(t.col("leave", "leave_end"), "role.leave_end"),
            t.col("leave", "leave_type"),
            t.col("leave", "leave_status"),
        ),
        attendance=AttendanceColumns(
            _need_col(t.col("attendance", "employee_id"), "role.employee_id"),
            _need_col(t.col("attendance", "date"), "role.date"),
        )
        if att is not None
        else None,
        master=LeaveMaster(
            _need_col(t.col("master", "employee_id"), "role.employee_id"),
            t.col("master", "hire_date"),
            t.col("master", "termination_date"),
        )
        if master is not None
        else None,
        approved_values=parse_list(t.opt("approved_values")) or None,
        all_approved=bool(t.opt("all_approved", False)),
        date_format=t.opt("date_format", "auto"),
    )
    return reconcile_leave(ds, cfg, att, master, p)


def payroll_review(t: TaskInputs):
    return review_payroll_mapping(
        {s: t.one(s) for s in ("current", "previous", "overtime", "master")}, t.mapping
    )


def run_payroll(t: TaskInputs, p: Progress) -> TaskResult:
    cur = _need(t.one("current"), "slot.current")
    ot, master = t.one("overtime"), t.one("master")
    # The column mapping is safety-critical: never run on a conflicting or unconfirmed one.
    review = payroll_review(t)
    if review.blocked:
        raise ConfigError("err.mapping_blocked", text=" ".join(i.message() for i in review.blocks))
    if not review.confirmed_by(t.extra.get("mapping_confirmed")):
        raise ConfigError("err.mapping_unconfirmed", text=" ".join(i.message() for i in review.confirmations))
    res = precheck_payroll(cur, payroll_config(t), t.one("previous"), ot, master, p)
    res.rules.append(
        (
            "rule.mapping_check",
            "rule.mapping_check_confirmed" if review.needs_confirmation else "rule.mapping_check_ok",
        )
    )
    return res


def payroll_config(t: TaskInputs) -> PayrollConfig:
    """The typed payroll configuration for these inputs (also used to re-check a proposed output)."""
    ot, master = t.one("overtime"), t.one("master")
    return PayrollConfig(
        id_column=_need_col(t.col("current", "employee_id"), "role.employee_id"),
        amount_columns=t.cols("current", "amount_columns"),
        name_column=t.col("current", "name"),
        required_columns=t.cols("current", "required_columns"),
        status_column=t.col("current", "status"),
        overtime_hours_column=t.col("current", "overtime_hours"),
        overtime_amount_column=t.col("current", "overtime_amount"),
        total_column=t.col("current", "gross"),
        component_columns=t.cols("current", "components"),
        change_threshold_pct=_dec(t.opt("change_threshold_pct"), Decimal(10)) or Decimal(10),
        change_threshold_abs=_dec(t.opt("change_threshold_abs"), None),
        max_decimals=int(t.opt("max_decimals", 2)),
        overtime=OvertimeColumns(
            _need_col(t.col("overtime", "employee_id"), "role.employee_id"),
            t.col("overtime", "overtime_hours"),
            t.col("overtime", "overtime_amount"),
        )
        if ot is not None
        else None,
        overtime_tolerance=_dec(t.opt("overtime_tolerance"), Decimal(0)) or Decimal(0),
        master=PayMaster(
            _need_col(t.col("master", "employee_id"), "role.employee_id"),
            t.col("master", "status"),
            t.col("master", "termination_date"),
        )
        if master is not None
        else None,
        terminated_values=parse_list(t.opt("terminated_values")) or list(DEFAULT_TERMINATED),
        period_start=_date(t.opt("period_start")),
        date_format=t.opt("date_format", "auto"),
    )


def run_contracts(t: TaskInputs, p: Progress) -> TaskResult:
    ds = _need(t.one("data"), "slot.data")
    cfg = ContractConfig(
        end_column=_need_col(t.col("data", "contract_end"), "role.contract_end"),
        id_column=t.col("data", "employee_id"),
        name_column=t.col("data", "name"),
        department_column=t.col("data", "department"),
        start_column=t.col("data", "contract_start"),
        reference_date=_date(t.opt("reference_date")) or dt.date.today(),
        periods=parse_periods(t.opt("periods")),
        date_format=t.opt("date_format", "auto"),
        blank_is_open_ended=bool(t.opt("blank_is_open_ended", False)),
    )
    return check_contracts(ds, cfg, p)


def run_documents(t: TaskInputs, p: Progress) -> TaskResult:
    ds = _need(t.one("data"), "slot.data")
    cfg = DocumentConfig(
        id_column=_need_col(t.col("data", "employee_id"), "role.employee_id"),
        layout=t.opt("layout", "long"),
        name_column=t.col("data", "name"),
        department_column=t.col("data", "department"),
        type_column=t.col("data", "doc_type"),
        number_column=t.col("data", "doc_number"),
        expiry_column=t.col("data", "expiry_date"),
        expiry_columns=t.cols("data", "expiry_columns"),
        reference_date=_date(t.opt("reference_date")) or dt.date.today(),
        periods=parse_periods(t.opt("periods")),
        type_periods=parse_type_periods(t.opt("type_periods")),
        date_format=t.opt("date_format", "auto"),
    )
    return check_documents(ds, cfg, p)


def run_department(t: TaskInputs, p: Progress) -> TaskResult:
    ds = _need(t.one("data"), "slot.data")
    cfg = DepartmentReportConfig(
        group_by=t.cols("data", "group_by"),
        columns=t.cols("data", "columns"),
        allow_sensitive=bool(t.opt("allow_sensitive", False)),
        sheet_per_group=bool(t.opt("sheet_per_group", True)),
        missing_data_summary=bool(t.opt("missing_data_summary", True)),
    )
    return department_report(ds, cfg, p)


# --------------------------------------------------------------------------- specs
R = RoleSpec
O = OptionSpec
DATE_FMT = O(
    "date_format", "opt.date_format", "choice", "auto", tuple(DATE_FORMAT_CHOICES), help="help.date_format"
)
EMP = R("employee_id", "role.employee_id")

TASKS: dict[str, TaskSpec] = {}


def _register(spec: TaskSpec) -> None:
    TASKS[spec.id] = spec


_register(
    TaskSpec(
        "inspect",
        "task.inspect",
        "desc.inspect",
        (SlotSpec("data", "slot.data", roles=(EMP,)),),
        (),
        run_inspect,
    )
)
_register(
    TaskSpec(
        "validate",
        "task.validate",
        "desc.validate",
        (
            SlotSpec(
                "data",
                "slot.data",
                roles=(
                    EMP,
                    R("hire_date", "role.hire_date"),
                    R("termination_date", "role.termination_date"),
                    R("contract_start", "role.contract_start"),
                    R("contract_end", "role.contract_end"),
                    R("date_of_birth", "role.date_of_birth"),
                    R("status", "role.status"),
                    R("mandatory", "role.mandatory", multi=True, auto="roles:employee_id,name"),
                    R("salary_columns", "role.salary_columns", multi=True, auto="roles:salary,gross,net"),
                    R("hours_columns", "role.hours_columns", multi=True, auto="roles:hours,overtime_hours"),
                ),
            ),
        ),
        (
            DATE_FMT,
            O("reference_date", "opt.reference_date", "date", None),
            O("active_values", "opt.active_values", "text", ", ".join(DEFAULT_ACTIVE)),
            O("terminated_values", "opt.terminated_values", "text", ", ".join(DEFAULT_TERMINATED)),
            O("max_daily_hours", "opt.max_daily_hours", "int", 24, minimum=1, maximum=24),
            O("ranges", "opt.ranges", "multiline", "", help="help.ranges"),
            O("outliers", "opt.outliers", "bool", True, help="help.outliers"),
            O("min_age", "opt.min_age", "int", 15, maximum=100),
            O("max_age", "opt.max_age", "int", 80, maximum=120),
        ),
        run_validate,
    )
)
_register(
    TaskSpec(
        "clean",
        "task.clean",
        "desc.clean",
        (
            SlotSpec(
                "data",
                "slot.data",
                roles=(
                    EMP,
                    R("name", "role.name"),
                    R("department", "role.department"),
                    R("date_columns", "role.date_columns", multi=True, auto="type:date,datetime"),
                    R("time_columns", "role.time_columns", multi=True, auto="type:time"),
                    R("numeric_columns", "role.numeric_columns", multi=True, auto="type:integer,decimal"),
                    R("sort_by", "role.sort_by", multi=True),
                ),
            ),
        ),
        (
            O("remove_empty_rows", "opt.remove_empty_rows", "bool", True),
            O("trim_whitespace", "opt.trim_whitespace", "bool", True),
            O("normalize_digits", "opt.normalize_digits", "bool", True, help="help.normalize_digits"),
            DATE_FMT,
            O("department_map", "opt.department_map", "multiline", "", help="help.department_map"),
            O("sort_descending", "opt.sort_descending", "bool", False),
            O(
                "remove_exact_duplicates",
                "opt.remove_exact_duplicates",
                "bool",
                False,
                confirm="confirm.remove_duplicates",
            ),
            O("include_source_row", "opt.include_source_row", "bool", True),
        ),
        run_clean,
    )
)
_register(
    TaskSpec(
        "compare",
        "task.compare",
        "desc.compare",
        (
            SlotSpec(
                "old",
                "slot.old",
                roles=(
                    R("key_columns", "role.key_columns", required=True, multi=True, auto="roles:employee_id"),
                    R("compare_columns", "role.compare_columns", multi=True),
                ),
            ),
            SlotSpec("new", "slot.new"),
        ),
        (
            O("trim", "opt.trim", "bool", True),
            O("ignore_case", "opt.ignore_case", "bool", False),
            O("numeric_tolerant", "opt.numeric_tolerant", "bool", True, help="help.numeric_tolerant"),
        ),
        run_compare,
    )
)
_register(
    TaskSpec(
        "monthly",
        "task.monthly",
        "desc.monthly",
        (
            SlotSpec(
                "previous",
                "slot.previous",
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("name", "role.name"),
                    R("department", "role.department"),
                    R("job_title", "role.job_title"),
                    R("status", "role.status"),
                    R("termination_date", "role.termination_date"),
                    R("salary_columns", "role.salary_columns", multi=True, auto="roles:salary,gross,net"),
                ),
            ),
            SlotSpec("current", "slot.current"),
        ),
        (
            O("period_end", "opt.period_end", "optdate", None),
            O("terminated_values", "opt.terminated_values", "text", ", ".join(DEFAULT_TERMINATED)),
            DATE_FMT,
        ),
        run_monthly,
    )
)
_register(
    TaskSpec(
        "merge",
        "task.merge",
        "desc.merge",
        (SlotSpec("files", "slot.files", multiple=True),),
        (
            O("add_source_column", "opt.add_source_column", "bool", True),
            O("add_source_row", "opt.add_source_row", "bool", True),
        ),
        run_merge,
        custom="merge",
    )
)
_register(
    TaskSpec(
        "attendance",
        "task.attendance",
        "desc.attendance",
        (
            SlotSpec(
                "attendance",
                "slot.attendance",
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("name", "role.name"),
                    R("department", "role.department"),
                    R("date", "role.date"),
                    R("time", "role.punch_time", auto="roles:datetime,time"),
                    R("direction", "role.direction"),
                    R("check_in", "role.check_in"),
                    R("check_out", "role.check_out"),
                ),
                help="help.attendance_layouts",
            ),
            SlotSpec(
                "schedule",
                "slot.schedule",
                required=False,
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("shift_start", "role.shift_start", required=True),
                    R("shift_end", "role.shift_end", required=True),
                ),
            ),
            SlotSpec(
                "leave",
                "slot.leave",
                required=False,
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("leave_start", "role.leave_start", required=True),
                    R("leave_end", "role.leave_end", required=True),
                    R("leave_type", "role.leave_type"),
                    R("leave_status", "role.leave_status"),
                ),
            ),
            SlotSpec(
                "master",
                "slot.master",
                required=False,
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("hire_date", "role.hire_date"),
                    R("termination_date", "role.termination_date"),
                ),
                help="help.attendance_master",
            ),
        ),
        (
            O(
                "layout",
                "opt.layout",
                "choice",
                "auto",
                (("auto", "layout.auto"), ("punch_log", "layout.punch_log"), ("daily", "layout.daily")),
            ),
            O("working_days", "opt.working_days", "days", [6, 0, 1, 2, 3]),
            O("shift_start", "opt.shift_start", "time", "08:00"),
            O("shift_end", "opt.shift_end", "time", "17:00"),
            O("grace_late", "opt.grace_late", "int", 10, maximum=600),
            O("grace_early", "opt.grace_early", "int", 10, maximum=600),
            O("overtime_threshold", "opt.overtime_threshold", "int", 30, maximum=1440),
            O("duplicate_window", "opt.duplicate_window", "int", 2, maximum=120),
            O("day_boundary", "opt.day_boundary", "int", 240, maximum=720, help="help.day_boundary"),
            O("holidays", "opt.holidays", "multiline", "", help="help.holidays"),
            O("period_start", "opt.period_start", "optdate", None),
            O("period_end", "opt.period_end", "optdate", None),
            O("report_missing_days", "opt.report_missing_days", "bool", True),
            O("leave_all_approved", "opt.leave_all_approved", "bool", False, help="help.all_approved"),
            DATE_FMT,
        ),
        run_attendance,
    )
)
_register(
    TaskSpec(
        "leave",
        "task.leave",
        "desc.leave",
        (
            SlotSpec(
                "leave",
                "slot.leave",
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("leave_start", "role.leave_start", required=True),
                    R("leave_end", "role.leave_end", required=True),
                    R("leave_type", "role.leave_type"),
                    R("leave_status", "role.leave_status"),
                ),
            ),
            SlotSpec(
                "attendance",
                "slot.attendance",
                required=False,
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("date", "role.date", required=True, auto="roles:date,datetime"),
                ),
            ),
            SlotSpec(
                "master",
                "slot.master",
                required=False,
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("hire_date", "role.hire_date"),
                    R("termination_date", "role.termination_date"),
                ),
            ),
        ),
        (
            O("all_approved", "opt.all_approved", "bool", False, help="help.all_approved"),
            O("approved_values", "opt.approved_values", "text", ""),
            DATE_FMT,
        ),
        run_leave,
    )
)
_register(
    TaskSpec(
        "payroll",
        "task.payroll",
        "desc.payroll",
        (
            SlotSpec(
                "current",
                "slot.current_payroll",
                suggest="payroll",
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("name", "role.name"),
                    R(
                        "amount_columns",
                        "role.amount_columns",
                        required=True,
                        multi=True,
                        auto="roles:salary,gross,net",
                    ),
                    R("required_columns", "role.required_columns", multi=True),
                    R("status", "role.status"),
                    R("overtime_hours", "role.overtime_hours"),
                    R("overtime_amount", "role.overtime_amount"),
                    R("gross", "role.total_column", auto="role:gross"),
                    R("components", "role.components", multi=True),
                ),
            ),
            SlotSpec("previous", "slot.previous_payroll", required=False),
            SlotSpec(
                "overtime",
                "slot.overtime",
                required=False,
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R(
                        "overtime_hours",
                        "role.approved_ot_hours",
                        auto="roles:approved_ot_hours,overtime_hours",
                    ),
                    R(
                        "overtime_amount",
                        "role.approved_ot_amount",
                        auto="roles:approved_ot_amount,overtime_amount",
                    ),
                ),
            ),
            SlotSpec(
                "master",
                "slot.master",
                required=False,
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("status", "role.status"),
                    R("termination_date", "role.termination_date"),
                ),
            ),
        ),
        (
            O("change_threshold_pct", "opt.change_threshold_pct", "decimal", "10"),
            O("change_threshold_abs", "opt.change_threshold_abs", "decimal", ""),
            O("max_decimals", "opt.max_decimals", "int", 2, maximum=6),
            O("overtime_tolerance", "opt.overtime_tolerance", "decimal", "0"),
            O("period_start", "opt.payroll_period_start", "optdate", None),
            O("terminated_values", "opt.terminated_values", "text", ", ".join(DEFAULT_TERMINATED)),
            DATE_FMT,
        ),
        run_payroll,
    )
)
_register(
    TaskSpec(
        "contracts",
        "task.contracts",
        "desc.contracts",
        (
            SlotSpec(
                "data",
                "slot.data",
                roles=(
                    EMP,
                    R("name", "role.name"),
                    R("department", "role.department"),
                    R("contract_start", "role.contract_start"),
                    R("contract_end", "role.contract_end", required=True),
                ),
            ),
        ),
        (
            O("reference_date", "opt.reference_date", "date", None),
            O("periods", "opt.periods", "text", "30, 60, 90"),
            O("blank_is_open_ended", "opt.blank_is_open_ended", "bool", False),
            DATE_FMT,
        ),
        run_contracts,
    )
)
_register(
    TaskSpec(
        "documents",
        "task.documents",
        "desc.documents",
        (
            SlotSpec(
                "data",
                "slot.data",
                roles=(
                    R("employee_id", "role.employee_id", required=True),
                    R("name", "role.name"),
                    R("department", "role.department"),
                    R("doc_type", "role.doc_type"),
                    R("doc_number", "role.doc_number"),
                    R("expiry_date", "role.expiry_date"),
                    R("expiry_columns", "role.expiry_columns", multi=True),
                ),
                help="help.document_layouts",
            ),
        ),
        (
            O(
                "layout",
                "opt.doc_layout",
                "choice",
                "long",
                (("long", "layout.long"), ("wide", "layout.wide")),
            ),
            O("reference_date", "opt.reference_date", "date", None),
            O("periods", "opt.periods", "text", "30, 60, 90"),
            O("type_periods", "opt.type_periods", "multiline", "", help="help.type_periods"),
            DATE_FMT,
        ),
        run_documents,
    )
)
_register(
    TaskSpec(
        "department",
        "task.department",
        "desc.department",
        (
            SlotSpec(
                "data",
                "slot.data",
                roles=(
                    R("group_by", "role.group_by", required=True, multi=True, auto="roles:department"),
                    R("columns", "role.report_columns", multi=True),
                ),
            ),
        ),
        (
            O("allow_sensitive", "opt.allow_sensitive", "bool", False, confirm="confirm.sensitive"),
            O("sheet_per_group", "opt.sheet_per_group", "bool", True),
            O("missing_data_summary", "opt.missing_data_summary", "bool", True),
        ),
        run_department,
    )
)


def run_task(task_id: str, inputs: TaskInputs, progress: Progress = NULL_PROGRESS) -> TaskResult:
    spec = TASKS[task_id]
    for slot in spec.slots:
        if slot.required and not inputs.datasets.get(slot.id):
            raise ConfigError("err.file_required", slot=slot.label)
        if inputs.datasets.get(slot.id):
            for role in slot.roles:
                if role.required and not (inputs.cols(slot.id, role.id)):
                    raise ConfigError("err.role_required", role=role.label)
    return spec.run(inputs, progress)


# --------------------------------------------------------------------------- presentation metadata
# Options shown by default; every other option sits under "Advanced options".
ESSENTIAL_OPTIONS: dict[str, tuple[str, ...]] = {
    "inspect": (),
    "validate": ("date_format", "reference_date"),
    "clean": ("remove_empty_rows", "trim_whitespace", "normalize_digits", "date_format"),
    "compare": (),
    "monthly": ("period_end",),
    "merge": (),
    "attendance": ("working_days", "shift_start", "shift_end", "grace_late", "period_start", "period_end"),
    "leave": ("all_approved",),
    "payroll": ("change_threshold_pct",),
    "contracts": ("reference_date", "periods"),
    "documents": ("layout", "reference_date", "periods"),
    "department": ("sheet_per_group", "allow_sensitive"),
}

TASK_ICONS: dict[str, str] = {
    "inspect": "inspect",
    "validate": "shield",
    "clean": "employees",
    "compare": "compare",
    "monthly": "history",
    "merge": "merge",
    "attendance": "attendance",
    "leave": "expiry",
    "payroll": "payroll",
    "contracts": "file",
    "documents": "expiry",
    "department": "reports",
}

# Sidebar groups: key, label key, icon, tasks (in display order).
GROUPS: list[tuple[str, str, str, tuple[str, ...]]] = [
    ("inspect", "nav.inspect", "inspect", ("inspect", "validate")),
    ("attendance", "nav.attendance_leave", "attendance", ("attendance", "leave")),
    ("employees", "nav.employee_data", "employees", ("clean",)),
    ("compare", "nav.compare_merge", "compare", ("compare", "monthly", "merge")),
    ("payroll", "nav.payroll", "payroll", ("payroll",)),
    ("expiry", "nav.expiry", "expiry", ("contracts", "documents")),
    ("reports", "nav.reports", "reports", ("department",)),
]


def group_of(task_id: str) -> str:
    return next(g for g, _l, _i, tasks in GROUPS if task_id in tasks)


def is_essential(task_id: str, option_id: str) -> bool:
    return option_id in ESSENTIAL_OPTIONS.get(task_id, ())
