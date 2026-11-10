"""Reconciliation engine: identity matching and field-level comparison (pure, no I/O).

Rules that protect against wrong conclusions:

* Records are linked **only by identifiers** the user mapped and allowed (employee ID, national /
  residence ID, or a source-specific number that two sources explicitly share by name). Names never
  link records; they are only used to flag a link that looks doubtful and to offer a hint.
* Identifiers are compared as text: leading zeros are significant ("000214" is not "214").
* A group of records that cannot be one employee without contradiction (two different national IDs
  under one employee number, one record matching two records of another source) is **held**: nothing
  is compared for it until a person decides to link or to keep the records apart.
* Values are compared only when both columns are mapped to the same meaning. Different pay
  definitions are never compared unless the user added an explicit comparison rule.
* The engine never says which value is right. A finding carries every value with its source.
* Differences that the export dates explain (an employee hired after an older export, a termination
  between two exports) are reported as information, not as conflicts.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

import polars as pl

from hrflow.core.models import ROW_COL, Finding, InputSummary, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.reconcile.schema import (
    AMOUNTS,
    COMPARED_FIELDS,
    FIELDS,
    FINDING_FIELD_CODE,
    ID_EMPLOYEE,
    SENSITIVE_IDS,
    STATUS_ACTIVE,
    STATUS_INACTIVE,
    SourceSpec,
    mask_id,
    name_tokens,
    norm_id,
    norm_status,
    norm_text,
    options_of,
    script_of,
)
from hrflow.validation import values as V

TASK = "reconcile"
SUSPECT_MIN_RECORDS = 20
SUSPECT_MATCH_RATE = 0.02


@dataclass
class SourceTable:
    spec: SourceSpec
    df: pl.DataFrame  # text columns + ROW_COL
    label: str = ""  # file name [sheet]


@dataclass
class DecisionContext:
    """Recorded decisions the engine must honour on the next run."""

    links: dict[str, tuple[str, str]] = field(default_factory=dict)
    """entity key -> (identity signature the decision was made on, "link" | "separate")"""
    confirmed_sources: set[str] = field(default_factory=set)
    """source roles whose "almost nothing matches" warning was confirmed as real"""

    def fingerprint(self) -> str:
        raw = repr((sorted(self.links.items()), sorted(self.confirmed_sources)))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class Entity:
    key: str  # reference shown to the user (employee ID, or a masked identifier)
    ids: dict[str, str]  # key name -> identifier value (in memory only)
    rows: dict[str, list[int]]  # source role -> source row numbers
    pos: dict[str, list[int]]  # source role -> positions in the source frame
    state: str = "matched"  # matched | linked | separated | conflict

    @property
    def held(self) -> bool:
        return self.state == "conflict"


@dataclass
class ReconResult:
    result: TaskResult
    entities: list[Entity]
    stats: dict[str, int]
    source_stats: dict[str, dict[str, int]]
    roles: list[str]
    full_roles: list[str] = field(default_factory=list)  # sources expected to list every employee

    @property
    def findings(self) -> list[Finding]:
        return self.result.findings


# ---------------------------------------------------------------------------- helpers
class _DSU:
    def __init__(self, n: int) -> None:
        self.p = list(range(n))

    def find(self, x: int) -> int:
        p = self.p
        while p[x] != x:
            p[x] = p[p[x]]
            x = p[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.p[rb] = ra
            else:
                self.p[ra] = rb


def _dec_text(d: Decimal) -> str:
    s = format(d, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def _sig(pairs: list[tuple[str, str]]) -> str:
    """Canonical text of the compared values: changes exactly when a compared value changes."""
    return "|".join(f"{r}={v}" for r, v in sorted(pairs))


def _name_hash(text: str | None) -> str:
    return "#" + hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:6]


@dataclass
class _Src:
    """A source prepared for matching and comparison (columns as Python lists)."""

    spec: SourceSpec
    label: str
    rows: list[int]
    ids: dict[str, list[str | None]]  # key name -> identifier per record
    id_type: dict[str, str]  # key name -> identifier type
    raw: dict[str, list[str | None]] = field(default_factory=dict)  # field -> raw text
    norm: dict[str, list[Any]] = field(default_factory=dict)  # field -> comparison key
    dates: dict[str, list[dt.date | None]] = field(default_factory=dict)
    amounts_raw: dict[str, list[str | None]] = field(default_factory=dict)
    amounts: dict[str, list[Decimal | None]] = field(default_factory=dict)
    as_of: dt.date | None = None

    @property
    def role(self) -> str:
        return self.spec.role


def _clean(values: list[Any]) -> list[str | None]:
    out: list[str | None] = []
    for v in values:
        if v is None:
            out.append(None)
        else:
            s = str(v).strip()
            out.append(s or None)
    return out


def _parse_date(text: str | None) -> dt.date | None:
    if not text:
        return None
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError:
        return None


def _equivalence_maps(options: dict[str, Any]) -> dict[str, dict[str, str]]:
    """field -> {normalised value: representative} from the user's recorded equivalences."""
    out: dict[str, dict[str, str]] = {}
    for fld, groups in (options.get("equivalents") or {}).items():
        m: dict[str, str] = {}
        for group in groups or []:
            keys = [k for k in (norm_text(v) for v in group) if k]
            if len(keys) < 2:
                continue
            # merge with a class that already contains one of the values
            rep = next((m[k] for k in keys if k in m), None)
            if rep is None and fld == "status":
                known = [norm_status(k) for k in keys]
                rep = next((c for c in known if c and not c.startswith("other:")), None)
            rep = rep or "eq:" + keys[0]
            for k in keys:
                m[k] = rep
        if m:
            out[fld] = m
    return out


