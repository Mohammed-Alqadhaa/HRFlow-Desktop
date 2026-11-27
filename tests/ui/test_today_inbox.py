"""Today, the Inbox and names of the Calm Ledger redesign (WP5).

Names: the owner approved keeping the names of matched employees locally. Only employees that appear in a
case and are tied to an employee number are kept, never a row without one; they are removed with the
operation, can be switched off and cleared, and search finds them.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFrame, QMessageBox

from hrflow.i18n import set_language, tr
from hrflow.operations.names import collect
from hrflow.operations.store import OperationStore
from hrflow.ui import motion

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


def _matched(qtbot, tmp_path, monkeypatch, remember: bool = True):
    from tests.ui.test_reconcile_ui import _setup

    w, page, ctl, _files = _setup(qtbot, tmp_path, monkeypatch)
    w.settings.remember_names = remember
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.run_btn.click()
    qtbot.waitUntil(lambda: not page.busy(), timeout=60000)
    return w, page, ctl


def test_collect_keeps_only_employees_in_cases_with_a_number(tmp_path) -> None:
    from tests.reconcile.helpers import make_recon

    svc, op, ds = make_recon(tmp_path)
    mappings = {r: svc.store.mapping(op.id, r) for r in ds}
    names = collect({"000102", "000104", ""}, ds, mappings)
    assert names == {"000102": "Omar Saleh", "000104": "Yousef Amin"}  # only the keys asked for


def test_names_are_kept_shown_searched_and_forgotten(qtbot, tmp_path, monkeypatch) -> None:
    w, _page, ctl = _matched(qtbot, tmp_path, monkeypatch)
    store: OperationStore = ctl.store
    kept = store.names(ctl.op.id)
    keys = {c.employee_key for c in store.cases(ctl.op.id) if c.employee_key}
    assert kept and set(kept) <= keys  # nobody outside the cases
    assert kept.get("000102") == "Omar Saleh"
    # the Inbox shows and finds people by name
    w.navigate("inbox")
    QApplication.processEvents()
    inbox = w.inbox
    assert inbox.filters_box.isVisibleTo(inbox)  # search in view
    from hrflow.ui.inbox_page import COLS as _COLS
    from hrflow.ui.ledger import SUB_ROLE

    col = _COLS.index("employee")
    shown = [
        (inbox.model.data(inbox.model.index(i, col)), inbox.model.data(inbox.model.index(i, col), SUB_ROLE))
        for i in range(inbox.model.rowCount())
    ]
    assert ("Omar Saleh", "000102") in shown  # the name, with the number on the line under it
    inbox.search.setText("Omar")
    inbox.reload()
    assert inbox.model.rowCount() >= 1 and all(r["employee_key"] == "000102" for r in inbox.model.rows)
    # one operation only: its name is not repeated on every row
    from hrflow.ui.inbox_page import COLS

    assert inbox.table.isColumnHidden(COLS.index("operation"))
    # Settings > Privacy: switched off, the names are forgotten
    w.settings.remember_names = False
    ctl.refresh_names()
    assert store.names(ctl.op.id) == {}
    # and deleting an operation removes them as well
    w.settings.remember_names = True
    ctl.refresh_names()
    assert store.names(ctl.op.id)
    store.delete_operation(ctl.op.id)
    assert store.conn.execute("SELECT COUNT(*) FROM employee_names").fetchone()[0] == 0
    w.close()


def test_search_typed_just_before_closing_is_dropped(qtbot, tmp_path, monkeypatch) -> None:
    # CI run 46036092407: the 220 ms search delay fired after the window had closed the store
    w, _page, _ctl = _matched(qtbot, tmp_path, monkeypatch)
    w.navigate("inbox")
    QApplication.processEvents()
    w.inbox.search.setText("Omar")
    assert w.inbox._timer.isActive()
    w.close()
    assert not w.inbox._timer.isActive()
    qtbot.wait(400)  # longer than the delay: an exception here fails the test


def test_back_to_the_inbox_after_opening_a_case(qtbot, tmp_path, monkeypatch) -> None:
    w, _page, _ctl = _matched(qtbot, tmp_path, monkeypatch)
    w.navigate("inbox")
    QApplication.processEvents()
    r = w.inbox.model.rows[0]
    w.inbox.open_case.emit(r["operation_id"], r["op_kind"], r["id"])
    QApplication.processEvents()
    assert w.current == "reconcile" and w.back_bar.isVisibleTo(w)
    w.back_btn.click()
    assert w.current == "inbox" and not w.back_bar.isVisibleTo(w)
    w.close()


def test_today_lists_every_job_with_one_main_button(qtbot, tmp_path, monkeypatch) -> None:
    w, _page, ctl = _matched(qtbot, tmp_path, monkeypatch)
    # a second job: a monthly closing
    from hrflow.operations.model import OperationKind

    ctl.store.create_operation("Payroll — October", OperationKind.PAYROLL, "2026-10", "2026-10-01", "2026-10-31",
                               str(tmp_path / "w2"), {}, "Tester")  # fmt: skip
    w.navigate("home")
    w.dashboard.refresh()
    QApplication.processEvents()
    cards = [f for f in w.dashboard.findChildren(QFrame) if f.property("job_card")]
    assert len(cards) == 2  # the comparison does not disappear when another job starts
    from hrflow.ui.guards import RingButton

    primaries = [
        b
        for b in w.dashboard.findChildren(RingButton)
        if b.property("dash_action") in ("continue", "continue_other") and b.property("variant") == "primary"
    ]
    assert len(primaries) == 1  # the header's next step; the job rows are plain
    assert w.dashboard.title_label.text() == w.dashboard.summary.op.name  # the job in hand names the page
    w.close()


def test_inbox_groups_cases_by_kind_under_headings(qtbot) -> None:
    from hrflow.ui.inbox_page import InboxModel
    from hrflow.ui.ledger import HEAD_ROLE, TONE_ROLE

    m = InboxModel()
    rows = [
        {"id": "p1", "op_kind": "payroll"},
        {"id": "a1", "op_kind": "attendance"},
        {"id": "p2", "op_kind": "payroll"},
    ]
    m.set_rows(rows)
    # two kinds: a heading per kind, each kind keeping the store's order
    assert [r["id"] for r in m.rows] == ["p1", "p2", "a1"]
    assert m.heads() == [0, 3] and m.rowCount() == 5
    head = m.index(0, 0)
    assert m.data(head, HEAD_ROLE) is True and m.data(head, TONE_ROLE) == "iris"
    assert m.data(head) == tr("inbox.group", kind=tr("inbox.kind.payroll"), n="2")
    assert m.data(m.index(3, 0), TONE_ROLE) == "gold"
    assert not (m.flags(head) & Qt.ItemFlag.ItemIsSelectable)  # a heading is never selected
    assert m.case_row(0) is None and m.case_row(1) == 0 and m.case_row(4) == 2
    assert m.view_row(2) == 4
    # one kind: no headings, the rows as they came
    m.set_rows([{"id": "p1", "op_kind": "payroll"}, {"id": "p2", "op_kind": "payroll"}])
    assert m.heads() == [] and m.rowCount() == 2 and m.case_row(1) == 1
