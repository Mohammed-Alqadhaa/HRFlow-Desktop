"""Sidebar navigation ("Elegant Sidebar").

A refined list: every page has its own colour and a tinted icon tile, pages are grouped by
what they work on, a glowing band glides to the selected page (and takes on its colour),
and a small pill shows the page's live status, for example "14 to review". The status
comes only from the user's own local run history (task, error and review counts - never
cell values).
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from hrflow.app.history import History, RunRecord
from hrflow.app.tasks import GROUPS
from hrflow.i18n import is_rtl, tr
from hrflow.ui import icons, motion, theme
from hrflow.ui.components import icon_button, label
from hrflow.ui.paint import IconChip, glow, mix, with_alpha
from hrflow.ui.theme import SIDEBAR_COLLAPSED, SIDEBAR_EXPANDED

ITEM_HEIGHT = 42

# Each page keeps one colour everywhere in the menu (icon tile, selection band, glow).
HUES = {
    "home": "accent",
    "operations": "hue_violet",
    "inbox": "hue_amber",
    "reconcile": "hue_teal",
    "inspect": "hue_violet",
    "attendance": "hue_teal",
    "employees": "hue_blue",
    "compare": "hue_amber",
    "payroll": "hue_green",
    "expiry": "hue_pink",
    "reports": "hue_orange",
    "settings": "text2",
}

# Pages grouped by what they work on (order inside the menu).
CATEGORIES: list[tuple[str, tuple[str, ...]]] = [
    ("navcat.files", ("inspect", "compare")),
    ("navcat.people", ("employees", "attendance", "expiry")),
    ("navcat.pay", ("payroll", "reports")),
]


@dataclass
class NavStatus:
    text: str
    tone: str
    count: int


def group_status(records: list[RunRecord], task_ids: tuple[str, ...]) -> NavStatus | None:
    """Status of a page from its most recent run (records are newest first)."""
    latest = next((r for r in records if r.task in task_ids), None)
    if latest is None:
        return None
    errors, review = latest.counts.get("error", 0), latest.counts.get("review", 0)
    if errors:
        return NavStatus(
            tr("navb.error_one") if errors == 1 else tr("navb.errors", n=errors), "error", errors
        )
    if review:
        return NavStatus(tr("navb.review", n=review), "amber", review)
    return NavStatus(tr("navb.clean"), "success", 0)


def _font(base: QFont, pt: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(base)
    f.setPointSizeF(pt)
    f.setWeight(weight)
    return f


# ---------------------------------------------------------------------------- items
class NavItem(QAbstractButton):
    """One page in the menu, fully painted; animates hover, press and selection."""

    def __init__(self, key: str, text: str, icon_name: str) -> None:
        super().__init__()
        self.key = key
        self.label_text = text
        self.full_text = text.replace("&", "&&")
        self.icon_name = icon_name
        self.hue = HUES.get(key, "accent")
        self.status: NavStatus | None = None
        self.collapsed = False
        self.setText(self.full_text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # may shrink to the collapsed width (the button default would keep sizeHint as minimum)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(text)
        self.setToolTip(text)
        self.hover = motion.HoverProgress(self, 150)
        self.on = 0.0
        self.press = 0.0
        self._kb_focus = False
        self.toggled.connect(self._animate_check)

    # state --------------------------------------------------------------------
    def set_collapsed(self, collapsed: bool) -> None:
        self.collapsed = collapsed
        self.setText("" if collapsed else self.full_text)
        self.update()

    def set_status(self, status: NavStatus | None) -> None:
        self.status = status
        self.setToolTip(self.label_text + (f" · {status.text}" if status else ""))
        self.setAccessibleDescription(status.text if status else "")
        self.update()

    def _animate_check(self, on: bool) -> None:
        def step(v: object) -> None:
            self.on = float(v)  # type: ignore[arg-type]
            self.update()

        motion.tween(self, self.on, 1.0 if on else 0.0, motion.SLOW, step, key="_nav_on")

    def sizeHint(self) -> QSize:
        return QSize(200, ITEM_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(40, ITEM_HEIGHT)

    # interaction ----------------------------------------------------------------
    def enterEvent(self, e) -> None:
        self.hover.to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        self.hover.to(0.0)
        super().leaveEvent(e)

    def _set_press(self, v: object) -> None:
        self.press = float(v)  # type: ignore[arg-type]
        self.update()

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            motion.tween(self, self.press, 1.0, motion.FAST, self._set_press, key="_nav_press")
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        motion.tween(self, self.press, 0.0, motion.NORMAL, self._set_press, key="_nav_press")
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e) -> None:
        self._kb_focus = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(e)

    def focusOutEvent(self, e) -> None:
        self._kb_focus = False
        super().focusOutEvent(e)

    # painting -------------------------------------------------------------------
    def _tile(self, p: QPainter, rect: QRectF) -> None:
        """Icon tile: tinted when idle, filled with the page colour when selected."""
        hue = theme.qcolor(self.hue)
        dark = theme.current() == "dark"
        h, on = self.hover.value, self.on
        if on > 0.01:
            glow(p, rect.center(), rect.width() * 0.95, hue, int((80 if dark else 55) * on))
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        g.setColorAt(0.0, with_alpha(hue, int((52 if dark else 40) + 26 * h)))
        g.setColorAt(1.0, with_alpha(hue, int((20 if dark else 16) + 14 * h)))
        p.setPen(QPen(with_alpha(hue, int((70 if dark else 60) + 50 * h)), 1))
        p.setBrush(g)
        p.drawRoundedRect(rect, 8, 8)
        if on > 0.01:
            p.save()
            p.setOpacity(on)
            solid = QLinearGradient(rect.topLeft(), rect.bottomRight())
            solid.setColorAt(0.0, hue.lighter(118))
            solid.setColorAt(1.0, hue.darker(125))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(solid)
            p.drawRoundedRect(rect, 8, 8)
            hl = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.center().y()))
            hl.setColorAt(0.0, QColor(255, 255, 255, 70))  # glassy top highlight
            hl.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(hl)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 7, 7)
            p.restore()
        tone = "#FFFFFF" if on > 0.5 else (self.hue if self.hue != "accent" else "accent_fg")
        px = 15
        p.drawPixmap(
            QPointF(rect.center().x() - px / 2, rect.center().y() - px / 2),
            icons.pixmap(self.icon_name, tone, px),
        )

    def _pill(self, p: QPainter, edge: float, cy: float, rtl: bool) -> float:
        """Status pill at the trailing edge; returns the space it used."""
        st = self.status
        if st is None:
            return 0.0
        f = _font(self.font(), 7.6, QFont.Weight.DemiBold)
        text = st.text if st.count == 0 else f"{st.count:,}"
        w = QFontMetrics(f).horizontalAdvance(text) + 14
        rect = QRectF(edge if rtl else edge - w, cy - 9, w, 18)
        c = theme.qcolor(st.tone)
        dark = theme.current() == "dark"
        p.setPen(QPen(with_alpha(c, 90 if dark else 70), 1))
        p.setBrush(with_alpha(c, 38 if dark else 26))
        p.drawRoundedRect(rect, 9, 9)
        p.setFont(f)
        p.setPen(c if dark else c.darker(115))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        return w

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        r = QRectF(self.rect())
        rtl = is_rtl()
        h, on = self.hover.value, self.on
        if h > 0.01 and on < 0.99:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.qcolor("subtle_hover", int(255 * h * (1 - on))))
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 10, 10)
        size = 28 - 2 * self.press
        if self.collapsed:
            tile = QRectF((r.width() - size) / 2, (r.height() - size) / 2, size, size)
        else:
            x = r.right() - 10 - size if rtl else r.left() + 10
            tile = QRectF(x, (r.height() - size) / 2, size, size)
        self._tile(p, tile)
        if self.collapsed:
            if self.status is not None:  # status dot on the tile corner
                p.setPen(QPen(theme.qcolor("sidebar"), 2))
                p.setBrush(theme.qcolor(self.status.tone))
                p.drawEllipse(QPointF(tile.left() if rtl else tile.right(), tile.top()), 4, 4)
        else:
            shift = 2.0 * h * (1 - on)  # the label leans in slightly on hover
            used = self._pill(p, r.left() + 10 if rtl else r.right() - 10, r.center().y(), rtl)
            f = _font(self.font(), 9.8, QFont.Weight.DemiBold if on > 0.5 else QFont.Weight.Normal)
            p.setFont(f)
            p.setPen(mix(theme.qcolor("text2"), theme.qcolor("text"), max(h, on)))
            pad = used + (8 if used else 0)
            if rtl:
                left = r.left() + 10 + pad
                text_r = QRectF(left, 0, tile.left() - 12 - left - shift, r.height())
                side = Qt.AlignmentFlag.AlignRight
            else:
                left = tile.right() + 12 + shift
                text_r = QRectF(left, 0, r.right() - 10 - pad - left, r.height())
                side = Qt.AlignmentFlag.AlignLeft
            txt = QFontMetrics(f).elidedText(
                self.label_text, Qt.TextElideMode.ElideRight, int(text_r.width())
            )
            # absolute alignment: Qt would otherwise mirror left/right again in Arabic
            p.drawText(text_r, Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter, txt)
        if self.hasFocus() and self._kb_focus:
            p.setPen(QPen(theme.qcolor("focus"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(2, 2, -2, -2), 10, 10)
        p.end()


class NavIndicator(QWidget):
    """The selection band behind the menu items; glides and changes colour with the selection."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.color = theme.qcolor("accent")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def _set_color(self, c: object) -> None:
        self.color = QColor(c)
        self.update()

    def glide_to(self, rect: QRect, color: QColor, animate: bool = True) -> None:
        if not animate or motion.reduced() or not self.isVisible() or self.geometry().isEmpty():
            self.setGeometry(rect)
            self.color = color
            self.show()
            self.update()
            return
        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setStartValue(self.geometry())
        anim.setEndValue(rect)
        anim.setDuration(motion.ENTRANCE)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        motion._keep(self, anim, "_glide")
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        motion.tween(self, QColor(self.color), QColor(color), motion.ENTRANCE, self._set_color, key="_hue")

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        c = self.color
        dark = theme.current() == "dark"
        rtl = is_rtl()
        g = QLinearGradient(r.topRight() if rtl else r.topLeft(), r.topLeft() if rtl else r.topRight())
        g.setColorAt(0.0, with_alpha(c, 64 if dark else 40))
        g.setColorAt(0.65, with_alpha(c, 16 if dark else 10))
        g.setColorAt(1.0, with_alpha(c, 6 if dark else 4))
        p.setBrush(g)
        p.setPen(QPen(with_alpha(c, 60 if dark else 50), 1))
        p.drawRoundedRect(r, 10, 10)
        bar_h = r.height() - 16
        x = r.right() - 3 if rtl else r.left() + 0.5
        glow(p, QPointF(x + 1.5, r.center().y()), 16, c, 90 if dark else 60)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(x, r.center().y() - bar_h / 2, 3, bar_h), 1.5, 1.5)
        p.end()


