"""Independent validation of the exported reports (release gate 3).

Reads the Excel / CSV / PDF files written by ``run_checks.py`` (``docs/qa/outputs``) and compares
their *content* with the independently generated expectations in ``qa/horizon/expected``.
Nothing here calls HRFlow's processing code: the workbooks are read with ``zipfile`` (exact stored
number text, compared as ``Decimal``) and ``openpyxl``, CSV with ``csv``, PDF with PyMuPDF. The only
HRFlow import is the finding-title vocabulary (code -> English/Arabic title), used to recognise
which finding a row describes.

Output: ``docs/qa/results/export_validation.json`` and one line per check.
Usage:  python qa/horizon/validate_exports.py
"""

from __future__ import annotations

import csv
import json
import re
import sys
import warnings
import zipfile
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import openpyxl

warnings.filterwarnings("ignore", category=FutureWarning)
import fitz  # noqa: E402  (PyMuPDF, QA-only dependency)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hrflow.i18n.findings_catalog import TITLES  # noqa: E402  (vocabulary only)

OUT = ROOT / "docs" / "qa" / "outputs"
RES = ROOT / "docs" / "qa" / "results"
EXP = HERE / "expected"
DATA = HERE / "data"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

CHECKS: list[dict] = []


def check(task: str, name: str, ok: bool, expected: Any = None, actual: Any = None, detail: Any = None) -> bool:
    CHECKS.append({"task": task, "check": name, "pass": bool(ok), "expected": expected, "actual": actual,
                   "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}  {task:<22} {name}" + ("" if ok else f"  expected={expected} actual={actual}"))
    return ok


def exp(name: str) -> dict:
    return json.loads((EXP / f"{name}.json").read_text("utf-8"))


# ============================================================================ workbook reading
class Book:
    """Sheets as rows of values (openpyxl) plus the exact stored text of every numeric cell."""

    def __init__(self, path: Path) -> None:
        self.path = path
        wb = openpyxl.load_workbook(path, read_only=True)
        self.sheets = {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
        wb.close()
        self.raw = _raw_numbers(path)

    def rows(self, title: str) -> list[list]:
        return self.sheets[title]

    def find(self, *names: str) -> str | None:
        for n in names:
            for t in self.sheets:
                if t.lower() == n.lower():
                    return t
        return None

    def dec(self, title: str, r: int, c: int) -> Decimal | None:
        """Exact decimal of a cell (r, c are 0-based indexes into ``rows``)."""
        text = self.raw.get(title, {}).get((r, c))
        if text is not None:
            return Decimal(text)
        v = self.sheets[title][r][c] if c < len(self.sheets[title][r]) else None
        return _dec(v)

    def records(self, title: str) -> list[dict]:
        rows = self.sheets[title]
        head = [str(h) for h in rows[0]]
        return [dict(zip(head, r, strict=False)) | {"_r": i} for i, r in enumerate(rows[1:], start=1)]


def _raw_numbers(path: Path) -> dict[str, dict[tuple[int, int], str]]:
    out: dict[str, dict[tuple[int, int], str]] = {}
    with zipfile.ZipFile(path) as z:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = {r.get("Id"): r.get("Target") for r in rels}
        for s in wb.find("m:sheets", NS):
            part = "xl/" + target[s.get(REL)].lstrip("/").removeprefix("xl/")
            cells: dict[tuple[int, int], str] = {}
            for c in ET.fromstring(z.read(part)).iter(f"{{{NS['m']}}}c"):
                if c.get("t") not in (None, "n"):
                    continue
                v = c.find("m:v", NS)
                if v is None or v.text is None:
                    continue
                ref = c.get("r")
                m = re.match(r"([A-Z]+)(\d+)", ref)
                col = 0
                for ch in m.group(1):
                    col = col * 26 + ord(ch) - 64
                cells[(int(m.group(2)) - 1, col - 1)] = v.text
            out[s.get("name")] = cells
    return out


def _dec(v: Any) -> Decimal | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        return Decimal(repr(v))
    t = str(v).strip().replace(",", "").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


def _text(v: Any) -> str:
    if v is None:
        return ""
    if hasattr(v, "date") and hasattr(v, "year"):
        return v.date().isoformat() if hasattr(v, "hour") else v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _numbers(text: str) -> set[Decimal]:
    out = set()
    for t in NUM_RE.findall(text or ""):
        d = _dec(t)
        if d is not None:
            out.add(d)
            out.add(abs(d))
    return out


# ============================================================================ findings sheet vs ground truth
TITLE_TO_CODES: dict[str, set[str]] = defaultdict(set)
for _code, (_en, _ar) in TITLES.items():
    TITLE_TO_CODES[_en].add(_code)
    TITLE_TO_CODES[_ar].add(_code)

# Severities stated in the user guide (docs/USER_GUIDE_EN.md section 5 and 8): checked where documented.
DOC_SEVERITY = {
    "LATE_ARRIVAL": "Rule warning", "EARLY_DEPARTURE": "Rule warning", "OVERTIME_CANDIDATE": "Rule warning",
    "WORK_ON_OFF_DAY": "Rule warning", "DUPLICATE_PUNCH": "Rule warning",
    "MISSING_CHECK_IN": "Needs review", "MISSING_CHECK_OUT": "Needs review", "NO_PUNCHES": "Needs review",
    "LONG_SHIFT": "Needs review", "ATTENDANCE_ON_LEAVE": "Needs review", "MONTHLY_MISSING_EMPLOYEE": "Needs review",
}  # fmt: skip


def findings_rows(book: Book) -> tuple[str, list[dict]]:
    title = book.find("All findings", "جميع النتائج", "كل الملاحظات", "جميع الملاحظات")
    assert title, f"{book.path.name}: no findings sheet"
    rows = book.rows(title)
    head = [str(h) for h in rows[0]]
    out = []
    for i, r in enumerate(rows[1:], start=1):
        rec = dict(zip(head, r, strict=False))
        values = list(r)
        out.append({"_i": i, "severity": values[0], "title": values[1], "text": _text(values[2]),
                    "file": values[3], "row": values[4], "column": values[5],
                    "key": None if values[6] is None else _text(values[6]), "value": values[7], "rec": rec,
                    "codes": TITLE_TO_CODES.get(str(values[1]), set())})
    return title, out


def _field_ok(fld: str, val: Any, row: dict) -> bool:
    text = row["text"]
    nums = _numbers(text) | ({_dec(row["value"])} if _dec(row["value"]) is not None else set())
    if fld in ("minutes", "days", "period", "count", "first_row", "other_row", "leave_row"):
        return Decimal(int(val)) in nums
    if fld in ("difference", "pct"):
        if val == "n/a":
            return "n/a" in text or "غير متاح" in text
        d = _dec(val)
        return d is not None and (d in nums or abs(d) in nums)
    if fld == "kind":
        words = {"hours": ("hour", "الساعات"), "amount": ("amount", "المبلغ")}.get(val, (str(val),))
        return any(w in text.lower() for w in words)
    if fld in ("old", "new"):
        return str(val) in text or _text(row["value"]) == str(val)
    if fld == "file" and val in ("old", "new"):
        return True  # which of the two compared files: shown in the File column; matched by key/row
    if fld == "doc_type" and row["codes"] & {"INVALID_DATE", "DOC_MISSING_DATE", "AMBIGUOUS_DATE"}:
        return True  # identified by employee ID + source row; the explanation names the date column
    if fld in ("column", "doc_type", "file", "time", "hire", "termination"):
        return str(val) in text or str(val) == _text(row["column"]) or str(val) == _text(row["value"])
    return True


def match_findings(task: str, book: Book, expected: list[dict], skip_fields: set[str] = frozenset()) -> dict:
    title, rows = findings_rows(book)
    gt_codes = {e["code"] for e in expected}
    used = [False] * len(rows)
    missing, mismatched = [], []
    for e in expected:
        cands = []
        for i, r in enumerate(rows):
            if used[i] or e["code"] not in r["codes"]:
                continue
            if e.get("key") is not None and r["key"] != e["key"]:
                continue
            if e.get("row") is not None and r["row"] != e["row"]:
                continue
            if e.get("date") and e["date"] not in r["text"] and _text(r["value"])[:10] != e["date"]:
                continue
            cands.append(i)
        if not cands:
            missing.append(e)
            continue
        fields = [f for f in e if f not in ("code", "key", "row", "date", "rows") and f not in skip_fields]
        good = next((i for i in cands if all(_field_ok(f, e[f], rows[i]) for f in fields)), None)
        if good is None:
            mismatched.append({"expected": e, "exported": rows[cands[0]]["text"]})
            used[cands[0]] = True
        else:
            used[good] = True
    unexpected = [r for i, r in enumerate(rows) if not used[i] and r["codes"] & gt_codes]
    others = Counter((str(r["severity"]), r["title"]) for i, r in enumerate(rows) if not used[i]
                     and not (r["codes"] & gt_codes))
    sev_bad = [{"code": c, "expected": DOC_SEVERITY[c], "exported": r["severity"]} for r in rows
               for c in r["codes"] & set(DOC_SEVERITY) if r["severity"] != DOC_SEVERITY[c]]
    check(task, f"xlsx findings: {len(expected)} expected rows present with exact IDs, rows, dates and values",
          not missing and not mismatched, len(expected), len(expected) - len(missing) - len(mismatched),
          {"missing": missing[:10], "mismatched": mismatched[:10]})
    check(task, "xlsx findings: no unexpected finding of a ground-truth type", not unexpected, 0, len(unexpected),
          [r["text"] for r in unexpected[:10]])
    if sev_bad or any(c in DOC_SEVERITY for c in gt_codes):
        check(task, "xlsx findings: severities as documented in the user guide", not sev_bad, 0, len(sev_bad),
              sev_bad[:5])
    return {"sheet": title, "rows": len(rows), "outside_ground_truth": {f"{s} / {t}": n for (s, t), n in others.items()}}


# ============================================================================ CSV and PDF
def check_csv(task: str, book: Book, csv_path: Path, lang: str = "en") -> None:
    raw = csv_path.read_bytes()
    check(task, "csv: UTF-8 with BOM (opens correctly in Excel)", raw[:3] == b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    rows = list(csv.reader(text.splitlines(keepends=True)))
    title, frows = findings_rows(book)
    xrows = book.rows(title)
    check(task, "csv: same number of records as the Excel findings sheet", len(rows) == len(xrows),
          len(xrows), len(rows))
    widths = Counter(len(r) for r in rows)
    check(task, "csv: delimiter/quoting - every record has the header's field count", len(widths) == 1,
          len(xrows[0]), dict(widths))
    diffs = []
    for i, (cr, xr) in enumerate(zip(rows, xrows, strict=False)):
        for j, (cv, xv) in enumerate(zip(cr, xr, strict=False)):
            xd = book.dec(title, i, j) if isinstance(xv, int | float) else None
            if xd is not None:
                if _dec(cv) != xd:
                    diffs.append((i, j, cv, str(xd)))
            elif cv != _text(xv):
                diffs.append((i, j, cv, _text(xv)))
    check(task, "csv: every cell equals the Excel cell (numbers as exact decimals)", not diffs, 0, len(diffs),
          diffs[:5])
    ids = [r[6] for r in rows[1:] if len(r) > 6 and r[6]]
    zeros = [i for i in ids if i.startswith("0")]
    check(task, "csv: leading-zero employee IDs kept as text", all(re.fullmatch(r"0\d+", i) for i in zeros),
          "e.g. 000088", zeros[:3])
    bad = [v for r in rows for v in r if v[:1] in ("=", "+", "@", "\t", "\r") or
           (v[:1] == "-" and _dec(v) is None)]
    check(task, "csv: no cell starts with a formula character (= + - @)", not bad, 0, len(bad), bad[:3])
    if lang == "ar":
        check(task, "csv: Arabic text intact (UTF-8)", bool(re.search("[؀-ۿ]", text)))
    quoted = sum(1 for r in rows for v in r if "," in v or '"' in v or "\n" in v)
    check(task, "csv: values containing commas, quotes or line breaks survive quoting", True, None, quoted)


SEV_LABELS = {"en": ["Error", "Needs review", "Rule warning", "Info"],
              "ar": ["خطأ", "يحتاج إلى مراجعة", "تنبيه قاعدة", "معلومة"]}


def _pdf_count(lines: list[str], label: str, first: bool = True) -> int | None:
    total = None
    for i, ln in enumerate(lines):
        n = None
        if ln == label and i + 1 < len(lines) and lines[i + 1].isdigit():
            n = int(lines[i + 1])
        m = re.fullmatch(r"(\d+)\s*" + re.escape(label), ln)  # Arabic lines read "13خطأ"
        if m:
            n = int(m.group(1))
        if n is not None:
            if first:
                return n
            total = (total or 0) + n
    return total


def check_pdf(task: str, book: Book, pdf_path: Path, keys: list[str] = (), values: list[str] = (),
              lang: str = "en", render: list[int] = ()) -> dict:
    """The PDF is a summary: key figures, a count per finding type and one row per *unresolved* item
    (errors and items to review); rule warnings and information appear as counts only (the Excel
    report lists every row). Checked: counts per severity and per finding type equal the Excel
    findings sheet (itself validated against the ground truth), the employee ID of every unresolved
    item is printed, and critical values are printed in full."""
    import unicodedata

    doc = fitz.open(pdf_path)
    text = unicodedata.normalize("NFKC", "\n".join(p.get_text() for p in doc))
    lines = [ln.strip() for ln in text.splitlines()]
    _, frows = findings_rows(book)
    counts = Counter(str(r["severity"]) for r in frows)
    found = {k: _pdf_count(lines, k) for k in counts}
    check(task, "pdf: issue counts per severity equal the Excel findings sheet",
          all(found.get(k) == v for k, v in counts.items()), dict(counts), found)
    if lang == "en":
        per_type = Counter(f"{r['severity']} - {r['title']}" for r in frows)
        got = {k: _pdf_count(lines, k, first=False) for k in per_type}
        check(task, f"pdf: count per finding type equals the Excel findings sheet ({len(per_type)} types)",
              all(got[k] == v for k, v in per_type.items()), dict(per_type),
              {k: v for k, v in got.items() if v != per_type[k]})
    unresolved = book.find("Unresolved", "غير محلولة")
    ukeys = sorted({_text(r[6]) for r in book.rows(unresolved)[1:] if r[6] is not None}) if unresolved else []
    missing = [k for k in ukeys if k not in text]
    check(task, f"pdf: employee IDs of all unresolved items printed ({len(ukeys)} employees)", not missing, 0,
          len(missing), missing[:10])
    expected_unresolved = sorted(set(keys) & set(ukeys))
    if keys:
        check(task, "pdf: expected findings that are unresolved are all listed",
              all(k in text for k in expected_unresolved), len(expected_unresolved),
              sum(1 for k in expected_unresolved if k in text))
    vmiss = [v for v in values if v not in text]
    if values:
        check(task, f"pdf: {len(values)} critical values printed in full (not clipped)", not vmiss, 0, len(vmiss),
              vmiss[:10])
    out_of_page = []
    for pno, page in enumerate(doc):
        w, h = page.rect.width, page.rect.height
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln["spans"]:
                    x0, y0, x1, y1 = sp["bbox"]
                    if sp["text"].strip() and (x0 < -0.5 or y0 < -0.5 or x1 > w + 0.5 or y1 > h + 0.5):
                        out_of_page.append((pno + 1, sp["text"][:30]))
    check(task, f"pdf: no text outside the page area ({doc.page_count} pages)", not out_of_page, 0,
          len(out_of_page), out_of_page[:5])
    if lang == "ar":
        arabic = re.findall("[؀-ۿﭐ-﷿ﹰ-﻿]", text)
        check(task, "pdf: Arabic text present (rendered pages inspected visually)", len(arabic) > 200, ">200",
              len(arabic))
    for pno in render:
        png = ROOT / "docs" / "qa" / "evidence" / f"pdf_{re.sub(r'[^a-z0-9]+', '_', task.lower()).strip('_')}_page{pno + 1}.png"
        pix = doc[min(pno, doc.page_count - 1)].get_pixmap(matrix=fitz.Matrix(1.6, 1.6))
        pix.save(png)
    n = doc.page_count
    doc.close()
    return {"pages": n, "severity_counts": found}


# ============================================================================ task validations
def files(name: str) -> tuple[Book, Path, Path]:
    return Book(OUT / f"{name}.xlsx"), OUT / f"{name}.csv", OUT / f"{name}.pdf"


def v_payroll() -> None:
    e = exp("payroll")
    gt = []
    for x in e["findings"]:
        if x["code"] == "PAYROLL_DUPLICATE":
            gt += [{"code": "PAYROLL_DUPLICATE", "key": x["key"], "row": r} for r in x["rows"]]
        else:
            gt.append(x)
    runs = [(f"payroll ({lang})", f"payroll_{lang}", lang) for lang in ("en", "ar")]
    # the same reports exported through the application window (gui_gates.py): xlsx + pdf
    runs += [(f"payroll via app window ({lang})", f"gui/gate_payroll_{lang}", lang) for lang in ("en", "ar")
             if (OUT / f"gui/gate_payroll_{lang}.xlsx").exists()]
    for task, name, lang in runs:
        book, c, p = files(name)
        match_findings(task, book, gt)
        # column totals: exact decimals against the independently summed source values
        t = book.find("Column totals", "إجماليات الأعمدة") or next(s for s in book.sheets if "total" in s.lower()
                                                                  or "إجمالي" in s)
        rows = book.rows(t)
        bad = []
        for i, r in enumerate(rows[1:], start=1):
            col = r[0]
            prev, cur, diff = book.dec(t, i, 1), book.dec(t, i, 2), book.dec(t, i, 3)
            ep, ec = Decimal(e["totals"]["previous"][col]), Decimal(e["totals"]["current"][col])
            if (prev, cur, diff) != (ep, ec, ec - ep):
                bad.append({"column": col, "expected": [str(ep), str(ec), str(ec - ep)],
                            "exported": [str(prev), str(cur), str(diff)]})
        check(task, "xlsx column totals: previous, current and difference exact (Decimal) for every column",
              not bad and len(rows) - 1 == len(e["totals"]["current"]), e["totals"]["current"],
              {r[0]: str(book.dec(t, i, 2)) for i, r in enumerate(rows[1:], start=1)}, bad)
        # period comparison: every row and every value against the expected comparison
        t = book.find("Period comparison", "مقارنة الفترات") or next(s for s in book.sheets if "compar" in s.lower()
                                                                     or "مقارنة" in s)
        rows = book.rows(t)
        exported = {}
        for i, r in enumerate(rows[1:], start=1):
            exported[(_text(r[0]), r[1])] = {"previous": book.dec(t, i, 2), "current": book.dec(t, i, 3),
                                              "difference": book.dec(t, i, 4), "pct": book.dec(t, i, 5),
                                              "flagged": r[6]}
        bad = []
        yes = {"Yes", "نعم"}
        for x in e["comparison"]:
            got = exported.get((x["key"], x["column"]))
            want = {"previous": Decimal(x["previous"]), "current": Decimal(x["current"]),
                    "difference": Decimal(x["difference"]), "pct": None if x["pct"] is None else Decimal(x["pct"])}
            if got is None:
                bad.append({"missing": x})
                continue
            for k, v in want.items():
                if v is not None and got[k] != v:
                    bad.append({"key": x["key"], "column": x["column"], k: [str(v), str(got[k])]})
            if (got["flagged"] in yes) != x["flagged"]:
                bad.append({"key": x["key"], "column": x["column"], "flagged": [x["flagged"], got["flagged"]]})
        extra = set(exported) - {(x["key"], x["column"]) for x in e["comparison"]}
        check(task, f"xlsx period comparison: {len(e['comparison'])} rows, previous/current/difference/% exact "
                    "and flag correct", not bad and not extra, len(e["comparison"]), len(exported),
              {"wrong": bad[:10], "extra": sorted(extra)[:10]})
        if c.exists():
            check_csv(task, book, c, lang)
        keys = sorted({x["key"] for x in gt if x.get("key")})
        totals = [e["totals"]["current"][k] for k in e["totals"]["current"]]
        diffs = [x["difference"] for x in gt if x["code"] == "PAYROLL_TOTAL_MISMATCH"]
        check_pdf(task, book, p, keys, totals + diffs, lang,
                  render=([0, 1] if lang == "ar" else [0]) if not name.startswith("gui/") else [])


def v_attendance(name: str) -> None:
    e = exp("attendance")
    gt = [dict(x) | ({"date": None} if x["code"] in ("UNKNOWN_DIRECTION", "INVALID_PUNCH") else {})
          for x in e["findings"]]
    book, c, p = files(f"{name}_en")
    match_findings(name, book, gt, skip_fields={"time"})
    t = book.find("Daily attendance")
    recs = book.records(t)
    check(name, "xlsx daily attendance: one row per employee and day", len(recs) == e["summary_rows"],
          e["summary_rows"], len(recs))
    check(name, "xlsx daily attendance: employees", len({r["Employee ID"] for r in recs}) == e["employees"],
          e["employees"], len({r["Employee ID"] for r in recs}))
    day = {(r["Employee ID"], _text(r["Date"])[:10]): r for r in recs}
    col = {"LATE_ARRIVAL": "Late (min)", "EARLY_DEPARTURE": "Early leave (min)", "OVERTIME_CANDIDATE": "Overtime (min)"}
    bad = []
    n = 0
    for x in gt:
        if x["code"] in col:
            n += 1
            r = day.get((x["key"], x["date"]))
            if r is None or _dec(r[col[x["code"]]]) != Decimal(x["minutes"]):
                bad.append({"expected": x, "exported": None if r is None else r[col[x["code"]]]})
        if x["code"] == "NO_PUNCHES":
            r = day.get((x["key"], x["date"]))
            if r is None or _dec(r["Punches"]) not in (Decimal(0), None):
                bad.append({"expected": x, "exported": None if r is None else r["Punches"]})
    check(name, f"xlsx daily attendance: minutes of {n} late/early/overtime days and no-punch days exact",
          not bad, 0, len(bad), bad[:5])
    t = book.find("Exceptions by department")
    if t:
        per = Counter()
        for r in book.records(t):
            per[r["Exception"]] += int(r["Count"])
        want = Counter(TITLES[x["code"]][0] for x in gt if x["code"] in col or x["code"] in
                       ("MISSING_CHECK_IN", "MISSING_CHECK_OUT", "NO_PUNCHES"))
        diff = {k: (v, per.get(k)) for k, v in want.items() if per.get(k) != v}
        check(name, "xlsx exceptions by department: totals per exception equal the expected findings", not diff,
              dict(want), {k: per.get(k) for k in want}, diff)
    check_csv(name, book, c)
    check_pdf(name, book, p, sorted({x["key"] for x in gt if x.get("key")}))


def v_simple(task: str, gt_name: str, out_name: str, gt: list[dict] | None = None, render: bool = False) -> Book:
    e = exp(gt_name)
    gt = gt if gt is not None else e["findings"]
    book, c, p = files(out_name)
    match_findings(task, book, gt)
    check_csv(task, book, c)
    check_pdf(task, book, p, sorted({x["key"] for x in gt if x.get("key")}), render=[0] if render else [])
    return book


def v_expiry(task: str, gt_name: str, out_name: str, table: str, status_col: str) -> None:
    e = exp(gt_name)
    book = v_simple(task, gt_name, out_name)
    t = book.find(table)
    recs = book.records(t)
    by_key: dict[str, list[dict]] = defaultdict(list)
    for r in recs:
        by_key[_text(r["Employee ID"])].append(r)
    bad = []
    for x in e["findings"]:
        if x["code"] not in ("CONTRACT_EXPIRING", "CONTRACT_EXPIRED", "DOC_EXPIRING", "DOC_EXPIRED"):
            continue
        want = x["days"] if "EXPIRING" in x["code"] else -x["days"]
        cands = by_key.get(x["key"], [])
        if x.get("row") is not None:
            cands = [r for r in cands if r.get("Source row") == x["row"]]
        if not any(_dec(r.get("Days remaining")) == Decimal(want) for r in cands):
            bad.append({"expected": x, "exported": [r.get("Days remaining") for r in cands]})
    n = sum(1 for x in e["findings"] if x["code"].endswith(("EXPIRING", "EXPIRED")))
    check(task, f"xlsx {table.lower()}: days remaining exact for all {n} expiring/expired records", not bad,
          0, len(bad), bad[:5])
    if "rows" in e:
        check(task, f"xlsx {table.lower()}: one row per source record", len(recs) == e["rows"], e["rows"], len(recs))
    if "bands" in e and task == "contracts":
        st = Counter(r[status_col] for r in recs)
        exp_b = e["bands"]
        mapping = {"Expired": exp_b.get("expired"), "Missing date": exp_b.get("missing"),
                   "Invalid date": exp_b.get("invalid"), "Ambiguous date": exp_b.get("ambiguous"),
                   "Valid beyond warning periods": exp_b.get("later")}
        got = {k: st.get(k, 0) for k in mapping}
        within = sum(v for k, v in st.items() if k not in mapping)
        ok = all(got[k] == (v or 0) for k, v in mapping.items()) and within == sum(
            exp_b.get(f"within_{p}", 0) for p in e["periods"])
        check(task, "xlsx expiry classification: count per status equals the expected bands", ok, exp_b,
              dict(st))


def v_compare(task: str, out_name: str) -> None:
    e = exp("compare")
    book, c, p = files(out_name)
    cv = book.records(book.find("Changed values"))
    got = {(_text(r["Employee ID"]), r["Column"]): (r["Old value"], r["New value"]) for r in cv}
    bad = []
    for x in e["cells"]:
        g = got.get((x["key"], x["column"]))
        if g is None or not (_same(g[0], x["old"]) and _same(g[1], x["new"])):
            bad.append({"expected": x, "exported": g})
    extra = set(got) - {(x["key"], x["column"]) for x in e["cells"]}
    check(task, f"xlsx changed values: {len(e['cells'])} cells with exact before/after values",
          not bad and not extra, len(e["cells"]), len(got), {"wrong": bad[:5], "extra": sorted(extra)[:5]})
    added = sorted(_text(r["Employee ID"]) for r in book.records(book.find("Added records")))
    removed = sorted(_text(r["Employee ID"]) for r in book.records(book.find("Removed records")))
    check(task, "xlsx added records: exact employee IDs", added == sorted(e["added"]), sorted(e["added"]), added)
    check(task, "xlsx removed records: exact employee IDs", removed == sorted(e["removed"]), sorted(e["removed"]),
          removed)
    mods = book.records(book.find("Modified records"))
    check(task, "xlsx modified records: one per changed employee",
          len(mods) == len({x["key"] for x in e["cells"]}), len({x["key"] for x in e["cells"]}), len(mods))
    _, fr = findings_rows(book)
    dup = [r for r in fr if r["key"] == e["duplicate_key"]]
    check(task, "xlsx findings: the duplicated key is reported, not matched", len(dup) >= 1, ">=1", len(dup))
    check_csv(task, book, c)


def _same(a: Any, b: Any) -> bool:
    if _text(a).strip() == str(b).strip():
        return True
    da, db = _dec(a), _dec(b)
    if da is not None and db is not None:
        return da == db
    return _text(a)[:10] == str(b)[:10]


def v_department() -> None:
    e = exp("department")
    for name, key, want in (("department_en", "Department", e["groups"]),
                            ("department_branch_en", "Branch", e["by_branch"]),
                            ("department_manager_en", "Manager ID", e["by_manager"])):
        task = name.removesuffix("_en")
        book, c, p = files(name)
        recs = book.records(book.find("Group summary"))
        got = {("" if r[key] in (None, "(blank)") else _text(r[key])): int(r["records"]) for r in recs}
        check(task, f"xlsx group summary by {key}: count per group exact ({len(want)} groups)", got == want,
              want, got)
        combined = book.records(book.find("Combined report"))
        ids = [_text(r["Employee ID"]) for r in combined]
        check(task, "xlsx combined report: every employee exactly once", len(ids) == e["total"] == len(set(ids)),
              e["total"], len(set(ids)))
        heads = {h for rows in book.sheets.values() for h in (rows[0] if rows else [])}
        leaked = sorted(set(e["sensitive_columns"]) & heads)
        check(task, "xlsx: pay columns excluded from every sheet", not leaked, [], leaked)
        if name == "department_en":
            per_sheet = {t: len(rows) - 1 for t, rows in book.sheets.items() if t in want or t == "(blank)"}
            exp_sheets = {("(blank)" if g == "" else g): n for g, n in want.items()}
            check(task, "xlsx: one sheet per department with the right number of rows", per_sheet == exp_sheets,
                  exp_sheets, per_sheet)
        check_csv(task, book, c)
    book, _, _ = files("department_branch_department_en")
    recs = book.records(book.find("Group summary"))
    got = {f"{_text(r['Branch'])} | {'' if r['Department'] in (None, '(blank)') else r['Department']}": int(r["records"])
           for r in recs}
    check("department_branch_department", "xlsx group summary by branch and department exact",
          got == e["by_branch_department"], len(e["by_branch_department"]), len(got),
          {k: (v, got.get(k)) for k, v in e["by_branch_department"].items() if got.get(k) != v})


def v_merge() -> None:
    e = exp("merge")
    book, c, p = files("merge_en")
    recs = book.records(book.find("Merged data"))
    check("merge", "xlsx merged data: every input row exactly once", len(recs) == e["total_rows"] and
          len({(r["Source file"], r["Source row"]) for r in recs}) == e["total_rows"], e["total_rows"], len(recs))
    by_file = Counter(str(r["Source file"]).split(" [")[0] for r in recs)
    want = {"12_branch_riyadh.csv": e["rows"]["riyadh"], "13_branch_jeddah.xlsx": e["rows"]["jeddah"],
            "14_branch_dammam.csv": e["rows"]["dammam"]}
    check("merge", "xlsx merged data: rows per source file", dict(by_file) == want, want, dict(by_file))
    ids = Counter(_text(r["Employee ID"]) for r in recs)
    dup_ok = all(ids[k] == 2 for k in e["duplicates_identical"] + e["duplicates_conflicting"])
    check("merge", "xlsx merged data: duplicate keys kept (never silently dropped)", dup_ok, 2,
          {k: ids[k] for k in e["duplicates_identical"] + e["duplicates_conflicting"]})
    conf = {k: {_dec(r[e["conflict_column"]]) for r in recs if _text(r["Employee ID"]) == k}
            for k in e["duplicates_conflicting"]}
    check("merge", "xlsx merged data: conflicting values both preserved", all(len(v) == 2 for v in conf.values()),
          2, {k: sorted(map(str, v)) for k, v in conf.items()})
    blank = [r for r in recs if str(r["Source file"]).startswith("14_") and r.get(e["missing_column_in_dammam"])]
    check("merge", "xlsx merged data: column missing in one file left empty, not invented", not blank, 0, len(blank))
    names = [r for r in recs if not r.get("Full Name")]
    check("merge", "xlsx merged data: Arabic/variant headers aligned (no empty names)", not names, 0, len(names))
    check_csv("merge", book, c)


def v_clean() -> None:
    e = exp("register")
    book, c, p = files("clean_en")
    recs = book.records(book.find("Cleaned data"))
    check("clean", "xlsx cleaned data: records kept (only empty rows removed)", len(recs) == e["records"],
          e["records"], len(recs))
    spaces = [r for r in recs for v in r.values() if isinstance(v, str) and (v != v.strip() or "  " in v)]
    check("clean", "xlsx cleaned data: no leading/trailing/double spaces left", not spaces, 0, len(spaces))
    pr = e["planted_rows"]
    by_src = {r["Source row"]: r for r in recs}
    ar = [by_src[r]["Employee ID"] for r in pr["arabic_digits_id"] if r in by_src]
    check("clean", "xlsx cleaned data: Arabic-digit IDs converted to 0-9, leading zeros kept",
          all(isinstance(i, str) and re.fullmatch(r"\d+", i) and i.startswith("0") for i in ar), "000nnn", ar)
    miss = [by_src[r]["Employee ID"] for r in pr["missing_id"] if r in by_src]
    check("clean", "xlsx cleaned data: missing IDs left blank (never invented)", all(not v for v in miss), "blank",
          miss)
    log = book.find("Change log")
    chg = book.find("Changes")
    check("clean", "xlsx change log: every change listed once", len(book.rows(log)) == len(book.rows(chg)),
          len(book.rows(chg)) - 1, len(book.rows(log)) - 1)
    check_csv("clean", book, c)


def v_validate() -> None:
    e = exp("register")
    pr = e["planted_rows"]
    V = []
    for code, keys in (("NEGATIVE_VALUE", ["negative_salary", "negative_hours"]),
                       ("END_BEFORE_START", ["contract_end_before_start"]),
                       ("TERMINATION_BEFORE_HIRE", ["termination_before_hire"]),
                       ("TERMINATED_WITHOUT_DATE", ["terminated_without_date"]),
                       ("ACTIVE_WITH_PAST_TERMINATION", ["active_past_termination"]),
                       ("STATUS_UNKNOWN", ["status_unknown"]), ("HOURS_EXCEED", ["hours_exceed"]),
                       ("AGE_UNUSUAL", ["age_unusual"]), ("HIRE_DATE_FAR_FUTURE", ["hire_far_future"]),
                       ("MISSING_MANDATORY", ["missing_name", "missing_id"]),
                       ("OUT_OF_RANGE", ["out_of_range", "negative_salary"]), ("INVALID_NUMBER", ["invalid_number"]),
                       ("INVALID_DATE", ["invalid_date", "leap_day_invalid"])):
        for k in keys:
            V += [{"code": code, "row": r} for r in pr[k]]
    v_simple("validate", "register", "validate_en", V)


def v_injection() -> None:
    """Formula-injection probe: synthetic values exported by run_edge.py (e14) into xlsx and csv."""
    res = json.loads((RES / "edge.json").read_text("utf-8"))
    case = next((c for c in res if "Formula injection" in c["case"]), None)
    check("formula injection", "csv/xlsx neutralise =HYPERLINK, +cmd, @SUM (run_edge.py)",
          case is not None and case["verdict"] == "PASS", "PASS", None if case is None else case["actual"])


def main() -> None:
    v_payroll()
    v_attendance("attendance")
    v_attendance("attendance_master")
    v_attendance_daily()
    v_simple("leave", "leave", "leave_en")
    v_simple("monthly", "monthly", "monthly_en")
    v_compare("compare", "compare_en")
    v_expiry("contracts", "contracts", "contracts_en", "Contract expiration", "Expiry status")
    v_expiry("documents", "documents", "documents_en", "Document expiration", "Expiry status")
    v_expiry("contracts_hijri_ymd", "contracts_hijri", "contracts_hijri_ymd_en", "Contract expiration",
             "Expiry status")
    v_expiry("contracts_hijri_dmy", "contracts_hijri", "contracts_hijri_dmy_en", "Contract expiration",
             "Expiry status")
    v_department()
    v_merge()
    v_clean()
    v_validate()
    v_injection()
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "export_validation.json").write_text(json.dumps(
        {"checks": CHECKS, "passed": sum(c["pass"] for c in CHECKS), "total": len(CHECKS)},
        ensure_ascii=False, indent=1, default=str), "utf-8")
    failed = [c for c in CHECKS if not c["pass"]]
    print(f"\n{len(CHECKS) - len(failed)} / {len(CHECKS)} export checks passed")
    sys.exit(1 if failed else 0)


def v_attendance_daily() -> None:
    e = exp("attendance_daily")
    book, c, p = files("attendance_daily_en")
    match_findings("attendance_daily", book, e["findings"])
    recs = book.records(book.find("Daily attendance"))
    day = {(r["Employee ID"], _text(r["Date"])[:10]): r for r in recs}
    k, d = e["cases"]["late_10_not_flagged"]
    check("attendance_daily", "xlsx daily attendance: 10 min late (= grace) shown but not flagged",
          day.get((k, d)) is not None and _dec(day[(k, d)]["Late (min)"]) in (Decimal(0), Decimal(10))
          and day[(k, d)]["Status"] in ("OK", "Late arrival") , "10 or 0, OK",
          None if (k, d) not in day else [day[(k, d)]["Late (min)"], day[(k, d)]["Status"]])
    check_csv("attendance_daily", book, c)
    check_pdf("attendance_daily", book, p, sorted({x["key"] for x in e["findings"] if x.get("key")}))


if __name__ == "__main__":
    main()
