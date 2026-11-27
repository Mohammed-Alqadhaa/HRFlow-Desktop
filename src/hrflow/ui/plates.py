"""Tool plates: the small woven diagram on each tool desk (the prototype's ``strandPlate``).

A plate draws the finding the reviewer has selected in the tool's own results, in the tool family's
thread colour: a change between two values rises or falls by the engine's own difference; a date
runs along a horizon to its day; a value meets the rule that flagged it; a record arrives from its
source row. Nothing is drawn that the selected finding does not hold, and with no finding selected
the desk shows the tool's emblem at rest instead.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from hrflow.i18n import finding_message, is_rtl, tr
from hrflow.ui import marks, probe, theme
from hrflow.ui.weave import Fiber, Mark, Probe, Weave

VIEW = (256.0, 82.0)
TEMPO = {
    "inspect": 4.1,
    "validate": 5.3,
    "clean": 3.8,
    "compare": 4.8,
    "monthly": 5.8,
    "merge": 4.6,
    "attendance": 6.1,
    "leave": 5.4,
    "payroll": 5.6,
    "contracts": 5.2,
    "documents": 4.9,
    "department": 4.4,
}
_PAIRS = (("previous", "current"), ("old", "new"), ("before", "after"), ("expected", "found"))
_DATES = ("expiry", "end", "end_date", "date", "contract_end", "expires")


def _dec(v: Any) -> Decimal | None:
    try:
        d = Decimal(str(v).replace(",", ""))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _date(v: Any) -> dt.date | None:
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def describe(task_id: str, f: Any) -> tuple[list[Fiber], list[Mark], list[Probe], str]:
    """Fibers, marks, probes and the plate's kind for finding ``f`` of tool ``task_id``."""
    tone = marks.family_of(task_id)[1]
    p = f.params or {}
    fibers: list[Fiber] = []
    mk: list[Mark] = []
    pr: list[Probe] = []
    for a_key, b_key in _PAIRS:
        a, b = p.get(a_key), p.get(b_key)
        if a is None or b is None:
            continue
        da, db = _dec(a), _dec(b)
        if da is not None and db is not None and da != db:
            # a change: the thread leaves the previous level and settles at the new one
            up = db > da
            y0, y1 = (58, 22) if up else (22, 58)
            fibers.append(Fiber("M14 45h220", "muted", 1.2, 0.55, living=False))
            d = f"M14 {y0}h84c30 0 40 {y1 - y0} 70 {y1 - y0}h66"
            fibers.append(Fiber(d, tone, 2.35, 1.0, tracer=True, key_thread=True))
            mk.append(Mark("text", 40, y0 - 8, str(a), tone="muted", size=12))
            mk.append(Mark("text", 214, y1 - 8, str(b), tone="text", size=12))
            diff = p.get("difference")
            dd = _dec(diff) if diff is not None else db - da
            if dd is not None:
                sign = "+" if dd > 0 else "−" if dd < 0 else ""
                mk.append(Mark("text", 128, 78, f"{sign}{abs(dd):,}", tone="key", size=12, weight=600))
            pr.append(Probe("change", tr("plate.change"), d=d, width=14))
            return fibers, mk, pr, "change"
        # text before / after: two threads cross
        fibers.append(Fiber("M14 24h70c23 0 20 18 42 18h20", "muted", 1.2, 0.7))
        fibers.append(Fiber("M14 60h70c23 0 20-18 42-18h20M146 42h96", tone, 2.35, 1.0, tracer=True))
        mk.append(Mark("text", 50, 18, str(a)[:22], tone="muted", size=11))
        mk.append(Mark("text", 50, 76, str(b)[:22], tone="text", size=11))
        pr.append(Probe("change", tr("plate.change"), d="M14 60h70c23 0 20-18 42-18h20M146 42h96", width=14))
        return fibers, mk, pr, "pair"
    for key in _DATES:
        d0 = _date(p.get(key))
        if d0 is None:
            continue
        today = dt.date.today()
        days = (d0 - today).days
        span = max(30, abs(days) + 10)
        x = 14 + 214 * min(1.0, max(0.0, (days + span) / (2 * span)))
        fibers.append(Fiber("M14 45h228", "muted", 1.2, 0.72, living=False))
        mk.append(Mark("rule", 128, 18, x2=128, y2=66, tone="muted", opacity=0.72))
        mk.append(Mark("text", 128, 14, tr("plate.today"), tone="muted", size=11))
        d = f"M128 45H{x:.1f}"
        fibers.append(Fiber(d, tone, 2.35, 1.0, living=False))
        mk.append(Mark("dot", x, 45, tone=tone, radius=4))
        mk.append(Mark("text", x, 72, d0.isoformat(), tone="text", size=11))
        word = tr("plate.days_left", n=days) if days >= 0 else tr("plate.days_ago", n=-days)
        mk.append(Mark("text", (128 + x) / 2, 36, word, tone="key" if days < 0 else "muted", size=11))
        pr.append(Probe("date", tr("plate.date"), d=d if abs(x - 128) > 2 else "M120 45h16", width=14))
        return fibers, mk, pr, "date"
    # a value meets the rule that flagged it (validate, clean, inspect, duplicates, missing values)
    value = f.value if f.value not in (None, "") else (p.get("value") or "")
    fibers.append(Fiber("M10 30h90l18 9 18-9h105", "muted", 1.2, 0.72, living=False))
    d = "M10 54h80q18 0 27-13t24-13h102"
    fibers.append(Fiber(d, tone, 2.35, 1.0, tracer=True, key_thread=True))
    mk.append(Mark("dot", 117, 41, tone=tone, radius=4))
    if value:
        mk.append(Mark("text", 50, 72, str(value)[:24], tone="text", size=11))
    if f.column:
        mk.append(Mark("text", 190, 20, str(f.column)[:24], tone="muted", size=11))
    pr.append(Probe("rule", tr("plate.rule"), d=d, width=14))
    return fibers, mk, pr, "rule"


