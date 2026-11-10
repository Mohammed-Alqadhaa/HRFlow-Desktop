"""Vocabulary of a reconciliation: source templates, identifiers, comparable fields and normalisation.

Nothing here encodes an official file format. The source templates are *descriptive labels* a person
chooses ("this file is our payroll workbook", "this is an export we downloaded from a social-insurance
portal"); the columns are always mapped and confirmed by that person.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from hrflow.utils.text import collapse_ws, to_ascii_digits
from hrflow.validation.rules import DEFAULT_ACTIVE, DEFAULT_TERMINATED

# ---------------------------------------------------------------------------- sources
# id -> default owner. "internal": a file the company maintains itself (a correction can be proposed
# for it); "external": a platform the company cannot edit from here (a correction becomes an action item).
SYSTEMS: dict[str, str] = {
    "hr_master": "internal",
    "payroll": "internal",
    "attendance": "internal",
    "contracts": "internal",
    "social_insurance": "external",
    "labor_platform": "external",
    "wage_protection": "external",
    "residency": "external",
    "other_internal": "internal",
    "other_external": "external",
}
OWNERS = ("internal", "external")
COVERAGE = ("full", "partial")
"""``full``: every current employee is expected in this source; ``partial``: the source lists only some
employees (for example residents only), so an employee missing from it is not reported."""

# ---------------------------------------------------------------------------- identifiers
ID_EMPLOYEE, ID_NATIONAL, ID_ALT = "employee_id", "national_id", "alt_id"
ID_TYPES = (ID_EMPLOYEE, ID_NATIONAL, ID_ALT)
SENSITIVE_IDS = {ID_NATIONAL}
"""Identifier types that are never stored or shown in full outside the user's own files."""

# ---------------------------------------------------------------------------- fields
# field -> kind
FIELDS: dict[str, str] = {
    "name": "name",
    "status": "status",
    "hire_date": "date",
    "termination_date": "date",
    "department": "text",
    "job_title": "text",
    "nationality": "text",
    "contract_start": "date",
    "contract_end": "date",
}
COMPARED_FIELDS = tuple(f for f in FIELDS if f != "name")

# Pay definitions. Two columns are compared only when both are mapped to the same definition.
AMOUNTS = (
    "basic",
    "housing",
    "transport",
    "other_allowances",
    "gross",
    "net",
    "deductions",
    "registered_wage",
)
"""``registered_wage``: the wage a platform has on record for the employee (for example a contribution
wage). It is *not* assumed to equal basic, gross or net pay - see the optional comparison rules."""

# header synonyms used only to *suggest* a mapping (the person confirms it)
AMOUNT_SYNONYMS: dict[str, list[str]] = {
    "registered_wage": [
        "contribution wage",
        "contributory wage",
        "registered wage",
        "insurable wage",
        "subscription wage",
        "wage",
        "total wage",
        "أجر الاشتراك",
        "الأجر الخاضع للاشتراك",
        "الأجر المسجل",
        "الأجر",
    ],
    "deductions": ["deductions", "total deductions", "الخصومات", "إجمالي الخصومات", "الاستقطاعات"],
}
ALT_SYNONYMS = [
    "subscriber number",
    "subscriber no",
    "insurance number",
    "registration number",
    "border number",
    "file number",
    "رقم المشترك",
    "رقم الاشتراك",
    "رقم الحدود",
    "رقم الملف",
]

FINDING_FIELD_CODE = {
    "status": "RECON_STATUS_CONFLICT",
    "date": "RECON_DATE_MISMATCH",
    "text": "RECON_TEXT_MISMATCH",
}

# ---------------------------------------------------------------------------- normalisation
_AR_ALEF = re.compile("[إأآٱ]")
_DIACRITICS = re.compile("[ً-ْٰـ]")  # tashkeel, superscript alef, tatweel


