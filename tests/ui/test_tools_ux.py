"""Standalone tools of the Calm Ledger redesign (WP6): one main button, one action per file, quieter results."""

from __future__ import annotations

from hrflow.core.models import Severity
from hrflow.i18n import set_language, tr
from hrflow.ui.widgets import DaysWidget
from tests.ui.test_ui import load_file, panel, run


def test_one_main_button_at_a_time_and_attention_first(qtbot, tmp_path, examples) -> None:
    p = panel(qtbot, "attendance", tmp_path)
    assert p.run_btn.property("variant") == "primary"
    assert p.export_btn.property("variant") == "ghost" and not p.export_btn.isEnabled()
    load_file(qtbot, p, "attendance", examples / "attendance_october.xlsx")
    run(qtbot, p)
    # after a run, exporting is the next step: it becomes the one main button
    assert p.export_btn.property("variant") == "primary" and p.run_btn.property("variant") == "ghost"
    r = p.result
    if r.count(Severity.INFO) and len(r.findings) > r.count(Severity.INFO):
        assert p.findings_model._key == "attention"  # "for information" alerts are one click away
        assert all(f.severity != Severity.INFO for f in p.findings_model.rows)


def test_file_slot_offers_one_action(qtbot, tmp_path) -> None:
    p = panel(qtbot, "clean", tmp_path)
    slot = next(iter(p.slots.values()))
    from PySide6.QtWidgets import QPushButton

    buttons = [b for b in slot.drop.findChildren(QPushButton) if b.isVisibleTo(slot.drop)]
    assert len(buttons) == 1 and buttons[0].text() == tr("file.browse")
    assert tr("file.drop_short").endswith(("or", "أو"))  # the words lead to the button, they are not a button


def test_weekday_buttons_show_whole_names(qtbot) -> None:
    set_language("ar")
    try:
        w = DaysWidget()
        qtbot.addWidget(w)
        assert {b.text() for b in w.boxes.values()} >= {"الثلاثاء", "الأربعاء", "الخميس"}
    finally:
        set_language("en")
