"""Design tokens and the application style sheet (Fluent-inspired dark and light themes).

Widgets never hard-code colours: they set semantic properties such as
``variant="primary"``, ``role="title"`` or ``surface="card"`` and the style sheet
below maps those to the active theme.
"""

from __future__ import annotations

import re

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QWidget

# Spacing scale (px), radii and fixed sizes.
SIDEBAR_EXPANDED = 244
SIDEBAR_COLLAPSED = 64
DESIGN_PT = 12.5  # the size every role below was drawn against
BASE_PT = 13.5  # body text, 18 px at 100% Windows scaling (Calm Ledger: readable for older eyes)
READING_WIDTH = 920  # one column of work: Today, Review, forms
_user_scale = 1.0  # the text size chosen in Settings (1.0, 1.15, 1.3, 1.5)


def set_text_scale(percent: int) -> None:
    global _user_scale
    _user_scale = max(0.8, min(2.0, (percent or 100) / 100))


def text_factor() -> float:
    """How much larger than the design sizes text is drawn (base size and the user's text size)."""
    return BASE_PT / DESIGN_PT * _user_scale


def pt(size: float) -> float:
    """A design point size, scaled to the current text size."""
    return round(size * text_factor(), 1)


def scaled_sheet(css: str) -> str:
    """Scale every ``font-size: Npt`` of a style sheet to the current text size."""
    return re.sub(r"font-size:\s*([0-9.]+)pt", lambda m: f"font-size: {pt(float(m.group(1)))}pt", css)


INSPECTOR_WIDTH = 320
CONFIG_WIDTH = 330

# "Calm" (design reset, concept A): near-black or warm-white ground, one violet accent, hairlines
# instead of boxes, no gradients. Status colours are always paired with an icon and a word.
TOKENS: dict[str, dict[str, str]] = {
    "dark": {
        "hue_violet": "#A08CFF",
        "hue_teal": "#3CCFE0",
        "hue_blue": "#74A3FF",
        "hue_amber": "#F7BC4E",
        "hue_green": "#4FDB92",
        "hue_pink": "#F577B9",
        "hue_orange": "#FF9D61",
        "base": "#0F0F12",
        "sidebar": "#0F0F12",
        "layer": "#0F0F12",
        "card": "#17171C",
        "card2": "#17171C",
        "card_hover": "#1D1D24",
        "card_pressed": "#17171C",
        "input": "#17171C",
        "stroke": "#3D3D49",
        "stroke_strong": "#585866",
        "highlight": "#FFFFFF",
        "row_stroke": "#33333E",
        "row_hover": "#17171C",
        "row_alt": "#17171C",
        "text": "#F3F3F6",
        "text2": "#C2C2CE",
        "text3": "#A6A6B4",
        "accent": "#A094FF",
        "accent_hover": "#B3A9FF",
        "accent_pressed": "#8E81F5",
        "accent_text": "#14111F",
        "accent_tint": "#232136",
        "accent_fg": "#A094FF",
        "teal": "#A094FF",
        "violet": "#A094FF",
        "subtle_hover": "#1A1A20",
        "nav_selected": "#202027",
        "sel": "#2A2744",
        "focus": "#A094FF",
        "disabled_bg": "#202027",
        "disabled_text": "#A6A6B4",
        "error": "#FF9288",
        "error_tint": "#2C1F21",
        "review": "#F1BB60",
        "review_tint": "#2A2419",
        "amber": "#F1BB60",
        "warning": "#8FA8FF",
        "warning_tint": "#1A1F3A",
        "info": "#9A9AAE",
        "info_tint": "#18181F",
        "success": "#66D3A6",
        "success_tint": "#19261F",
        "tooltip": "#202027",
        "scroll": "#2C2C35",
        "scroll_hover": "#3A3A45",
        "hero_a": "#17171C",
        "hero_b": "#17171C",
        "hero_c": "#17171C",
        "hero_stroke": "#17171C",
        "glow_a": "#7B5CFA",
        "glow_b": "#A58CFF",
        "shadow": "#000000",
    },
    "light": {
        "hue_violet": "#6D4AFF",
        "hue_teal": "#0D98AC",
        "hue_blue": "#2F6BE0",
        "hue_amber": "#C27C00",
        "hue_green": "#13905A",
        "hue_pink": "#D33B88",
        "hue_orange": "#DD651C",
        "base": "#FAFAF7",
        "sidebar": "#FAFAF7",
        "layer": "#FAFAF7",
        "card": "#FFFFFF",
        "card2": "#FFFFFF",
        "card_hover": "#F6F6F1",
        "card_pressed": "#F0F0EA",
        "input": "#FFFFFF",
        "stroke": "#C9C9BF",
        "stroke_strong": "#A9A99E",
        "highlight": "#FFFFFF",
        "row_stroke": "#DADAD1",
        "row_hover": "#F6F6F1",
        "row_alt": "#FFFFFF",
        "text": "#17171C",
        "text2": "#42424D",
        "text3": "#55555F",
        "accent": "#5B45E0",
        "accent_hover": "#6A55EA",
        "accent_pressed": "#4C38C9",
        "accent_text": "#FFFFFF",
        "accent_tint": "#EFEDFB",
        "accent_fg": "#5B45E0",
        "teal": "#5B45E0",
        "violet": "#5B45E0",
        "subtle_hover": "#F3F3EE",
        "nav_selected": "#F0F0EA",
        "sel": "#E7E3FA",
        "focus": "#5B45E0",
        "disabled_bg": "#F0F0EA",
        "disabled_text": "#55555F",
        "error": "#B3261E",
        "error_tint": "#FBEDEC",
        "review": "#8A5A00",
        "review_tint": "#F6F0E3",
        "amber": "#8A5A00",
        "warning": "#4762D8",
        "warning_tint": "#ECEFFD",
        "info": "#5E5E72",
        "info_tint": "#F2F2F6",
        "success": "#17794E",
        "success_tint": "#E9F3EE",
        "tooltip": "#FFFFFF",
        "scroll": "#CFCFC4",
        "scroll_hover": "#B4B4A8",
        "hero_a": "#FFFFFF",
        "hero_b": "#FFFFFF",
        "hero_c": "#FFFFFF",
        "hero_stroke": "#FFFFFF",
        "glow_a": "#8B6CFF",
        "glow_b": "#B9A6FF",
        "shadow": "#1E1640",
    },
}

