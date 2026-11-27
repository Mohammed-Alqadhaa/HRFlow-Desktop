"""GUI tests for the visual redesign: dashboard states, charts, sidebar, top bar and helpers."""

import datetime as dt

import pytest

from hrflow.app.history import History, InputRef, RunRecord
from hrflow.core.models import Severity
from hrflow.i18n import set_language, tr
from hrflow.profiles.store import ProfileStore
from hrflow.ui import motion
from hrflow.ui.charts import BarChart, Donut, Segment, StackBar
from hrflow.ui.components import ElideLabel
from hrflow.ui.dashboard import Dashboard, KpiCard, _runs_by_day, n_errors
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
    # Today opens with its name and the date (no greeting); the figures of file checks are folded away
    from hrflow.ui.page import long_date

    assert d.title_label.text() == tr("nav.home") and d.subtitle.text() == long_date()
    # no job yet: the flow says so plainly and its figures are dashes, never samples
    assert d.loom is None and [c.value.text() for c in d.kpi_cells.values()] == ["—", "—", "—"]
    assert d.history_box.isHidden() and not d.history_box.is_expanded()
    # same simple layout, but only zeros and "no runs yet" - never sample figures
    assert [k.value.text() for k in d.metric_tiles] == ["0", "0", "—", "0"]
    assert d.kpis["open"].scope.text() == tr("dash.no_runs")
    assert sum(v for _l, v, _t in d.activity_chart.items) == 0
    assert d.issue_donut.segments == [] and d.issue_donut.center_text == "0"
    assert not d.attention_rows and not d.recent_rows and d.task_filter.isHidden()
    with qtbot.waitSignal(d.inspect_file):
        d.details_btn.click()


def test_populated_dashboard_figures_and_scopes(qtbot, tmp_path):
    records = [
        rec("clean", errors=3, review=5, codes={"duplicate_id": 4, "invalid_date": 4}),
        rec("contracts", errors=1, expiry={"expiry.expired": 2, "expiry.within:30": 6}, days_ago=1),
        rec("clean", errors=9, review=9, days_ago=3),  # older run of the same task: not counted
        rec("payroll", review=2, days_ago=9),  # previous week: only in the trend
    ]
    d = dashboard(qtbot, tmp_path, records)
    assert d.kpis["open"].value.text() == "11"  # latest clean (3+5) + contracts (1) + payroll (2)
    assert d.kpis["errors"].value.text() == "4"
    assert d.kpis["expiring"].value.text() == "6"
    assert "2" in d.kpis["expiring"].scope.text()  # already-expired count stated in the scope
    assert d.kpis["runs"].value.text() == "3"
    assert d.kpis["runs"].scope.text() == tr("stat.runs_up", n=2)  # 3 this week vs 1 the week before
    assert d.kpis["open"].scope.text() == tr("kpi.latest_each")
    # findings donut: severity totals of the latest run of each task
    assert [s.label for s in d.issue_donut.segments] == [tr("th.errors"), tr("th.review")]
    assert d.issue_donut.center_text == "11"
    # recent runs table: newest first, latest runs with open items can be reopened
    assert len(d.recent_rows) == 4 and len(d.attention_rows) == 3
    with qtbot.waitSignal(d.open_record) as sig:
        d.recent_rows[0].click()
    assert sig.args[0].task == "clean"
    with qtbot.waitSignal(d.open_record) as sig:
        d.kpis["errors"].clicked.emit()
    assert sig.args[0].task == "clean"


def test_dashboard_filters_and_period(qtbot, tmp_path):
    records = [rec("clean", errors=1), rec("contracts", days_ago=2), rec("clean", days_ago=12)]
    d = dashboard(qtbot, tmp_path, records)
    d.task_filter.setCurrentIndex(d.task_filter.findData("clean"))
    assert len(d.recent_rows) == 2
    d.task_filter.setCurrentIndex(0)
    assert len(d.recent_rows) == 3
    assert len(d.activity_chart.items) == 7 and sum(v for _l, v, _t in d.activity_chart.items) == 2
    d.period.setCurrentIndex(1)
    assert len(d.activity_chart.items) == 30 and sum(v for _l, v, _t in d.activity_chart.items) == 3
    assert tr("chart.tip_runs") in d.activity_chart.items[-1][2]


def test_kpi_shows_its_value_at_once(qtbot):
    motion.set_reduce_motion(False)  # even with motion on: a figure is never animated
    card = KpiCard("x", "X", "review")
    qtbot.addWidget(card)
    card.show()
    card.set_value(1234, "scope")
    assert card.value.text() == "1,234"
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
    assert bar.ticks() == [0, 1, 2, 3, 4]
    bar.set_data([("", 9, ""), ("", 0, "")])
    assert bar.ticks() == [0, 3, 6, 9, 12]  # whole-number guides, at most five
    bar.hovered = 0
    bar.set_data([("1", 0, ""), ("2", 0, "")])
    assert bar.hovered == -1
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
    w.navigate("payroll")  # a tool desk lives under Tools
    qtbot.waitUntil(lambda: thread_on(w.sidebar, "tools"), timeout=3000)
    w.sidebar.set_collapsed(True, animate=False)
    qtbot.waitUntil(lambda: thread_on(w.sidebar, "tools"), timeout=3000)


def thread_on(sidebar, key: str) -> bool:
    """The woven thread sits beside the selected rail item (Selvedge: it marks, it does not cover)."""
    b = sidebar.buttons[key]
    g, t = b.geometry(), sidebar.indicator.geometry()
    return b.isChecked() and sidebar.indicator.isVisible() and abs(g.center().y() - t.center().y()) <= 2


