"""The reconciliation operation: sources, confirmed mappings, matching runs, cases and decisions.

Built on the shared operation store and case engine (:mod:`hrflow.operations`): a reconciliation is an
operation of kind ``reconcile`` whose input roles are source slots, whose engine task is ``reconcile``
and whose discrepancies are ordinary cases in the same table as payroll and attendance cases - so one
inbox, one state machine and one decision history serve every kind of work.

Heavy work (:meth:`ReconcileService.match`) is pure and runs on a worker thread; recording results is
quick and done by the caller afterwards.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from hrflow.core.errors import HRFlowError
from hrflow.core.models import ROW_COL, Dataset
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.importers.loader import ImportRequest
from hrflow.operations import cases as C
from hrflow.operations.model import (
    ROLES,
    Action,
    Case,
    CaseState,
    ClosingState,
    Correction,
    Operation,
    OperationKind,
    Run,
    SourceFile,
)
from hrflow.operations.service import OperationService
from hrflow.reconcile.engine import TASK, DecisionContext, ReconResult, SourceTable, reconcile
from hrflow.reconcile.mapping import SourceReview, review_source, suggest_spec
from hrflow.reconcile.schema import (
    FIELDS,
    ID_TYPES,
    SYSTEMS,
    SourceSpec,
    norm_id,
    norm_text,
    options_of,
)
from hrflow.validation import values as V

PASS, FAIL, OPEN, PENDING, EXCEPTION = "pass", "fail", "open", "pending", "exception"
HARD_CHECKS = ("sources_present", "import_integrity", "mappings_confirmed", "matching_current")
SOFT_CHECKS = ("identity_decided", "critical_reviewed", "corrections_decided", "outstanding_recorded")

CONFIRM_KINDS = ("both_valid", "no_change", "expected", "source_needs_correction")
PRESENCE_ACTIONS = ("add_to_source", "remove_from_sources")
IDENTITY_ACTIONS = ("link", "separate")


@dataclass
class Check:
    id: str
    status: str
    params: dict[str, Any] = field(default_factory=dict)
    blockers: list[str] = field(default_factory=list)  # case ids or source roles


@dataclass
class ReconReport:
    checks: list[Check]
    dependency_fp: str = ""

    def check(self, check_id: str) -> Check:
        return next(c for c in self.checks if c.id == check_id)

    @property
    def hard_ok(self) -> bool:
        """The sources, mappings and matching are in order: deliverables can be written."""
        return all(c.status == PASS for c in self.checks if c.id in HARD_CHECKS)

    @property
    def complete(self) -> bool:
        """Nothing is left without a conclusion: the package is final rather than interim."""
        return self.hard_ok and all(c.status in (PASS, EXCEPTION) for c in self.checks if c.id in SOFT_CHECKS)

    @property
    def open_items(self) -> list[Check]:
        return [c for c in self.checks if c.status in (FAIL, OPEN, PENDING)]


def field_kind(column: str | None) -> str:
    """What a case's field holds: "date" | "status" | "text" | "amount" | "id" | "name" | ""."""
    if not column:
        return ""
    if column.startswith("amount:"):
        return "amount"
    if column in ID_TYPES:
        return "id"
    return FIELDS.get(column, "")


def source_column(spec: SourceSpec, column: str | None) -> str | None:
    """The file column of ``spec`` that holds a case's field."""
    if not column:
        return None
    if column.startswith("amount:"):
        return spec.amounts.get(column.split(":", 1)[1])
    if column in ID_TYPES:
        return spec.ids.get(column)
    return spec.fields.get(column)


