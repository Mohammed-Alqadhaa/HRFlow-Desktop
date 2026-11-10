"""Operation, case and closing vocabulary shared by the store, the services and the UI."""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


def now_iso() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


class OperationKind(StrEnum):
    PAYROLL = "payroll"
    ATTENDANCE = "attendance"
    RECONCILE = "reconcile"


# Input files per operation kind: role -> (label key, required, engine task slot)
ROLES: dict[str, list[tuple[str, str, bool]]] = {
    OperationKind.PAYROLL: [
        ("current", "ops.role.current_payroll", True),
        ("previous", "ops.role.previous_payroll", True),
        ("master", "ops.role.master", True),
        ("overtime", "ops.role.overtime", False),
    ],
    OperationKind.ATTENDANCE: [
        ("attendance", "ops.role.attendance", True),
        ("schedule", "ops.role.schedule", False),
        ("leave", "ops.role.leave", False),
        ("master", "ops.role.master", False),
    ],
    # Reconciliation: up to six employee datasets; what each one is (system, owner, snapshot date) is
    # declared by the user and stored with its column mapping (see hrflow.reconcile).
    OperationKind.RECONCILE: [
        ("s1", "recon.slot.s1", True),
        ("s2", "recon.slot.s2", True),
        ("s3", "recon.slot.s3", False),
        ("s4", "recon.slot.s4", False),
        ("s5", "recon.slot.s5", False),
        ("s6", "recon.slot.s6", False),
    ],
}

MONTHLY_KINDS = (OperationKind.PAYROLL, OperationKind.ATTENDANCE)
"""Kinds handled by the Monthly Operations (closing) workspace."""


def required_roles(kind: str) -> list[str]:
    return [r for r, _l, req in ROLES[kind] if req]


def role_ids(kind: str) -> list[str]:
    return [r for r, _l, _req in ROLES[kind]]


# --------------------------------------------------------------------------- cases
class CaseState(StrEnum):
    OPEN = "open"
    UNDER_REVIEW = "under_review"
    PROPOSED = "correction_proposed"
    CONFIRMED = "confirmed_correct"
    ACCEPTED = "accepted_for_output"
    DEFERRED = "deferred"
    REJECTED = "rejected"
    CLOSED = "closed"


RESOLVED = {CaseState.CONFIRMED, CaseState.ACCEPTED, CaseState.CLOSED}
"""States that need no further decision for the current data."""

OUTSTANDING = {
    CaseState.OPEN,
    CaseState.UNDER_REVIEW,
    CaseState.PROPOSED,
    CaseState.DEFERRED,
    CaseState.REJECTED,
}


class Action(StrEnum):
    REVIEW = "request_review"
    PROPOSE = "propose_correction"
    ACCEPT = "accept_for_output"
    REJECT = "reject_correction"
    CONFIRM = "confirm_correct"
    DEFER = "defer"
    REOPEN = "reopen"
    EXCEPTION = "record_exception"
    NOTE = "add_note"
    # system actions (never offered in the UI)
    SYS_CLOSE = "system_close"
    SYS_REOPEN = "system_reopen"
    SYS_SOURCE_CHANGED = "system_source_changed"


