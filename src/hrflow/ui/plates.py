"""Tool plates: the woven drawing on each tool desk (the prototype's ``strandPlate``), one per tool.

Every tool draws the record the reviewer has selected in its own results, with its own geometry from
the approved prototype, in its family's thread colour:

- Inspect file: three neighbouring columns as warp pairs; the selected column's ties run as far as its
  values are filled and valid.
- Logical validation: a value meets the rule line and drops into its notch; a duplicate joins it.
- Clean employee data: the original text, a woven arrow, the formatted text.
- Compare two files: the old and new records meet at their key and part into old and new values.
- Month-to-month changes: two month posts; a record present in both, new, or missing.
- Merge files: one thread per source file; the row's own source is woven into the combined set.
- Attendance audit: the day on a time line, from check-in to check-out, an open end when one is missing.
- Leave reconciliation: the approved leave interval and the attendance day that crosses it.
- Payroll pre-check: the amount leaves its previous level and settles at the current one.
- Contract expiry: days remaining on a 30 / 60 / 90 day horizon.
- Document expiry: the expiry date against the reference date.
- Department report: the department's records gathered into one strand.

Nothing is drawn that the selected record does not hold: every number, date and name comes from the
tool's result (its output table or finding), and the same record feeds the detail line under the plate
and the evidence popover. A record with no shape of its own (a finding about a whole file, a status
conflict) shows its words without a drawing, rather than a decorative one.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from hrflow.i18n import finding_message, tr
from hrflow.ui import marks, probe, theme
from hrflow.ui.weave import Fiber, Mark, Probe, Weave

VIEW = (256.0, 82.0)
TEMPO = {  # seconds per pass of the travelling light (prototype strandPlate tempos)
    "inspect": 4.1,
    "validate": 5.3,
    "clean": 3.8,
    "compare": 4.8,
    "monthly": 5.8,
    "merge": 4.6,
    "attendance": 6.1,
    "leave": 5.4,
    "payroll": 5.6,
    "contracts": 6.8,
    "documents": 6.4,
    "department": 5.2,
}
# the result table each desk opens on after a run, whose selected row the plate draws (None: findings)
PROOF: dict[str, str | None] = {
    "inspect": "out.column_profile",
    "validate": None,
    "clean": "out.changes",
    "compare": "out.cell_changes",
    "monthly": "out.monthly_changes",
    "merge": "out.merged_data",
    "attendance": None,
    "leave": "out.attendance_during_leave",
    "payroll": "out.period_changes",
    "contracts": "out.contract_expiry",
    "documents": "out.document_expiry",
    "department": "out.group_summary",
}
DUPLICATE_CODES = {"DUPLICATE_ID", "EXACT_DUPLICATE_ROW", "CONFLICTING_RECORD", "MERGE_DUPLICATE"}


# ------------------------------------------------------------------------------------------ values
def dec(v: Any) -> Decimal | None:
    if v is None or str(v).strip() in ("", "—", "-", "None"):
        return None
    try:
        d = Decimal(str(v).replace(",", "").replace("−", "-"))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def money(d: Decimal | None) -> str:
    """As written in the sheets: thousands separated, no trailing zero decimals (dashboard.money)."""
    if d is None:
        return "—"
    text = f"{d.quantize(Decimal('0.01')):,.2f}"
    return text[:-3] if text.endswith(".00") else text


def signed(d: Decimal | None) -> str:
    if d is None:
        return "—"
    sign = "+" if d > 0 else "−" if d < 0 else ""
    return f"{sign}{money(abs(d))}"


def day(v: Any) -> dt.date | None:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v).strip()[:10])
    except ValueError:
        return None


def minutes(v: Any) -> int | None:
    """Minutes after midnight of "08:11" or "2026-10-01 08:11"."""
    text = str(v or "").strip()
    if not text or text in ("None", "—"):
        return None
    hhmm = text.split(" ")[-1]
    try:
        h, m = hhmm.split(":")[:2]
        return int(h) * 60 + int(m)
    except ValueError:
        return None


def hhmm(m: int | None) -> str:
    return "—" if m is None else f"{m // 60:02d}:{m % 60:02d}"


def short(v: Any, n: int = 16) -> str:
    text = "" if v is None else str(v)
    return text if len(text) <= n else text[: n - 1] + "…"


def visible_spaces(v: Any) -> str:
    """Leading and trailing spaces shown, so "  Noura " and "Noura" read differently."""
    text = "" if v is None else str(v)
    core = text.strip(" ")
    lead = len(text) - len(text.lstrip(" "))
    trail = len(text) - len(text.rstrip(" "))
    return "·" * lead + core + "·" * trail if core else "·" * len(text)


def localized(v: Any) -> str:
    from hrflow.reports.localize import localize_value

    return localize_value(str(v)) or "" if v not in (None, "") else ""


_ROLE_ALIAS = {"previous": ("previous", "old"), "current": ("current", "new"), "data": ("data", "")}


def file_of(result: Any, slot: str | None = None, index: int = 0) -> str:
    """The file name of a tool input, by slot (role) or position."""
    ins = list(getattr(result, "inputs", []) or [])
    if slot is not None:
        names = _ROLE_ALIAS.get(slot, (slot,))
        ins = [i for i in ins if i.role in names]
    if index >= len(ins):
        return ""
    i = ins[index]
    return Path(i.path).name if i.path else i.label


def reference_date(result: Any) -> dt.date | None:
    for k, v in getattr(result, "rules", []) or []:
        if k == "rule.reference_date":
            return day(v)
    return None


# ------------------------------------------------------------------------------------------ record
@dataclass
class Record:
    """The selected row of a tool's result, with the fields its plate, detail and evidence use."""

    task: str
    kind: str  # the plate's variant for this tool
    v: dict[str, Any] = field(default_factory=dict)
    finding: Any = None

    def get(self, k: str, default: Any = "") -> Any:
        x = self.v.get(k)
        return default if x in (None, "") else x


def _row_where(df: Any, col: str, value: Any) -> dict[str, Any] | None:
    if df is None or col not in df.columns or value in (None, ""):
        return None
    import polars as pl

    hit = df.filter(pl.col(col).cast(pl.String) == str(value))
    return hit.row(0, named=True) if hit.height else None


