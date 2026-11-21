"""Column suggestions for a source and the mapping check a person confirms before matching.

A suggestion is only a starting point: nothing is matched or compared until the mapping of every
source passed the blocking checks and was confirmed. The check looks at the *data* behind each chosen
column (is the identifier filled and unique? do the dates parse? does a pay column hold amounts? does
the header say "gross" while the column is used as basic pay?) so that a wrong column is caught before
it produces a thousand false differences.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

from hrflow.core.models import Dataset
from hrflow.core.roles import auto_map, match_score
from hrflow.reconcile.schema import (
    ALT_SYNONYMS,
    AMOUNT_SYNONYMS,
    AMOUNTS,
    FIELDS,
    ID_ALT,
    ID_EMPLOYEE,
    ID_NATIONAL,
    SYSTEMS,
    SourceSpec,
    norm_id,
)
from hrflow.utils.text import normalize_header
from hrflow.validation import values as V

# canonical name here -> role name in hrflow.core.roles (header synonyms, English and Arabic)
_ROLE_OF_FIELD = {
    "name": "name",
    "status": "status",
    "hire_date": "hire_date",
    "termination_date": "termination_date",
    "department": "department",
    "job_title": "job_title",
    "contract_start": "contract_start",
    "contract_end": "contract_end",
}
_ROLE_OF_AMOUNT = {
    "basic": "salary",
    "housing": "housing",
    "transport": "transport",
    "other_allowances": "other_allowance",
    "gross": "gross",
    "net": "net",
}
_AMOUNT_OF_ROLE = {v: k for k, v in _ROLE_OF_AMOUNT.items()}
_NATIONALITY = ["nationality", "citizenship", "الجنسية"]
_EXTRA: list[tuple[str, str, list[str]]] = [
    (
        "ids",
        ID_NATIONAL,
        ["residence id", "resident id", "residency number", "id no", "iqama no", "رقم الهوية الوطنية"],
    ),
    ("fields", "status", ["contract status", "subscription status", "حالة العقد", "حالة الاشتراك"]),
    ("fields", "name", ["subscriber name", "اسم المشترك", "اسم العامل"]),
    ("fields", "hire_date", ["joining date", "تاريخ الالتحاق", "تاريخ التسجيل"]),
]


def _best(columns: list[str], synonyms: list[str], used: set[str]) -> str | None:
    norm = [normalize_header(s) for s in synonyms]
    best, col = 0, None
    for c in columns:
        if c in used:
            continue
        h = normalize_header(c)
        for syn in norm:
            score = 100 if h == syn else (40 + min(len(syn), 30) if len(syn) >= 3 and syn in h else 0)
            if score > best:
                best, col = score, c
    return col


_SYSTEM_HINTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("social_insurance", ("registeredwage", "wagesubjecttocontribution", "contributorywage", "gosi",
                          "subscriptionstatus", "الاجرالخاضع", "الاجرالمسجل", "حالهالاشتراك", "رقمالمشترك")),
    ("residency", ("iqama", "iqamaexpiry", "residencyexpiry", "رقمالاقامه", "انتهاءالاقامه")),
    ("labor_platform", ("workpermit", "workpermitexpiry", "رخصهالعمل")),
    ("attendance", ("checkin", "checkout", "punch", "clockin", "الحضور", "بصمه")),
    ("payroll", ("netpay", "grosspay", "netsalary", "grosssalary", "deductions", "صافيالراتب", "اجماليالراتب")),
    ("contracts", ("contractstart", "contractend", "contracttype", "بدايهالعقد", "نهايهالعقد")),
    ("hr_master", ("hiredate", "joiningdate", "department", "jobtitle", "تاريخالتعيين", "الاداره")),
)  # fmt: skip


def guess_system(columns: list[str]) -> str | None:
    """The kind of file its headers suggest (first match in the order above), or None."""
    from hrflow.utils.text import normalize_header

    keys = {normalize_header(c) for c in columns}
    for system, hints in _SYSTEM_HINTS:
        if any(any(h in k for k in keys) for h in hints):
            return system
    return None


def suggest_spec(role: str, name: str, ds: Dataset, system: str = "other_internal") -> SourceSpec:
    """A starting mapping from the column headers (deterministic synonym matching)."""
    cols = ds.columns
    wanted = ["employee_id", "national_id", *_ROLE_OF_FIELD.values(), *_ROLE_OF_AMOUNT.values()]
    m = auto_map(cols, wanted)
    used = {c for c in m.values() if c}
    spec = SourceSpec(role=role, name=name, system=system, owner=SYSTEMS.get(system, "internal"))
    if m.get("employee_id"):
        spec.ids[ID_EMPLOYEE] = m["employee_id"]  # type: ignore[assignment]
    if m.get("national_id"):
        spec.ids[ID_NATIONAL] = m["national_id"]  # type: ignore[assignment]
    for fld, r in _ROLE_OF_FIELD.items():
        if m.get(r):
            spec.fields[fld] = m[r]  # type: ignore[assignment]
    for definition, r in _ROLE_OF_AMOUNT.items():
        if m.get(r):
            spec.amounts[definition] = m[r]  # type: ignore[assignment]
    # headers the general synonym lists do not know (platform exports, Arabic contract lists)
    for target, key, syns in _EXTRA:
        mapping = spec.ids if target == "ids" else spec.fields
        if key not in mapping:
            c = _best(cols, syns, used)
            if c:
                mapping[key] = c
                used.add(c)
    nat = _best(cols, _NATIONALITY, used)
    if nat:
        spec.fields["nationality"] = nat
        used.add(nat)
    for definition, syns in AMOUNT_SYNONYMS.items():
        c = _best(cols, syns, used)
        if c:
            spec.amounts[definition] = c
            used.add(c)
    alt = _best(cols, ALT_SYNONYMS, used)
    if alt:
        spec.ids[ID_ALT] = alt
    # a platform's own wage figure is not the company's basic salary: on an external source a lone
    # "wage / salary" column is offered as the registered wage, for the person to confirm or change
    if spec.owner == "external" and "basic" in spec.amounts and "registered_wage" not in spec.amounts:
        col = spec.amounts["basic"]
        if match_score("salary", col) < 100 or "wage" in normalize_header(col):
            spec.amounts["registered_wage"] = spec.amounts.pop("basic")
    return spec


# ---------------------------------------------------------------------------- review
@dataclass
class MapIssue:
    level: str  # "block" | "confirm" | "info"
    code: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class SourceReview:
    role: str
    issues: list[MapIssue]
    stats: dict[str, int]
    fingerprint: str

    @property
    def blocked(self) -> bool:
        return any(i.level == "block" for i in self.issues)

    @property
    def warnings(self) -> list[MapIssue]:
        return [i for i in self.issues if i.level == "confirm"]

    def confirmed_by(self, token: str | None) -> bool:
        return not self.blocked and bool(token) and token == self.fingerprint


def _money_definition(header: str) -> str | None:
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", header).replace("_", " ")
    best, role = 0, None
    for r in _AMOUNT_OF_ROLE:
        s = max(match_score(r, header), match_score(r, spaced))
        if s > best:
            best, role = s, r
    return _AMOUNT_OF_ROLE[role] if role and best >= 46 else None


def review_source(spec: SourceSpec, ds: Dataset, match_keys: list[str]) -> SourceReview:
    issues: list[MapIssue] = []
    cols = set(ds.columns)
    n = ds.height
    stats = {"records": n, "blank_ids": 0, "duplicate_ids": 0, "unreadable_dates": 0, "unreadable_amounts": 0}

    def add(level: str, code: str, **params: Any) -> None:
        issues.append(MapIssue(level, code, params))

    chosen: dict[str, list[str]] = {}
    for kind, mapping in (("ids", spec.ids), ("fields", spec.fields), ("amounts", spec.amounts)):
        for key, col in mapping.items():
            if col not in cols:
                add("block", "rec.map.column_missing", column=col)
            chosen.setdefault(col, []).append(f"{kind}.{key}")
    for col, uses in chosen.items():
        if len(uses) > 1:
            add("block", "rec.map.column_twice", column=col)
    usable = [t for t in match_keys if spec.ids.get(t) in cols]
    if ID_ALT in usable and not spec.alt_key:
        add("block", "rec.map.alt_unnamed", column=spec.ids[ID_ALT])
        usable.remove(ID_ALT)
    if not usable:
        add("block", "rec.map.no_identifier")
    if any(i.level == "block" for i in issues):
        return SourceReview(spec.role, issues, stats, _fingerprint(spec, ds, issues))

    # identifiers: filled and (nearly) unique
    blank_any = [True] * n
    for t in usable:
        col = spec.ids[t]
        vals = [norm_id(v) for v in ds.df[col].to_list()]
        filled = [v for v in vals if v is not None]
        for i, v in enumerate(vals):
            if v is not None:
                blank_any[i] = False
        if n and len(filled) / n < 0.8 and len(usable) == 1:
            add("confirm", "rec.map.id_mostly_empty", column=col, pct=round(100 * (1 - len(filled) / n)))
        distinct = len(set(filled))
        stats["duplicate_ids"] = max(stats["duplicate_ids"], len(filled) - distinct)
        if len(filled) >= 10 and distinct / len(filled) < 0.9:
            add("confirm", "rec.map.id_not_unique", column=col, pct=round(100 * distinct / len(filled)))
    stats["blank_ids"] = sum(blank_any)

    for fld, col in spec.fields.items():
        kind = FIELDS[fld]
        series = ds.df[col]
        if kind == "date":
            parsed = V.parse_dates(series, spec.date_format or "auto")
            ok, empty = parsed.count(V.OK), parsed.count(V.EMPTY)
            bad = n - ok - empty
            stats["unreadable_dates"] += bad
            if n - empty >= 5 and ok / (n - empty) < 0.7:
                add(
                    "confirm",
                    "rec.map.dates_unreadable",
                    column=col,
                    field=f"rec.field.{fld}",
                    ambiguous=parsed.ambiguous,
                    pct=round(100 * bad / (n - empty)),
                )
        elif kind == "status":
            distinct = series.drop_nulls().n_unique()
            if distinct > 15:
                add("confirm", "rec.map.status_many", column=col, count=distinct)
    for definition, col in spec.amounts.items():
        vals = [v for v in ds.df[col].to_list() if v is not None and str(v).strip()]
        bad = sum(1 for v in vals if V.parse_decimal(str(v)) is None)
        stats["unreadable_amounts"] += bad
        if len(vals) >= 5 and bad / len(vals) > 0.3:
            add("confirm", "rec.map.amount_unreadable", column=col, pct=round(100 * bad / len(vals)))
        header_def = _money_definition(col)
        if header_def and header_def != definition and definition in _ROLE_OF_AMOUNT:
            add(
                "confirm",
                "rec.map.money_role",
                column=col,
                looks=f"rec.amount.{header_def}",
                used=f"rec.amount.{definition}",
            )
    if not spec.as_of:
        add("info", "rec.map.no_as_of")
    return SourceReview(spec.role, issues, stats, _fingerprint(spec, ds, issues))


def _fingerprint(spec: SourceSpec, ds: Dataset, issues: list[MapIssue]) -> str:
    payload = {
        "mapping": spec.to_mapping(),
        "columns": ds.columns,
        "issues": sorted(
            (i.level, i.code, json.dumps(i.params, sort_keys=True, default=str)) for i in issues
        ),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


__all__ = ["AMOUNTS", "MapIssue", "SourceReview", "review_source", "suggest_spec"]
