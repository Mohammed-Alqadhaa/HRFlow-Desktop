"""Payroll column mapping review (release gate 2).

A wrong column mapping produces a mathematically correct but misleading payroll report, so the
mapping is treated as safety-critical configuration. This module is deterministic (header
synonyms + checks on the file's own values, no inference service) and is used in two places:

* the task page shows the review inline (what each column is used for, problems, explanations);
* :func:`hrflow.app.tasks.run_payroll` refuses to run while the review has a *block* issue, or a
  *confirm* issue that the user has not confirmed for exactly this mapping and these file schemas
  (``fingerprint``). A saved workflow keeps its confirmation and is re-checked against every new
  file: an unchanged schema runs without questions, a changed one is reviewed again.

Levels: ``block`` (cannot run), ``confirm`` (needs an explicit confirmation), ``info``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from hrflow.core.models import Dataset
from hrflow.core.roles import auto_map, candidates
from hrflow.validation import values as V

BLOCK, CONFIRM, INFO = "block", "confirm", "info"
SAMPLE = 5000  # values per column used for the plausibility checks (the run checks every row)
FORMULA_OK = 0.9  # share of rows where total == sum(components) to call the formula verified

FIXED_PAY_ROLES = ("salary", "housing", "transport", "other_allowance")


ROLE_LABELS = {
    "employee_id": "role.employee_id",
    "name": "role.name",
    "status": "role.status",
    "amount_columns": "role.amount_columns",
    "required_columns": "role.required_columns",
    "overtime_hours": "role.overtime_hours",
    "overtime_amount": "role.overtime_amount",
    "gross": "role.total_column",
    "components": "role.components",
    "termination_date": "role.termination_date",
}
# synonym roles used to look for alternative columns (ambiguity)
_AMBIGUITY: dict[str, dict[str, tuple[str, ...]]] = {
    "current": {
        "employee_id": ("employee_id",),
        "gross": ("gross",),
        "overtime_hours": ("overtime_hours",),
        "overtime_amount": ("overtime_amount",),
        "status": ("status",),
    },
    "overtime": {
        "employee_id": ("employee_id",),
        "overtime_hours": ("approved_ot_hours", "overtime_hours"),
        "overtime_amount": ("approved_ot_amount", "overtime_amount"),
    },
    "master": {"employee_id": ("employee_id",), "status": ("status",)},
}


@dataclass(frozen=True)
class MappingIssue:
    level: str
    key: str
    params: dict[str, Any] = field(default_factory=dict)
    slot: str = "current"

    def message(self, lang: str | None = None) -> str:
        from hrflow.i18n import tr

        p = {k: (tr(v, lang) if k.startswith("role") else v) for k, v in self.params.items()}
        return tr(self.key, lang, **p)


@dataclass
class MappingReview:
    issues: list[MappingIssue] = field(default_factory=list)
    summary: list[tuple[str, str]] = field(default_factory=list)  # (label key, text)
    fingerprint: str = ""

    @property
    def blocks(self) -> list[MappingIssue]:
        return [i for i in self.issues if i.level == BLOCK]

    @property
    def confirmations(self) -> list[MappingIssue]:
        return [i for i in self.issues if i.level == CONFIRM]

    @property
    def infos(self) -> list[MappingIssue]:
        return [i for i in self.issues if i.level == INFO]

    @property
    def blocked(self) -> bool:
        return bool(self.blocks)

    @property
    def needs_confirmation(self) -> bool:
        return bool(self.confirmations)

    def confirmed_by(self, token: Any) -> bool:
        return not self.needs_confirmation or (bool(token) and token == self.fingerprint)


# ---------------------------------------------------------------------------- value helpers
def _sample(ds: Dataset, col: str) -> list[str]:
    vals = ds.df[col].drop_nulls().head(SAMPLE * 2).to_list()
    return [v for v in vals if str(v).strip()][:SAMPLE]


def numeric_share(ds: Dataset, col: str) -> tuple[int, int]:
    """(numeric values, non-empty values) in a sample of the column."""
    vals = _sample(ds, col)
    return sum(1 for v in vals if V.parse_decimal(v) is not None), len(vals)


def formula_share(ds: Dataset, total: str, components: list[str]) -> tuple[int, int]:
    """(rows where total == sum(components) exactly, rows where every value is a number)."""
    sel = ds.df.select(total, *components).head(SAMPLE)
    ok = checked = 0
    for row in sel.iter_rows():
        nums = [V.parse_decimal(v) for v in row]
        if any(n is None for n in nums):
            continue
        checked += 1
        if nums[0] == sum((n for n in nums[1:] if n is not None), Decimal(0)):
            ok += 1
    return ok, checked


def _pct(a: int, b: int) -> str:
    return f"{(100 * a / b):.1f}" if b else "0"


# ---------------------------------------------------------------------------- suggestions
def suggest_payroll_current(ds: Dataset) -> dict[str, Any]:
    """Deterministic suggestion for the current payroll file.

    * fixed pay elements (basic, housing, transport, other allowances) are the amounts compared
      month to month; the gross total is identified separately and is *not* added to the amounts
      (otherwise one change is reported twice);
    * the gross total is checked against components only when the file's own values show that
      gross = sum of the detected components (>= 90 % of rows); otherwise no components are
      suggested and the review explains why.
    """
    cols = ds.columns
    names = [
        "employee_id",
        "name",
        "status",
        "overtime_hours",
        "overtime_amount",
        "gross",
        "net",
        *FIXED_PAY_ROLES,
    ]
    m = auto_map(cols, names)
    fixed: list[str] = [c for c in (m[r] for r in FIXED_PAY_ROLES) if c]
    gross = m["gross"]
    amounts = fixed or [c for c in (gross, m["net"]) if c][:1]
    components: list[str] = []
    ot_amount = m["overtime_amount"]
    if gross and fixed:
        with_ot: list[str] = [*fixed, ot_amount] if ot_amount else []
        for cand in (with_ot, fixed):
            if not cand:
                continue
            ok, checked = formula_share(ds, gross, cand)
            if checked and ok / checked >= FORMULA_OK:
                components = cand
                break
    return {
        "employee_id": m["employee_id"],
        "name": m["name"],
        "amount_columns": amounts,
        "required_columns": [],
        "status": m["status"],
        "overtime_hours": m["overtime_hours"],
        "overtime_amount": m["overtime_amount"],
        "gross": gross,
        "components": components,
    }


# ---------------------------------------------------------------------------- review
def _one(m: dict[str, Any], role: str) -> str | None:
    v = m.get(role)
    return v if isinstance(v, str) and v else None


def _many(m: dict[str, Any], role: str) -> list[str]:
    v = m.get(role)
    if isinstance(v, list):
        return [c for c in v if c]
    return [v] if isinstance(v, str) and v else []


def _component_like(col: str, gross: str | None, components: list[str]) -> bool:
    if col == gross:
        return False
    if col in components:
        return True
    return any(candidates(r, [col]) for r in (*FIXED_PAY_ROLES, "overtime_amount"))


def review_payroll_mapping(
    datasets: dict[str, Dataset | None], mapping: dict[str, dict[str, Any]]
) -> MappingReview:
    """Review the payroll mapping against the loaded files (see module docstring)."""
    cur = datasets.get("current")
    if cur is None:
        return MappingReview()
    issues: list[MappingIssue] = []
    add = issues.append
    c: str | None = None
    m = mapping.get("current") or {}
    cols = set(cur.columns)

    idc = _one(m, "employee_id")
    amounts = _many(m, "amount_columns")
    components = _many(m, "components")
    gross = _one(m, "gross")
    ot_h, ot_a = _one(m, "overtime_hours"), _one(m, "overtime_amount")

    # 1. required roles, explained
    if not idc:
        add(MappingIssue(BLOCK, "map.block.no_employee_id", {"file": cur.label}))
    if not amounts:
        add(MappingIssue(BLOCK, "map.block.no_amounts", {"file": cur.label}))

    # 2. saved / reopened mapping that refers to columns the new file does not have
    for slot in ("current", "overtime", "master"):
        ds = datasets.get(slot)
        sm = mapping.get(slot) or {}
        if ds is None:
            continue
        have = set(ds.columns)
        for role in sm:
            for c in _many(sm, role):
                if c not in have:
                    add(
                        MappingIssue(
                            BLOCK,
                            "map.block.column_missing",
                            {"column": c, "role": ROLE_LABELS.get(role, role), "file": ds.label},
                            slot,
                        )
                    )

    # 3. incompatible double use of one column
    singles = {
        r: _one(m, r) for r in ("employee_id", "name", "status", "overtime_hours", "overtime_amount", "gross")
    }
    seen: dict[str, str] = {}
    for role, c in singles.items():
        if not c:
            continue
        if c in seen:
            add(
                MappingIssue(
                    BLOCK,
                    "map.block.same_column",
                    {"column": c, "role_a": ROLE_LABELS[seen[c]], "role_b": ROLE_LABELS[role]},
                )
            )
        else:
            seen[c] = role
    money_multi = set(amounts) | set(components)
    for role in ("employee_id", "name", "status"):
        c = singles[role]
        if c and c in money_multi:
            other = "amount_columns" if c in amounts else "components"
            add(
                MappingIssue(
                    BLOCK,
                    "map.block.same_column",
                    {"column": c, "role_a": ROLE_LABELS[role], "role_b": ROLE_LABELS[other]},
                )
            )
    if ot_h and ot_h in money_multi:
        add(MappingIssue(BLOCK, "map.block.hours_as_money", {"column": ot_h}))
    if gross and gross in components:
        add(MappingIssue(BLOCK, "map.block.total_in_components", {"column": gross}))
    for slot, roles in (
        ("overtime", ("employee_id", "overtime_hours", "overtime_amount")),
        ("master", ("employee_id", "status", "termination_date")),
    ):
        if datasets.get(slot) is None:
            continue
        sm = mapping.get(slot) or {}
        used: dict[str, str] = {}
        for role in roles:
            c = _one(sm, role)
            if c and c in used:
                add(
                    MappingIssue(
                        BLOCK,
                        "map.block.same_column",
                        {"column": c, "role_a": ROLE_LABELS[used[c]], "role_b": ROLE_LABELS[role]},
                        slot,
                    )
                )
            elif c:
                used[c] = role

    # 4. values: a money / hours column must contain numbers; the ID column must identify people
    def check_numeric(ds: Dataset, c: str, slot: str) -> None:
        if c not in ds.columns:
            return
        num, n = numeric_share(ds, c)
        if n and num == 0:
            add(MappingIssue(BLOCK, "map.block.not_numeric", {"column": c, "file": ds.label}, slot))
        elif n and num / n < 0.5:
            add(
                MappingIssue(CONFIRM, "map.confirm.mostly_text", {"column": c, "pct": _pct(n - num, n)}, slot)
            )
        elif n and num < n:
            add(MappingIssue(INFO, "map.info.some_text", {"column": c}, slot))

    for c in dict.fromkeys([*amounts, *components, *(x for x in (gross, ot_a, ot_h) if x)]):
        check_numeric(cur, c, "current")
    if idc and idc in cols:
        vals = _sample(cur, idc)
        if len(vals) >= 20 and len(set(vals)) / len(vals) < 0.5:
            add(
                MappingIssue(
                    CONFIRM, "map.confirm.id_repeats", {"column": idc, "pct": _pct(len(set(vals)), len(vals))}
                )
            )

    # 5. gross total vs components
    if gross and gross in cols:
        if components and all(c in cols for c in components) and gross not in components:
            ok, checked = formula_share(cur, gross, components)
            params = {"total": gross, "components": " + ".join(components), "pct": _pct(ok, checked)}
            if not checked or ok / checked < FORMULA_OK:
                add(MappingIssue(CONFIRM, "map.confirm.formula", params))
            else:
                add(MappingIssue(INFO, "map.info.formula", params))
        elif not components:
            add(MappingIssue(INFO, "map.info.no_components", {"total": gross}))
        mixed = [c for c in amounts if _component_like(c, gross, components)]
        if gross in amounts and mixed:
            add(
                MappingIssue(
                    CONFIRM,
                    "map.confirm.total_and_components",
                    {"total": gross, "components": ", ".join(mixed)},
                )
            )

    # 6. ambiguous columns: another column matches the role about as well as the chosen one
    for slot, amb_roles in _AMBIGUITY.items():
        ds = datasets.get(slot)
        if ds is None:
            continue
        sm = mapping.get(slot) or {}
        taken = {c for r, v in sm.items() for c in _many(sm, r)}
        for role, syn_roles in amb_roles.items():
            chosen = _one(sm, role)
            if not chosen:
                continue
            scores: dict[str, int] = {}
            for sr in syn_roles:
                for s, c in candidates(sr, ds.columns):
                    scores[c] = max(scores.get(c, 0), s)
            if chosen not in scores:
                continue
            others = [
                c
                for c, s in scores.items()
                if c != chosen and c not in taken and s >= 40 and s >= scores[chosen] - 10
            ]
            if others:
                add(
                    MappingIssue(
                        CONFIRM,
                        "map.confirm.ambiguous",
                        {"role": ROLE_LABELS[role], "column": chosen, "others": ", ".join(others)},
                        slot,
                    )
                )

    # 7. overtime approval file
    ot = datasets.get("overtime")
    if ot is not None:
        om = mapping.get("overtime") or {}
        oh, oa = _one(om, "overtime_hours"), _one(om, "overtime_amount")
        if not oh and not oa:
            add(MappingIssue(BLOCK, "map.block.overtime_nothing", {"file": ot.label}, "overtime"))
        elif not ((oh and ot_h) or (oa and ot_a)):
            add(MappingIssue(BLOCK, "map.block.overtime_no_pair", {"file": ot.label}, "overtime"))
        for c in (oh, oa):
            if c:
                check_numeric(ot, c, "overtime")

    # 8. previous payroll
    prev = datasets.get("previous")
    if prev is not None:
        if idc and idc not in prev.columns:
            add(
                MappingIssue(
                    BLOCK, "map.block.previous_no_id", {"column": idc, "file": prev.label}, "previous"
                )
            )
        missing_prev = [c for c in amounts if c not in prev.columns]
        if missing_prev:
            add(
                MappingIssue(
                    CONFIRM,
                    "map.confirm.not_in_previous",
                    {"columns": ", ".join(missing_prev), "file": prev.label},
                    "previous",
                )
            )

    review = MappingReview(issues, _summary(datasets, mapping))
    review.fingerprint = _fingerprint(datasets, mapping, review.confirmations)
    return review


def _summary(
    datasets: dict[str, Dataset | None], mapping: dict[str, dict[str, Any]]
) -> list[tuple[str, str]]:
    m = mapping.get("current") or {}
    out = [
        ("role.employee_id", _one(m, "employee_id") or "—"),
        ("map.sum.amounts", ", ".join(_many(m, "amount_columns")) or "—"),
    ]
    gross, comps = _one(m, "gross"), _many(m, "components")
    if gross:
        out.append(("map.sum.total", f"{gross} = {' + '.join(comps)}" if comps else gross))
    if datasets.get("overtime") is not None:
        om = mapping.get("overtime") or {}
        pairs = [
            f"{a} ↔ {b}"
            for a, b in (
                (_one(m, "overtime_hours"), _one(om, "overtime_hours")),
                (_one(m, "overtime_amount"), _one(om, "overtime_amount")),
            )
            if a and b
        ]
        out.append(("map.sum.overtime", "; ".join(pairs) or "—"))
    if datasets.get("master") is not None:
        mm = mapping.get("master") or {}
        out.append(
            (
                "map.sum.master",
                ", ".join(c for c in (_one(mm, "status"), _one(mm, "termination_date")) if c) or "—",
            )
        )
    return out


def _fingerprint(
    datasets: dict[str, Dataset | None], mapping: dict[str, dict[str, Any]], confirmations: list[MappingIssue]
) -> str:
    if not confirmations:
        return ""
    norm_map = {
        slot: {
            r: (sorted(v) if isinstance(v, list) else v) for r, v in sorted((mapping.get(slot) or {}).items())
        }
        for slot in ("current", "overtime", "master")
    }
    payload = {
        "mapping": norm_map,
        "columns": {s: sorted(d.columns) for s, d in sorted(datasets.items()) if d is not None},
        "confirm": sorted(
            [i.key, i.slot, sorted((k, str(v)) for k, v in i.params.items() if k != "pct")]
            for i in confirmations
        ),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]