class ToolPlate(QFrame):
    """.plate: the drawing beside its caption (the finding's title and the record it is about)."""

    def __init__(self, task_id: str) -> None:
        super().__init__()
        self.task_id = task_id
        self.setObjectName("Plate")
        t = theme.TOKENS[theme.current()]
        self.setStyleSheet(
            f"QFrame#Plate {{ background: {t['surface']}; border: none; border-top: 1px solid {t['line']};"
            f" border-bottom: 1px solid {t['line']}; }}"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 12, 24, 12)
        lay.setSpacing(24)
        self.weave = Weave(VIEW, height=95, mirror=False)
        self.weave.setMinimumWidth(260)
        self.weave.setLayoutDirection(Qt.LayoutDirection.LeftToRight)  # time and numbers read left to right
        lay.addWidget(self.weave, 58)
        cap = QVBoxLayout()
        cap.setSpacing(2)
        self.title = QLabel("")
        self.title.setFont(theme.ui_font(16, QFont.Weight.DemiBold))
        self.title.setWordWrap(True)
        self.lead = QLabel("")
        self.lead.setProperty("role", "caption")
        self.lead.setWordWrap(True)
        cap.addStretch(1)
        cap.addWidget(self.title)
        cap.addWidget(self.lead)
        cap.addStretch(1)
        lay.addLayout(cap, 42)
        self.finding: Any = None
        probe.wire_weave(self.weave, self._evidence)
        self.hide()

    def show_finding(self, f: Any) -> None:
        self.finding = f
        if f is None:
            self.hide()
            return
        fibers, mk, pr, _kind = describe(self.task_id, f)
        self.weave.set_content(fibers, mk, pr)
        self.weave.reveal()
        self.title.setText(tr(f"code.{f.code}"))
        bits = [
            x
            for x in (
                f.key and tr("case.employee", ref=f.key),
                f.row and tr("ops.res.row", row=f.row),
                f.source,
            )
            if x
        ]
        self.lead.setText(" · ".join(str(b) for b in bits))
        self.show()

    def _evidence(self, _pr) -> probe.Evidence | None:
        f = self.finding
        if f is None:
            return None
        facts: list[tuple[str, str]] = []
        if f.key:
            facts.append((tr("ev.employee"), str(f.key)))
        if f.column:
            facts.append((tr("th.field"), str(f.column)))
        if f.value not in (None, ""):
            facts.append((tr("plate.value"), str(f.value)))
        for a_key, b_key in _PAIRS:
            if a_key in (f.params or {}) and b_key in f.params:
                facts.append((tr(f"plate.{a_key}"), str(f.params[a_key])))
                facts.append((tr(f"plate.{b_key}"), str(f.params[b_key])))
                break
        if "pct" in (f.params or {}) and f.params["pct"] not in (None, "n/a"):
            facts.append((tr("ev.change_pct"), f"{f.params['pct']} %"))
        if f.source:
            facts.append(
                (tr("plate.source"), str(f.source) + (f" · {tr('ev.row_n', n=f.row)}" if f.row else ""))
            )
        try:
            lead = finding_message(f.code, dict(f.params or {}))
        except (KeyError, IndexError, ValueError):
            lead = tr(f"code.{f.code}")
        return probe.Evidence(title=tr(f"code.{f.code}"), lead=lead, facts=facts)


def rtl_note() -> bool:
    return is_rtl()