# action -> (allowed from-states, resulting state). REOPEN goes back to "under review".
TRANSITIONS: dict[Action, tuple[frozenset[CaseState], CaseState | None]] = {
    Action.REVIEW: (
        frozenset({CaseState.OPEN, CaseState.PROPOSED, CaseState.DEFERRED, CaseState.REJECTED}),
        CaseState.UNDER_REVIEW,
    ),
    Action.PROPOSE: (
        frozenset(
            {
                CaseState.OPEN,
                CaseState.UNDER_REVIEW,
                CaseState.PROPOSED,
                CaseState.DEFERRED,
                CaseState.REJECTED,
            }
        ),
        CaseState.PROPOSED,
    ),
    Action.ACCEPT: (frozenset({CaseState.PROPOSED}), CaseState.ACCEPTED),
    Action.REJECT: (frozenset({CaseState.PROPOSED}), CaseState.REJECTED),
    Action.CONFIRM: (
        frozenset({CaseState.OPEN, CaseState.UNDER_REVIEW, CaseState.DEFERRED, CaseState.REJECTED}),
        CaseState.CONFIRMED,
    ),
    Action.DEFER: (
        frozenset({CaseState.OPEN, CaseState.UNDER_REVIEW, CaseState.REJECTED}),
        CaseState.DEFERRED,
    ),
    Action.REOPEN: (frozenset({CaseState.CONFIRMED, CaseState.ACCEPTED}), CaseState.UNDER_REVIEW),
    Action.EXCEPTION: (frozenset(OUTSTANDING - {CaseState.PROPOSED}), None),  # state unchanged
    Action.NOTE: (frozenset(CaseState), None),
}


def allowed(action: Action, state: CaseState) -> bool:
    spec = TRANSITIONS.get(action)
    return spec is not None and state in spec[0]


def target_state(action: Action, state: CaseState) -> CaseState:
    spec = TRANSITIONS[action]
    return spec[1] if spec[1] is not None else state


# Correction kinds a case supports (decided by the finding code, see cases.py)
class Correction(StrEnum):
    NONE = "none"
    VALUE = "value"  # replace one cell value in the proposed output
    RETAIN = "retain"  # duplicate group: choose the record kept in the proposed output
    EXCLUDE = "exclude"  # leave this record out of the proposed output
    TIME = "time"  # attendance: proposed punch time for one employee and day
    ACTION = "action"  # reconciliation: a follow-up action for one source (no cell value)


