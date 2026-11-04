"""Column roles and automatic column mapping.

A *role* is the meaning of a column for a task (employee ID, department, check-in
time...). Files from different systems name the same column differently, so roles
are matched against English and Arabic synonyms. Matching is deterministic: exact
normalised match first, then a synonym that is contained in the header. The user
always confirms or corrects the mapping in the UI.
"""

from __future__ import annotations

from hrflow.utils.text import normalize_header

ROLE_SYNONYMS: dict[str, list[str]] = {
    "employee_id": [
        "employee id",
        "emp id",
        "employee no",
        "employee number",
        "emp no",
        "emp number",
        "staff id",
        "staff no",
        "personnel number",
        "employee code",
        "emp code",
        "id",
        "badge",
        "badge no",
        "رقم الموظف",
        "الرقم الوظيفي",
        "كود الموظف",
        "رمز الموظف",
        "رقم وظيفي",
    ],
    "name": [
        "employee name",
        "name",
        "full name",
        "emp name",
        "staff name",
        "اسم الموظف",
        "الاسم",
        "الاسم الكامل",
        "اسم",
    ],
    "department": ["department", "dept", "division", "section", "الإدارة", "القسم", "الادارة", "إدارة"],
    "branch": ["branch", "location", "site", "office", "الفرع", "الموقع"],
    "manager": ["manager", "line manager", "supervisor", "reports to", "المدير", "المدير المباشر", "المشرف"],
    "job_title": ["job title", "title", "position", "designation", "المسمى الوظيفي", "الوظيفة", "المسمى"],
    "status": [
        "employment status",
        "status",
        "emp status",
        "حالة الموظف",
        "الحالة",
        "حالة التوظيف",
    ],
    "hire_date": [
        "hire date",
        "joining date",
        "date of joining",
        "start date",
        "join date",
        "employment date",
        "تاريخ التعيين",
        "تاريخ المباشرة",
        "تاريخ الالتحاق",
    ],
    "termination_date": [
        "termination date",
        "end of service",
        "exit date",
        "leaving date",
        "last working day",
        "تاريخ انتهاء الخدمة",
        "تاريخ الإنهاء",
        "تاريخ ترك العمل",
    ],
    "contract_start": ["contract start", "contract start date", "بداية العقد", "تاريخ بداية العقد"],
    "contract_end": [
        "contract end",
        "contract end date",
        "contract expiry",
        "contract expiration",
        "contract expiry date",
        "نهاية العقد",
        "تاريخ نهاية العقد",
        "تاريخ انتهاء العقد",
    ],
    "salary": [
        "basic salary",
        "salary",
        "basic",
        "base salary",
        "monthly salary",
        "الراتب الأساسي",
        "الراتب",
        "الأساسي",
    ],
    "gross": ["gross", "gross salary", "gross pay", "total salary", "إجمالي الراتب", "الإجمالي"],
    "net": ["net", "net pay", "net salary", "صافي الراتب", "الصافي"],
    "overtime_hours": ["overtime hours", "ot hours", "ot hrs", "ساعات العمل الإضافي", "ساعات إضافية"],
    "overtime_amount": ["overtime amount", "overtime pay", "ot amount", "مبلغ العمل الإضافي", "بدل إضافي"],
    "date": ["date", "work date", "attendance date", "punch date", "day", "التاريخ", "تاريخ الحضور", "اليوم"],
    "datetime": ["punch time", "timestamp", "date time", "datetime", "clock time", "وقت البصمة", "التوقيت"],
    "time": ["time", "punch", "clock", "الوقت"],
    "check_in": [
        "check in",
        "checkin",
        "clock in",
        "time in",
        "in time",
        "first in",
        "وقت الدخول",
        "الدخول",
        "الحضور",
    ],
    "check_out": [
        "check out",
        "checkout",
        "clock out",
        "time out",
        "out time",
        "last out",
        "وقت الخروج",
        "الخروج",
        "الانصراف",
    ],
    "direction": ["direction", "punch type", "in out", "type", "event", "نوع الحركة", "الحركة", "النوع"],
    "shift_start": ["shift start", "start time", "بداية الدوام", "بداية الوردية"],
    "shift_end": ["shift end", "end time", "نهاية الدوام", "نهاية الوردية"],
    "leave_start": [
        "leave start",
        "from date",
        "from",
        "start",
        "start date",
        "بداية الإجازة",
        "من تاريخ",
        "من",
    ],
    "leave_end": ["leave end", "to date", "to", "end", "end date", "نهاية الإجازة", "إلى تاريخ", "إلى"],
    "leave_type": ["leave type", "type", "absence type", "نوع الإجازة"],
    "leave_status": ["leave status", "approval status", "status", "حالة الإجازة", "حالة الطلب", "الحالة"],
    "doc_type": ["document type", "doc type", "document", "نوع الوثيقة", "نوع المستند"],
    "doc_number": ["document number", "doc number", "doc no", "number", "رقم الوثيقة", "رقم المستند"],
    "expiry_date": [
        "expiry date",
        "expiration date",
        "expiry",
        "valid until",
        "expires",
        "تاريخ الانتهاء",
        "تاريخ الإنتهاء",
    ],
    "hours": ["hours", "working hours", "worked hours", "ساعات العمل", "الساعات"],
    "date_of_birth": ["date of birth", "dob", "birth date", "تاريخ الميلاد"],
    "national_id": [
        "national id",
        "iqama",
        "iqama number",
        "id number",
        "رقم الهوية",
        "رقم الإقامة",
        "الهوية",
    ],
}

