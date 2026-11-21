"""Monthly operation service: files, mappings, runs and cases on top of the existing engines.

Heavy work (hashing, importing, running an engine, building outputs) is pure and can run on a worker
thread; recording results in the store is quick and done by the caller afterwards.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hrflow.app.tasks import TASKS, TaskInputs, payroll_config, run_task, suggest_mapping
from hrflow.core.errors import HRFlowError
from hrflow.core.models import Dataset, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.importers.loader import DEFAULT_MAX_BYTES, ImportRequest, load
from hrflow.operations import cases as C
from hrflow.operations.model import (
    ROLES,
    Case,
    CaseState,
    ClosingState,
    Correction,
    Operation,
    OperationKind,
    Run,
    SourceFile,
    now_iso,
    required_roles,
)
from hrflow.operations.output import ProposedOutput, build_payroll_output, proposed_dataset
from hrflow.operations.store import OperationStore
from hrflow.payroll.precheck import precheck_payroll

TASK_OF = {
    OperationKind.PAYROLL: "payroll",
    OperationKind.ATTENDANCE: "attendance",
    OperationKind.RECONCILE: "reconcile",  # handled by hrflow.reconcile.service.ReconcileService
}

# options shown for each operation kind (a short list; everything else keeps the engine default)
OPTION_IDS = {
    OperationKind.PAYROLL: ("change_threshold_pct", "max_decimals", "overtime_tolerance"),
    OperationKind.ATTENDANCE: (
        "working_days",
        "shift_start",
        "shift_end",
        "grace_late",
        "grace_early",
        "overtime_threshold",
        "holidays",
    ),
}


class SourceChangedError(HRFlowError):
    """A registered file is missing or its contents changed since it was imported."""


def fingerprint(path: str | os.PathLike[str]) -> tuple[int, str]:
    h = hashlib.sha256()
    size = 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            size += len(chunk)
    return size, h.hexdigest()


@dataclass
class FileState:
    role: str
    status: str  # "ok" | "changed" | "missing" | "none"
    file: SourceFile | None


def import_file(
    request: ImportRequest, progress: Progress = NULL_PROGRESS, max_bytes: int = DEFAULT_MAX_BYTES
) -> tuple[Dataset, int, str]:
    """Hash, import and hash again (pure; worker thread). A file changed while importing is refused."""
    size, before = fingerprint(request.path)
    ds = load(request, progress, max_bytes)
    size2, after = fingerprint(request.path)
    if before != after or size != size2:
        raise SourceChangedError("err.ops_file_changed_during_import", file=Path(request.path).name)
    return ds, size, before


class OperationService:
    def __init__(self, store: OperationStore, max_bytes: int = DEFAULT_MAX_BYTES) -> None:
        self.store = store
        self.max_bytes = max_bytes
        self._hash_cache: dict[str, tuple[int, int, str]] = {}  # path -> (size, mtime_ns, sha256)

    def _digest(self, path: str) -> tuple[int, str]:
        """SHA-256 of a file, re-hashed only when its size or modification time changed."""
        st = os.stat(path)
        hit = self._hash_cache.get(path)
        if hit and hit[0] == st.st_size and hit[1] == st.st_mtime_ns:
            return hit[0], hit[2]
        size, digest = fingerprint(path)
        self._hash_cache[path] = (size, st.st_mtime_ns, digest)
        return size, digest

    # ------------------------------------------------------------------ operations
    def create(
        self,
        kind: OperationKind | str,
        period: str,
        workspace: str,
        name: str = "",
        options: dict[str, Any] | None = None,
        entered_by: str = "",
    ) -> Operation:
        import calendar
        import datetime as dt

        kind = OperationKind(kind)
        y, m = (int(x) for x in period.split("-"))
        start = dt.date(y, m, 1)
        end = dt.date(y, m, calendar.monthrange(y, m)[1])
        if not name:
            from hrflow.i18n import tr
            from hrflow.i18n.dates import month_year

            name = tr("ops.default_name", period=month_year(start), kind=tr(f"ops.kind.{kind}"))
        Path(workspace).mkdir(parents=True, exist_ok=True)
        return self.store.create_operation(
            name, kind, period, start.isoformat(), end.isoformat(), str(workspace), options or {}, entered_by
        )

    def task(self, op: Operation) -> str:
        """The primary engine task (the one whose output is prepared)."""
        return TASK_OF[op.kind]

    def tasks(self, op: Operation, roles: set[str] | None = None) -> list[str]:
        """Engine tasks run for this operation; leave reconciliation joins when a leave file is present."""
        if op.kind == OperationKind.PAYROLL:
            return ["payroll"]
        present = roles if roles is not None else set(self.store.active_files(op.id))
        return ["attendance", *(["leave"] if "leave" in present else [])]

    def _specs(self, op: Operation) -> list[Any]:
        return [
            TASKS[t] for t in (["payroll"] if op.kind == OperationKind.PAYROLL else ["attendance", "leave"])
        ]

    # ------------------------------------------------------------------ files
    def register(
        self,
        op: Operation,
        role: str,
        request: ImportRequest,
        ds: Dataset,
        size: int,
        sha256: str,
        entered_by: str = "",
    ) -> SourceFile:
        if role not in [r for r, _l, _q in ROLES[op.kind]]:
            raise HRFlowError("err.ops_unknown_role")
        old = self.store.active_file(op.id, role)
        sf = self.store.register_file(
            op.id,
            role,
            str(Path(request.path).resolve()),
            ds.source.sheet,
            ds.source.header_row,
            ds.source.encoding,
            ds.source.delimiter,
            size,
            sha256,
            ds.height,
            ds.columns,
            entered_by,
        )
        # A different file version invalidates the confirmation of its mapping (it is checked again).
        if old is not None and old.sha256 != sha256:
            m = self.store.mapping(op.id, role)
            if m is not None:
                self.store.save_mapping(op.id, role, m, None, entered_by)
        self.refresh_state(op.id)
        return sf

    def request_of(self, sf: SourceFile) -> ImportRequest:
        return ImportRequest(sf.path, sf.sheet, sf.encoding, sf.delimiter, sf.header_row)

    def file_states(self, op: Operation) -> dict[str, FileState]:
        files = self.store.active_files(op.id)
        out: dict[str, FileState] = {}
        for role, _label, _req in ROLES[op.kind]:
            sf = files.get(role)
            if sf is None:
                out[role] = FileState(role, "none", None)
            elif not Path(sf.path).exists():
                out[role] = FileState(role, "missing", sf)
            else:
                try:
                    size, digest = self._digest(sf.path)
                except OSError:
                    out[role] = FileState(role, "missing", sf)
                    continue
                out[role] = FileState(
                    role, "ok" if digest == sf.sha256 and size == sf.size else "changed", sf
                )
        return out

    def load_registered(self, sf: SourceFile, progress: Progress = NULL_PROGRESS) -> Dataset:
        """Re-import a registered file, refusing a changed or missing one (never substituted silently)."""
        if not Path(sf.path).exists():
            raise SourceChangedError("err.ops_file_missing", file=sf.file_name)
        ds, size, digest = import_file(self.request_of(sf), progress, self.max_bytes)
        if digest != sf.sha256 or size != sf.size:
            raise SourceChangedError("err.ops_file_changed", file=sf.file_name)
        return ds

    # ------------------------------------------------------------------ mappings
    def suggest(self, op: Operation, role: str, ds: Dataset) -> dict[str, Any]:
        """Column suggestions for a file role, merged over every task that reads it."""
        out: dict[str, Any] = {}
        for spec in self._specs(op):
            slot = next((s for s in spec.slots if s.id == role), None)
            if slot is not None and slot.roles:
                for k, v in suggest_mapping(slot, ds).items():
                    if k not in out or out.get(k) in (None, [], ""):
                        out[k] = v
        return out

    def inputs(self, op: Operation, datasets: dict[str, Dataset], task: str | None = None) -> TaskInputs:
        task = task or self.task(op)
        spec = TASKS[task]
        options = {o.id: o.default for o in spec.options}
        options.update(op.options)
        if op.kind == OperationKind.PAYROLL:
            options["period_start"] = op.period_start
        else:
            options["period_start"], options["period_end"] = op.period_start, op.period_end
        mappings = self.store.mappings(op.id)
        extra: dict[str, Any] = {}
        if op.kind == OperationKind.PAYROLL:
            extra["mapping_confirmed"] = self.store.confirmed_fp(op.id, "current")
        mapping = {r: dict(m) for r, m in mappings.items() if r in datasets}
        att = mapping.get("attendance")
        if task == "leave" and att is not None and not att.get("date") and att.get("time"):
            att["date"] = att["time"]  # a timestamp column holds the date
        slots = {s.id for s in spec.slots}
        return TaskInputs(
            datasets={r: [d] for r, d in datasets.items() if r in slots},
            mapping={r: m for r, m in mapping.items() if r in slots},
            options=options,
            extra=extra,
        )

    def mapping_review(
        self, op: Operation, datasets: dict[str, Dataset], mappings: dict[str, dict[str, Any]]
    ) -> Any:
        """The payroll column check (or None for kinds without one)."""
        if op.kind != OperationKind.PAYROLL:
            return None
        from hrflow.payroll.mapping_review import review_payroll_mapping

        return review_payroll_mapping(
            {s: datasets.get(s) for s in ("current", "previous", "overtime", "master")}, mappings
        )

    def mapping_fp(self, op_id: str) -> str:
        rows = self.store.conn.execute(
            "SELECT role, mapping_json, COALESCE(confirmed_fp, '') FROM mappings WHERE operation_id = ? ORDER BY role",
            (op_id,),
        ).fetchall()
        return hashlib.sha256(json.dumps([list(r) for r in rows], ensure_ascii=False).encode()).hexdigest()

    def missing_mappings(self, op: Operation, datasets: dict[str, Dataset]) -> list[str]:
        """Roles whose required columns are not chosen (or no longer exist in the file)."""
        mappings = self.store.mappings(op.id)
        out: list[str] = []
        active = set(self.tasks(op, set(datasets)))
        slots = [s for spec in self._specs(op) if spec.id in active for s in spec.slots]
        for slot in slots:
            if slot.id in out:
                continue
            ds = datasets.get(slot.id)
            if ds is None or not slot.roles:
                continue
            m = mappings.get(slot.id)
            if m is None:
                out.append(slot.id)
                continue
            for role in slot.roles:
                v = m.get(role.id)
                vals = v if isinstance(v, list) else ([v] if v else [])
                if (role.required and not vals) or any(c not in ds.columns for c in vals):
                    out.append(slot.id)
                    break
        return out

    # ------------------------------------------------------------------ runs and cases
    def compute(
        self, op: Operation, datasets: dict[str, Dataset], progress: Progress = NULL_PROGRESS
    ) -> TaskResult:
        """Run the primary engine on the source files (pure; worker thread)."""
        return run_task(self.task(op), self.inputs(op, datasets), progress)

    def compute_all(
        self, op: Operation, datasets: dict[str, Dataset], progress: Progress = NULL_PROGRESS
    ) -> dict[str, TaskResult]:
        """Run every engine of the operation (pure; worker thread)."""
        tasks = self.tasks(op, set(datasets))
        out: dict[str, TaskResult] = {}
        for i, task in enumerate(tasks):
            sub = progress.sub(i / len(tasks), (i + 1) / len(tasks))
            out[task] = run_task(task, self.inputs(op, datasets, task), sub)
        return out

    def record_run(
        self,
        op: Operation,
        datasets: dict[str, Dataset],
        result: TaskResult | dict[str, TaskResult],
        started_at: str,
    ) -> tuple[Run, C.SyncResult]:
        """Record the run(s) and update the cases. Returns the primary run and the summed case changes."""
        results = result if isinstance(result, dict) else {self.task(op): result}
        files = self.store.active_files(op.id)
        inputs = {r: files[r].sha256 for r in datasets if r in files}
        role_of = {ds.label: r for r, ds in datasets.items()}
        total = C.SyncResult()
        primary: Run | None = None
        for task, res in results.items():
            counts = {s.value: res.count(s) for s in Severity}
            run = self.store.add_run(
                op.id,
                task,
                "source",
                started_at,
                inputs,
                self.mapping_fp(op.id),
                op.policy_version,
                counts,
                len(res.findings),
            )
            sync = C.sync_cases(self.store, op.id, task, res, role_of, run.id)
            for k in ("created", "updated", "closed", "reopened", "invalidated"):
                setattr(total, k, getattr(total, k) + getattr(sync, k))
            if task == self.task(op):
                primary = run
        self.store.touch(op.id, "checks")
        self.refresh_state(op.id)
        assert primary is not None
        return primary, total

    def run_is_current(self, op: Operation, run: Run | None = None) -> bool:
        """True when every engine of the operation ran on the current files, mappings and policy."""
        files = self.store.active_files(op.id)
        current_inputs = {r: f.sha256 for r, f in files.items()}
        policy = self.store.operation(op.id).policy_version
        fp = self.mapping_fp(op.id)
        for task in self.tasks(op):
            r = run if (run is not None and run.task == task) else self.store.last_run(op.id, task)
            if r is None or r.inputs != current_inputs or r.mapping_fp != fp or r.policy_version != policy:
                return False
        return True

    # ------------------------------------------------------------------ output
    def cases_for(self, op: Operation, include_output: bool = True) -> list[Case]:
        """Source cases of every engine, plus cases for issues introduced in the proposed output."""
        task = self.task(op)
        out: list[Case] = []
        for t in self.tasks(op):
            out += self.store.cases(op.id, t)
        if op.kind == OperationKind.ATTENDANCE and "leave" not in self.tasks(op):
            out += self.store.cases(op.id, "leave")  # kept visible after the leave file is removed
        return out + self.store.cases(op.id, task + ".output") if include_output else out

    def proposed_output(
        self, op: Operation, datasets: dict[str, Dataset], include_output: bool = True
    ) -> ProposedOutput:
        cases = self.cases_for(op, include_output)
        if op.kind == OperationKind.PAYROLL:
            return build_payroll_output(datasets["current"], cases)
        from hrflow.operations.attendance import build_attendance_output

        return build_attendance_output(
            datasets["attendance"], cases, self.store.mappings(op.id).get("attendance", {})
        )

    def recheck(self, op: Operation, datasets: dict[str, Dataset], output: ProposedOutput) -> TaskResult:
        """Run the same engine on the proposed output (pure; worker thread)."""
        t = self.inputs(op, datasets)
        if op.kind == OperationKind.PAYROLL:
            cur = proposed_dataset(datasets["current"], output)
            return precheck_payroll(
                cur, payroll_config(t), t.one("previous"), t.one("overtime"), t.one("master")
            )
        from hrflow.operations.attendance import recheck_attendance

        return recheck_attendance(self, op, datasets, output)

    def recheck_sync(self, op: Operation, datasets: dict[str, Dataset]) -> tuple[ProposedOutput, TaskResult]:
        """Re-check the proposed output with the same engine and record what the corrections introduced.

        Issues found in the output built from the *source* decisions that no source case covers become
        cases of ``<task>.output`` (so they can be reviewed and corrected like any other). Returns the
        full proposed output (all accepted decisions) and its re-check result.
        """
        task = self.task(op)
        started = now_iso()
        source_cases = self.store.cases(op.id, task)
        base = self.proposed_output(op, datasets, include_output=False)
        res1 = self.recheck(op, datasets, base)
        counts = {s.value: res1.count(s) for s in Severity}
        files = self.store.active_files(op.id)
        run = self.store.add_run(
            op.id,
            task,
            "output_recheck",
            started,
            {r: files[r].sha256 for r in datasets if r in files},
            self.mapping_fp(op.id),
            op.policy_version,
            counts,
            len(res1.findings),
        )
        role_of = {ds.label: r for r, ds in datasets.items()}
        C.sync_cases(self.store, op.id, task + ".output", res1, role_of, run.id, {c.id for c in source_cases})
        full = self.proposed_output(op, datasets)
        output_fixes = [
            c
            for c in self.store.cases(op.id, task + ".output")
            if c.state == CaseState.ACCEPTED and c.correction != Correction.NONE
        ]
        if not output_fixes:  # same data as the first re-check: no need to run the engine again
            return full, res1
        return full, self.recheck(op, datasets, full)

    def unresolved_in_output(
        self, op: Operation, datasets: dict[str, Dataset], result: TaskResult
    ) -> list[str]:
        """Critical issues the corrections introduced (no source case) that are not resolved yet.

        Findings that a source case covers are reported by the critical-findings gate, not here.
        """
        task = self.task(op)
        role_of = {ds.label: r for r, ds in datasets.items()}
        crit = [f for f in result.findings if C.rule_of(f.code, str(f.severity))[2]]
        if not crit:
            return []
        source = {c.id for c in self.store.cases(op.id, task)}
        resolved = {c.id for c in self.cases_for(op) if c.resolved}
        src_ids = C.case_ids(op.id, task, crit, role_of)
        out_ids = C.case_ids(op.id, task + ".output", crit, role_of)
        return [o for s, o in zip(src_ids, out_ids, strict=True) if s not in source and o not in resolved]

    def ineffective_corrections(
        self, op: Operation, datasets: dict[str, Dataset], result: TaskResult
    ) -> list[str]:
        """Accepted corrections whose finding is still present in the re-checked output (OPS-D02).

        A corrected value or time that leaves the same problem in place (for example a check-out
        before the check-in of a night shift) does not resolve the case. An accepted salary change
        that still exceeds the threshold is a deliberate decision and is not counted.
        """
        role_of = {ds.label: r for r, ds in datasets.items()}
        task = self.task(op)
        present = set(C.case_ids(op.id, task, result.findings, role_of))
        present |= set(C.case_ids(op.id, task + ".output", result.findings, role_of))
        return [
            c.id
            for c in self.cases_for(op)
            if c.state == CaseState.ACCEPTED
            and c.correction in (Correction.VALUE, Correction.TIME)
            and c.code not in C.DELIBERATE_CODES
            and c.id in present
        ]

    # ------------------------------------------------------------------ dependency fingerprint
    def dependency_fp(self, op_id: str) -> str:
        """Hash of everything a package depends on: files, mappings, policy, decisions, Bridge profile."""
        op = self.store.operation(op_id)
        files = {r: f.sha256 for r, f in self.store.active_files(op_id).items()}
        decided = [
            (c.id, str(c.state), c.proposed_value, c.retain_row, c.exception_reason)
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

    # ------------------------------------------------------------------ closing state
    def refresh_state(self, op_id: str, datasets: dict[str, Dataset] | None = None) -> ClosingState:
        """Derive the closing state from recorded data only (never from what was merely viewed)."""
        from hrflow.operations.closing import evaluate

        op = self.store.operation(op_id)
        files = self.store.active_files(op_id)
        packages = self.store.packages(op_id)
        latest = packages[0] if packages else None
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
        else:
            report = evaluate(self, op, datasets)
            if report.ready:
                state = ClosingState.READY
            elif self.store.last_run(op_id, self.task(op)) is not None:
                state = ClosingState.REVIEW_REQUIRED
            else:
                state = ClosingState.IN_PROGRESS
        self.store.set_closing_state(op_id, state)
        return state

    # ------------------------------------------------------------------ helpers
    def case_counts(self, op: Operation) -> C.CaseCounts:
        return C.counts(self.cases_for(op))

    def outstanding(self, op: Operation) -> list[Case]:
        return [c for c in self.cases_for(op) if c.state != CaseState.CLOSED and not c.resolved]

    def required_missing(self, op: Operation) -> list[str]:
        files = self.store.active_files(op.id)
        return [r for r in required_roles(op.kind) if r not in files]

    def stamp(self) -> str:
        return now_iso()