def from_row(task: str, key: str, row: dict[str, Any], result: Any) -> Record | None:
    """A record from a row of output table ``key`` (column -> value)."""
    cols = list(row)
    if task == "inspect" and key == "out.column_profile":
        prof = result.output("out.column_profile")
        names = [str(x) for x in prof["column"].to_list()] if prof is not None else [str(row.get("column"))]
        return Record(task, "column", {**row, "names": names, "total": result.stats.get("input_records")})
    if task == "clean" and key == "out.changes":
        return Record(task, "format", dict(row))
    if task in ("compare", "monthly") and key == "out.cell_changes":
        v = {"key": row.get(cols[0]), "key_col": cols[0], **row}
        if task == "compare":
            return Record(task, "modified", v)
        return Record(
            task, "changed", {**v, "previous": row.get("old_value"), "current": row.get("new_value")}
        )
    if task == "compare" and key in ("out.added_records", "out.removed_records"):
        kind = "added" if key == "out.added_records" else "removed"
        return Record(task, kind, {"key": row.get(cols[0]), "key_col": cols[0], **row})
    if task == "compare" and key == "out.modified_records":
        return Record(task, "record", {"key": row.get(cols[0]), "key_col": cols[0], **row})
    if task == "monthly" and key == "out.monthly_changes":
        ct = str(row.get("change_type") or "")
        gone = ct in ("change.missing", "change.left_confirmed")
        kind = "new" if ct == "change.new_employee" else "missing" if gone else "changed"
        return Record(task, kind, {"key": row.get(cols[0]), **row})
    if task == "merge" and key in ("out.merged_data", "out.duplicates"):
        data = result.output("out.merged_data")
        files = list(dict.fromkeys(str(x) for x in data["Source file"].to_list())) if data is not None else []
        src = str(row.get("Source file") or "")
        keycol = next((c for c in cols if c not in ("Source file", "Source row")), "")
        count = 0
        if data is not None and src:
            import polars as pl

            count = data.filter(pl.col("Source file") == src).height
        total = data.height if data is not None else 0
        return Record(
            task,
            "row" if key == "out.merged_data" else "duplicate",
            {"file": src, "row": row.get("Source row"), "key": row.get(keycol), "key_col": keycol,
             "files": files, "count": count, "total": total},
        )  # fmt: skip
    if task == "attendance" and key == "out.daily_summary":
        code = ""
        if row.get("first_in") and not row.get("last_out"):
            code = "MISSING_CHECK_OUT"
        elif not row.get("first_in") and not row.get("last_out"):
            code = "NO_PUNCHES"
        return Record(task, "day", {"key": row.get("employee_id"), "code": code, **row})
    if task == "leave" and key == "out.attendance_during_leave":
        return Record(task, "crossing", {"key": row.get("employee_id"), **row})
    if task == "leave" and key == "out.leave_records":
        hit = _row_where(result.output("out.attendance_during_leave"), "leave_row", row.get("source_row"))
        return Record(
            task,
            "crossing" if hit else "interval",
            {"key": row.get("employee_id"), "leave_start": row.get("start"), "leave_end": row.get("end"),
             "leave_type": row.get("leave_type"), "leave_row": row.get("source_row"), "status": row.get("approval"),
             "date": hit.get("date") if hit else None},
        )  # fmt: skip
    if task == "payroll" and key == "out.period_changes":
        return Record(task, "change", {"key": row.get("employee_id"), "pct": row.get("change_pct"), **row})
    if task == "payroll" and key == "out.column_totals":
        return Record(
            task,
            "total",
            {"column": row.get("column"), "previous": row.get("previous_total"),
             "current": row.get("current_total"), "difference": row.get("difference")},
        )  # fmt: skip
    if task == "contracts" and key == "out.contract_expiry":
        return Record(task, "horizon", {"key": row.get("employee_id"), "ref": reference_date(result), **row})
    if task == "documents" and key == "out.document_expiry":
        return Record(task, "expiry", {"key": row.get("employee_id"), "ref": reference_date(result), **row})
    if task == "department" and key in ("out.group_summary", "out.missing_by_group"):
        dept = row.get(cols[0])
        summ = result.output("out.group_summary")
        records = row.get("records")
        if records is None and summ is not None:
            hit = _row_where(summ, summ.columns[0], dept)
            records = hit.get("records") if hit else None
        total = int(sum(int(x or 0) for x in summ["records"].to_list())) if summ is not None else 0
        miss = _row_where(result.output("out.missing_by_group"), cols[0], dept) or {}
        blanks = sum(1 for c, x in miss.items() if c != cols[0] and str(x or "0") not in ("0", ""))
        return Record(
            task,
            "group",
            {"group": dept, "group_col": cols[0], "records": records, "total": total, "blank_fields": blanks},
        )
    if task in ("validate", "inspect") and "source_row" in row:
        f = next(
            (x for x in result.findings if x.row is not None and str(x.row) == str(row["source_row"])), None
        )
        return from_finding(task, f, result) if f is not None else None
    return None