class BrandMark(QPushButton):
    """The HRFlow mark: a violet tile with a checked-list glyph."""

    def __init__(self, size: int = 32) -> None:
        super().__init__()
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        # pin the size in the style sheet too: the global QPushButton min-height would override it
        self.setStyleSheet(
            f"border: none; background: transparent; padding: 0; min-height: {size}px; max-height: {size}px;"
        )

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0.0, theme.qcolor("violet"))
        g.setColorAt(1.0, theme.qcolor("accent_pressed"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, r.width() * 0.28, r.width() * 0.28)
        p.setPen(
            QPen(
                QColor(255, 255, 255, 235),
                1.8,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        w = r.width()
        x0, y0 = r.left() + w * 0.24, r.top() + w * 0.3
        p.drawLine(QPointF(x0, y0), QPointF(x0 + w * 0.36, y0))
        p.drawLine(QPointF(x0, y0 + w * 0.2), QPointF(x0 + w * 0.24, y0 + w * 0.2))
        p.drawLine(QPointF(x0, y0 + w * 0.4), QPointF(x0 + w * 0.16, y0 + w * 0.4))
        path = QPainterPath(QPointF(x0 + w * 0.34, y0 + w * 0.32))
        path.lineTo(QPointF(x0 + w * 0.42, y0 + w * 0.4))
        path.lineTo(QPointF(x0 + w * 0.56, y0 + w * 0.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


# ---------------------------------------------------------------------------- sidebar
class Sidebar(QWidget):
    navigate = Signal(str)
    user_toggled = Signal(bool)

    def __init__(self, collapsed: bool, history: History | None = None) -> None:
        super().__init__()
        self.setObjectName("Sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.history = history
        self.collapsed = collapsed
        self.expanded_width = SIDEBAR_EXPANDED
        self.collapsed_width = SIDEBAR_COLLAPSED
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 18, 12, 14)
        lay.setSpacing(4)

        brand = QHBoxLayout()
        brand.setContentsMargins(4, 0, 0, 14)
        brand.setSpacing(10)
        self.logo = BrandMark(30)
        self.logo.setToolTip(tr("nav.toggle"))
        self.logo.clicked.connect(self._logo_clicked)
        brand.addWidget(self.logo)
        self.brand = label("HRFlow", "brand")
        brand.addWidget(self.brand, 1)
        self.toggle = icon_button("chevron_left", tr("nav.toggle"), self.toggle_collapsed, 30)
        brand.addWidget(self.toggle)
        lay.addLayout(brand)

        # the items scroll on very small screens; the indicator lives with them
        self.nav_scroll = QScrollArea()
        self.nav_scroll.setWidgetResizable(True)
        self.nav_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.host.setObjectName("Transparent")
        hl = QVBoxLayout(self.host)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(3)
        self.nav_scroll.setWidget(self.host)
        lay.addWidget(self.nav_scroll, 1)
        self.indicator = NavIndicator(self.host)
        self.indicator.hide()

        self.buttons: dict[str, NavItem] = {}
        self.headers: list[QWidget] = []
        groups = {g: (title, icon_name, tasks) for g, title, icon_name, tasks in GROUPS}
        self._group_tasks = {g: tasks for g, (_t, _i, tasks) in groups.items()}
        self._overline(hl, tr("nav.main_menu"), first=True)
        self._add(hl, "home", tr("nav.home"), "dashboard")
        self._add(hl, "inbox", tr("nav.inbox"), "check")
        self._add(hl, "reconcile", tr("nav.reconcile"), "merge")
        self._add(hl, "operations", tr("nav.operations"), "calendar")
        # single-file tools are one click away, not in the way: folded until asked for
        self._overline(hl, tr("nav.tools"))
        self.tools_btn = NavItem("tools", tr("nav.all_tools"), "more")
        self.tools_btn.setCheckable(False)
        self.tools_btn.clicked.connect(lambda _c=False: self.set_tools_open(not self.tools_open))
        hl.addWidget(self.tools_btn)
        self.tool_keys = [k for _cat, keys in CATEGORIES for k in keys]
        for k in self.tool_keys:
            title, icon_name, _tasks = groups[k]
            self._add(hl, k, tr(title), icon_name)
        self.tools_open: bool = True
        self.inbox_count = 0
        self.set_tools_open(False)
        hl.addStretch(1)
        self._add(hl, "settings", tr("nav.settings"), "settings")

        self.offline_pill = QFrame()
        self.offline_pill.setProperty("surface", "chip")
        self.offline_pill.setToolTip(tr("app.offline"))
        off = QHBoxLayout(self.offline_pill)
        off.setContentsMargins(10, 9, 10, 9)
        off.setSpacing(10)
        self.offline_icon = IconChip("lock", "success", 30, 15)
        off.addWidget(self.offline_icon)
        names = QVBoxLayout()
        names.setSpacing(0)
        self.offline = label(tr("nav.offline_title"), "body")
        self.offline_sub = label(tr("nav.offline_sub"), "caption")
        names.addWidget(self.offline)
        names.addWidget(self.offline_sub)
        off.addLayout(names, 1)
        lay.addSpacing(6)
        lay.addWidget(self.offline_pill)

        self.selected = ""
        self.setFixedWidth(self.collapsed_width if collapsed else self.expanded_width)
        self.refresh_badges()
        self._apply_collapsed()

    # building ---------------------------------------------------------------------
    def _overline(self, lay: QVBoxLayout, text: str, first: bool = False) -> None:
        if not first:
            lay.addSpacing(10)
        lab = label(text.upper() if not is_rtl() else text, "overline")
        lab.setContentsMargins(12, 2, 12, 4)
        lay.addWidget(lab)
        self.headers.append(lab)

    def _add(self, lay: QVBoxLayout, key: str, text: str, icon_name: str) -> None:
        b = NavItem(key, text, icon_name)
        b.clicked.connect(lambda _c=False, k=key: self.navigate.emit(k))
        self.buttons[key] = b
        lay.addWidget(b)

    # state --------------------------------------------------------------------------
    def refresh_badges(self) -> None:
        records = self.history.load() if self.history is not None else []
        for key, b in self.buttons.items():
            tasks = self._group_tasks.get(key)
            if key == "inbox":
                continue  # set from the operations store, see set_inbox_count
            b.set_status(group_status(records, tasks) if tasks else None)

    def set_tools_open(self, on: bool) -> None:
        if on == self.tools_open:
            return
        self.tools_open = on
        for k in self.tool_keys:
            self.buttons[k].setVisible(on)
        self.tools_btn.setToolTip(tr("nav.all_tools"))
        QTimer.singleShot(0, lambda: self._place_indicator(animate=False))

    def set_inbox_count(self, n: int) -> None:
        """Critical cases waiting for a decision, shown on the Inbox item."""
        self.inbox_count = n
        b = self.buttons.get("inbox")
        if b is not None:
            b.set_status(NavStatus(tr("navb.waiting", n=n), "error", n) if n else None)

    def select(self, key: str) -> None:
        if key in self.tool_keys:
            self.set_tools_open(True)
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        first = not self.selected
        self.selected = key
        self._place_indicator(animate=not first)

    def _place_indicator(self, animate: bool = True) -> None:
        b = self.buttons.get(self.selected)
        if b is None or (not b.isVisible() and self.isVisible()):
            return
        self.indicator.lower()
        self.indicator.glide_to(b.geometry(), theme.qcolor(b.hue), animate)

    def resizeEvent(self, e: QResizeEvent) -> None:
        super().resizeEvent(e)
        QTimer.singleShot(0, lambda: self._place_indicator(animate=False))

    def showEvent(self, e) -> None:
        super().showEvent(e)
        QTimer.singleShot(0, lambda: self._place_indicator(animate=False))

    def _logo_clicked(self) -> None:
        if self.collapsed:
            self.toggle_collapsed()

    def _apply_collapsed(self) -> None:
        for b in (*self.buttons.values(), self.tools_btn):
            b.set_collapsed(self.collapsed)
        for w in (self.brand, self.toggle, self.offline, self.offline_sub, *self.headers):
            w.setVisible(not self.collapsed)
        self.offline_pill.setProperty("surface", "flat" if self.collapsed else "chip")
        self.offline_pill.style().unpolish(self.offline_pill)
        self.offline_pill.style().polish(self.offline_pill)
        QTimer.singleShot(0, lambda: self._place_indicator(animate=False))

    def set_collapsed(self, collapsed: bool, animate: bool = True) -> None:
        if collapsed == self.collapsed:
            return
        self.collapsed = collapsed
        target = self.collapsed_width if collapsed else self.expanded_width
        if collapsed:
            self._apply_collapsed()
        if animate:
            motion.animate_width(self, target, motion.SLOW, self._apply_collapsed)
        else:
            self.setFixedWidth(target)
            self._apply_collapsed()

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self.collapsed)
        self.user_toggled.emit(self.collapsed)


__all__ = ["BrandMark", "NavItem", "NavStatus", "Sidebar", "group_status"]
