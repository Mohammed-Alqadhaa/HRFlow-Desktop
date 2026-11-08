"""Capture documentation screenshots of the real application using the synthetic examples.

Usage: python scripts/make_screenshots.py [output_dir] [--scale 1.5]
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["HRFLOW_HOME"] = tempfile.mkdtemp(prefix="hrflow-shots-")
if "--scale" in sys.argv:
    os.environ["QT_SCALE_FACTOR"] = sys.argv[sys.argv.index("--scale") + 1]

from PySide6.QtCore import QCoreApplication, QElapsedTimer, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QInputDialog  # noqa: E402

import hrflow  # noqa: E402,F401  - selects the Polars runtime first
from hrflow.i18n import set_language  # noqa: E402
from hrflow.profiles.store import ProfileStore  # noqa: E402
from hrflow.ui import motion  # noqa: E402
from hrflow.ui.export_dialog import PreExportDialog  # noqa: E402
from hrflow.ui.main_window import MainWindow  # noqa: E402
from hrflow.ui.theme import apply_theme  # noqa: E402
from hrflow.utils.settings import Settings  # noqa: E402

EX = ROOT / "examples"
args = [a for a in sys.argv[1:] if not a.startswith("--") and a != os.environ.get("QT_SCALE_FACTOR")]
OUT = Path(args[0]) if args else ROOT / "docs" / "screenshots"


def wait(cond=lambda: True, ms: int = 60000) -> None:
    t = QElapsedTimer()
    t.start()
    while not cond():
        QCoreApplication.processEvents()
        if t.elapsed() > ms:
            raise TimeoutError
    for _ in range(40):
        QCoreApplication.processEvents()


def window(app: QApplication, lang: str, theme: str, size: tuple[int, int] = (1440, 900)) -> MainWindow:
    set_language(lang)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang == "ar" else Qt.LayoutDirection.LeftToRight)
    apply_theme(app, theme, lang)
    w = MainWindow(Settings(language=lang, theme=theme, reduce_motion=True), ProfileStore())
    w.resize(*size)
    w.show()
    wait()
    return w


def load(w: MainWindow, task: str, slot: str, *files: Path):
    p = w.open_task(task)
    fs = p.slots[slot]
    fs.add_files([str(f) for f in files])
    wait(lambda: bool(fs.datasets) and not fs.busy())
    return p


def run(p) -> None:
    p.run()
    wait(lambda: p.result is not None)
    for _ in range(80):  # let the completion notification fade
        QCoreApplication.processEvents()


def shot(widget, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wait()
    widget.grab().save(str(OUT / name))
    print("saved", name)


def hide_toasts(w) -> None:
    from hrflow.ui.components import Toast

    for t in w.findChildren(Toast):
        t.hide()


def populate(app: QApplication) -> None:
    """Create real recent work and a saved workflow so the dashboard shows data."""
    w = window(app, "en", "dark")
    p = load(w, "clean", "data", EX / "employees_master.xlsx")
    run(p)
    p = load(w, "contracts", "data", EX / "employees_master.xlsx")
    p.options.set_values({"reference_date": "2026-10-31"})
    run(p)
    p = load(w, "payroll", "current", EX / "payroll_october.csv")
    load(w, "payroll", "previous", EX / "payroll_september.xlsx")
    QInputDialog.getText = staticmethod(lambda *a, **k: ("Monthly payroll check", True))  # type: ignore[method-assign]
    p.save_profile()
    run(p)
    w.close()


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    motion.set_reduce_motion(True)
    scale = os.environ.get("QT_SCALE_FACTOR")
    if scale:
        w = window(app, "en", "dark", (1280, 720))
        p = load(w, "clean", "data", EX / "employees_master.xlsx")
        run(p)
        hide_toasts(w)
        shot(w, f"scale_{scale}_clean.png")
        w.navigate("home")
        w.dashboard.refresh()
        shot(w, f"scale_{scale}_home.png")
        return

    # first run: no history yet (welcome, task shortcuts, how it works)
    w = window(app, "en", "dark")
    shot(w, "00_first_run_dark_en.png")
    w.close()
    w = window(app, "ar", "light", (1366, 768))
    shot(w, "00_first_run_light_ar_1366.png")
    w.close()

    populate(app)
    w = window(app, "en", "dark", (1920, 1080))
    w.dashboard.refresh()
    shot(w, "17_dashboard_dark_en_1920.png")
    w.close()
    w = window(app, "en", "dark")
    w.dashboard.refresh()
    shot(w, "01_dashboard_dark_en.png")
    p = load(w, "clean", "data", EX / "employees_master.xlsx")
    shot(w, "02_workspace_import_en.png")
    run(p)
    hide_toasts(w)
    shot(w, "03_issues_filters_en.png")
    p.chips.select("sev:error")
    p.issues_view.selectRow(0)
    wait()
    shot(w, "04_inspector_en.png")
    p.set_inspector(False)
    p.chips.select("all")
    p.views.set_current("results", emit=True)
    shot(w, "05_cleaned_results_en.png")
    dlg = PreExportDialog(p.result, Settings())
    dlg.resize(760, 800)
    dlg.show()
    shot(dlg, "06_pre_export_review_en.png")
    dlg.close()
    a = load(w, "attendance", "attendance", EX / "attendance_october.xlsx")
    load(w, "attendance", "leave", EX / "leave_records.xlsx")
    a.options.set_values({"period_start": "2026-10-01", "period_end": "2026-10-31"})
    run(a)
    a.views.set_current("data", emit=True)
    a.chips.select("rows:issues")
    hide_toasts(w)
    shot(w, "07_attendance_highlights_en.png")
    c = load(w, "compare", "old", EX / "payroll_september.xlsx")
    load(w, "compare", "new", EX / "payroll_october.csv")
    run(c)
    hide_toasts(w)
    shot(w, "08_compare_en.png")
    m = w.open_task("merge")
    m.slots["files"].add_files([str(EX / "branch_riyadh.xlsx"), str(EX / "branch_jeddah.xlsx")])
    wait(lambda: len(m.slots["files"].datasets) == 2)
    shot(w, "09_merge_alignment_en.png")
    w.open_palette()
    shot(w, "10_command_palette_en.png")
    w.command_palette.hide()
    w.close()

    w = window(app, "ar", "dark")
    w.dashboard.refresh()
    shot(w, "11_dashboard_dark_ar.png")
    p = load(w, "payroll", "current", EX / "payroll_october.csv")
    load(w, "payroll", "previous", EX / "payroll_september.xlsx")
    run(p)
    hide_toasts(w)
    shot(w, "12_payroll_ar.png")
    w.close()

    w = window(app, "ar", "light", (1366, 768))
    a = load(w, "attendance", "attendance", EX / "attendance_daily.csv")
    run(a)
    hide_toasts(w)
    shot(w, "13_attendance_light_ar_1366.png")
    w.close()

    w = window(app, "en", "light", (1366, 768))
    w.dashboard.refresh()
    shot(w, "14_dashboard_light_en_1366.png")
    p = load(w, "contracts", "data", EX / "employees_master.xlsx")
    p.options.set_values({"reference_date": "2026-10-31"})
    run(p)
    p.views.set_current("results", emit=True)
    hide_toasts(w)
    shot(w, "15_contracts_light_en_1366.png")
    w.open_settings()
    shot(w, "16_settings_light_en.png")
    w.close()


if __name__ == "__main__":
    main()