def norm_id(value: Any) -> str | None:
    """An identifier as text: trimmed, ASCII digits, upper case. Leading zeros are kept exactly."""
    if value is None:
        return None
    s = collapse_ws(to_ascii_digits(str(value))).replace(" ", "")
    return s.upper() or None


def norm_text(value: Any) -> str | None:
    """Comparison key for free text (department, job title): case, spacing and Arabic letter variants."""
    if value is None:
        return None
    s = unicodedata.normalize("NFKC", str(value))
    s = _DIACRITICS.sub("", s)
    s = _AR_ALEF.sub("ا", s).replace("ة", "ه").replace("ى", "ي")
    s = collapse_ws(to_ascii_digits(s)).casefold()
    s = re.sub(r"\s*([&/\-–—,.])\s*", r"\1", s)
    return s or None


_ACTIVE = {
    norm_text(v)
    for v in (*DEFAULT_ACTIVE, "current", "employed", "on duty", "working", "على رأس العمل", "قائم")
}
_INACTIVE = {
    norm_text(v)
    for v in (
        *DEFAULT_TERMINATED,
        "end of service",
        "excluded",
        "separated",
        "contract ended",
        "ended",
        "final exit",
        "مستبعد",
        "منتهي الخدمة",
        "انتهاء العقد",
        "خروج نهائي",
        "مستقيلة",
        "منتهية",
    )
}
_ON_LEAVE = {norm_text(v) for v in ("on leave", "leave", "long leave", "في إجازة", "إجازة", "مجاز")}
_SUSPENDED = {norm_text(v) for v in ("suspended", "on hold", "موقوف", "معلق")}

STATUS_ACTIVE, STATUS_INACTIVE = "active", "inactive"


def norm_status(value: Any, extra: dict[str, str] | None = None) -> str | None:
    """A status as one of active / inactive / on_leave / suspended, or ``other:<text>`` when unknown.

    ``extra`` maps additional (normalised) status words to one of those classes; it comes from the
    equivalences the user recorded for the operation.
    """
    t = norm_text(value)
    if t is None:
        return None
    if extra and t in extra:
        return extra[t]
    if t in _ACTIVE:
        return STATUS_ACTIVE
    if t in _INACTIVE:
        return STATUS_INACTIVE
    if t in _ON_LEAVE:
        return "on_leave"
    if t in _SUSPENDED:
        return "suspended"
    return "other:" + t


_NAME_NOISE = {"bin", "bint", "ibn", "al", "el", "abu", "abd", "بن", "بنت", "ابن", "ال", "ابو", "عبد"}


def name_tokens(value: Any) -> set[str]:
    """Significant words of a personal name (used only to flag a doubtful link, never to create one)."""
    t = norm_text(value)
    if not t:
        return set()
    words = re.split(r"[\s\-.,/']+", t)
    out = set()
    for w in words:
        if len(w) < 2 or w in _NAME_NOISE:
            continue
        if len(w) > 4 and w.startswith("ال"):
            w = w[2:]
        if w.isascii():
            # transliterations differ in vowels and doubled letters (Mohammed / Mohammad, Alqahtani /
            # Al-Qahtani): compare the consonant skeleton
            if len(w) > 4 and w[:2] in ("al", "el"):
                w = w[2:]
            sk = re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouy]", "", w))
            w = sk or w
        out.add(w)
    return out


def script_of(value: str) -> str:
    """ "ar", "latin" or "other" - names in different scripts are not compared."""
    ar = sum(1 for ch in value if "؀" <= ch <= "ۿ")
    la = sum(1 for ch in value if ch.isascii() and ch.isalpha())
    if ar and ar >= la:
        return "ar"
    return "latin" if la else "other"


def mask_id(value: str | None) -> str:
    """A sensitive identifier reduced to its last four characters plus a short check code.

    The check code only keeps two different identifiers with the same ending apart; the identifier
    cannot be read back from it.
    """
    if not value:
        return ""
    tail = value[-4:] if len(value) > 4 else ""
    code = hashlib.sha256(("hrflow-id:" + value).encode("utf-8")).hexdigest()[:4].upper()
    return f"•••{tail}·{code}"


