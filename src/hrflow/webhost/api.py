"""The transport-neutral host API behind Astra's frontend: ``read`` and ``act`` on the real HRFlow engine.

``HostApi`` is what the QWebChannel object (``channel.py``) calls with the frontend's JSON. It owns:

- the opaque file tokens (the frontend never sees or sends a path; files come only from the host's own
  native picker),
- the tool desks (files, column mapping, options, the last result) and their revisions,
- jobs on the existing worker pool (``hrflow.ui.workers``) with real engine progress and cancellation,
- the views the frontend reads (tool list, desk, result pages, evidence, dashboard, preferences).

Every value comes from the engine's result (``TaskResult``), the operations store (``summarize``) or the
saved settings. Requests are validated in ``contract`` before anything runs. Not wired in this build
(declared in the contract, answered with ``not_implemented``): comparison, closing and review decisions.
"""

from __future__ import annotations

import itertools
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hrflow.app.tasks import TASKS, TaskInputs, run_task, suggest_mapping
from hrflow.core.errors import HRFlowError
from hrflow.core.models import ROW_COL, Dataset, Severity, TaskResult
from hrflow.i18n import finding_message, tr
from hrflow.webhost import contract as K
from hrflow.webhost import workflow as W
from hrflow.webhost.contract import ContractError, value

Picker = Callable[[str, bool], list[str]]  # (slot label, multiple) -> chosen paths ([] = cancelled)
Saver = Callable[[str, str], str | None]  # (suggested file name, extension) -> chosen path or None
Emit = Callable[[dict[str, Any]], None]

# the result table each desk shows first (one definition, shared with the native desk)
PROOF: dict[str, str | None] = {
    "inspect": "out.column_profile",
    "validate": None,
    "clean": "out.changes",
    "compare": "out.cell_changes",
    "monthly": "out.monthly_changes",
    "merge": "out.merged_data",
    "attendance": None,
    "leave": "out.attendance_during_leave",
    "payroll": "out.period_changes",
    "contracts": "out.contract_expiry",
    "documents": "out.document_expiry",
    "department": "out.group_summary",
}
# value kinds of known engine report columns (everything else is text as written)
KINDS: dict[str, str] = {
    "previous": "money", "current": "money", "difference": "money", "previous_total": "money",
    "current_total": "money", "change_pct": "percent", "days_remaining": "int", "records": "int",
    "rows": "int", "missing": "int", "filled": "int", "unique": "int", "invalid": "int",
    "contract_start": "date", "contract_end": "date", "expiry_date": "date", "date": "date",
    "leave_start": "date", "leave_end": "date", "start": "date", "end": "date",
}  # fmt: skip
MONEY_TOOLS = {"payroll"}  # amounts in SAR; other tools show values exactly as the files hold them


@dataclass
class FileRef:
    token: str
    path: str
    name: str


@dataclass
class Desk:
    tool: str
    revision: int = 0
    files: dict[str, list[str]] = field(default_factory=dict)  # slot -> tokens
    datasets: dict[str, list[Dataset]] = field(default_factory=dict)
    mapping: dict[str, dict[str, Any]] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)
    result: TaskResult | None = None
    run_id: int = 0
    exported: str = ""
    export_view: dict[str, Any] | None = None


@dataclass
class Job:
    id: str
    operation: str
    scope: str
    state: str = "queued"
    fraction: float | None = None
    stage: str = ""
    error: dict[str, Any] | None = None
    cancellable: bool = True
    superseded: bool = False  # stopped because the screen moved on: never blocks it, result discarded
    written: bool = (
        False  # the job's result was committed (e.g. the export file replaced) before a late cancel
    )
    worker: Any = None

    def to_json(self) -> dict[str, Any]:
        route, _, tool = self.scope.partition(":")  # "tools:payroll" -> tools/payroll; "compare" -> compare
        out: dict[str, Any] = {"id": self.id, "operation": self.operation, "state": self.state,
                               "cancellable": self.cancellable and self.state in ("queued", "running"),
                               "scope": self.scope, "route": route, "tool": tool or None}  # fmt: skip
        if self.written:  # the file exists even though a cancel arrived after it was written
            out["lateCancel"] = True
        if self.fraction is not None:  # engine-reported progress only; absent when the engine reports none
            out["progress"] = {"fraction": round(self.fraction, 3), "stage": self.stage}
        if self.error:
            out["error"] = self.error
        return out


PRIORITIES_SHOWN = 10  # open cases listed on the dashboard (the total is sent beside them)
ACTIVITY_SHOWN = 12  # activity entries on the dashboard


