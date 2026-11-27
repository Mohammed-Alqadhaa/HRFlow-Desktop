"""The Tools directory (the prototype's ``realTools``): the twelve single-file tools in four families,
two columns, each row an emblem, the tool's name, what it shows, and a chevron. Opening a row opens
that tool's own desk, where the real engine runs."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QFont, QPainter, QPaintEvent
from PySide6.QtWidgets import QAbstractButton, QFrame, QGridLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from hrflow.app.tasks import TASKS
from hrflow.i18n import is_rtl, tr
from hrflow.ui import marks, motion, theme
from hrflow.ui.page import PageFooter, PageHeader, page_margins

# threadSeat: where each weft starts before it seats itself (--sx/--sy/--angle)
SEAT = {
    "merge": (-6, -2, 0),
    "compare": (-6, -2, 0),
    "attendance": (2, 4, 0),
    "monthly": (2, 4, 0),
    "clean": (2, -2, -12),
    "contracts": (2, -2, -12),
}


class EmblemView(QWidget):
    """A tool emblem; the weft seats itself (.55 s) when ``seat()`` is called."""

    def __init__(self, task_id: str, size: int = 32) -> None:
        super().__init__()
        self.task_id = task_id
        self.size_ = size
        self.t = 1.0
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._anim: QVariantAnimation | None = None

    def seat(self) -> None:
        if motion.reduced():
            return
        a = QVariantAnimation(self)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setDuration(550)
        a.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutCubic))
        a.valueChanged.connect(self._step)
        a.start()
        self._anim = a

    def _step(self, v: object) -> None:
        self.t = float(v)  # type: ignore[arg-type]
        self.update()

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        warp, weft = marks.emblem_parts(self.task_id, self.size_)
        p.drawPixmap(0, 0, warp)
        sx, sy, ang = SEAT.get(self.task_id, (2, -2, 0))
        k = 1 - self.t
        p.setOpacity(0.4 + 0.6 * self.t)
        c = QPointF(self.size_ / 2, self.size_ / 2)
        p.translate(c + QPointF(sx * k * self.size_ / 32, sy * k * self.size_ / 32))
        p.rotate(ang * k)
        p.translate(-c)
        p.drawPixmap(0, 0, weft)
        p.end()


class InstrumentLink(QAbstractButton):
    """.instrumentLink: emblem, bold name over a muted line, chevron; min height 62."""

    def __init__(self, task_id: str) -> None:
        super().__init__()
        self.task_id = task_id
        self.title = tr(TASKS[task_id].title) if task_id in TASKS else task_id
        self.sub = tr(f"tools.sub.{task_id}")
        self.setText(self.title)
        self.setAccessibleName(self.title)
        self.setAccessibleDescription(self.sub)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(70)
        self.hover = motion.HoverProgress(self, 160)
        self.emblem = EmblemView(task_id, 32)
        self.emblem.setParent(self)
        self._kb = False

    def sizeHint(self) -> QSize:
        return QSize(420, 70)

    def enterEvent(self, e) -> None:
        self.hover.to(1.0)
        self.emblem.seat()
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        self.hover.to(0.0)
        super().leaveEvent(e)

    def focusInEvent(self, e) -> None:
        self._kb = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        if self._kb:
            self.emblem.seat()
        super().focusInEvent(e)

    def focusOutEvent(self, e) -> None:
        self._kb = False
        super().focusOutEvent(e)

    def keyPressEvent(self, e) -> None:
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(e)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        x = self.width() - 5 - 32 if is_rtl() else 5
        self.emblem.move(int(x), (self.height() - 32) // 2)

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        r = QRectF(self.rect())
        rtl = is_rtl()
        if self.hover.value > 0.01 or self._kb:
            c = theme.qcolor("surface")
            c.setAlphaF(max(self.hover.value, 1.0 if self._kb else 0.0))
            p.fillRect(r, c)
        p.fillRect(QRectF(0, r.height() - 1, r.width(), 1), theme.qcolor("line"))
        f1 = theme.ui_font(16, QFont.Weight.DemiBold)
        f2 = theme.ui_font(14)
        text_left = 5 + 32 + 17
        chevron_w = 24
        if rtl:
            tr_ = QRectF(chevron_w + 5, 0, r.width() - text_left - chevron_w - 5, r.height())
            align = Qt.AlignmentFlag.AlignRight
        else:
            tr_ = QRectF(text_left, 0, r.width() - text_left - chevron_w - 5, r.height())
            align = Qt.AlignmentFlag.AlignLeft
        p.setFont(f1)
        p.setPen(theme.qcolor("text"))
        top = QRectF(tr_.x(), r.height() / 2 - 22, tr_.width(), 22)
        p.drawText(top, Qt.AlignmentFlag.AlignAbsolute | align | Qt.AlignmentFlag.AlignBottom, self.title)
        p.setFont(f2)
        p.setPen(theme.qcolor("muted"))
        bottom = QRectF(tr_.x(), r.height() / 2 + 1, tr_.width(), 22)
        p.drawText(bottom, Qt.AlignmentFlag.AlignAbsolute | align | Qt.AlignmentFlag.AlignTop, self.sub)
        p.setFont(theme.ui_font(22))
        p.setPen(theme.qcolor("muted"))
        cx = 5 if rtl else r.width() - 5 - chevron_w
        p.drawText(QRectF(cx, 0, chevron_w, r.height()), Qt.AlignmentFlag.AlignCenter, "‹" if rtl else "›")
        if self._kb and self.hasFocus():
            from PySide6.QtGui import QPen

            p.setPen(QPen(theme.qcolor("key"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r.adjusted(1, 1, -1, -2))
        p.end()


class FamilySection(QFrame):
    """One family: a 2 px rule in its thread colour, a heading, its tools."""

    def __init__(self, title_key: str, tone: str, task_ids: tuple[str, ...], on_open) -> None:
        super().__init__()
        self.setObjectName("Family")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QLabel(tr(title_key))
        head.setFont(theme.ui_font(16 * 1.08, QFont.Weight.DemiBold))
        head.setContentsMargins(0, 14, 0, 14)
        lay.addWidget(head)
        self.links: list[InstrumentLink] = []
        for tid in task_ids:
            link = InstrumentLink(tid)
            link.clicked.connect(lambda _c=False, t=tid: on_open(t))
            lay.addWidget(link)
            self.links.append(link)
        t = theme.TOKENS[theme.current()]
        self.setStyleSheet(f"QFrame#Family {{ border: none; border-top: 2px solid {t[tone]}; }}")


class ToolsPage(QWidget):
    open_tool = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)
        body = QWidget()
        body.setObjectName("Transparent")
        scroll.setWidget(body)
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(48, 24, 48, 0)
        self.body.setSpacing(0)
        n = sum(len(k) for _t, _c, k in marks.FAMILIES)
        self.header = PageHeader(tr("nav.tools"), tr("tools.eyeline", n=n))
        self.body.addWidget(self.header)
        self.body.addSpacing(26)
        grid = QGridLayout()
        grid.setHorizontalSpacing(60)
        grid.setVerticalSpacing(24)
        self.sections: list[FamilySection] = []
        for i, (title, tone, keys) in enumerate(marks.FAMILIES):
            sec = FamilySection(title, tone, keys, self.open_tool.emit)
            grid.addWidget(sec, i // 2, i % 2, Qt.AlignmentFlag.AlignTop)
            self.sections.append(sec)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.body.addLayout(grid)
        self.body.addSpacing(32)
        self.body.addStretch(1)
        self.body.addWidget(PageFooter())

    def links(self) -> dict[str, InstrumentLink]:
        return {link.task_id: link for s in self.sections for link in s.links}

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        m = page_margins(self.width())
        self.body.setContentsMargins(m, 24, m, 0)