SEVERITY_TOKEN = {"error": "error", "review": "review", "warning": "warning", "info": "info"}

_current = "dark"


def current() -> str:
    return _current


def color(name: str) -> str:
    return TOKENS[_current][name]


def qcolor(name: str, alpha: int | None = None) -> QColor:
    c = QColor(TOKENS[_current][name])
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def severity_color(sev: str) -> str:
    return TOKENS[_current].get(SEVERITY_TOKEN.get(sev, sev), TOKENS[_current]["text"])


_fonts_loaded = False


def load_bundled_fonts() -> None:
    """Register the fonts shipped with the app (resources/fonts). Nothing is downloaded at run time."""
    global _fonts_loaded
    if _fonts_loaded:
        return
    _fonts_loaded = True
    from hrflow.ui.main_window import resource_dir

    folder = resource_dir() / "fonts"
    if folder.is_dir():
        for f in sorted(folder.glob("*.ttf")):
            QFontDatabase.addApplicationFont(str(f))


def ui_font_family(lang: str) -> str:
    load_bundled_fonts()
    families = set(QFontDatabase.families())
    want = "IBM Plex Sans Arabic" if lang == "ar" else "IBM Plex Sans"
    if want in families:
        return want
    # Segoe UI Variable has no Arabic glyphs; Segoe UI renders Arabic cleanly on Windows.
    if lang != "ar" and "Segoe UI Variable Text" in families:
        return "Segoe UI Variable Text"
    return "Segoe UI" if "Segoe UI" in families else QFont().defaultFamily()