def _prepare(
    t: SourceTable, options: dict[str, Any], eq: dict[str, dict[str, str]], findings: list[Finding]
) -> _Src:
    spec, df = t.spec, t.df
    rows = df[ROW_COL].to_list() if ROW_COL in df.columns else list(range(2, df.height + 2))
    src = _Src(spec, t.label or spec.name, rows, {}, {}, as_of=_parse_date(spec.as_of))
    for id_type in options["match_keys"]:
        col = spec.ids.get(id_type)
        if not col or col not in df.columns:
            continue
        key_name = spec.key_name(id_type)
        if key_name == "alt:":
            continue  # a source-specific number without a name cannot link to anything
        src.ids[key_name] = [norm_id(v) for v in df[col].to_list()]
        src.id_type[key_name] = id_type
    for fld, col in spec.fields.items():
        if col not in df.columns:
            continue
        raw = _clean(df[col].to_list())
        src.raw[fld] = raw
        kind = FIELDS[fld]
        if kind == "date":
            parsed = V.parse_dates(df[col], spec.date_format or "auto")
            dates = parsed.dates.to_list()
            src.dates[fld] = dates
            src.norm[fld] = [None if d is None else d.isoformat() for d in dates]
            bad = [i for i, (r, d) in enumerate(zip(raw, dates, strict=True)) if r is not None and d is None]
            if bad:
                findings.append(
                    Finding(
                        "RECON_UNPARSED_VALUES",
                        Severity.WARNING,
                        {"field": fld, "count": len(bad), "column": col, "kind": "date"},
                        source=spec.name,
                        row=rows[bad[0]],
                        column=fld,
                        value=str(len(bad)),
                    )
                )
        elif kind == "status":
            m = eq.get("status")
            src.norm[fld] = [norm_status(v, m) for v in raw]
        elif kind == "text":
            m = eq.get(fld, {})
            keys = [norm_text(v) for v in raw]
            src.norm[fld] = [m.get(k, k) if k is not None else None for k in keys]
        else:  # name
            src.norm[fld] = [norm_text(v) for v in raw]
    for definition, col in spec.amounts.items():
        if col not in df.columns:
            continue
        raw = _clean(df[col].to_list())
        vals = [V.parse_decimal(v) if v is not None else None for v in raw]
        src.amounts_raw[definition] = raw
        src.amounts[definition] = vals
        bad = [i for i, (r, d) in enumerate(zip(raw, vals, strict=True)) if r is not None and d is None]
        if bad:
            findings.append(
                Finding(
                    "RECON_UNPARSED_VALUES",
                    Severity.WARNING,
                    {"field": f"amount:{definition}", "count": len(bad), "column": col, "kind": "amount"},
                    source=spec.name,
                    row=rows[bad[0]],
                    column=f"amount:{definition}",
                    value=str(len(bad)),
                )
            )
    return src