class HostApi:
    def __init__(
        self,
        picker: Picker,
        saver: Saver,
        emit: Emit | None = None,
        store: Any = None,
        settings_path: Path | None = None,
    ) -> None:
        self.picker, self.saver = picker, saver
        self.emit = emit or (lambda _e: None)
        self.store = store
        self.settings_path = settings_path
        self.files: dict[str, FileRef] = {}
        self.desks: dict[str, Desk] = {t: Desk(t) for t in K.TOOLS}
        self.jobs: dict[str, Job] = {}
        self._ids = itertools.count(1)
        self._closed = False
        self._lock = threading.Lock()
        self.flow = W.Workflows(self)

    # ---------------------------------------------------------------------------------------- entry points
    def _sync_language(self) -> None:
        """Answers are written in the user's saved language (English or Arabic), like the native app."""
        from hrflow.i18n import set_language

        set_language(self.preferences()["locale"])

    def read(self, req: dict[str, Any]) -> dict[str, Any]:
        K.envelope(req, mutation=False)
        self._sync_language()
        route, tool = req["route"], req.get("tool")
        start = K.cursor(req.get("cursor"))
        if route == "tools":
            data = self._desk_view(tool, start) if tool else self._tool_list()
            rev = f"tools:{tool}:{self.desks[tool].revision}" if tool else "tools:0"
        elif route == "dashboard":
            op_id = req.get("operation")
            data = self._dashboard(K.ident(op_id, "operation") if op_id is not None else None)
            rev = f"dashboard:{self._store_revision()}"
        elif route == "settings":
            data, rev = {"preferences": self.preferences()}, "settings:0"
        elif route in W.ROUTES:
            data, view = self.flow.read(route, req)
            rev = self.flow.revision(route)
        else:
            raise ContractError("not_implemented", tr("webhost.not_wired"))
        out: dict[str, Any] = {"version": K.CONTRACT_VERSION, "contract": K.CONTRACT_REVISION,
               "contractRevision": K.CONTRACT_ADDITIONS, "revision": rev, "preferences": self.preferences(), "data": data,
               "jobs": [j.to_json() for j in self.jobs.values() if j.state in ("queued", "running")]}  # fmt: skip
        from hrflow.webhost import present

        if route == "tools" and tool:
            out.update(present.desk_model(self, tool, start))
        elif route == "dashboard":
            out.update(present.dashboard_model(data, out["preferences"]))
        elif route == "settings":
            out.update(present.settings_model())
        elif route in W.ROUTES:
            out.update(view)
        out["preferences"] = {**out["preferences"]}
        out["nav"] = {"inbox": self._open_total()}  # 1.4: the rail's inbox count, on every screen
        return out

    def _open_total(self) -> int:
        """Cases waiting for a decision across every job (the native inbox's count); cached per store state."""
        if self.store is None:
            return 0
        from hrflow.operations.model import OUTSTANDING

        rev = self._store_revision()
        if getattr(self, "_open_cache", (None, 0))[0] != rev:
            n = sum(
                1 for o in self.store.operations() for c in self.store.cases(o.id) if c.state in OUTSTANDING
            )
            self._open_cache = (rev, n)
        return self._open_cache[1]

    def act(self, req: dict[str, Any]) -> dict[str, Any]:
        K.envelope(req, mutation=True)
        self._sync_language()
        if self._closed:
            raise ContractError("not_permitted", tr("webhost.closing"))
        op, f = req["operation"], req.get("fields", {})
        if op == "savePreferences":
            return self._save_preferences(f)
        if op == "cancelJob":
            job = f.get("job") or (f"tools:{req['tool']}" if req.get("tool") else req["route"])
            return self._cancel(K.ident(job, "job"))
        if req["route"] in W.ROUTES:
            return self.flow.act(req)
        if req["route"] != "tools" or not req.get("tool"):
            raise ContractError("not_implemented", tr("webhost.not_wired"))
        desk = self.desks[req["tool"]]
        if (
            op not in ("getEvidence", "prepareExport")
            and req["revision"] != f"tools:{desk.tool}:{desk.revision}"
        ):
            raise ContractError("stale_revision", tr("webhost.stale"), retryable=True)
        f = adapt_fields(desk, op, f)
        handler = {
            "selectFiles": self._select_files,
            "configureSource": self._configure,
            "mapColumns": self._map,
            "runTool": self._run,
            "getEvidence": self._evidence,
            "prepareExport": self._prepare_export,
            "exportFile": self._export,
        }.get(op)
        if handler is None:
            raise ContractError("not_permitted", tr("webhost.not_here"), "operation")
        return handler(desk, f)

    def shutdown(self) -> None:
        """The window is closing: cancel running jobs; late worker callbacks are ignored from now on."""
        self._closed = True
        for j in self.jobs.values():
            if j.worker is not None and j.state in ("queued", "running"):
                j.worker.cancel()

    # ---------------------------------------------------------------------------------------- views
    def _tool_list(self) -> dict[str, Any]:
        return {"tools": [{"id": t, "title": tr(TASKS[t].title), "description": tr(TASKS[t].description),
                           "hasResult": self.desks[t].result is not None} for t in K.TOOLS]}  # fmt: skip

    def _desk_view(self, tool: str, start: int) -> dict[str, Any]:
        spec, desk = TASKS[tool], self.desks[tool]
        slots = []
        for s in spec.slots:
            dss = desk.datasets.get(s.id) or []
            cols = dss[0].columns if dss else []
            mapping = desk.mapping.get(s.id, {})
            slots.append({
                "id": s.id, "label": tr(s.label), "required": s.required, "multiple": s.multiple,
                "files": [self._file_json(t, d) for t, d in zip(desk.files.get(s.id, []), dss, strict=False)],
                "roles": [{"id": r.id, "label": tr(r.label), "required": r.required, "multi": r.multi,
                           "value": mapping.get(r.id), "columns": cols} for r in s.roles],
            })  # fmt: skip
        options = [{"id": o.id, "label": tr(o.label), "kind": o.kind,
                    "value": desk.options.get(o.id, o.default),
                    "choices": [{"id": c[0], "label": tr(c[1])} for c in (o.choices or [])]}
                   for o in spec.options]  # fmt: skip
        out: dict[str, Any] = {"tool": {"id": tool, "title": tr(spec.title), "description": tr(spec.description)},
                               "slots": slots, "options": options, "missing": self._missing(desk), "result": None}  # fmt: skip
        if tool == "payroll" and desk.datasets.get("current"):
            # the payroll column check: the engine refuses to run until it is confirmed (or it blocks)
            from hrflow.app.tasks import payroll_review

            rv = payroll_review(TaskInputs(datasets=desk.datasets, mapping=desk.mapping))
            out["mappingReview"] = {
                "fingerprint": rv.fingerprint, "needsConfirmation": rv.needs_confirmation,
                "blocked": rv.blocked,
                "issues": [{"level": i.level, "message": i.message()} for i in rv.issues],
                "summary": [{"label": tr(k), "text": t} for k, t in rv.summary],
            }  # fmt: skip
        if desk.result is not None:
            out["result"] = self._result_view(desk, start)
        return out

    def _result_view(self, desk: Desk, start: int) -> dict[str, Any]:
        res = desk.result
        assert res is not None
        st = res.stats
        summary = {
            "complete": res.complete,
            "inputRecords": value(st.get("input_records"), "int"),
            "outputRecords": value(st.get("output_records"), "int"),
            "errors": res.count(Severity.ERROR), "review": res.count(Severity.REVIEW),
            "warnings": res.count(Severity.WARNING), "info": res.count(Severity.INFO),
            "proposedChanges": value(st.get("proposed_changes", 0), "int"),
        }  # fmt: skip
        key = PROOF.get(desk.tool)
        proof = None
        if key and res.output(key) is not None:
            proof = self._table(desk, key, start)
        return {"runId": desk.run_id, "summary": summary,
                "outputs": [{"key": o.key, "title": self._title(o.key), "rows": o.df.height, "primary": o.primary}
                            for o in res.outputs],
                "proof": proof, "findings": self._findings(res, start if proof is None else 0),
                "exported": desk.exported or None}  # fmt: skip

    def _table(self, desk: Desk, key: str, start: int) -> dict[str, Any]:
        res = desk.result
        assert res is not None
        df = res.output(key)
        assert df is not None
        page = df.slice(start, K.PAGE_SIZE)
        money = desk.tool in MONEY_TOOLS
        cols = [c for c in df.columns if c != ROW_COL]

        def kind(c: str) -> str:
            k = KINDS.get(c, "text")
            return k if money or k != "money" else "text"

        out_table = next((o for o in res.outputs if o.key == key), None)
        report = out_table is not None and not out_table.user_data  # engine report: its codes are localized

        def cell(c: str, raw: Any) -> dict[str, Any]:
            k = kind(c)
            if report and k == "text" and isinstance(raw, str):
                from hrflow.reports.localize import localize_value

                return value(raw, k, display=localize_value(raw))
            return value(raw, k, "SAR" if k == "money" else None)

        rows = [{"rowId": start + i, "cells": {c: cell(c, r.get(c)) for c in cols}}
                for i, r in enumerate(page.iter_rows(named=True))]  # fmt: skip
        nxt = start + K.PAGE_SIZE if start + K.PAGE_SIZE < df.height else None
        return {"key": key, "title": self._title(key), "total": df.height,
                "columns": [{"id": c, "label": self._column_label(c), "kind": kind(c)} for c in cols],
                "rows": rows, "nextCursor": str(nxt) if nxt is not None else None}  # fmt: skip

    def _findings(self, res: TaskResult, start: int) -> dict[str, Any]:
        page = res.findings[start : start + K.PAGE_SIZE]
        nxt = start + K.PAGE_SIZE if start + K.PAGE_SIZE < len(res.findings) else None
        return {"total": len(res.findings), "nextCursor": str(nxt) if nxt is not None else None,
                "rows": [self._finding(start + i, f) for i, f in enumerate(page)]}  # fmt: skip

    def _finding(self, i: int, f: Any) -> dict[str, Any]:
        try:
            message = finding_message(f.code, dict(f.params or {}))
        except (KeyError, IndexError, ValueError):
            message = tr(f"code.{f.code}")
        return {"id": i, "code": f.code, "title": tr(f"code.{f.code}"), "message": message,
                "severity": f.severity.value, "key": f.key, "row": f.row, "column": f.column,
                "value": value(f.value), "source": f.source,
                "params": {k: (None if v is None else str(v)) for k, v in (f.params or {}).items()}}  # fmt: skip

    def _dashboard(self, op_id: str | None = None) -> dict[str, Any]:
        if self.store is None:
            return {"operation": None}
        from hrflow.operations.summary import latest_operation, summarize

        if op_id is not None:
            op = next((o for o in self.store.operations() if o.id == op_id), None)
            if op is None:
                raise ContractError("invalid_field", tr("webhost.unknown_operation"), "operation")
        else:
            op = latest_operation(self.store)
        s = summarize(self.store, op)
        if s.op is None:
            return {"operation": None}

        def opt(n: int | None) -> dict[str, Any]:
            return value(n, "int")

        # the native dashboard's review order: amount differences first, largest first, then the rest
        ordered = sorted(
            s.open_cases, key=lambda c: (c.difference is None, -(c.difference or 0), not c.critical)
        )

        return {
            "operation": {"id": s.op.id, "name": s.op.name, "kind": str(s.op.kind), "period": s.op.period,
                          "periodLabel": period_label(s.op.period)},
            "operations": [{"id": o.id, "name": o.name, "kind": str(o.kind)} for o in self.store.operations()],
            "sources": [{"role": x.role, "name": x.name, "file": x.file_name, "rows": value(x.rows, "int"),
                         "tone": x.tone} for x in s.sources],
            "entities": opt(s.entities), "inAll": opt(s.in_all), "cleared": opt(s.cleared),
            "unresolved": value(s.open_employees, "int"), "openCases": value(s.open_count, "int"),
            "variance": value(s.variance, "money", "SAR") if s.amount_cases else value(None, "money"),
            "priorities": self.priority_items(s.op, ordered[:PRIORITIES_SHOWN]),
            "prioritiesTotal": len(ordered),
            "flow": self._flow(s),
            "kpis": self._kpis(s),
            "activity": self._activity(s),
            "operator": {"label": self._operator()},
        }  # fmt: skip

    def priority_items(self, op: Any, cases: list[Any]) -> list[dict[str, Any]]:
        """Open cases as the dashboard and the closing screen list them. 1.4 adds ``fieldLabel`` (the field in
        the user's language: the engine role a column was mapped to, else the column as the file names it)
        and ``day`` (the date an attendance case is about)."""
        return [{"caseId": c.id, "employee": c.employee_key, "name": c.employee_name,
                 "field": field_words(c, str(op.kind)), "fieldLabel": self._field_label(op, c), "day": c.day,
                 "issue": tr(f"code.{c.code}"), "critical": c.critical,
                 "difference": value(c.difference, "money", "SAR"), "delta": value(c.delta, "money", "SAR"),
                 "percent": value(c.pct, "percent")} for c in cases]  # fmt: skip

    def _field_label(self, op: Any, c: Any) -> str:
        if str(op.kind) == "reconcile":
            from hrflow.reconcile.package import field_label

            return field_label(c.column) or tr(f"code.{c.code}")
        if not c.column:
            return tr(f"code.{c.code}")
        assert self.store is not None
        try:
            case = self.store.case(c.id)
        except Exception:  # a case removed meanwhile: the column as written
            return str(c.column)
        from hrflow.webhost.sources_form import role_defs

        labels = {r.id: r.label for r in role_defs(self.flow.ops, op, case.role)}
        for rid, col in (self.store.mapping(op.id, case.role) or {}).items():
            if rid in labels and isinstance(col, str) and col == c.column:
                return tr(labels[rid])  # a single-column role: its name in the user's language
        return str(c.column)  # one of several compared columns (an amount): the column says more

    def _flow(self, s: Any) -> dict[str, Any] | None:
        """1.4: the dashboard's flow for every kind of job, by the native dashboard's own rule
        (``ui/looms.reconciliation_flow``): one band per source (first three; threads by rows), one thread per
        open employee, the endpoints counting employees for a comparison and cases for a closing."""
        import math

        if not s.sources:
            return None
        sources = s.sources[:3]
        biggest = max([src.rows for src in sources] + [1])
        bands = [{"name": src.name, "file": src.file_name, "tone": src.tone, "rows": value(src.rows, "int"),
                  "threads": max(5, min(17, round(17 * math.sqrt(src.rows / biggest)))) if src.rows else 5}
                 for src in sources]  # fmt: skip
        keyed: list[str] = []
        for c in s.open_cases[:40]:
            k = c.employee_key or c.id
            if k not in keyed:
                keyed.append(k)
        employees = s.counts_employees
        top, top_word = (s.cleared, "dash.cleared_word") if employees else (s.resolved, "dash.decided_word")
        bottom = s.open_employees if employees else s.open_count
        third = "dash.stage.fields" if s.kind == "reconcile" else "dash.stage.checks"
        return {
            "basis": "employees" if employees else "cases",
            "title": tr("dash.flow_title"),
            "top": {"value": value(top, "int"), "label": tr(top_word)},
            "bottom": {"value": value(bottom, "int"), "label": tr("dash.open_word")},
            "stages": [
                tr(k) for k in ("dash.stage.sources", "dash.stage.identity", third, "dash.stage.review")
            ],
            "bands": bands,
            "openThreads": len(keyed),
            "legend": [{"label": b["name"], "tone": b["tone"]} for b in bands]
            + [{"label": tr("dash.legend.exceptions"), "tone": "key"}],
            "endpointsNote": tr("dash.endpoints" if employees else "dash.endpoints_cases"),
            "aria": tr("dash.flow_aria"),
        }

    def _kpis(self, s: Any) -> list[dict[str, Any]]:
        """1.4: the three value cells of the native dashboard. A closing counts decided cases of all cases;
        money appears only for jobs that compare amounts (never an attendance closing)."""
        employees = s.counts_employees
        ready: dict[str, Any]
        if employees:
            ready = {"id": "ready", "label": tr("dash.v.cleared"), "value": value(s.cleared, "int"),
                     "of": value(s.entities, "int")}  # fmt: skip
        else:
            ready = {"id": "ready", "label": tr("dash.v.decided"), "value": value(s.resolved, "int"),
                     "of": value(s.cases_total, "int")}  # fmt: skip
        ready["ofLabel"] = (
            tr("dash.of_n", n=ready["of"]["display"]) if ready["of"]["raw"] is not None else None
        )
        pending = {"id": "pending", "label": tr("dash.v.open"), "value": value(s.open_count, "int")}
        money = s.kind in ("reconcile", "payroll")
        variance = {"id": "variance", "label": tr("dash.v.variance" if s.kind == "reconcile" else "dash.v.changes"),
                    "value": value(s.variance if money else None, "money", "SAR")}  # fmt: skip
        return [ready, pending, variance]

    def _operator(self) -> str | None:
        """The reviewer label set in Settings (shown with locally recorded decisions; not an identity check)."""
        from hrflow.utils.settings import load_settings

        label = load_settings(self.settings_path).validate().reviewer_label
        return label.strip() or None if isinstance(label, str) else None

    def _activity(self, s: Any) -> list[dict[str, Any]]:
        """What happened in this job, newest first: files taken in, runs, recorded decisions (the native
        dashboard's activity). ``by`` is the label stored with a decision, when one was recorded."""
        assert self.store is not None
        decisions = {(d.case_id, d.at): d for d in self.store.all_decisions(s.op.id)}
        names = self.store.names(s.op.id)
        out = []
        for e in s.events[:ACTIVITY_SHOWN]:
            item: dict[str, Any] = {"at": e.at, "kind": e.kind, "title": tr(e.title_key)}
            if e.kind == "decision":
                d = decisions.get((e.detail, e.at))
                try:
                    case = self.store.case(e.detail)
                    item["subject"] = (
                        names.get(case.employee_key or "") or case.employee_key or tr(f"code.{case.code}")
                    )
                except Exception:
                    item["subject"] = e.detail
                item["caseId"] = e.detail
                item["by"] = (d.entered_by or None) if d is not None else None
                if d is not None:
                    item["action"] = tr(f"act.{d.action}")
            elif e.kind == "run":
                item["subject"] = (
                    tr("act.run_detail", n=f"{int(e.detail):,}") if e.detail.isdigit() else e.detail
                )
            else:
                item["subject"] = e.detail
            out.append(item)
        return out

    # ---------------------------------------------------------------------------------------- operations
    def _select_files(self, desk: Desk, f: dict[str, Any]) -> dict[str, Any]:
        slot = self._slot(desk, f.get("slot"))
        paths = self.picker(tr(slot.label), bool(slot.multiple))
        if not paths:
            return {"accepted": False, "cancelled": True}
        refs = [self._register(p) for p in paths[: 20 if slot.multiple else 1]]
        files = [{"token": r.token, "name": r.name} for r in refs]
        if f.get("load"):  # Astra's desk: choosing a file also loads it (a job), as the native desk does
            started = self._configure(desk, {"slot": slot.id, "files": [r.token for r in refs]})
            return {**started, "files": files}
        return {"accepted": True, "files": files}

    def _configure(self, desk: Desk, f: dict[str, Any]) -> dict[str, Any]:
        slot = self._slot(desk, f.get("slot"))
        tokens = f.get("files")
        if not isinstance(tokens, list) or not tokens or (len(tokens) > 1 and not slot.multiple):
            raise ContractError("invalid_field", tr("webhost.files_needed"), "files")
        refs = [self._file(K.file_token(t, "files")) for t in tokens]

        def job(progress: Any) -> list[Dataset]:
            from hrflow.importers import load

            return [load(r.path, progress) for r in refs]

        def done(dss: list[Dataset]) -> None:
            desk.files[slot.id] = [r.token for r in refs]
            desk.datasets[slot.id] = dss
            desk.mapping[slot.id] = suggest_mapping(slot, dss[0]) if slot.roles else {}
            desk.result = None  # a new file makes the previous result stale, as on the native desk
            self._drop_export(desk)
            self._changed(desk)

        return self._start(desk, "configureSource", job, done)

    def _map(self, desk: Desk, f: dict[str, Any]) -> dict[str, Any]:
        slot = self._slot(desk, f.get("slot"))
        mapping = f.get("mapping")
        dss = desk.datasets.get(slot.id) or []
        if not isinstance(mapping, dict) or not dss:
            raise ContractError("missing_input", tr("webhost.files_needed"), "mapping")
        cols = set(dss[0].columns)
        roles = {r.id: r for r in slot.roles}
        clean: dict[str, Any] = {}
        for rid, v in mapping.items():
            if rid not in roles:
                raise ContractError("invalid_field", tr("webhost.unknown_role"), f"mapping.{rid}")
            vals = v if isinstance(v, list) else [v]
            if any(x is not None and (not isinstance(x, str) or x not in cols) for x in vals):
                raise ContractError("invalid_field", tr("webhost.unknown_column"), f"mapping.{rid}")
            clean[rid] = [x for x in vals if x] if roles[rid].multi else (vals[0] if vals else None)
        desk.mapping.setdefault(slot.id, {}).update(clean)
        self._drop_export(desk)
        self._changed(desk)
        return {"accepted": True, "revision": f"tools:{desk.tool}:{desk.revision}"}

    def _run(self, desk: Desk, f: dict[str, Any]) -> dict[str, Any]:
        spec = TASKS[desk.tool]
        opts = f.get("options", {})
        if not isinstance(opts, dict):
            raise ContractError("invalid_field", tr("webhost.bad_options"), "options")
        known = {o.id: o for o in spec.options}
        for k, v in opts.items():
            if k not in known:
                raise ContractError("invalid_field", tr("webhost.bad_options"), f"options.{k}")
            o = known[k]
            if o.choices and v not in {c[0] for c in o.choices}:
                raise ContractError("invalid_field", tr("webhost.bad_options"), f"options.{k}")
            if not isinstance(v, str | int | float | bool | list | type(None)):
                raise ContractError("invalid_field", tr("webhost.bad_options"), f"options.{k}")
        missing = self._missing(desk)
        if missing:
            raise ContractError("missing_input", "; ".join(missing))
        desk.options.update(opts)
        extra: dict[str, Any] = {}
        confirm = f.get("confirmMapping")  # the payroll column check fingerprint the reviewer confirmed
        if confirm is not None:
            if not isinstance(confirm, str) or len(confirm) > 128:
                raise ContractError("invalid_field", tr("webhost.bad_options"), "confirmMapping")
            extra["mapping_confirmed"] = confirm
        keys = f.get("keyColumns")  # merge: the columns that identify a record across files
        if keys is not None:
            cols = {c for dss in desk.datasets.values() for ds in dss for c in ds.columns}
            if not isinstance(keys, list) or any(not isinstance(k, str) or k not in cols for k in keys):
                raise ContractError("invalid_field", tr("webhost.unknown_column"), "keyColumns")
            extra["key_columns"] = keys
        inputs = TaskInputs(
            datasets={k: list(v) for k, v in desk.datasets.items()},
            mapping={k: dict(v) for k, v in desk.mapping.items()},
            options={**{o.id: o.default for o in spec.options}, **desk.options},
            extra=extra,
        )

        def done(res: TaskResult) -> None:
            desk.result = res
            desk.run_id += 1
            self._drop_export(desk)  # the preview and receipt belonged to the previous result
            self._changed(desk)

        return self._start(desk, "runTool", lambda p: run_task(desk.tool, inputs, p), done)

    def _evidence(self, desk: Desk, f: dict[str, Any]) -> dict[str, Any]:
        res = desk.result
        if res is None:
            raise ContractError("missing_input", tr("webhost.no_result"))
        source = f.get("source")
        if source == "finding":
            i = need_index(f.get("index"), len(res.findings))
            fd = res.findings[i]
            record = self._source_record(desk, fd.source, fd.row)
            return {"accepted": True, "evidence": {"finding": self._finding(i, fd), "sourceRecord": record}}
        key = f.get("output")
        df = res.output(key) if isinstance(key, str) else None
        if df is None or not isinstance(key, str):
            raise ContractError("invalid_field", tr("webhost.unknown_output"), "output")
        i = need_index(f.get("row"), df.height)
        row = df.row(i, named=True)
        page = self._table(desk, key, i)
        cells = page["rows"][0]["cells"] if page["rows"] else {}
        prov = {"file": self._file_name_for(desk, row), "row": row.get("source_row") or row.get("Source row")}
        return {"accepted": True, "evidence": {"output": key, "row": i, "cells": cells, "provenance": prov}}

    def _prepare_export(self, desk: Desk, _f: dict[str, Any]) -> dict[str, Any]:
        res = desk.result
        if res is None:
            raise ContractError("missing_input", tr("webhost.no_result"))
        from hrflow.reports.review import build_review

        rv = build_review(res)
        primary = res.primary_output()
        preview = None
        if primary is not None and primary.df.height:
            tbl = self._table(desk, primary.key, 0)
            preview = {"title": tbl["title"], "columns": [{"id": c["id"], "label": c["label"]} for c in tbl["columns"]],
                       "rows": [{"id": f"p:{r['rowId']}", **{c: v["display"] for c, v in r["cells"].items()}}
                                for r in tbl["rows"][:10]]}  # fmt: skip
        desk.export_view = {
            "title": tr("export.title"),
            "fields": [
                {"id": "export.format", "label": tr("export.format"), "value": "xlsx",
                 "options": [{"id": "xlsx", "label": "Excel"}, {"id": "pdf", "label": "PDF"}, {"id": "csv", "label": "CSV"}]},
                {"id": "export.language", "label": tr("export.language"), "value": self.preferences()["locale"],
                 "options": [{"id": "en", "label": "English"}, {"id": "ar", "label": "العربية"}]},
            ],
            "summary": [{"label": tr("stat.input_records"), "value": f"{res.stats.get('input_records', 0):,}"},
                        {"label": tr("stat.output_records"), "value": f"{res.stats.get('output_records', 0):,}"},
                        {"label": tr("sev.error"), "value": f"{rv.errors:,}"},
                        {"label": tr("sev.review"), "value": f"{rv.reviews:,}"}],
            "preview": preview,
        }  # fmt: skip
        self._changed(desk)
        return {"accepted": True, "export": {
            "status": rv.export_status.replace("export.", ""), "errors": rv.errors, "review": rv.reviews,
            "files": list(rv.files), "formats": ["xlsx", "pdf", "csv"],
            "tables": [{"key": o.key, "title": self._title(o.key), "rows": o.df.height} for o in res.outputs],
            "rules": [{"label": tr(k), "value": str(v)} for k, v in rv.rules],
        }}  # fmt: skip

    def _export(self, desk: Desk, f: dict[str, Any]) -> dict[str, Any]:
        res = desk.result
        if res is None:
            raise ContractError("missing_input", tr("webhost.no_result"))
        fmt = f.get("format")
        if fmt not in ("xlsx", "pdf", "csv"):
            raise ContractError("invalid_field", tr("webhost.bad_format"), "format")
        keys = {o.key for o in res.outputs}
        tables = f.get("tables") or sorted(keys)
        if not isinstance(tables, list) or any(t not in keys for t in tables):
            raise ContractError("invalid_field", tr("webhost.unknown_output"), "tables")
        primary = res.primary_output()
        csv_table = f.get("csvTable") or (primary.key if primary is not None else "findings")
        if csv_table not in keys | {"findings"}:
            raise ContractError("invalid_field", tr("webhost.unknown_output"), "csvTable")
        lang = f.get("language", "en")
        if lang not in ("en", "ar"):
            raise ContractError("invalid_field", tr("webhost.bad_language"), "language")
        from hrflow.utils.paths import suggest_output_name

        src = res.inputs[0].label if res.inputs else "HRFlow"
        path = self.saver(suggest_output_name(src, tr("task." + desk.tool, lang), "." + fmt), fmt)
        if not path:
            return {"accepted": False, "cancelled": True}
        if not path.lower().endswith("." + fmt):
            path += "." + fmt
        protected = [r.path for r in self.files.values()]  # an export never overwrites an input file
        from hrflow.reports.exporter import export_result

        def job(progress: Any) -> Any:
            return export_result(res, path, lang, tables, csv_table, bool(f.get("numbersAsNumbers", True)),
                                 protected, progress)  # fmt: skip

        def done(target: Any) -> None:
            desk.exported = Path(str(target)).name
            if desk.export_view is not None:  # the receipt exists only once the file does
                desk.export_view["receipt"] = tr("webhost.saved", file=desk.exported)
            self._changed(desk)

        return self._start(desk, "exportFile", job, done, bump=False, commits=True)

    # ---------------------------------------------------------------------------------------- preferences
    def preferences(self) -> dict[str, Any]:
        from hrflow.utils.settings import load_settings

        s = load_settings(self.settings_path).validate()
        return {"locale": s.language, "appearance": s.theme, "theme": s.finish,
                "largeText": s.text_scale > 100, "textScale": s.text_scale, "motion": s.motion, "stars": s.stars}  # fmt: skip

    def _save_preferences(self, f: dict[str, Any]) -> dict[str, Any]:
        import dataclasses

        from hrflow.utils.settings import FINISH_NAMES, MOTION_MODES, STAR_MODES, load_settings, save_settings

        s = load_settings(self.settings_path).validate()
        allowed = {"locale": ("language", ("en", "ar")), "appearance": ("theme", ("dark", "light")),
                   "theme": ("finish", tuple(FINISH_NAMES)), "motion": ("motion", tuple(MOTION_MODES)),
                   "stars": ("stars", tuple(STAR_MODES)), "textScale": ("text_scale", (100, 115, 130, 150))}  # fmt: skip
        f = {k: v for k, v in f.items() if k != "slot"}  # app.js adds its input index to every action
        if isinstance(f.get("textScale"), str) and f["textScale"].isdigit():
            f["textScale"] = int(f["textScale"])
        if "largeText" in f:  # the frontend's two-step text size; HRFlow keeps its finer steps
            large = {"true": True, "false": False, True: True, False: False}.get(f.pop("largeText"))
            if large is None:
                raise ContractError("invalid_field", tr("webhost.bad_preference"), "largeText")
            if "textScale" not in f:
                f["textScale"] = (s.text_scale if s.text_scale > 100 else 115) if large else 100
        changes: dict[str, Any] = {}
        for k, v in f.items():
            if k not in allowed:
                raise ContractError("invalid_field", tr("webhost.unknown_preference"), k)
            attr, ok = allowed[k]
            if v not in ok:
                raise ContractError("invalid_field", tr("webhost.bad_preference"), k)
            changes[attr] = v
        save_settings(dataclasses.replace(s, **changes).validate(), self.settings_path)
        return {"accepted": True, "preferences": self.preferences()}

    # ---------------------------------------------------------------------------------------- jobs
    def _start(self, desk: Desk, op: str, fn: Callable[[Any], Any], done: Callable[[Any], None],
               bump: bool = True, commits: bool = False) -> dict[str, Any]:  # fmt: skip
        return self._start_scoped(f"tools:{desk.tool}", op, fn, done, commits=commits)

    def _start_scoped(
        self,
        scope: str,
        op: str,
        fn: Callable[[Any], Any],
        done: Callable[[Any], None],
        cancellable: bool = True,
        commits: bool = False,
        on_failed: Callable[[BaseException], None] | None = None,
    ) -> dict[str, Any]:
        """Run ``fn(progress)`` on a worker; one job per scope (a desk, or an operational screen).

        ``cancellable=False`` for work that cannot stop part-way and records its own result (it would report
        "cancelled" for something already done). ``commits=True`` for work whose result exists once ``fn``
        returns (an export's file has been moved into place): a cancel that arrives after that point cannot
        undo it, so the job completes (``lateCancel``) instead of claiming nothing was written."""
        from hrflow.ui.workers import Worker, start

        with self._lock:
            busy = next((j for j in self.jobs.values() if j.scope == scope and j.state in ("queued", "running")
                         and not j.superseded), None)  # fmt: skip
            if busy is not None:
                if scope.startswith("tools:"):
                    raise ContractError("job_active", tr("webhost.job_active"), retryable=True)
                raise ContractError("job_active", tr("webhost.job_active_screen", job=tr(f"webhost.job.{busy.operation}")),
                                    retryable=True)  # fmt: skip
            job = Job(id=f"job-{next(self._ids)}", operation=op, scope=scope, cancellable=cancellable)
            self.jobs[job.id] = job
            self._prune_jobs()
        kept: dict[str, Any] = {}

        def run(progress: Any) -> Any:
            result = fn(progress)
            kept["result"] = result  # committed: from here a cancel cannot undo the work
            return result

        w = Worker(run if commits else fn)
        job.worker = w

        def progress(fr: float, stage: str) -> None:
            if self._closed:
                return
            job.state, job.fraction, job.stage = "running", float(fr), tr(stage) if stage else ""
            self._event(job)

        def finished(result: Any) -> None:
            if self._closed:
                return
            if job.superseded:  # finished before it noticed the cancel: its result is no longer wanted
                job.state = "cancelled"
                self._event(job)
                return
            done(result)
            job.state = "completed"
            self._event(job)

        def failed(exc: BaseException) -> None:
            if self._closed:
                return
            if on_failed is not None:  # e.g. an ambiguous text encoding becomes a choice on the page
                on_failed(exc)
            job.state = "failed"
            known = isinstance(exc, HRFlowError)  # the engine's own, user-facing messages
            job.error = {
                "code": "engine_error" if known else "io_error",
                "message": K.engine_text(exc) if known else tr("webhost.engine_failed"),
            }
            self._event(job)

        def cancelled() -> None:
            if self._closed:
                return
            if commits and "result" in kept and not job.superseded:
                job.written = True  # the cancel came after the result was committed: report what happened
                done(kept["result"])
                job.state = "completed"
                self._event(job)
                return
            job.state = "cancelled"
            self._event(job)

        w.signals.progress.connect(progress)
        w.signals.done.connect(finished)
        w.signals.failed.connect(failed)
        w.signals.cancelled.connect(cancelled)
        start(w)
        job.state = "running"
        self._event(job)
        return {"accepted": True, "job": job.to_json()}

    JOBS_KEPT = 200  # finished jobs remembered for reads and late cancels; older ones are forgotten

    def _prune_jobs(self) -> None:
        ended = [j for j in self.jobs.values() if j.state in ("completed", "failed", "cancelled")]
        for j in ended[: max(0, len(ended) - self.JOBS_KEPT)]:
            del self.jobs[j.id]

    def _cancel(self, job_id: str) -> dict[str, Any]:
        if job_id.startswith("tools:") or job_id in ("compare", "closing", "review"):  # a scope, not a job
            job_id = next((j.id for j in self.jobs.values() if j.scope == job_id and j.state in
                           ("queued", "running")), "job-0")  # fmt: skip
        job = self.jobs.get(job_id)
        if job is None:
            raise ContractError("unknown_job", tr("webhost.unknown_job"), "job")
        if job.state not in ("queued", "running") or job.worker is None or not job.cancellable:
            raise ContractError("not_cancellable", tr("webhost.not_cancellable"), "job")
        job.worker.cancel()
        return {"accepted": True, "job": job.to_json()}

    def _event(self, job: Job) -> None:
        self.emit({"type": "job", "job": job.to_json()})

    @staticmethod
    def _drop_export(desk: Desk) -> None:
        """An export view or receipt never outlives the data it was prepared from."""
        desk.export_view = None
        desk.exported = ""

    def _changed(self, desk: Desk) -> None:
        desk.revision += 1
        self.emit({"type": "revision", "route": "tools", "tool": desk.tool,
                   "revision": f"tools:{desk.tool}:{desk.revision}"})  # fmt: skip

    # ---------------------------------------------------------------------------------------- helpers
    def _slot(self, desk: Desk, slot_id: Any) -> Any:
        slot = next((s for s in TASKS[desk.tool].slots if s.id == slot_id), None)
        if slot is None:
            raise ContractError("invalid_field", tr("webhost.unknown_slot"), "slot")
        return slot

    def _missing(self, desk: Desk) -> list[str]:
        out = []
        for s in TASKS[desk.tool].slots:
            if s.required and not desk.datasets.get(s.id):
                out.append(tr("err.file_required", slot=tr(s.label)))
            elif desk.datasets.get(s.id):
                for r in s.roles:
                    v = desk.mapping.get(s.id, {}).get(r.id)
                    if r.required and not v:
                        out.append(tr("webhost.role_required", role=tr(r.label), slot=tr(s.label)))
        return out

    def _register(self, path: str) -> FileRef:
        p = Path(path)
        for r in self.files.values():
            if r.path == str(p):
                return r
        ref = FileRef(token="f-" + secrets.token_hex(8), path=str(p), name=p.name)
        self.files[ref.token] = ref
        return ref

    def _file(self, token: str) -> FileRef:
        ref = self.files.get(token)
        if ref is None:
            raise ContractError("unknown_file", tr("webhost.unknown_file"), "files")
        return ref

    def _file_json(self, token: str, ds: Dataset) -> dict[str, Any]:
        return {"token": token, "name": self.files[token].name, "sheet": ds.source.sheet,
                "rows": ds.height, "columns": len(ds.columns)}  # fmt: skip

    def _source_record(self, desk: Desk, source: str, row: int | None) -> dict[str, Any] | None:
        """The input row a finding points at, read from the loaded file (provenance)."""
        if row is None:
            return None
        import polars as pl

        for dss in desk.datasets.values():
            for ds in dss:
                if ds.label == source and ROW_COL in ds.df.columns:
                    hit = ds.df.filter(pl.col(ROW_COL) == row)
                    if hit.height:
                        rec = hit.row(0, named=True)
                        return {"file": Path(ds.source.path).name, "sheet": ds.source.sheet, "row": row,
                                "cells": {c: value(rec.get(c)) for c in ds.columns}}  # fmt: skip
        return None

    def _file_name_for(self, desk: Desk, row: dict[str, Any]) -> str | None:
        if row.get("Source file"):
            return str(row["Source file"])
        ins = desk.result.inputs if desk.result else []
        return Path(ins[0].path).name if ins else None

    def _store_revision(self) -> str:
        if self.store is None:
            return "0"
        try:
            ops = self.store.operations()
        except Exception:
            return "0"
        return str(max((o.updated_at for o in ops), default="0"))

    @staticmethod
    def _title(key: str) -> str:
        from hrflow.reports.localize import table_title

        return table_title(key)

    @staticmethod
    def _column_label(col: str) -> str:
        from hrflow.reports.localize import column_title

        return column_title(col)


