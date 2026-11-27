"""The Selvedge ledger table (the prototype's ``table.ledger`` / ``.roster``) for short lists.

A tinted header row (12 px, muted) between hairlines, rows with 11-12 px padding and a hairline under
each, a wash on hover or keyboard focus, an optional group head (wash band with a thread stripe), and
the current row marked by a surface fill and a 2 px key edge at the reading start. Columns line up
because every cell is sized by its column's stretch alone. Long lists use QTableView instead.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from hrflow.i18n import is_rtl
from hrflow.ui import probe, theme

Column = tuple[str, int, str]  # header, stretch, "start" | "end"


def _align(side: str) -> Qt.AlignmentFlag:
    rtl = is_rtl()
    if side == "end":
        a = Qt.AlignmentFlag.AlignLeft if rtl else Qt.AlignmentFlag.AlignRight
    else:
        a = Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft
    return Qt.AlignmentFlag.AlignAbsolute | a | Qt.AlignmentFlag.AlignVCenter


def cell_label(text: str, tone: str = "", weight: int = 0, size: float = 15, mono: bool = False) -> QLabel:
    lab = QLabel(text)
    lab.setFont(theme.mono_font(size) if mono else theme.ui_font(size, QFont.Weight(weight or 400)))
    if tone:
        lab.setStyleSheet(f"color: {theme.color(tone)};")
    return lab


class LedgerRow(QFrame):
    clicked = Signal()

    def __init__(
        self, columns: list[Column], cells: list[QWidget], current: bool = False, pad: int = 12
    ) -> None:
        super().__init__()
        self.current = current
        self._hover = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, pad - 1, 0, pad)
        lay.setSpacing(0)
        for (_h, stretch, side), w in zip(columns, cells, strict=False):
            box = QWidget()
            bl = QHBoxLayout(box)
            bl.setContentsMargins(12, 0, 12, 0)
            bl.addWidget(w, 0 if side == "end" else 1, _align(side))
            box.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            lay.addWidget(box, stretch)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def enterEvent(self, e) -> None:
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def focusInEvent(self, e) -> None:
        self.update()
        super().focusInEvent(e)

    def focusOutEvent(self, e) -> None:
        self.update()
        super().focusOutEvent(e)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if e.key() == Qt.Key.Key_Space:
            self.clicked.emit()
            return
        super().keyPressEvent(e)

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        r = QRectF(self.rect())
        if self.current:
            p.fillRect(r, theme.qcolor("surface"))
            x = r.right() - 2 if is_rtl() else 0
            p.fillRect(QRectF(x, 0, 2, r.height()), theme.qcolor("key"))
        elif self._hover or self.hasFocus():
            p.fillRect(r, theme.qcolor("wash"))
        p.fillRect(QRectF(0, r.height() - 1, r.width(), 1), theme.qcolor("line"))
        if self.hasFocus():
            p.setPen(theme.qcolor("key"))
            p.drawRect(r.adjusted(0.5, 0.5, -1.5, -1.5))
        p.end()


class Ledger(QFrame):
    def __init__(self, columns: list[Column], compact_header: bool = False) -> None:
        super().__init__()
        self.columns = columns
        self.rows: list[LedgerRow] = []
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(0)
        head = QFrame()
        head.setObjectName("LedgerHead")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 8, 0, 8)
        hl.setSpacing(0)
        for text, stretch, side in columns:
            box = QWidget()
            bl = QHBoxLayout(box)
            bl.setContentsMargins(12, 0, 12, 0)
            lab = QLabel(text)
            lab.setProperty("role", "th")
            bl.addWidget(lab, 0 if side == "end" else 1, _align(side))
            box.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            hl.addWidget(box, stretch)
        t = theme.TOKENS[theme.current()]
        head.setStyleSheet(
            f"QFrame#LedgerHead {{ background: {t['surface']}; border: none; border-top: 1px solid {t['line']};"
            f" border-bottom: 1px solid {t['line']}; }}"
        )
        self.lay.addWidget(head)
        self.head = head

    def add_group(self, text: str, tone: str) -> QFrame:
        g = QFrame()
        g.setObjectName("LedgerGroup")
        gl = QHBoxLayout(g)
        gl.setContentsMargins(12, 6, 12, 6)
        gl.setSpacing(8)
        stripe = QFrame()
        stripe.setFixedSize(20, 2)
        stripe.setStyleSheet(f"background: {theme.color(tone)}; border: none;")
        gl.addWidget(stripe, 0, Qt.AlignmentFlag.AlignVCenter)
        lab = QLabel(text)
        lab.setFont(theme.ui_font(13, QFont.Weight.DemiBold))
        lab.setStyleSheet(f"color: {theme.color('muted')};")
        gl.addWidget(lab, 1)
        t = theme.TOKENS[theme.current()]
        g.setStyleSheet(
            f"QFrame#LedgerGroup {{ background: {t['wash']}; border: none; border-bottom: 1px solid {t['line']}; }}"
        )
        self.lay.addWidget(g)
        return g

    def add_row(
        self,
        cells: list[QWidget],
        on_click: Callable[[], None] | None = None,
        evidence: Callable[[], probe.Evidence | None] | None = None,
        current: bool = False,
        accessible: str = "",
    ) -> LedgerRow:
        row = LedgerRow(self.columns, cells, current)
        if on_click is not None:
            row.clicked.connect(on_click)
            row.setCursor(Qt.CursorShape.PointingHandCursor)
        if evidence is not None:
            probe.attach(row, evidence)
        if accessible:
            row.setAccessibleName(accessible)
        self.lay.addWidget(row)
        self.rows.append(row)
        return row


# ---------------------------------------------------------------------------- roster delegate
from PySide6.QtCore import QModelIndex, QPersistentModelIndex  # noqa: E402
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem  # noqa: E402

SUB_ROLE = Qt.ItemDataRole.UserRole + 41  # second line under a name (employee number, department)
TONE_ROLE = Qt.ItemDataRole.UserRole + 42  # the employee's thread colour
STATE_ROLE = Qt.ItemDataRole.UserRole + 43  # "open" | "done": the decision diamond
HEAD_ROLE = Qt.ItemDataRole.UserRole + 44  # a group heading row spanning the table (.grouprow)


class RosterDelegate(QStyledItemDelegate):
    def _paint_head(self, p: QPainter, r: QRectF, index: QModelIndex | QPersistentModelIndex) -> None:
        """A group heading: the band, a short rule in the group's colour, then its words."""
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(r, theme.qcolor("band"))
        p.fillRect(QRectF(r.left(), r.bottom(), r.width(), 1), theme.qcolor("line"))
        tone = index.data(TONE_ROLE) or "sec"
        rtl = is_rtl()
        x0 = r.right() - 12 - 20 if rtl else r.left() + 12
        p.fillRect(QRectF(x0, r.center().y(), 20, 2), theme.qcolor(str(tone)))
        f = theme.ui_font(13, QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(theme.qcolor("text"))
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        tr_ = (
            QRectF(r.left() + 12, r.top(), r.width() - 12 - 20 - 22, r.height())
            if rtl
            else QRectF(x0 + 30, r.top(), r.width() - 54, r.height())
        )
        side = Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft
        p.drawText(tr_, Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter, text)
        p.restore()

    """Paints roster cells like the prototype: the current row with a surface fill and a 2 px key edge,
    hover wash, identity cells (keyline, semibold name, Consolas sub line) and decision diamonds."""

    def __init__(self, view, identity_col: int = 0, state_col: int = -1, first_col: int = 0) -> None:
        super().__init__(view)
        self.view = view
        self.identity_col = identity_col
        self.state_col = state_col
        self.first_col = first_col

    def paint(
        self, p: QPainter, opt: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> None:
        r = QRectF(opt.rect)
        if index.data(HEAD_ROLE):
            self._paint_head(p, r, index)
            return
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        hover = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if selected:  # the whole chosen row is tinted (handoff: tracing a selected employee)
            p.fillRect(r, theme.qcolor("tint"))
        elif hover:
            p.fillRect(r, theme.qcolor("wash"))
        p.fillRect(QRectF(r.left(), r.bottom(), r.width(), 1), theme.qcolor("line"))
        rtl = is_rtl()
        col = index.column()
        if selected and col == self._first_visible():
            x = r.right() - 1 if rtl else r.left()
            p.fillRect(QRectF(x, r.top(), 2, r.height()), theme.qcolor("key"))
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        fg = index.data(Qt.ItemDataRole.ForegroundRole)
        pad = 12
        inner = r.adjusted(pad, 0, -pad, 0)
        align = Qt.AlignmentFlag.AlignAbsolute | (
            Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft
        )
        user_align = index.data(Qt.ItemDataRole.TextAlignmentRole)
        if user_align is not None:
            align = Qt.AlignmentFlag(int(user_align)) | Qt.AlignmentFlag.AlignAbsolute
        if col == self.identity_col:
            sub = str(index.data(SUB_ROLE) or "")
            tone = str(index.data(TONE_ROLE) or "sec")
            kx = inner.right() - 3 if rtl else inner.left()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.qcolor(tone))
            p.drawRoundedRect(QRectF(kx, r.center().y() - 14.5, 3, 29), 1.5, 1.5)
            tx = inner.adjusted(0, 0, -13, 0) if rtl else inner.adjusted(13, 0, 0, 0)
            f = theme.ui_font(16, QFont.Weight.DemiBold)
            p.setFont(f)
            p.setPen(theme.qcolor("text"))
            fm = p.fontMetrics()
            name = fm.elidedText(text, Qt.TextElideMode.ElideRight, int(tx.width()))
            top = QRectF(tx.left(), r.top() + 6, tx.width(), r.height() / 2 - 4)
            p.drawText(top, align | Qt.AlignmentFlag.AlignBottom, name)
            if sub:
                p.setFont(theme.mono_font(12))
                p.setPen(theme.qcolor("muted"))
                bottom = QRectF(tx.left(), r.center().y() + 3, tx.width(), r.height() / 2 - 6)
                p.drawText(
                    bottom,
                    align | Qt.AlignmentFlag.AlignTop,
                    p.fontMetrics().elidedText(sub, Qt.TextElideMode.ElideRight, int(tx.width())),
                )
        elif col == self.state_col:
            state = str(index.data(STATE_ROLE) or "open")
            done = state == "done"
            c = theme.qcolor("sec" if done else "key")
            cx = inner.right() - 6 if rtl else inner.left() + 6
            p.save()
            p.translate(cx, r.center().y())
            p.rotate(45)
            p.setPen(c)
            p.setBrush(c if done else Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(-3.5, -3.5, 7, 7))
            p.restore()
            p.setFont(theme.ui_font(14))
            p.setPen(theme.qcolor("sec" if not done else "muted"))
            tx = inner.adjusted(0, 0, -17, 0) if rtl else inner.adjusted(17, 0, 0, 0)
            p.drawText(
                tx,
                align | Qt.AlignmentFlag.AlignVCenter,
                p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(tx.width())),
            )
        else:
            deco = index.data(Qt.ItemDataRole.DecorationRole)
            if deco is not None and hasattr(deco, "pixmap"):
                pm = deco.pixmap(14, 14)
                ix = inner.right() - 14 if rtl else inner.left()
                p.drawPixmap(int(ix), int(r.center().y() - 7), pm)
                inner = inner.adjusted(0, 0, -20, 0) if rtl else inner.adjusted(20, 0, 0, 0)
            p.setFont(index.data(Qt.ItemDataRole.FontRole) or theme.ui_font(15))
            p.setPen(fg.color() if hasattr(fg, "color") else (fg if fg is not None else theme.qcolor("text")))
            p.drawText(
                inner,
                align | Qt.AlignmentFlag.AlignVCenter,
                p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(inner.width())),
            )
        p.restore()

    def _first_visible(self) -> int:
        h = self.view.horizontalHeader()
        for v in range(h.count()):
            logical = h.logicalIndex(v)
            if not h.isSectionHidden(logical):
                return logical
        return 0