class ReconcileService(OperationService):
    # ------------------------------------------------------------------ operation
    def create_reconciliation(
        self,
        period: str,
        workspace: str,
        name: str = "",
        options: dict[str, Any] | None = None,
        entered_by: str = "",
    ) -> Operation:
        return self.create(OperationKind.RECONCILE, period, workspace, name, options or {}, entered_by)

    def task(self, op: Operation) -> str:
        return TASK

    def tasks(self, op: Operation, roles: set[str] | None = None) -> list[str]:
        return [TASK]

    def cases_for(self, op: Operation, include_output: bool = True) -> list[Case]:
        return self.store.cases(op.id, TASK)

    def options(self, op: Operation) -> dict[str, Any]:
        return options_of(op.options)

    # ------------------------------------------------------------------ sources and mappings
    def spec(self, op_id: str, role: str) -> SourceSpec:
        slot = int(role[1:]) if role[1:].isdigit() else 0
        from hrflow.i18n import tr

        spec = SourceSpec.from_mapping(
            role, self.store.mapping(op_id, role), tr("recon.source.default_name", n=slot)
        )
        defaults = {tr("recon.source.default_name", lang, n=slot) for lang in ("en", "ar")}
        if spec.name in defaults and spec.system not in ("other_internal", "other_external"):
            # a source the user did not name is called by what it is ("Payroll"), not "Source 2"
            spec.name = tr(f"rec.system_short.{spec.system}")
        return spec

    def specs(self, op: Operation) -> dict[str, SourceSpec]:
        """The sources that have a file, in slot order, with unique names."""
        files = self.store.active_files(op.id)
        out: dict[str, SourceSpec] = {}
        used: set[str] = set()
        for role, _l, _q in ROLES[OperationKind.RECONCILE]:
            if role not in files:
                continue
            spec = self.spec(op.id, role)
            base, i = spec.name, 2
            while spec.name.casefold() in used:
                spec.name = f"{base} ({i})"
                i += 1
            used.add(spec.name.casefold())
            out[role] = spec
        return out

    def save_spec(self, op_id: str, spec: SourceSpec, entered_by: str = "") -> bool:
        """Store a source description and mapping. Any change needs a fresh confirmation."""
        old = self.store.mapping(op_id, spec.role)
        new = spec.to_mapping()
        if old == new:
            return False
        changed = self.store.save_mapping(op_id, spec.role, new, None, entered_by)
        self.refresh_state(op_id)
        return changed

    def register_source(
        self,
        op: Operation,
        role: str,
        request: ImportRequest,
        ds: Dataset,
        size: int,
        sha256: str,
        entered_by: str = "",
        system: str | None = None,
        name: str | None = None,
    ) -> SourceFile:
        """Register a file for a slot; the first time, suggest its mapping from the headers."""
        sf = self.register(op, role, request, ds, size, sha256, entered_by)
        current = self.store.mapping(op.id, role)
        has_columns = current is not None and any(current.get(k) for k in ("ids", "fields", "amounts"))
        if not has_columns:
            base = self.spec(op.id, role)
            sysid = system or (base.system if current else "other_internal")
            spec = suggest_spec(role, name or base.name, ds, sysid if sysid in SYSTEMS else "other_internal")
            if current:  # keep what the user already said about the source
                spec.owner, spec.coverage, spec.as_of = base.owner, base.coverage, base.as_of
                spec.alt_key, spec.date_format = base.alt_key, base.date_format
                if not system:
                    spec.system = base.system
            self.store.save_mapping(op.id, role, spec.to_mapping(), None, entered_by)
        return sf

    def review(self, op: Operation, role: str, ds: Dataset) -> SourceReview:
        """The column check of one source. It reads every mapped column, so the result is kept until
        the mapping, the file or the allowed identifiers change (the screens ask for it often)."""
        spec = self.spec(op.id, role)
        keys = self.options(op)["match_keys"]
        sf = self.store.active_file(op.id, role)
        token = (
            json.dumps(spec.to_mapping(), sort_keys=True, ensure_ascii=False),
            sf.sha256 if sf is not None else "",
            ds.height,
            tuple(ds.columns),
            tuple(keys),
        )
        cache: dict[tuple[str, str], tuple[Any, SourceReview]] = self.__dict__.setdefault("_review_cache", {})
        hit = cache.get((op.id, role))
        if hit is not None and hit[0] == token:
            return hit[1]
        review = review_source(spec, ds, keys)
        cache[(op.id, role)] = (token, review)
        return review

    def confirm(self, op: Operation, role: str, ds: Dataset, on: bool, entered_by: str = "") -> bool:
        """Record (or withdraw) that a person checked the columns of a source."""
        review = self.review(op, role, ds)
        if on and review.blocked:
            raise HRFlowError("err.recon_mapping_blocked")
        m = self.store.mapping(op.id, role) or self.spec(op.id, role).to_mapping()
        changed = self.store.save_mapping(op.id, role, m, review.fingerprint if on else None, entered_by)
        self.refresh_state(op.id)
        return changed

    def unconfirmed(self, op: Operation, datasets: dict[str, Dataset]) -> list[str]:
        """Sources whose mapping is blocked or not confirmed for the current file and columns."""
        out = []
        for role in self.store.active_files(op.id):
            ds = datasets.get(role)
            if ds is None:
                out.append(role)
                continue
            review = self.review(op, role, ds)
            if not review.confirmed_by(self.store.confirmed_fp(op.id, role)):
                out.append(role)
        return out

    # ------------------------------------------------------------------ matching
    def decision_context(self, op_id: str) -> DecisionContext:
        """Recorded identity decisions that the next run must honour."""
        ctx = DecisionContext()
        for c in self.store.cases(op_id, TASK):
            if c.code == "RECON_IDENTITY_CONFLICT" and c.state == CaseState.ACCEPTED and c.employee_key:
                if c.resolution in IDENTITY_ACTIONS:
                    ctx.links[c.employee_key] = (c.original_value or "", c.resolution)
            elif c.code == "RECON_MAPPING_SUSPECT" and c.state == CaseState.CONFIRMED:
                ctx.confirmed_sources.add(c.role)
        return ctx

    def mapping_fp(self, op_id: str) -> str:
        """Mappings plus the identity decisions the engine applies: either change makes a run stale."""
        base = super().mapping_fp(op_id)
        op = self.store.operation(op_id)
        if op.kind != OperationKind.RECONCILE:
            return base
        return hashlib.sha256((base + self.decision_context(op_id).fingerprint()).encode()).hexdigest()

    def tables(self, op: Operation, datasets: dict[str, Dataset]) -> list[SourceTable]:
        return [
            SourceTable(spec, datasets[role].df, datasets[role].label)
            for role, spec in self.specs(op).items()
        ]

    def match(
        self, op: Operation, datasets: dict[str, Dataset], progress: Progress = NULL_PROGRESS
    ) -> ReconResult:
        """Match and compare the sources (pure; worker thread). Refuses unconfirmed mappings."""
        files = self.store.active_files(op.id)
        if len(files) < 2:
            raise HRFlowError("err.recon_need_two")
        if any(r not in datasets for r in files):
            raise HRFlowError("err.recon_not_loaded")
        pending = self.unconfirmed(op, datasets)
        if pending:
            specs = self.specs(op)
            raise HRFlowError("err.recon_unconfirmed", sources=", ".join(specs[r].name for r in pending))
        return reconcile(
            self.tables(op, datasets),
            self.options(op),
            op.period_end,
            self.decision_context(op.id),
            progress,
        )

    def record_match(
        self, op: Operation, datasets: dict[str, Dataset], result: ReconResult, started_at: str
    ) -> tuple[Run, C.SyncResult]:
        files = self.store.active_files(op.id)
        specs = self.specs(op)
        run = self.store.add_run(
            op.id,
            TASK,
            "source",
            started_at,
            {r: files[r].sha256 for r in datasets if r in files},
            self.mapping_fp(op.id),
            op.policy_version,
            {k: int(v) for k, v in result.stats.items()},
            len(result.findings),
        )
        role_of = {spec.name: role for role, spec in specs.items()}
        sync = C.sync_cases(self.store, op.id, TASK, result.result, role_of, run.id)
        self.store.touch(op.id, "matching")
        self.refresh_state(op.id, datasets)
        return run, sync

    # ------------------------------------------------------------------ decisions
    def decide(
        self,
        case_id: str,
        action: Action,
        version: int,
        reason: str = "",
        entered_by: str = "",
        value: str | None = None,
        target_role: str | None = None,
        resolution: str | None = None,
        retain_row: int | None = None,
        datasets: dict[str, Dataset] | None = None,
    ) -> Case:
        """Validate and record one decision on a reconciliation case."""
        case = self.store.case(case_id)
        op = self.store.operation(case.operation_id)
        specs = self.specs(op)
        kind = resolution
        target = target_role
        if action == Action.CONFIRM:
            kind = resolution if resolution in CONFIRM_KINDS else "no_change"
            target = None
            if kind == "source_needs_correction":
                # the reviewer names the source to correct; HRFlow never decides which one it is
                values = case.params.get("values")
                named = {e[0] for e in case.params.get("entries") or [] if e}
                named |= set(values) if isinstance(values, dict) else set()
                if target_role not in specs or (named and target_role not in named):
                    raise C.DecisionError("err.recon_choose_source")
                target = target_role
        elif action == Action.REVIEW:
            kind, target = "investigate", None
        elif action == Action.DEFER:
            kind, target = "deferred", None
        elif action == Action.PROPOSE:
            if case.correction == Correction.VALUE:
                target = case.role or target_role
                if target not in specs:
                    raise C.DecisionError("err.recon_choose_source")
                involved = case.params.get("values")
                if isinstance(involved, dict) and target not in involved:
                    raise C.DecisionError("err.recon_choose_source")
                value = self._validated(case, specs[target], value or "", datasets)
                kind = "internal_correction" if specs[target].owner == "internal" else "external_update"
            elif case.correction == Correction.RETAIN:
                target = case.role
                kind = "internal_correction" if specs[target].owner == "internal" else "external_update"
            elif case.correction == Correction.ACTION:
                if case.code == "RECON_IDENTITY_CONFLICT":
                    if resolution not in IDENTITY_ACTIONS:
                        raise C.DecisionError("err.recon_choose_action")
                    if resolution == "link" and not case.params.get("linkable"):
                        raise C.DecisionError("err.recon_not_linkable")
                    target = None
                else:
                    if resolution not in PRESENCE_ACTIONS:
                        raise C.DecisionError("err.recon_choose_action")
                    target = case.role if resolution == "add_to_source" else None
        return C.decide(
            self.store,
            case_id,
            action,
            version,
            reason,
            entered_by,
            value=value,
            retain_row=retain_row,
            target_role=target,
            resolution=kind,
        )

    def _validated(
        self, case: Case, spec: SourceSpec, value: str, datasets: dict[str, Dataset] | None
    ) -> str:
        v = value.strip()
        if not v:
            raise C.DecisionError("err.ops_value_required")
        kind = field_kind(case.column)
        current = (case.params.get("values") or {}).get(spec.role)
        if kind == "amount":
            d = V.parse_decimal(v)
            if d is None:
                raise C.DecisionError("err.ops_bad_amount", value=v)
            if d != d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP):
                raise C.DecisionError("err.ops_amount_decimals", decimals=2)
            if current is not None and V.parse_decimal(str(current)) == d:
                raise C.DecisionError("err.ops_same_value")
            return str(d)
        if kind == "date":
            parsed = V.parse_date_value(v)
            if parsed is None:
                raise C.DecisionError("err.recon_bad_date", value=v)
            if current is not None and V.parse_date_value(str(current), spec.date_format or "auto") == parsed:
                raise C.DecisionError("err.ops_same_value")
            return parsed.isoformat()
        if kind == "id":
            ident = norm_id(v)
            if ident is None:
                raise C.DecisionError("err.ops_value_required")
            ds = (datasets or {}).get(spec.role)
            col = source_column(spec, case.column)
            if ds is not None and col in ds.columns:
                existing = {norm_id(x) for x in ds.df[col].to_list()}
                if ident in existing:
                    raise C.DecisionError("err.ops_id_exists", value=v)
            return v
        if current is not None and norm_text(current) == norm_text(v):
            raise C.DecisionError("err.ops_same_value")
        return v

    def add_equivalence(self, op: Operation, fld: str, values: list[str], entered_by: str = "") -> bool:
        """Record that these values mean the same for ``fld`` from now on (applied at the next run)."""
        vals = sorted({v.strip() for v in values if v and v.strip()})
        if len(vals) < 2 or FIELDS.get(fld) not in ("text", "status"):
            raise HRFlowError("err.recon_equivalence")
        options = json.loads(json.dumps(op.options))
        groups = options.setdefault("equivalents", {}).setdefault(fld, [])
        if vals in groups:
            return False
        groups.append(vals)
        return self.store.set_options(op.id, options, entered_by)

    # ------------------------------------------------------------------ fingerprints and state
    def dependency_fp(self, op_id: str) -> str:
        op = self.store.operation(op_id)
        files = {r: f.sha256 for r, f in self.store.active_files(op_id).items()}
        decided = [
            (
                c.id,
                str(c.state),
                c.proposed_value,
                c.retain_row,
                c.exception_reason,
                c.target_role,
                c.resolution,
            )
            for c in self.store.cases(op_id)
        ]
        prof = self.store.profile_row(op.profile_id) if op.profile_id else None
        payload = {
            "files": files,
            "mapping": self.mapping_fp(op_id),
            "policy": [op.policy_version, op.options],
            "cases": sorted(decided, key=lambda x: x[0]),
            "profile": None if prof is None else [prof["id"], prof["version"]],
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()
        ).hexdigest()

    def evaluate(self, op: Operation, datasets: dict[str, Dataset] | None) -> ReconReport:
        """The reconciliation checklist, from recorded data only."""
        store = self.store
        op = store.operation(op.id)
        files = store.active_files(op.id)
        checks: list[Check] = []
        checks.append(Check("sources_present", PASS if len(files) >= 2 else FAIL, {"count": len(files)}))
        states = self.file_states(op)
        bad = [r for r, s in states.items() if s.status in ("changed", "missing")]
        checks.append(Check("import_integrity", FAIL if bad else (PASS if files else PENDING), {}, bad))
        if datasets is None or any(r not in datasets for r in files):
            checks.append(Check("mappings_confirmed", PENDING))
        else:
            pending = self.unconfirmed(op, datasets)
            checks.append(
                Check("mappings_confirmed", FAIL if pending else PASS, {"count": len(pending)}, pending)
            )
        run = store.last_run(op.id, TASK)
        if run is None:
            checks.append(Check("matching_current", FAIL, {"reason": "recon.chk.not_run"}))
        elif not self.run_is_current(op, run):
            checks.append(Check("matching_current", FAIL, {"reason": "recon.chk.stale"}))
        else:
            checks.append(Check("matching_current", PASS, {"findings": run.findings}))
        cases = [c for c in self.cases_for(op) if c.state != CaseState.CLOSED]
        ident = [
            c
            for c in cases
            if c.code in ("RECON_IDENTITY_CONFLICT", "RECON_MAPPING_SUSPECT") and not c.resolved
        ]
        checks.append(
            Check("identity_decided", OPEN if ident else PASS, {"count": len(ident)}, [c.id for c in ident])
        )
        ident_ids = {c.id for c in ident}
        crit = [c for c in cases if c.critical and not c.resolved and c.id not in ident_ids]
        checks.append(
            Check("critical_reviewed", OPEN if crit else PASS, {"count": len(crit)}, [c.id for c in crit])
        )
        proposed = [c for c in cases if c.state == CaseState.PROPOSED]
        checks.append(
            Check(
                "corrections_decided",
                OPEN if proposed else PASS,
                {"count": len(proposed)},
                [c.id for c in proposed],
            )
        )
        nonc = [c for c in cases if not c.critical and not c.resolved and c.state != CaseState.PROPOSED]
        unexplained = [c for c in nonc if not c.exception_reason]
        if unexplained:
            checks.append(
                Check("outstanding_recorded", OPEN, {"count": len(unexplained)}, [c.id for c in unexplained])
            )
        elif nonc:
            checks.append(Check("outstanding_recorded", EXCEPTION, {"count": len(nonc)}))
        else:
            checks.append(Check("outstanding_recorded", PASS))
        return ReconReport(checks, self.dependency_fp(op.id))

    def refresh_state(self, op_id: str, datasets: dict[str, Dataset] | None = None) -> ClosingState:
        op = self.store.operation(op_id)
        if op.kind != OperationKind.RECONCILE:
            return super().refresh_state(op_id, datasets)
        files = self.store.active_files(op_id)
        final = [p for p in self.store.packages(op_id) if p.verification.get("complete")]
        latest = final[0] if final else None
        if (
            latest is not None
            and latest.status == "valid"
            and latest.dependency_fp == self.dependency_fp(op_id)
        ):
            state = ClosingState.PREPARED
        elif latest is not None:
            state = ClosingState.REOPENED
        elif not files:
            state = ClosingState.DRAFT
        elif self.store.last_run(op_id, TASK) is None:
            state = ClosingState.IN_PROGRESS
        else:
            # mappings were confirmed for the run that exists; without loaded files only the recorded
            # facts are judged
            report = self.evaluate(op, datasets)
            soft_ok = all(c.status in (PASS, EXCEPTION) for c in report.checks if c.id in SOFT_CHECKS)
            hard_ok = all(
                c.status in ((PASS,) if datasets is not None else (PASS, PENDING))
                for c in report.checks
                if c.id in HARD_CHECKS
            )
            state = ClosingState.READY if hard_ok and soft_ok else ClosingState.REVIEW_REQUIRED
        self.store.set_closing_state(op_id, state)
        return state

    # ------------------------------------------------------------------ helpers for the screens
    def live_value(
        self, datasets: dict[str, Dataset], role: str, row: int | None, column: str | None
    ) -> str | None:
        """A cell of a loaded source (shown on screen; never stored)."""
        ds = datasets.get(role)
        if ds is None or row is None or not column or column not in ds.columns:
            return None
        rec = ds.df.filter(ds.df[ROW_COL] == row)
        return None if rec.height == 0 else rec[column][0]

    def workspace(self, op: Operation) -> Path:
        return Path(op.workspace)
