"""The decisions a reviewer can record on a payroll or attendance (monthly closing) case.

Pure (no widgets), shared by the native case details and the web host so both offer exactly the same
actions. Recording one is ``cases.decide(store, case.id, action, case.version, reason, entered_by, value=…,
retain_row=…)``; the rules of the state machine and the checks on values stay in ``cases.decide``.
"""

from __future__ import annotations

from typing import Any

from hrflow.operations.model import Action, Case, Correction, allowed

# the order the native box shows them in: the main decision first
_ORDER = (
    Action.PROPOSE,
    Action.ACCEPT,
    Action.REJECT,
    Action.CONFIRM,
    Action.REVIEW,
    Action.DEFER,
    Action.EXCEPTION,
    Action.REOPEN,
)
_LABELS = {
    Action.ACCEPT: "ops.act.accept",
    Action.REJECT: "ops.act.reject",
    Action.CONFIRM: "ops.act.confirm",
    Action.REVIEW: "ops.act.review",
    Action.DEFER: "ops.act.defer",
    Action.EXCEPTION: "ops.act.exception",
    Action.REOPEN: "ops.act.reopen",
}
_PRIMARY = {Action.PROPOSE, Action.ACCEPT}


def case_actions(case: Case) -> list[tuple[Action, str, bool]]:
    """``(action, label key, is the main decision)`` for every action the case allows now."""
    out: list[tuple[Action, str, bool]] = []
    for action in _ORDER:
        if not allowed(action, case.state):
            continue
        if action == Action.PROPOSE and case.correction == Correction.NONE:
            continue
        if action == Action.EXCEPTION and case.critical:  # a critical case is never waved through
            continue
        if action == Action.PROPOSE:
            key = "ops.act.propose_exclude" if case.correction == Correction.EXCLUDE else "ops.act.propose"
        else:
            key = _LABELS[action]
        out.append((action, key, action in _PRIMARY))
    return out


def value_kind(case: Case, action: Action) -> str | None:
    """What a proposal asks for: a new value ("value"), a punch time ("time"), the record to keep ("row")."""
    if action != Action.PROPOSE:
        return None
    if case.correction == Correction.VALUE:
        return "value"
    if case.correction == Correction.TIME:
        return "time"
    if case.correction == Correction.RETAIN:
        return "row"
    return None


def sentence_params(case: Case) -> dict[str, Any]:
    """The case's message parameters for display. A merged duplicate stores no ``first_row`` (the merged
    findings each carry their own); its first record is the smallest of its rows, as the engine counts it."""
    params = dict(case.params or {})
    if "first_row" not in params and case.rows:
        params["first_row"] = min(case.rows)
    return params
