"""Settings of the Calm Ledger redesign (WP8): choices in one click, text size, names privacy."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QMessageBox

from hrflow.i18n import set_language
from hrflow.operations.store import OperationStore
from hrflow.ui import theme
from hrflow.ui.components import ChoiceRow
from hrflow.utils.settings import Settings


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    yield
    theme.set_text_scale(100)
    set_language("en")


def test_choice_row_answers_like_a_drop_down(qtbot) -> None:
    row = ChoiceRow()
    qtbot.addWidget(row)
    seen: list[int] = []
    row.currentIndexChanged.connect(seen.append)
    row.addItem("Dark", "dark")
    row.addItem("Light", "light")
    assert row.count() == 2 and row.currentData() == "dark"
    row.setCurrentIndex(row.findData("light"))
    assert row.currentData() == "light" and seen == [0, 1]  # like QComboBox: the first item counts too
    row.buttons()[0].click()
    assert row.currentData() == "dark"


def test_settings_keep_every_choice_and_clear_names(qtbot, tmp_path) -> None:
    from tests.ui.test_reconcile_ui import _window

    store = OperationStore(tmp_path / "state" / "ops.db")
    w = _window(qtbot, tmp_path, store)
    page = w.settings_page
    saved: list[Settings] = []
    page.apply_requested.connect(saved.append)
    page.text_size.setCurrentIndex(page.text_size.findData(130))
    assert saved and saved[-1].text_scale == 130
    assert saved[-1].reviewer_label == "QA Reviewer"  # saving one setting never resets another
    page.remember_names.setChecked(False)
    assert saved[-1].remember_names is False and saved[-1].text_scale == 130
    # clearing kept names empties the table
    from hrflow.operations.model import OperationKind

    op = store.create_operation(
        "x", OperationKind.PAYROLL, "2026-10", "2026-10-01", "2026-10-31", str(tmp_path), {}, "t"
    )
    store.set_names(op.id, {"000101": "Lina Haddad"})
    page._clear_names()
    assert store.names(op.id) == {}
    w.close()


def test_text_size_scales_every_font() -> None:
    theme.set_text_scale(100)
    base = theme.pt(12.5)
    theme.set_text_scale(130)
    assert theme.pt(12.5) == pytest.approx(base * 1.3, rel=0.02)
    sheet = theme.stylesheet("dark")
    assert f"font-size: {theme.pt(15)}pt" in sheet  # the title role grew with the setting
