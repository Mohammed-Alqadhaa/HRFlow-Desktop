"""GUI tests (pytest-qt, offscreen). Modal dialogs are replaced by fakes."""

import time

import pytest
from PySide6.QtCore import QElapsedTimer, Qt, QTimer
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

from hrflow.app.history import History
from hrflow.app.tasks import GROUPS
from hrflow.i18n import set_language, tr
from hrflow.profiles.store import ProfileStore
from hrflow.ui import motion
from hrflow.ui.export_dialog import PreExportDialog
from hrflow.ui.main_window import MainWindow
from hrflow.ui.task_panel import TaskPanel
from hrflow.ui.theme import INSPECTOR_WIDTH, SIDEBAR_COLLAPSED, SIDEBAR_EXPANDED, apply_theme
from hrflow.ui.widgets import EncodingDialog
from hrflow.utils.settings import Settings

pytestmark = pytest.mark.timeout(180)


@pytest.fixture(autouse=True)
def no_modal(monkeypatch):
    shown = []
    monkeypatch.setattr(
        QMessageBox, "information", lambda *a, **k: shown.append(("info", a[2] if len(a) > 2 else ""))
    )
    monkeypatch.setattr(
        QMessageBox, "warning", lambda *a, **k: shown.append(("warning", a[2] if len(a) > 2 else ""))
    )
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    motion.set_reduce_motion(True)
    yield shown
    motion.set_reduce_motion(False)


@pytest.fixture
def history(tmp_path):
    return History(tmp_path / "history.json")


def panel(qtbot, task, tmp_path, history=None):
    p = TaskPanel(
        task, Settings(), ProfileStore(tmp_path / "profiles"), history=history or History(tmp_path / "h.json")
    )
    qtbot.addWidget(p)
    p.resize(1400, 820)
    p.show()
    return p


def load_file(qtbot, p, slot, path):
    fs = p.slots[slot]
    with qtbot.waitSignal(fs.changed, timeout=30000):
        fs.add_files([str(path)])
    return fs


def run(qtbot, p):
    p.run()
    qtbot.waitUntil(lambda: p.result is not None, timeout=60000)


def window(qtbot, tmp_path, history=None, lang="en") -> MainWindow:
    w = MainWindow(
        Settings(language=lang, reduce_motion=True),
        ProfileStore(tmp_path / "profiles"),
        history or History(tmp_path / "h.json"),
    )
    qtbot.addWidget(w)
    w.resize(1440, 900)
    w.show()
    return w


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_main_window_builds_and_navigates(qtbot, qapp, tmp_path, lang):
    set_language(lang)
    qapp.setLayoutDirection(
        Qt.LayoutDirection.RightToLeft if lang == "ar" else Qt.LayoutDirection.LeftToRight
    )
    apply_theme(qapp, "dark", lang)
    try:
        w = window(qtbot, tmp_path, lang=lang)
        assert len(w.task_panels) == 0  # workspaces are built on first use
        assert w.sidebar.buttons["home"].text() == tr("nav.home", lang)
        for key, _title, _icon, tasks in GROUPS:
            w.sidebar.buttons[key].click()
            assert w.current == key and w.stack.currentWidget() is w.pages[key]
            assert w.sidebar.buttons[key].isChecked()
            for tid in tasks:  # every workflow within two navigation actions
                w.pages[key].show_task(tid)
                assert w.current_panel().spec.id == tid
        assert len(w.task_panels) == 12
        w.sidebar.buttons["settings"].click()
        assert w.current == "settings"
        if lang == "ar":
            assert w.layoutDirection() == Qt.LayoutDirection.RightToLeft
            assert w.sidebar.mapTo(w, w.sidebar.rect().topLeft()).x() > w.width() // 2  # sidebar on the right
    finally:
        set_language("en")
        qapp.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def test_sidebar_collapses_with_and_without_animation(qtbot, tmp_path):
    w = window(qtbot, tmp_path)
    assert w.sidebar.width() == SIDEBAR_EXPANDED
    w.sidebar.toggle_collapsed()  # reduce motion: immediate
    assert w.sidebar.width() == SIDEBAR_COLLAPSED and w.sidebar.buttons["home"].text() == ""
    motion.set_reduce_motion(False)
    w.sidebar.toggle_collapsed()
    assert w.sidebar.width() < SIDEBAR_EXPANDED  # animating, not jumping
    qtbot.waitUntil(lambda: w.sidebar.width() == SIDEBAR_EXPANDED, timeout=3000)
    assert w.sidebar.buttons["home"].text() == tr("nav.home")


def test_import_preview_and_mapping(qtbot, tmp_path, examples):
    p = panel(qtbot, "clean", tmp_path)
    assert p.stack.currentWidget() is p.empty
    fs = load_file(qtbot, p, "data", examples / "employees_master.xlsx")
    assert len(fs.datasets) == 1 and fs.datasets[0].height == 203
    assert "203" in fs.info.text() and not fs.progress.isVisible()
    assert p.data_model.rowCount() == 203 and p.stack.currentWidget() is p.data_view
    mapping = p.mappers["data"].mapping()
    assert mapping["employee_id"] == "Employee ID"
    assert "Hire Date" in mapping["date_columns"]
    assert not p.mapping_boxes["data"].isHidden()
    assert p.stepper.done == 1  # import and configure complete