def need_index(v: Any, n: int) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < n:
        raise ContractError("invalid_field", tr("webhost.bad_row"), "row")
    return v


def period_label(period: str | None) -> str | None:
    """'2026-10' as the user reads it ('October 2026', 'أكتوبر 2026'); None when it is not a month."""
    import datetime as _dt

    from hrflow.i18n.dates import month_year

    try:
        y, m = (int(x) for x in str(period or "").split("-")[:2])
        return month_year(_dt.date(y, m, 1))
    except (TypeError, ValueError):
        return None


def field_words(c: Any, op_kind: str) -> str:
    """Which field a case is about, in words (the same rule as the native dashboard)."""
    if op_kind == "reconcile":
        from hrflow.reconcile.package import field_label

        return field_label(c.column) or tr(f"code.{c.code}")
    return c.day or c.column or tr(f"code.{c.code}")


def _parse_option(o: Any, text: Any) -> Any:
    """An option value from the frontend's text field, parsed by the option's kind (else refused)."""
    if not isinstance(text, str):
        return text
    t = text.strip()
    if o.kind == "bool":
        if t not in ("true", "false"):
            raise ContractError("invalid_field", tr("webhost.bad_options"), f"opt.{o.id}")
        return t == "true"
    if o.kind == "int":
        if not t.lstrip("-").isdigit() or not o.minimum <= int(t) <= o.maximum:
            raise ContractError("invalid_field", tr("webhost.bad_options"), f"opt.{o.id}")
        return int(t)
    if o.kind in ("date", "optdate"):
        if not t:
            return None if o.kind == "optdate" else o.default
        import datetime as _dt

        try:
            return _dt.date.fromisoformat(t).isoformat()
        except ValueError as exc:
            raise ContractError("invalid_field", tr("webhost.bad_options"), f"opt.{o.id}") from exc
    if o.kind == "decimal":
        if not t:  # an amount left empty keeps the tool's default, as in the native form
            return o.default
        if K._dec(t) is None:
            raise ContractError("invalid_field", tr("webhost.bad_options"), f"opt.{o.id}")
        return t
    if o.kind == "days":
        return parse_days(t, f"opt.{o.id}")
    return t


