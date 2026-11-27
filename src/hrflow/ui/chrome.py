"""The chrome bar above every page (the prototype's ``.chrome``): "Selvedge / page", stars in the
empty middle, and the language and light/dark switches at the end (they save the setting)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from hrflow.i18n import language, tr
from hrflow.ui import theme
from hrflow.ui.stars import StarField


class Chrome(QWidget):
    language_toggled = Signal()
    theme_toggled = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Chrome")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(theme.CHROME_HEIGHT)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(40, 0, 40, 0)
        self.lay.setSpacing(12)
        self.brand = QLabel(tr("chrome.brand"))
        self.page = QLabel("")
        self.stars = StarField(4, ground="bg")  # on the chrome bar's own ground
        self.stars.setMaximumWidth(10_000)
        self.lang = QPushButton("English" if language() == "ar" else "العربية")
        self.lang.setToolTip(tr("chrome.to_language"))
        self.mode = QPushButton(tr("chrome.light") if theme.current() == "dark" else tr("chrome.dark"))
        self.mode.setToolTip(tr("chrome.to_light") if theme.current() == "dark" else tr("chrome.to_dark"))
        for b in (self.lang, self.mode):
            b.setProperty("variant", "quiet")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lang.clicked.connect(self.language_toggled.emit)
        self.mode.clicked.connect(self.theme_toggled.emit)
        self.lay.addWidget(self.brand)
        self.lay.addWidget(self.page)
        self.lay.addSpacing(14)
        self.lay.addWidget(self.stars, 1)
        self.lay.addSpacing(14)
        self.lay.addWidget(self.lang)
        self.lay.addSpacing(2)
        self.lay.addWidget(self.mode)
        self.restyle()

    def restyle(self) -> None:
        t = theme.TOKENS[theme.current()]
        size = theme.px(13)
        self.brand.setStyleSheet(f"color: {t['text']}; font-weight: 600; font-size: {size}pt;")
        self.page.setStyleSheet(f"color: {t['muted']}; font-size: {size}pt;")
        for b in (self.lang, self.mode):
            b.setStyleSheet(f"color: {t['muted']}; font-size: {size}pt; padding: 4px 6px;")

    def set_page(self, title: str, stars: int = 4) -> None:
        self.page.setText(f"/ {title}")
        self.stars.set_count(stars)

    def set_margin(self, px: int) -> None:
        self.lay.setContentsMargins(px, 0, px, 0)