# ---------------------------------------------------------------------------- engine
def reconcile(
    sources: list[SourceTable],
    options: dict[str, Any] | None = None,
    period_end: str | None = None,
    context: DecisionContext | None = None,
    progress: Progress = NULL_PROGRESS,
) -> ReconResult:
    opt = options_of(options)
    ctx = context or DecisionContext()
    findings: list[Finding] = []
    eq = _equivalence_maps(opt)
    srcs = [_prepare(t, opt, eq, findings) for t in sources]
    progress.update(0.15, "recon.stage.matching")
    by_role = {s.role: s for s in srcs}
    roles = [s.role for s in srcs]
    key_order = [k for k in dict.fromkeys(kn for s in srcs for kn in s.ids)]
    # the user's key order decides which identifier names an employee
    type_rank = {t: i for i, t in enumerate(opt["match_keys"])}
    key_order.sort(key=lambda kn: (type_rank.get(_type_of(kn), 99), kn))

    offsets: list[int] = []
    total = 0
    for s in srcs:
        offsets.append(total)
        total += len(s.rows)
    src_stats: dict[str, dict[str, int]] = {
        s.role: {"records": len(s.rows), "no_id": 0, "duplicates": 0, "matched": 0, "only_here": 0}
        for s in srcs
    }

    # ---- records without any usable identifier -------------------------------------------------
    has_id: list[list[bool]] = []
    for s in srcs:
        n = len(s.rows)
        flags = [False] * n
        for vals in s.ids.values():
            for i, v in enumerate(vals):
                if v is not None:
                    flags[i] = True
        has_id.append(flags)
        first_type = next((t for t in opt["match_keys"] if s.spec.ids.get(t)), ID_EMPLOYEE)
        for i, ok in enumerate(flags):
            if not ok:
                src_stats[s.role]["no_id"] += 1
                findings.append(
                    Finding(
                        "RECON_MISSING_IDENTIFIER",
                        Severity.ERROR,
                        {"id_type": first_type, "column": s.spec.ids.get(first_type, "")},
                        source=s.spec.name,
                        row=s.rows[i],
                        column=first_type,
                    )
                )

    # ---- duplicates inside one source, then links across sources -------------------------------
    dsu = _DSU(total)
    dup_seen: list[set[tuple[int, ...]]] = [set() for _ in srcs]
    for kn in key_order:
        first_node: dict[str, int] = {}
        for si, s in enumerate(srcs):
            id_vals = s.ids.get(kn)
            if id_vals is None:
                continue
            groups: dict[str, list[int]] = defaultdict(list)
            base = offsets[si]
            for i, v in enumerate(id_vals):
                if v is None:
                    continue
                groups[v].append(i)
                node = base + i
                other = first_node.setdefault(v, node)
                if other != node:
                    dsu.union(other, node)
            seen_groups = dup_seen[si]
            for v, idx in groups.items():
                if len(idx) < 2:
                    continue
                sig = tuple(idx)
                if sig in seen_groups:
                    continue  # the same rows already reported under another identifier
                seen_groups.add(sig)
                src_stats[s.role]["duplicates"] += len(idx)
                id_type = s.id_type[kn]
                findings.append(
                    Finding(
                        "RECON_DUPLICATE_ID",
                        Severity.ERROR,
                        {
                            "id_type": id_type,
                            "count": len(idx),
                            "rows": [s.rows[i] for i in idx],
                            "column": s.spec.ids.get(id_type, ""),
                        },
                        source=s.spec.name,
                        row=s.rows[idx[0]],
                        column=id_type,
                        key=mask_id(v) if id_type in SENSITIVE_IDS else v,
                    )
                )
    progress.update(0.35, "recon.stage.matching")

    # ---- components -> entities ----------------------------------------------------------------
    comps: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for si, s in enumerate(srcs):
        base = offsets[si]
        flags = has_id[si]
        for i in range(len(s.rows)):
            if flags[i]:
                comps[dsu.find(base + i)].append((si, i))

    entities: list[Entity] = []
    stats = {
        "entities": 0,
        "in_all": 0,
        "in_some": 0,
        "single_source": 0,
        "identity_conflicts": 0,
        "duplicate_groups": sum(1 for f in findings if f.code == "RECON_DUPLICATE_ID"),
        "no_identifier": sum(v["no_id"] for v in src_stats.values()),
        "comparisons": 0,
        "differences": 0,
        "explained_inactive": 0,
        "explained_timing": 0,
        "suppressed_presence": 0,
    }

    def record_ids(si: int, i: int) -> dict[str, str]:
        s = srcs[si]
        return {kn: v for kn, id_vals in s.ids.items() if (v := id_vals[i]) is not None}

    def entity_key(ids_by_key: dict[str, set[str]]) -> str:
        for kn in key_order:
            vals = ids_by_key.get(kn)
            if vals:
                v = min(vals)
                t = _type_of(kn)
                return v if t == ID_EMPLOYEE else mask_id(v)
        return "?"

    def make_entity(nodes: list[tuple[int, int]], state: str, suffix: str = "") -> Entity:
        ids_by_key: dict[str, set[str]] = defaultdict(set)
        rows: dict[str, list[int]] = defaultdict(list)
        pos: dict[str, list[int]] = defaultdict(list)
        for si, i in nodes:
            s = srcs[si]
            rows[s.role].append(s.rows[i])
            pos[s.role].append(i)
            for kn, v in record_ids(si, i).items():
                ids_by_key[kn].add(v)
        key = entity_key(ids_by_key) + suffix
        return Entity(key, {kn: min(v) for kn, v in ids_by_key.items()}, dict(rows), dict(pos), state)

    def split(nodes: list[tuple[int, int]]) -> list[list[tuple[int, int]]]:
        """Groups without contradicting identifiers ("keep these records apart").

        The group is divided by the lowest-priority identifier that has more than one value. A record
        that does not carry that identifier stays with the group it shares another identifier with -
        the one whose sharing record comes from the earliest source slot. Repeated until no group
        contradicts itself.
        """
        values: dict[str, set[str]] = defaultdict(set)
        for si, i in nodes:
            for kn, v in record_ids(si, i).items():
                values[kn].add(v)
        disputed = [kn for kn in key_order if len(values[kn]) > 1]
        if not disputed:
            return [sorted(nodes)]
        kn = disputed[-1]
        groups: dict[str, list[tuple[int, int]]] = defaultdict(list)
        loose: list[tuple[int, int]] = []
        for node in sorted(nodes):
            carried = record_ids(*node).get(kn)
            if carried is None:
                loose.append(node)
            else:
                groups[carried].append(node)
        own: list[list[tuple[int, int]]] = []
        for node in loose:
            mine = record_ids(*node)
            best: tuple[tuple[int, int], str] | None = None
            for v, members in groups.items():
                for other in members:
                    theirs = record_ids(*other)
                    if any(theirs.get(k2) == v2 for k2, v2 in mine.items()) and (
                        best is None or other < best[0]
                    ):
                        best = (other, v)
            if best is None:
                own.append([node])
            else:
                groups[best[1]].append(node)
        out: list[list[tuple[int, int]]] = list(own)
        for members in groups.values():
            out.extend(split(members))
        return out

    for nodes in comps.values():
        nodes.sort()
        ids_by_key: dict[str, set[str]] = defaultdict(set)
        per_role: dict[int, list[int]] = defaultdict(list)
        for si, i in nodes:
            per_role[si].append(i)
            for kn, v in record_ids(si, i).items():
                ids_by_key[kn].add(v)
        key_conflict = any(len(v) > 1 for v in ids_by_key.values())
        # several records of one source are a plain duplicate only when they carry identical identifiers
        multi = any(
            len(idx) > 1 and len({tuple(sorted(record_ids(si, i).items())) for i in idx}) > 1
            for si, idx in per_role.items()
        )
        if not key_conflict and not multi:
            entities.append(make_entity(nodes, "matched"))
            continue
        stats["identity_conflicts"] += 1
        key = entity_key(ids_by_key)
        parts: list[tuple[str, str]] = []
        detail: dict[str, list[dict[str, str]]] = defaultdict(list)
        at: dict[str, list[int]] = defaultdict(list)
        for si, i in nodes:
            s = srcs[si]
            shown = {
                _type_of(kn): (mask_id(v) if _type_of(kn) in SENSITIVE_IDS else v)
                for kn, v in record_ids(si, i).items()
            }
            detail[s.role].append(shown)
            at[s.role].append(s.rows[i])
            parts.append((s.role, ",".join(f"{k}:{v}" for k, v in sorted(shown.items()))))
        signature = "|".join(f"{r}={v}" for r, v in sorted(parts))
        linkable = not multi and all(len(idx) == 1 for idx in per_role.values())
        decided = ctx.links.get(key)
        decision = decided[1] if decided and decided[0] == signature else None
        if decision == "link" and not linkable:
            decision = None
        findings.append(
            Finding(
                "RECON_IDENTITY_CONFLICT",
                Severity.ERROR,
                {
                    "kind": "multi_record" if multi else "key_conflict",
                    "linkable": linkable,
                    "records": dict(detail),
                    "at": dict(at),
                    "sources": len(per_role),
                    "applied": decision or "",
                },
                key=key,
                column="identity",
                value=signature,
            )
        )
        if decision == "link":
            entities.append(make_entity(nodes, "linked"))
        elif decision == "separate":
            # split along the disputed identifiers; records that agree with each other stay together
            used_keys: set[str] = set()
            for members in sorted(split(nodes), key=lambda g: (-len(g), g)):
                ent = make_entity(members, "separated")
                if ent.key in used_keys:  # two people under one reference: tell them apart by source
                    ent.key = f"{ent.key}~{srcs[members[0][0]].role}"
                used_keys.add(ent.key)
                entities.append(ent)
        else:
            entities.append(make_entity(nodes, "conflict"))
    entities.sort(key=lambda e: e.key)
    progress.update(0.5, "recon.stage.comparing")

    # ---- a source that matches almost nothing: the identifier mapping is probably wrong ---------
    matched_records: dict[str, int] = dict.fromkeys(roles, 0)
    for e in entities:
        if len(e.rows) >= 2:
            for r, rr in e.rows.items():
                matched_records[r] += len(rr)
    suspects: set[str] = set()
    biggest_other = {
        s.role: max((sum(has_id[j]) for j, o in enumerate(srcs) if o.role != s.role), default=0) for s in srcs
    }
    for si, s in enumerate(srcs):
        with_id = sum(has_id[si])
        src_stats[s.role]["matched"] = matched_records[s.role]
        if (
            len(srcs) >= 2
            and with_id >= SUSPECT_MIN_RECORDS
            and biggest_other[s.role] >= SUSPECT_MIN_RECORDS
            and matched_records[s.role] / with_id < SUSPECT_MATCH_RATE
        ):
            confirmed = s.role in ctx.confirmed_sources
            findings.append(
                Finding(
                    "RECON_MAPPING_SUSPECT",
                    Severity.ERROR,
                    {
                        "records": with_id,
                        "matched": matched_records[s.role],
                        "identifiers": ", ".join(c for c in s.spec.ids.values() if c),
                        "applied": "confirmed" if confirmed else "",
                    },
                    source=s.spec.name,
                    column="identifiers",
                    value=f"{matched_records[s.role]}/{with_id}",
                )
            )
            if not confirmed:
                suspects.add(s.role)

    # ---- hints for employees found in one source only (never used to link) ----------------------
    singles_by_role: dict[str, list[Entity]] = defaultdict(list)
    for e in entities:
        if len(e.rows) == 1 and not e.held:
            singles_by_role[next(iter(e.rows))].append(e)
    hint_zero: dict[str, dict[str, list[Entity]]] = {}
    hint_name: dict[str, dict[str, list[Entity]]] = {}
    for role, items in singles_by_role.items():
        z: dict[str, list[Entity]] = defaultdict(list)
        nm: dict[str, list[Entity]] = defaultdict(list)
        names = by_role[role].norm.get("name")
        for e in items:
            emp = e.ids.get(ID_EMPLOYEE)
            if emp:
                z[emp.lstrip("0") or "0"].append(e)
            if names is not None and len(e.pos[role]) == 1:
                n = names[e.pos[role][0]]
                if n:
                    nm[n].append(e)
        hint_zero[role], hint_name[role] = z, nm

    def name_of(e: Entity) -> str | None:
        for r, pp in e.pos.items():
            names = by_role[r].norm.get("name")
            if names is not None and len(pp) == 1 and names[pp[0]]:
                return names[pp[0]]
        return None

    full_roles = [s.role for s in srcs if s.spec.coverage == "full"]
    tol = _tolerance(opt.get("amount_tolerance"))
    ref = _parse_date(period_end)
    rules = [r for r in (opt.get("amount_rules") or []) if r.get("left") in AMOUNTS and r.get("right")]
    n_entities = len(entities)

    for n, e in enumerate(entities):
        if n % 2000 == 0:
            progress.update(0.5 + 0.45 * n / max(n_entities, 1), "recon.stage.comparing")
        if e.held:
            continue
        present = list(e.rows)
        stats["entities"] += 1
        if len(present) == 1:
            stats["single_source"] += 1
            src_stats[present[0]]["only_here"] += len(e.rows[present[0]])
        elif all(m in e.rows for m in full_roles):
            stats["in_all"] += 1  # in every source that is expected to list everyone
        else:
            stats["in_some"] += 1
        single = {r: pp[0] for r, pp in e.pos.items() if len(pp) == 1}  # duplicated records are not compared

        # -- statuses and dates used by the presence rules
        status_by_role = {
            r: by_role[r].norm["status"][p]
            for r, p in single.items()
            if "status" in by_role[r].norm and by_role[r].norm["status"][p] is not None
        }
        classes = set(status_by_role.values())
        inactive_everywhere = bool(classes) and classes == {STATUS_INACTIVE}
        hires = [
            d
            for r, p in single.items()
            if "hire_date" in by_role[r].dates and (d := by_role[r].dates["hire_date"][p]) is not None
        ]
        terms = [
            d
            for r, p in single.items()
            if "termination_date" in by_role[r].dates
            and (d := by_role[r].dates["termination_date"][p]) is not None
        ]
        hire = min(hires, default=None)
        term = max(terms, default=None)

        # -- presence
        if len(roles) >= 2:
            for m in full_roles:
                if m in e.rows:
                    continue
                if m in suspects or (len(present) == 1 and present[0] in suspects):
                    stats["suppressed_presence"] += 1
                    continue
                if opt["status_aware"] and (
                    inactive_everywhere
                    or (
                        opt["snapshot_aware"]
                        and _left_before(status_by_role, by_role, term, by_role[m].as_of)
                    )
                ):
                    stats["explained_inactive"] += 1
                    continue
                ms = by_role[m]
                params: dict[str, Any] = {
                    "present": sorted(present),
                    "at": {r: e.rows[r] for r in sorted(present)},
                }
                if opt["snapshot_aware"] and ms.as_of is not None and hire is not None and hire > ms.as_of:
                    stats["explained_timing"] += 1
                    params.update({"hire_date": hire.isoformat(), "as_of": ms.as_of.isoformat()})
                    findings.append(
                        Finding(
                            "RECON_NOT_IN_SOURCE_TIMING",
                            Severity.INFO,
                            params,
                            source=ms.spec.name,
                            key=e.key,
                            value="present=" + ",".join(sorted(present)),
                        )
                    )
                    continue
                # hints: a record in the missing source that may be the same person under another ID
                emp = e.ids.get(ID_EMPLOYEE)
                if emp is not None:
                    cands = [
                        c
                        for c in hint_zero.get(m, {}).get(emp.lstrip("0") or "0", [])
                        if c.ids.get(ID_EMPLOYEE) != emp
                    ]
                    if len(cands) == 1:
                        params.update({"hint": "leading_zeros", "hint_key": cands[0].key})
                if "hint" not in params:
                    own_name = name_of(e)
                    cands = hint_name.get(m, {}).get(own_name, []) if own_name else []
                    if len(cands) == 1:
                        params.update({"hint": "same_name", "hint_key": cands[0].key})
                # the dates matter only when no source of the same date as the missing one lists the employee
                as_ofs = {r: d for r in [*present, m] if (d := by_role[r].as_of) is not None}
                if ms.as_of is not None and as_ofs and all(as_ofs.get(r) != ms.as_of for r in present):
                    params["as_of_all"] = {r: d.isoformat() for r, d in as_ofs.items()}
                findings.append(
                    Finding(
                        "RECON_NOT_IN_SOURCE",
                        Severity.REVIEW,
                        params,
                        source=ms.spec.name,
                        key=e.key,
                        value="present=" + ",".join(sorted(present)),
                    )
                )
                stats["differences"] += 1

        if len(single) < 2:
            if opt["contract_checks"] and ref is not None:
                _contract(e, single, by_role, classes, ref, findings)
            continue

        # -- fields
        for fld in COMPARED_FIELDS:
            fvals: list[tuple[str, str | None, Any]] = [
                (r, by_role[r].raw[fld][p], by_role[r].norm[fld][p])
                for r, p in single.items()
                if fld in by_role[r].norm and by_role[r].norm[fld][p] is not None
            ]
            if len(fvals) < 2:
                continue
            stats["comparisons"] += 1
            if len({v[2] for v in fvals}) == 1:
                continue
            kind = FIELDS[fld]
            params = {
                "field": fld,
                "values": {r: raw for r, raw, _n in fvals},
                "columns": {r: by_role[r].spec.fields[fld] for r, _raw, _n in fvals},
                "at": {r: e.rows[r][0] for r, _raw, _n in fvals},
            }
            as_ofs = {r: d for r, _raw, _n in fvals if (d := by_role[r].as_of) is not None}
            if len(set(as_ofs.values())) > 1:
                params["as_of"] = {r: d.isoformat() for r, d in as_ofs.items()}
            code = FINDING_FIELD_CODE[kind]
            severity = Severity.REVIEW if kind != "text" else Severity.WARNING
            if kind == "status":
                params["classes"] = {r: n for r, _raw, n in fvals}
                if opt["snapshot_aware"] and _status_timing(fvals, by_role, term):
                    code, severity = "RECON_STATUS_TIMING", Severity.INFO
                    stats["explained_timing"] += 1
                    if term is not None:
                        params["termination_date"] = term.isoformat()
            sig_vals = [(r, str(n) if kind != "text" else (norm_text(raw) or "")) for r, raw, n in fvals]
            findings.append(Finding(code, severity, params, key=e.key, column=fld, value=_sig(sig_vals)))
            if severity != Severity.INFO:
                stats["differences"] += 1

        # -- pay, by definition
        for definition in AMOUNTS:
            avals: list[tuple[str, str | None, Decimal]] = [
                (r, by_role[r].amounts_raw[definition][p], amount)
                for r, p in single.items()
                if definition in by_role[r].amounts
                and (amount := by_role[r].amounts[definition][p]) is not None
            ]
            if len(avals) < 2:
                continue
            stats["comparisons"] += 1
            nums = [d for _r, _raw, d in avals]
            if max(nums) - min(nums) <= tol:
                continue
            findings.append(
                Finding(
                    "RECON_AMOUNT_MISMATCH",
                    Severity.REVIEW,
                    {
                        "field": f"amount:{definition}",
                        "definition": definition,
                        "values": {r: raw for r, raw, _d in avals},
                        "columns": {r: by_role[r].spec.amounts[definition] for r, _raw, _d in avals},
                        "at": {r: e.rows[r][0] for r, _raw, _d in avals},
                        "difference": _dec_text(max(nums) - min(nums)),
                    },
                    key=e.key,
                    column=f"amount:{definition}",
                    value=_sig([(r, _dec_text(d)) for r, _raw, d in avals]),
                )
            )
            stats["differences"] += 1

        # -- the user's own comparison rules between pay definitions
        for rule in rules:
            left, right = rule["left"], [d for d in rule["right"] if d in AMOUNTS]
            entries: list[tuple[str, str, Decimal]] = []
            for r, p in single.items():
                a = by_role[r].amounts
                if left in a and (lv := a[left][p]) is not None:
                    entries.append((r, left, lv))
                summed = [x for d in right if d in a and (x := a[d][p]) is not None]
                if right and len(summed) == len(right):
                    entries.append((r, "+".join(right), sum(summed, Decimal(0))))
            if not any(lbl == left for _r, lbl, _v in entries) or not any(
                lbl != left for _r, lbl, _v in entries
            ):
                continue
            stats["comparisons"] += 1
            nums = [x for _r, _l, x in entries]
            if max(nums) - min(nums) <= tol:
                continue
            col = f"rule:{left}={'+'.join(right)}"
            findings.append(
                Finding(
                    "RECON_AMOUNT_RULE_MISMATCH",
                    Severity.REVIEW,
                    {
                        "field": col,
                        "left": left,
                        "right": right,
                        "entries": [[r, lbl, _dec_text(v)] for r, lbl, v in entries],
                        "at": {r: e.rows[r][0] for r, _l, _v in entries},
                        "difference": _dec_text(max(nums) - min(nums)),
                    },
                    key=e.key,
                    column=col,
                    value="|".join(f"{r}:{lbl}={_dec_text(v)}" for r, lbl, v in sorted(entries)),
                )
            )
            stats["differences"] += 1

        # -- a link whose names share nothing deserves a second look
        if opt["name_check"]:
            named = [
                (r, person)
                for r, p in single.items()
                if "name" in by_role[r].raw and (person := by_role[r].raw["name"][p])
            ]
            by_script: dict[str, list[tuple[str, set[str], str]]] = defaultdict(list)
            for r, person in named:
                toks = name_tokens(person)
                if toks:
                    by_script[script_of(person)].append((r, toks, person))
            for group in by_script.values():
                if len(group) < 2:
                    continue
                clash = any(not (a[1] & b[1]) for i, a in enumerate(group) for b in group[i + 1 :])
                if clash:
                    findings.append(
                        Finding(
                            "RECON_NAME_MISMATCH",
                            Severity.REVIEW,
                            {
                                "field": "name",
                                "roles": [g[0] for g in group],
                                "columns": {g[0]: by_role[g[0]].spec.fields["name"] for g in group},
                                "at": {g[0]: e.rows[g[0]][0] for g in group},
                            },
                            key=e.key,
                            column="name",
                            value=_sig([(g[0], _name_hash(norm_text(g[2]))) for g in group]),
                        )
                    )
                    stats["differences"] += 1
                    break

        if opt["contract_checks"] and ref is not None:
            _contract(e, single, by_role, classes, ref, findings)

    progress.update(1.0, "recon.stage.done", force=True)
    result = TaskResult(
        TASK,
        inputs=[
            InputSummary(s.label, "", None, len(s.rows), len(s.spec.mapped_columns()), s.role) for s in srcs
        ],
        findings=findings,
        stats={"input_records": total, "unresolved": len(findings)},
    )
    return ReconResult(result, entities, stats, src_stats, roles, full_roles)


