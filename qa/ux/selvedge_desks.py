"""Screenshots of all twelve tool desks from HRFlow's real window, after real runs on synthetic files.

Run:  python qa/ux/selvedge_desks.py en|ar [light] [row=N] [only=payroll,leave]
Each desk is fed through its own file cards and options (tests/ui/desk_plan.py), run, and shot with
its result table and plate; ``row=N`` selects that result row first. Output: HRFLOW_GALLERY_OUT or
docs/ux/evidence/selvedge. The layout audit runs on every desk.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from layout_audit import audit  # noqa: E402
from PySide6.QtCore import QCoreApplication, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from tests.conftest import EXAMPLES  # noqa: E402
from tests.ui.desk_plan import DESKS, feed  # noqa: E402

from hrflow.i18n import set_language  # noqa: E402

LANG = (sys.argv[1] if len(sys.argv) > 1 else "en").lower()
THEME = "light" if "light" in sys.argv[2:] else "dark"
ROW = next((int(a.split("=", 1)[1]) for a in sys.argv[2:] if a.startswith("row=")), 0)
ONLY = {x for a in sys.argv[2:] if a.startswith("only=") for x in a.split("=", 1)[1].split(",")}
EVID = Path(os.environ.get("HRFLOW_GALLERY_OUT") or ROOT / "docs" / "ux" / "evidence" / "selvedge")
TAG = f"sv_{LANG}{'_light' if THEME == 'light' else ''}"


def settle(n: int = 40) -> None:
    for _ in range(n):
        QCoreApplication.processEvents()
        time.sleep(0.004)


def wait(pred, limit: float = 90.0) -> None:
    end = time.monotonic() + limit
    while time.monotonic() < end:
        settle(2)
        if pred():
            return
    raise TimeoutError("desk did not settle")


def main() -> None:
    import tempfile

    os.environ["HRFLOW_HOME"] = tempfile.mkdtemp(prefix="hrflow-desks-")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    set_language(LANG)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if LANG == "ar" else Qt.LayoutDirection.LeftToRight)
    from hrflow.app.history import History
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.main_window import MainWindow
    from hrflow.ui.theme import apply_theme
    from hrflow.utils.settings import Settings

    home = Path(os.environ["HRFLOW_HOME"])
    settings = Settings(language=LANG, theme=THEME, motion="reduced").validate()
    apply_theme(app, THEME, LANG, settings.finish)
    w = MainWindow(settings, ProfileStore(home / "profiles"), History(home / "h.json"))
    w.resize(1500, 920)
    w.show()
    settle()
    problems = 0
    EVID.mkdir(parents=True, exist_ok=True)
    for tid in DESKS:
        if ONLY and tid not in ONLY:
            continue
        p = w.open_task(tid)
        feed(p, EXAMPLES, wait)
        p.run()
        wait(lambda p=p: p.result is not None and p._worker is None)
        settle(60)
        if ROW and p.view == "results" and p.output_model.rowCount() > ROW:
            p.output_view.selectRow(ROW)
        settle(80)
        name = f"{TAG}_desk_{tid}{f'_row{ROW}' if ROW else ''}.png"
        w.grab().save(str(EVID / name))
        print("  shot", name, "| view:", p.view, "| plate:", p.plate.title.text())
        for problem in audit(w):
            print("    LAYOUT", tid, "-", problem)
            problems += 1
    w.close()
    print(f"layout problems: {problems}")


if __name__ == "__main__":
    main()
