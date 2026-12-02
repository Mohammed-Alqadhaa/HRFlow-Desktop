"""The employee review for monthly-closing (payroll or attendance) cases.

The same decisions as the native case details (``operations.answers.case_actions``): a proposed correction
(a new value, a punch time, the record to keep, or leaving a record out), accept or reject a proposal,
confirm, ask for review, defer, record an exception (never for a critical case) and reopen. Each is recorded
with ``cases.decide`` against the case's current version, with the operation's decimal places and, for a
missing employee number, the numbers already in the file (loaded first, as the native page has them).
"""

from __future__ import annotations

from typing import Any

from hrflow.i18n import finding_message, tr
from hrflow.webhost import contract as K
from hrflow.webhost.contract import ContractError


def _who(store: Any, case: Any) -> str:
    name = store.names(case.operation_id).get(case.employee_key or "") or ""
    if name and case.employee_key:
        return f"{name} · {case.employee_key}"
    if case.employee_key:
        return tr("case.employee", ref=case.employee_key)
    return tr("ops.res.row", row=case.row) if case.row is not None else tr(f"code.{case.code}")


def _row_text(flow: Any, op: Any, case: Any, row: int) -> str:
    """A duplicate record in words, as the native box writes it (its first columns)."""
    from hrflow.core.models import ROW_COL

    ds = flow.datasets.get(op.id, {}).get(case.role)
    if ds is None:
        return tr("ops.res.row", row=row)
    rec = ds.df.filter(ds.df[ROW_COL] == row)
    if rec.height == 0:
        return tr("ops.res.row", row=row)
    vals = [f"{c}: {rec[c][0]}" for c in ds.columns[:6] if rec[c][0] not in (None, "")]
    return tr("ops.res.row", row=row) + " — " + " · ".join(vals)


def view(
    flow: Any, op: Any, case: Any, queue: list[str], at: int, nxt: int | None
) -> tuple[dict[str, Any], dict[str, Any]]:
    from hrflow.operations import cases as C
    from hrflow.operations.answers import case_actions, sentence_params, value_kind
    from hrflow.operations.model import CaseState

    store = flow.store
    if store.active_files(op.id) and flow._needs_load(op) and flow._job("review") is None:
        flow._load(op, "review", flow.ops)  # record summaries and number checks read the file
    actions = case_actions(case)
    params = sentence_params(case)
    params.setdefault("field_label", case.column or case.date or "")
    params.setdefault("source", case.source_label)
    params.setdefault("present_names", "")
    try:
        sentence = finding_message(case.code, params)
    except (KeyError, IndexError, ValueError):
        sentence = tr(f"code.{case.code}")
    facts = [(tr("inbox.col.employee"), _who(store, case))]
    if case.date:
        facts.append((tr("webhost.day"), case.date))
    if case.column:
        facts.append((tr("inbox.col.field"), case.column))
    if case.original_value not in (None, ""):
        facts.append((tr("webhost.recorded_value"), str(case.original_value)))
    if case.proposed_value not in (None, ""):
        facts.append((tr("ops.res.proposed"), str(case.proposed_value)))
    if case.retain_row is not None:
        facts.append((tr("webhost.kept_record"), tr("ops.res.row", row=case.retain_row)))
    if case.exception_reason:
        facts.append((tr("inbox.fact.reason_label"), case.exception_reason))
    facts.append((tr("inbox.col.state"), tr(f"state.{case.state}")))
    facts.append((tr("inbox.fact.case_label"), case.id))
    sections: list[dict[str, Any]] = []
    if case.critical and case.outstanding:
        sections.append({"title": tr("focus.critical_tag"), "note": tr("webhost.critical_note")})
    sections.append({"title": tr(f"code.{case.code}"), "note": sentence,
                     "table": {"columns": [{"id": "fact", "label": tr("webhost.fact")},
                                           {"id": "value", "label": tr("webhost.value")}],
                               "rows": [{"fact": k, "value": v} for k, v in facts]}})  # fmt: skip
    history = store.decisions(case.id)
    if history:
        rows = []
        for d in reversed(history):
            detail = [x for x in (d.proposed_value and tr("ops.res.hist_value", value=d.proposed_value),
                                  d.retain_row is not None and tr("ops.keep_row", row=d.retain_row),
                                  d.reason and (tr(d.reason) if d.reason.startswith("sys.") else d.reason)) if x]  # fmt: skip
            rows.append({"at": d.at.replace("T", " ")[:16], "action": tr(f"act.{d.action}"),
                         "state": f"{tr(f'state.{d.from_state}')} → {tr(f'state.{d.to_state}')}",
                         "by": d.entered_by or "—", "detail": " · ".join(detail) or "—"})  # fmt: skip
        sections.append({"title": tr("ops.res.history", n=len(history)),
                         "table": {"columns": [{"id": c, "label": tr(f"webhost.hist.{c}")}
                                               for c in ("at", "action", "state", "by", "detail")], "rows": rows}})  # fmt: skip
    fields: list[dict[str, Any]] = []
    kinds = {a: value_kind(case, a) for a, _k, _p in actions}
    if actions:
        fields.append({"id": "decision.answer", "label": tr("webhost.answer"), "value": "",
                       "options": [{"id": "", "label": tr("webhost.choose_answer")}] +
                                  [{"id": str(a), "label": tr(k)} for a, k, _p in actions]})  # fmt: skip
        if any(v in ("value", "time") for v in kinds.values()):
            label = tr("ops.res.time_placeholder") if "time" in kinds.values() else tr("ops.res.new_value")
            fields.append({"id": "decision.value", "value": case.proposed_value or "", "label": label})
        if "row" in kinds.values():
            fields.append({"id": "decision.row", "label": tr("ops.res.keep_which"),
                           "value": str(case.retain_row) if case.retain_row is not None else "",
                           "options": [{"id": "", "label": tr("webhost.choose_record")}] +
                                      [{"id": str(r), "label": _row_text(flow, op, case, r)[:120]}
                                       for r in case.rows]})  # fmt: skip
        needs = any(C.reason_needed(a, case) for a, _k, _p in actions)
        fields.append(
            {
                "id": "decision.reason",
                "value": "",
                "label": tr("webhost.reason_label") if needs else tr("focus.reason_optional"),
            }
        )
    note = tr("ops.res.local_note", who=flow._reviewer() or tr("ops.res.no_label"))
    sections.append({"title": tr("webhost.answer_section"), "note": note, "fields": fields})
    review = {"id": case.id, "name": _who(store, case), "committed": case.state != CaseState.OPEN,
              "selected": 0, "sources": []}  # fmt: skip
    view_model: dict[str, Any] = {
        "review": review,
        "sections": sections,
        "actions": [{"id": "save", "operation": "saveDecision", "label": tr("webhost.save_decision"),
                     "disabled": not actions}],
        "evidence": {},
        "workspace": {"name": op.name, "team": tr(f"ops.kind.{op.kind}")},
        "period": op.name,
    }  # fmt: skip
    if nxt is not None:
        view_model["nextCursor"] = str(nxt)
    if at > 0:  # 1.4: the case before this one (the Previous button)
        view_model["previousCursor"] = str(at - 1)
    data = {
        "operation": {"id": op.id, "name": op.name, "kind": str(op.kind)},
        "case": {"id": case.id, "code": case.code, "state": str(case.state), "version": case.version,
                 "critical": case.critical, "employee": case.employee_key, "day": case.date,
                 "column": case.column, "original": K.value(case.original_value, "text"),
                 "proposed": K.value(case.proposed_value, "text"), "rows": list(case.rows),
                 "answers": [{"id": str(a), "label": tr(k), "caption": "", "requiresReason": C.reason_needed(a, case),
                              **({"valueKind": kinds[a]} if kinds[a] in ("value", "time") else {}),
                              **({"choice": "row"} if kinds[a] == "row" else {})} for a, k, _p in actions]},
        "open": len(queue),
        "position": at,
    }  # fmt: skip
    return data, view_model