def _type_of(key_name: str) -> str:
    return "alt_id" if key_name.startswith("alt:") else key_name


def _tolerance(raw: Any) -> Decimal:
    try:
        d = Decimal(str(raw if raw not in (None, "") else "0"))
    except InvalidOperation:
        return Decimal(0)
    return d if d.is_finite() and d >= 0 else Decimal(0)


def _status_timing(vals: list[tuple[str, Any, Any]], by_role: dict[str, _Src], term: dt.date | None) -> bool:
    """True when the export dates explain an active / inactive difference.

    Every source that says "inactive" was exported later than every source that says "active", and a
    termination date is on record that falls after the older exports. Without a termination date the
    difference stays a conflict (the dates are shown, but they prove nothing).
    """
    classes = {n for _r, _raw, n in vals}
    if classes != {STATUS_ACTIVE, STATUS_INACTIVE}:
        return False
    active = [by_role[r].as_of for r, _raw, n in vals if n == STATUS_ACTIVE]
    inactive = [by_role[r].as_of for r, _raw, n in vals if n == STATUS_INACTIVE]
    if any(d is None for d in active) or any(d is None for d in inactive):
        return False
    newest_active = max(d for d in active if d is not None)
    oldest_inactive = min(d for d in inactive if d is not None)
    if not newest_active < oldest_inactive:
        return False
    return term is not None and term > newest_active