def show_id(id_type: str, value: str | None) -> str:
    return mask_id(value) if id_type in SENSITIVE_IDS else (value or "")


# ---------------------------------------------------------------------------- source definition
@dataclass
class SourceSpec:
    """One imported dataset as the user described and mapped it."""

    role: str  # slot in the operation ("s1" … "s6")
    name: str
    system: str = "other_internal"
    owner: str = "internal"
    coverage: str = "full"
    as_of: str | None = None  # ISO date the data was exported / is valid for
    ids: dict[str, str] = field(default_factory=dict)  # identifier type -> column
    alt_key: str = ""  # name of the source-specific number ("alt_id"); links only to the same name
    fields: dict[str, str] = field(default_factory=dict)  # field -> column
    amounts: dict[str, str] = field(default_factory=dict)  # pay definition -> column
    date_format: str = "auto"

    def to_mapping(self) -> dict[str, Any]:
        return {
            "_source": {
                "name": self.name,
                "system": self.system,
                "owner": self.owner,
                "coverage": self.coverage,
                "as_of": self.as_of,
                "alt_key": self.alt_key,
                "date_format": self.date_format,
            },
            "ids": {k: v for k, v in self.ids.items() if v},
            "fields": {k: v for k, v in self.fields.items() if v},
            "amounts": {k: v for k, v in self.amounts.items() if v},
        }

    @staticmethod
    def from_mapping(role: str, m: dict[str, Any] | None, default_name: str = "") -> SourceSpec:
        m = m or {}
        src = m.get("_source") or {}
        system = str(src.get("system")) if src.get("system") in SYSTEMS else "other_internal"
        owner = str(src.get("owner")) if src.get("owner") in OWNERS else SYSTEMS[system]
        return SourceSpec(
            role=role,
            name=(src.get("name") or default_name or role).strip(),
            system=system,
            owner=owner,
            coverage=str(src.get("coverage")) if src.get("coverage") in COVERAGE else "full",
            as_of=src.get("as_of") or None,
            alt_key=(src.get("alt_key") or "").strip().casefold(),
            date_format=src.get("date_format") or "auto",
            ids={k: v for k, v in (m.get("ids") or {}).items() if k in ID_TYPES and v},
            fields={k: v for k, v in (m.get("fields") or {}).items() if k in FIELDS and v},
            amounts={k: v for k, v in (m.get("amounts") or {}).items() if k in AMOUNTS and v},
        )

    def key_name(self, id_type: str) -> str:
        """The matching namespace of an identifier: source-specific numbers link only by explicit name."""
        return f"alt:{self.alt_key}" if id_type == ID_ALT else id_type

    def mapped_columns(self) -> list[str]:
        return [*self.ids.values(), *self.fields.values(), *self.amounts.values()]


DEFAULT_OPTIONS: dict[str, Any] = {
    "match_keys": [ID_EMPLOYEE, ID_NATIONAL],  # identifier types allowed to link records
    "amount_tolerance": "0",
    "status_aware": True,  # an employee who left is not reported as missing from a source
    "snapshot_aware": True,  # differences explained by the export dates are reported as information
    "name_check": True,  # flag linked records whose names share no word
    "equivalents": {},  # field -> [[a, b, ...], ...] values the user recorded as meaning the same
    "amount_rules": [],  # [{"left": "registered_wage", "right": ["basic", "housing"]}]
    "contract_checks": True,
}


def options_of(raw: dict[str, Any] | None) -> dict[str, Any]:
    out = {
        k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v)
        for k, v in DEFAULT_OPTIONS.items()
    }
    for k, v in (raw or {}).items():
        if k in DEFAULT_OPTIONS and v is not None:
            out[k] = v
    keys = [k for k in out["match_keys"] if k in ID_TYPES]
    out["match_keys"] = keys or [ID_EMPLOYEE]
    return out
