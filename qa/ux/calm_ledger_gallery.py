"""Screenshots of the Calm Ledger redesign from HRFlow's real window (off-screen, synthetic data only).

Today · Compare files (source card, matching, Review card for a wage-rule difference, reason required)
· Inbox with names · Monthly closing Resolution Center · a standalone tool · Settings.

Run:  python qa/ux/calm_ledger_gallery.py en|ar [light] [small | s125 | s150]
      small = 1280x720 (a small laptop)
      s125  = a 1920x1080 screen at Windows scaling 125 % (1536x864 logical, drawn at 1.25x)
      s150  = a 1920x1080 screen at Windows scaling 150 % (1280x720 logical, drawn at 1.5x)
Screenshots -> docs/ux/evidence/calm_<lang>[_light][_small|_s125|_s150]_*.png
      (HRFLOW_GALLERY_OUT and HRFLOW_GALLERY_TAG write a set elsewhere, e.g. a before/after pair)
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
os.environ["HRFLOW_HOME"] = tempfile.mkdtemp(prefix="hrflow-calm-")
SCALE = {"s125": "1.25", "s150": "1.5"}.get(next((a for a in sys.argv[2:] if a in ("s125", "s150")), ""), "")
if SCALE:
    os.environ["QT_SCALE_FACTOR"] = SCALE  # Windows display scaling, read when the application starts

from PySide6.QtCore import QCoreApplication, QDate, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402
from qa.ux.layout_audit import audit  # noqa: E402
from tests.operations.helpers import write_files as write_ops_files  # noqa: E402
from tests.reconcile.helpers import AS_OF, NAME, SYSTEM, write_files  # noqa: E402

from hrflow.app.history import History  # noqa: E402
from hrflow.i18n import set_language  # noqa: E402
from hrflow.operations.store import OperationStore  # noqa: E402
from hrflow.profiles.store import ProfileStore  # noqa: E402
from hrflow.ui.components import Toast  # noqa: E402
from hrflow.ui.main_window import MainWindow  # noqa: E402
from hrflow.ui.theme import apply_theme  # noqa: E402
from hrflow.utils.settings import Settings  # noqa: E402

LANG = (sys.argv[1] if len(sys.argv) > 1 else "en").lower()
THEME = "light" if "light" in sys.argv[2:] else "dark"
SMALL = "small" in sys.argv[2:]
SIZE = (1280, 720) if SMALL else (1500, 920)
if SCALE:
    SIZE = (round(1920 / float(SCALE)), round(1080 / float(SCALE)))
EVID = Path(os.environ.get("HRFLOW_GALLERY_OUT") or ROOT / "docs" / "ux" / "evidence")
TMP = Path(tempfile.mkdtemp(prefix="hrflow-calm-data-"))
SUFFIX = "_small" if SMALL else (f"_s{round(float(SCALE) * 100)}" if SCALE else "")
PROBLEMS: list[str] = []
TAG = f"{os.environ.get('HRFLOW_GALLERY_TAG', 'calm')}_{LANG}{'_light' if THEME == 'light' else ''}{SUFFIX}"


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
    for t in w.findChildren(Toast):
        t.hide()
    settle()
    EVID.mkdir(parents=True, exist_ok=True)
    w.grab().save(str(EVID / f"{TAG}_{name}.png"))
    print("  shot", f"{TAG}_{name}.png")
    for problem in audit(w):  # what a person would see as cut off or cramped on this screen
        print("    LAYOUT", name, "-", problem)
        PROBLEMS.append(f"{name}: {problem}")


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)  # type: ignore[method-assign]
    set_language(LANG)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if LANG == "ar" else Qt.LayoutDirection.LeftToRight)
    apply_theme(app, THEME, LANG)
    settings = Settings(language=LANG, theme=THEME, reduce_motion=True, reviewer_label="QA")
    w = MainWindow(settings, ProfileStore(TMP / "profiles"), History(TMP / "h.json"))
    w.operations._store = OperationStore(TMP / "state" / "ops.db")
    w.resize(*SIZE)
    w.show()
    settle()

    # ---- Compare files with the Saudi preset (wage rule on)
    files = write_files(TMP / "inputs")
    w.navigate("reconcile")
    page = w.reconcile
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(TMP / "workspace"))
    form.create_btn.click()
    ctl = page.ctl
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
    page.sources.ensureWidgetVisible(page.sources.cards["s3"])
    shot(w, "sources")
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    settle()
    page.matching.run_btn.click()
    idle(page)
    shot(w, "matching")
    page.show_stage("review")
    settle()
    focus = page.review.focus
    wage = next(
        c
        for c in ctl.recon.cases_for(ctl.op)
        if c.code == "RECON_AMOUNT_RULE_MISMATCH" and c.employee_key == "000107"
    )
    page.review.show_only([wage.id])
    settle()
    shot(w, "review_wage_rule")
    d = focus.details
    d.cards["needs:s3"].radio.setChecked(True)
    settle()
    focus.save_btn.click()  # no reason yet: the message stays under the field
    settle()
    shot(w, "review_reason_required")
    d.reason.setText(
        "بانتظار تحديث الأجر في التأمينات" if LANG == "ar" else "Waiting for the GOSI wage update"
    )
    focus.save_btn.click()
    settle()
    focus.toggle_queue()
    settle()
    shot(w, "review_next_with_list")

    # ---- Inbox with names, Today with every job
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
    op_page.show_stage("resolve")
    settle()
    rc = op_page.resolve
    if rc.model.rowCount():
        rc.table.selectRow(0)
    settle()
    shot(w, "closing_review")

    w.navigate("home")
    w.dashboard.refresh()
    settle()
    shot(w, "today")

    # ---- a standalone tool and Settings
    from tests.conftest import EXAMPLES

    p = w.open_task("attendance")
    slot = p.slots["attendance"]
    slot.add_files([str(EXAMPLES / "attendance_october.xlsx")])
    for _ in range(4000):
        settle(2)
        if slot.datasets and not slot.busy():
            break
    p.run()
    for _ in range(4000):
        settle(2)
        if p.result is not None and p._worker is None:
            break
    settle()
    shot(w, "tool_results")
    w.navigate("settings")
    settle()
    shot(w, "settings")
    w.close()
    print(f"layout problems: {len(PROBLEMS)}")


if __name__ == "__main__":
    main()
