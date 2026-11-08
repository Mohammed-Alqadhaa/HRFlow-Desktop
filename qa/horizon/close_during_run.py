"""Close the main window while a large task is running; the process must exit promptly and cleanly.

Run as:  python qa/horizon/close_during_run.py   (prints JSON; exit code 0 = clean exit)
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.environ["HRFLOW_HOME"] = tempfile.mkdtemp(prefix="hrflow-qa-close-")

from PySide6.QtCore import QCoreApplication, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import hrflow  # noqa: E402,F401
from hrflow.app.history import History  # noqa: E402
from hrflow.profiles.store import ProfileStore  # noqa: E402
from hrflow.ui import motion  # noqa: E402
from hrflow.ui.main_window import MainWindow  # noqa: E402
from hrflow.utils.settings import Settings  # noqa: E402

DATA = ROOT / "qa" / "horizon" / "data"
asked: list[str] = []


def main() -> int:
    app = QApplication(sys.argv[:1])
    motion.set_reduce_motion(True)

    def ask(*a, **k):
        asked.append(str(a[2]) if len(a) > 2 else "")
        return QMessageBox.StandardButton.Yes

    QMessageBox.question = staticmethod(ask)  # type: ignore[method-assign]
    w = MainWindow(Settings(reduce_motion=True), ProfileStore(), History())
    w.show()
    p = w.open_task("attendance")
    fs = p.slots["attendance"]
    fs.add_files([str(DATA / "02_attendance_punches_2026-10.xlsx")])
    while not fs.datasets:
        QCoreApplication.processEvents()
    p.options.set_values({"period_start": "2026-10-01", "period_end": "2026-10-31"})
    state: dict = {}

    def close_now() -> None:
        state["busy_when_closed"] = w.busy()
        state["t_close"] = time.perf_counter()
        w.close()
        app.quit()

    p.run()
    QTimer.singleShot(300, close_now)
    app.exec()
    state["seconds_to_quit_event_loop"] = round(time.perf_counter() - state["t_close"], 2)
    state["confirmation_asked"] = bool(asked)
    print(json.dumps(state))
    return 0


if __name__ == "__main__":
    t0 = time.perf_counter()
    code = main()
    sys.stdout.flush()
    sys.exit(code)
