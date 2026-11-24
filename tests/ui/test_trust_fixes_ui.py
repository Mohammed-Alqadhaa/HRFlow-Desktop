"""Regression tests for the Phase 0 trust fixes: dialogs, dates, Arabic texts, window state, focus ring.

Findings D-03, D-12, D-13, D-20, D-22, D-43 and CODE-48 of the hands-on UX review.
"""

from __future__ import annotations

import datetime as dt

import pytest
from PySide6.QtCore import QDate, QRect, Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QVBoxLayout, QWidget

from hrflow.i18n import set_language, tr
from hrflow.ui import qt_texts
from hrflow.ui.theme import stylesheet


@pytest.fixture(autouse=True)
def _lang():
    # apply_theme would re-style every widget left by earlier tests: only the pieces needed are set
    yield
    set_language("en")
    qt_texts.apply("en")


# ---------------------------------------------------------------------------- D-03 dialogs and files
def test_dialogs_are_centred_over_hrflow_on_its_own_screen() -> None:
    """D-03: the dialog goes to the centre of the HRFlow window and stays inside HRFlow's screen."""
    from hrflow.ui.dialogs import centred

    main_screen = QRect(0, 0, 1920, 1040)  # the work area of the screen HRFlow is on
    hrflow = QRect(100, 80, 1440, 900)
    remembered = QRect(2400, 300, 900, 600)  # where Windows last showed it: the other screen
    placed = centred(remembered, hrflow, main_screen)
    assert main_screen.contains(placed)
    assert abs(placed.center().x() - hrflow.center().x()) <= 1
    assert placed.size() == remembered.size()
    edge = centred(QRect(0, 0, 900, 600), QRect(1500, 700, 400, 300), main_screen)
    assert main_screen.contains(edge)  # a window near the edge: the dialog stays fully on the screen


def test_dialog_helpers_return_one_path_style(monkeypatch) -> None:
    from PySide6.QtWidgets import QFileDialog

    from hrflow.ui import dialogs

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: "C:/CV Project/outputs")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: ("C:/data/01_hr.xlsx", ""))
    assert dialogs.folder(None, "t", "") == "C:\\CV Project\\outputs"
    assert dialogs.open_file(None, "t") == "C:\\data\\01_hr.xlsx"


def test_written_files_are_listed_in_the_window(qtbot, tmp_path, monkeypatch) -> None:
    """D-03: package files open from the window; Explorer is a secondary link."""
    from PySide6.QtGui import QDesktopServices

    from hrflow.ui.files_panel import FileList

    names = ["Reconciliation_Findings.xlsx", "Reconciliation_Summary.pdf"]
    for name in names:
        (tmp_path / name).write_bytes(b"x")
    opened: list[str] = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    fl = FileList(tmp_path, names)
    qtbot.addWidget(fl)
    assert set(fl.open_buttons) == set(names)
    fl.open_buttons[names[0]].click()
    assert opened and opened[0].endswith(names[0])
    assert fl.folder_btn.isEnabled()


# ---------------------------------------------------------------------------- D-12, D-13, D-20 dates
def test_typed_dates_are_accepted_in_common_forms() -> None:
    from hrflow.i18n.dates import parse_date

    want = dt.date(2026, 10, 31)
    for text in ("31/10/2026", "31-10-2026", "31.10.2026", "2026-10-31", "٣١/١٠/٢٠٢٦", " 31 / 10 / 2026 "):
        assert parse_date(text) == want, text
    assert parse_date("31/02/2026") is None
    assert parse_date("hello") is None


def test_date_field_takes_typing_and_never_reverts_silently(qtbot) -> None:
    from hrflow.ui.datefields import DateField

    f = DateField()
    qtbot.addWidget(f)
    f.text.setText("31/10/2026")
    f.text.editingFinished.emit()
    assert f.value() == "2026-10-31" and f.text.text() == "31/10/2026"
    f.text.setText("31/13/2026")  # not a date: kept as typed, marked, explained
    f.text.editingFinished.emit()
    assert f.text.text() == "31/13/2026" and f.text.property("error") is True
    assert f.text.toolTip() == tr("date.invalid")
    assert f.value() == "2026-10-31"  # the last valid date is not replaced by a guess
    f.set_date(dt.date(2026, 9, 30))
    assert f.text.property("error") is False


