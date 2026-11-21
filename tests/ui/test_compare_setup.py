"""Compare Files setup of the Calm Ledger redesign (WP3), through the real window.

One way in, the usual Saudi rule on by default, the source card in reading order with the confirmation in
view, the type of a file guessed from its headers, and the technical matching options folded.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QFrame, QMessageBox

from hrflow.i18n import set_language
from hrflow.operations.store import OperationStore
from hrflow.reconcile.mapping import guess_system
from hrflow.ui import motion
from hrflow.ui.recon_match import WAGE_RULE

pytestmark = pytest.mark.timeout(240)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    motion.set_reduce_motion(True)
    yield
    motion.set_reduce_motion(False)
    set_language("en")
    app = QApplication.instance()
    if app is not None:
        app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def _window(qtbot, tmp_path):
    from tests.ui.test_reconcile_ui import _window as window

    return window(qtbot, tmp_path, OperationStore(tmp_path / "state" / "ops.db"))


def test_guess_the_kind_of_file_from_its_headers() -> None:
    assert (
        guess_system(["Employee ID", "ID Number", "Registered Wage", "Subscription Status"])
        == "social_insurance"
    )
    assert guess_system(["Emp No", "Basic", "Housing", "Net Pay"]) == "payroll"
    assert guess_system(["Employee ID", "Hire Date", "Department", "Job Title"]) == "hr_master"
    assert guess_system(["الرقم الوظيفي", "تاريخ التعيين", "الإدارة"]) == "hr_master"
    assert guess_system(["A", "B"]) is None


def test_empty_list_has_one_way_in_and_today_opens_the_form(qtbot, tmp_path) -> None:
    w = _window(qtbot, tmp_path)
    w.navigate("reconcile")
    page = w.reconcile
    QApplication.processEvents()
    empties = [f for f in page.findChildren(QFrame) if f.property("empty_card") and f.isVisibleTo(page)]
    assert len(empties) == 1 and not page.new_btn.isVisibleTo(page)  # one "new" button, not two
    empties[0].action.click()
    QApplication.processEvents()
    assert page.create_host.count() == 1 and not empties[0].isVisibleTo(page)
    # from Today, "Compare files" opens the form directly
    w.navigate("home")
    page.create_host.itemAt(0).widget().cancelled.emit()
    w.dashboard.compare_btn.clicked.emit()
    QApplication.processEvents()
    assert w.current == "reconcile" and page.create_host.count() == 1
    w.close()


def test_new_comparison_uses_the_saudi_rule_unless_unticked(qtbot, tmp_path) -> None:
    w = _window(qtbot, tmp_path)
    w.navigate("reconcile")
    page = w.reconcile
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    assert form.saudi.isChecked()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(tmp_path / "ws"))
    form.create_btn.click()
    op = page.ctl.op
    assert WAGE_RULE in page.ctl.recon.options(op)["amount_rules"]
    page.show_stage("matching")
    m = page.matching
    assert m.wage_rule.isChecked() and m.wage_rule.isVisibleTo(m)
    assert not m.advanced.is_expanded()  # the technical options are folded
    w.close()


def test_source_card_reads_in_order_and_keeps_the_confirmation_in_view(qtbot, tmp_path, monkeypatch) -> None:
    from tests.reconcile.helpers import write_files

    files = write_files(tmp_path / "inputs")
    w = _window(qtbot, tmp_path)
    w.navigate("reconcile")
    page = w.reconcile
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(tmp_path / "ws"))
    form.create_btn.click()
    card = page.sources.cards["s2"]
    assert card.choose_btn.property("variant") == "primary"
    assert (
        not card.facts_exp.is_expanded()
    )  # holder, coverage, export date: set from the type, open on request
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(files["s3"]), ""))
    qtbot.waitUntil(lambda: not page.busy(), timeout=60000)
    page.sources.choose("s2")  # the insurance export, type not chosen
    qtbot.waitUntil(lambda: "s2" in page.ctl.datasets and not page.busy(), timeout=60000)
    QApplication.processEvents()
    spec = page.ctl.recon.spec(page.ctl.op.id, "s2")
    assert spec.system == "social_insurance"  # guessed from the headers
    assert not card.map_exp.is_expanded()  # the column editor does not open by itself
    assert card.confirm.isVisibleTo(card)  # the confirmation is in view without opening anything
    assert card.choose_btn.property("variant") == "ghost"  # replacing is not the main action
    w.close()
