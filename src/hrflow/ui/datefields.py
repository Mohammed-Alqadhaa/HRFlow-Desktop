"""Date and month fields that accept typing and show the interface language (findings D-12, D-13, D-20).

``DateField`` takes a typed date (31/10/2026, 2026-10-31, Arabic-Indic digits) or a pick from a calendar
that is readable in both themes. ``MonthField`` picks a month by its name and a year; it replaces the
spin box that showed "2026 October" in the Arabic screens.
"""

from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QDate, QLocale, Qt, Signal
from PySide6.QtWidgets import (
    QCalendarWidget,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMenu,
    QSpinBox,
    QTableView,
    QWidget,
    QWidgetAction,
)

from hrflow.i18n import is_rtl, language, tr
from hrflow.i18n.dates import month_name, parse_date, short_date
from hrflow.ui import theme
from hrflow.ui.components import icon_button
from hrflow.ui.guards import SafeComboBox, SafeSpinBox
from hrflow.ui.theme import set_props


def ui_locale() -> QLocale:
    """Arabic month and day names with Western digits (0-9), like the rest of HRFlow and the source files.

    Qt's Saudi locale writes Arabic-Indic digits; the Emirati locale has the same Gregorian month names
    (يناير … ديسمبر) and day names with Western digits. The week still starts on Sunday (set by the caller).
    """
    if language() == "ar":
        return QLocale(QLocale.Language.Arabic, QLocale.Country.UnitedArabEmirates)
    return QLocale(QLocale.Language.English, QLocale.Country.UnitedKingdom)


def _qdate(d: dt.date) -> QDate:
    return QDate(d.year, d.month, d.day)


def _pydate(q: QDate) -> dt.date:
    return dt.date(q.year(), q.month(), q.day())


def calendar(selected: dt.date | None = None) -> QCalendarWidget:
    """A month calendar in the interface language: weekday names, the week starting on Sunday."""
    cal = QCalendarWidget()
    cal.setLocale(ui_locale())
    cal.setFirstDayOfWeek(Qt.DayOfWeek.Sunday)
    cal.setGridVisible(False)
    cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
    cal.setHorizontalHeaderFormat(QCalendarWidget.HorizontalHeaderFormat.ShortDayNames)
    cal.setLayoutDirection(Qt.LayoutDirection.RightToLeft if is_rtl() else Qt.LayoutDirection.LeftToRight)
    cal.setMinimumSize(380, 280)
    cal.setMaximumWidth(520)  # Arabic day names are whole words; keep the month compact
    cal.setStyleSheet(calendar_sheet())  # scoped to the calendar: a global rule would cost every widget
    view = cal.findChild(QTableView)
    if view is not None:
        # the application's table style gives each column a large minimum; seven days must fit
        for header in (view.horizontalHeader(), view.verticalHeader()):
            header.setMinimumSectionSize(30)
            header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    if selected is not None:
        cal.setSelectedDate(_qdate(selected))
    return cal


def calendar_sheet() -> str:
    """Readable day numbers and weekday names in both themes (the general table padding hid them, D-12)."""
    c = theme.color
    return (
        f"QCalendarWidget QAbstractItemView {{ background: {c('card')}; color: {c('text')};"
        f" selection-background-color: {c('accent')}; selection-color: {c('accent_text')}; outline: none; }}"
        "QCalendarWidget QTableView::item { padding: 0; border: none; }"
        f"QCalendarWidget QTableView::item:selected {{ background: {c('accent')}; color: {c('accent_text')};"
        " border-radius: 8px; }"
        f"QCalendarWidget QAbstractItemView:disabled {{ color: {c('text3')}; }}"
        f"QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {c('card')}; }}"
        f"QCalendarWidget QToolButton {{ color: {c('text')}; background: transparent; border: none;"
        " padding: 6px 10px; font-weight: 600; }"
        f"QCalendarWidget QToolButton:hover {{ background: {c('subtle_hover')}; border-radius: 8px; }}"
        "QCalendarWidget QSpinBox { padding: 2px 6px; border-radius: 6px; }"
    )


class DateField(QWidget):
    """A date the user can type or pick. ``value()`` is the ISO date, or ``None`` when empty or invalid."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.text = QLineEdit()
        self.text.setPlaceholderText(tr("date.invalid"))
        self.text.setLayoutDirection(Qt.LayoutDirection.LeftToRight)  # 31/10/2026 reads the same everywhere
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text.setMinimumWidth(130)
        self.text.setMaximumWidth(170)
        self.text.editingFinished.connect(self._typed)
        lay.addWidget(self.text)
        self.pick = icon_button("calendar", tr("date.pick"), self._open, 36)
        lay.addWidget(self.pick)
        lay.addStretch(1)
        self._date: dt.date | None = None
        self._menu: QMenu | None = None

    # ------------------------------------------------------------------ value
    def date(self) -> dt.date | None:
        return self._date

    def value(self) -> str | None:
        return self._date.isoformat() if self._date else None

    def set_date(self, d: dt.date | None, emit: bool = False) -> None:
        before = self._date
        self._date = d
        self.text.setText(short_date(d) if d else "")
        set_props(self.text, error=False)
        self.text.setToolTip("")
        if emit and d != before:
            self.changed.emit()

    def setEnabled(self, on: bool) -> None:
        super().setEnabled(on)
        self.text.setEnabled(on)
        self.pick.setEnabled(on)

    # ------------------------------------------------------------------ input
    def _typed(self) -> None:
        raw = self.text.text().strip()
        if not raw:
            self.set_date(None, emit=True)
            return
        d = parse_date(raw)
        if d is None:
            # never revert silently: keep what was typed and say how to write it
            set_props(self.text, error=True)
            self.text.setToolTip(tr("date.invalid"))
            return
        self.set_date(d, emit=True)

    def _open(self) -> None:
        menu = QMenu(self)
        cal = calendar(self._date or dt.date.today())
        act = QWidgetAction(menu)
        act.setDefaultWidget(cal)
        menu.addAction(act)

        def picked(q: QDate) -> None:
            self.set_date(_pydate(q), emit=True)
            menu.close()

        cal.clicked.connect(picked)
        cal.activated.connect(picked)
        self._menu = menu
        menu.popup(self.pick.mapToGlobal(self.pick.rect().bottomLeft()))


class MonthField(QWidget):
    """A month by name and a year. Same interface as the ``QDateEdit`` it replaces: ``date()``/``setDate``."""

    dateChanged = Signal(QDate)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.month = SafeComboBox()
        for m in range(1, 13):
            self.month.addItem(month_name(m), m)
        self.month.setAccessibleName(tr("date.month"))
        self.month.setMinimumWidth(150)
        self.year = SafeSpinBox()
        self.year.setRange(2000, 2100)
        self.year.setAccessibleName(tr("date.year"))
        self.year.setMinimumWidth(96)
        self.year.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.year.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.month)
        lay.addWidget(self.year)
        lay.addStretch(1)
        self.month.currentIndexChanged.connect(lambda _i: self.dateChanged.emit(self.date()))
        self.year.valueChanged.connect(lambda _v: self.dateChanged.emit(self.date()))

    def date(self) -> QDate:
        return QDate(self.year.value(), int(self.month.currentData() or 1), 1)

    def setDate(self, d: QDate) -> None:
        self.year.setValue(d.year())
        self.month.setCurrentIndex(max(0, d.month() - 1))
