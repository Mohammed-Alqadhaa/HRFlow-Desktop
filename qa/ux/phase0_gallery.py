"""Screenshots of the Phase 0 trust fixes in HRFlow's real window (off-screen, synthetic data).

Builds the real ``MainWindow`` with a temporary HRFLOW_HOME, creates a reconciliation of the small
synthetic files used by the tests, and captures each fix of the hands-on UX review:

  month field in the interface language (D-20) · calendar with weekday names (D-12) · typed date (D-13)
  confirmed mapping changed -> notice with Undo (D-01) · reason required -> message under the field (UX-04)
  "Save and go to next" after "keep open" -> next employee (D-02) · Arabic dialog buttons (D-22)

Run:  python qa/ux/phase0_gallery.py en|ar [light]      Screenshots -> docs/ux/evidence/phase0_<lang>_*.png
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
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
os.environ["HRFLOW_HOME"] = tempfile.mkdtemp(prefix="hrflow-phase0-")

from PySide6.QtCore import QCoreApplication, QDate, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402
from tests.reconcile.helpers import AS_OF, SYSTEM, write_files  # noqa: E402

from hrflow.app.history import History  # noqa: E402
from hrflow.core.errors import EncodingConfirmationRequired  # noqa: E402
from hrflow.i18n import set_language  # noqa: E402
from hrflow.operations.store import OperationStore  # noqa: E402
from hrflow.profiles.store import ProfileStore  # noqa: E402
from hrflow.ui.components import Toast  # noqa: E402
from hrflow.ui.main_window import MainWindow  # noqa: E402
from hrflow.ui.theme import apply_theme  # noqa: E402
from hrflow.ui.widgets import EncodingDialog  # noqa: E402
from hrflow.utils.settings import Settings  # noqa: E402

LANG = (sys.argv[1] if len(sys.argv) > 1 else "en").lower()
THEME = "light" if "light" in sys.argv[2:] else "dark"
EVID = ROOT / "docs" / "ux" / "evidence"
TMP = Path(tempfile.mkdtemp(prefix="hrflow-phase0-data-"))
FACTS: dict = {"lang": LANG, "theme": THEME, "shots": []}


def settle(n: int = 40) -> None:
    for _ in range(n):
        QCoreApplication.processEvents()
        time.sleep(0.005)


def idle(page) -> None:
    for _ in range(4000):
        settle(2)
        if not page.busy():
            return


def shot(widget, name: str, keep_toasts: bool = False) -> None:
    EVID.mkdir(parents=True, exist_ok=True)
    if not keep_toasts:
        for t in widget.window().findChildren(Toast):
            t.hide()
    settle()
    fname = f"phase0_{LANG}{'_light' if THEME == 'light' else ''}_{name}.png"
    widget.grab().save(str(EVID / fname))
    FACTS["shots"].append(fname)
    print("  shot", fname)


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)  # type: ignore[method-assign]
    set_language(LANG)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if LANG == "ar" else Qt.LayoutDirection.LeftToRight)
    apply_theme(app, THEME, LANG)
    settings = Settings(language=LANG, theme=THEME, reduce_motion=True, reviewer_label="QA")
    w = MainWindow(settings, ProfileStore(TMP / "profiles"), History(TMP / "h.json"))
    w.operations._store = OperationStore(TMP / "state" / "ops.db")
    w.resize(1500, 920)
    w.show()
    settle()
    files = write_files(TMP / "inputs")

    # D-20: the month by its name
    w.navigate("reconcile")
    page = w.reconcile
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(TMP / "workspace"))
    settle()
    shot(form, "create_form_month")
    FACTS["month_text"] = form.period.month.currentText()
    form.create_btn.click()
    ctl = page.ctl
    for role in ("s1", "s2", "s3"):
        if role == "s3":
            page.sources.add_btn.click()
        card = page.sources.cards[role]
        card.system.setCurrentIndex(card.system.findData(SYSTEM[role]))
        QFileDialog.getOpenFileName = staticmethod(lambda *a, r=role, **k: (str(files[r]), ""))  # type: ignore[method-assign]
        idle(page)
        page.sources.choose(role)
        idle(page)
        card.as_of.set_value(AS_OF[role])
    settle()

    # D-12, D-13: typed date and a readable calendar
    card = page.sources.cards["s1"]
    card.as_of.edit.text.setText("31/10/2026")
    card.as_of.edit.text.editingFinished.emit()
    card.as_of.edit._open()
    settle()
    menu = card.as_of.edit._menu
    if menu is not None:
        shot(menu, "calendar")
        menu.close()
    FACTS["typed_date"] = card.as_of.value()

    # D-01: a confirmed mapping that changes is announced, with Undo
    card.confirm.setChecked(True)
    settle()
    before = dict(ctl.recon.spec(ctl.op.id, "s1").fields)
    _key, combo = next(
        (k, c) for k, c in card.field_map.widgets.items() if not before.get(k) and c.count() > 1
    )
    combo.setCurrentIndex(1)
    settle()
    page.sources.ensureWidgetVisible(card.change_notice)
    settle()
    shot(card, "mapping_changed_notice")
    FACTS["notice"] = card.change_notice.text.text()
    card.change_notice.action.click()
    settle()
    FACTS["undo_restored"] = dict(ctl.recon.spec(ctl.op.id, "s1").fields) == before

    # UX-04 and D-02 in Review
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.run_btn.click()
    idle(page)
    page.show_stage("review")
    settle()
    focus = page.review.focus
    pay = next(c for c in ctl.recon.cases_for(ctl.op) if c.code == "RECON_AMOUNT_MISMATCH")
    page.review.show_only([pay.id])
    d = focus.details
    d.cards["right:s2"].radio.setChecked(True)
    settle()
    focus.save_btn.click()  # no reason yet
    settle()
    shot(w, "review_reason_required")
    FACTS["reason_message_visible"] = d.reason_msg.isVisible()
    page.review.show_only(
        [next(c.id for c in ctl.recon.cases_for(ctl.op) if c.code != "RECON_AMOUNT_MISMATCH")]
    )
    d = focus.details
    first = d.case.id
    d.cards["ask"].radio.setChecked(True)
    d.reason.setText("بانتظار رد فريق الرواتب" if LANG == "ar" else "Waiting for the payroll team")
    focus.save_btn.click()
    settle()
    shot(w, "review_after_keep_open", keep_toasts=True)
    FACTS["moved_on"] = focus.details.case is not None and focus.details.case.id != first

    # D-22: dialog buttons in the interface language
    exc = EncodingConfirmationRequired(
        str(TMP / "staff_windows1256.csv"),
        {"cp1256": "الرقم,الاسم\n000001,أحمد الشهري", "latin-1": "Ç???,Ç????"},
        "cp1256",
    )
    dlg = EncodingDialog(exc, w)
    dlg.show()
    settle()
    shot(dlg, "encoding_dialog_buttons")
    dlg.close()

    out = ROOT / "docs" / "ux" / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"phase0_gallery_{LANG}{'_light' if THEME == 'light' else ''}.json").write_text(
        json.dumps(FACTS, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in FACTS.items() if k != "shots"}, ensure_ascii=False))
    w.close()


if __name__ == "__main__":
    main()
