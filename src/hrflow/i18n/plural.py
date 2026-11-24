"""Counted nouns in correct Arabic and English (review finding D-23: "2 بند", "4 مشكلة", "4 أمر").

Arabic changes the noun with the number: بند واحد · بندان · 3 بنود · 11 بندًا · 100 بند.
Use :func:`count` instead of putting a number in front of a fixed word.
"""

from __future__ import annotations

from typing import NamedTuple

from hrflow.i18n import language


class Noun(NamedTuple):
    en_one: str
    en_many: str
    ar_one: str  # singular: بند (also used after 100, 1000 ...)
    ar_two: str  # dual: بندان
    ar_few: str  # plural after 3-10: بنود
    ar_many: str  # accusative singular after 11-99: بندًا
    feminine: bool = False


NOUNS: dict[str, Noun] = {
    "item": Noun("item", "items", "بند", "بندان", "بنود", "بندًا"),
    "case": Noun("case", "cases", "حالة", "حالتان", "حالات", "حالةً", True),
    "problem": Noun("problem", "problems", "مشكلة", "مشكلتان", "مشكلات", "مشكلةً", True),
    "matter": Noun("thing", "things", "أمر", "أمران", "أمور", "أمرًا"),
    "number": Noun("number", "numbers", "رقم", "رقمان", "أرقام", "رقمًا"),
    "result": Noun("result", "results", "نتيجة", "نتيجتان", "نتائج", "نتيجةً", True),
    "employee": Noun("employee", "employees", "موظف", "موظفان", "موظفين", "موظفًا"),
    "file": Noun("file", "files", "ملف", "ملفان", "ملفات", "ملفًا"),
    "row": Noun("row", "rows", "صف", "صفان", "صفوف", "صفًا"),
    "column": Noun("column", "columns", "عمود", "عمودان", "أعمدة", "عمودًا"),
    "difference": Noun("difference", "differences", "فرق", "فرقان", "فروق", "فرقًا"),
    "decision": Noun("decision", "decisions", "قرار", "قراران", "قرارات", "قرارًا"),
    "day": Noun("day", "days", "يوم", "يومان", "أيام", "يومًا"),
    "alert": Noun("alert", "alerts", "تنبيه", "تنبيهان", "تنبيهات", "تنبيهًا"),
    "error": Noun("error", "errors", "خطأ", "خطآن", "أخطاء", "خطأً"),
    "record": Noun("record", "records", "سجل", "سجلان", "سجلات", "سجلًا"),
    "source": Noun("source", "sources", "مصدر", "مصدران", "مصادر", "مصدرًا"),
    "job": Noun("job", "jobs", "عمل", "عملان", "أعمال", "عملًا"),
    "comparison": Noun("comparison", "comparisons", "مقارنة", "مقارنتان", "مقارنات", "مقارنةً", True),
    "question": Noun("question", "questions", "سؤال", "سؤالان", "أسئلة", "سؤالًا"),
    "proposal": Noun("proposal", "proposals", "اقتراح", "اقتراحان", "اقتراحات", "اقتراحًا"),
    "check": Noun("check", "checks", "فحص", "فحصان", "فحوص", "فحصًا"),
    "value": Noun("value", "values", "قيمة", "قيمتان", "قيم", "قيمةً", True),
    "sheet": Noun("sheet", "sheets", "ورقة", "ورقتان", "أوراق", "ورقةً", True),
    "field": Noun("field", "fields", "حقل", "حقلان", "حقول", "حقلًا"),
    "date": Noun("date", "dates", "تاريخ", "تاريخان", "تواريخ", "تاريخًا"),
}


def count(n: int, noun: str, lang: str | None = None) -> str:
    """ "بندان", "3 بنود", "11 بندًا" / "2 items": the number with its noun in the right form."""
    w = NOUNS[noun]
    lang = lang or language()
    if lang != "ar":
        return f"{n:,} {w.en_one if n == 1 else w.en_many}"
    if n == 1:
        return f"{w.ar_one} {'واحدة' if w.feminine else 'واحد'}"
    if n == 2:
        return w.ar_two
    rest = n % 100
    if 3 <= rest <= 10:
        return f"{n:,} {w.ar_few}"
    if 11 <= rest <= 99:
        return f"{n:,} {w.ar_many}"
    return f"{n:,} {w.ar_one}"