def _left_before(
    status_by_role: dict[str, Any],
    by_role: dict[str, _Src],
    term: dt.date | None,
    as_of_missing: dt.date | None,
) -> bool:
    """True when an employee's absence from a source is explained by their leaving.

    The newest export that knows a status says the employee left, and the source that does not list
    them was exported on or after the leaving - so it is right not to list them. An *older* export that
    still calls the employee active does not make the absence a finding.
    """
    if as_of_missing is None or not status_by_role:
        return False
    dated = {r: by_role[r].as_of for r in status_by_role}
    known = [d for d in dated.values() if d is not None]
    if len(known) != len(dated):
        return False
    newest = max(known)
    if any(status_by_role[r] != STATUS_INACTIVE for r, d in dated.items() if d == newest):
        return False
    return as_of_missing >= (term if term is not None else newest)


def _contract(
    e: Entity,
    single: dict[str, int],
    by_role: dict[str, _Src],
    classes: set[Any],
    ref: dt.date,
    findings: list[Finding],
) -> None:
    """Contracts that ended before, or start after, the reconciliation period (information for follow-up)."""
    if STATUS_INACTIVE in classes:
        return
    for fld, code, severity, test in (
        ("contract_end", "RECON_CONTRACT_EXPIRED", Severity.WARNING, lambda d: d < ref),
        ("contract_start", "RECON_CONTRACT_FUTURE", Severity.INFO, lambda d: d > ref),
    ):
        hits = [
            (r, d)
            for r, p in single.items()
            if fld in by_role[r].dates and (d := by_role[r].dates[fld][p]) is not None and test(d)
        ]
        if not hits:
            continue
        findings.append(
            Finding(
                code,
                severity,
                {
                    "field": fld,
                    "values": {r: by_role[r].raw[fld][single[r]] for r, _d in hits},
                    "columns": {r: by_role[r].spec.fields[fld] for r, _d in hits},
                    "at": {r: e.rows[r][0] for r, _d in hits},
                    "found": min(d for _r, d in hits).isoformat(),
                    "reference": ref.isoformat(),
                },
                key=e.key,
                column=fld,
                value=_sig([(r, d.isoformat()) for r, d in hits]),
            )
        )