_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")  # Python's weekday numbers 0-6


def days_text(days: Any) -> str:
    """Working days as the user reads them ("Sunday, Monday, ...") in the current language."""
    return ", ".join(tr(f"day.{_WEEKDAYS[int(d)]}") for d in days)


def parse_days(text: str, field: str) -> list[int]:
    """Day names (full or short, English or Arabic) or numbers 0-6 back to weekday numbers."""
    names: dict[str, int] = {}
    for i, k in enumerate(_WEEKDAYS):
        for lang in ("en", "ar"):
            for key in (f"day.{k}", f"day.{k}.short"):
                names[tr(key, lang).casefold()] = i
        names[str(i)] = i
    out: list[int] = []
    for part in text.replace("،", ",").split(","):
        p = part.strip().casefold()
        if not p:
            continue
        if p not in names:
            raise ContractError("invalid_field", tr("webhost.bad_options"), field)
        if names[p] not in out:
            out.append(names[p])
    if not out:
        raise ContractError("invalid_field", tr("webhost.bad_options"), field)
    return out


def adapt_fields(desk: Desk, op: str, f: dict[str, Any]) -> dict[str, Any]:
    """Astra's actions send flat text fields (``slot`` index, ``map.<role>``, ``opt.<id>``, ``export.*``);
    turn them into the structured fields the operations validate. Structured fields pass unchanged."""
    spec = TASKS[desk.tool]
    out = dict(f)
    if isinstance(f.get("slot"), int) and not isinstance(f.get("slot"), bool):
        if not 0 <= f["slot"] < len(spec.slots):
            raise ContractError("invalid_field", tr("webhost.unknown_slot"), "slot")
        out["slot"] = spec.slots[f["slot"]].id
    if op == "selectFiles" and isinstance(f.get("slot"), int):
        out["load"] = True
    if op == "mapColumns" and "mapping" not in f:
        out["mapping"] = {k[4:]: (v or None) for k, v in f.items() if k.startswith("map.")}
    if op == "runTool" and "options" not in f:
        known = {o.id: o for o in spec.options}
        opts = {}
        for k, v in f.items():
            if k.startswith("opt."):
                o = known.get(k[4:])
                if o is None:
                    raise ContractError("invalid_field", tr("webhost.bad_options"), k)
                opts[o.id] = _parse_option(o, v)
        out["options"] = opts
    if op == "exportFile" and "format" not in f:
        out["format"] = f.get("export.format", "xlsx")
        out["language"] = f.get("export.language", "en")
    return out