def from_finding(task: str, f: Any, result: Any) -> Record | None:
    """A record from a finding of ``task`` (the Issues view)."""
    if f is None:
        return None
    p = dict(f.params or {})
    base = {
        "key": f.key,
        "row": f.row,
        "column": f.column,
        "value": f.value,
        "source": f.source,
        "code": f.code,
    }
    if task == "inspect":
        prof = result.output("out.column_profile") if result is not None else None
        hit = _row_where(prof, "column", f.column)
        if hit is not None:
            rec = from_row(task, "out.column_profile", hit, result)
            if rec is not None:
                rec.finding = f
            return rec
        return Record(task, "words", base, f)
    if task == "validate" or (task == "clean" and f.code in DUPLICATE_CODES | {"MISSING_ID", "INVALID_DATE"}):
        if task == "clean":
            return Record(task, "review", {**base, "before": f.value or ""}, f)
        return Record(task, "duplicate" if f.code in DUPLICATE_CODES else "rule", {**base, **p}, f)
    if task == "clean":
        return Record(task, "review", {**base, "before": f.value or ""}, f)
    if task == "monthly":
        kind = "new" if "NEW" in f.code else "missing" if "MISSING" in f.code else "changed"
        return Record(
            task,
            kind,
            {**base, "previous": p.get("old"), "current": p.get("new"), "difference": p.get("difference")},
            f,
        )
    if task == "compare" and ("old" in p or "new" in p):
        return Record(task, "modified", {**base, "old_value": p.get("old"), "new_value": p.get("new")}, f)
    if task == "merge":
        data = result.output("out.merged_data") if result is not None else None
        files = list(dict.fromkeys(str(x) for x in data["Source file"].to_list())) if data is not None else []
        return Record(task, "duplicate", {**base, "files": files, "count": p.get("count"), "file": ""}, f)
    if task == "attendance":
        daily = result.output("out.daily_summary") if result is not None else None
        hit = None
        if daily is not None and f.key and p.get("date"):
            import polars as pl

            m = daily.filter((pl.col("employee_id") == str(f.key)) & (pl.col("date") == str(p["date"])))
            hit = m.row(0, named=True) if m.height else None
        return Record(task, "day", {**base, **p, **(hit or {})}, f)
    if task == "leave" and f.code == "ATTENDANCE_DURING_LEAVE":
        lv = _row_where(result.output("out.leave_records"), "source_row", p.get("leave_row")) or {}
        return Record(
            task,
            "crossing",
            {
                **base,
                **p,
                "leave_start": lv.get("start"),
                "leave_end": lv.get("end"),
                "status": lv.get("approval"),
            },
            f,
        )
    if task == "payroll" and "previous" in p and "current" in p:
        return Record(task, "change", {**base, **p}, f)
    if task == "payroll" and "approved" in p and "paid" in p:
        return Record(task, "overtime", {**base, **p}, f)
    if task in ("contracts", "documents") and day(f.value) is not None and p.get("days") not in (None, ""):
        days = int(p["days"])
        if f.code.endswith("EXPIRED"):
            days = -abs(days)
        v = {**base, **p, "days_remaining": days, "ref": reference_date(result)}
        if task == "contracts":
            return Record(task, "horizon", {**v, "contract_end": f.value}, f)
        return Record(task, "expiry", {**v, "expiry_date": f.value, "document_type": p.get("doc_type")}, f)
    return Record(task, "words", base, f)


# ------------------------------------------------------------------------------------------ drawing
@dataclass
class Drawing:
    fibers: list[Fiber]
    marks: list[Mark]
    probes: list[Probe]
    legend: str
    axis: str = ""


class _Pen:
    """The prototype's p()/dot()/txt()/line() helpers for one plate."""

    def __init__(self, task: str) -> None:
        self.task = task
        self.tone = marks.family_of(task)[1]
        self.fibers: list[Fiber] = []
        self.marks: list[Mark] = []
        self.probes: list[Probe] = []
        self._n = 0

    def faint(self, d: str) -> None:
        self.fibers.append(Fiber(d, "muted", 1.35, 0.72, living=False))

    def woven(self, d: str, probe_key: str = "thread") -> None:
        self.fibers.append(
            Fiber(d, self.tone, 2.35, 1.0, living=False, tracer=True, cycle=TEMPO[self.task],
                  order=self._n, key_thread=True)
        )  # fmt: skip
        self._n += 1
        if probe_key and not any(p.key == probe_key for p in self.probes):
            self.probes.append(Probe(probe_key, "", d=d, width=14))

    def knot(self, x: float, y: float, hollow: bool = False, probe_key: str = "point") -> None:
        self.marks.append(Mark("hollow" if hollow else "knot", x, y, tone=self.tone, radius=4))
        if probe_key:
            self.probes.append(Probe(probe_key, "", rect=(x - 7, y - 7, 14, 14)))

    def text(self, x: float, y: float, s: str, tone: str = "muted", size: float = 12, anchor: str = "middle",
             mono: bool = False, weight: int = 400) -> None:  # fmt: skip
        self.marks.append(
            Mark("text", x, y, s, tone=tone, size=size, anchor=anchor, mono=mono, weight=weight)
        )

    def line(self, x: float, y: float, x2: float, y2: float) -> None:
        self.faint(f"M{x:.1f} {y:.1f}L{x2:.1f} {y2:.1f}")

    def done(self, legend: str, axis: str = "") -> Drawing:
        return Drawing(self.fibers, self.marks, self.probes, legend, axis)


def draw(rec: Record) -> Drawing | None:
    fn = _DRAW.get(rec.task)
    if fn is None or rec.kind == "words":
        return None
    return fn(rec, _Pen(rec.task))


def _inspect(r: Record, p: _Pen) -> Drawing | None:
    names: list[str] = list(r.get("names", []) or [])
    col = str(r.get("column"))
    if col not in names:
        names = [col]
    i = names.index(col)
    start = max(0, min(i - 1, len(names) - 3))
    window = names[start : start + 3]
    total = int(r.get("total", 0) or 0)
    filled = int(r.get("filled", 0) or 0)
    invalid = int(r.get("invalid", 0) or 0)
    for j, name in enumerate(window):
        x = 45 + j * 72
        p.faint(f"M{x} 17v45m8-45v45")
        if j == i - start and total:
            # the ties run as far as the column is filled (top) and filled with valid values (bottom)
            top = max(2.0, 48 * filled / total)
            low = max(2.0, 48 * max(0, filled - invalid) / total)
            p.faint(f"M{x - 22} 33h48m-48 12h48")
            p.woven(f"M{x - 22} 33h{top:.1f}")
            p.woven(f"M{x - 22} 45h{low:.1f}", "valid")
            p.knot(x - 22 + top, 33)
        else:
            p.faint(f"M{x - 22} 33h48m-48 12h48")
        p.text(x + 4, 76, short(name, 13), tone="text" if j == i - start else "muted", size=11)
    kind = localized(r.get("type")) or str(r.get("type", ""))
    return p.done(f"{col} · {kind}", tr("plate.inspect_axis"))


def _validate(r: Record, p: _Pen) -> Drawing:
    p.faint("M10 30h90l18 9 18-9h105")
    if r.kind == "duplicate":
        p.woven("M10 54h80q18 0 27-13t24-13h102")
        p.knot(118, 40, hollow=True)
    else:
        p.woven("M10 32h92l16 23 17-23h108")
        p.knot(118, 55, hollow=True)
    ev = rule_evidence(r)
    if ev:
        p.text(118, 76, short(ev, 26), tone="text", size=11, mono=True)
    if r.get("column"):
        p.text(56, 20, short(r.get("column"), 18), size=11)
    return p.done(tr(f"code.{r.get('code')}"))


