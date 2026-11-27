"""Selvedge page scaffolding shared by every screen (the prototype's head(), sh(), .foot, .headstrip,
.chartfoot legend, .values cells, .eyeline and the ledger identity cell)."""

from __future__ import annotations

import datetime as _dt
from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QFont, QPainter, QPaintEvent
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from hrflow.i18n import is_rtl, language, tr
from hrflow.ui import theme
from hrflow.ui.stars import StarField

GUTTER = 0.033  # .content padding-inline 3.3 %


def page_margins(width: int) -> int:
    return max(20, int(width * GUTTER))


class Eyeline(QWidget):
    """A short thread rule (18 x 2, sec) then a muted 13 px line: the page's context above its title."""

    def __init__(self, text: str = "", tone: str = "sec") -> None:
        super().__init__()
        self.tone = tone
        self.label = QLabel(text)
        self.label.setProperty("role", "caption")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(27, 0, 0, 0) if not is_rtl() else lay.setContentsMargins(0, 0, 27, 0)
        lay.setSpacing(0)
        lay.addWidget(self.label)
        lay.addStretch(1)

    def setText(self, text: str) -> None:
        self.label.setText(text)

    def text(self) -> str:
        return self.label.text()

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        y = self.height() / 2
        x = self.width() - 18 if is_rtl() else 0
        p.fillRect(QRectF(x, y - 1, 18, 2), theme.qcolor(self.tone))
        p.end()


class PageHeader(QWidget):
    """head(title, sub, action): eyeline, Georgia title, the action at the end."""

    def __init__(self, title: str, eyeline: str = "", action: QWidget | None = None) -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.eyeline = Eyeline(eyeline)
        col.addWidget(self.eyeline)
        self.title = QLabel(title)
        self.title.setProperty("role", "h1")
        self.title.setWordWrap(True)
        col.addWidget(self.title)
        lay.addLayout(col, 1)
        self.action_host = QHBoxLayout()
        self.action_host.setSpacing(12)
        lay.addLayout(self.action_host)
        if action is not None:
            self.action_host.addWidget(action, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_action(self, w: QWidget | None) -> None:
        while self.action_host.count():
            item = self.action_host.takeAt(0)
            old = item.widget() if item is not None else None
            if old is not None:
                old.setParent(None)
        if w is not None:
            self.action_host.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)


def panel_head(title: str, more: QWidget | None = None, size: float = 20) -> QWidget:
    """sh(): a 20 px semibold section title with an optional link at the end."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 9)
    lay.setSpacing(8)
    lab = QLabel(title)
    lab.setFont(theme.ui_font(size, QFont.Weight.DemiBold))
    lab.setObjectName("PanelTitle")
    lay.addWidget(lab, 1)
    if more is not None:
        lay.addWidget(more)
    w.title = lab  # type: ignore[attr-defined]
    return w


class PageFooter(QFrame):
    """.foot: the local-workspace dot and the month, under a hairline."""

    def __init__(self, right: str | None = None) -> None:
        super().__init__()
        self.setObjectName("PageFooter")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 9, 0, 9)
        dot = _Dot()
        lay.addWidget(dot)
        lay.addSpacing(5)
        self.left = QLabel(tr("foot.local"))
        self.right = QLabel(right if right is not None else month_label())
        for lab in (self.left, self.right):
            lab.setProperty("role", "small")
        lay.addWidget(self.left)
        lay.addStretch(1)
        lay.addWidget(self.right)
        t = theme.TOKENS[theme.current()]
        self.setStyleSheet(f"QFrame#PageFooter {{ border: none; border-top: 1px solid {t['line']}; }}")


class _Dot(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(QSize(6, 12))

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor("key"))
        p.drawEllipse(QPointF(3, 6), 3, 3)
        p.end()


def month_label(d: _dt.date | None = None) -> str:
    from hrflow.i18n.dates import month_year

    return month_year(d or _dt.date.today(), language())


WEEKDAYS_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
WEEKDAYS_AR = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")


def long_date(d: _dt.date | None = None) -> str:
    """ "Thursday, 26 November 2026" / "الخميس، 26 نوفمبر 2026" (digits stay Western, as in HRFlow)."""
    from hrflow.i18n.dates import month_name

    d = d or _dt.date.today()
    lang = language()
    if lang == "ar":
        return f"{WEEKDAYS_AR[d.weekday()]}، {d.day} {month_name(d.month, lang)} {d.year}"
    return f"{WEEKDAYS_EN[d.weekday()]}, {d.day} {month_name(d.month, lang)} {d.year}"


class HeadStrip(QFrame):
    """.headstrip: a 17 px title on the chart's surface band, with stars in the empty middle."""

    def __init__(self, title: str, stars: int = 8, more: QWidget | None = None) -> None:
        super().__init__()
        self.setObjectName("HeadStrip")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 11, 18, 11)
        lay.setSpacing(12)
        self.title = QLabel(title)
        self.title.setProperty("role", "strip")
        lay.addWidget(self.title)
        self.stars = StarField(stars, ground="surface") if stars else None  # on the strip's surface
        if self.stars is not None:
            lay.addWidget(self.stars, 1)
        else:
            lay.addStretch(1)
        if more is not None:
            lay.addWidget(more)
        t = theme.TOKENS[theme.current()]
        self.setStyleSheet(
            f"QFrame#HeadStrip {{ background: {t['surface']}; border: none; border-bottom: 1px solid {t['line']}; }}"
        )


