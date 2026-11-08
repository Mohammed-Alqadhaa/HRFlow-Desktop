"""GUI tests for the v1.1 visual redesign: dashboard states, charts, sidebar and helpers."""

import datetime as dt

import pytest

from hrflow.app.history import History, InputRef, RunRecord
from hrflow.i18n import set_language, tr
from hrflow.profiles.store import ProfileStore
from hrflow.ui import motion
from hrflow.ui.charts import BarChart, Donut, Segment, StackBar
from hrflow.ui.components import ElideLabel
from hrflow.ui.dashboard import Dashboard, KpiCard, _runs_by_day, greeting, n_errors
from hrflow.ui.main_window import MainWindow
from hrflow.utils.settings import Settings
from hrflow.utils.text import rtl_paragraph

pytestmark = pytest.mark.timeout(120)


@pytest.fixture(autouse=True)
def reduced():
    motion.set_reduce_motion(True)
    set_language("en")
    yield
    motion.set_reduce_motion(False)
    set_language("en")


def rec(task, errors=0, review=0, days_ago=0, codes=None, expiry=None, path="C:/x/staff.xlsx"):
    when = (dt.datetime.now() - dt.timedelta(days=days_ago)).isoformat(timespec="seconds")
    return RunRecord(
        task,
        [InputRef("data", path, None, None, None, "staff.xlsx")],
        {"error": errors, "review": review, "warning": 0, "info": 0},
        {"input_records": 100},
        expiry or {},
        when=when,
        codes=codes or {},
    )


def dashboard(qtbot, tmp_path, records):
    h = History(tmp_path / "h.json")
    for r in reversed(records):
        h.add(r)
    d = Dashboard(h, ProfileStore(tmp_path / "p"))
    qtbot.addWidget(d)
    d.resize(1300, 900)
    d.show()
    return d


def test_first_run_dashboard_has_no_figures(qtbot, tmp_path):
    d = dashboard(qtbot, tmp_path, [])
    assert d.hero_title.text() == tr("dash.welcome")
    assert not d.kpis and not d.attention_rows and not d.recent_rows
    assert {"inspect", "attendance", "clean", "compare", "payroll"} <= set(d.quick_actions)
    assert len(d.task_tiles) == 12  # every task reachable from the first screen
    with qtbot.waitSignal(d.open_task):
        d.quick_actions["attendance"].clicked.emit()


def test_populated_dashboard_figures_and_scopes(qtbot, tmp_path):
    records = [
        rec("clean", errors=3, review=5, codes={"duplicate_id": 4, "invalid_date": 4}),
        rec("contracts", errors=1, expiry={"expiry.expired": 2, "expiry.within:30": 6}, days_ago=1),
        rec("clean", errors=9, review=9, days_ago=3),  # older run of the same task: not counted
    ]
    d = dashboard(qtbot, tmp_path, records)
    assert d.kpis["open"].value.text() == "9"  # latest clean (3+5) + latest contracts (1)
    assert d.kpis["errors"].value.text() == "4"
    assert d.kpis["expiring"].value.text() == "6"
    assert "2" in d.kpis["expiring"].scope.text()  # already-expired count stated in the scope
    assert d.kpis["runs"].value.text() == "3"
    assert d.kpis["open"].scope.text() == tr("kpi.latest_each")
    assert len(d.attention_rows) == 2 and len(d.recent_rows) == 3
    # issue types come only from recorded codes of the latest runs
    labels = [s.label for s in d.issue_donut.segments]
    assert labels == [tr("code.duplicate_id"), tr("code.invalid_date")]
    assert d.issue_donut.center_text == "8"
    with qtbot.waitSignal(d.open_record) as sig:
        d.kpis["errors"].clicked.emit()
    assert sig.args[0].task == "clean"


def test_kpi_count_up_lands_on_value(qtbot):
    motion.set_reduce_motion(False)
    card = KpiCard("x", "X", "review", "accent")
    qtbot.addWidget(card)
    card.show()
    card.set_value(1234, "scope")
    qtbot.waitUntil(lambda: card.value.text() == "1,234", timeout=3000)
    card.set_value(None, "none")
    assert card.value.text() == "—"


def test_charts_handle_data_and_rtl(qtbot):
    bar = BarChart()
    qtbot.addWidget(bar)
    bar.resize(300, 160)
    bar.set_data([("1", 1, "a"), ("2", 0, "b"), ("3", 4, "c")])
    assert bar.progress == 1.0 and bar.highlight == 2
    area, slot, _w = bar._geometry()
    assert bar._index_at(area.left() + slot * 0.5) == 0
    set_language("ar")
    assert bar._index_at(area.left() + slot * 0.5) == 2  # mirrored time axis
    set_language("en")
    donut = Donut()
    qtbot.addWidget(donut)
    donut.set_data([Segment("a", 3, "accent"), Segment("zero", 0, "teal")], "3", "issues")
    assert [s.label for s in donut.segments] == ["a"]
    stack = StackBar()
    qtbot.addWidget(stack)
    stack.set_data([Segment("e", 1, "error"), Segment("r", 2, "review")])
    assert "e: 1" in stack.toolTip()
    bar.grab(), donut.grab(), stack.grab()  # paint paths run without errors


def test_sidebar_indicator_follows_selection(qtbot, tmp_path):
    w = MainWindow(Settings(reduce_motion=True), ProfileStore(tmp_path / "p"), History(tmp_path / "h.json"))
    qtbot.addWidget(w)
    w.resize(1440, 900)
    w.show()
    qtbot.waitUntil(lambda: w.sidebar.indicator.isVisible(), timeout=3000)
    w.navigate("payroll")
    qtbot.waitUntil(
        lambda: w.sidebar.indicator.geometry() == w.sidebar.buttons["payroll"].geometry(), timeout=3000
    )
    w.sidebar.set_collapsed(True, animate=False)
    qtbot.waitUntil(
        lambda: w.sidebar.indicator.geometry() == w.sidebar.buttons["payroll"].geometry(), timeout=3000
    )


def test_elide_label_and_rtl_paragraph(qtbot):
    lab = ElideLabel("a-very-long-file-name-" * 10 + ".xlsx")
    qtbot.addWidget(lab)
    assert lab.minimumSizeHint().width() <= 30  # never widens its container
    assert rtl_paragraph("Excel أو CSV").startswith("\u200f")
    assert rtl_paragraph("Excel or CSV") == "Excel or CSV"
    assert rtl_paragraph("ملف Excel") == "ملف Excel"


def test_wording_helpers():
    assert n_errors(1) == tr("dash.n_error_one") and n_errors(3) == tr("dash.n_errors", n=3)
    assert greeting(dt.datetime(2026, 1, 1, 9)) == tr("dash.greet_morning")
    assert greeting(dt.datetime(2026, 1, 1, 20)) == tr("dash.greet_evening")
    today = rec("clean")
    old = rec("clean", days_ago=20)
    assert _runs_by_day([today, old], 14)[-1] == 1 and sum(_runs_by_day([today, old], 14)) == 1
