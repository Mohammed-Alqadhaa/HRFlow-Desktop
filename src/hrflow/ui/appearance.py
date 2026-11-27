"""Settings > Appearance (the prototype's ``newSettings``): the finish shelf and the appearance preview.

Each finish is a small swatch: its page colour, its rail strip, four threads in its own employee,
payroll, attendance and exception colours, and one living star. The preview on the side shows the
chosen finish on a real open case when one exists (otherwise only the threads and their meanings).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from hrflow.i18n import is_rtl, language, tr
from hrflow.ui import motion, svgpath, theme
from hrflow.ui.stars import StarField


def _fabric_paths() -> list[str]:
    return [
        f"M2 {5 + k * 6} C32 {5 + k * 6} 36 {22 - k * 4} 57 {11 + k * 2} S84 {7 + k * 3} 107 {7 + k * 3}"
        for k in range(4)
    ]


class ThemeChoice(QAbstractButton):
    """.themechoice: the swatch (.sample.miniature) over the finish's name, ✓ when chosen."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        label = theme.finish_label(name, language())
        self.setText(label)
        self.setAccessibleName(label)
        self.setMinimumHeight(70)
        self.star = StarField(1)
        self.star.setParent(self)
        self._kb = False

    def sizeHint(self) -> QSize:
        return QSize(220, 72)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        w = int(self.width() * 0.3) - 8
        x = 8 if is_rtl() else self.width() - 8 - w
        self.star.setFixedHeight(34)
        self.star.setGeometry(x, 7, w, 34)

    def focusInEvent(self, e) -> None:
        self._kb = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(e)

    def focusOutEvent(self, e) -> None:
        self._kb = False
        super().focusOutEvent(e)

    def paintEvent(self, e: QPaintEvent) -> None:
        mode = theme.current()
        t = theme.build_tokens(self.name, mode)
        own = theme.TOKENS[mode]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        on = self.isChecked()
        p.setPen(QPen(QColor(own["key"] if on else own["line"]), 2 if on else 1))
        p.setBrush(QColor(own["surface"]))
        p.drawRoundedRect(r, 4, 4)
        inner = r.adjusted(7, 6, -7, -6)
        sample = QRectF(inner.left(), inner.top(), inner.width(), 34)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t["bg"]))
        p.drawRect(sample)
        rail_w = sample.width() * 0.16
        rail = (
            QRectF(sample.right() - rail_w, sample.top(), rail_w, sample.height())
            if is_rtl()
            else QRectF(sample.left(), sample.top(), rail_w, sample.height())
        )
        p.setBrush(QColor(t["side"]))
        p.drawRect(rail)
        # four threads in the finish's own colours (themeFabric, 110 x 32)
        fx = rail.left() - sample.width() * 0.55 if is_rtl() else rail.right() + 6
        fab = QRectF(fx, sample.top() + 2, sample.width() * 0.53, sample.height() - 4)
        p.save()
        p.translate(fab.topLeft())
        p.scale(fab.width() / 110.0, fab.height() / 32.0)
        for k, d in enumerate(_fabric_paths()):
            col = QColor((t["sec"], t["iris"], t["gold"], t["key"])[k])
            pen = QPen(col, 1.0)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(svgpath.to_qpath(svgpath.parse(d)))
        p.restore()
        self.star.ink = "text"
        p.setPen(QColor(own["text"]))
        f = theme.ui_font(13, QFont.Weight.DemiBold if on else QFont.Weight.Normal)
        p.setFont(f)
        text_r = QRectF(
            inner.left(), sample.bottom() + 4, inner.width(), inner.bottom() - sample.bottom() - 4
        )
        align = Qt.AlignmentFlag.AlignAbsolute | (
            Qt.AlignmentFlag.AlignRight if is_rtl() else Qt.AlignmentFlag.AlignLeft
        )
        p.drawText(text_r, align | Qt.AlignmentFlag.AlignVCenter, self.text())
        if on:
            p.setPen(QColor(own["key"]))
            end = Qt.AlignmentFlag.AlignAbsolute | (
                Qt.AlignmentFlag.AlignLeft if is_rtl() else Qt.AlignmentFlag.AlignRight
            )
            p.drawText(text_r, end | Qt.AlignmentFlag.AlignVCenter, "✓")
        if self._kb and self.hasFocus():
            p.setPen(QPen(QColor(own["key"]), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(-0.5, -0.5, 0.5, 0.5), 5, 5)
        p.end()


class ThemeShelf(QWidget):
    """.themeshelf: three columns of finishes; choosing one saves it at once."""

    chosen = Signal(str)

    def __init__(self, current: str) -> None:
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(9)
        self.choices: dict[str, ThemeChoice] = {}
        for i, name in enumerate(theme.FINISH_ORDER):
            c = ThemeChoice(name)
            c.setChecked(name == current)
            c.clicked.connect(lambda _c=False, n=name: self._pick(n))
            grid.addWidget(c, i // 3, i % 3)
            self.choices[name] = c

    def _pick(self, name: str) -> None:
        for n, c in self.choices.items():
            c.setChecked(n == name)
        self.chosen.emit(name)

    def current(self) -> str:
        return next((n for n, c in self.choices.items() if c.isChecked()), "selvedge")


class AppearancePreview(QFrame):
    """.proofsample: the chosen finish on a real open case (or only the threads when none exists)."""

    def __init__(self, summary_provider: Callable[[], Any] | None = None) -> None:
        super().__init__()
        from hrflow.ui import looms
        from hrflow.ui.page import Knot
        from hrflow.ui.weave import Weave

        self.setObjectName("ProofSample")
        t = theme.TOKENS[theme.current()]
        self.setStyleSheet(
            f"QFrame#ProofSample {{ background: {t['surface']}; border: none; border-top: 2px solid {t['line']};"
            f" border-bottom: 2px solid {t['line']}; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 15, 16, 15)
        lay.setSpacing(4)
        cap = QLabel(tr("settings.preview_cap", finish=theme.finish_label(theme.finish(), language())))
        cap.setProperty("role", "caption")
        lay.addWidget(cap)
        s = summary_provider() if callable(summary_provider) else None
        case = None
        if s is not None and getattr(s, "open_cases", None):
            case = next((c for c in s.open_cases if c.values), s.open_cases[0])
        title = QLabel(
            (case.employee_name or case.employee_key or tr(f"code.{case.code}"))
            if case
            else tr("settings.preview_title")
        )
        title.setProperty("role", "serif")
        title.setWordWrap(True)
        lay.addWidget(title)
        if case is not None and s is not None:
            from hrflow.ui.dashboard import case_field

            sub = QLabel(" · ".join(x for x in (case.employee_key or "", case_field(case, s.kind)) if x))
            sub.setProperty("role", "mono")
            lay.addWidget(sub)
        sw = Weave((300, 66), height=66)
        fibers = []
        for v in range(8):
            tone = ("sec", "iris", "gold", "key")[v % 4]
            d = f"M0 {10 + v * 6} C80 {10 + v * 6} 110 {50 - v * 4} 160 {33 - v * 1.5} S230 {16 + v * 4} 300 {16 + v * 4}"
            fibers.append(looms.Fiber(d, tone, 1.5, 1.0, order=v, tracer=v == 1))
        sw.set_content(fibers, [])
        sw.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        lay.addWidget(sw)
        if case is not None and s is not None:
            names = {src.role: src.name for src in s.sources}
            from hrflow.ui.dashboard import signed_money

            rows = [(names.get(r, r), v or "—") for r, v in case.values.items()]
            if case.difference is not None:
                rows.append((tr("th.difference"), signed_money(case)))
            for i, (a, b) in enumerate(rows):
                fr = QFrame()
                fr.setObjectName("PRow")
                fr.setStyleSheet(f"QFrame#PRow {{ border: none; border-top: 1px solid {t['line']}; }}")
                h = QHBoxLayout(fr)
                h.setContentsMargins(0, 8, 0, 8)
                la = QLabel(a)
                la.setFont(theme.ui_font(14))
                lb = QLabel(b)
                lb.setFont(theme.ui_font(14, QFont.Weight.DemiBold))
                if i == len(rows) - 1 and case.difference is not None:
                    lb.setStyleSheet(f"color: {t['key']};")
                h.addWidget(la, 1)
                h.addWidget(lb)
                lay.addWidget(fr)
        else:
            note = QLabel(tr("settings.preview_note"))
            note.setProperty("role", "caption")
            note.setWordWrap(True)
            lay.addWidget(note)
        leg = QFrame()
        leg.setObjectName("PLeg")
        leg.setStyleSheet(f"QFrame#PLeg {{ border: none; border-top: 1px solid {t['line']}; }}")
        ll = QHBoxLayout(leg)
        ll.setContentsMargins(0, 10, 0, 0)
        ll.setSpacing(10)
        for tone, key in (
            ("sec", "ev.tone.sec"),
            ("iris", "ev.tone.iris"),
            ("gold", "ev.tone.gold"),
            ("key", "ev.tone.key"),
        ):
            ll.addWidget(Knot(tone))
            lab = QLabel(tr(key))
            lab.setFont(theme.ui_font(13))
            ll.addWidget(lab)
        ll.addStretch(1)
        lay.addWidget(leg)
        if not motion.living():
            sw.setToolTip(tr("settings.preview_still"))
        self.weave = sw


__all__ = ["AppearancePreview", "QPointF", "ThemeChoice", "ThemeShelf"]