def ui_font_families(lang: str) -> list[str]:
    """The UI font, then fonts for the other script: Arabic words in the English UI (the language
    button, an employee name) use the matching Arabic face instead of whatever font comes first."""
    families = set(QFontDatabase.families())
    chain = [ui_font_family(lang)]
    for f in ("IBM Plex Sans Arabic", "IBM Plex Sans", "Segoe UI"):
        if f in families and f not in chain:
            chain.append(f)
    return chain


def _resource(name: str) -> str:
    from hrflow.ui.main_window import resource_dir

    return (resource_dir() / name).as_posix()


def rgba(theme: str, token: str, alpha: float) -> str:
    c = QColor(TOKENS[theme][token])
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {int(alpha * 255)})"


def stylesheet(theme: str, rtl: bool = False) -> str:
    t = TOKENS[theme]
    soft = {
        k: rgba(theme, k, 0.42 if theme == "dark" else 0.5) for k in ("error", "review", "success", "accent")
    }
    wash = {
        k: rgba(theme, k, 0.10 if theme == "dark" else 0.07) for k in ("error", "review", "success", "accent")
    }
    check = _resource("check-dark.svg" if theme == "dark" else "check.svg")
    chevron = _resource("chevron-down-dark.svg" if theme == "dark" else "chevron-down-light.svg")
    lead = "right" if rtl else "left"
    trail = "left" if rtl else "right"
    return scaled_sheet(_sheet(t, theme, soft, wash, check, chevron, lead, trail))


