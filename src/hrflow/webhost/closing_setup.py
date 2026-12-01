"""Monthly closing set-up on the closing screen, as the native Monthly Operations page does it.

Create a closing (payroll or attendance, the month, an optional name; HRFlow's default operations folder),
take in its files (``intake``: the file dialog, the sheet, the encoding question, the import job; the
service registers the file and the suggested columns are saved, as the native file cards do), edit the
columns of each file, confirm the payroll column check, then run the checks with the closing's settings
(``compute_all`` on a worker, ``record_run`` after) which turns findings into cases. The closing checklist
and the package stay in ``workflow``.
"""

from __future__ import annotations

import re
from typing import Any

from hrflow.i18n import tr
from hrflow.webhost.contract import ContractError

_PERIOD = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _role_label(op: Any, role: str) -> str:
    from hrflow.operations.model import ROLES

    return next((tr(lbl) for r, lbl, _q in ROLES[op.kind] if r == role), role)


def new_section() -> dict[str, Any]:
    import datetime as dt

    last = (dt.date.today().replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    return {"title": tr("ops.new.title"), "note": tr("webhost.new_closing_note"),
            "fields": [{"id": "closing.kind", "label": tr("ops.new.kind"), "value": "payroll",
                        "options": [{"id": k, "label": tr(f"ops.kind.{k}")} for k in ("payroll", "attendance")]},
                       {"id": "closing.period", "label": tr("ops.new.period"), "value": last, "required": True},
                       {"id": "closing.name", "label": tr("ops.new.name"), "value": ""}]}  # fmt: skip


def create(flow: Any, f: dict[str, Any]) -> dict[str, Any]:
    from hrflow.ui.ops_page import default_workspace

    kind = f.get("closing.kind")
    if kind not in ("payroll", "attendance"):
        raise ContractError("invalid_field", tr("webhost.bad_field"), "closing.kind")
    period = f.get("closing.period")
    if not isinstance(period, str) or not _PERIOD.match(period.strip()):
        raise ContractError("invalid_field", tr("webhost.bad_period"), "closing.period")
    name = f.get("closing.name") or ""
    if not isinstance(name, str):
        raise ContractError("invalid_field", tr("webhost.bad_field"), "closing.name")
    op = flow.ops.create(kind, period.strip(), default_workspace(), name.strip()[:80], {}, flow._reviewer())
    flow.closing_op = op.id
    flow.reports.pop(op.id, None)
    flow.bump()
    return {"accepted": True, "operation": {"id": op.id, "name": op.name}}


def _register(flow: Any, op: Any, role: str) -> Any:
    def register(req: Any, ds: Any, size: int, sha: str) -> None:
        svc = flow.ops
        svc.register(op, role, req, ds, size, sha, flow._reviewer())
        if flow.store.mapping(op.id, role) is None:  # first file of this role: the suggested columns
            flow.store.save_mapping(op.id, role, svc.suggest(op, role, ds), None, flow._reviewer())
        flow.datasets.setdefault(op.id, {})[role] = ds
        flow.load_errors.get(op.id, {}).pop(role, None)
        flow.reports.pop(op.id, None)

    return register


def roles(op: Any) -> list[tuple[str, bool]]:
    from hrflow.operations.model import ROLES

    return [(r, req) for r, _l, req in ROLES[op.kind]]


def role_of(op: Any, aid: str, prefix: str) -> str:
    role = aid[len(prefix) :] if aid.startswith(prefix) else ""
    if role not in [r for r, _q in roles(op)]:
        raise ContractError("invalid_field", tr("webhost.unknown_slot"), "id")
    return role


def choose(flow: Any, op: Any, aid: str) -> dict[str, Any]:
    role = role_of(op, aid, "file:")
    if flow._job("closing") is not None:
        flow._busy("closing")
    return flow.intake.begin("closing", op, role, _role_label(op, role), _register(flow, op, role))


def answer(flow: Any, op: Any, aid: str, f: dict[str, Any]) -> dict[str, Any]:
    role = role_of(op, aid, aid.split(":", 1)[0] + ":")
    if flow._job("closing") is not None:
        flow._busy("closing")

    def registered(r: str) -> tuple[str, str | None] | None:
        sf = flow.store.active_file(op.id, r)
        return (sf.path, sf.sheet) if sf is not None else None

    return flow.intake.answer("closing", op, aid, f, _register(flow, op, role), registered)


def save_mapping(flow: Any, op: Any, aid: str, f: dict[str, Any]) -> dict[str, Any]:
    from hrflow.webhost.sources_form import closing_mapping

    role = role_of(op, aid, "mapping:")
    ds = flow.datasets.get(op.id, {}).get(role)
    if ds is None:
        raise ContractError("missing_input", tr("webhost.loading_files"), "id", retryable=True)
    current = flow.store.mapping(op.id, role) or {}
    new = closing_mapping(flow.ops, op, role, current, list(ds.columns), f)
    if new != current:  # any change is reviewed again (the payroll column check asks once more)
        flow.store.save_mapping(op.id, role, new, None, flow._reviewer())
        flow.ops.refresh_state(op.id, flow.datasets.get(op.id) or None)
        flow.reports.pop(op.id, None)
    flow.bump()
    return {"accepted": True}


def confirm_payroll(flow: Any, op: Any) -> dict[str, Any]:
    datasets = flow.datasets.get(op.id, {})
    if "current" not in datasets:
        raise ContractError("missing_input", tr("webhost.loading_files"), "id", retryable=True)
    review = flow.ops.mapping_review(op, datasets, flow.store.mappings(op.id))
    if review is None or review.blocked:
        raise ContractError("not_permitted", tr("ops.chk.map_blocked"), "id")
    m = flow.store.mapping(op.id, "current") or {}
    flow.store.save_mapping(op.id, "current", m, review.fingerprint, flow._reviewer())
    flow.ops.refresh_state(op.id, datasets)
    flow.reports.pop(op.id, None)
    flow.bump()
    return {"accepted": True}


def option_specs(flow: Any, op: Any) -> list[Any]:
    from hrflow.app.tasks import TASKS
    from hrflow.operations.service import OPTION_IDS

    spec = TASKS[flow.ops.task(op)]
    return [o for o in spec.options if o.id in OPTION_IDS[op.kind]]


def process(flow: Any, op: Any, f: dict[str, Any]) -> dict[str, Any]:
    """Run the checks: the closing's settings saved first, then the engine on a worker."""
    from hrflow.operations.names import collect
    from hrflow.webhost.api import _parse_option

    svc = flow.ops
    missing = svc.required_missing(op)
    if missing:
        raise ContractError(
            "missing_input", tr("ops.chk.need_files", files=", ".join(_role_label(op, r) for r in missing))
        )
    datasets = dict(flow.datasets.get(op.id, {}))
    if any(r not in datasets for r in flow.store.active_files(op.id)):
        raise ContractError("missing_input", tr("ops.chk.files_not_loaded"), retryable=True)
    values = {}
    for o in option_specs(flow, op):
        if f"opt.{o.id}" in f:
            values[o.id] = _parse_option(o, f[f"opt.{o.id}"])
    keep = {k: v for k, v in (op.options or {}).items() if k.startswith("_")}
    flow.store.set_options(op.id, {**(op.options or {}), **values, **keep}, flow._reviewer())
    op = flow.store.operation(op.id)
    started = svc.stamp()

    def job(progress: Any) -> Any:
        return svc.compute_all(op, datasets, progress)

    def done(result: Any) -> None:
        svc.record_run(op, datasets, result, started)
        if flow._settings().remember_names:
            keys = {c.employee_key for c in flow.store.cases(op.id) if c.employee_key}
            names = collect(keys, datasets, {r: flow.store.mapping(op.id, r) for r in datasets})
            if names:
                flow.store.set_names(op.id, names)
        flow.reports.pop(op.id, None)
        flow.bump()

    return flow.api._start_scoped("closing", "runTool", job, done)


def view(flow: Any, op: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """The set-up sections and actions for one closing, and its data."""
    from hrflow.webhost.present import option_field
    from hrflow.webhost.sources_form import closing_fields

    svc = flow.ops
    store = flow.store
    files = store.active_files(op.id)
    states = svc.file_states(op)
    datasets = flow.datasets.get(op.id, {})
    errors = flow.load_errors.get(op.id, {})
    sections: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    file_rows = []
    for role, required in roles(op):
        label = _role_label(op, role)
        sf = files.get(role)
        state = states[role].status
        file_rows.append({"id": f"file:{role}", "file": label,
                          "name": sf.file_name if sf else tr("webhost.no_file"),
                          "rows": f"{sf.rows:,}" if sf else "—",
                          "state": tr(f"ops.files.st.{state}") if sf else
                                   tr("webhost.required") if required else tr("webhost.optional")})  # fmt: skip
        actions.append(
            {
                "id": f"file:{role}",
                "operation": "selectFiles",
                "label": tr("webhost.choose_source_file", source=label),
            }
        )
        q_sections, q_actions = flow.intake.sections(
            "closing", op, role, label, (sf.path, sf.sheet) if sf else None
        )
        sections += q_sections
        actions += q_actions
        if role in errors:
            sections.append({"title": label, "note": errors[role]})
        ds = datasets.get(role)
        if sf is not None and ds is not None:
            mapping = store.mapping(op.id, role) or {}
            fields = closing_fields(svc, op, role, mapping, list(ds.columns))
            if fields:
                sections.append({"title": tr("webhost.columns_of", source=label), "fields": fields})
                actions.append(
                    {
                        "id": f"mapping:{role}",
                        "operation": "mapColumns",
                        "label": tr("webhost.save_columns", source=label),
                    }
                )
    sections.insert(0, {"title": tr("ops.stage.files"),
                        "table": {"columns": [{"id": c, "label": tr(f"webhost.files.{c}")}
                                              for c in ("file", "name", "rows", "state")],
                                  "rows": file_rows}})  # fmt: skip
    review_data = None
    if str(op.kind) == "payroll" and "current" in datasets:
        review = svc.mapping_review(op, datasets, store.mappings(op.id))
        if review is not None:
            confirmed = review.confirmed_by(store.confirmed_fp(op.id, "current"))
            issues = " ".join(i.message() for i in review.issues)
            note = (tr("ops.chk.map_blocked") if review.blocked else
                    tr("webhost.payroll_confirmed") if confirmed or not review.needs_confirmation else
                    tr("ops.chk.map_unconfirmed")) + (f" {issues}" if issues else "")  # fmt: skip
            sections.append({"title": tr("webhost.payroll_check"), "note": note,
                             "table": {"columns": [{"id": "label", "label": tr("webhost.fact")},
                                                   {"id": "text", "label": tr("webhost.value")}],
                                       "rows": [{"label": tr(k), "text": t} for k, t in review.summary]}})  # fmt: skip
            if review.needs_confirmation and not review.blocked and not confirmed:
                actions.append(
                    {
                        "id": "confirm:current",
                        "operation": "mapColumns",
                        "label": tr("webhost.confirm_payroll"),
                    }
                )
            review_data = {"fingerprint": review.fingerprint, "needsConfirmation": review.needs_confirmation,
                           "blocked": review.blocked, "confirmed": confirmed}  # fmt: skip
    opts = option_specs(flow, op)
    if opts:
        sections.append({"title": tr("ops.chk.policy"),
                         "note": tr("ops.chk.period", start=op.period_start, end=op.period_end),
                         "fields": [option_field(o, (op.options or {}).get(o.id, o.default)) for o in opts]})  # fmt: skip
    run = store.last_run(op.id, svc.task(op))
    busy = flow._job("closing") is not None
    ready = not svc.required_missing(op) and all(r in datasets for r in files) and not busy
    actions.append(
        {"id": "process", "operation": "runTool", "label": tr("ops.chk.run"), "disabled": not ready}
    )
    data = {
        "files": [{"role": r, "file": files[r].file_name if r in files else None, "state": states[r].status,
                   "loaded": r in datasets, "error": errors.get(r)} for r, _q in roles(op)],
        "mappingReview": review_data,
        "run": {"findings": run.findings, "at": run.finished_at or run.started_at,
                "current": svc.run_is_current(op, run)} if run else None,
    }  # fmt: skip
    return sections, actions, data