def rule_evidence(r: Record) -> str:
    """The value that made the rule speak, as the engine recorded it."""
    code = r.get("code")
    if code == "END_BEFORE_START" and r.get("end"):
        return f"{r.get('end')} < {r.get('start')}"
    if code in DUPLICATE_CODES and r.get("key"):
        return f"{r.get('key')} × {r.get('count', 2)}"
    if code in ("MISSING_MANDATORY", "MISSING_ID"):
        return tr("plate.blank")
    v = r.get("value")
    return str(v) if v not in (None, "") else ""


def _clean(r: Record, p: _Pen) -> Drawing:
    before = visible_spaces(r.get("before"))
    p.text(54, 49, short(before, 14), size=12, mono=True)
    if r.kind == "review":
        p.woven("M94 44q12-9 23 0t24 0h12")
        p.knot(160, 44, hollow=True)
        p.text(202, 49, tr("plate.needs_person"), size=11)
        return p.done(tr(f"code.{r.get('code')}"))
    p.woven("M94 44q12-9 23 0t24 0h12m-8-5 8 5-8 5")
    p.text(202, 49, short(visible_spaces(r.get("after")), 14), tone="text", size=12, mono=True)
    return p.done(str(r.get("column")), localized(r.get("rule")))


def _compare(r: Record, p: _Pen) -> Drawing:
    if r.kind in ("modified", "record"):
        p.faint("M14 24h70c23 0 20 18 42 18h20")
        p.woven("M14 60h70c23 0 20-18 42-18h20")
        p.woven("M146 42q21 0 34-15t65-5M146 42q21 0 34 15t65 5", "values")
        p.knot(136, 42, hollow=True)
        if r.kind == "modified":
            p.text(216, 14, short(r.get("old_value"), 14), size=11)
            p.text(216, 78, short(r.get("new_value"), 14), tone="text", size=11)
            legend = f"{r.get('key')} · {r.get('column')}"
        else:
            legend = f"{r.get('key')} · {tr('plate.fields_changed', n=r.get('changes', ''))}"
    elif r.kind == "added":
        p.faint("M14 24h70")
        p.woven("M14 60h70c23 0 20-18 42-18h120")
        p.knot(136, 42, hollow=True)
        legend = f"{r.get('key')} · {tr('plate.added')}"
    else:
        p.woven("M14 24h70c23 0 20 18 42 18")
        p.faint("M14 60h70")
        p.knot(136, 42, hollow=True)
        legend = f"{r.get('key')} · {tr('plate.removed')}"
    return p.done(legend, tr("plate.matched_key"))


def _monthly(r: Record, p: _Pen) -> Drawing:
    p.faint("M50 12v55M207 12v55")
    if r.kind != "new":
        p.knot(50, 44, probe_key="previous")
    if r.kind != "missing":
        p.knot(207, 32, probe_key="point")
    d = {"changed": "M50 44h51l49-12h57", "new": "M117 50q18-18 42-18h48", "missing": "M50 44h62l25 12"}[
        r.kind
    ]
    p.woven(d)
    if r.kind != "new" and r.get("previous"):
        p.text(50, 62, short(r.get("previous"), 14), size=11)
    if r.kind != "missing" and r.get("current"):
        p.text(207, 24, short(r.get("current"), 14), tone="text", size=11)
    word = {"changed": localized(r.get("change_type")) or tr("plate.changed"), "new": tr("plate.new_record"),
            "missing": tr("plate.missing_record")}[r.kind]  # fmt: skip
    col = r.get("column")
    return p.done(f"{word} · {col}" if col and r.kind == "changed" else word, tr("plate.months_axis"))


def _merge(r: Record, p: _Pen) -> Drawing:
    files: list[str] = list(r.get("files", []) or [])[:4] or [str(r.get("file"))]
    n = len(files)
    ys = [22 + 39 * k / (n - 1) for k in range(n)] if n > 1 else [42.0]
    for k, name in enumerate(files):
        y = ys[k]
        d = f"M12 {y:.0f}h61c28 0 31 {43 - y:.0f} 60 {43 - y:.0f}h112"
        if r.kind == "duplicate" or name == r.get("file"):
            p.woven(d)
        else:
            p.faint(d)
        p.text(14, y - 5, short(name, 22), size=9, anchor="start")
    p.knot(230, 43)
    if r.kind == "duplicate":
        return p.done(f"{r.get('key')} · {tr('plate.in_n_files', n=r.get('count', n))}")
    return p.done(f"{short(r.get('file'), 26)} · {tr('ev.row_n', n=r.get('row'))}")