def test_calendar_shows_weekday_names_and_the_interface_language(qtbot) -> None:
    from PySide6.QtWidgets import QCalendarWidget

    from hrflow.ui.datefields import calendar

    set_language("ar")
    cal = calendar()
    qtbot.addWidget(cal)
    assert cal.horizontalHeaderFormat() == QCalendarWidget.HorizontalHeaderFormat.ShortDayNames
    assert cal.firstDayOfWeek() == Qt.DayOfWeek.Sunday
    assert cal.locale().language().name == "Arabic"
    assert cal.locale().toString(31) == "31"  # Western digits, as everywhere else in HRFlow
    assert cal.locale().monthName(10) == "أكتوبر"
    assert cal.layoutDirection() == Qt.LayoutDirection.RightToLeft
    # the general table padding that hid the day numbers is cancelled inside the calendar
    assert "QCalendarWidget QTableView::item { padding: 0; border: none; }" in cal.styleSheet()


def test_month_field_uses_arabic_month_names(qtbot) -> None:
    from hrflow.ui.datefields import MonthField

    set_language("ar")
    m = MonthField()
    qtbot.addWidget(m)
    m.setDate(QDate(2026, 10, 1))
    assert m.month.currentText() == "أكتوبر" and m.year.currentData() == 2026
    assert m.date() == QDate(2026, 10, 1)


def test_the_year_of_a_month_is_shown(qtbot) -> None:
    """The year beside the month was blank in the real window (hands-on test): it is a list now."""
    from hrflow.ui.datefields import MonthField

    m = MonthField()
    qtbot.addWidget(m)
    m.setDate(QDate(2026, 10, 1))
    m.show()
    assert m.year.currentText() == "2026"
    assert m.year.width() >= m.year.fontMetrics().horizontalAdvance("2026") + 24  # room for the text
    m.setDate(QDate(1998, 3, 1))  # a year outside the usual range still shows itself
    assert m.year.currentText() == "1998" and m.date() == QDate(1998, 3, 1)
    years = [int(m.year.itemData(i)) for i in range(m.year.count())]
    assert years == sorted(years)


def test_default_operation_title_has_an_arabic_month(tmp_path) -> None:
    from hrflow.operations.model import OperationKind
    from hrflow.operations.service import OperationService
    from hrflow.operations.store import OperationStore

    set_language("ar")
    svc = OperationService(OperationStore(tmp_path / "ops.db"))
    op = svc.create(OperationKind.PAYROLL, "2026-10", str(tmp_path / "w"), "")
    assert "أكتوبر 2026" in op.name and "October" not in op.name


# ---------------------------------------------------------------------------- D-22, D-43, CODE-48
def test_standard_dialog_buttons_are_arabic_in_the_arabic_interface() -> None:
    from PySide6.QtWidgets import QDialogButtonBox

    qt_texts.apply("ar")
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    assert bb.button(QDialogButtonBox.StandardButton.Ok).text() == "موافق"
    assert bb.button(QDialogButtonBox.StandardButton.Cancel).text() == "إلغاء"
    yes_no = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
    box = QMessageBox(QMessageBox.Icon.Question, "t", "x", yes_no)
    assert box.button(QMessageBox.StandardButton.Yes).text() == "نعم"
    qt_texts.apply("en")
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
    assert bb.button(QDialogButtonBox.StandardButton.Ok).text() == "OK"


def test_rebuilt_window_keeps_its_normal_size_and_maximized_state(qtbot) -> None:
    from PySide6.QtWidgets import QMainWindow

    from hrflow.ui.main_window import carry_window

    old = QMainWindow()
    qtbot.addWidget(old)
    old.setGeometry(20, 30, 640, 420)  # fits the 800x600 screen of the off-screen test platform
    old.show()
    old.showMaximized()
    new = QMainWindow()
    qtbot.addWidget(new)
    carry_window(old, new)
    assert new.windowState() & Qt.WindowState.WindowMaximized
    assert new.normalGeometry().size() == old.normalGeometry().size()
    new.show()
    new.showNormal()
    assert new.size() == old.normalGeometry().size()  # a normal-sized window again: the edges resize it


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_keyboard_focus_shows_a_ring_and_a_click_does_not(qtbot) -> None:
    host = QWidget()
    lay = QVBoxLayout(host)
    from hrflow.ui.guards import RingButton

    a, b = RingButton("First"), RingButton("Second")
    lay.addWidget(a)
    lay.addWidget(b)
    qtbot.addWidget(host)
    host.show()
    qtbot.waitExposed(host)
    QApplication.setActiveWindow(host)  # the off-screen platform activates only on request
    b.setFocus(Qt.FocusReason.TabFocusReason)
    QApplication.processEvents()
    assert b.property("kbfocus") is True
    a.setFocus(Qt.FocusReason.MouseFocusReason)
    QApplication.processEvents()
    assert not b.property("kbfocus") and not a.property("kbfocus")
    assert 'QPushButton[kbfocus="true"]' in stylesheet("dark")
