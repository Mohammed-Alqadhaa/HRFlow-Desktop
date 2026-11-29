"""The answers a reviewer can give on a reconciliation case, shared by every review screen.

Pure (no widgets): the native one-case-at-a-time review and the web host's review list exactly the same
answers, so they cannot drift apart. The caller says how a source is named and how a duplicate record is
summarised. Each answer is ``{key, label, caption, action, kw, wide?, ask_value?, value?}``; recording it is
``ReconcileService.decide(case.id, action, case.version, reason, entered_by, **kw)`` (plus ``value`` when the
answer asks for one). Nothing is chosen in advance: the reviewer decides, the software does not.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

from hrflow.i18n import tr
from hrflow.operations.model import Action, Case, CaseState, Correction
from hrflow.reconcile.package import field_label
from hrflow.reconcile.service import field_kind

MISMATCH_CODES = {
    "RECON_STATUS_CONFLICT",
    "RECON_STATUS_TIMING",
    "RECON_AMOUNT_MISMATCH",
    "RECON_AMOUNT_RULE_MISMATCH",
    "RECON_DATE_MISMATCH",
    "RECON_TEXT_MISMATCH",
}
EQUIVALENCE_CODES = {"RECON_TEXT_MISMATCH", "RECON_STATUS_CONFLICT"}
VALUE_CODES = MISMATCH_CODES - {"RECON_AMOUNT_RULE_MISMATCH", "RECON_STATUS_TIMING"}

Name = Callable[[str], str]


def next_caption(case: Case, specs: dict[str, Any], name: Name) -> str:
    """What happens after a proposed correction is accepted (who has to act)."""
    if case.resolution in ("add_to_source", "remove_from_sources", "link", "separate"):
        return tr(f"recon.rev.next.{case.resolution}", source=name(case.role))
    target = case.target_role or case.role
    if target in specs:
        return tr(f"recon.rev.next.{specs[target].owner}", source=specs[target].name)
    return ""


def headline(case: Case, name: Name) -> str:
    if case.code == "RECON_AMOUNT_MISMATCH":
        return tr(
            "focus.head.amount", field=field_label(case.column), difference=case.params.get("difference", "")
        )
    if case.code in VALUE_CODES:
        return tr("focus.head.differs", field=field_label(case.column))
    if case.code == "RECON_NOT_IN_SOURCE":
        return tr("focus.head.missing", source=name(case.role))
    if case.code == "RECON_IDENTITY_CONFLICT":
        return tr("focus.head.identity")
    return tr(f"code.{case.code}")


def question(case: Case) -> str:
    if case.state == CaseState.PROPOSED:
        return tr("focus.ask.accept")
    if case.resolved:
        return tr("focus.ask.decided")
    if case.code in VALUE_CODES:
        return tr("focus.ask.which")
    if case.code == "RECON_IDENTITY_CONFLICT":
        return tr("focus.ask.same_person")
    if case.code == "RECON_DUPLICATE_ID":
        return tr("ops.res.keep_which")
    return tr("focus.ask.what")


def options(
    case: Case, specs: dict[str, Any], name: Name, row_summary: Callable[[str, int], str]
) -> list[dict[str, Any]]:
    """The answers for a case in its current state (empty for a closed case)."""
    if case.state == CaseState.CLOSED:
        return []
    ask = {
        "key": "ask",
        "label": tr("focus.opt.ask"),
        "caption": tr("focus.cap.ask"),
        "action": Action.REVIEW,
    }
    if case.state == CaseState.PROPOSED:
        return [
            {
                "key": "accept",
                "label": tr("focus.opt.accept"),
                "caption": next_caption(case, specs, name),
                "action": Action.ACCEPT,
                "wide": True,
            },
            {
                "key": "reject",
                "label": tr("focus.opt.reject"),
                "caption": tr("focus.cap.reject"),
                "action": Action.REJECT,
            },
            ask,
        ]
    if case.resolved:
        return [
            {
                "key": "reopen",
                "label": tr("focus.opt.reopen"),
                "caption": tr("focus.cap.reopen"),
                "action": Action.REOPEN,
            }
        ]
    out: list[dict[str, Any]] = []
    values = case.params.get("values") if isinstance(case.params.get("values"), dict) else None
    if case.code in VALUE_CODES and values:
        roles = [r for r in values if r in specs]
        kind = field_kind(case.column) or "text"
        if len(roles) == 2:
            for right, other in ((roles[0], roles[1]), (roles[1], roles[0])):
                out.append(
                    {
                        "key": f"right:{right}",
                        "label": tr("focus.opt.fix", source=name(other)),
                        "caption": tr(f"recon.rev.next.{specs[other].owner}", source=name(other)),
                        "action": Action.PROPOSE,
                        "kw": {"target_role": other, "value": str(values[right])},
                        "wide": True,
                    }
                )
        else:
            for target in roles:
                others = Counter(str(v) for r, v in values.items() if r != target and v is not None)
                out.append(
                    {
                        "key": f"change:{target}",
                        "label": tr("focus.opt.change", source=name(target), value=values[target]),
                        "caption": tr(f"recon.rev.next.{specs[target].owner}", source=name(target)),
                        "action": Action.PROPOSE,
                        "kw": {"target_role": target},
                        "ask_value": kind,
                        "value": others.most_common(1)[0][0] if others else "",
                        "wide": True,
                    }
                )
        out.append(
            {
                "key": "both",
                "label": tr("focus.opt.both"),
                "caption": tr("focus.cap.both"),
                "action": Action.CONFIRM,
                "kw": {"resolution": "both_valid"},
            }
        )
    elif case.code == "RECON_NOT_IN_SOURCE":
        out.append(
            {
                "key": "add",
                "label": tr("recon.rev.opt.add_to_source", source=name(case.role)),
                "caption": tr("recon.rev.next.add_to_source", source=name(case.role)),
                "action": Action.PROPOSE,
                "kw": {"resolution": "add_to_source"},
                "wide": True,
            }
        )
        out.append(
            {
                "key": "remove",
                "label": tr("recon.rev.opt.remove_from_sources"),
                "caption": tr("recon.rev.next.remove_from_sources"),
                "action": Action.PROPOSE,
                "kw": {"resolution": "remove_from_sources"},
            }
        )
        out.append(
            {
                "key": "expected",
                "label": tr("focus.opt.expected"),
                "caption": tr("focus.cap.expected"),
                "action": Action.CONFIRM,
                "kw": {"resolution": "expected"},
            }
        )
    elif case.code == "RECON_IDENTITY_CONFLICT":
        if case.params.get("linkable"):
            out.append(
                {
                    "key": "link",
                    "label": tr("recon.rev.opt.link"),
                    "caption": tr("recon.rev.next.link"),
                    "action": Action.PROPOSE,
                    "kw": {"resolution": "link"},
                    "wide": True,
                }
            )
        out.append(
            {
                "key": "separate",
                "label": tr("recon.rev.opt.separate"),
                "caption": tr("recon.rev.next.separate"),
                "action": Action.PROPOSE,
                "kw": {"resolution": "separate"},
                "wide": True,
            }
        )
    elif case.correction == Correction.RETAIN:
        owner = specs[case.role].owner if case.role in specs else "internal"
        for r in case.rows:
            out.append(
                {
                    "key": f"keep:{r}",
                    "label": tr("focus.opt.keep", row=r, summary=row_summary(case.role, r)),
                    "caption": tr(f"recon.rev.next.{owner}", source=name(case.role)),
                    "action": Action.PROPOSE,
                    "kw": {"retain_row": r},
                    "wide": True,
                }
            )
    elif case.code == "RECON_MISSING_IDENTIFIER":
        owner = specs[case.role].owner if case.role in specs else "internal"
        out.append(
            {
                "key": "set",
                "label": tr("focus.opt.set_id"),
                "caption": tr(f"recon.rev.next.{owner}", source=name(case.role)),
                "action": Action.PROPOSE,
                "kw": {},
                "ask_value": "id",
                "wide": True,
            }
        )
    else:
        if case.code == "RECON_AMOUNT_RULE_MISMATCH":
            # the reviewer may say which source must be corrected; HRFlow never decides it (P-15)
            named: list[str] = []
            for entry in case.params.get("entries") or []:
                if entry and entry[0] in specs and entry[0] not in named:
                    named.append(entry[0])
            for role in named:
                out.append(
                    {
                        "key": f"needs:{role}",
                        "label": tr("focus.opt.needs_correction", source=name(role)),
                        "caption": tr("focus.cap.needs_correction", source=name(role)),
                        "action": Action.CONFIRM,
                        "kw": {"resolution": "source_needs_correction", "target_role": role},
                        "wide": True,
                    }
                )
        out.append(
            {
                "key": "fine",
                "label": tr("focus.opt.fine"),
                "caption": tr("focus.cap.fine"),
                "action": Action.CONFIRM,
                "kw": {"resolution": "no_change"},
            }
        )
    out.append(ask)
    return out
