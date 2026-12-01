"""Editable column mappings as page fields, read back with the native cards' rules.

- A comparison source (``src.<slot>.*``): what the file is (name, system, owner, coverage, data date, date
  format, source-specific number) and which columns hold the identifiers, fields and pay amounts. Saved with
  ``ReconcileService.save_spec``, which withdraws the column confirmation (it is checked again).
- A monthly-closing file (``role.<role>.*``): the columns of each engine role for that file, saved with
  ``store.save_mapping`` without a confirmation (the payroll column check asks again).

Only columns of the loaded file are accepted; every other value comes from a fixed list.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from hrflow.i18n import tr
from hrflow.webhost.contract import ContractError

DATE_FORMATS = ("auto", "iso", "dmy", "mdy", "ymd_slash", "hijri_ymd", "hijri_dmy")  # as the native card


def _columns(cols: list[str], value: Any, label: str, fid: str, required: bool = False) -> dict[str, Any]:
    return {"id": fid, "label": label, "value": value or "", "required": required,
            "options": [{"id": "", "label": tr("webhost.not_mapped")}] + [{"id": c, "label": c} for c in cols]}  # fmt: skip


# -------------------------------------------------------------------------------------------- comparison
def recon_fields(role: str, spec: Any, columns: list[str]) -> list[dict[str, Any]]:
    from hrflow.reconcile.schema import AMOUNTS, COVERAGE, FIELDS, ID_TYPES, OWNERS, SYSTEMS

    p = f"src.{role}"
    out: list[dict[str, Any]] = [
        {"id": f"{p}.name", "label": tr("webhost.source_name"), "value": spec.name, "required": True},
        {"id": f"{p}.system", "label": tr("webhost.source_system"), "value": spec.system,
         "options": [{"id": s, "label": tr(f"rec.system.{s}")} for s in SYSTEMS]},
        {"id": f"{p}.owner", "label": tr("webhost.source_owner"), "value": spec.owner,
         "options": [{"id": o, "label": tr(f"rec.owner.{o}")} for o in OWNERS]},
        {"id": f"{p}.coverage", "label": tr("webhost.source_coverage"), "value": spec.coverage,
         "options": [{"id": c, "label": tr(f"rec.coverage.{c}")} for c in COVERAGE]},
        {"id": f"{p}.as_of", "label": tr("webhost.source_as_of"), "value": spec.as_of or ""},
        {"id": f"{p}.date_format", "label": tr("recon.map.date_format"), "value": spec.date_format,
         "options": [{"id": d, "label": tr(f"recon.datefmt.{d}")} for d in DATE_FORMATS]},
        {"id": f"{p}.alt_key", "label": tr("recon.map.alt_key"), "value": spec.alt_key},
    ]  # fmt: skip
    out += [_columns(columns, spec.ids.get(k), tr(f"rec.id.{k}"), f"{p}.id.{k}") for k in ID_TYPES]
    out += [_columns(columns, spec.fields.get(k), tr(f"rec.field.{k}"), f"{p}.field.{k}") for k in FIELDS]
    out += [_columns(columns, spec.amounts.get(k), tr(f"rec.amount.{k}"), f"{p}.amount.{k}") for k in AMOUNTS]
    return out


def recon_spec(role: str, spec: Any, columns: list[str], f: dict[str, Any]) -> Any:
    """The source spec the fields describe (the current spec where a field is absent)."""
    from hrflow.reconcile.schema import AMOUNTS, COVERAGE, FIELDS, ID_TYPES, OWNERS, SYSTEMS, SourceSpec

    p = f"src.{role}"

    def text(key: str, current: str, limit: int = 80) -> str:
        v = f.get(f"{p}.{key}", current)
        if not isinstance(v, str):
            raise ContractError("invalid_field", tr("webhost.bad_field"), f"{p}.{key}")
        return v.strip()[:limit]

    def pick(key: str, current: str, allowed: Any) -> str:
        v = text(key, current)
        if v not in allowed:
            raise ContractError("invalid_field", tr("webhost.bad_field"), f"{p}.{key}")
        return v

    def column(key: str, current: str | None) -> str:
        v = text(key, current or "", 200)
        if v and v not in columns:
            raise ContractError("invalid_field", tr("webhost.unknown_column"), f"{p}.{key}")
        return v

    name = text("name", spec.name)
    if not name:
        raise ContractError("invalid_field", tr("webhost.source_name_needed"), f"{p}.name")
    as_of = text("as_of", spec.as_of or "", 10)
    if as_of:
        try:
            as_of = dt.date.fromisoformat(as_of).isoformat()
        except ValueError as exc:
            raise ContractError("invalid_field", tr("webhost.bad_date"), f"{p}.as_of") from exc
    return SourceSpec(
        role=role,
        name=name,
        system=pick("system", spec.system, SYSTEMS),
        owner=pick("owner", spec.owner, OWNERS),
        coverage=pick("coverage", spec.coverage, COVERAGE),
        as_of=as_of or None,
        alt_key=text("alt_key", spec.alt_key).casefold(),
        date_format=pick("date_format", spec.date_format, DATE_FORMATS),
        ids={k: v for k in ID_TYPES if (v := column(f"id.{k}", spec.ids.get(k)))},
        fields={k: v for k in FIELDS if (v := column(f"field.{k}", spec.fields.get(k)))},
        amounts={k: v for k in AMOUNTS if (v := column(f"amount.{k}", spec.amounts.get(k)))},
    )


# -------------------------------------------------------------------------------------------- closing
def role_defs(service: Any, op: Any, role: str) -> list[Any]:
    """The engine roles one closing file feeds, merged over every task that reads it (as ``suggest``)."""
    out: dict[str, Any] = {}
    for spec in service._specs(op):
        slot = next((s for s in spec.slots if s.id == role), None)
        for r in slot.roles if slot is not None else []:
            out.setdefault(r.id, r)
    return list(out.values())


def closing_fields(
    service: Any, op: Any, role: str, mapping: dict[str, Any], columns: list[str]
) -> list[dict[str, Any]]:
    out = []
    for r in role_defs(service, op, role):
        fid = f"role.{role}.{r.id}"
        if r.multi:
            v = mapping.get(r.id)
            out.append({"id": fid, "label": tr(r.label), "multiple": True, "required": r.required,
                        "value": [x for x in (v if isinstance(v, list) else [v] if v else []) if x in columns],
                        "options": [{"id": c, "label": c} for c in columns]})  # fmt: skip
        else:
            out.append(_columns(columns, mapping.get(r.id), tr(r.label), fid, r.required))
    return out


def closing_mapping(service: Any, op: Any, role: str, current: dict[str, Any], columns: list[str],
                    f: dict[str, Any]) -> dict[str, Any]:  # fmt: skip
    """The saved mapping with the page's choices applied; other keys of the mapping are kept."""
    new = dict(current)
    for r in role_defs(service, op, role):
        fid = f"role.{role}.{r.id}"
        if fid not in f:
            continue
        v = f[fid]
        vals = v if isinstance(v, list) else [v]
        if any(not isinstance(x, str) or (x and x not in columns) for x in vals):
            raise ContractError("invalid_field", tr("webhost.unknown_column"), fid)
        clean = [x for x in vals if x]
        new[r.id] = clean if r.multi else (clean[0] if clean else None)
    return new