def _sheet(
    t: dict[str, str],
    theme: str,
    soft: dict[str, str],
    wash: dict[str, str],
    check: str,
    chevron: str,
    lead: str,
    trail: str,
) -> str:
    return f"""
    QMainWindow, QWidget#AppRoot {{ background: {t["base"]}; }}
    QWidget#Sidebar {{ background: {t["sidebar"]}; }}
    QDialog {{ background: {t["layer"]}; }}
    QWidget#ContentLayer {{ background: {t["layer"]}; border: none; border-{lead}: 1px solid {t["stroke"]}; }}
    QWidget#TopBar {{ background: transparent; }}
    QWidget#Transparent, QScrollArea > QWidget > QWidget#Transparent {{ background: transparent; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}

    QLabel {{ background: transparent; }}
    QLabel[role="hero"] {{ font-size: 25pt; font-weight: 600; }}
    QLabel[role="display"] {{ font-size: 20pt; font-weight: 600; }}
    QLabel[role="title"] {{ font-size: 15pt; font-weight: 600; }}
    QLabel[role="lead"] {{ font-size: 13.5pt; color: {t["text2"]}; }}
    QLabel[role="say"] {{ font-size: 15.5pt; }}
    QLabel[role="rowtitle"] {{ font-size: 12.5pt; font-weight: 500; }}
    QLabel[role="subtitle"] {{ font-size: 12pt; font-weight: 600; }}
    QLabel[role="section"] {{ font-size: 11pt; font-weight: 600; color: {t["text2"]}; }}
    QLabel[role="body"] {{ color: {t["text"]}; }}
    QLabel[role="caption"] {{ color: {t["text2"]}; font-size: 11pt; }}
    QLabel[role="overline"] {{ color: {t["text2"]}; font-size: 11pt; font-weight: 500; }}
    QLabel[role="muted"] {{ color: {t["text2"]}; }}
    QLabel[role="metric"] {{ font-size: 22pt; font-weight: 600; }}
    QLabel[role="stat"] {{ font-size: 20pt; font-weight: 600; }}
    QLabel[role="th"] {{ color: {t["text2"]}; font-size: 10.5pt; }}
    QLabel[role="brand"] {{ font-size: 14pt; font-weight: 600; }}
    QLabel[tone="error"] {{ color: {t["error"]}; }}
    QLabel[tone="review"] {{ color: {t["review"]}; }}
    QLabel[tone="warning"] {{ color: {t["warning"]}; }}
    QLabel[tone="success"] {{ color: {t["success"]}; }}
    QLabel[tone="accent"] {{ color: {t["accent_fg"]}; }}
    QLabel[tone="teal"] {{ color: {t["teal"]}; }}
    QLabel[tone="amber"] {{ color: {t["amber"]}; }}

    QFrame[surface="card"] {{ background: {t["card"]}; border: 1px solid {t["card"]}; border-radius: 16px; }}
    QFrame[surface="card"][clickable="true"]:hover {{ background: {t["card_hover"]};
        border-color: {t["stroke_strong"]}; }}
    QFrame[surface="flat"] {{ background: transparent; border: none; }}
    QFrame[surface="inspector"] {{ background: {t["card"]}; border: 1px solid {t["card"]}; border-radius: 16px; }}
    QFrame[surface="setup"] {{ background: {t["card"]}; border: 1px solid {t["card"]}; border-radius: 16px; }}
    QFrame[surface="config"] {{ background: transparent; border: none;
        border-{trail}: 1px solid {t["stroke"]}; }}
    QFrame[surface="banner"] {{ border-radius: 14px; border: 1px solid {t["card"]}; background: {t["card"]}; }}
    QFrame[surface="hairrow"] {{ background: transparent; border: none; border-top: 1px solid {t["stroke"]}; }}
    QFrame[surface="hairrow"][clickable="true"]:hover {{ background: {t["card"]}; }}
    QFrame[surface="actionbar"] {{ background: {t["base"]}; border: none; border-top: 1px solid {t["stroke"]}; }}
    QFrame[surface="choice"] {{ background: transparent; border: 1px solid {t["stroke"]}; border-radius: 14px; }}
    QFrame[surface="choice"]:hover {{ border-color: {t["stroke_strong"]}; }}
    QFrame[surface="choice"][on="true"] {{ background: {t["accent_tint"]}; border-color: {t["accent"]}; }}
    QFrame[surface="valuecell"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 16px; }}
    QFrame[surface="note"] {{ background: {t["accent_tint"]}; border: none; border-radius: 14px; }}
    QFrame[surface="banner"][tone="error"] {{ background: {wash["error"]}; border-color: {soft["error"]}; }}
    QFrame[surface="banner"][tone="review"] {{ background: {wash["review"]}; border-color: {soft["review"]}; }}
    QFrame[surface="banner"][tone="success"] {{ background: {wash["success"]}; border-color: {soft["success"]}; }}
    QFrame[surface="banner"][tone="info"] {{ background: {wash["accent"]}; border-color: {soft["accent"]}; }}
    QFrame[surface="drop"] {{ background: {t["card2"]}; border: 1px dashed {t["stroke_strong"]};
        border-radius: 14px; }}
    QFrame[surface="drop"]:hover {{ border-color: {t["accent"]}; }}
    QFrame[surface="drop"][active="true"] {{ border: 1px solid {t["accent"]}; background: {t["accent_tint"]}; }}
    QFrame[surface="divider"] {{ background: {t["stroke"]}; border: none; }}
    QFrame#Toast {{ background: {t["card"]}; border: 1px solid {t["stroke_strong"]}; border-radius: 14px; }}
    QFrame#Palette {{ background: {t["card"]}; border: 1px solid {t["stroke_strong"]}; border-radius: 16px; }}

    QPushButton {{ background: transparent; color: {t["text"]}; border: 1px solid {t["stroke"]};
        border-radius: 12px; padding: 11px 20px; min-height: 22px; font-weight: 500; }}
    QPushButton:hover {{ background: {t["card_hover"]}; border-color: {t["accent"]}; }}
    QPushButton:pressed {{ background: {t["card_pressed"]}; color: {t["text2"]}; }}
    QPushButton:disabled {{ background: {t["disabled_bg"]}; color: {t["disabled_text"]};
        border-color: {t["disabled_bg"]}; }}
    QPushButton:focus {{ outline: none; }}
    QPushButton[kbfocus="true"], QToolButton[kbfocus="true"] {{ border: 2px solid {t["focus"]}; }}
    QPushButton::menu-indicator {{ subcontrol-origin: padding; subcontrol-position: center {trail};
        image: url({chevron}); width: 11px; height: 11px; }}
    QPushButton[variant="primary"] {{ background: {t["accent"]}; color: {t["accent_text"]};
        border: 1px solid {t["accent"]}; font-weight: 600; padding: 11px 22px; }}
    QPushButton[variant="primary"]:hover {{ background: {t["accent_hover"]}; border-color: {t["accent_hover"]}; }}
    QPushButton[variant="primary"]:pressed {{ background: {t["accent_pressed"]}; color: {t["accent_text"]}; }}
    QPushButton[variant="primary"]:disabled {{ background: {t["disabled_bg"]}; color: {t["disabled_text"]};
        border-color: {t["disabled_bg"]}; }}
    QPushButton[variant="ghost"] {{ background: transparent; border: 1px solid {t["stroke"]}; }}
    QPushButton[variant="ghost"]:hover {{ background: {t["subtle_hover"]}; border-color: {t["accent"]}; }}
    QPushButton[variant="subtle"] {{ background: transparent; border: 1px solid transparent; color: {t["text2"]};
        padding: 9px 12px; }}
    QPushButton[variant="subtle"]:hover {{ background: {t["subtle_hover"]}; border-color: transparent;
        color: {t["text"]}; }}
    QPushButton[variant="subtle"]:pressed {{ background: {t["card_pressed"]}; }}
    QPushButton[variant="subtle"]:checked {{ background: {t["nav_selected"]}; }}
    QPushButton[variant="link"] {{ background: transparent; border: none; color: {t["accent_fg"]};
        padding: 2px 4px; font-weight: 500; }}
    QPushButton[variant="link"]:hover {{ text-decoration: underline; }}
    QPushButton[variant="danger"] {{ color: {t["error"]}; }}
    QPushButton[variant="nav"] {{ background: transparent; border: none; border-radius: 10px;
        padding: 10px 12px; text-align: {lead}; color: {t["text2"]}; font-weight: 400; }}
    QPushButton[variant="nav"]:hover {{ color: {t["text"]}; }}
    QPushButton[variant="nav"]:checked {{ color: {t["text"]}; font-weight: 500; background: {t["nav_selected"]}; }}
    QPushButton[variant="chip"] {{ background: transparent; border: 1px solid {t["stroke"]}; border-radius: 10px;
        padding: 8px 14px; min-height: 20px; color: {t["text2"]}; }}
    QPushButton[variant="chip"]:hover {{ background: {t["subtle_hover"]}; color: {t["text"]};
        border-color: {t["stroke_strong"]}; }}
    QPushButton[variant="chip"]:checked {{ background: {t["accent_tint"]}; border-color: {t["accent"]};
        color: {t["accent_fg"]}; font-weight: 600; }}
    QPushButton[variant="segment"] {{ background: transparent; border: 1px solid transparent; border-radius: 9px;
        padding: 9px 16px; color: {t["text2"]}; }}
    QPushButton[variant="segment"]:hover {{ color: {t["text"]}; background: {t["subtle_hover"]}; }}
    QPushButton[variant="segment"]:checked {{ background: {t["nav_selected"]}; color: {t["text"]}; font-weight: 500;
        border: 1px solid {t["nav_selected"]}; }}
    QFrame[surface="segmented"] {{ background: {t["card"]}; border: 1px solid {t["card"]}; border-radius: 13px; }}
    QPushButton[variant="tile"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 12px;
        min-height: 40px; padding: 8px 10px; text-align: {lead}; }}
    QPushButton[variant="tile"]:hover {{ background: {t["card_hover"]}; border-color: {t["stroke_strong"]}; }}
    QPushButton[variant="tile"]:checked {{ border: 2px solid {t["accent"]}; background: {t["accent_tint"]}; }}

    QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
        background: {t["input"]}; color: {t["text"]}; border: 1px solid {t["stroke"]};
        border-radius: 12px; padding: 10px 12px;
        selection-background-color: {t["accent"]}; selection-color: {t["accent_text"]}; }}
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDateEdit:hover, QPlainTextEdit:hover {{
        border-color: {t["stroke_strong"]}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus, QPlainTextEdit:focus {{
        border: 2px solid {t["focus"]}; padding: 9px 11px; background: {t["card"]}; }}
    QLineEdit[error="true"], QPlainTextEdit[error="true"], QComboBox[error="true"] {{
        border: 2px solid {t["error"]}; padding: 9px 11px; }}
    QFrame[surface="fieldmsg"] {{ background: transparent; border: none; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDateEdit:disabled {{
        color: {t["disabled_text"]}; background: {t["disabled_bg"]}; }}
    QComboBox[variant="pill"] {{ background: {t["card2"]}; border: 1px solid {t["stroke_strong"]};
        border-radius: 9px; padding: 5px 10px; min-height: 18px; color: {t["text"]}; }}
    QFrame[surface="chip"] {{ background: {t["card2"]}; border: 1px solid {t["stroke_strong"]}; border-radius: 9px; }}
    QFrame[surface="row"] {{ background: transparent; border: none; border-radius: 10px; }}
    QFrame[surface="row"]:hover {{ background: {t["row_hover"]}; }}
    QLineEdit[role="search"] {{ padding-{lead}: 30px; border-radius: 10px; }}
    QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({chevron}); width: 12px; height: 12px; }}
    QComboBox QAbstractItemView {{ background: {t["card"]}; border: 1px solid {t["stroke_strong"]}; padding: 4px;
        selection-background-color: {t["sel"]}; selection-color: {t["text"]}; outline: none; }}
    QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

    QCheckBox {{ spacing: 8px; background: transparent; }}
    QCheckBox::indicator, QListView::indicator {{ width: 18px; height: 18px; border-radius: 5px;
        border: 1px solid {t["text3"]}; background: {t["input"]}; }}
    QCheckBox::indicator:hover {{ border-color: {t["accent"]}; }}
    QCheckBox::indicator:checked, QListView::indicator:checked {{ background: {t["accent"]};
        border-color: {t["accent"]}; image: url({check}); }}
    QCheckBox:focus {{ outline: none; }}
    QCheckBox[kbfocus="true"], QRadioButton[kbfocus="true"] {{ border: 2px solid {t["focus"]};
        border-radius: 8px; padding: 2px 6px; }}
    QRadioButton {{ spacing: 12px; background: transparent; }}
    QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 9px; border: 1px solid {t["text3"]};
        background: {t["input"]}; }}
    QRadioButton::indicator:checked {{ background: {t["accent"]}; border: 4px solid {t["input"]}; }}

    QListWidget {{ background: {t["input"]}; border: 1px solid {t["stroke"]}; border-radius: 10px; padding: 3px;
        outline: none; }}
    QListWidget::item {{ padding: 9px 10px; border-radius: 8px; }}
    QListWidget::item:hover {{ background: {t["row_hover"]}; }}
    QListWidget::item:selected {{ background: {t["sel"]}; color: {t["text"]}; }}
    QListWidget[surface="plain"] {{ background: transparent; border: none; }}

    QTableView {{ background: {t["card"]}; alternate-background-color: {t["row_alt"]}; border: none;
        gridline-color: transparent; selection-background-color: {t["sel"]}; selection-color: {t["text"]};
        outline: none; }}
    QTableView::item {{ padding: 0 10px; border-bottom: 1px solid {t["row_stroke"]}; }}
    QTableView::item:hover {{ background: {t["row_hover"]}; }}
    QTableView::item:selected {{ background: {t["sel"]}; color: {t["text"]}; }}
    QTableView QTableCornerButton::section {{ background: {t["card"]}; border: none; }}
    QHeaderView {{ background: {t["card"]}; }}
    QHeaderView::section {{ background: {t["card"]}; color: {t["text2"]}; font-weight: 500; font-size: 10.5pt;
        border: none; border-bottom: 1px solid {t["stroke"]}; padding: 9px 10px; }}
    QHeaderView::section:hover {{ color: {t["text"]}; background: {t["card_hover"]}; }}
    QFrame[surface="table"] {{ background: {t["card"]}; border: 1px solid {t["card"]}; border-radius: 16px; }}
    QFrame[surface="table"][active="true"] {{ border: 1px solid {t["accent"]}; }}

    QProgressBar {{ background: {t["stroke"]}; border: none; border-radius: 3px; max-height: 6px;
        min-height: 6px; text-align: center; color: transparent; }}
    QProgressBar::chunk {{ background: {t["accent"]}; border-radius: 3px; }}
    QProgressBar[state="done"]::chunk {{ background: {t["success"]}; }}

    QScrollBar:vertical {{ background: transparent; width: 9px; margin: 3px 2px; }}
    QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 2px 3px; }}
    QScrollBar::handle {{ background: {t["scroll"]}; border-radius: 3px; min-height: 28px; min-width: 28px; }}
    QScrollBar::handle:hover {{ background: {t["scroll_hover"]}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

    QSplitter::handle {{ background: transparent; }}
    QSplitter::handle:hover {{ background: {t["stroke_strong"]}; }}

    QMenu {{ background: {t["card"]}; border: 1px solid {t["stroke_strong"]}; border-radius: 12px; padding: 5px; }}
    QMenu::item {{ padding: 10px 28px 10px 12px; border-radius: 8px; }}
    QMenu::item:selected {{ background: {t["subtle_hover"]}; }}
    QMenu::separator {{ height: 1px; background: {t["stroke"]}; margin: 4px 6px; }}
    QToolTip {{ background: {t["tooltip"]}; color: {t["text"]}; border: 1px solid {t["stroke_strong"]};
        padding: 6px 9px; border-radius: 8px; }}
    QMessageBox QLabel {{ color: {t["text"]}; }}
    """


