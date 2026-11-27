"""One summary of the work in hand, read from the local operations store.

Every Selvedge screen that shows the same figure reads it from here: the dashboard's woven chart and
its value cells, the rail's workspace line, the closing balance and the evidence popovers. Nothing is
estimated or sampled: counts come from the recorded cases and the last recorded match run, and money
comes from the engine's own Decimal difference on each open amount case (``params["difference"]``,
max - min across the sources, written by ``reconcile.engine``).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from hrflow.operations.model import OUTSTANDING, RESOLVED, Case, Operation
from hrflow.operations.store import OperationStore

# the thread colour a source wears, by what its role says it holds (employees / payroll / attendance)
_TONES = (
    ("attend", "gold"),
    ("leave", "gold"),
    ("punch", "gold"),
    ("pay", "iris"),
    ("salar", "iris"),
    ("wage", "iris"),
    ("gosi", "iris"),
    ("employ", "sec"),
    ("master", "sec"),
    ("staff", "sec"),
    ("hr", "sec"),
)


def tone_for(role: str, name: str, index: int) -> str:
    text = f"{role} {name}".lower()
    for needle, tone in _TONES:
        if needle in text:
            return tone
    return ("sec", "iris", "gold")[index % 3]


@dataclass
class Source:
    role: str
    name: str
    file_name: str
    rows: int
    registered_at: str
    tone: str


@dataclass
class OpenCase:
    id: str
    code: str
    state: str
    critical: bool
    employee_key: str | None
    employee_name: str | None
    column: str | None
    source_label: str
    row: int | None
    values: dict[str, str]  # source role -> value as written in that source
    at: dict[str, int]  # source role -> source row
    difference: Decimal | None  # amount cases only, from the engine
    day: str | None
    updated_at: str
    delta: Decimal | None = None  # signed change (current - previous) where the engine records one
    pct: str | None = None  # the engine's percentage against the previous value (None when it was 0)

    @property
    def is_amount(self) -> bool:
        return self.difference is not None


@dataclass
class Event:
    at: str  # ISO timestamp
    kind: str  # "file" | "run" | "decision"
    title_key: str
    detail: str


@dataclass
class WorkSummary:
    op: Operation | None
    sources: list[Source] = field(default_factory=list)
    entities: int | None = None  # employees found across the sources (last match run)
    in_all: int | None = None
    comparisons: int | None = None
    differences: int | None = None
    last_run_at: str = ""
    cases_total: int = 0
    resolved: int = 0
    open_cases: list[OpenCase] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)

    # ---------------------------------------------------------------- derived, one definition each
    @property
    def open_count(self) -> int:
        return len(self.open_cases)

    @property
    def open_employees(self) -> int:
        """Distinct employees with at least one open case (cases without an employee count once each)."""
        keys = {c.employee_key for c in self.open_cases if c.employee_key}
        return len(keys) + sum(1 for c in self.open_cases if not c.employee_key)

    @property
    def cleared(self) -> int | None:
        """Employees with nothing left to decide: found employees minus employees with open cases."""
        if self.entities is None:
            return None
        keyed = {c.employee_key for c in self.open_cases if c.employee_key}
        return max(0, self.entities - len(keyed))

    @property
    def variance(self) -> Decimal:
        """Sum of the engine's differences over open amount cases (never estimated)."""
        return sum((c.difference for c in self.open_cases if c.difference is not None), Decimal(0))

    @property
    def amount_cases(self) -> list[OpenCase]:
        return [c for c in self.open_cases if c.difference is not None]

    @property
    def counts_employees(self) -> bool:
        """True when the job recorded how many employees it found (a comparison); closing checks
        count cases instead, and the chart says so."""
        return self.entities is not None

    @property
    def kind(self) -> str:
        return str(self.op.kind) if self.op is not None else ""

    def fingerprint(self) -> str:
        """Changes whenever a figure on the chart would change (to replay only what moved)."""
        return f"{self.op.id if self.op else ''}|{self.cleared}|{self.open_count}|{self.variance}"


def _decimal(text: Any) -> Decimal | None:
    if text is None:
        return None
    try:
        d = Decimal(str(text))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _open_case(c: Case, names: dict[str, str]) -> OpenCase:
    p = c.params or {}
    values = {str(k): "" if v is None else str(v) for k, v in (p.get("values") or {}).items()}
    at = {str(k): int(v) for k, v in (p.get("at") or {}).items() if isinstance(v, int | float)}
    diff = delta = None
    pct: str | None = None
    if c.code == "RECON_AMOUNT_MISMATCH":
        diff = _decimal(p.get("difference"))  # max - min across the sources
    elif c.code == "PAYROLL_UNEXPECTED_CHANGE":
        delta = _decimal(p.get("difference"))  # current - previous
        diff = abs(delta) if delta is not None else None
        pct = None if p.get("pct") in (None, "n/a") else str(p.get("pct"))
        values = {"previous": str(p.get("previous", "")), "current": str(p.get("current", ""))}
    return OpenCase(
        id=c.id,
        code=c.code,
        state=str(c.state),
        critical=bool(c.critical),
        employee_key=c.employee_key,
        employee_name=names.get(c.employee_key or ""),
        column=c.column,
        source_label=c.source_label,
        row=c.row,
        values=values,
        at=at,
        difference=diff,
        day=c.date,
        updated_at=c.updated_at,
        delta=delta,
        pct=pct,
    )


def latest_operation(store: OperationStore, kinds: tuple[str, ...] | None = None) -> Operation | None:
    ops = [o for o in store.operations(kinds) if str(o.closing_state) != "package_prepared"]
    if not ops:
        ops = store.operations(kinds)
    return max(ops, key=lambda o: o.updated_at) if ops else None


def summarize(store: OperationStore, op: Operation | None) -> WorkSummary:
    if op is None:
        return WorkSummary(op=None)
    s = WorkSummary(op=op)
    files = store.active_files(op.id)
    for i, (role, f) in enumerate(files.items()):
        s.sources.append(
            Source(
                role,
                f.file_name,
                f.file_name,
                int(f.rows or 0),
                f.registered_at,
                tone_for(role, f.file_name, i),
            )
        )
    runs = [r for r in store.runs(op.id) if r.purpose == "source"]
    if runs:
        last = max(runs, key=lambda r: r.started_at)
        s.last_run_at = last.finished_at or last.started_at
        counts = last.counts or {}
        if "entities" in counts:
            s.entities = int(counts.get("entities", 0))
            s.in_all = int(counts.get("in_all", 0))
            s.comparisons = int(counts.get("comparisons", 0))
            s.differences = int(counts.get("differences", 0))
    cases = store.cases(op.id)
    names = store.names(op.id)
    s.cases_total = len(cases)
    s.resolved = sum(1 for c in cases if c.state in RESOLVED)
    s.open_cases = [_open_case(c, names) for c in cases if c.state in OUTSTANDING]
    # activity: what actually happened, newest first
    ev: list[Event] = []
    for f in files.values():
        ev.append(Event(f.registered_at, "file", "act.file", f.file_name))
    for r in runs:
        ev.append(Event(r.finished_at or r.started_at, "run", "act.run", str(r.findings)))
    for d in store.all_decisions(op.id):
        ev.append(Event(d.at, "decision", "act.decision", d.case_id))
    s.events = sorted(ev, key=lambda e: e.at, reverse=True)
    return s


def when(iso: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
