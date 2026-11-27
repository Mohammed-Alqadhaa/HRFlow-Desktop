"""Screenshots of the Selvedge implementation from HRFlow's real window (off-screen, synthetic data only).

Dashboard · Inbox · Compare files (sources, matching) · Employee review · Monthly closing (period loom,
checks, cases) · Tools directory · a tool desk with results · Settings, each run through the layout audit.

Run:  python qa/ux/selvedge_gallery.py en|ar [light] [small | s125 | s150] [finish=<name>]
Screenshots -> docs/ux/evidence/selvedge/sv_<lang>[_light][_finish][_small|_s125|_s150]_*.png
      (HRFLOW_GALLERY_OUT writes the set elsewhere)
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
os.environ["HRFLOW_HOME"] = tempfile.mkdtemp(prefix="hrflow-selvedge-")
SCALE = {"s125": "1.25", "s150": "1.5"}.get(next((a for a in sys.argv[2:] if a in ("s125", "s150")), ""), "")
if SCALE:
    os.environ["QT_SCALE_FACTOR"] = SCALE

from PySide6.QtCore import QCoreApplication, QDate, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402
from qa.ux.layout_audit import audit  # noqa: E402
from tests.operations.helpers import write_files as write_ops_files  # noqa: E402
from tests.reconcile.helpers import AS_OF, NAME, SYSTEM, write_files  # noqa: E402

from hrflow.app.history import History  # noqa: E402
from hrflow.i18n import set_language  # noqa: E402
from hrflow.operations.store import OperationStore  # noqa: E402
from hrflow.profiles.store import ProfileStore  # noqa: E402
from hrflow.ui import motion  # noqa: E402
from hrflow.ui.components import Toast  # noqa: E402
from hrflow.ui.main_window import MainWindow  # noqa: E402
from hrflow.ui.theme import apply_theme  # noqa: E402
from hrflow.utils.settings import Settings  # noqa: E402

LANG = (sys.argv[1] if len(sys.argv) > 1 else "en").lower()
THEME = "light" if "light" in sys.argv[2:] else "dark"
FINISH = next((a.split("=", 1)[1] for a in sys.argv[2:] if a.startswith("finish=")), "selvedge")
SMALL = "small" in sys.argv[2:]
SIZE = (1280, 720) if SMALL else (1500, 920)
if SCALE:
    SIZE = (round(1920 / float(SCALE)), round(1080 / float(SCALE)))
EVID = Path(os.environ.get("HRFLOW_GALLERY_OUT") or ROOT / "docs" / "ux" / "evidence" / "selvedge")
TMP = Path(tempfile.mkdtemp(prefix="hrflow-selvedge-data-"))
SUFFIX = "_small" if SMALL else (f"_s{round(float(SCALE) * 100)}" if SCALE else "")
TAG = f"sv_{LANG}{'_light' if THEME == 'light' else ''}{'' if FINISH == 'selvedge' else '_' + FINISH}{SUFFIX}"
PROBLEMS: list[str] = []
ONLY = {a.split("=", 1)[1] for a in sys.argv[2:] if a.startswith("only=")}


def settle(n: int = 40) -> None:
    for _ in range(n):
        QCoreApplication.processEvents()
        time.sleep(0.004)


def idle(page) -> None:
    for _ in range(5000):
        settle(2)
        if not page.busy():
            return


def shot(w, name: str) -> None:
    if ONLY and name not in ONLY:
        return
    for t in w.findChildren(Toast):
        t.hide()
    settle()
    EVID.mkdir(parents=True, exist_ok=True)
    w.grab().save(str(EVID / f"{TAG}_{name}.png"))
    print("  shot", f"{TAG}_{name}.png")
    for problem in audit(w):
        print("    LAYOUT", name, "-", problem)
        PROBLEMS.append(f"{name}: {problem}")


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)  # type: ignore[method-assign]
    set_language(LANG)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if LANG == "ar" else Qt.LayoutDirection.LeftToRight)
    apply_theme(app, THEME, LANG, FINISH)
    settings = Settings(language=LANG, theme=THEME, finish=FINISH, motion="reduced", reviewer_label="QA").validate()
    motion.set_mode("reduced")  # still frames: the woven charts are drawn at rest
    w = MainWindow(settings, ProfileStore(TMP / "profiles"), History(TMP / "h.json"))
    w.operations._store = OperationStore(TMP / "state" / "ops.db")
    w.resize(*SIZE)
    w.show()
    settle()
    w.navigate("home")
    settle()
    shot(w, "dashboard_empty")

    # ---- Compare files
    files = write_files(TMP / "inputs")
    w.navigate("reconcile")
    page = w.reconcile
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(TMP / "workspace"))
    form.create_btn.click()
    for role in ("s1", "s2", "s3"):
        if role == "s3":
            page.sources.add_btn.click()
        card = page.sources.cards[role]
        card.name.setText(NAME[role] if LANG == "en" else "")
        card.name.editingFinished.emit()
        card.system.setCurrentIndex(card.system.findData(SYSTEM[role]))
        QFileDialog.getOpenFileName = staticmethod(lambda *a, r=role, **k: (str(files[r]), ""))  # type: ignore[method-assign]
        idle(page)
        page.sources.choose(role)
        idle(page)
        card.as_of.set_value(AS_OF[role])
    settle()
    shot(w, "compare_sources")
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    settle()
    page.matching.run_btn.click()
    idle(page)
    shot(w, "compare_matching")
    w.navigate("home")
    w.dashboard.refresh()
    settle()
    shot(w, "dashboard")
    w.navigate("review")
    settle()
    shot(w, "review")
    w.navigate("inbox")
    settle()
    shot(w, "inbox")

    # ---- Monthly closing
    ofiles = write_ops_files(TMP / "ops_inputs")
    w.navigate("operations")
    op_page = w.operations
    op_page.show_create()
    oform = op_page.create_host.itemAt(0).widget()
    oform.period.setDate(QDate(2026, 10, 1))
    oform.folder.setText(str(TMP / "ops_ws"))
    oform.create_btn.click()
    for role in ("current", "previous", "master"):
        QFileDialog.getOpenFileName = staticmethod(lambda *a, r=role, **k: (str(ofiles[r]), ""))  # type: ignore[method-assign]
        idle(op_page)
        op_page.files.choose(role)
        idle(op_page)
    card = op_page.files.cards["current"]
    if card.review_card is not None and card.review_card.review.needs_confirmation:
        card.review_card.confirm.setChecked(True)
    op_page.show_stage("checks")
    op_page.checks.run()
    idle(op_page)
    shot(w, "closing_checks")
    op_page.show_stage("overview")
    settle()
    shot(w, "closing")
    op_page.show_stage("resolve")
    settle()
    rc = op_page.resolve
    if rc.model.rowCount():
        rc.table.selectRow(0)
    settle()
    shot(w, "closing_cases")
    w.navigate("home")
    w.dashboard.refresh()
    settle()
    shot(w, "dashboard_closing")

    # ---- Tools
    w.navigate("tools")
    settle()
    shot(w, "tools")
    from tests.conftest import EXAMPLES

    p = w.open_task("payroll")
    slot = p.slots["current"]
    slot.add_files([str(EXAMPLES / "payroll_october.csv")])
    for _ in range(4000):
        settle(2)
        if slot.datasets and not slot.busy():
            break
    prev = p.slots.get("previous")
    if prev is not None and (EXAMPLES / "payroll_september.xlsx").exists():
        prev.add_files([str(EXAMPLES / "payroll_september.xlsx")])
        for _ in range(4000):
            settle(2)
            if prev.datasets and not prev.busy():
                break
    p.run()
    for _ in range(4000):
        settle(2)
        if p.result is not None and p._worker is None:
            break
    settle()
    shot(w, "tool_payroll")
    w.navigate("settings")
    settle()
    shot(w, "settings")
    w.close()
    print(f"layout problems: {len(PROBLEMS)}")


if __name__ == "__main__":
    main()
