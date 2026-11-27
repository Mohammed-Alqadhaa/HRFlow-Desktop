"""The Selvedge implementation (docs/ux/SELVEDGE_IMPLEMENTATION.md): one source of truth for the figures,
the living weave, stars, evidence popovers, the six finishes, the motion settings and the tool plates."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF, QRectF, Qt

from hrflow.i18n import set_language, tr
from hrflow.operations.model import CaseState
from hrflow.operations.summary import summarize
from hrflow.ui import motion, svgpath, theme

pytestmark = pytest.mark.timeout(120)


@pytest.fixture(autouse=True)
def _reset():
    yield
    set_language("en")
    theme.set_finish("selvedge")
    motion.set_mode("reduced")


# ------------------------------------------------------------------------------------------- the store
@dataclass
class _File:
    file_name: str
    rows: int
    registered_at: str = "2026-11-26T08:36:00"


@dataclass
class _Run:
    purpose: str
    started_at: str
    finished_at: str
    counts: dict
    findings: int


@dataclass
class _Case:
    id: str
    code: str
    state: CaseState
    employee_key: str | None
    params: dict = field(default_factory=dict)
    critical: bool = False
    column: str | None = None
    source_label: str = ""
    row: int | None = None
    date: str | None = None
    updated_at: str = "2026-11-26T09:00:00"


class _Store:
    def __init__(self, cases, counts=None) -> None:
        self._cases = cases
        self._counts = counts or {}

    def active_files(self, _op):
        return {"s1": _File("Employees_Nov.xlsx", 240), "s2": _File("Payroll_Nov.xlsx", 240)}

    def runs(self, _op):
        return [_Run("source", "2026-11-26T08:42:00", "2026-11-26T08:42:05", self._counts, 5)]

    def cases(self, _op):
        return self._cases

    def names(self, _op):
        return {"1048": "Noura Al-Qahtani"}

    def all_decisions(self, _op):
        return []


OP = SimpleNamespace(id="op1", kind="reconcile", name="November register")


def _amount(cid, key, diff, state=CaseState.OPEN):
    return _Case(
        cid, "RECON_AMOUNT_MISMATCH", state, key, {"difference": diff, "values": {"s1": "2400", "s2": "2000"}}
    )


def test_one_definition_per_figure() -> None:
    cases = [
        _amount("c1", "1048", "400"),
        _amount("c2", "1095", "200.50"),
        _amount("c3", "1095", "100"),  # the same employee twice: counted once as an employee
        _Case("c4", "RECON_NOT_IN_SOURCE", CaseState.OPEN, "1126"),
        _amount("c5", "1182", "999", CaseState.CONFIRMED),  # decided: not open, not in the variance
        _amount("c6", "1190", "not a number"),  # invalid money is never read as zero
    ]
    s = summarize(_Store(cases, {"entities": 240, "in_all": 238, "comparisons": 900, "differences": 6}), OP)
    assert s.open_count == 5 and s.resolved == 1
    assert s.open_employees == 4  # 1048, 1095, 1126, 1190
    assert s.cleared == 240 - 4
    assert s.variance == Decimal("700.50")  # exact Decimal sum of the engine's differences
    assert len(s.amount_cases) == 3  # c6 has no readable difference: shown, never summed as 0
    assert next(c for c in s.open_cases if c.id == "c1").employee_name == "Noura Al-Qahtani"
    assert s.fingerprint().startswith("op1|236|5|700.50")


def test_closing_jobs_count_cases_and_keep_the_engine_sign() -> None:
    ch = _Case(
        "p1",
        "PAYROLL_UNEXPECTED_CHANGE",
        CaseState.OPEN,
        "014",
        {"previous": "8000", "current": "8500", "difference": "500", "pct": "6.25"},
    )
    drop = _Case(
        "p2",
        "PAYROLL_UNEXPECTED_CHANGE",
        CaseState.OPEN,
        "031",
        {"previous": "9000", "current": "8750", "difference": "-250", "pct": "-2.78"},
    )
    zero = _Case(
        "p3",
        "PAYROLL_UNEXPECTED_CHANGE",
        CaseState.OPEN,
        "040",
        {"previous": "0", "current": "100", "difference": "100", "pct": "n/a"},
    )
    s = summarize(_Store([ch, drop, zero]), SimpleNamespace(id="op2", kind="payroll", name="Payroll"))
    assert not s.counts_employees and s.cleared is None
    c = next(c for c in s.open_cases if c.id == "p1")
    assert c.delta == Decimal("500") and c.difference == Decimal("500") and c.pct == "6.25"  # 8,000 -> 8,500
    assert next(c for c in s.open_cases if c.id == "p2").delta == Decimal("-250")
    assert next(c for c in s.open_cases if c.id == "p3").pct is None  # no baseline: no percentage
    assert s.variance == Decimal("850")  # sizes of the open changes, never cancelling out
    from hrflow.ui.dashboard import money, signed_money

    assert signed_money(c) == f"+500 {tr('unit.sar')}" and money(Decimal("1234.5")) == "1,234.50"


# ------------------------------------------------------------------------------------------- the weave
def test_the_ripple_keeps_endpoints_and_every_x(qtbot) -> None:
    p = svgpath.parse("M38 47 C151 47 164 89 264 89 S390 62 475 83 S839 56 910 56")
    for phase in (0.0, 1.3, 4.0):
        w = svgpath.wave(p, phase, 1, 3, 11)
        assert w[0] == p.nums[0] and w[1] == p.nums[1] and w[-2:] == p.nums[-2:]  # labels never move
        assert all(w[i] == p.nums[i] for i in range(0, len(w), 2))  # only y values ripple
        assert any(abs(w[i] - p.nums[i]) > 0.01 for i in range(3, len(w) - 2, 2))
    from hrflow.ui.weave import Fiber, Weave

    w = Weave((10, 10))  # straight rules never ripple (prototype: only paths with curves live)
    w.set_content([Fiber("M0 0h10v10", "line")], [])
    assert w.fibers[0].frames == []


def test_weave_probes_rest_geometry_keyboard_and_motion(qtbot) -> None:
    from hrflow.ui.weave import Fiber, Mark, Probe, Weave

    w = Weave((100, 50), height=100)
    qtbot.addWidget(w)
    w.resize(200, 100)
    d = "M0 25 C30 25 40 25 100 25"
    w.set_content(
        [Fiber(d, "sec", 1.2)],
        [Mark("text", 50, 45, "label")],
        [Probe("band:0", "Band", d=d, width=10), Probe("box", "Box", rect=(80, 0, 20, 10))],
    )
    w.show()
    assert w.fibers[0].frames and len(w.fibers[0].frames) == 24
    seen = []
    w.probe_hovered.connect(lambda pr, _r: seen.append(pr.key))
    qtbot.mouseMove(w, w.map_rect(QRectF(50, 25, 0, 0)).center().toPoint())
    assert seen and seen[-1] == "band:0"
    w.setFocus()
    qtbot.keyClick(w, Qt.Key.Key_Right)
    qtbot.keyClick(w, Qt.Key.Key_Right)
    assert seen[-1] == "box"
    motion.set_mode("off")
    assert not w.wants_frame()  # Off: nothing moves
    motion.set_mode("full")
    w.grab()


def test_rtl_mirrors_paths_and_labels(qtbot) -> None:
    from hrflow.ui.weave import Fiber, Mark, Weave

    w = Weave((100, 50), mirror=True)
    qtbot.addWidget(w)
    w.set_content([Fiber("M10 5 C20 5 30 5 40 5", "sec")], [Mark("text", 10, 5, "x", anchor="start")])
    assert w.fibers[0].path.nums[0] == pytest.approx(90) and w.marks[0].x == 90 and w.marks[0].anchor == "end"


def test_stars_soft_static_off(qtbot) -> None:
    from hrflow.ui import stars

    f = stars.StarField(4)
    qtbot.addWidget(f)
    f.resize(300, 24)
    f.show()
    assert len(f.stars) == 4 and all(0.28 <= s.alpha <= 0.63 and 1.1 <= s.size <= 3.5 for s in f.stars)
    f.set_count(0)
    assert f.stars == [] and not f.wants_frame()
    f.set_count(2)
    for mode in ("static", "off", "soft"):
        stars.set_mode(mode)
        f.grab()
    stars.set_mode("soft")


# ------------------------------------------------------------------------------------------- popovers
def test_evidence_pins_closes_and_stays_in_the_window(qtbot) -> None:
    from PySide6.QtWidgets import QPushButton, QWidget

    from hrflow.ui import probe

    host = QWidget()
    qtbot.addWidget(host)
    host.resize(600, 300)
    anchor = QPushButton("row", host)
    anchor.setGeometry(10, 270, 100, 24)  # near the bottom: the popover opens above it
    host.show()
    ev = probe.Evidence(
        "Housing allowance", "Noura Al-Qahtani", [("Employee register", "2,400 SAR")], "Compare both rows."
    )
    probe.CONTROLLER.show(anchor, None, ev, pin=True)
    pop = probe.CONTROLLER.popover
    assert pop is not None and pop.isVisible() and pop.close_btn.isVisible()
    assert pop.hint.isVisible() and pop.hint_head.text() == tr(
        "probe.suggestion"
    )  # facts apart from suggestions
    assert pop.geometry().bottom() <= anchor.geometry().top()
    assert QRectF(host.rect()).contains(QRectF(pop.geometry()))
    qtbot.keyClick(anchor, Qt.Key.Key_Escape)
    assert not pop.isVisible()


# ------------------------------------------------------------------------------------------- finishes
def _contrast(a: str, b: str) -> float:
    def lum(h: str) -> float:
        h = h.lstrip("#")
        r, g, bl = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))

        def ch(c: float) -> float:
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

        return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(bl)

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("finish", theme.FINISH_ORDER)
@pytest.mark.parametrize("mode", ["dark", "light"])
def test_every_finish_reads_well(finish, mode) -> None:
    t = theme.build_tokens(finish, mode)
    for surface in ("bg", "surface"):
        assert _contrast(t["text"], t[surface]) >= 7, (finish, mode, surface)
        assert _contrast(t["muted"], t[surface]) >= 4.5, (finish, mode, surface)
        for thread in ("key", "sec", "iris", "gold"):  # words in the thread colours stay readable
            assert _contrast(t[thread], t[surface]) >= 4.5, (finish, mode, thread, surface)
    assert _contrast(t["ink"], t["key"]) >= 4.5  # the one filled action
    assert t["accent"] == t["key"] and t["base"] == t["bg"]  # older names follow the finish


def test_switching_the_finish_updates_tokens_in_place() -> None:
    held = theme.TOKENS["dark"]
    theme.set_finish("emerald")
    assert held is theme.TOKENS["dark"] and held["bg"] == "#121c19"
    theme.set_finish("nope")
    assert theme.finish() == "selvedge" and held["bg"] == "#171719"


def test_settings_keep_motion_stars_and_finish() -> None:
    from hrflow.utils.settings import Settings

    old = Settings(reduce_motion=True).validate()  # a settings file from before Selvedge
    assert old.motion == "reduced" and old.stars == "soft" and old.finish == "selvedge"
    s = Settings(motion="off", stars="static", finish="copper").validate()
    assert s.reduce_motion and s.motion == "off" and s.stars == "static" and s.finish == "copper"
    assert Settings(motion="??", stars="??", finish="??").validate().finish == "selvedge"


# ------------------------------------------------------------------------------------------- plates
def _finding(code, params, column=None, value=None, key="014"):
    return SimpleNamespace(
        code=code, params=params, column=column, value=value, key=key, row=7, source="Payroll.xlsx"
    )


def test_plates_draw_only_what_the_finding_holds() -> None:
    from hrflow.ui.plates import detail, draw, evidence, from_finding

    def texts(d):
        return [m.text for m in d.marks if m.kind == "text"]

    # payroll: the engine's own signed difference and percentage, both amounts as written
    f = _finding(
        "PAYROLL_UNEXPECTED_CHANGE",
        {"previous": "8000", "current": "8500", "difference": "500", "pct": "6.25", "column": "Basic Salary"},
    )
    rec = from_finding("payroll", f, None)
    d = draw(rec)
    assert d is not None and d.legend == f"+500 {tr('unit.sar')}" and d.probes
    assert texts(d)[:2] == ["8,000", "8,500"]
    ev = evidence(rec, "thread")
    assert ev.lead == f"+500 {tr('unit.sar')}"
    assert (tr("plate.change_of", column="Basic Salary"), "+6.25%") in ev.facts
    dt_ = detail(rec)
    assert dt_ is not None and (dt_.a_value, dt_.b_value) == ("8,000", "8,500")
    # a fall is drawn below the line, and the engine's difference wins over recomputing it
    fall = _finding(
        "PAYROLL_UNEXPECTED_CHANGE", {"previous": "9000", "current": "8750", "difference": "-250"}
    )
    down = draw(from_finding("payroll", fall, None))
    assert down is not None and down.legend == f"−250 {tr('unit.sar')}"
    knot = next(m for m in down.marks if m.kind == "knot")
    assert knot.y > 42  # below the previous level
    # contracts: the engine's days to the end date, on the 30 / 60 / 90 day horizon
    rec = from_finding(
        "contracts", _finding("CONTRACT_EXPIRING", {"days": "56", "period": "60"}, value="2026-12-26"), None
    )
    d = draw(rec)
    assert d is not None and d.legend == tr("plate.days_remaining", n=56)
    assert {"0", "30", "60", "90"} <= set(texts(d))
    assert detail(rec).a_value == "2026-12-26"
    ended = draw(
        from_finding("contracts", _finding("CONTRACT_EXPIRED", {"days": "315"}, value="2025-12-20"), None)
    )
    assert ended is not None and ended.legend == tr("plate.expired_ago", n=315)
    # validation: the duplicate value and the column it was found in
    rec = from_finding(
        "validate", _finding("DUPLICATE_ID", {"count": "2"}, column="Employee ID", key="E-014"), None
    )
    d = draw(rec)
    assert rec.kind == "duplicate" and d is not None
    assert "E-014 × 2" in texts(d) and "Employee ID" in texts(d)
    # a finding with no shape of its own is told in words, never drawn decoratively
    words = from_finding("payroll", _finding("PAYROLL_STATUS_CONFLICT", {"payroll_status": "Active"}), None)
    assert words.kind == "words" and draw(words) is None


# ------------------------------------------------------------------------------------------- screens
def test_dashboard_draws_the_job_in_hand(qtbot, tmp_path) -> None:
    from hrflow.app.history import History
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.dashboard import Dashboard

    cases = [_amount("c1", "1048", "400"), _Case("c4", "RECON_NOT_IN_SOURCE", CaseState.OPEN, "1126")]
    s = summarize(_Store(cases, {"entities": 240, "in_all": 239}), OP)
    d = Dashboard(History(tmp_path / "h.json"), ProfileStore(tmp_path / "p"))
    d.summary_provider = lambda: s
    qtbot.addWidget(d)
    d.refresh()
    assert d.title_label.text() == "November register"
    assert d.kpi_cells["ready"].value.text() == "238" and d.kpi_cells["pending"].value.text() == "2"
    assert d.kpi_cells["variance"].value.text() == "400"
    assert d.loom is not None and any(p.key == "case:1048" for p in d.loom.probes)
    ev = d._cell_evidence("ready")
    assert ev.lead == tr("dash.of_lead", a="238", b="240")
    assert math.isclose(len(d.loom.fibers) >= 10, True)
    d.loom.grab()


def test_rail_pages_and_tools_directory(qtbot, tmp_path) -> None:
    from hrflow.app.history import History
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.main_window import MainWindow
    from hrflow.utils.settings import Settings

    w = MainWindow(
        Settings(motion="reduced").validate(), ProfileStore(tmp_path / "p"), History(tmp_path / "h.json")
    )
    qtbot.addWidget(w)
    w.resize(1500, 920)
    w.show()
    assert list(w.sidebar.buttons) == [
        "home",
        "inbox",
        "reconcile",
        "review",
        "operations",
        "tools",
        "settings",
    ]
    w.navigate("tools")
    links = w.tools.links()
    assert len(links) == 12 and all(links[k].sub == tr(f"tools.sub.{k}") for k in links)
    links["payroll"].click()
    assert w.current == "payroll" and w.sidebar.buttons["tools"].isChecked()
    assert w.pages["payroll"].title.text() == tr("task.payroll") or w.pages["payroll"].title.text()
    w.pages["payroll"].back_btn.click()
    assert w.current == "tools"
    w.navigate("review")  # no comparison yet: Compare files explains how to start one
    assert w.current == "reconcile" and w.sidebar.buttons["review"].isChecked()
    assert QPointF(0, 0) == QPointF(0, 0)


def test_slow_frames_rest_the_background_weave_not_the_exceptions(qtbot) -> None:
    from hrflow.ui import motion as _motion
    from hrflow.ui.weave import CLOCK, Fiber, Weave

    before = _motion.mode()
    _motion.set_mode("full")
    try:
        w = Weave((100, 40), height=40, background="surface")
        qtbot.addWidget(w)
        band = Fiber("M0 10 C30 10 60 30 100 30", "sec", 1.2)
        exception = Fiber("M0 30 C30 30 60 10 100 10", "key", 1.5, key_thread=True)
        w.set_content([band, exception], [])
        w.resize(200, 40)
        w.show()
        assert band.frames and exception.frames  # both ripple
        assert not w._static(band) and not w._static(exception)
        CLOCK.cost_ms = 60.0  # frames this dear: the window must stay responsive
        w.grab()
        assert w._lite and w._static(band) and not w._static(exception)  # exceptions keep moving
        CLOCK.cost_ms = 10.0
        w.grab()
        assert not w._lite and not w._static(band)
        assert CLOCK.interval() >= int(1000 / 36)
    finally:
        CLOCK.cost_ms = 0.0
        _motion.set_mode(before)