def _attendance(r: Record, p: _Pen) -> Drawing | None:
    first = minutes(r.get("first_in"))
    last = minutes(r.get("last_out"))
    code = str(r.get("code"))
    if code in ("LATE_ARRIVAL", "DUPLICATE_PUNCH", "MISSING_CHECK_OUT") and first is None:
        first = minutes(r.get("time"))
    if code in ("EARLY_DEPARTURE", "OVERTIME_CANDIDATE") and last is None:
        last = minutes(r.get("time"))
    shift = str(r.get("shift") or "")
    s0 = minutes(shift.split("-")[0]) if "-" in shift else None
    s1 = minutes(shift.split("-")[1]) if "-" in shift else None
    known = [m for m in (first, last, s0, s1) if m is not None]
    if not known:
        return None
    lo = (min(known) // 60 - 1) * 60
    hi = (max(known) // 60 + 2) * 60
    span = max(60, hi - lo)

    def x(m: int) -> float:
        return 24 + 206 * (m - lo) / span

    p.faint("M24 45h206")
    if s0 is not None and s1 is not None:
        p.line(x(s0), 38, x(s0), 52)
        p.line(x(s1), 38, x(s1), 52)
        p.text(x(s0), 30, hhmm(s0), size=10)
        p.text(x(s1), 30, hhmm(s1), size=10)
    if code == "NO_PUNCHES" or first is None:
        a = x(s0) if s0 is not None else 24
        b = x(s1) if s1 is not None else 230
        p.knot(a, 45, hollow=True, probe_key="point")
        p.knot(b, 45, hollow=True, probe_key="end")
        p.probes.append(Probe("thread", "", d=f"M{a:.1f} 45H{b:.1f}", width=14))
        p.text(a, 68, "—", size=12)
        p.text(b, 68, "—", size=12)
    elif last is None:
        end = x(s1) if s1 is not None and x(s1) > x(first) + 30 else min(230.0, x(first) + 120)
        p.woven(f"M{x(first):.1f} 45H{min(end - 30, x(first) + 72):.1f}")
        p.knot(x(first), 45)
        p.knot(end, 45, hollow=True, probe_key="end")
        p.text(x(first), 68, hhmm(first), tone="text", size=12)
        p.text(end, 68, "—", size=12)
    else:
        p.woven(f"M{x(first):.1f} 45H{x(last):.1f}")
        p.knot(x(first), 45)
        p.knot(x(last), 45, probe_key="end")
        p.text(x(first), 68, hhmm(first), tone="text", size=12)
        p.text(x(last), 68, hhmm(last), tone="text", size=12)
    title = tr(f"code.{code}") if code else tr("plate.paired")
    if r.get("minutes"):
        title = f"{title} · {tr('plate.minutes', n=r.get('minutes'))}"
    return p.done(title, str(r.get("date") or ""))


def _leave(r: Record, p: _Pen) -> Drawing | None:
    a, b, c = day(r.get("leave_start")), day(r.get("leave_end")), day(r.get("date"))
    if a is None or b is None:
        return None
    lo = min(a, c or a) - dt.timedelta(days=2)
    hi = max(b, c or b) + dt.timedelta(days=2)
    span = max(12, (hi - lo).days)

    def x(d: dt.date) -> float:
        return 12 + 229 * (d - lo).days / span

    p.faint("M10 46h231")
    end = x(b + dt.timedelta(days=1))
    p.woven(f"M{x(a):.1f} 36v12h{end - x(a):.1f}V36", "interval")
    p.text(x(a), 30, str(a.day), size=10)
    p.text(end, 30, str(b.day), size=10)
    if c is not None:
        cx = (x(c) + x(c + dt.timedelta(days=1))) / 2
        p.line(cx, 18, cx, 62)
        p.knot(cx, 48)
        p.text(cx, 78, str(c.day), tone="text", size=12)
        legend = tr("plate.attendance_in_leave")
    else:
        legend = tr("plate.approved_leave")
    return p.done(legend, tr(f"plate.month.{(c or a).month}"))


def _payroll(r: Record, p: _Pen) -> Drawing:
    if r.kind == "overtime":
        a, b = dec(r.get("approved")), dec(r.get("paid"))
    else:
        a, b = dec(r.get("previous")), dec(r.get("current"))
    diff = dec(r.get("difference"))
    if diff is None and a is not None and b is not None:
        diff = b - a
    p.faint("M12 42h230")
    up = diff is not None and diff > 0
    flat = diff is None or diff == 0
    pct = dec(r.get("pct"))
    # the rise or fall grows with the size of the change, from 8 to 20 units (prototype: 20)
    size = 20.0 if pct is None else float(min(Decimal(20), max(Decimal(8), abs(pct))))
    y = 42 if flat else (42 - size if up else 42 + size)
    p.woven(f"M12 42h86c49 0 50 {y - 42:.1f} 96 {y - 42:.1f}h48")
    p.knot(237, y)
    if a is not None:
        p.text(52, 34 if not up else 56, money(a), size=11)
    if b is not None:
        p.text(214, y - 8 if up or flat else min(77.0, y + 15), money(b), tone="text", size=11)
    unit = tr("plate.hours") if r.kind == "overtime" else tr("unit.sar")
    return p.done(f"{signed(diff)} {unit}", str(r.get("column") or ""))


def _contracts(r: Record, p: _Pen) -> Drawing | None:
    try:
        days = int(str(r.get("days_remaining")))
    except ValueError:
        return None

    def x(d: float) -> float:
        return 14 + d * 2.53

    p.faint("M14 45h228")
    for d in (0, 30, 60, 90):
        p.line(x(d), 53, x(d), 57)
        p.text(x(d), 74, str(d), size=10)
    if days >= 0:
        end = x(min(days, 90))
        p.woven(f"M14 45H{max(end, 15):.1f}")
        p.knot(end, 45)
        legend = tr("plate.days_remaining", n=days)
    else:  # already ended: the knot sits at the start of the horizon, in the exception colour
        p.marks.append(Mark("knot", 14, 45, tone="key", radius=4))
        p.probes.append(Probe("point", "", rect=(7, 38, 14, 14)))
        legend = tr("plate.expired_ago", n=-days)
    ref = r.get("ref")
    return p.done(legend, tr("plate.ref_date", date=ref.isoformat()) if isinstance(ref, dt.date) else "")


def _documents(r: Record, p: _Pen) -> Drawing | None:
    try:
        days = int(str(r.get("days_remaining")))
    except ValueError:
        return None

    def x(d: int) -> float:
        # the reference date at 70; 120 days fill the future side, 60 days the past side
        return 70 + (172 * min(d, 120) / 120 if d >= 0 else 57 * max(d, -60) / 60)

    p.faint("M13 46h229")
    p.line(70, 16, 70, 65)
    end = x(days)
    p.woven(f"M70 46H{end + (0.6 if end == 70 else 0):.1f}")
    p.knot(end, 46)
    p.text(end, 34, str(r.get("expiry_date") or ""), tone="text", size=10)
    ref = r.get("ref")
    p.text(70, 78, ref.isoformat() if isinstance(ref, dt.date) else tr("plate.today"), size=10)
    status = localized(r.get("expiry_status")) or (
        tr("plate.expired_ago", n=-days) if days < 0 else tr("plate.days_remaining", n=days)
    )
    doc = localized(r.get("document_type"))
    return p.done(f"{status} · {doc}" if doc else status, tr("plate.reference_line"))


def _department(r: Record, p: _Pen) -> Drawing | None:
    try:
        n = int(str(r.get("records")))
    except ValueError:
        return None
    strands = max(1, min(n, 4))
    for j in range(strands):
        y = 13 + j * 18 if strands == 4 else 22 + j * 18
        p.woven(f"M18 {y}h58C105 {y} 110 39 148 39H236", "thread" if j == 0 else "")
    p.knot(236, 39)
    if n > strands:
        p.text(18, 78, f"+{n - strands}", size=10, anchor="start")
    return p.done(tr("plate.records", n=n), str(r.get("group") or ""))


_DRAW = {
    "inspect": _inspect,
    "validate": _validate,
    "clean": _clean,
    "compare": _compare,
    "monthly": _monthly,
    "merge": _merge,
    "attendance": _attendance,
    "leave": _leave,
    "payroll": _payroll,
    "contracts": _contracts,
    "documents": _documents,
    "department": _department,
}


# ------------------------------------------------------------------------------------------ detail
@dataclass
class Detail:
    """The record detail under the plate (pairedreads, dateproof, ruleproof, sourceproof)."""

    kind: str
    a_label: str = ""
    a_value: str = ""
    b_label: str = ""
    b_value: str = ""
    mono: bool = False


def detail(r: Record, result: Any = None) -> Detail | None:
    t = r.task
    if t == "payroll" and r.kind in ("change", "total"):
        unit = tr("unit.sar")
        return Detail(
            "pair",
            f"{tr('plate.previous')} · {unit}",
            money(dec(r.get("previous"))),
            f"{tr('plate.current')} · {unit}",
            money(dec(r.get("current"))),
        )
    if t == "payroll" and r.kind == "overtime":
        return Detail(
            "pair",
            tr("plate.approved_hours"),
            str(r.get("approved")),
            tr("plate.paid_hours"),
            str(r.get("paid")),
        )
    if t == "compare" and r.kind == "modified":
        return Detail("pair", file_of(result, "old") or tr("plate.old"), str(r.get("old_value", "—")),
                      file_of(result, "new") or tr("plate.new"), str(r.get("new_value", "—")))  # fmt: skip
    if t == "monthly" and r.kind in ("changed", "new", "missing"):
        return Detail("pair", file_of(result, "previous") or tr("plate.previous"), str(r.get("previous", "—")),
                      file_of(result, "current") or tr("plate.current"), str(r.get("current", "—")))  # fmt: skip
    if t == "clean" and r.kind == "format":
        return Detail("pair", tr("plate.original"), visible_spaces(r.get("before")), tr("plate.formatted"),
                      visible_spaces(r.get("after")), mono=True)  # fmt: skip
    if t == "contracts" and r.kind == "horizon":
        return Detail(
            "date", tr("plate.end_date"), str(r.get("contract_end") or r.get("value")), str(r.get("key"))
        )
    if t == "documents" and r.kind == "expiry":
        return Detail("date", tr("plate.expiry"), str(r.get("expiry_date") or r.get("value")),
                      localized(r.get("document_type")) or str(r.get("key")))  # fmt: skip
    if t == "validate":
        ev = rule_evidence(r)
        return Detail("rule", "", ev or "—", "", tr(f"code.{r.get('code')}"))
    if t == "merge" and r.kind == "row":
        return Detail("source", "", str(r.get("file")), "", tr("ev.row_n", n=r.get("row")), mono=True)
    return None


# ------------------------------------------------------------------------------------------ evidence
def evidence(r: Record, part: str, result: Any = None) -> probe.Evidence:
    """What the plate's thread (or end point) says when hovered or pinned: real values only."""
    t = r.task
    title = tr(f"desk.result.{t}")
    lead = str(r.get("key") or "")
    facts: list[tuple[str, str]] = []
    hint = ""
    src = tr("plate.source")
    if t == "inspect":
        lead = str(r.get("column"))
        total = int(r.get("total", 0) or 0)
        facts = [(tr("plate.type"), localized(r.get("type"))),
                 (tr("plate.missing_of", n=total), str(r.get("missing", "0"))),
                 (tr("plate.invalid"), str(r.get("invalid", "0"))),
                 (tr("plate.unique"), str(r.get("unique", ""))),
                 (src, file_of(result, "data"))]  # fmt: skip
    elif t == "validate":
        lead = tr(f"code.{r.get('code')}")
        facts = [(tr("ev.employee"), str(r.get("key") or "—")), (tr("plate.evidence"), rule_evidence(r) or "—"),
                 (tr("th.field"), str(r.get("column") or "—")),
                 (src, f"{file_of(result, 'data')} · {tr('ev.row_n', n=r.get('row'))}")]  # fmt: skip
        hint = tr("plate.hint.duplicate") if r.kind == "duplicate" else tr("plate.hint.rule")
    elif t == "clean":
        lead = str(r.get("column") or tr(f"code.{r.get('code')}"))
        facts = [(tr("plate.original"), visible_spaces(r.get("before"))),
                 (tr("plate.formatted"), visible_spaces(r.get("after")) if r.kind == "format" else tr("plate.needs_person")),
                 (tr("plate.rule_name"), localized(r.get("rule")) or tr(f"code.{r.get('code')}")),
                 (src, f"{file_of(result, 'data')} · {tr('ev.row_n', n=r.get('source_row') or r.get('row'))}")]  # fmt: skip
    elif t == "compare":
        old_f, new_f = file_of(result, "old"), file_of(result, "new")
        if r.kind == "modified":
            facts = [(old_f, str(r.get("old_value", "—"))), (new_f, str(r.get("new_value", "—"))),
                     (tr("plate.matched_field"), str(r.get("column")))]  # fmt: skip
        elif r.kind == "record":
            facts = [(tr("plate.changed_fields"), str(r.get("changed_columns"))), (old_f, tr("ev.row_n", n=r.get("old_row"))),
                     (new_f, tr("ev.row_n", n=r.get("new_row")))]  # fmt: skip
        else:
            facts = [(tr("plate.state"), tr(f"plate.{r.kind}")), (src, new_f if r.kind == "added" else old_f)]
        if part == "point":
            title = tr("plate.matched_key")
    elif t == "monthly":
        facts = [(file_of(result, "previous") or tr("plate.previous"), str(r.get("previous") or "—")),
                 (file_of(result, "current") or tr("plate.current"), str(r.get("current") or "—"))]  # fmt: skip
        if r.get("difference"):
            facts.append((tr("plate.difference"), str(r.get("difference"))))
        if r.get("column"):
            facts.append((tr("th.field"), str(r.get("column"))))
        if r.kind == "missing":
            hint = tr("plate.hint.missing")
        if part == "previous":
            title = tr("plate.previous_entry")
        elif part == "point":
            title = tr("plate.current_entry")
    elif t == "merge":
        facts = [(tr("ev.employee"), str(r.get("key") or "—")), (tr("plate.source_row"), str(r.get("row") or "—")),
                 (tr("plate.rows_from_source"), f"{r.get('count', '')} / {r.get('total', '')}")]  # fmt: skip
        if r.kind == "duplicate":
            facts = [
                (tr("ev.employee"), str(r.get("key") or "—")),
                (tr("plate.in_files"), str(r.get("count", ""))),
            ]
            hint = tr("plate.hint.duplicate")
        lead = str(r.get("file") or r.get("key") or "")
        if part == "point":
            title = tr("plate.combined_row")
    elif t == "attendance":
        code = str(r.get("code") or "")
        lead = tr(f"code.{code}") if code else tr("plate.paired")
        check_in = minutes(r.get("first_in"))
        if check_in is None and code in ("LATE_ARRIVAL", "DUPLICATE_PUNCH", "MISSING_CHECK_OUT"):
            check_in = minutes(r.get("time"))
        check_out = minutes(r.get("last_out"))
        facts = [(tr("ev.employee"), str(r.get("key") or "—")), (tr("plate.date"), str(r.get("date") or "—")),
                 (tr("plate.check_in"), hhmm(check_in)),
                 (tr("plate.check_out"), hhmm(check_out) if check_out is not None else tr("plate.unrecorded"))]  # fmt: skip
        if r.get("shift"):
            facts.append((tr("plate.shift"), str(r.get("shift"))))
        if r.get("worked"):
            facts.append((tr("plate.worked"), str(r.get("worked"))))
        if r.get("minutes"):
            facts.append((tr("plate.minutes_label"), str(r.get("minutes"))))
        facts.append((src, file_of(result, "attendance")))
        if code in ("MISSING_CHECK_OUT", "MISSING_CHECK_IN", "NO_PUNCHES"):
            hint = tr("plate.hint.punches")
        if part == "end":
            title = tr("plate.check_out")
    elif t == "leave":
        lead = str(r.get("date") or r.get("key") or "")
        facts = [(tr("ev.employee"), str(r.get("key") or "—")),
                 (file_of(result, "leave") or tr("plate.leave"), f"{r.get('leave_start')} – {r.get('leave_end')}"),
                 (tr("plate.leave_type"), str(r.get("leave_type") or "—"))]  # fmt: skip
        if r.get("date"):
            facts.append((file_of(result, "attendance") or tr("plate.attendance"), str(r.get("date"))))
            hint = tr("plate.hint.leave")
        if part == "point":
            title = tr("plate.attendance_in_leave")
    elif t == "payroll":
        if r.kind == "overtime":
            lead = f"{signed(dec(r.get('difference')))} {tr('plate.hours')}"
            facts = [(tr("ev.employee"), str(r.get("key") or "—")), (tr("plate.approved_hours"), str(r.get("approved"))),
                     (tr("plate.paid_hours"), str(r.get("paid"))), (src, file_of(result, "overtime"))]  # fmt: skip
        else:
            a, b = dec(r.get("previous")), dec(r.get("current"))
            diff = dec(r.get("difference"))
            if diff is None and a is not None and b is not None:
                diff = b - a
            unit = tr("unit.sar")
            lead = f"{signed(diff)} {unit}"
            facts = [(tr("ev.employee"), str(r.get("key") or "—")) if r.get("key") else (tr("th.field"), str(r.get("column"))),
                     (file_of(result, "previous") or tr("plate.previous"), f"{money(a)} {unit}"),
                     (file_of(result, "current") or tr("plate.current"), f"{money(b)} {unit}")]  # fmt: skip
            pct = r.get("pct")
            if pct not in (None, "", "n/a"):
                p = dec(pct)
                facts.append(
                    (
                        tr("plate.change_of", column=r.get("column")),
                        f"{signed(p)}%" if p is not None else str(pct),
                    )
                )
            if r.get("threshold"):
                facts.append((tr("plate.threshold"), f"{r.get('threshold')}%"))
            if part == "point":
                title = tr("plate.current_value")
                lead = f"{money(b)} {unit}"
    elif t == "contracts":
        lead = str(r.get("contract_end") or r.get("value") or "")
        ref = r.get("ref")
        days = r.get("days_remaining")
        facts = [(tr("ev.employee"), str(r.get("key") or "—")), (tr("plate.days_remaining_label"), str(days)),
                 (tr("plate.status"), localized(r.get("expiry_status")) or tr(f"code.{r.get('code')}"))]  # fmt: skip
        if isinstance(ref, dt.date):
            facts.append((tr("plate.reference_date"), ref.isoformat()))
        facts.append((src, file_of(result, "data")))
        if part == "point":
            title = tr("plate.end_date")
    elif t == "documents":
        lead = localized(r.get("document_type")) or str(r.get("key"))
        ref = r.get("ref")
        facts = [(tr("plate.expiry"), str(r.get("expiry_date") or r.get("value") or "")),
                 (tr("plate.status"), localized(r.get("expiry_status")) or tr(f"code.{r.get('code')}")),
                 (tr("ev.employee"), str(r.get("key") or "—"))]  # fmt: skip
        if isinstance(ref, dt.date):
            facts.append((tr("plate.reference_date"), ref.isoformat()))
        facts.append((src, file_of(result, "data")))
        if part == "point":
            title = tr("plate.expiry")
    elif t == "department":
        lead = str(r.get("group"))
        total = int(r.get("total", 0) or 0)
        n = int(str(r.get("records") or 0))
        share = f"{Decimal(n * 100) / Decimal(total):.1f}%" if total else "—"
        facts = [(tr("plate.records_label"), str(n)), (tr("plate.share"), share),
                 (tr("plate.blank_fields"), str(r.get("blank_fields", 0))), (src, file_of(result, "data"))]  # fmt: skip
    f = r.finding
    if f is not None and t not in ("validate",):
        try:
            message = finding_message(f.code, dict(f.params or {}))
        except (KeyError, IndexError, ValueError):
            message = ""
        if message and not facts:
            lead = message
    return probe.Evidence(title=title, lead=lead or "—", facts=[(a, b) for a, b in facts if b not in (None, "")],
                          suggestion=hint)  # fmt: skip


# ------------------------------------------------------------------------------------------ widgets
class ToolPlate(QFrame):
    """.plate in the proof desk: the drawing beside its caption, then the record detail."""

    def __init__(self, task_id: str) -> None:
        super().__init__()
        self.task_id = task_id
        self.result: Any = None
        self.record: Record | None = None
        self.finding: Any = None
        self.setObjectName("PlateBox")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.figure = QFrame()
        self.figure.setObjectName("Plate")
        lay = QHBoxLayout(self.figure)
        lay.setContentsMargins(24, 12, 24, 12)
        lay.setSpacing(24)
        self.weave = Weave(VIEW, height=95, mirror=False, background="surface")
        self.weave.setMinimumWidth(260)
        self.weave.setLayoutDirection(Qt.LayoutDirection.LeftToRight)  # time and amounts read left to right
        self.weave.setAccessibleName(tr("plate.accessible"))
        lay.addWidget(self.weave, 58)
        cap = QVBoxLayout()
        cap.setSpacing(2)
        self.title = QLabel("")
        self.title.setFont(theme.ui_font(15, QFont.Weight.DemiBold))
        self.title.setWordWrap(True)
        self.lead = QLabel("")
        self.lead.setProperty("role", "caption")
        self.lead.setWordWrap(True)
        cap.addStretch(1)
        cap.addWidget(self.title)
        cap.addWidget(self.lead)
        cap.addStretch(1)
        lay.addLayout(cap, 42)
        outer.addWidget(self.figure)
        self.detail_box = QWidget()
        self.detail_box.setProperty("protect", True)
        self.detail_lay = QHBoxLayout(self.detail_box)
        self.detail_lay.setContentsMargins(0, 15, 0, 15)
        self.detail_lay.setSpacing(18)
        outer.addWidget(self.detail_box)
        self.figure.setProperty("protect", True)
        probe.wire_weave(self.weave, self._evidence)
        self.restyle()
        self.hide()

    def restyle(self) -> None:
        t = theme.TOKENS[theme.current()]
        accent = t[marks.family_of(self.task_id)[1]]
        self.figure.setStyleSheet(
            f"QFrame#Plate {{ background: {t['surface']}; border: none; border-top: 2px solid {accent};"
            f" border-bottom: 1px solid {t['line']}; }}"
        )

    # compatibility: a finding selected in the Issues view
    def show_finding(self, f: Any, result: Any = None) -> None:
        self.finding = f
        if result is not None:
            self.result = result
        if f is None:
            self.show_record(None)
            return
        self.show_record(from_finding(self.task_id, f, self.result))

    def show_row(self, key: str, row: dict[str, Any], result: Any = None) -> None:
        if result is not None:
            self.result = result
        rec = from_row(self.task_id, key, row, self.result) if self.result is not None else None
        if rec is not None:
            self.show_record(rec)

    def show_record(self, rec: Record | None) -> None:
        self.record = rec
        if rec is None:
            self.hide()
            return
        self.finding = rec.finding
        drawing = draw(rec)
        if drawing is not None:
            self.weave.set_content(drawing.fibers, drawing.marks, drawing.probes)
            self.weave.reveal(keys_only=True, ms=640)
            self.weave.show()
            self.title.setText(drawing.legend)
            self.lead.setText(drawing.axis)
            self.lead.setVisible(bool(drawing.axis))
        else:
            self.weave.set_content([], [], [])
            self.weave.hide()
            f = rec.finding
            self.title.setText(tr(f"code.{f.code}") if f is not None else "")
            try:
                words = finding_message(f.code, dict(f.params or {})) if f is not None else ""
            except (KeyError, IndexError, ValueError):
                words = ""
            self.lead.setText(words)
            self.lead.setVisible(bool(words))
        self._fill_detail(detail(rec, self.result))
        self.show()

    def _fill_detail(self, d: Detail | None) -> None:
        from hrflow.ui.ops_common import clear_layout

        clear_layout(self.detail_lay)  # nested columns too: the last record's words must not linger
        self.detail_box.setVisible(d is not None)
        if d is None:
            return
        t = theme.TOKENS[theme.current()]
        accent = t[marks.family_of(self.task_id)[1]]

        def value(text: str) -> QLabel:
            lab = QLabel(text)
            f = theme.mono_font(19) if d.mono else theme.display_font(21)
            f.setWeight(QFont.Weight.DemiBold)
            lab.setFont(f)
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lab.setWordWrap(True)
            # amounts and dates are left-to-right text: aligned to the column's start, under their label
            side = Qt.AlignmentFlag.AlignRight if self.isRightToLeft() else Qt.AlignmentFlag.AlignLeft
            lab.setAlignment(Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter)
            return lab

        def small(text: str) -> QLabel:
            lab = QLabel(text)
            lab.setProperty("role", "caption")
            lab.setWordWrap(True)
            return lab

        self.detail_box.setStyleSheet("")
        if d.kind == "pair":
            for i, (lab, val) in enumerate(((d.a_label, d.a_value), (d.b_label, d.b_value))):
                if i:
                    dots = QLabel("⋮")
                    dots.setStyleSheet(f"color: {t['muted']};")
                    self.detail_lay.addWidget(dots)
                col = QVBoxLayout()
                col.setSpacing(2)
                col.addWidget(small(lab))
                v = value(val)
                v.setProperty("plate_value", "ab"[i])
                col.addWidget(v)
                self.detail_lay.addLayout(col, 1)
        elif d.kind == "date":
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(small(d.a_label))
            col.addWidget(value(d.a_value))
            self.detail_lay.addLayout(col)
            strong = QLabel(d.b_label)
            strong.setFont(theme.ui_font(15, QFont.Weight.DemiBold))
            self.detail_lay.addWidget(strong, 1, Qt.AlignmentFlag.AlignBottom)
        elif d.kind == "rule":
            self.detail_lay.addWidget(value(d.a_value))
            strong = QLabel(d.b_value)
            strong.setFont(theme.ui_font(15, QFont.Weight.DemiBold))
            self.detail_lay.addWidget(strong, 1)
        elif d.kind == "source":
            lead = "right" if self.layoutDirection() == Qt.LayoutDirection.RightToLeft else "left"
            self.detail_box.setStyleSheet(
                f"QWidget {{ border-{lead}: 3px solid {accent}; }} QLabel {{ border: none; }}"
            )
            self.detail_lay.setContentsMargins(12, 12, 12, 12)
            self.detail_lay.addWidget(value(d.a_value))
            self.detail_lay.addWidget(small(d.b_value), 1)
            return
        self.detail_lay.setContentsMargins(0, 15, 0, 15)

    def _evidence(self, pr: Any) -> probe.Evidence | None:
        if self.record is None:
            return None
        return evidence(self.record, getattr(pr, "key", "thread"), self.result)
