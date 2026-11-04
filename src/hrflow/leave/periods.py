"""Parsing of leave records shared by leave reconciliation and attendance auditing."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from hrflow.core.models import ROW_COL, Dataset, Finding, Severity
from hrflow.validation import values as V

DEFAULT_APPROVED = ("approved", "approve", "accepted", "معتمد", "معتمدة", "موافق", "مقبول", "تمت الموافقة")
DEFAULT_REJECTED = ("rejected", "declined", "cancelled", "canceled", "مرفوض", "مرفوضة", "ملغي", "ملغاة")
DEFAULT_PENDING = ("pending", "submitted", "in review", "قيد المراجعة", "معلق", "بانتظار الموافقة")


@dataclass(frozen=True)
class LeaveRecord:
    employee: str
    start: dt.date
    end: dt.date
    leave_type: str | None
    status: str | None
    approved: bool | None  # None = status unknown (never assumed approved)
    row: int
    source: str

    def covers(self, day: dt.date) -> bool:
        return self.start <= day <= self.end

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


@dataclass
class LeaveColumns:
    employee: str
    start: str
    end: str
    leave_type: str | None = None
    status: str | None = None


def classify_status(value: str | None, approved: set[str], rejected: set[str], pending: set[str]) -> str:
    v = (value or "").strip().casefold()
    if not v:
        return "missing"
    if v in approved:
        return "approved"
    if v in rejected:
        return "rejected"
    if v in pending:
        return "pending"
    return "unknown"


def parse_leave(
    ds: Dataset,
    cols: LeaveColumns,
    approved_values: list[str] | None = None,
    rejected_values: list[str] | None = None,
    pending_values: list[str] | None = None,
    all_approved: bool = False,
    date_format: str = "auto",
) -> tuple[list[LeaveRecord], list[Finding]]:
    """Return valid leave records and findings for unusable rows.

    A record counts as approved only when its status says so, or when the user
    explicitly declared that the whole file contains approved leave only.
    """
    findings: list[Finding] = []
    label = ds.label
    approved = {v.casefold() for v in (approved_values or DEFAULT_APPROVED)}
    rejected = {v.casefold() for v in (rejected_values or DEFAULT_REJECTED)}
    pending = {v.casefold() for v in (pending_values or DEFAULT_PENDING)}
    df = ds.df
    s = V.parse_dates(df[cols.start], date_format)
    e = V.parse_dates(df[cols.end], date_format)
    tmp = df.with_columns(
        s.dates.alias("__s"), e.dates.alias("__e"), s.status.alias("__ss"), e.status.alias("__es")
    )
    records: list[LeaveRecord] = []
    for rec in tmp.iter_rows(named=True):
        row = rec[ROW_COL]
        emp = (rec[cols.employee] or "").strip()
        if not emp:
            findings.append(
                Finding("LEAVE_MISSING_EMPLOYEE_ID", Severity.ERROR, {}, label, row, cols.employee)
            )
            continue
        bad = False
        for c, st in ((cols.start, rec["__ss"]), (cols.end, rec["__es"])):
            if st == V.EMPTY:
                findings.append(
                    Finding("LEAVE_MISSING_DATE", Severity.ERROR, {"column": c}, label, row, c, emp)
                )
                bad = True
            elif st == V.AMBIGUOUS:
                findings.append(
                    Finding("AMBIGUOUS_DATE", Severity.REVIEW, {"column": c}, label, row, c, emp, rec[c])
                )
                bad = True
            elif st != V.OK:
                findings.append(
                    Finding("INVALID_DATE", Severity.ERROR, {"column": c}, label, row, c, emp, rec[c])
                )
                bad = True
        if bad:
            continue
        start, end = rec["__s"], rec["__e"]
        if end < start:
            findings.append(
                Finding(
                    "LEAVE_END_BEFORE_START",
                    Severity.ERROR,
                    {"start": start.isoformat(), "end": end.isoformat()},
                    label,
                    row,
                    cols.end,
                    emp,
                )
            )
            continue
        status_raw = rec[cols.status] if cols.status else None
        if cols.status:
            cls = classify_status(status_raw, approved, rejected, pending)
            is_approved: bool | None = {"approved": True, "rejected": False, "pending": False}.get(cls)
            if cls in ("unknown", "missing"):
                findings.append(
                    Finding(
                        "LEAVE_STATUS_UNKNOWN",
                        Severity.REVIEW,
                        {"status": status_raw or ""},
                        label,
                        row,
                        cols.status,
                        emp,
                        status_raw,
                    )
                )
        else:
            is_approved = True if all_approved else None
        records.append(
            LeaveRecord(
                emp,
                start,
                end,
                rec[cols.leave_type] if cols.leave_type else None,
                status_raw,
                is_approved,
                row,
                label,
            )
        )
    return records, findings


def leave_index(records: list[LeaveRecord], approved_only: bool = True) -> dict[str, list[LeaveRecord]]:
    idx: dict[str, list[LeaveRecord]] = {}
    for r in records:
        if approved_only and r.approved is not True:
            continue
        idx.setdefault(r.employee, []).append(r)
    return idx


def find_leave(idx: dict[str, list[LeaveRecord]], employee: str, day: dt.date) -> LeaveRecord | None:
    for r in idx.get(employee, ()):
        if r.covers(day):
            return r
    return None


def parse_date_list(text: str | None) -> set[dt.date]:
    """Holidays: ISO dates or ranges ``2024-04-09..2024-04-13``, separated by commas or lines."""
    from hrflow.core.errors import ConfigError

    days: set[dt.date] = set()
    for chunk in (text or "").replace(";", ",").replace("\n", ",").split(","):
        item = chunk.strip()
        if not item:
            continue
        try:
            if ".." in item:
                a, b = (dt.date.fromisoformat(x.strip()) for x in item.split("..", 1))
                if b < a:
                    raise ValueError
                d = a
                while d <= b:
                    days.add(d)
                    d += dt.timedelta(days=1)
            else:
                days.add(dt.date.fromisoformat(item))
        except ValueError as exc:
            raise ConfigError("err.holiday_syntax", item=item) from exc
    return days
