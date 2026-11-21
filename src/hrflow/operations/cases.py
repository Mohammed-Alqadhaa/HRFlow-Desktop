"""Resolution cases: turning engine findings into persistent, reviewable cases.

* A case ID is stable: it is derived from the operation, the finding code, the file role, the
  employee key, the column and (for attendance) the day - so running the checks again updates
  the same case instead of creating a duplicate.
* Every decision is validated against the state machine in :mod:`hrflow.operations.model`,
  written together with the new case state in one transaction, and protected by the case
  version (a repeated click on an outdated screen records nothing).
* Financial corrections, record exclusions and identity changes are item-level only: batch
  actions refuse them.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from hrflow.core.errors import HRFlowError
from hrflow.core.models import Finding, Severity, TaskResult
from hrflow.operations.model import (
    OUTSTANDING,
    Action,
    Case,
    CaseState,
    Correction,
    allowed,
    now_iso,
    target_state,
)
from hrflow.operations.store import OperationStore, StaleVersionError
from hrflow.validation import values as V

# ---------------------------------------------------------------------------- case rules
FINANCIAL_CODES = {
    "PAYROLL_UNEXPECTED_CHANGE",
    "PAYROLL_TOTAL_MISMATCH",
    "PAYROLL_INVALID_AMOUNT",
    "PAYROLL_NEGATIVE_AMOUNT",
    "PAYROLL_PRECISION",
    "PAYROLL_DUPLICATE",
    "PAYROLL_TERMINATED_EMPLOYEE",
    "OVERTIME_MISMATCH",
    "OVERTIME_NOT_APPROVED",
    "OVERTIME_INVALID_VALUE",
}

# code -> (category, correction kind)
CASE_RULES: dict[str, tuple[str, Correction]] = {
    # payroll
    "PAYROLL_UNEXPECTED_CHANGE": ("cat.pay_change", Correction.VALUE),
    "PAYROLL_TOTAL_MISMATCH": ("cat.pay_amounts", Correction.VALUE),
    "PAYROLL_INVALID_AMOUNT": ("cat.pay_amounts", Correction.VALUE),
    "PAYROLL_NEGATIVE_AMOUNT": ("cat.pay_amounts", Correction.VALUE),
    "PAYROLL_PRECISION": ("cat.pay_amounts", Correction.VALUE),
    "PAYROLL_MISSING_FIELD": ("cat.pay_data", Correction.VALUE),
    "PAYROLL_MISSING_ID": ("cat.pay_identity", Correction.VALUE),
    "PAYROLL_DUPLICATE": ("cat.pay_identity", Correction.RETAIN),
    "PAYROLL_NEW_EMPLOYEE": ("cat.pay_people", Correction.NONE),
    "PAYROLL_MISSING_EMPLOYEE": ("cat.pay_people", Correction.NONE),
    "PAYROLL_NOT_IN_MASTER": ("cat.pay_people", Correction.NONE),
    "PAYROLL_TERMINATED_EMPLOYEE": ("cat.pay_people", Correction.EXCLUDE),
    "PAYROLL_STATUS_CONFLICT": ("cat.pay_data", Correction.VALUE),
    "PAYROLL_COLUMN_NOT_IN_PREVIOUS": ("cat.info", Correction.NONE),
    "OVERTIME_MISMATCH": ("cat.pay_overtime", Correction.VALUE),
    "OVERTIME_NOT_APPROVED": ("cat.pay_overtime", Correction.VALUE),
    "OVERTIME_INVALID_VALUE": ("cat.pay_overtime", Correction.NONE),
    # attendance
    "MISSING_CHECK_OUT": ("cat.att_punches", Correction.TIME),
    "MISSING_CHECK_IN": ("cat.att_punches", Correction.TIME),
    "LATE_ARRIVAL": ("cat.att_time", Correction.NONE),
    "EARLY_DEPARTURE": ("cat.att_time", Correction.NONE),
    "OVERTIME_CANDIDATE": ("cat.att_time", Correction.NONE),
    "LONG_SHIFT": ("cat.att_time", Correction.NONE),
    "NO_PUNCHES": ("cat.att_absence", Correction.NONE),
    "WORK_ON_OFF_DAY": ("cat.att_time", Correction.NONE),
    "DUPLICATE_PUNCH": ("cat.att_punches", Correction.NONE),
    "OUT_BEFORE_IN": ("cat.att_punches", Correction.NONE),
    "ATTENDANCE_ON_LEAVE": ("cat.att_leave", Correction.NONE),
    "ABSENCE_COVERED_BY_LEAVE": ("cat.att_leave", Correction.NONE),
    # reconciliation between employee datasets (hrflow.reconcile)
    "RECON_NOT_IN_SOURCE": ("cat.rec_presence", Correction.ACTION),
    "RECON_NOT_IN_SOURCE_TIMING": ("cat.rec_presence", Correction.NONE),
    "RECON_STATUS_CONFLICT": ("cat.rec_status", Correction.VALUE),
    "RECON_STATUS_TIMING": ("cat.rec_status", Correction.NONE),
    "RECON_AMOUNT_MISMATCH": ("cat.rec_pay", Correction.VALUE),
    "RECON_AMOUNT_RULE_MISMATCH": ("cat.rec_pay", Correction.NONE),
    "RECON_DATE_MISMATCH": ("cat.rec_dates", Correction.VALUE),
    "RECON_TEXT_MISMATCH": ("cat.rec_org", Correction.VALUE),
    "RECON_NAME_MISMATCH": ("cat.rec_identity", Correction.NONE),
    "RECON_IDENTITY_CONFLICT": ("cat.rec_identity", Correction.ACTION),
    "RECON_DUPLICATE_ID": ("cat.rec_identity", Correction.RETAIN),
    "RECON_MISSING_IDENTIFIER": ("cat.rec_identity", Correction.VALUE),
    "RECON_MAPPING_SUSPECT": ("cat.rec_quality", Correction.NONE),
    "RECON_UNPARSED_VALUES": ("cat.rec_quality", Correction.NONE),
    "RECON_CONTRACT_EXPIRED": ("cat.rec_contract", Correction.NONE),
    "RECON_CONTRACT_FUTURE": ("cat.rec_contract", Correction.NONE),
}

# Reconciliation findings that need an item-level conclusion whatever their severity.
RECON_CRITICAL = {
    "RECON_NOT_IN_SOURCE",
    "RECON_STATUS_CONFLICT",
    "RECON_AMOUNT_MISMATCH",
    "RECON_AMOUNT_RULE_MISMATCH",
    "RECON_IDENTITY_CONFLICT",
    "RECON_DUPLICATE_ID",
    "RECON_MISSING_IDENTIFIER",
    "RECON_MAPPING_SUSPECT",
}

# Codes that are corrected on one row of the current payroll (the finding's row and column).
CELL_CODES = {c for c, (_cat, k) in CASE_RULES.items() if k == Correction.VALUE}

# Money columns accept only exact decimal amounts.
MONEY_CODES = {
    "PAYROLL_UNEXPECTED_CHANGE",
    "PAYROLL_TOTAL_MISMATCH",
    "PAYROLL_INVALID_AMOUNT",
    "PAYROLL_NEGATIVE_AMOUNT",
    "PAYROLL_PRECISION",
    "OVERTIME_MISMATCH",
    "OVERTIME_NOT_APPROVED",
}

# A corrected value may still differ from last month by more than the threshold on purpose.
DELIBERATE_CODES = {"PAYROLL_UNEXPECTED_CHANGE"}

# Actions a batch may apply. Corrections, acceptances and exclusions are never batched.
BATCH_ACTIONS = {Action.CONFIRM, Action.REVIEW, Action.DEFER, Action.EXCEPTION}


def rule_of(code: str, severity: str) -> tuple[str, Correction, bool]:
    cat, corr = CASE_RULES.get(code, ("cat.other", Correction.NONE))
    if severity == Severity.INFO and code not in CASE_RULES:
        cat = "cat.info"
    critical = severity == Severity.ERROR or code in FINANCIAL_CODES or code in RECON_CRITICAL
    return cat, corr, critical


class DecisionError(HRFlowError):
    pass


# ---------------------------------------------------------------------------- creation / sync
@dataclass
class _Draft:
    id: str
    code: str
    severity: str
    role: str
    label: str
    key: str | None
    row: int | None
    column: str | None
    rows: list[int]
    value: str | None
    params: dict[str, Any]
    day: str | None


def _case_id(op_id: str, task: str, parts: tuple[Any, ...]) -> str:
    raw = json.dumps([op_id, task, *parts], ensure_ascii=False, default=str)
    return "C-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12].upper()


def _drafts(op_id: str, task: str, findings: list[Finding], role_of: dict[str, str]) -> list[_Draft]:
    """Group duplicate-row findings into one case; give every other finding its own stable id."""
    out: list[_Draft] = []
    dup_groups: dict[tuple[str, str], list[Finding]] = defaultdict(list)
    seen: dict[tuple[Any, ...], int] = defaultdict(int)
    for f in findings:
        role = role_of.get(f.source, "")
        if f.code in ("PAYROLL_DUPLICATE",) and f.key:
            dup_groups[(role, f.key)].append(f)
            continue
        day = str(f.params.get("date")) if f.params.get("date") else None
        base: tuple[Any, ...] = (f.code, role, f.key or "", f.column or "", day or "")
        if not f.key:
            base = (*base, f.row)
        n = seen[base]
        seen[base] += 1
        cid = _case_id(op_id, task, (*base, n))
        group_rows = f.params.get("rows")  # one finding about several records of the same file
        out.append(
            _Draft(
                cid,
                f.code,
                str(f.severity),
                role,
                f.source,
                f.key,
                f.row,
                f.column,
                [int(r) for r in group_rows]
                if isinstance(group_rows, list)
                else ([f.row] if f.row is not None else []),
                f.value,
                dict(f.params),
                day,
            )
        )
    for (role, key), group in dup_groups.items():
        rows = sorted(r for r in (g.row for g in group) if r is not None)
        f = group[0]
        cid = _case_id(op_id, task, (f.code, role, key))
        params = {k: v for k, v in f.params.items() if k not in ("first_row",)}
        params["count"] = len(rows)
        out.append(
            _Draft(
                cid,
                f.code,
                str(f.severity),
                role,
                f.source,
                key,
                rows[0] if rows else None,
                f.column,
                rows,
                None,
                params,
                None,
            )
        )
    return out


@dataclass
class SyncResult:
    created: int = 0
    updated: int = 0
    closed: int = 0
    reopened: int = 0
    invalidated: int = 0


def case_ids(op_id: str, task: str, findings: list[Finding], role_of: dict[str, str]) -> list[str]:
    """The case id each finding maps to (duplicate rows share one id)."""
    return [d.id for d in _drafts(op_id, task, findings, role_of)]


def sync_cases(
    store: OperationStore,
    op_id: str,
    task: str,
    result: TaskResult,
    role_of: dict[str, str],
    run_id: int,
    skip: set[str] | None = None,
) -> SyncResult:
    """Create, refresh and close the cases of ``task`` from a run (one transaction).

    ``task`` is the engine task for source runs, or ``<task>.output`` for issues found in the proposed
    output that no source case covers (``skip`` lists findings already covered by source cases).
    """
    drafts = _drafts(op_id, task, result.findings, role_of)
    if skip:
        # the same grouping in the source namespace tells which findings a source case already covers
        source_ids = case_ids(op_id, task.removesuffix(".output"), result.findings, role_of)
        drafts = [d for d, sid in zip(drafts, source_ids, strict=True) if sid not in skip]
    existing = {c.id: c for c in store.cases(op_id, task)}
    res = SyncResult()
    ts = now_iso()
    with store.tx() as c:
        for d in drafts:
            cat, corr, critical = rule_of(d.code, d.severity)
            if task.endswith(".output"):
                cat = "cat.introduced"
            old = existing.pop(d.id, None)
            if old is None:
                c.execute(
                    "INSERT INTO cases(id, operation_id, task, code, severity, category, role, source_label,"
                    " employee_key, row, column_name, rows_json, day, original_value, params_json, state, correction,"
                    " critical, first_run, last_run, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        d.id,
                        op_id,
                        task,
                        d.code,
                        d.severity,
                        cat,
                        d.role,
                        d.label,
                        d.key,
                        d.row,
                        d.column,
                        json.dumps(d.rows),
                        d.day,
                        d.value,
                        json.dumps(d.params, ensure_ascii=False, default=str),
                        str(CaseState.OPEN),
                        str(corr),
                        int(critical),
                        run_id,
                        run_id,
                        ts,
                        ts,
                    ),
                )
                res.created += 1
                continue
            new_state = old.state
            action: Action | None = None
            reason = ""
            if old.state == CaseState.CLOSED:
                new_state, action, reason = CaseState.OPEN, Action.SYS_REOPEN, "sys.finding_returned"
                res.reopened += 1
            elif (old.original_value != d.value or old.rows != d.rows) and old.state in (
                CaseState.PROPOSED,
                CaseState.ACCEPTED,
                CaseState.CONFIRMED,
            ):
                # The reviewed source value changed: the earlier decision no longer applies to it.
                new_state, action, reason = (
                    CaseState.UNDER_REVIEW,
                    Action.SYS_SOURCE_CHANGED,
                    "sys.source_changed",
                )
                res.invalidated += 1
            c.execute(
                "UPDATE cases SET severity = ?, row = ?, column_name = ?, rows_json = ?, original_value = ?,"
                " params_json = ?, source_label = ?, last_run = ?, state = ?, critical = ?, category = ?,"
                " correction = ?, version = version + ?, updated_at = ? WHERE id = ?",
                (
                    d.severity,
                    d.row,
                    d.column,
                    json.dumps(d.rows),
                    d.value,
                    json.dumps(d.params, ensure_ascii=False, default=str),
                    d.label,
                    run_id,
                    str(new_state),
                    int(critical),
                    cat,
                    str(corr),
                    1 if action else 0,
                    ts if action else old.updated_at,
                    d.id,
                ),
            )
            if action is not None:
                _insert_decision(
                    c,
                    op_id,
                    old,
                    action,
                    old.state,
                    new_state,
                    old.proposed_value,
                    old.proposed_value,
                    old.retain_row,
                    reason,
                    "HRFlow",
                    old.version + 1,
                )
            res.updated += 1
        # cases whose finding is gone are closed (kept with their history)
        for old in existing.values():
            if old.state == CaseState.CLOSED:
                continue
            c.execute(
                "UPDATE cases SET state = ?, version = version + 1, updated_at = ? WHERE id = ?",
                (str(CaseState.CLOSED), ts, old.id),
            )
            _insert_decision(
                c,
                op_id,
                old,
                Action.SYS_CLOSE,
                old.state,
                CaseState.CLOSED,
                old.proposed_value,
                old.proposed_value,
                old.retain_row,
                "sys.finding_gone",
                "HRFlow",
                old.version + 1,
            )
            res.closed += 1
        if res.created or res.closed or res.reopened or res.invalidated:  # a quiet re-check adds no entry
            store.audit(op_id, "cases.synced", "task", task, after=res.__dict__)
    return res


def _insert_decision(
    c: Any,
    op_id: str,
    case: Case,
    action: Action,
    from_state: CaseState,
    to_state: CaseState,
    proposed: str | None,
    previous: str | None,
    retain: int | None,
    reason: str,
    entered_by: str,
    version: int,
    target_role: str | None = None,
    resolution: str | None = None,
) -> None:
    c.execute(
        "INSERT INTO decisions(operation_id, case_id, action, from_state, to_state, proposed_value,"
        " previous_proposed, retain_row, reason, entered_by, at, case_version, target_role, resolution)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            op_id,
            case.id,
            str(action),
            str(from_state),
            str(to_state),
            proposed,
            previous,
            retain,
            reason,
            entered_by,
            now_iso(),
            version,
            target_role,
            resolution,
        ),
    )


# ---------------------------------------------------------------------------- decisions
def validate_value(
    case: Case, value: str, max_decimals: int = 2, existing_ids: set[str] | None = None
) -> str:
    """Normalise and check a proposed replacement; raises :class:`DecisionError`."""
    v = (value or "").strip()
    if case.correction == Correction.TIME:
        minutes = V.parse_time_value(v) if v else None
        if minutes is None or not 0 <= minutes < 24 * 60:
            raise DecisionError("err.ops_bad_time", value=v)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    if not v:
        raise DecisionError("err.ops_value_required")
    if case.code in MONEY_CODES:
        d = V.parse_decimal(v)
        if d is None:
            raise DecisionError("err.ops_bad_amount", value=v)
        q = Decimal(1).scaleb(-max_decimals)
        if d != d.quantize(q, rounding=ROUND_HALF_UP):
            raise DecisionError("err.ops_amount_decimals", decimals=max_decimals)
        return str(d)
    if case.code == "PAYROLL_MISSING_ID" and existing_ids is not None and v in existing_ids:
        raise DecisionError("err.ops_id_exists", value=v)
    return v


def reason_needed(action: Action, case: Case) -> bool:
    """Whether a decision must carry a reason (the screens say so before the user saves)."""
    return (
        action in (Action.PROPOSE, Action.DEFER, Action.EXCEPTION, Action.REJECT, Action.REOPEN)
        or (action == Action.CONFIRM and case.critical)
        or action == Action.NOTE
    )


def decide(
    store: OperationStore,
    case_id: str,
    action: Action,
    expected_version: int,
    reason: str = "",
    entered_by: str = "",
    value: str | None = None,
    retain_row: int | None = None,
    max_decimals: int = 2,
    existing_ids: set[str] | None = None,
    target_role: str | None = None,
    resolution: str | None = None,
) -> Case:
    """Record one decision. Raises :class:`DecisionError` or :class:`StaleVersionError`.

    ``target_role`` and ``resolution`` are used by reconciliation cases: the source a proposal is
    addressed to and the kind of conclusion (for example "both_valid" or "external_update").
    """
    reason = (reason or "").strip()
    entered_by = (entered_by or "").strip()[:80]
    with store.tx() as c:
        case = store.case(case_id)
        if case.version != expected_version:
            raise StaleVersionError("err.ops_stale_case")
        if case.state == CaseState.CLOSED and action != Action.NOTE:
            raise DecisionError("err.ops_case_closed")
        if not allowed(action, case.state):
            raise DecisionError("err.ops_bad_transition", action=f"act.{action}", state=f"state.{case.state}")
        proposed, retain = case.proposed_value, case.retain_row
        exception = case.exception_reason
        note = case.note
        target, kind = case.target_role, case.resolution
        if action in (Action.PROPOSE, Action.CONFIRM, Action.REVIEW, Action.DEFER):
            # a new conclusion replaces the previous one; accept/reject/reopen keep what was proposed
            target = target_role if action in (Action.PROPOSE, Action.CONFIRM) else None
            kind = resolution
        if action == Action.PROPOSE:
            if case.correction == Correction.NONE:
                raise DecisionError("err.ops_no_correction")
            if case.correction == Correction.ACTION:
                if not resolution:
                    raise DecisionError("err.recon_choose_action")
                proposed, retain = None, None
            elif case.correction == Correction.RETAIN:
                if retain_row is None or retain_row not in case.rows:
                    raise DecisionError("err.ops_choose_record")
                retain, proposed = retain_row, None
            elif case.correction == Correction.EXCLUDE:
                proposed, retain = None, None
            else:
                proposed = validate_value(case, value or "", max_decimals, existing_ids)
                if case.original_value is not None and proposed == (case.original_value or "").strip():
                    raise DecisionError("err.ops_same_value")
        if reason_needed(action, case) and not reason:
            raise DecisionError("err.ops_reason_required")
        if action == Action.EXCEPTION:
            if case.critical:
                raise DecisionError("err.ops_exception_critical")
            exception = reason
        if action == Action.NOTE:
            note = reason
        if action in (Action.REJECT, Action.REOPEN) and case.correction == Correction.RETAIN:
            retain = None if action == Action.REJECT else retain
        new_state = target_state(action, case.state)
        if new_state not in OUTSTANDING:
            exception = None if action != Action.EXCEPTION else exception
        if (
            new_state == case.state
            and proposed == case.proposed_value
            and retain == case.retain_row
            and exception == case.exception_reason
            and note == case.note
            and target == case.target_role
            and kind == case.resolution
        ):
            return case  # nothing would change: record nothing
        c.execute(
            "UPDATE cases SET state = ?, proposed_value = ?, retain_row = ?, exception_reason = ?, note = ?,"
            " target_role = ?, resolution = ?, version = version + 1, updated_at = ?"
            " WHERE id = ? AND version = ?",
            (
                str(new_state),
                proposed,
                retain,
                exception,
                note,
                target,
                kind,
                now_iso(),
                case_id,
                expected_version,
            ),
        )
        _insert_decision(
            c,
            case.operation_id,
            case,
            action,
            case.state,
            new_state,
            proposed,
            case.proposed_value,
            retain,
            reason,
            entered_by,
            expected_version + 1,
            target,
            kind,
        )
    return store.case(case_id)


def batch_decide(
    store: OperationStore, case_ids: list[str], action: Action, reason: str, entered_by: str = ""
) -> tuple[int, list[str]]:
    """Apply a safe action to several cases. Returns (changed, refused case ids).

    Refused: corrections/acceptances (never batched), critical cases for confirm/defer/exception,
    and cases whose state does not allow the action.
    """
    if action not in BATCH_ACTIONS:
        raise DecisionError("err.ops_batch_not_allowed")
    if action != Action.REVIEW and not reason.strip():
        raise DecisionError("err.ops_reason_required")
    changed, refused = 0, []
    with store.tx():
        for cid in case_ids:
            case = store.case(cid)
            if case.critical and action in (Action.CONFIRM, Action.DEFER, Action.EXCEPTION):
                refused.append(cid)
                continue
            if not allowed(action, case.state):
                refused.append(cid)
                continue
            before = case.version
            after = decide(store, cid, action, case.version, reason, entered_by)
            changed += int(after.version != before)
    return changed, refused


# ---------------------------------------------------------------------------- summaries
@dataclass
class CaseCounts:
    total: int = 0
    open: int = 0
    resolved: int = 0
    pending_review: int = 0
    critical_open: int = 0
    proposed: int = 0
    accepted: int = 0
    deferred: int = 0
    closed: int = 0


def counts(cases: list[Case]) -> CaseCounts:
    k = CaseCounts(total=len(cases))
    for c in cases:
        if c.state == CaseState.CLOSED:
            k.closed += 1
        if c.resolved:
            k.resolved += 1
        else:
            k.open += 1
            if c.critical:
                k.critical_open += 1
        if c.state in (CaseState.UNDER_REVIEW, CaseState.PROPOSED):
            k.pending_review += 1
        if c.state == CaseState.PROPOSED:
            k.proposed += 1
        if c.state == CaseState.ACCEPTED:
            k.accepted += 1
        if c.state == CaseState.DEFERRED:
            k.deferred += 1
    return k
