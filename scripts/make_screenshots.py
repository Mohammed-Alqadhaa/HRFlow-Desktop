"""Capture documentation screenshots of the real application using the synthetic examples."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("HRFLOW_HOME", tempfile.mkdtemp(prefix="hrflow-shots-"))

from PySide6.QtCore import QCoreApplication, QElapsedTimer, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import hrflow  # noqa: E402,F401  - selects the Polars runtime first
from hrflow.i18n import set_language  # noqa: E402
from hrflow.profiles.store import ProfileStore  # noqa: E402
from hrflow.ui.export_dialog import PreExportDialog  # noqa: E402
from hrflow.ui.main_window import MainWindow  # noqa: E402
from hrflow.ui.theme import apply_theme  # noqa: E402
from hrflow.utils.settings import Settings  # noqa: E402

EX = ROOT / "examples"
OUT = ROOT / "docs" / "screenshots"


def wait(cond, ms: int = 60000) -> None:
    t = QElapsedTimer()
    t.start()
    while not cond():
        QCoreApplication.processEvents()
        if t.elapsed() > ms:
            raise TimeoutError
    for _ in range(20):
        QCoreApplication.processEvents()


def window(app: QApplication, lang: str, theme: str) -> MainWindow:
    set_language(lang)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang == "ar" else Qt.LayoutDirection.LeftToRight)
    apply_theme(app, theme)
    w = MainWindow(Settings(language=lang, theme=theme), ProfileStore())
    w.resize(1440, 900)
    w.show()
    wait(lambda: True)
    return w


def load(w: MainWindow, task: str, slot: str, *files: Path):
    p = w.task_panels[task]
    fs = p.slots[slot]
    fs.add_files([str(f) for f in files])
    wait(lambda: bool(fs.datasets) and not fs.busy())
    return p


def run(p) -> None:
    p.run()
    wait(lambda: p.result is not None)


def shot(widget, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wait(lambda: True)
    widget.grab().save(str(OUT / name))
    print("saved", name)


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv[:1])

    w = window(app, "en", "dark")
    shot(w, "01_home_dark_en.png")
    w.navigate_to("nav.cleaner")
    p = load(w, "clean", "data", EX / "employees_master.xlsx")
    shot(w, "02_cleaner_import_mapping_en.png")
    run(p)
    shot(w, "03_cleaner_results_en.png")
    p.results.tabs.setCurrentIndex(1)
    shot(w, "04_cleaner_before_after_en.png")
    dlg = PreExportDialog(p.result, Settings())
    dlg.resize(760, 760)
    dlg.show()
    shot(dlg, "05_pre_export_review_en.png")
    dlg.close()

    w.navigate_to("nav.attendance")
    p = load(w, "attendance", "attendance", EX / "attendance_october.xlsx")
    load(w, "attendance", "leave", EX / "leave_records.xlsx")
    p.options.set_values({"period_start": "2026-10-01", "period_end": "2026-10-31"})
    run(p)
    shot(w, "06_attendance_results_en.png")

    w.navigate_to("nav.comparison")
    p = load(w, "compare", "old", EX / "payroll_september.xlsx")
    load(w, "compare", "new", EX / "payroll_october.csv")
    run(p)
    p.results.tabs.setCurrentIndex(1)
    shot(w, "07_compare_changes_en.png")

    w.navigate_to("nav.merger")
    p = w.task_panels["merge"]
    p.slots["files"].add_files([str(EX / "branch_riyadh.xlsx"), str(EX / "branch_jeddah.xlsx")])
    wait(lambda: len(p.slots["files"].datasets) == 2)
    shot(w, "08_merger_alignment_en.png")
    w.close()

    w = window(app, "ar", "dark")
    shot(w, "09_home_dark_ar.png")
    w.navigate_to("nav.payroll")
    p = load(w, "payroll", "current", EX / "payroll_october.csv")
    load(w, "payroll", "previous", EX / "payroll_september.xlsx")
    load(w, "payroll", "overtime", EX / "approved_overtime.xlsx")
    run(p)
    shot(w, "10_payroll_results_ar.png")
    w.close()

    w = window(app, "en", "light")
    w.navigate_to("nav.expiration")
    p = load(w, "contracts", "data", EX / "employees_master.xlsx")
    p.options.set_values({"reference_date": "2026-10-31"})
    run(p)
    p.results.tabs.setCurrentIndex(1)
    shot(w, "11_contracts_light_en.png")
    w.navigate_to("nav.settings")
    shot(w, "12_settings_light_en.png")
    w.close()


if __name__ == "__main__":
    main()
