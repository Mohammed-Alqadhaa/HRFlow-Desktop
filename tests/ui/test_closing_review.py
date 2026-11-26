"""Monthly closing checks and Resolution Center of the Calm Ledger redesign (WP4), through the real window."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QPushButton

from hrflow.i18n import set_language, tr
from hrflow.operations.store import OperationStore
from hrflow.ui.components import Badge
from hrflow.utils.text import ltr

pytestmark = pytest.mark.timeout(240)


@pytest.fixture(autouse=True)
def _english():
    set_language("en")
    yield
    set_language("en")


def _closing(qtbot, tmp_path, monkeypatch):
    from tests.operations.helpers import write_files
    from tests.ui.test_operations_ui import _idle, _window

    files = write_files(tmp_path / "inputs")
    store = OperationStore(tmp_path / "state" / "ops.db")
    w = _window(qtbot, tmp_path, store)
    w.navigate("operations")
    page = w.operations
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(tmp_path / "workspace"))
    form.create_btn.click()
    for role in ("current", "previous", "master"):
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, r=role, **k: (str(files[r]), ""))
        _idle(qtbot, page)
        page.files.choose(role)
        _idle(qtbot, page)
    card = page.files.cards["current"]
    if card.review_card is not None and card.review_card.review.needs_confirmation:
        card.review_card.confirm.setChecked(True)
    page.show_stage("checks")
    page.checks.run()
    _idle(qtbot, page)
    return w, page, store


def test_numbers_and_ids_read_left_to_right_in_arabic_cells() -> None:
    assert ltr("-1250.00") == "‎-1250.00‎"
    assert ltr("-79").strip("‎") == "-79"
    assert ltr("") == "" and ltr("Basic Salary") == "Basic Salary"


def test_checks_tags_are_tags_not_bars(qtbot, tmp_path, monkeypatch) -> None:
    w, page, store = _closing(qtbot, tmp_path, monkeypatch)
    QApplication.processEvents()
    badges = [b for b in page.checks.result_card.findChildren(Badge) if b.text() == tr("ops.res.critical")]
    assert badges
    assert all(b.width() <= b.sizeHint().width() + 4 for b in badges)  # the width of its words
    run = store.last_run(page.ctl.op.id, page.ctl.service.task(page.ctl.op))
    cases = [c for c in page.ctl.service.cases_for(page.ctl.op) if str(c.state) != "closed"]
    notes = [
        lab for lab in page.checks.result_card.findChildren(QLabel) if lab.property("results_cases_note")
    ]
    assert bool(notes) == (run.findings != len(cases))
    w.close()


def test_checks_have_one_main_button(qtbot, tmp_path, monkeypatch) -> None:
    w, page, _store = _closing(qtbot, tmp_path, monkeypatch)
    QApplication.processEvents()

    def primary() -> list[str]:
        buttons = page.checks.findChildren(QPushButton)
        return [
            b.text() for b in buttons if b.property("variant") == "primary" and b.isVisibleTo(page.checks)
        ]

    # after a current run the way on is to the review; Run again is a plain button
    assert primary() == [tr("ops.go.resolve")]
    page.ctl.service.run_is_current = lambda *a, **k: False  # an input changed after the run
    page.checks.refresh()
    QApplication.processEvents()
    assert primary() == [tr("ops.chk.run")]
    w.close()


def test_resolution_center_puts_the_decision_first_and_names_people(qtbot, tmp_path, monkeypatch) -> None:
    from tests.ui.test_operations_ui import _select

    w, page, _store = _closing(qtbot, tmp_path, monkeypatch)
    page.show_stage("resolve")
    rc = page.resolve
    QApplication.processEvents()
    cols = rc.model.COLS
    assert rc.table.isColumnHidden(cols.index("case"))  # the case reference is not a column in view
    change = next(c for c in page.ctl.service.cases_for(page.ctl.op) if c.code == "PAYROLL_UNEXPECTED_CHANGE")
    _select(page, change.id)
    d = rc.details
    QApplication.processEvents()
    propose = next(b for b in d.findChildren(QPushButton) if b.property("ops_action") == "propose_correction")
    facts_y = min(
        lab.mapTo(d.host, lab.rect().topLeft()).y()
        for lab in d.findChildren(QLabel)
        if lab.text() == tr("ops.res.employee")
    )
    assert propose.mapTo(d.host, propose.rect().topLeft()).y() < facts_y  # decision before the facts
    # the name read from the loaded master file is shown next to the employee number
    from PySide6.QtCore import Qt

    names = rc.model.names
    assert names.get(change.employee_key)
    row = next(i for i in range(rc.model.rowCount()) if rc.model.case(i).id == change.id)
    shown = rc.model.data(rc.model.index(row, cols.index("employee")), Qt.ItemDataRole.DisplayRole)
    assert shown == f"{names[change.employee_key]} · {change.employee_key}"
    # the same words as the Review screen
    assert tr("ops.act.review") == tr("focus.opt.ask")
    assert not rc.introduced.isVisibleTo(rc) or "cat.introduced" in {
        c.category for c in page.ctl.service.cases_for(page.ctl.op) if c.outstanding
    }
    w.close()