def test_elide_label_and_rtl_paragraph(qtbot):
    lab = ElideLabel("a-very-long-file-name-" * 10 + ".xlsx")
    qtbot.addWidget(lab)
    assert lab.minimumSizeHint().width() <= 30  # never widens its container
    assert rtl_paragraph("Excel أو CSV").startswith("\u200f")
    assert rtl_paragraph("Excel or CSV") == "Excel or CSV"
    assert rtl_paragraph("ملف Excel") == "ملف Excel"


def test_wording_helpers():
    assert n_errors(1) == tr("dash.n_error_one") and n_errors(3) == tr("dash.n_errors", n=3)
    today = rec("clean")
    old = rec("clean", days_ago=20)
    assert _runs_by_day([today, old], 14)[-1] == 1 and sum(_runs_by_day([today, old], 14)) == 1


def test_top_bar_theme_switch_keeps_page(qtbot, tmp_path):
    w = MainWindow(Settings(reduce_motion=True), ProfileStore(tmp_path / "p"), History(tmp_path / "h.json"))
    qtbot.addWidget(w)
    w.show()
    w.navigate("payroll")
    with qtbot.waitSignal(w.settings_changed) as sig:
        w.topbar.theme_btns["light"].click()
    assert sig.args[0].theme == "light" and w.settings.theme == "dark"  # saved by the app, not here
    assert w.current == "payroll"
    with qtbot.waitSignal(w.command_palette.chosen, raising=False, timeout=200):
        w.topbar.search_btn.click()
    assert w.command_palette.isVisible()


def test_workspace_result_cards_filter_issues(qtbot, tmp_path, examples):
    w = MainWindow(Settings(reduce_motion=True), ProfileStore(tmp_path / "p"), History(tmp_path / "h.json"))
    qtbot.addWidget(w)
    w.show()
    p = w.open_task("clean")
    from hrflow.app.tasks import TASKS

    assert w.pages["employees"].title.text() == tr(TASKS["clean"].title)  # the desk wears its tool
    assert p.stats_row.isHidden() and p.stepper.isHidden()
    assert w.pages["employees"].action_stack.currentWidget() is p.action_bar  # Run sits in the header
    assert p.config_open
    p.slots["data"].add_files([str(examples / "employees_master.xlsx")])
    qtbot.waitUntil(lambda: bool(p.datasets("data")), timeout=30000)
    p.run()
    qtbot.waitUntil(lambda: p.result is not None, timeout=60000)
    assert not p.stats_row.isHidden() and p.status_banner.isHidden()  # complete run: no banner
    assert not p.config_open  # options card closes so the results get the full width
    errors = p.result.count(Severity.ERROR)
    assert p.stats["error"].value.text() == f"{errors:,}" and errors > 0
    assert p.stats["rows"].value.text() == f"{p.result.stats['input_records']:,}"
    p.stats["error"].clicked.emit()
    assert p.view == "issues" and p.findings_model._key == "sev:error"
    # the dashboard is rebuilt when it is next shown, not while you work on a task
    assert w._dashboard_stale
    w.navigate("home")
    assert not w._dashboard_stale and w.dashboard.kpis["runs"].value.text() == "1"


def test_nav_status_from_latest_run():
    from hrflow.ui.nav import group_status

    records = [rec("payroll", review=14), rec("clean", errors=3), rec("payroll", errors=9, days_ago=4)]
    st = group_status(records, ("payroll",))
    assert st is not None and st.tone == "amber" and st.count == 14  # newest payroll run wins
    assert group_status(records, ("clean",)).text == tr("navb.errors", n=3)
    assert group_status([rec("inspect")], ("inspect", "validate")).tone == "success"
    assert group_status(records, ("department",)) is None  # never run: no badge


def test_nav_builds_selects_and_badges(qtbot, tmp_path):
    from hrflow.ui.nav import HUES, Sidebar
    from hrflow.ui.theme import SIDEBAR_EXPANDED

    h = History(tmp_path / "h.json")
    h.add(rec("payroll", review=14))
    sb = Sidebar(False, h)
    qtbot.addWidget(sb)
    sb.resize(sb.width(), 900)
    sb.show()
    assert sb.width() == SIDEBAR_EXPANDED
    # the prototype's seven pages in three groups
    assert list(sb.buttons) == ["home", "inbox", "reconcile", "review", "operations", "tools", "settings"]
    assert set(HUES) >= set(sb.buttons)
    sb.set_inbox_count(14)
    assert sb.buttons["inbox"].status is not None and sb.buttons["inbox"].status.count == 14
    assert sb.buttons["tools"].status is None
    with qtbot.waitSignal(sb.navigate) as sig:
        sb.buttons["operations"].click()
    assert sig.args == ["operations"]
    sb.select("operations")
    qtbot.waitUntil(lambda: thread_on(sb, "operations"), timeout=3000)
    sb.select("expiry")  # a tool group selects Tools
    qtbot.waitUntil(lambda: thread_on(sb, "tools"), timeout=3000)
    sb.set_inbox_count(0)
    assert sb.buttons["inbox"].status is None
    sb.set_collapsed(True, animate=False)
    assert sb.width() == sb.collapsed_width and sb.buttons["home"].text() == ""
    qtbot.waitUntil(lambda: sb.host.width() <= sb.collapsed_width, timeout=3000)  # items fit, not pushed out
    for b in sb.buttons.values():
        b.grab()  # every paint path runs