INTERFACE_FONT_CLASSES = (
    "QMenu",
    "QMenuBar",
    "QToolTip",
    "QMessageBox",
    "QAbstractItemView",
    "QListView",
    "QListWidget",
    "QComboBox",
    "QLineEdit",
    "QHeaderView",
)


def apply_theme(app: QApplication, theme: str, lang: str = "en") -> None:
    global _current
    _current = theme if theme in TOKENS else "dark"
    t = TOKENS[_current]
    pal = QPalette()
    for role, key in (
        (QPalette.ColorRole.Window, "base"),
        (QPalette.ColorRole.WindowText, "text"),
        (QPalette.ColorRole.Base, "input"),
        (QPalette.ColorRole.AlternateBase, "row_alt"),
        (QPalette.ColorRole.Text, "text"),
        (QPalette.ColorRole.Button, "card"),
        (QPalette.ColorRole.ButtonText, "text"),
        (QPalette.ColorRole.Highlight, "sel"),
        (QPalette.ColorRole.HighlightedText, "text"),
        (QPalette.ColorRole.PlaceholderText, "text3"),
        (QPalette.ColorRole.ToolTipBase, "tooltip"),
        (QPalette.ColorRole.ToolTipText, "text"),
        (QPalette.ColorRole.Link, "accent_fg"),
    ):
        pal.setColor(role, QColor(t[key]))
    app.setPalette(pal)
    font = QFont(ui_font_family(lang))
    font.setFamilies(ui_font_families(lang))
    font.setPointSizeF(BASE_PT * _user_scale)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    # Windows gives menus, lists, tables and tooltips their own small system font (9 pt Segoe UI),
    # which the application font does not replace: a menu or a table row looked half the size of
    # the text around it (hands-on test). Every class reads in the interface font.
    for cls in INTERFACE_FONT_CLASSES:
        QApplication.setFont(font, cls)  # type: ignore[arg-type]  # the stubs say bytes; only str works
    data = QFont(font)
    data.setPointSizeF(pt(11.5))  # tables are a step smaller than body text, never the system 9 pt
    for cls in ("QTableView", "QTreeView"):
        QApplication.setFont(data, cls)  # type: ignore[arg-type]
    app.setStyleSheet(stylesheet(_current, rtl=lang == "ar"))
    from hrflow.ui import qt_texts  # imported here: it needs a QApplication

    qt_texts.apply(lang)


def set_props(w: QWidget, **props: object) -> QWidget:
    """Set dynamic style properties and re-polish so the style sheet applies."""
    for k, v in props.items():
        w.setProperty(k, v)
    w.style().unpolish(w)
    w.style().polish(w)
    return w
