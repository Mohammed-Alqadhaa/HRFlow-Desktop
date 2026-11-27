"""The tool desk's source book (the prototype's ``.sourcebook``).

One tab per input the tool reads (its name, and whether it is required), the chosen input's file card
under the tabs, then the setup that belongs to the files: column mapping (open while setting up,
folded once results are in, still reachable by keyboard) and the tool's options. The proof desk beside
it holds the plate and the result table, so the input and the result read side by side.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QSize, Qt, Signal
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from hrflow.i18n import is_rtl, tr
from hrflow.ui import marks, theme


class FileTab(QPushButton):
    """.filetab: the input's name, and Required / Optional at the end of the row."""

    def __init__(self, title: str, required: bool, tone: str) -> None:
        super().__init__()
        self.tone = tone
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(f"{title} · {tr('desk.required') if required else tr('desk.optional')}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(8)
        self.name = QLabel(title)
        self.name.setWordWrap(True)
        self.name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.state = QLabel(tr("desk.required") if required else tr("desk.optional"))
        self.state.setProperty("role", "small")
        self.state.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay.addWidget(self.name, 1)
        lay.addWidget(self.state)
        self.toggled.connect(self._restyle)
        self._restyle(False)

    def sizeHint(self) -> QSize:  # the tab is as tall as its (possibly wrapped) name
        lay = self.layout()
        h = lay.sizeHint().height() if lay is not None else 40
        return QSize(super().sizeHint().width(), max(42, h))

    def minimumSizeHint(self) -> QSize:
        return QSize(120, self.sizeHint().height())

    def set_file(self, name: str) -> None:
        self.state.setText(name or self.state.text())

    def _restyle(self, on: bool) -> None:
        t = theme.TOKENS[theme.current()]
        lead = "right" if is_rtl() else "left"
        bg = t["band"] if on else "transparent"
        edge = f"border-{lead}: 3px solid {t[self.tone]};" if on else f"border-{lead}: 3px solid transparent;"
        self.setStyleSheet(
            f"FileTab {{ background: {bg}; border: none; border-bottom: 1px solid {t['line']}; {edge}"
            f" border-radius: 0; text-align: left; padding: 0; }}"
            f"FileTab:hover {{ background: {t['band']}; }}"
        )
        f = theme.ui_font(14, QFont.Weight.DemiBold if on else QFont.Weight.Normal)
        self.name.setFont(f)


class SourceBook(QFrame):
    slot_chosen = Signal(str)

    def __init__(self, task_id: str) -> None:
        super().__init__()
        self.setObjectName("SourceBook")
        self.task_id = task_id
        self.tone = marks.family_of(task_id)[1]
        self.setMinimumWidth(372)  # the file card needs 324 px (more in Arabic), plus scroll bar and gutter
        self.setMaximumWidth(420)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        host = QWidget()
        scroll.setWidget(host)
        self.lay = QVBoxLayout(host)
        self.lay.setContentsMargins(0, 0, 18, 0)
        self.lay.setSpacing(0)
        head = QLabel(tr("desk.inputs"))
        head.setFont(theme.ui_font(17, QFont.Weight.DemiBold))
        head.setContentsMargins(0, 14, 0, 14)
        self.lay.addWidget(head)
        self.tabs_box = QVBoxLayout()
        self.tabs_box.setSpacing(3)
        self.lay.addLayout(self.tabs_box)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.lay.addSpacing(14)
        self.lay.addWidget(self.stack)
        self.tabs: dict[str, FileTab] = {}
        self.cards: dict[str, QWidget] = {}
        self._order: list[str] = []
        self.restyle()

    def restyle(self) -> None:
        t = theme.TOKENS[theme.current()]
        end = "left" if is_rtl() else "right"
        self.setStyleSheet(
            f"QFrame#SourceBook {{ background: transparent; border: none; border-{end}: 1px solid {t['line']}; }}"
        )

    def add_slot(self, slot: Any, card: QWidget) -> None:
        tab = FileTab(tr(slot.label), bool(slot.required), self.tone)
        self.group.addButton(tab)
        self.tabs_box.addWidget(tab)
        self.stack.addWidget(card)
        self.tabs[slot.id] = tab
        self.cards[slot.id] = card
        self._order.append(slot.id)
        tab.clicked.connect(lambda _c=False, sid=slot.id: self.choose(sid))
        if len(self._order) == 1:
            tab.setChecked(True)
        # a single input needs no tab row: the card says what it is
        for t in self.tabs.values():
            t.setVisible(len(self._order) > 1)

    def add_setup(self, w: QWidget) -> None:
        self.lay.addSpacing(18)
        self.lay.addWidget(w)
        self.lay.addStretch(1)

    def choose(self, slot_id: str) -> None:
        tab = self.tabs.get(slot_id)
        if tab is None:
            return
        tab.setChecked(True)
        self.stack.setCurrentWidget(self.cards[slot_id])
        self.slot_chosen.emit(slot_id)

    def current(self) -> str:
        w = self.stack.currentWidget()
        return next((k for k, v in self.cards.items() if v is w), self._order[0] if self._order else "")


class _ChosenEdge(QStyledItemDelegate):
    """Paints the chosen row's accent edge at its logical start, over the table's own painting."""

    def __init__(self, view: QAbstractItemView, base: QAbstractItemDelegate | None, tone: str) -> None:
        super().__init__(view)
        self.view = view
        self.base = base
        self.tone = tone

    def paint(
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> None:
        if self.base is not None and self.base is not self:
            self.base.paint(painter, option, index)
        else:
            super().paint(painter, option, index)
        sel = self.view.selectionModel()
        if sel is None or not sel.isRowSelected(index.row(), index.parent()):
            return
        header = getattr(self.view, "horizontalHeader", None)
        first = header().logicalIndex(0) if callable(header) else 0
        if index.column() != first:
            return
        r = option.rect
        x = r.right() - 1 if self.view.isRightToLeft() else r.left()
        painter.fillRect(x, r.top(), 2, r.height(), theme.qcolor(self.tone))

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> QSize:
        if self.base is not None and self.base is not self:
            return self.base.sizeHint(option, index)
        return super().sizeHint(option, index)


def mark_chosen_rows(view: QAbstractItemView, tone: str) -> None:
    """The desk's result tables: the chosen row tinted, with the tool's accent edge (prototype tr.chosen)."""
    t = theme.TOKENS[theme.current()]
    view.setStyleSheet(
        f"QTableView::item:selected {{ background: {t['tint']}; color: {t['text']}; }}"
        f"QTableView::item:selected:!active {{ background: {t['tint']}; color: {t['text']}; }}"
    )
    view.setItemDelegate(_ChosenEdge(view, view.itemDelegate(), tone))
