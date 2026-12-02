"""Astra's four operational screens on HRFlow's operations store: the inbox, the employee review, compare
files (reconciliation sources and matching) and monthly closing.

Every figure and state comes from the store or the services; every write goes through the same service
calls and safeguards as the native screens:

- review decisions: ``ReconcileService.decide`` with the case's current version and the answers of
  :mod:`hrflow.reconcile.answers` (the native review lists the same answers);
- compare files: ``create_reconciliation``, ``register_source`` (hash, import, hash again), ``confirm`` (refused
  while the column check is blocked), ``match`` on a worker, then ``record_match``;
- monthly closing: ``closing.evaluate`` on a worker and ``generate_package`` (refused unless every gate passes;
  the package is written, verified and recorded), plus the recorded-reason exception for open non-critical
  cases (``cases.batch_decide``, which refuses critical cases).

Astra's adapter has no case or operation picker, so this module keeps the review position, the inbox filters
and the open reconciliation and closing. ``read({route: "review", filters: {case}})`` opens a given case.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from hrflow.i18n import finding_message, tr
from hrflow.webhost import contract as K
from hrflow.webhost.contract import ContractError

ROUTES = ("inbox", "review", "compare", "closing")
PAGE = K.PAGE_SIZE
_PERIOD = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
INBOX_DEFAULTS = {
    "inbox.view": "needs_action",
    "inbox.operation": "",
    "inbox.search": "",
    "inbox.critical": "false",
}
RECON_SLOTS_SHOWN = 3  # the two required sources and the first optional one; more appear once used
WAGE_RULE = {"left": "registered_wage", "right": ["basic", "housing"]}  # the native default (Saudi setting)
CLOSING_STAGES = (
    ("files", ("files_present", "import_integrity")),
    ("checks", ("mappings_verified", "processing_current")),
    ("resolve", ("critical_reviewed", "corrections_decided", "outstanding_recorded")),
    ("output", ("record_reconciliation", "output_recheck", "output_schema")),
)


def _text(v: Any, limit: int = 200) -> str:
    if v is None:
        return ""
    if not isinstance(v, str):
        raise ContractError("invalid_field", tr("webhost.bad_field"))
    return v.strip()[:limit]


def _folder_name(path: str) -> str:
    """A folder as the page may show it: its name, never the path."""
    return (path or "").replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


def _user_text(exc: BaseException) -> str:
    return K.engine_text(exc)


class Workflows:
    def __init__(self, api: Any) -> None:
        self.api = api
        self.inbox_filters: dict[str, str] = dict(INBOX_DEFAULTS)
        self.review_op: str | None = None
        self.review_case: str | None = None
        self.review_order: list[str] = []
        self.compare_op: str | None = None
        self.closing_op: str | None = None
        self.reports: dict[str, Any] = {}  # op id -> latest ClosingReport (in memory, like the native screen)
        self.datasets: dict[str, dict[str, Any]] = {}  # op id -> role -> Dataset
        self.load_errors: dict[str, dict[str, str]] = {}
        self.local = dict.fromkeys(ROUTES, 0)
        self._recon: Any = None
        self._ops: Any = None
        from hrflow.webhost.intake import Intake

        self.intake = Intake(self)

    # ------------------------------------------------------------------------------------------ plumbing
    @property
    def store(self) -> Any:
        if self.api.store is None:
            raise ContractError("not_implemented", tr("webhost.not_wired"))
        return self.api.store

    def _settings(self) -> Any:
        from hrflow.utils.settings import load_settings

        return load_settings(self.api.settings_path).validate()

    @property
    def recon(self) -> Any:
        if self._recon is None:
            from hrflow.reconcile.service import ReconcileService

            self._recon = ReconcileService(self.store, self._settings().max_file_bytes)
        return self._recon

    @property
    def ops(self) -> Any:
        if self._ops is None:
            from hrflow.operations.service import OperationService

            self._ops = OperationService(self.store, self._settings().max_file_bytes)
        return self._ops

    def _reviewer(self) -> str:
        return str(self._settings().reviewer_label or "")

    def fingerprint(self) -> str:
        """Changes whenever a case, decision, operation, file or package changes."""
        q = self.store.conn.execute
        parts = [
            list(q("SELECT COUNT(*), COALESCE(MAX(updated_at), '') FROM cases").fetchone()),
            list(q("SELECT COALESCE(MAX(id), 0) FROM decisions").fetchone()),
            list(q("SELECT COUNT(*), COALESCE(MAX(updated_at), '') FROM operations").fetchone()),
            list(q("SELECT COUNT(*) FROM source_files").fetchone()),
            list(q("SELECT COUNT(*) FROM packages").fetchone()),
        ]
        return hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()[:12]

    def revision(self, route: str) -> str:
        return f"{route}:{self.fingerprint()}:{self.local[route]}"

    def bump(self, *routes: str) -> None:
        for r in routes or ROUTES:
            self.local[r] += 1
            self.api.emit({"type": "revision", "route": r, "revision": self.revision(r)})

    def _job(self, scope: str) -> Any:
        return next(
            (
                j
                for j in self.api.jobs.values()
                if j.scope == scope and j.state in ("queued", "running") and not j.superseded
            ),
            None,
        )

    def _busy(self, scope: str) -> None:
        j = self._job(scope)
        raise ContractError("job_active", tr("webhost.job_active_screen", job=tr(f"webhost.job.{j.operation if j else ''}")),
                            retryable=True)  # fmt: skip

    def _job_note(self, scope: str) -> str | None:
        j = self._job(scope)
        if j is None:
            return None
        text = tr(f"webhost.job.{j.operation}")
        if j.fraction is not None:
            text += f" · {round(j.fraction * 100)}%" + (f" · {j.stage}" if j.stage else "")
        return text

    def _load(self, op: Any, scope: str, service: Any, then: Any = None) -> dict[str, Any]:
        """Load an operation's registered files on a worker; changed or missing files are refused."""
        files = self.store.active_files(op.id)

        def job(progress: Any) -> tuple[dict[str, Any], dict[str, str]]:
            loaded: dict[str, Any] = {}
            errors: dict[str, str] = {}
            n = max(len(files), 1)
            for i, (role, sf) in enumerate(files.items()):
                try:
                    loaded[role] = service.load_registered(sf, progress.sub(i / n, (i + 1) / n))
                except Exception as exc:  # each file reports its own problem
                    errors[role] = _user_text(exc)
            return loaded, errors

        def done(result: tuple[dict[str, Any], dict[str, str]]) -> None:
            # loading changes nothing stored: the revision stays, so an action built on the page shown while
            # the files loaded is not refused as stale (the job event says the files are there)
            self.datasets[op.id], self.load_errors[op.id] = result
            if then is not None:
                then()

        return self.api._start_scoped(scope, "loadSources", job, done)

    def _needs_load(self, op: Any) -> bool:
        files = self.store.active_files(op.id)
        have = self.datasets.get(op.id, {})
        errs = self.load_errors.get(op.id, {})
        return any(r not in have and r not in errs for r in files)

    # ------------------------------------------------------------------------------------------ entry
    def read(self, route: str, req: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        """``(data, view)``: typed data for the record, and the view model Astra's screen renders."""
        filters = req.get("filters") or {}
        if not isinstance(filters, dict):
            raise ContractError("invalid_field", tr("webhost.bad_field"), "filters")
        start = K.cursor(req.get("cursor"))
        chosen = K.ident(req["operation"], "operation") if req.get("operation") is not None else None
        if route == "inbox":
            return self._inbox(filters, start)
        if route == "review":
            data, view = self._review(filters, req.get("cursor") is not None, start, chosen)
            data["operations"] = self._operations(("reconcile", "payroll", "attendance"))  # for a picker
            return data, view
        if route == "compare":
            if chosen is not None:
                self.compare_op = self._stored(chosen, ("reconcile",)).id
            return self._compare()
        if chosen is not None:
            from hrflow.operations.model import MONTHLY_KINDS

            self.closing_op = self._stored(chosen, tuple(str(k) for k in MONTHLY_KINDS)).id
        return self._closing()

    def _blocking(self, op: Any) -> dict[str, Any]:
        """The closing's open cases, critical first then largest difference (the dashboard's order), up to 10."""
        from hrflow.operations.summary import summarize

        s = summarize(self.store, op)
        ordered = sorted(
            s.open_cases, key=lambda c: (not c.critical, c.difference is None, -(c.difference or 0))
        )
        return {"total": len(ordered), "critical": sum(1 for c in ordered if c.critical),
                "cases": self.api.priority_items(op, ordered[:10])}  # fmt: skip

    def _stored(self, op_id: str, kinds: tuple[str, ...]) -> Any:
        """A stored operation of one of ``kinds``, refused otherwise."""
        try:
            op = self.store.operation(op_id)
        except Exception as exc:
            raise ContractError("invalid_field", tr("webhost.unknown_operation"), "operation") from exc
        if str(op.kind) not in kinds:
            raise ContractError("invalid_field", tr("webhost.wrong_operation_kind"), "operation")
        return op

    def _operations(self, kinds: tuple[str, ...]) -> list[dict[str, Any]]:
        return [{"id": o.id, "name": o.name, "kind": str(o.kind), "period": o.period, "updated": o.updated_at}
                for o in sorted(self.store.operations(), key=lambda o: o.updated_at, reverse=True)
                if str(o.kind) in kinds]  # fmt: skip

    def act(self, req: dict[str, Any]) -> dict[str, Any]:
        route, op, f = req["route"], req["operation"], req.get("fields") or {}
        aid = K.ident(req["id"], "id") if req.get("id") is not None else ""
        if not isinstance(f, dict):
            raise ContractError("invalid_field", tr("webhost.bad_field"), "fields")
        if req["revision"] != self.revision(route):
            raise ContractError("stale_revision", tr("webhost.stale"), retryable=True)
        handler = {
            ("review", "saveDecision"): self._save_decision,
            ("compare", "configureSource"): self._compare_configure,
            ("compare", "selectFiles"): self._choose_source,
            ("compare", "mapColumns"): self._compare_map,
            ("compare", "runComparison"): self._match,
            ("closing", "configureSource"): self._closing_configure,
            ("closing", "selectFiles"): self._closing_file,
            ("closing", "mapColumns"): self._closing_map,
            ("closing", "runTool"): self._closing_process,
            ("closing", "checkClosing"): self._check_closing,
            ("closing", "closePeriod"): self._close_period,
            ("closing", "saveDecision"): self._record_exceptions,
        }.get((route, op))
        if handler is None:
            raise ContractError("not_permitted", tr("webhost.not_here"), "operation")
        return handler(aid, f)

    # ------------------------------------------------------------------------------------------ inbox
    def _inbox_filters(self, filters: dict[str, Any]) -> dict[str, str]:
        from hrflow.ui.inbox_page import VIEWS

        if not filters:
            return self.inbox_filters  # paging and re-reads keep the filters last applied
        f = dict(INBOX_DEFAULTS)
        for k, v in filters.items():
            if k not in INBOX_DEFAULTS:
                raise ContractError("invalid_field", tr("webhost.bad_field"), k)
            f[k] = _text(v, 120)
        if f["inbox.view"] not in dict(VIEWS):
            raise ContractError("invalid_field", tr("webhost.bad_field"), "inbox.view")
        if f["inbox.critical"] not in ("true", "false"):
            raise ContractError("invalid_field", tr("webhost.bad_field"), "inbox.critical")
        if f["inbox.operation"] and f["inbox.operation"] not in {o.id for o in self.store.operations()}:
            raise ContractError("invalid_field", tr("webhost.unknown_operation"), "inbox.operation")
        self.inbox_filters = f
        return f

    def _inbox(self, filters: dict[str, Any], start: int) -> tuple[dict[str, Any], dict[str, Any]]:
        from hrflow.ui.inbox_page import OPEN_STATES, TABS, VIEWS, case_difference, case_sentence, case_who
        from hrflow.ui.inbox_page import where_label as where

        store = self.store
        f = self._inbox_filters(filters)
        states = dict(VIEWS)[f["inbox.view"]]
        rows, total = store.inbox(states, f["inbox.operation"] or None, f["inbox.search"],
                                  f["inbox.critical"] == "true", start + PAGE)  # fmt: skip
        page = rows[start : start + PAGE]
        views = [*TABS, "deferred"]
        counts = {k: store.inbox(dict(VIEWS).get(k), limit=1)[1] for k in views}
        ops = store.operations()
        fields = [
            {"id": "inbox.view", "label": tr("inbox.filter"), "value": f["inbox.view"],
             "options": [{"id": k, "label": f"{tr(f'inbox.view.{k}')} {counts[k]:,}"} for k in views]},
            {"id": "inbox.operation", "label": tr("inbox.col.operation"), "value": f["inbox.operation"],
             "options": [{"id": "", "label": tr("inbox.all_operations")}] +
                        [{"id": o.id, "label": o.name} for o in ops]},
            {"id": "inbox.search", "label": tr("inbox.search"), "value": f["inbox.search"]},
            {"id": "inbox.critical", "label": tr("inbox.critical_only"), "value": f["inbox.critical"],
             "options": [{"id": "false", "label": tr("common.no")}, {"id": "true", "label": tr("common.yes")}]},
        ]  # fmt: skip
        cols = ("employee", "field", "issue", "difference", "state", "operation", "updated", "case")
        out_rows = []
        for r in page:
            name = r.get("employee_name")
            who = name or (tr("case.employee", ref=r["employee_key"]) if r["employee_key"] else
                           (tr("ops.res.row", row=r["row"]) if r["row"] is not None else "—"))  # fmt: skip
            facts = [{"label": tr("inbox.col.issue"), "value": tr(f"code.{r['code']}")},
                     {"label": tr("inbox.col.state"), "value": tr(f"state.{r['state']}")},
                     {"label": tr("webhost.finding"), "value": case_sentence(r)}]  # fmt: skip
            person = case_who(r)
            if person:
                facts.append({"label": tr("inbox.col.employee"), "value": person})
            facts.append({"label": tr("inbox.col.operation"), "value": r["op_name"]})
            if r["proposed_value"]:
                facts.append({"label": tr("ops.res.proposed"), "value": r["proposed_value"]})
            if r["resolution"]:
                facts.append({"label": tr("rec.col.conclusion"), "value": tr(f"rec.res.{r['resolution']}")})
            if r["exception_reason"]:
                facts.append({"label": tr("inbox.fact.reason_label"), "value": r["exception_reason"]})
            updated = (r["updated_at"] or "").replace("T", " ")[:16]
            facts.append({"label": tr("inbox.col.updated"), "value": updated})
            facts.append({"label": tr("inbox.fact.case_label"), "value": r["id"]})
            if r["critical"] and r["state"] in OPEN_STATES:
                facts.insert(0, {"label": tr("webhost.priority"), "value": tr("case.chip.critical")})
            out_rows.append({"id": r["id"], "employee": who, "field": where(r) or "—",
                             "issue": tr(f"code.{r['code']}"), "difference": case_difference(r) or "—",
                             "state": tr(f"state.{r['state']}"), "operation": r["op_name"], "updated": updated,
                             "case": r["id"], "group": r["task"], "facts": facts})  # fmt: skip
        critical = sum(1 for r in rows if r["critical"] and r["state"] in OPEN_STATES)
        summary = tr("inbox.summary", n=f"{total:,}", critical=critical)
        any_cases = store.inbox(limit=1)[1] > 0
        view: dict[str, Any] = {
            "filters": fields,
            "results": {"title": tr("inbox.title"), "columns": [{"id": c, "label": tr(f"inbox.col.{c}")} for c in cols],
                        "rows": out_rows,
                        "empty": tr("inbox.nothing_here") if any_cases else tr("inbox.empty")},
            "sections": [{"title": tr("inbox.open_decisions", n=f"{counts['needs_action']:,}"), "note": summary}],
            "actions": [],
            "evidence": {},
        }  # fmt: skip
        if start + PAGE < total:
            view["nextCursor"] = str(start + PAGE)
        data = {"filters": f, "total": total, "page": {"start": start, "rows": len(out_rows)},
                "counts": counts, "cases": [r["id"] for r in page],
                "categories": self._inbox_categories(f["inbox.operation"] or None)}  # fmt: skip
        return data, view

    def _inbox_categories(self, op_id: str | None) -> list[dict[str, Any]]:
        """1.4: open cases per kind of check (payroll, attendance, leave, comparison), for the inbox's summary
        line and its group headings; rows carry the same key as ``group``."""
        from collections import Counter

        from hrflow.i18n import has_key
        from hrflow.ui.inbox_page import OPEN_STATES

        open_states = {str(x) for x in OPEN_STATES}
        ops = (
            [self._stored(op_id, ("reconcile", "payroll", "attendance"))]
            if op_id
            else self.store.operations()
        )
        counts = Counter(c.task for o in ops for c in self.store.cases(o.id) if str(c.state) in open_states)
        out = []
        for task, n in counts.most_common():
            key = f"task.{task}" if has_key(f"task.{task}") else f"ops.kind.{task}"
            out.append({"key": task, "label": tr(key) if has_key(key) else str(task), "open": int(n)})
        return out

    # ------------------------------------------------------------------------------------------ review
    def _review_operation(self, case_id: str | None, chosen: str | None = None) -> Any:
        store = self.store
        if case_id:
            try:
                case = store.case(case_id)
            except Exception as exc:
                raise ContractError("invalid_field", tr("webhost.unknown_case"), "case") from exc
            return store.operation(case.operation_id)  # a comparison case or a closing case
        if chosen is not None:
            return self._stored(chosen, ("reconcile", "payroll", "attendance"))
        if self.review_op:
            try:
                return store.operation(self.review_op)
            except Exception:
                self.review_op = None
        recs = [o for o in store.operations() if str(o.kind) == "reconcile"]
        return max(recs, key=lambda o: o.updated_at) if recs else None

    @staticmethod
    def _queue(cases: list[Any]) -> list[Any]:
        from hrflow.operations.model import CaseState

        # as the native review: what waits for acceptance first, cases kept open under review last
        return sorted(
            [c for c in cases if c.outstanding],
            key=lambda c: (c.state != CaseState.PROPOSED, c.state == CaseState.UNDER_REVIEW, not c.critical),
        )

    def _row_summary(self, op: Any, specs: dict[str, Any]) -> Any:
        from hrflow.core.models import ROW_COL

        def summary(role: str, row: int) -> str:
            ds = self.datasets.get(op.id, {}).get(role)
            if ds is None:
                return tr("recon.rev.not_loaded")
            rec = ds.df.filter(ds.df[ROW_COL] == row)
            if rec.height == 0:
                return tr("recon.rev.not_loaded")
            spec = specs.get(role)
            vals: list[str] = []
            if spec is not None:
                for lab, col in ((tr("rec.field.name_short"), spec.fields.get("name")),
                                 (tr("rec.field.department"), spec.fields.get("department")),
                                 (tr("rec.field.job_title"), spec.fields.get("job_title"))):  # fmt: skip
                    if col and col in rec.columns:
                        v = rec[col][0]
                        if v not in (None, ""):
                            vals.append(f"{lab}: {v}")
            return " · ".join(vals) or tr("ops.res.row", row=row)

        return summary

    def _display(self, case: Any, value: Any) -> str:
        from hrflow.reconcile.service import field_kind

        if value is None or value == "":
            return "—"
        if field_kind(case.column) == "amount":
            try:
                return K.amount(Decimal(str(value)))
            except (InvalidOperation, ValueError):
                return str(value)
        return str(value)

    def _review(
        self, filters: dict[str, Any], moved: bool, start: int, chosen: str | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        from hrflow.operations import cases as C
        from hrflow.operations.model import CaseState
        from hrflow.reconcile import answers as A
        from hrflow.reconcile.package import conclusion_label, field_label

        for k in filters:
            if k != "case":
                raise ContractError("invalid_field", tr("webhost.bad_field"), k)
        wanted = filters.get("case")
        if wanted is not None:
            wanted = K.ident(wanted, "case")
        op = self._review_operation(wanted, chosen)
        empty: dict[str, Any] = {"sections": [], "actions": [], "evidence": {}}
        if op is None:
            empty["sections"] = [
                {"title": tr("webhost.review_title"), "note": tr("webhost.no_reconciliation")}
            ]
            return {"operation": None}, empty
        if op.id != self.review_op:
            self.review_op, self.review_case, self.review_order = op.id, None, []
        store = self.store
        monthly = str(op.kind) != "reconcile"
        cases = {c.id: c for c in (self.ops.cases_for(op) if monthly else self.recon.cases_for(op))}
        queue = [c.id for c in self._queue(list(cases.values()))]
        if wanted is not None:
            self.review_case = wanted
        elif moved:
            order = self.review_order or queue
            self.review_case = order[start] if start < len(order) else (queue[0] if queue else None)
        if self.review_case not in cases:
            self.review_case = queue[0] if queue else None
        if self.review_case is None:
            empty["sections"] = [{"title": tr("webhost.review_title"),
                                  "note": tr("webhost.review_done", operation=op.name)}]  # fmt: skip
            return {"operation": {"id": op.id, "name": op.name}, "case": None, "open": 0}, empty
        if self.review_case not in self.review_order:
            self.review_order = [self.review_case, *[i for i in queue if i != self.review_case]]
        case = cases[self.review_case]
        at = self.review_order.index(case.id)
        nxt = next((j for j in range(at + 1, len(self.review_order))
                    if self.review_order[j] in cases and cases[self.review_order[j]].outstanding), None)  # fmt: skip
        if nxt is None and len(queue) > (1 if case.id in queue else 0):
            # the snapshot is used up but cases remain (newly reopened or sorted): start a fresh round
            self.review_order = [case.id, *[i for i in queue if i != case.id]]
            nxt = 1 if len(self.review_order) > 1 else None
        if monthly:  # a payroll or attendance closing case: the native case decisions
            from hrflow.webhost import case_review

            return case_review.view(self, op, case, queue, at, nxt)
        specs = self.recon.specs(op)

        def name(role: str) -> str:
            spec = specs.get(role)
            return spec.name if spec is not None else self.recon.spec(op.id, role).name if role else ""

        names = store.names(op.id)
        who = names.get(case.employee_key or "") or ""
        ref = case.employee_key or (tr("ops.res.row", row=case.row) if case.row is not None else "")
        values = case.params.get("values") if isinstance(case.params.get("values"), dict) else {}
        roles = [r for r in values if r in specs]
        evidence: dict[str, Any] = {}
        sources = []
        for role in roles:
            sf = store.active_file(op.id, role)
            disp = self._display(case, values[role])
            eid = f"source:{role}"
            at_row = (
                (case.params.get("at") or {}).get(role) if isinstance(case.params.get("at"), dict) else None
            )
            facts = [[tr("plate.source"), sf.file_name if sf else "—"]]
            if at_row not in (None, []):
                facts.append([tr("webhost.row_word"), str(at_row[0] if isinstance(at_row, list) else at_row)])
            if specs[role].as_of:
                facts.append([tr("webhost.as_of"), str(specs[role].as_of)])
            evidence[eid] = {"title": name(role), "value": disp, "facts": facts}
            sources.append({"id": role, "label": name(role), "file": sf.file_name if sf else "—", "value": disp,
                            "evidenceId": eid})  # fmt: skip
        answers = A.options(case, specs, name, self._row_summary(op, specs))
        selected = 0
        if len(sources) == 2 and case.proposed_value is not None:
            # after "X is right": X's value is the proposed one; the preview shows it as recorded
            selected = next((i for i, s in enumerate(roles) if str(values[s]) == case.proposed_value), 0)
        review = {"id": case.id, "name": who or ref, "committed": case.state != CaseState.OPEN,
                  "selected": selected, "sources": sources if len(sources) == 2 else []}  # fmt: skip
        params = dict(case.params)
        params.setdefault("field_label", field_label(case.column))
        params.setdefault("source", case.source_label)
        params.setdefault(
            "present_names", ", ".join(name(r) for r in params.get("present", []) if r in specs)
        )
        try:
            sentence = finding_message(case.code, params)
        except (KeyError, IndexError, ValueError):
            sentence = tr(f"code.{case.code}")
        case_section: dict[str, Any] = {"title": A.headline(case, name), "note": sentence}
        if values and len(sources) != 2:
            case_section["table"] = {
                "columns": [{"id": "source", "label": tr("plate.source")}, {"id": "value", "label": tr("webhost.value")}],
                "rows": [{"source": name(r) if r in specs else r, "value": self._display(case, v)} for r, v in values.items()],
            }  # fmt: skip
        state_note = A.question(case)
        if case.state == CaseState.PROPOSED:
            what = case.proposed_value or conclusion_label(case) or ""
            target = name(case.target_role) if case.target_role else ""
            state_note = tr("focus.proposed", what=f"{target}: {what}" if target else what) + " " + state_note
        elif case.resolved:
            done = conclusion_label(case) or tr(f"state.{case.state}")
            state_note = tr("focus.decided", what=done) + " " + state_note
        decision_fields: list[dict[str, Any]] = []
        if answers:
            decision_fields.append({"id": "decision.answer", "label": tr("webhost.answer"), "value": "",
                                    "options": [{"id": "", "label": tr("webhost.choose_answer")}] +
                                               [{"id": a["key"], "label": a["label"]} for a in answers]})  # fmt: skip
            asking = next((a for a in answers if a.get("ask_value")), None)
            if asking is not None:
                decision_fields.append({"id": "decision.value", "label": tr(f"recon.rev.value.{asking['ask_value']}"),
                                        "value": asking.get("value") or ""})  # fmt: skip
            needs = any(C.reason_needed(a["action"], case) for a in answers if a["key"] != "ask")
            label = tr("focus.reason_optional") if not needs else tr("webhost.reason_label")
            decision_fields.append({"id": "decision.reason", "label": label, "value": ""})
        captions = " ".join(f"{a['label']}: {a['caption']}" for a in answers if a.get("caption"))
        sections = [
            case_section,
            {"title": tr("webhost.answer_section"), "note": state_note + ((" " + captions) if captions else ""),
             "fields": decision_fields},
        ]  # fmt: skip
        if case.critical and case.outstanding:
            sections.insert(0, {"title": tr("focus.critical_tag"), "note": tr("webhost.critical_note")})
        view: dict[str, Any] = {
            "review": review,
            "sections": sections,
            "actions": [{"id": "save", "operation": "saveDecision", "label": tr("webhost.save_decision"),
                         "disabled": not answers}],
            "evidence": evidence,
            "workspace": {"name": op.name, "team": tr("ops.kind.reconcile")},
        }  # fmt: skip
        if nxt is not None:
            view["nextCursor"] = str(nxt)
        if at > 0:  # 1.4: the case before this one in the same order (the Previous button)
            view["previousCursor"] = str(at - 1)
        data = {
            "operation": {"id": op.id, "name": op.name},
            "case": {"id": case.id, "code": case.code, "state": str(case.state), "version": case.version,
                     "critical": case.critical, "employee": case.employee_key,
                     "values": {r: K.value(v, "text") for r, v in values.items()},
                     "answers": [{"id": a["key"], "label": a["label"], "caption": a.get("caption", ""),
                                  "requiresReason": C.reason_needed(a["action"], case),
                                  **({"valueKind": a["ask_value"]} if a.get("ask_value") else {})} for a in answers]},
            "open": len(queue),
            "position": at,
        }  # fmt: skip
        return data, view

    def _save_decision(self, _aid: str, f: dict[str, Any]) -> dict[str, Any]:
        from hrflow.operations import cases as C
        from hrflow.operations.store import StaleVersionError
        from hrflow.reconcile import answers as A
        from hrflow.ui.ops_resolve import (
            VALUE_ERRORS,
        )  # the errors the native review shows by the value field

        if not self.review_case or not self.review_op:
            raise ContractError("missing_input", tr("webhost.no_case"), "recordId")
        store = self.store
        op = store.operation(self.review_op)
        case = store.case(self.review_case)
        if str(op.kind) != "reconcile":
            from hrflow.webhost import case_review

            return case_review.save(self, op, case, f)
        specs = self.recon.specs(op)

        def name(role: str) -> str:
            spec = specs.get(role)
            return spec.name if spec is not None else role

        answers = A.options(case, specs, name, self._row_summary(op, specs))
        key = _text(f.get("decision.answer"), 80)
        if not key:
            raise ContractError("invalid_field", tr("focus.choose_first"), "decision.answer")
        o = next((a for a in answers if a["key"] == key), None)
        if o is None:
            raise ContractError("invalid_field", tr("webhost.answer_gone"), "decision.answer", retryable=True)
        kw = dict(o.get("kw", {}))
        if o.get("ask_value"):
            kw["value"] = _text(f.get("decision.value"), 200)
        datasets = self.datasets.get(op.id)
        if o.get("ask_value") == "id" and (datasets is None or self._needs_load(op)):
            # a new identifier is checked against the file (never two employees with one number)
            if self._job("review") is None:
                self._load(op, "review", self.recon)
            raise ContractError(
                "not_permitted", tr("webhost.sources_loading"), "decision.value", retryable=True
            )
        try:
            after = self.recon.decide(case.id, o["action"], case.version, _text(f.get("decision.reason"), 500),
                                      self._reviewer(), datasets=datasets, **kw)  # fmt: skip
        except StaleVersionError as exc:
            raise ContractError("stale_revision", tr("err.ops_stale_case"), retryable=True) from exc
        except C.DecisionError as exc:
            field = ("decision.reason" if exc.key == "err.ops_reason_required" else
                     "decision.value" if o.get("ask_value") and exc.key in VALUE_ERRORS else
                     "decision.answer")  # fmt: skip
            raise ContractError("invalid_field", K.engine_text(exc), field) from exc
        self.bump()
        return {
            "accepted": True,
            "case": {"id": after.id, "state": str(after.state), "version": after.version},
        }

    # ------------------------------------------------------------------------------------------ compare
    def _compare_operation(self) -> Any:
        store = self.store
        if self.compare_op:
            try:
                return store.operation(self.compare_op)
            except Exception:
                self.compare_op = None
        recs = [o for o in store.operations() if str(o.kind) == "reconcile"]
        op = max(recs, key=lambda o: o.updated_at) if recs else None
        self.compare_op = op.id if op is not None else None
        return op

    def _new_comparison_section(self) -> dict[str, Any]:
        today = dt.date.today().replace(day=1)
        last = (today - dt.timedelta(days=1)).strftime("%Y-%m")
        return {"title": tr("recon.new.title"), "note": tr("webhost.new_comparison_note"),
                "fields": [{"id": "compare.period", "label": tr("ops.new.period"), "value": last, "required": True},
                           {"id": "compare.name", "label": tr("webhost.comparison_name"), "value": ""}]}  # fmt: skip

    def _compare(self) -> tuple[dict[str, Any], dict[str, Any]]:
        from hrflow.operations.model import ROLES, OperationKind

        op = self._compare_operation()
        create = {"id": "create", "operation": "configureSource", "label": tr("recon.new.create")}
        if op is None:
            view: dict[str, Any] = {"inputs": [], "status": tr("webhost.no_reconciliation"), "results": None,
                    "sections": [self._new_comparison_section()], "actions": [create], "evidence": {}}  # fmt: skip
            return {"operation": None, "operations": []}, view
        store = self.store
        files = store.active_files(op.id)
        if files and self._needs_load(op) and self._job("compare") is None:
            self._load(
                op, "compare", self.recon
            )  # opening a comparison loads its files, as the native one does
        datasets = self.datasets.get(op.id, {})
        errors = self.load_errors.get(op.id, {})
        specs = self.recon.specs(op)
        roles = [r for r, _l, _q in ROLES[OperationKind.RECONCILE]]
        shown = [r for i, r in enumerate(roles) if i < RECON_SLOTS_SHOWN or r in files]
        first_free = next((r for r in roles if r not in files and r not in shown), None)
        if first_free is not None and all(r in files for r in shown):
            shown.append(first_free)
        inputs: list[dict[str, Any]] = []
        evidence: dict[str, Any] = {}
        actions: list[dict[str, Any]] = []
        sections: list[dict[str, Any]] = []
        confirmed: list[str] = []
        blocked: list[str] = []
        for role in shown:
            spec = specs.get(role) or self.recon.spec(op.id, role)
            sf = files.get(role)
            eid = f"source:{role}"
            inputs.append(
                {"label": spec.name, "name": sf.file_name if sf else tr("webhost.no_file"), "evidenceId": eid}
            )
            facts = [[tr("webhost.slot"), tr(f"recon.slot.{role}")]]
            if sf is not None:
                facts += [[tr("plate.source"), sf.file_name], [tr("webhost.rows"), f"{sf.rows:,}"]]
                if sf.sheet:
                    facts.append([tr("webhost.sheet"), sf.sheet])
            evidence[eid] = {
                "title": spec.name,
                "value": sf.file_name if sf else tr("webhost.no_file"),
                "facts": facts,
            }
            actions.append({"id": f"file:{role}", "operation": "selectFiles",
                            "label": tr("webhost.choose_source_file", source=spec.name)})  # fmt: skip
            q_sections, q_actions = self.intake.sections("compare", op, role, spec.name,
                                                         (sf.path, sf.sheet) if sf else None)  # fmt: skip
            sections += q_sections
            actions += q_actions
            if sf is None:
                continue
            ds = datasets.get(role)
            if role in errors:
                sections.append({"title": spec.name, "note": errors[role]})
                continue
            if ds is None:
                continue
            from hrflow.webhost.sources_form import recon_fields

            sections.append({"title": tr("webhost.columns_of", source=spec.name),
                             "fields": recon_fields(role, spec, list(ds.columns))})  # fmt: skip
            actions.append({"id": f"mapping:{role}", "operation": "mapColumns",
                            "label": tr("webhost.save_columns", source=spec.name)})  # fmt: skip
            rv = self.recon.review(op, role, ds)
            is_confirmed = rv.confirmed_by(store.confirmed_fp(op.id, role))
            issues = " ".join(tr(i.code, **i.params) for i in rv.issues if i.level != "info")[:600]
            if rv.blocked:
                blocked.append(role)
                note = tr("webhost.columns_blocked", source=spec.name) + (f" {issues}" if issues else "")
            elif is_confirmed:
                confirmed.append(role)
                note = tr("webhost.columns_confirmed", source=spec.name)
            else:
                note = tr("webhost.columns_to_confirm", source=spec.name) + (f" {issues}" if issues else "")
                actions.append({"id": f"confirm:{role}", "operation": "mapColumns",
                                "label": tr("webhost.confirm_columns", source=spec.name)})  # fmt: skip
            sections.append({"title": spec.name, "note": note})
        run = store.last_run(op.id, "reconcile")
        current = run is not None and self.recon.run_is_current(op, run)
        job_note = self._job_note("compare")
        ready = len(files) >= 2 and all(r in datasets for r in files) and len(confirmed) == len(files)
        if job_note:
            status = job_note
        elif len(files) < 2:
            status = tr("webhost.need_two_sources", n=len(files))
        elif not all(r in datasets or r in errors for r in files):
            status = tr("webhost.loading_files")
        elif run is None:
            status = tr("recon.match.not_run") + " " + (tr("webhost.ready_to_match") if ready else
                                                        tr("webhost.confirm_first"))  # fmt: skip
        else:
            when = (run.finished_at or run.started_at or "").replace("T", " ")[:16]
            status = tr("webhost.matched_line", when=when, n=f"{run.findings:,}")
            if not current:
                status += " " + tr("recon.match.stale")
        actions.append({"id": "match", "operation": "runComparison", "label": tr("recon.match.run"),
                        "disabled": not ready or job_note is not None})  # fmt: skip
        job = self._job("compare")
        if job is not None and job.cancellable:
            actions.append({"id": "cancel", "operation": "cancelJob", "label": tr("common.cancel")})
        results = None
        if run is not None:
            keys = ("entities", "in_all", "in_some", "single_source", "identity_conflicts", "duplicate_groups",
                    "no_identifier")  # fmt: skip
            stats = run.counts or {}
            open_cases = sum(1 for c in self.recon.cases_for(op) if c.outstanding)
            results = {"title": tr("webhost.match_results"),
                       "columns": [{"id": "measure", "label": tr("webhost.measure")},
                                   {"id": "count", "label": tr("webhost.count")}],
                       "rows": [{"id": f"stat:{k}", "measure": tr(f"rec.stat.{k}"), "count": f"{int(stats[k]):,}"}
                                for k in keys if k in stats] +
                               [{"id": "stat:open", "measure": tr("webhost.open_cases"),
                                 "count": f"{open_cases:,}"}]}  # fmt: skip
        sections.append(self._new_comparison_section())
        actions.append(create)
        view = {"inputs": inputs, "status": status, "results": results, "sections": sections,
                "actions": actions, "evidence": evidence, "period": op.name,
                "workspace": {"name": op.name, "team": tr("ops.kind.reconcile")}}  # fmt: skip
        specs = self.recon.specs(op)
        data = {
            "operation": {"id": op.id, "name": op.name, "period": op.period},
            "operations": self._operations(("reconcile",)),
            # 1.4: each source's name and rows (the match sheet), and how the sources' columns line up
            "sources": [{"role": r, "name": specs[r].name if r in specs else None,
                         "file": files[r].file_name if r in files else None,
                         "rows": K.value(files[r].rows if r in files else None, "int"),
                         "loaded": r in datasets, "confirmed": r in confirmed, "blocked": r in blocked,
                         "error": errors.get(r)} for r in shown],
            "alignment": self._alignment(specs, [r for r in shown if r in specs]),
            "run": {"findings": run.findings, "current": current, "stats": run.counts} if run else None,
        }  # fmt: skip
        return data, view

    @staticmethod
    def _alignment(specs: dict[str, Any], roles: list[str]) -> list[dict[str, Any]]:
        """Every identifier, field and amount at least one source maps: its name and each source's column."""
        from hrflow.reconcile.schema import AMOUNTS, FIELDS, ID_TYPES

        out = []
        for group, keys, prefix in (("ids", ID_TYPES, "rec.id."), ("fields", FIELDS, "rec.field."),
                                    ("amounts", AMOUNTS, "rec.amount.")):  # fmt: skip
            for k in keys:
                cols = {r: (getattr(specs[r], group).get(k) or None) for r in roles}
                if any(cols.values()):
                    out.append({"key": f"{group}.{k}", "label": tr(prefix + k), "matching": group == "ids",
                                "columns": cols})  # fmt: skip
        return out

    def _compare_op_or_refuse(self) -> Any:
        op = self._compare_operation()
        if op is None:
            raise ContractError("missing_input", tr("webhost.no_reconciliation"), "operation")
        return op

    def _compare_configure(self, aid: str, f: dict[str, Any]) -> dict[str, Any]:
        if aid == "create":
            return self._create_comparison(aid, f)
        if aid.startswith(("sheet:", "encoding:")):
            op = self._compare_op_or_refuse()
            role = self._role(aid, aid.split(":", 1)[0] + ":")
            if self._job("compare") is not None:
                self._busy("compare")

            def registered(r: str) -> tuple[str, str | None] | None:
                sf = self.store.active_file(op.id, r)
                return (sf.path, sf.sheet) if sf is not None else None

            return self.intake.answer("compare", op, aid, f, self._source_register(op, role), registered)
        raise ContractError("not_permitted", tr("webhost.not_here"), "id")

    def _compare_map(self, aid: str, f: dict[str, Any]) -> dict[str, Any]:
        if aid.startswith("confirm:"):
            return self._confirm_source(aid, f)
        if aid.startswith("mapping:"):
            from hrflow.webhost.sources_form import recon_spec

            op = self._compare_op_or_refuse()
            role = self._role(aid, "mapping:")
            ds = self.datasets.get(op.id, {}).get(role)
            if ds is None:
                raise ContractError("missing_input", tr("webhost.loading_files"), "id", retryable=True)
            spec = recon_spec(role, self.recon.spec(op.id, role), list(ds.columns), f)
            self.recon.save_spec(op.id, spec, self._reviewer())  # a change withdraws the confirmation
            self.bump()
            return {"accepted": True}
        raise ContractError("not_permitted", tr("webhost.not_here"), "id")

    def _source_register(self, op: Any, role: str) -> Any:
        from hrflow.reconcile.mapping import guess_system

        had_mapping = self.store.mapping(op.id, role) is not None

        def register(req: Any, ds: Any, size: int, sha: str) -> None:
            system = None if had_mapping else guess_system(ds.columns)
            self.recon.register_source(op, role, req, ds, size, sha, self._reviewer(), system, None)
            self.datasets.setdefault(op.id, {})[role] = ds
            self.load_errors.get(op.id, {}).pop(role, None)

        return register

    def _create_comparison(self, _aid: str, f: dict[str, Any]) -> dict[str, Any]:
        from hrflow.ui.ops_page import default_workspace

        period = _text(f.get("compare.period"), 7)
        if not _PERIOD.match(period):
            raise ContractError("invalid_field", tr("webhost.bad_period"), "compare.period")
        name = _text(f.get("compare.name"), 80)
        running = self._job("compare")
        if running is not None:
            if running.operation != "loadSources" or running.worker is None:
                self._busy("compare")
            running.superseded = True
            running.worker.cancel()
        op = self.recon.create_reconciliation(period, default_workspace(), name, {"amount_rules": [dict(WAGE_RULE)]},
                                              self._reviewer())  # fmt: skip
        self.compare_op = op.id
        self.bump()
        return {"accepted": True, "operation": {"id": op.id, "name": op.name}}

    def _role(self, aid: str, prefix: str) -> str:
        from hrflow.operations.model import ROLES, OperationKind

        role = aid[len(prefix) :] if aid.startswith(prefix) else ""
        if role not in [r for r, _l, _q in ROLES[OperationKind.RECONCILE]]:
            raise ContractError("invalid_field", tr("webhost.unknown_slot"), "id")
        return role

    def _choose_source(self, aid: str, _f: dict[str, Any]) -> dict[str, Any]:
        op = self._compare_op_or_refuse()
        role = self._role(aid, "file:")
        if self._job("compare") is not None:
            self._busy("compare")
        spec = self.recon.spec(op.id, role)
        return self.intake.begin("compare", op, role, spec.name, self._source_register(op, role))

    def _confirm_source(self, aid: str, _f: dict[str, Any]) -> dict[str, Any]:
        op = self._compare_op_or_refuse()
        role = self._role(aid, "confirm:")
        ds = self.datasets.get(op.id, {}).get(role)
        if ds is None:
            raise ContractError("missing_input", tr("webhost.loading_files"), "id", retryable=True)
        try:
            self.recon.confirm(op, role, ds, True, self._reviewer())
        except Exception as exc:
            raise ContractError("invalid_field", _user_text(exc), "id") from exc
        self.bump()
        return {"accepted": True}

    def _match(self, _aid: str, _f: dict[str, Any]) -> dict[str, Any]:
        from hrflow.operations.model import now_iso
        from hrflow.operations.names import collect

        op = self._compare_op_or_refuse()
        datasets = dict(self.datasets.get(op.id, {}))
        started = now_iso()

        def job(progress: Any) -> Any:
            return self.recon.match(op, datasets, progress)

        def done(result: Any) -> None:
            self.recon.record_match(op, datasets, result, started)
            if self._settings().remember_names:
                keys = {c.employee_key for c in self.store.cases(op.id) if c.employee_key}
                names = collect(keys, datasets, {r: self.store.mapping(op.id, r) for r in datasets})
                if names:
                    self.store.set_names(op.id, names)
            self.review_op, self.review_case, self.review_order = op.id, None, []
            self.bump()

        return self.api._start_scoped("compare", "runComparison", job, done)

    # ------------------------------------------------------------------------------------------ closing
    def _closing_operation(self) -> Any:
        from hrflow.operations.model import MONTHLY_KINDS

        store = self.store
        if self.closing_op:
            try:
                return store.operation(self.closing_op)
            except Exception:
                self.closing_op = None
        ops = [o for o in store.operations() if o.kind in MONTHLY_KINDS]
        op = max(ops, key=lambda o: o.updated_at) if ops else None
        self.closing_op = op.id if op is not None else None
        return op

    def _check_text(self, op: Any, chk: Any) -> str:
        from hrflow.operations.model import ROLES

        def role_label(role: str) -> str:
            return next((tr(lbl) for r, lbl, _q in ROLES[op.kind] if r == role), role)

        p = chk.params
        if chk.id == "files_present":
            return tr(
                "ops.cl.d.files",
                n=p.get("count", 0),
                missing=", ".join(role_label(r) for r in chk.blockers) or "—",
            )
        if chk.id == "import_integrity":
            if chk.blockers:
                return tr("ops.cl.d.integrity_bad", files=", ".join(role_label(r) for r in chk.blockers))
            return tr("ops.cl.d.integrity_ok")
        if chk.id == "mappings_verified":
            return tr(p["reason"]) if p.get("reason") else tr("ops.cl.d.mapping_ok")
        if chk.id == "processing_current":
            return tr(p["reason"]) if p.get("reason") else tr("ops.cl.d.processed", n=p.get("findings", 0))
        if chk.id == "output_recheck":
            return tr("ops.cl.d.output_recheck", n=p.get("count", 0), m=p.get("ineffective", 0))
        if chk.id in ("critical_reviewed", "corrections_decided", "outstanding_recorded"):
            return tr(f"ops.cl.d.{chk.id}", n=p.get("count", 0))
        if chk.id == "record_reconciliation":
            if "source" in p:
                return tr(
                    "ops.cl.d.records", source=p["source"], output=p["output"], excluded=p.get("excluded", 0)
                )
            return tr("ops.cl.d.after_load")
        if chk.id == "output_schema":
            if "profile" in p:
                name = tr("ops.br.source_layout") if p["profile"] == "source-layout" else p["profile"]
                if chk.status == "pass":
                    return tr("ops.cl.d.schema_ok", profile=name, rows=p.get("rows", 0))
                return tr(
                    "ops.cl.d.schema_bad",
                    profile=name,
                    blocks=p.get("blocks", 0),
                    confirm=p.get("confirm", 0),
                )
            return tr("ops.cl.d.after_load")
        return ""

    def _closing(self) -> tuple[dict[str, Any], dict[str, Any]]:
        from hrflow.operations.model import ClosingState
        from hrflow.webhost import closing_setup

        op = self._closing_operation()
        create = {"id": "create", "operation": "configureSource", "label": tr("ops.new.create")}
        if op is None:
            view: dict[str, Any] = {"status": tr("webhost.no_monthly"), "stages": [], "results": None, "metrics": [],
                    "sections": [closing_setup.new_section()], "actions": [create], "evidence": {}}  # fmt: skip
            return {"operation": None, "operations": []}, view
        svc = self.ops
        if self.store.active_files(op.id) and self._needs_load(op) and self._job("closing") is None:
            self._load(op, "closing", svc)  # opening a closing loads its files, as the native page does
        setup_sections, setup_actions, setup_data = closing_setup.view(self, op)
        report = self.reports.get(op.id)
        if report is not None and report.dependency_fp and report.dependency_fp != svc.dependency_fp(op.id):
            report = None  # something it depends on changed: the old answer is not shown as current
        state = ClosingState(op.closing_state) if op.closing_state else ClosingState.DRAFT
        packages = self.store.packages(op.id)
        latest = packages[0] if packages else None
        closed = state == ClosingState.PREPARED and latest is not None and latest.status == "valid"
        checks = {c.id: c for c in report.checks} if report is not None else {}
        stages: list[dict[str, Any]] = []
        evidence: dict[str, Any] = {}
        seen_current = False
        for key, ids in CLOSING_STAGES:
            group = [checks[i] for i in ids if i in checks]
            if (group and all(c.status in ("pass", "exception", "na") for c in group)) or (
                closed and not checks
            ):
                # a prepared, verified package was written only once every gate passed
                st = "complete"
                detail = tr("ops.status.pass")
            else:
                failing = next((c for c in group if c.status in ("fail", "pending")), None)
                detail = self._check_text(op, failing) if failing is not None else tr("webhost.not_checked")
                st = "pending" if seen_current else "current"
                seen_current = True
            eid = f"stage:{key}"
            word = tr(f"ops.status.{'pass' if st == 'complete' else 'pending'}")
            evidence[eid] = {"title": tr(f"ops.stage.{key}"), "value": word,
                             "facts": [[tr(f"ops.chk.{c.id}"), tr(f"ops.status.{c.status}")] for c in group]}  # fmt: skip
            stages.append({"label": tr(f"ops.stage.{key}"), "detail": detail, "state": st, "evidenceId": eid})
        stages.append({"label": tr("ops.stage.closing"),
                       "detail": tr("ops.state.package_prepared") if closed else tr(f"ops.state.{state}"),
                       "state": "complete" if closed else ("pending" if seen_current else "current")})  # fmt: skip
        job_note = self._job_note("closing")
        if job_note:
            status = job_note
        elif closed and latest is not None:
            status = tr("ops.cl.prepared", folder=_folder_name(latest.folder))
        elif report is None:
            status = tr("webhost.closing_not_checked", operation=op.name)
        elif report.ready:
            status = tr("ops.cl.ready")
        else:
            status = tr("ops.cl.blocked", n=len(report.blockers))
        results = None
        if report is not None:
            results = {"title": tr("ops.cl.checklist"),
                       "columns": [{"id": "check", "label": tr("webhost.check")}, {"id": "result", "label": tr("webhost.result")},
                                   {"id": "detail", "label": tr("webhost.detail")}],
                       "rows": [{"id": f"check:{c.id}", "check": tr(f"ops.chk.{c.id}"), "result": tr(f"ops.status.{c.status}"),
                                 "detail": self._check_text(op, c)}
                                for c in sorted(report.checks, key=lambda c: c.status == "pass")]}  # fmt: skip
        counts = svc.case_counts(op)
        metrics = [{"label": tr("webhost.open_cases"), "value": f"{counts.open:,}"},
                   {"label": tr("webhost.critical_open"), "value": f"{counts.critical_open:,}"},
                   {"label": tr("webhost.proposed_waiting"), "value": f"{counts.proposed:,}"},
                   {"label": tr("webhost.closing_state"), "value": tr(f"ops.state.{state}")}]  # fmt: skip
        if latest is not None:
            metrics.append({"label": tr("ops.cl.packages"), "value": tr(f"ops.cl.pkg_{latest.status}")
                            if latest.status in ("valid", "invalid", "missing", "stale") else latest.status})  # fmt: skip
        sections: list[dict[str, Any]] = list(setup_sections)
        nonc = checks.get("outstanding_recorded")
        actions: list[dict[str, Any]] = [*setup_actions,
                                         {"id": "check", "operation": "checkClosing", "label": tr("ops.cl.evaluate"),
                                          "disabled": job_note is not None}]  # fmt: skip
        if nonc is not None and nonc.status == "fail":
            text = tr("ops.cl.exceptions_text", n=nonc.params.get("count", 0))
            sections.append({"title": tr("ops.cl.exceptions"), "note": text,
                             "fields": [{"id": "closing.exception_reason", "label": tr("ops.cl.exception_reason"), "value": "",
                                         "required": True}]})  # fmt: skip
            actions.append(
                {"id": "exceptions", "operation": "saveDecision", "label": tr("ops.cl.record_exceptions")}
            )
        ready = report is not None and report.ready and job_note is None
        confirm = tr("webhost.close_confirm", operation=op.name, folder=_folder_name(op.workspace))
        actions.append({"id": "close", "operation": "closePeriod", "label": tr("ops.cl.prepare"), "disabled": not ready,
                        "confirm": confirm})  # fmt: skip
        job = self._job("closing")
        if job is not None and job.cancellable:
            actions.append({"id": "cancel", "operation": "cancelJob", "label": tr("common.cancel")})
        sections.append(closing_setup.new_section())
        actions.append(create)
        view = {"status": status, "stages": stages, "results": results, "metrics": metrics, "sections": sections,
                "actions": actions, "evidence": evidence, "closed": closed, "period": op.name,
                "workspace": {"name": op.name, "team": tr(f"ops.kind.{op.kind}")}}  # fmt: skip
        data = {
            "operation": {"id": op.id, "name": op.name, "kind": str(op.kind), "period": op.period,
                          "closingState": str(state)},
            "checks": [{"id": c.id, "status": c.status, "blockers": len(c.blockers)} for c in report.checks]
                      if report is not None else None,
            "ready": bool(report is not None and report.ready),
            "closed": closed,
            # 1.4: how far the period is (complete stages of all stages), and the open cases that block it
            "progress": {"complete": sum(1 for st in stages if st["state"] == "complete"), "total": len(stages)},
            "blocking": self._blocking(op),
            "operations": self._operations(("payroll", "attendance")),
            **setup_data,
        }  # fmt: skip
        return data, view

    def _closing_configure(self, aid: str, f: dict[str, Any]) -> dict[str, Any]:
        from hrflow.webhost import closing_setup

        if aid == "create":
            return closing_setup.create(self, f)
        if aid.startswith(("sheet:", "encoding:")):
            return closing_setup.answer(self, self._closing_op_or_refuse(), aid, f)
        raise ContractError("not_permitted", tr("webhost.not_here"), "id")

    def _closing_file(self, aid: str, _f: dict[str, Any]) -> dict[str, Any]:
        from hrflow.webhost import closing_setup

        return closing_setup.choose(self, self._closing_op_or_refuse(), aid)

    def _closing_map(self, aid: str, f: dict[str, Any]) -> dict[str, Any]:
        from hrflow.webhost import closing_setup

        op = self._closing_op_or_refuse()
        if aid == "confirm:current":
            return closing_setup.confirm_payroll(self, op)
        return closing_setup.save_mapping(self, op, aid, f)

    def _closing_process(self, aid: str, f: dict[str, Any]) -> dict[str, Any]:
        from hrflow.webhost import closing_setup

        if aid != "process":
            raise ContractError("not_permitted", tr("webhost.not_here"), "id")
        return closing_setup.process(self, self._closing_op_or_refuse(), f)

    def _closing_op_or_refuse(self) -> Any:
        op = self._closing_operation()
        if op is None:
            raise ContractError("missing_input", tr("webhost.no_monthly"), "operation")
        return op

    def _check_closing(self, _aid: str, _f: dict[str, Any]) -> dict[str, Any]:
        from hrflow.operations.closing import evaluate

        op = self._closing_op_or_refuse()
        svc = self.ops
        files = self.store.active_files(op.id)

        def job(progress: Any) -> tuple[Any, dict[str, Any], dict[str, str]]:
            loaded = dict(self.datasets.get(op.id, {}))
            errors: dict[str, str] = {}
            missing = [(r, sf) for r, sf in files.items() if r not in loaded]
            n = max(len(missing), 1)
            for i, (role, sf) in enumerate(missing):
                try:
                    loaded[role] = svc.load_registered(sf, progress.sub(i / n * 0.6, (i + 1) / n * 0.6))
                except Exception as exc:  # a changed or missing file is reported by the checks themselves
                    errors[role] = _user_text(exc)
            return evaluate(svc, op, loaded or None), loaded, errors

        def done(result: tuple[Any, dict[str, Any], dict[str, str]]) -> None:
            report, loaded, errors = result
            self.datasets[op.id], self.load_errors[op.id] = loaded, errors
            self.reports[op.id] = report
            svc.refresh_state(op.id, loaded or None)
            self.bump()

        return self.api._start_scoped("closing", "checkClosing", job, done)

    def _close_period(self, _aid: str, _f: dict[str, Any]) -> dict[str, Any]:
        from hrflow.operations.closing import generate_package

        op = self._closing_op_or_refuse()
        svc = self.ops
        report = self.reports.get(op.id)
        if report is None or not report.ready:
            raise ContractError(
                "not_permitted", tr("err.ops_not_ready", count=len(report.blockers) if report else 0)
            )
        datasets = self.datasets.get(op.id, {})
        lang = self.api.preferences()["locale"]
        reviewer = self._reviewer()

        def job(_progress: Any) -> Any:
            # refuses unless every gate still passes (re-evaluated when anything changed since)
            return generate_package(svc, op, datasets, lang, reviewer, report=report)

        def done(_pkg: Any) -> None:
            self.reports.pop(op.id, None)
            svc.refresh_state(op.id, datasets or None)
            self.bump()

        # writing, verifying and recording the package is one step: it is not offered for cancelling
        return self.api._start_scoped("closing", "closePeriod", job, done, cancellable=False)

    def _record_exceptions(self, aid: str, f: dict[str, Any]) -> dict[str, Any]:
        from hrflow.operations import cases as C
        from hrflow.operations.model import Action

        if aid != "exceptions":
            raise ContractError("not_permitted", tr("webhost.not_here"), "operation")
        op = self._closing_op_or_refuse()
        report = self.reports.get(op.id)
        chk = next((c for c in report.checks if c.id == "outstanding_recorded"), None) if report else None
        if chk is None or chk.status != "fail" or not chk.blockers:
            raise ContractError("not_permitted", tr("webhost.nothing_to_record"))
        reason = _text(f.get("closing.exception_reason"), 500)
        try:
            changed, refused = C.batch_decide(
                self.store, list(chk.blockers), Action.EXCEPTION, reason, self._reviewer()
            )
        except C.DecisionError as exc:
            raise ContractError("invalid_field", K.engine_text(exc), "closing.exception_reason") from exc
        self.reports.pop(op.id, None)  # the checks must run again on the recorded state
        self.bump()
        return {"accepted": True, "recorded": changed, "refused": len(refused)}
