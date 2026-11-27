"""The Selvedge rail (the prototype's ``.rail``).

Monogram and "HRFlow" in Georgia; the workspace line (the job you are working on, from the local
operations store, never an invented office); three groups (Reconciliation, Period control,
Workspace) on a thin vertical warp line; the selected page carries the woven two-strand thread that
glides from item to item; a plain count on the Inbox; and at the foot the collapse control and the
local-workspace card (the optional reviewer label from Settings, or the offline promise).
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QFont,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from hrflow.app.history import History, RunRecord
from hrflow.app.tasks import GROUPS
from hrflow.i18n import is_rtl, tr
from hrflow.ui import marks, motion, theme
from hrflow.ui.theme import SIDEBAR_COLLAPSED, SIDEBAR_EXPANDED

ITEM_HEIGHT = 42  # handoff: 42 px minimum row height on wide windows

# kept for callers that colour by page
HUES = {
    "home": "sec",
    "inbox": "key",
    "reconcile": "iris",
    "review": "sec",
    "operations": "gold",
    "tools": "sec",
    "settings": "muted",
}

# Pages grouped by what they work on (the tool groups, reached from the Tools directory).
CATEGORIES: list[tuple[str, tuple[str, ...]]] = [
    ("navcat.files", ("inspect", "compare")),
    ("navcat.people", ("employees", "attendance", "expiry")),
    ("navcat.pay", ("payroll", "reports")),
]

# shell(): the seven pages and the groups they sit in
RAIL = (
    ("rail.group.reconciliation", ("home", "inbox", "reconcile", "review")),
    ("rail.group.period", ("operations",)),
    ("rail.group.workspace", ("tools", "settings")),
)
LABELS = {
    "home": "nav.home",
    "inbox": "nav.inbox",
    "reconcile": "nav.reconcile",
    "review": "nav.review",
    "operations": "nav.operations",
    "tools": "nav.tools",
    "settings": "nav.settings",
}


@dataclass
class NavStatus:
    text: str
    tone: str
    count: int


def group_status(records: list[RunRecord], task_ids: tuple[str, ...]) -> NavStatus | None:
    """Status of a tool group from its most recent run (records are newest first)."""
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


# ---------------------------------------------------------------------------- items
class NavItem(QAbstractButton):
    """One page: glyph, label, optional count; selected = tinted row, key glyph, weight 630."""

    def __init__(self, key: str, text: str, icon_name: str) -> None:
        super().__init__()
        self.key = key
        self.label_text = text
        self.full_text = text.replace("&", "&&")
        self.icon_name = icon_name
        self.hue = HUES.get(key, "sec")
        self.status: NavStatus | None = None
        self.badge_rect: QRectF | None = None
        self.disclosure: bool | None = None
        self.collapsed = False
        self.setText(self.full_text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(text)
        self.setToolTip(text)
        self.hover = motion.HoverProgress(self, 140)  # hover and selection settle in 140 ms
        self._kb_focus = False

    def set_collapsed(self, collapsed: bool) -> None:
        self.collapsed = collapsed
        self.setText("" if collapsed else self.full_text)
        self.update()

    def set_status(self, status: NavStatus | None) -> None:
        self.status = status
        self.setToolTip(self.label_text + (f" · {status.text}" if status else ""))
        self.setAccessibleDescription(status.text if status else "")
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(190, ITEM_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(SIDEBAR_COLLAPSED - 24 - 6, ITEM_HEIGHT)  # fits between the folded rail's margins

    def enterEvent(self, e) -> None:
        self.hover.to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        self.hover.to(0.0)
        super().leaveEvent(e)

    def mousePressEvent(self, e: QMouseEvent) -> None:
        super().mousePressEvent(e)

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

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        r = QRectF(self.rect())
        rtl = is_rtl()
        on = self.isChecked()
        h = self.hover.value
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.qcolor("nav_sel"))
            p.drawRoundedRect(r, 3, 3)
        elif h > 0.01:
            c = theme.qcolor("band")
            c.setAlphaF(h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(r, 5, 5)
        size = 20 if self.collapsed else 23  # handoff: 23 px glyphs on the wide rail
        edge = r.right() - 12 - size if rtl else r.left() + 12
        gx = (r.width() - size) / 2 if self.collapsed else edge
        tone = "key" if on else ("text" if h > 0.5 else "muted")
        p.drawPixmap(QPointF(gx, (r.height() - size) / 2), marks.nav_glyph(self.icon_name, tone, size))
        if not self.collapsed:
            f = theme.ui_font(15, QFont.Weight.DemiBold if on else QFont.Weight.Normal)
            count_w = 0.0
            mark = 18.0 if on else 0.0  # room for the row's own trailing woven mark
            if self.status is not None and self.status.count:
                cf = theme.ui_font(13)
                text = f"{self.status.count:,}"
                count_w = QFontMetrics(cf).horizontalAdvance(text) + 9
                p.setFont(cf)
                p.setPen(theme.qcolor("text" if on else "muted"))
                cr = (
                    QRectF(r.left() + 9 + mark, 0, count_w, r.height())
                    if rtl
                    else QRectF(r.right() - 9 - mark - count_w, 0, count_w, r.height())
                )
                p.drawText(cr, Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignCenter, text)
                count_w += mark
            else:
                count_w = mark
            p.setFont(f)
            p.setPen(theme.qcolor("text") if (on or h > 0.5) else theme.qcolor("muted"))
            if rtl:
                left = r.left() + 12 + count_w
                text_r = QRectF(left, 0, gx - 12 - left, r.height())
                side = Qt.AlignmentFlag.AlignRight
            else:
                left = gx + size + 12
                text_r = QRectF(left, 0, r.right() - 12 - count_w - left, r.height())
                side = Qt.AlignmentFlag.AlignLeft
            txt = QFontMetrics(f).elidedText(
                self.label_text, Qt.TextElideMode.ElideRight, int(text_r.width())
            )
            p.drawText(text_r, Qt.AlignmentFlag.AlignAbsolute | side | Qt.AlignmentFlag.AlignVCenter, txt)
        elif self.status is not None and self.status.count:
            cf = theme.ui_font(10.5, QFont.Weight.DemiBold)
            text = str(self.status.count) if self.status.count < 100 else "99+"
            w = max(16.0, QFontMetrics(cf).horizontalAdvance(text) + 8.0)
            bx = gx - w / 2 + 2 if rtl else gx + size - w / 2 - 2
            badge = QRectF(min(max(bx, 0), r.width() - w), 2, w, 15)
            self.badge_rect = badge
            p.setPen(QPen(theme.qcolor("side"), 2))
            p.setBrush(theme.qcolor("band"))
            p.drawRoundedRect(badge, 7, 7)
            p.setFont(cf)
            p.setPen(theme.qcolor("text"))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)
        if self.hasFocus() and self._kb_focus:
            p.setPen(QPen(theme.qcolor("key"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(2, 2, -2, -2), 3, 3)
        p.end()


class NavIndicator(QWidget):
    """The selected row's own trailing woven mark (12 px); it glides to the next selection (.46 s)."""

    W, H = 12, 26

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.resize(self.W, self.H)

    def glide_to(self, rect: QRect, color=None, animate: bool = True) -> None:
        target = QRect(rect.x(), rect.center().y() - self.H // 2 + 1, self.W, self.H)
        if not animate or motion.reduced() or not self.isVisible() or self.geometry().isEmpty():
            motion._keep(self, None, "_glide")
            self.setGeometry(target)
            self.show()
            self.raise_()
            self.update()
            return
        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setStartValue(self.geometry())
        anim.setEndValue(target)
        anim.setDuration(460)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        motion._keep(self, anim, "_glide")
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self.raise_()

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        marks.paint_nav_thread(p, QRectF(0.5, 1, self.W - 1, self.H - 2))
        p.end()


class _Warp(QWidget):
    """The rail's item host. The handoff removed the fine vertical rule that ran beside every item:
    the selected row now carries its own mark, and thin rules end each named group."""


class BrandMark(QPushButton):
    """The HRFlow monogram (two woven chevrons)."""

    def __init__(self, size: int = 36) -> None:
        super().__init__()
        self.setFixedSize(size, int(size * 38 / 36))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self.setStyleSheet(
            f"border: none; background: transparent; padding: 0; min-height: {self.height()}px;"
            f" max-height: {self.height()}px;"
        )

    def paintEvent(self, e: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        marks.paint_monogram(p, QRectF(0, (self.height() - w) / 2, w, w))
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
        lay.setContentsMargins(12, 26, 12, 16)
        lay.setSpacing(0)

        brand = QHBoxLayout()
        brand.setContentsMargins(7, 0, 7, 0)
        brand.setSpacing(10)
        self.logo = BrandMark(36)
        self.logo.setToolTip(tr("nav.toggle"))
        self.logo.clicked.connect(self._logo_clicked)
        brand.addWidget(self.logo)
        self.brand = QLabel("HRFlow")
        self.brand.setProperty("role", "brand")
        self.brand.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        brand.addWidget(self.brand, 1)
        lay.addLayout(brand)

        self.firm = QFrame()
        self.firm.setObjectName("RailFirm")
        fl = QVBoxLayout(self.firm)
        fl.setContentsMargins(9, 24, 9, 14)
        fl.setSpacing(1)
        self.firm_title = QLabel(tr("rail.firm_title"))
        self.firm_title.setWordWrap(True)
        self.firm_sub = QLabel(tr("rail.firm_sub"))
        self.firm_sub.setProperty("role", "caption")
        self.firm_sub.setWordWrap(True)
        fl.addWidget(self.firm_title)
        fl.addWidget(self.firm_sub)
        lay.addWidget(self.firm)
        self._firm_rule = QFrame()
        self._firm_rule.setProperty("surface", "divider")
        self._firm_rule.setFixedHeight(1)
        self._firm_wrap = QHBoxLayout()
        self._firm_wrap.setContentsMargins(9, 0, 9, 0)
        self._firm_wrap.addWidget(self._firm_rule)
        lay.addLayout(self._firm_wrap)
        lay.addSpacing(12)

        self.nav_scroll = QScrollArea()
        self.nav_scroll.setWidgetResizable(True)
        self.nav_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = _Warp()
        self.host.setObjectName("Transparent")
        hl = QVBoxLayout(self.host)
        self.host_lay = hl
        self._host_margins()
        hl.setSpacing(1)
        self.nav_scroll.setWidget(self.host)
        lay.addWidget(self.nav_scroll, 1)

        self.buttons: dict[str, NavItem] = {}
        self.headers: list[QWidget] = []
        self._group_tasks = {g: tasks for g, _t, _i, tasks in GROUPS}
        self.tool_keys = [g for g, _t, _i, _tasks in GROUPS]
        for gi, (title, keys) in enumerate(RAIL):
            self._group(hl, tr(title), first=gi == 0)
            for k in keys:
                self._add(hl, k, tr(LABELS[k]), k)
        hl.addStretch(1)
        self.indicator = NavIndicator(self.host)
        self.indicator.hide()
        self.tools_btn = self.buttons["tools"]  # compatibility
        self.tools_open = False

        foot = QFrame()
        foot.setObjectName("RailFoot")
        self.foot = foot
        ft = QVBoxLayout(foot)
        ft.setContentsMargins(0, 10, 0, 0)
        ft.setSpacing(6)
        self.toggle = QPushButton()
        self.toggle.setProperty("variant", "nav")
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.clicked.connect(self.toggle_collapsed)
        self.toggle.setIconSize(QSize(20, 20))
        ft.addWidget(self.toggle)
        who = QHBoxLayout()
        who.setContentsMargins(6, 6, 6, 0)
        who.setSpacing(10)
        self.badge = QLabel()
        self.badge.setFixedSize(32, 32)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        who.addWidget(self.badge)
        wl = QVBoxLayout()
        wl.setSpacing(0)
        self.offline = QLabel(tr("nav.offline_title"))
        self.offline.setWordWrap(True)
        self.offline_sub = QLabel(tr("nav.offline_sub"))
        self.offline_sub.setProperty("role", "small")
        self.offline_sub.setWordWrap(True)
        wl.addWidget(self.offline)
        wl.addWidget(self.offline_sub)
        self.who_text = QWidget()
        self.who_text.setLayout(wl)
        who.addWidget(self.who_text, 1)
        ft.addLayout(who)
        self.offline_pill = foot  # compatibility: the offline promise lives in the foot card
        lay.addWidget(foot)

        self.selected = ""
        self.inbox_count = 0
        self._reviewer = ""
        self.setFixedWidth(self.collapsed_width if collapsed else self.expanded_width)
        self.restyle()
        self.refresh_badges()
        self._apply_collapsed()

    # building ---------------------------------------------------------------------
    def _group(self, lay: QVBoxLayout, text: str, first: bool = False) -> None:
        box = QFrame()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(12, 13 if first else 9, 12, 2)
        bl.setSpacing(0)
        if not first:
            rule = QFrame()
            rule.setProperty("surface", "divider")
            rule.setFixedHeight(1)
            bl.addWidget(rule)
            bl.addSpacing(10)
        lab = QLabel(text)
        lab.setProperty("role", "small")
        lab.setObjectName("NavGroup")
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(lab)
        tail = QFrame()
        tail.setProperty("surface", "divider")
        tail.setFixedHeight(1)
        tail.setProperty("navgroup_rule", True)
        row.addWidget(tail, 1, Qt.AlignmentFlag.AlignVCenter)  # the group's own thin rule
        bl.addLayout(row)
        self.headers.append(lab)
        box.setProperty("navgroup", True)
        self._groups = getattr(self, "_groups", [])
        self._groups.append((box, lab, first))
        lay.addWidget(box)

    def _add(self, lay: QVBoxLayout, key: str, text: str, icon_name: str) -> None:
        b = NavItem(key, text, icon_name)
        b.clicked.connect(lambda _c=False, k=key: self.navigate.emit(k))
        self.buttons[key] = b
        lay.addWidget(b)

    def restyle(self) -> None:
        t = theme.TOKENS[theme.current()]
        self.firm_title.setStyleSheet(f"color: {t['text']}; font-weight: 600; font-size: {theme.px(15)}pt;")
        self.firm_sub.setStyleSheet(f"color: {t['muted']}; font-size: {theme.px(14)}pt;")
        self.foot.setStyleSheet(f"QFrame#RailFoot {{ border: none; border-top: 1px solid {t['line']}; }}")
        self.badge.setStyleSheet(
            f"background: {t['band']}; color: {t['sec']}; border: 1px solid {t['line']}; border-radius: 16px;"
            f" font-size: {theme.px(12)}pt;"
        )
        self.offline.setStyleSheet(f"font-size: {theme.px(13)}pt;")
        for lab in self.headers:
            lab.setStyleSheet(f"color: {t['muted']}; font-size: {theme.px(12)}pt; letter-spacing: 0.4px;")
        self._update_toggle()
        self._update_badge()

    def _update_toggle(self) -> None:
        self.toggle.setIcon(marks.nav_glyph("collapse", "muted", 20))
        text = tr("rail.expand") if self.collapsed else tr("rail.collapse")
        self.toggle.setText("" if self.collapsed else text)
        self.toggle.setToolTip(text)
        self.toggle.setAccessibleName(text)

    def _update_badge(self) -> None:
        name = self._reviewer.strip()
        if name:
            parts = [w for w in name.split() if w]
            initials = "".join(w[0] for w in parts[:2]).upper()
            self.badge.setText(initials)
            self.offline.setText(name)
            self.offline_sub.setText(tr("rail.reviewer"))
        else:
            self.badge.setText("◇")
            self.offline.setText(tr("nav.offline_title"))
            self.offline_sub.setText(tr("nav.offline_sub"))

    # state --------------------------------------------------------------------------
    def set_workspace(self, title: str, sub: str) -> None:
        """The workspace line under the brand: the job in hand, or the plain local workspace."""
        self.firm_title.setText(title or tr("rail.firm_title"))
        self.firm_sub.setText(sub or tr("rail.firm_sub"))

    def set_reviewer(self, name: str) -> None:
        self._reviewer = name or ""
        self._update_badge()

    def refresh_badges(self) -> None:
        """Tool statuses now live in the Tools directory; the rail shows only the Inbox count."""
        return

    def set_tools_open(self, on: bool) -> None:  # compatibility: the tools are one directory page
        self.tools_open = on

    def set_inbox_count(self, n: int) -> None:
        """Open cases waiting for a decision, shown on the Inbox item."""
        self.inbox_count = n
        b = self.buttons.get("inbox")
        if b is not None:
            b.set_status(NavStatus(tr("navb.waiting", n=n), "key", n) if n else None)

    def select(self, key: str) -> None:
        if key in self.tool_keys:
            key = "tools"
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        first = not self.selected
        self.selected = key
        self._place_indicator(animate=not first)

    def _place_indicator(self, animate: bool = True) -> None:
        b = self.buttons.get(self.selected)
        if b is None or (not b.isVisible() and self.isVisible()):
            self.indicator.hide()
            return
        g = b.geometry()
        # at the trailing end of the selected row, mirrored in Arabic
        x = g.left() + 6 if is_rtl() else g.right() - 6 - NavIndicator.W
        if self.collapsed:  # .fold .navthread sits at the item's own edge
            x = self.host.width() - NavIndicator.W if is_rtl() else 0
        self.indicator.glide_to(QRect(x, g.y(), NavIndicator.W, g.height()), None, animate)

    def resizeEvent(self, e: QResizeEvent) -> None:
        super().resizeEvent(e)
        QTimer.singleShot(0, lambda: self._place_indicator(animate=False))

    def showEvent(self, e) -> None:
        super().showEvent(e)
        QTimer.singleShot(0, lambda: self._place_indicator(animate=False))

    def _logo_clicked(self) -> None:
        if self.collapsed:
            self.toggle_collapsed()

    def _host_margins(self) -> None:
        if getattr(self, "collapsed", False):
            self.host_lay.setContentsMargins(3, 0, 3, 0)  # the folded rail keeps every item whole
        elif is_rtl():
            self.host_lay.setContentsMargins(2, 0, 12, 0)
        else:
            self.host_lay.setContentsMargins(12, 0, 2, 0)

    def _apply_collapsed(self) -> None:
        self._host_margins()
        for b in self.buttons.values():
            b.set_collapsed(self.collapsed)
        for w in (self.brand, self.firm, self._firm_rule, self.who_text):
            w.setVisible(not self.collapsed)
        for _box, lab, _first in getattr(self, "_groups", []):
            lab.setVisible(not self.collapsed)
        self._update_toggle()
        QTimer.singleShot(0, lambda: self._place_indicator(animate=False))

    def set_collapsed(self, collapsed: bool, animate: bool = True) -> None:
        if collapsed == self.collapsed:
            return
        self.collapsed = collapsed
        target = self.collapsed_width if collapsed else self.expanded_width
        if collapsed:
            self._apply_collapsed()
        if animate:
            motion.animate_width(self, target, 360, self._apply_collapsed)
        else:
            self.setFixedWidth(target)
            self._apply_collapsed()

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self.collapsed)
        self.user_toggled.emit(self.collapsed)


__all__ = ["BrandMark", "NavItem", "NavStatus", "Sidebar", "group_status"]