@dataclass
class Case:
    id: str
    operation_id: str
    task: str
    code: str
    severity: str
    category: str
    role: str
    source_label: str
    employee_key: str | None
    row: int | None
    column: str | None
    rows: list[int]
    original_value: str | None
    params: dict[str, Any]
    state: CaseState
    correction: Correction
    critical: bool
    proposed_value: str | None = None
    retain_row: int | None = None
    exception_reason: str | None = None
    note: str | None = None
    version: int = 1
    created_at: str = ""
    updated_at: str = ""
    date: str | None = None  # attendance day (ISO)
    target_role: str | None = None  # reconciliation: the source a proposal is addressed to
    resolution: str | None = None  # reconciliation: what kind of conclusion the last decision recorded
    assignee: str | None = None  # label of the person following the case up (not an identity)
    due_date: str | None = None  # ISO date

    @property
    def resolved(self) -> bool:
        return self.state in RESOLVED

    @property
    def outstanding(self) -> bool:
        return self.state in OUTSTANDING

    @property
    def applies_to_output(self) -> bool:
        return self.state == CaseState.ACCEPTED and self.correction != Correction.NONE

    @staticmethod
    def from_row(r: Any) -> Case:
        return Case(
            id=r["id"],
            operation_id=r["operation_id"],
            task=r["task"],
            code=r["code"],
            severity=r["severity"],
            category=r["category"],
            role=r["role"],
            source_label=r["source_label"],
            employee_key=r["employee_key"],
            row=r["row"],
            column=r["column_name"],
            rows=json.loads(r["rows_json"] or "[]"),
            original_value=r["original_value"],
            params=json.loads(r["params_json"] or "{}"),
            state=CaseState(r["state"]),
            correction=Correction(r["correction"]),
            critical=bool(r["critical"]),
            proposed_value=r["proposed_value"],
            retain_row=r["retain_row"],
            exception_reason=r["exception_reason"],
            note=r["note"],
            version=r["version"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
            date=r["day"],
            target_role=r["target_role"],
            resolution=r["resolution"],
            assignee=r["assignee"],
            due_date=r["due_date"],
        )


@dataclass
class Decision:
    id: int
    case_id: str
    action: str
    from_state: str
    to_state: str
    proposed_value: str | None
    previous_proposed: str | None
    retain_row: int | None
    reason: str
    entered_by: str
    at: str
    case_version: int
    target_role: str | None = None
    resolution: str | None = None


# --------------------------------------------------------------------------- operations
class ClosingState(StrEnum):
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    REVIEW_REQUIRED = "review_required"
    READY = "ready_for_hr_review"
    PREPARED = "package_prepared"
    REOPENED = "reopened"


@dataclass
class Operation:
    id: str
    name: str
    kind: OperationKind
    period: str  # "YYYY-MM"
    period_start: str
    period_end: str
    workspace: str
    options: dict[str, Any] = field(default_factory=dict)
    policy_version: int = 1
    closing_state: ClosingState = ClosingState.DRAFT
    last_step: str = ""
    profile_id: str | None = None  # Bridge profile chosen for the destination file
    created_at: str = ""
    updated_at: str = ""

    @staticmethod
    def from_row(r: Any) -> Operation:
        return Operation(
            id=r["id"],
            name=r["name"],
            kind=OperationKind(r["kind"]),
            period=r["period"],
            period_start=r["period_start"],
            period_end=r["period_end"],
            workspace=r["workspace"],
            options=json.loads(r["options_json"] or "{}"),
            policy_version=r["policy_version"],
            closing_state=ClosingState(r["closing_state"]),
            last_step=r["last_step"] or "",
            profile_id=r["profile_id"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )


@dataclass
class SourceFile:
    id: int
    operation_id: str
    role: str
    path: str
    sheet: str | None
    header_row: int | None
    encoding: str | None
    delimiter: str | None
    file_name: str
    size: int
    sha256: str
    rows: int
    columns: list[str]
    registered_at: str
    active: bool

    @staticmethod
    def from_row(r: Any) -> SourceFile:
        return SourceFile(
            id=r["id"],
            operation_id=r["operation_id"],
            role=r["role"],
            path=r["path"],
            sheet=r["sheet"],
            header_row=r["header_row"],
            encoding=r["encoding"],
            delimiter=r["delimiter"],
            file_name=r["file_name"],
            size=r["size"],
            sha256=r["sha256"],
            rows=r["rows"],
            columns=json.loads(r["columns_json"] or "[]"),
            registered_at=r["registered_at"],
            active=bool(r["active"]),
        )


@dataclass
class Run:
    id: int
    operation_id: str
    task: str
    purpose: str  # "source" | "output_recheck"
    started_at: str
    finished_at: str
    inputs: dict[str, str]  # role -> sha256
    mapping_fp: str
    policy_version: int
    counts: dict[str, int]
    findings: int

    @staticmethod
    def from_row(r: Any) -> Run:
        return Run(
            id=r["id"],
            operation_id=r["operation_id"],
            task=r["task"],
            purpose=r["purpose"],
            started_at=r["started_at"],
            finished_at=r["finished_at"],
            inputs=json.loads(r["inputs_json"] or "{}"),
            mapping_fp=r["mapping_fp"] or "",
            policy_version=r["policy_version"],
            counts=json.loads(r["counts_json"] or "{}"),
            findings=r["findings"],
        )


@dataclass
class Package:
    id: int
    operation_id: str
    version: int
    folder: str
    created_at: str
    status: str  # "valid" | "invalid"
    dependency_fp: str
    manifest_sha256: str
    verification: dict[str, Any]

    @staticmethod
    def from_row(r: Any) -> Package:
        return Package(
            id=r["id"],
            operation_id=r["operation_id"],
            version=r["version"],
            folder=r["folder"],
            created_at=r["created_at"],
            status=r["status"],
            dependency_fp=r["dependency_fp"],
            manifest_sha256=r["manifest_sha256"],
            verification=json.loads(r["verification_json"] or "{}"),
        )