def test_run_filters_inspector_and_export(qtbot, tmp_path, examples, monkeypatch, history):
    p = panel(qtbot, "clean", tmp_path, history)
    load_file(qtbot, p, "data", examples / "employees_master.xlsx")
    run(qtbot, p)
    assert p.view == "issues" and p.export_btn.isEnabled()
    total = p.findings_model.rowCount()
    assert total == len(p.result.findings) and not p.chips.isHidden()
    p.chips.select("sev:error")
    assert p.findings_model.rowCount() == p.result.count(p.result.findings[0].severity.__class__("error"))
    code_key = next(k for k in p.chips.chips if k.startswith("code:"))
    p.chips.select(code_key)
    assert {f.code for f in p.findings_model.visible()} == {code_key[5:]}
    p.chips.select("all")
    p.search.setText("Hire Date")
    p._apply_search()
    assert 0 < p.findings_model.rowCount() < total
    p.search.clear()
    p._apply_search()

    # selecting an issue opens the inspector with the source record
    p.chips.select("sev:error")
    p.issues_view.selectRow(0)
    assert p.inspector_open and p.inspector.width() == INSPECTOR_WIDTH and p.inspector.mode == "finding"
    f = p.findings_model.finding(0)
    p._jump_to_row(f.row, f.source)
    assert p.view == "data"
    assert p.data_model.source_row(p.data_view.currentIndex().row()) == f.row
    p.set_inspector(False)
    assert not p.inspector_open

    # data view highlights rows with issues and filters to them in one click
    assert p.data_model.issue_row_count() > 0
    p.chips.select("rows:issues")
    assert p.data_model.rowCount() == p.data_model.issue_row_count()

    dlg = PreExportDialog(p.result, Settings())
    qtbot.addWidget(dlg)
    assert dlg.ext() == ".xlsx" and "out.cleaned_data" in dlg.selected_tables()
    dlg.r_pdf.setChecked(True)
    assert dlg.ext() == ".pdf"

    target = tmp_path / "exported.xlsx"
    monkeypatch.setattr(PreExportDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    p.export()
    qtbot.waitUntil(lambda: p._exported, timeout=30000)
    assert target.stat().st_size > 5000
    assert history.load()[0].exported == str(target)
    assert p.stepper.done == 4


def test_missing_inputs_shown_inline(qtbot, tmp_path, no_modal):
    p = panel(qtbot, "compare", tmp_path)
    p.run()
    assert p.result is None and p._worker is None
    assert not p.needs.isHidden() and tr("slot.old") in p.needs.text()
    assert no_modal == []  # no blocking dialog


def test_encoding_confirmation_dialog(qtbot, tmp_path, examples, monkeypatch):
    monkeypatch.setattr(EncodingDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    p = panel(qtbot, "inspect", tmp_path)
    fs = p.slots["data"]
    fs.add_files([str(examples / "staff_arabic_windows1256.csv")])
    qtbot.waitUntil(lambda: bool(fs.datasets), timeout=30000)
    assert fs.datasets[0].source.encoding == "cp1256"
    assert "رقم الموظف" in fs.datasets[0].columns


def test_merge_panel_and_run(qtbot, tmp_path, examples):
    p = panel(qtbot, "merge", tmp_path)
    fs = p.slots["files"]
    with qtbot.waitSignal(fs.changed, timeout=30000):
        fs.add_files([str(examples / "branch_riyadh.xlsx"), str(examples / "branch_jeddah.xlsx")])
    align = p.merge_panel.alignment()
    assert align[(1, "رقم الموظف")] == "Emp No"
    assert p.merge_panel.key_columns() == ["Emp No"]
    run(qtbot, p)
    assert p.result.output("out.merged_data").height == sum(d.height for d in fs.datasets)


def test_profile_save_and_suggest(qtbot, tmp_path, examples, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Monthly payroll", True))
    p = panel(qtbot, "payroll", tmp_path)
    load_file(qtbot, p, "current", examples / "payroll_october.csv")
    p.options.set_values({"change_threshold_pct": "15"})
    p.save_profile()
    assert len(p.profile_ids()) == 1
    p2 = TaskPanel("payroll", Settings(), p.profiles, history=p.history)
    qtbot.addWidget(p2)
    load_file(qtbot, p2, "current", examples / "payroll_october.csv")
    assert not p2.banner.isHidden() and "Monthly payroll" in p2.banner.text.text()
    p2._apply_suggested()
    assert p2.options.values()["change_threshold_pct"] == "15"


def test_dashboard_reflects_history_and_reopens(qtbot, tmp_path, examples, history):
    w = window(qtbot, tmp_path, history)
    assert not hasattr(w.dashboard, "attention_rows") or not w.dashboard.attention_rows
    w.inspect_file(str(examples / "employees_master.xlsx"))  # dashboard action
    p = w.panel("inspect")
    qtbot.waitUntil(lambda: p.result is not None, timeout=60000)
    assert w.current == "inspect"
    rec = history.load()[0]
    assert rec.task == "inspect" and rec.inputs[0].path.endswith("employees_master.xlsx")
    clean = w.open_task("clean")
    clean.slots["data"].add_files([str(examples / "employees_master.xlsx")])
    qtbot.waitUntil(lambda: bool(clean.datasets("data")), timeout=30000)
    clean.run()
    qtbot.waitUntil(lambda: clean.result is not None, timeout=60000)
    w.navigate("home")
    assert len(w.dashboard.attention_rows) >= 1  # the clean run has unresolved items
    assert w.dashboard.metric_tiles[0].value.text() == "2"
    clean.slots["data"].clear()
    w.dashboard.attention_rows[0].click()  # reopen: reloads the file and runs again
    qtbot.waitUntil(lambda: clean.result is not None, timeout=60000)
    assert w.current == "employees" and clean.datasets("data")


def test_quick_run_saved_workflow(qtbot, tmp_path, examples, history, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Monthly compare", True))
    w = window(qtbot, tmp_path, history)
    p = w.open_task("compare")
    load_file(qtbot, p, "old", examples / "payroll_september.xlsx")
    load_file(qtbot, p, "new", examples / "payroll_october.csv")
    p.options.set_values({"ignore_case": True})
    p.save_profile()
    prof = w.profiles.profiles("compare")[0]
    p.slots["old"].clear()
    p.slots["new"].clear()
    p.options.set_values({"ignore_case": False})
    w.navigate("home")
    w.quick_run(
        prof,
        {"old": [str(examples / "payroll_september.xlsx")], "new": [str(examples / "payroll_october.csv")]},
    )
    qtbot.waitUntil(lambda: p.result is not None, timeout=60000)
    assert w.current == "compare" and p.options.values()["ignore_case"] is True
    assert history.load()[0].profile_id == prof.id


def test_command_palette(qtbot, tmp_path):
    w = window(qtbot, tmp_path)
    w.open_palette()
    assert w.command_palette.isVisible() and w.command_palette.list.count() > 12
    w.command_palette.input.setText(tr("task.monthly"))
    assert w.command_palette.list.count() == 1
    w.command_palette._activate(w.command_palette.list.item(0))
    assert w.current == "compare" and w.current_panel().spec.id == "monthly"
    assert not w.command_palette.isVisible()


def test_cancel_long_run(qtbot):
    from hrflow.ui.workers import Worker, start

    def slow(progress):
        for i in range(200):
            time.sleep(0.01)
            progress.update(i / 200, "stage.cleaning")
        return "finished"

    w = Worker(slow)
    with qtbot.waitSignal(w.signals.cancelled, timeout=10000):
        start(w)
        QTimer.singleShot(100, w.cancel)


def test_ui_stays_responsive_during_processing(qtbot, tmp_path):
    """The event loop keeps ticking while a 30,000-row task runs in the background."""
    from hrflow.demo import synthetic as S

    big = S.write_csv(tmp_path / "staff_30k.csv", S.employees(30000, seed=5))
    p = panel(qtbot, "clean", tmp_path)
    load_file(qtbot, p, "data", big)
    clock = QElapsedTimer()
    clock.start()
    ticks: list[int] = []
    window_: dict[str, int] = {}
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(clock.elapsed()))
    timer.start(16)
    show_results = p._on_done

    def on_done(result):
        window_["end"] = clock.elapsed()
        show_results(result)
        window_["rendered"] = clock.elapsed()

    p._on_done = on_done  # connected by run(); records when processing ended
    p.run()
    window_["start"] = clock.elapsed()
    qtbot.waitUntil(lambda: p.result is not None, timeout=120000)
    timer.stop()
    during = [t for t in ticks if window_["start"] <= t <= window_["end"]]
    gaps = [b - a for a, b in zip([window_["start"], *during], [*during, window_["end"]], strict=True)]
    assert len(during) >= 5, f"task too short to measure ({window_['end'] - window_['start']} ms)"
    assert max(gaps) < 250, f"UI blocked for {max(gaps)} ms while processing"
    assert window_["rendered"] - window_["end"] < 1500, "showing the results took too long"


def test_settings_page_emits_new_settings(qtbot, tmp_path):
    w = window(qtbot, tmp_path)
    got = []
    w.settings_changed.connect(got.append)
    w.settings_page.lang.setCurrentIndex(1)
    w.settings_page.theme.setCurrentIndex(1)
    w.settings_page.motion.setChecked(True)
    assert got[-1].language == "ar" and got[-1].theme == "light" and got[-1].reduce_motion