class Knot(QWidget):
    """The legend's 9 px diamond."""

    def __init__(self, tone: str, size: int = 9) -> None:
        super().__init__()
        self.tone = tone
        self.setFixedSize(size + 4, size + 4)

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor(self.tone))
        c = QPointF(self.width() / 2, self.height() / 2)
        s = (self.width() - 4) / 2
        p.translate(c)
        p.rotate(45)
        p.drawRect(QRectF(-s / 1.2, -s / 1.2, s * 1.66, s * 1.66))
        p.end()


def legend(items: list[tuple[str, str]], caption: str = "") -> QFrame:
    """.chartfoot: knots with labels and a caption at the end."""
    f = QFrame()
    f.setObjectName("ChartFoot")
    lay = QHBoxLayout(f)
    lay.setContentsMargins(15, 7, 15, 7)
    lay.setSpacing(17)
    for tone, text in items:
        h = QHBoxLayout()
        h.setSpacing(5)
        h.addWidget(Knot(tone))
        lab = QLabel(text)
        lab.setProperty("role", "small")
        h.addWidget(lab)
        lay.addLayout(h)
    lay.addStretch(1)
    if caption:
        cap = QLabel(caption)
        cap.setProperty("role", "small")
        lay.addWidget(cap)
    t = theme.TOKENS[theme.current()]
    f.setStyleSheet(f"QFrame#ChartFoot {{ border: none; border-top: 1px solid {t['line']}; }}")
    return f


class ValueCell(QFrame):
    """.vcell: small label, a 31 px figure (tabular), an optional muted note."""

    def __init__(self, label_text: str, tone: str = "text", background: str = "") -> None:
        super().__init__()
        self.setObjectName("ValueCell")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 10, 18, 13)
        lay.setSpacing(0)
        self.label = QLabel(label_text)
        self.label.setProperty("role", "caption")
        lay.addWidget(self.label)
        row = QHBoxLayout()
        row.setSpacing(5)
        self.value = QLabel("—")
        f = theme.ui_font(31)
        f.setWeight(QFont.Weight(450))
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 96.5)
        self.value.setFont(f)
        if tone != "text":
            self.value.setStyleSheet(f"color: {theme.color(tone)};")
        row.addWidget(self.value)
        self.note = QLabel("")
        self.note.setProperty("role", "muted")
        self.note.setFont(theme.ui_font(14))
        row.addWidget(self.note, 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch(1)
        lay.addLayout(row)
        self.background = background

    def set(self, value: str, note: str = "") -> None:
        self.value.setText(value)
        self.note.setText(note)
        self.note.setVisible(bool(note))


def value_row(cells: list[ValueCell], stretches: list[int] | None = None) -> QFrame:
    """.values: cells side by side with hairlines between them."""
    f = QFrame()
    f.setObjectName("Values")
    lay = QHBoxLayout(f)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    t = theme.TOKENS[theme.current()]
    lead = "right" if is_rtl() else "left"
    for i, c in enumerate(cells):
        bg = f"background: {t[c.background]};" if c.background else "background: transparent;"
        rule = f"border-{lead}: 1px solid {t['line']};" if i else ""
        c.setStyleSheet(f"QFrame#ValueCell {{ border: none; {rule} {bg} }}")
        lay.addWidget(c, (stretches or [1] * len(cells))[i])
    f.setStyleSheet(f"QFrame#Values {{ border: none; border-top: 1px solid {t['line']}; }}")
    return f


class KeyLine(QWidget):
    """The ledger's 3 x 29 thread mark before an employee (sec employees, gold attendance)."""

    def __init__(self, tone: str = "sec") -> None:
        super().__init__()
        self.tone = tone
        self.setFixedSize(3, 29)

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor(self.tone))
        p.drawRoundedRect(QRectF(self.rect()), 1.5, 1.5)
        p.end()


def identity(name: str, sub: str, tone: str = "sec", on_click: Callable[[], None] | None = None) -> QWidget:
    """.identity: keyline, the employee's name (a quiet button) and the ID line in Consolas."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(10)
    lay.addWidget(KeyLine(tone))
    col = QVBoxLayout()
    col.setSpacing(0)
    from PySide6.QtWidgets import QPushButton

    b = QPushButton(name)
    b.setProperty("variant", "quiet")
    b.setStyleSheet(
        f"color: {theme.color('text')}; font-weight: 600; text-align: {'right' if is_rtl() else 'left'};"
    )
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if on_click is not None:
        b.clicked.connect(on_click)
    col.addWidget(b)
    s = QLabel(sub)
    s.setProperty("role", "mono")
    col.addWidget(s)
    lay.addLayout(col, 1)
    w.name_button = b  # type: ignore[attr-defined]
    return w


def surface(name: str, child_layout: QVBoxLayout | QHBoxLayout | QGridLayout | None = None) -> QFrame:
    """A named frame with a Selvedge surface property."""
    f = QFrame()
    f.setProperty("surface", name)
    if child_layout is not None:
        f.setLayout(child_layout)
    f.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
    return f
