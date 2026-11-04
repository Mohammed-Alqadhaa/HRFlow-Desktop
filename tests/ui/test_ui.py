"""GUI tests (pytest-qt, offscreen). Modal dialogs are replaced by fakes."""

import time

import pytest
from PySide6.QtCore import QElapsedTimer, QTimer
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

from hrflow.i18n import set_language, tr
from hrflow.profiles.store import ProfileStore
from hrflow.ui.export_dialog import PreExportDialog, run_export
from hrflow.ui.main_window import MainWindow
from hrflow.ui.task_panel import TaskPanel
from hrflow.ui.theme import apply_theme
from hrflow.ui.widgets import EncodingDialog
from hrflow.utils.settings import Settings

pytestmark = pytest.mark.timeout(120)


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
    return shown


def panel(qtbot, task, tmp_path):
    p = TaskPanel(task, Settings(), ProfileStore(tmp_path / "profiles"))
    qtbot.addWidget(p)
    p.resize(1300, 800)
    p.show()
    return p


def load_file(qtbot, p, slot, path):
    fs = p.slots[slot]
    with qtbot.waitSignal(fs.changed, timeout=30000):
        fs.add_files([str(path)])
    return fs


def run(qtbot, p):
    with qtbot.waitSignal(p.results.tabs.currentChanged, timeout=60000, raising=False):
        p.run()
    qtbot.waitUntil(lambda: p.result is not None, timeout=60000)


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_main_window_builds_and_navigates(qtbot, qapp, tmp_path, lang):
    set_language(lang)
    apply_theme(qapp, "dark")
    w = MainWindow(Settings(language=lang), ProfileStore(tmp_path))
    qtbot.addWidget(w)
    w.show()
    for i in range(w.nav.count()):
        w.nav.setCurrentRow(i)
        assert w.stack.currentIndex() == i
    assert w.nav.item(0).text() == tr("nav.home", lang)
    assert len(w.task_panels) == 12
    set_language("en")


def test_import_preview_and_mapping(qtbot, tmp_path, examples):
    p = panel(qtbot, "clean", tmp_path)
    fs = load_file(qtbot, p, "data", examples / "employees_master.xlsx")
    assert len(fs.datasets) == 1 and fs.datasets[0].height == 203
    assert "203" in fs.info.text() and not fs.progress.isVisible()
    assert p.preview_model.rowCount() == 203
    mapping = p.mappers["data"].mapping()
    assert mapping["employee_id"] == "Employee ID"
    assert mapping["department"] == "Department"
    assert "Hire Date" in mapping["date_columns"]


def test_run_review_and_export(qtbot, tmp_path, examples, monkeypatch):
    p = panel(qtbot, "clean", tmp_path)
    load_file(qtbot, p, "data", examples / "employees_master.xlsx")
    run(qtbot, p)
    assert p.export_btn.isEnabled()
    assert p.results.tabs.count() >= 3
    assert "203" in p.results.cards.itemAt(0).widget().findChildren(type(p.stage))[0].text()

    dlg = PreExportDialog(p.result, Settings())
    qtbot.addWidget(dlg)
    assert dlg.ext() == ".xlsx" and "out.cleaned_data" in dlg.selected_tables()
    dlg.r_pdf.setChecked(True)
    assert dlg.ext() == ".pdf"

    target = tmp_path / "exported.xlsx"
    monkeypatch.setattr(PreExportDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    run_export(p, p.result, Settings(), [str(examples / "employees_master.xlsx")])
    qtbot.waitUntil(target.exists, timeout=30000)
    assert target.stat().st_size > 5000


def test_missing_inputs_block_run(qtbot, tmp_path, no_modal):
    p = panel(qtbot, "compare", tmp_path)
    p.run()
    assert no_modal and no_modal[-1][0] == "warning"
    assert p.result is None


def test_encoding_confirmation_dialog(qtbot, tmp_path, examples, monkeypatch):
    monkeypatch.setattr(EncodingDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    p = panel(qtbot, "inspect", tmp_path)
    fs = p.slots["data"]
    fs.add_files([str(examples / "staff_arabic_windows1256.csv")])
    qtbot.waitUntil(lambda: bool(fs.datasets), timeout=30000)
    assert fs.datasets[0].source.encoding == "cp1256"
    assert "رقم الموظف" in fs.datasets[0].columns


def test_merge_panel_and_run(qtbot, tmp_path, examples, monkeypatch):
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
    assert p.profile_combo.count() == 2
    p2 = TaskPanel("payroll", Settings(), p.profiles)
    qtbot.addWidget(p2)
    load_file(qtbot, p2, "current", examples / "payroll_october.csv")
    assert not p2.banner.isHidden() and "Monthly payroll" in p2.banner.text()
    p2._apply_suggested()
    assert p2.options.values()["change_threshold_pct"] == "15"


def test_cancel_long_run(qtbot, tmp_path, examples):
    from hrflow.core.progress import Cancelled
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
    assert Cancelled  # imported for clarity: cancellation is cooperative


def test_ui_stays_responsive_during_processing(qtbot, tmp_path):
    """The event loop keeps ticking while a 30,000-row task runs in the background."""
    from hrflow.demo import synthetic as S

    big = S.write_csv(tmp_path / "staff_30k.csv", S.employees(30000, seed=5))
    p = panel(qtbot, "clean", tmp_path)
    load_file(qtbot, p, "data", big)
    clock = QElapsedTimer()
    clock.start()
    ticks: list[int] = []
    window: dict[str, int] = {}
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(clock.elapsed()))
    timer.start(16)
    show_results = p._on_done

    def on_done(result):
        window["end"] = clock.elapsed()
        show_results(result)
        window["rendered"] = clock.elapsed()

    p._on_done = on_done  # connected by run(); records when processing ended
    p.run()
    window["start"] = clock.elapsed()
    qtbot.waitUntil(lambda: p.result is not None, timeout=120000)
    timer.stop()
    during = [t for t in ticks if window["start"] <= t <= window["end"]]
    gaps = [b - a for a, b in zip([window["start"], *during], [*during, window["end"]], strict=True)]
    assert len(during) >= 5, f"task too short to measure ({window['end'] - window['start']} ms)"
    assert max(gaps) < 250, f"UI blocked for {max(gaps)} ms while processing"
    assert window["rendered"] - window["end"] < 1500, "showing the results took too long"


def test_settings_page_emits_new_settings(qtbot, tmp_path):
    w = MainWindow(Settings(), ProfileStore(tmp_path))
    qtbot.addWidget(w)
    got = []
    w.settings_changed.connect(got.append)
    w.settings_page.lang.setCurrentIndex(1)
    w.settings_page.theme.setCurrentIndex(1)
    w.settings_page._save()
    assert got and got[0].language == "ar" and got[0].theme == "light"