_NORMALISED: dict[str, list[str]] = {
    role: [normalize_header(s) for s in syns] for role, syns in ROLE_SYNONYMS.items()
}


def match_score(role: str, header: str) -> int:
    """0 = no match, 100 = exact synonym match, lower = partial match (longer synonym wins)."""
    h = normalize_header(header)
    if not h:
        return 0
    best = 0
    for i, syn in enumerate(_NORMALISED.get(role, [])):
        if not syn:
            continue
        if h == syn:
            return 100 - min(i, 20) // 10  # earlier synonyms are slightly preferred
        if len(syn) >= 3 and syn in h:
            best = max(best, 40 + min(len(syn), 30))
    return best


def auto_map(columns: list[str], roles: list[str]) -> dict[str, str | None]:
    """Assign each role the best-matching column; a column is used by at most one role."""
    candidates: list[tuple[int, int, str, str]] = []
    for r_idx, role in enumerate(roles):
        for col in columns:
            score = match_score(role, col)
            if score:
                candidates.append((score, -r_idx, role, col))
    candidates.sort(reverse=True)
    result: dict[str, str | None] = dict.fromkeys(roles)
    used: set[str] = set()
    for _score, _r, role, col in candidates:
        if result[role] is None and col not in used:
            result[role] = col
            used.add(col)
    return result


SENSITIVE_HINTS = [
    "salary",
    "pay",
    "wage",
    "basic",
    "allowance",
    "bonus",
    "deduction",
    "iban",
    "bank",
    "account",
    "gross",
    "net",
    "loan",
    "overtime amount",
    "national id",
    "iqama",
    "passport",
    "dob",
    "birth",
    "راتب",
    "بدل",
    "خصم",
    "آيبان",
    "ايبان",
    "بنك",
    "حساب",
    "مكافأة",
    "الصافي",
    "إجمالي",
    "هوية",
    "إقامة",
    "جواز",
    "ميلاد",
]
_SENSITIVE_NORM = [normalize_header(s) for s in SENSITIVE_HINTS]


def is_sensitive_column(name: str) -> bool:
    """Heuristic used to keep pay and identity data out of shared reports by default."""
    h = normalize_header(name)
    return any(s and s in h for s in _SENSITIVE_NORM)