def save(flow: Any, op: Any, case: Any, f: dict[str, Any]) -> dict[str, Any]:
    from hrflow.operations import cases as C
    from hrflow.operations.answers import case_actions, value_kind
    from hrflow.operations.model import Action
    from hrflow.operations.store import StaleVersionError
    from hrflow.ui.ops_resolve import VALUE_ERRORS  # the errors the native box shows by the value field

    allowed = {str(a): a for a, _k, _p in case_actions(case)}
    key = f.get("decision.answer")
    if not isinstance(key, str) or not key:
        raise ContractError("invalid_field", tr("focus.choose_first"), "decision.answer")
    action = allowed.get(key)
    if action is None:
        raise ContractError("invalid_field", tr("webhost.answer_gone"), "decision.answer", retryable=True)
    kind = value_kind(case, action)
    value = None
    retain = None
    if kind in ("value", "time"):
        value = f.get("decision.value")
        if not isinstance(value, str):
            raise ContractError("invalid_field", tr("err.ops_value_required"), "decision.value")
    if kind == "row":
        raw = f.get("decision.row")
        if not isinstance(raw, str) or not raw.isdigit() or int(raw) not in case.rows:
            raise ContractError("invalid_field", tr("webhost.choose_record"), "decision.row")
        retain = int(raw)
    ids: set[str] | None = None
    if action == Action.PROPOSE and case.code == "PAYROLL_MISSING_ID":
        # a new employee number must not already belong to someone in the file (as the native box checks)
        ds = flow.datasets.get(op.id, {}).get(case.role)
        if ds is None:
            if flow._job("review") is None:
                flow._load(op, "review", flow.ops)
            raise ContractError(
                "not_permitted", tr("webhost.sources_loading"), "decision.value", retryable=True
            )
        col = (flow.store.mapping(op.id, case.role) or {}).get("employee_id")
        if isinstance(col, str) and col in ds.columns:
            ids = {str(v).strip() for v in ds.df[col].drop_nulls().to_list()}
    reason = f.get("decision.reason") or ""
    if not isinstance(reason, str):
        raise ContractError("invalid_field", tr("webhost.bad_field"), "decision.reason")
    try:
        after = C.decide(flow.store, case.id, action, case.version, reason.strip()[:500], flow._reviewer(),
                         value=value, retain_row=retain, max_decimals=int((op.options or {}).get("max_decimals", 2) or 2),
                         existing_ids=ids)  # fmt: skip
    except StaleVersionError as exc:
        raise ContractError("stale_revision", tr("err.ops_stale_case"), retryable=True) from exc
    except C.DecisionError as exc:
        field = ("decision.reason" if exc.key == "err.ops_reason_required" else
                 "decision.value" if exc.key in VALUE_ERRORS and kind in ("value", "time") else
                 "decision.row" if kind == "row" and "row" in exc.key else "decision.answer")  # fmt: skip
        raise ContractError("invalid_field", K.engine_text(exc), field) from exc
    flow.bump()
    return {"accepted": True, "case": {"id": after.id, "state": str(after.state), "version": after.version}}
