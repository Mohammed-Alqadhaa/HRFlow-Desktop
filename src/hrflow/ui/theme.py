"""Design tokens and the application style sheet (dark and light themes).

Widgets never hard-code colours: they set semantic properties such as
``variant="primary"``, ``role="title"`` or ``surface="card"`` and the style sheet
below maps those to the active theme.

The values follow three references (docs/ux/REFERENCE_REFINEMENT.md):

- Linear: warm, low-chroma greys; the sidebar a step quieter than the content; hairlines that
  give structure without boxes; one accent, used only where it is earned.
- Windows (Fluent): a semibold/regular type ramp, 4-8 px corners (controls 6, containers 8),
  sentence case, and short decelerating motion.
- PowerToys settings: a heading above a group of rows, each row a label, a description and
  its control.
"""

from __future__ import annotations

import re

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QWidget

# Spacing scale (px), radii and fixed sizes.
SIDEBAR_EXPANDED = 244
SIDEBAR_COLLAPSED = 64
DESIGN_PT = 12.5  # the size every role below was drawn against
# Body text: 16 px at 100% Windows scaling. Larger than Fluent's 14 px for older eyes, without the
# padded look of 18 px; Settings > Text size 115% gives 18 px back to whoever wants it.
BASE_PT = 12.0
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

# Warm, low-chroma greys (Linear's 2026 palette moved from cool blue-grey to a crisp warm grey); the
# sidebar sits a step below the content so the work area leads. One violet accent, filled only on the
# main button of a screen and on selection marks; counts, tags and filters stay neutral. Status
# colours are always paired with an icon and a word. Contrast (WCAG): text >= 15:1, text2 >= 7.5:1,
# text3 >= 4.8:1, white on the accent >= 5:1, in both themes; control outlines >= 2:1 (they were 1.6-1.8).
#
# Two kinds of line: ``stroke`` outlines controls (fields, buttons, check boxes), which must stay
# findable for older eyes; ``line`` is the hairline that separates rows and groups ("structure should
# be felt, not seen").
TOKENS: dict[str, dict[str, str]] = {
    "dark": {
        "hue_violet": "#9D90FA",
        "hue_teal": "#4FC3D3",
        "hue_blue": "#7FA5F5",
        "hue_amber": "#E5B45E",
        "hue_green": "#5FC79C",
        "hue_pink": "#E68AB8",
        "hue_orange": "#EE9A6A",
        "base": "#141416",
        "sidebar": "#0F0F11",
        "layer": "#141416",
        "card": "#1A1A1D",
        "card2": "#1A1A1D",
        "card_hover": "#202024",
        "card_pressed": "#1A1A1D",
        "input": "#18181B",
        "stroke": "#4C4C54",
        "stroke_strong": "#5E5E67",
        "line": "#26262B",
        "highlight": "#FFFFFF",
        "row_stroke": "#232327",
        "row_hover": "#1A1A1D",
        "row_alt": "#1A1A1D",
        "text": "#ECECEE",
        "text2": "#AEAEB6",
        "text3": "#8E8E97",
        "accent": "#635AE0",
        "accent_hover": "#6E66E8",
        "accent_pressed": "#5A51D4",
        "accent_text": "#FFFFFF",
        "accent_tint": "#1E1C2E",
        "accent_fg": "#A79EFF",
        "teal": "#A79EFF",
        "violet": "#A79EFF",
        "subtle_hover": "#1C1C20",
        "nav_selected": "#1F1F23",
        "seg_bg": "#1A1A1D",
        "seg_on": "#2A2A30",
        "chip_on": "#26262B",
        "sel": "#232136",
        "focus": "#8C84F2",
        "disabled_bg": "#1E1E22",
        "disabled_text": "#8E8E97",
        "error": "#F2877D",
        "error_tint": "#2A1C1C",
        "review": "#E5B45E",
        "review_tint": "#282317",
        "amber": "#E5B45E",
        "warning": "#93A8F5",
        "warning_tint": "#1B1F31",
        "info": "#9A9AA6",
        "info_tint": "#1C1C20",
        "success": "#5FC79C",
        "success_tint": "#17241E",
        "tooltip": "#202024",
        "scroll": "#2C2C32",
        "scroll_hover": "#3B3B42",
        "shadow": "#000000",
    },
    "light": {
        "hue_violet": "#6A4FE8",
        "hue_teal": "#0E8FA2",
        "hue_blue": "#2F66D0",
        "hue_amber": "#B87400",
        "hue_green": "#168455",
        "hue_pink": "#C23E80",
        "hue_orange": "#CC5E1C",
        "base": "#FBFBFA",
        "sidebar": "#F3F3F1",
        "layer": "#FBFBFA",
        "card": "#FFFFFF",
        "card2": "#FFFFFF",
        "card_hover": "#F6F6F4",
        "card_pressed": "#F0F0ED",
        "input": "#FFFFFF",
        "stroke": "#AFAFA8",
        "stroke_strong": "#8F8F88",
        "line": "#E4E4E0",
        "highlight": "#FFFFFF",
        "row_stroke": "#ECECE8",
        "row_hover": "#F6F6F4",
        "row_alt": "#FFFFFF",
        "text": "#19191D",
        "text2": "#54545C",
        "text3": "#6A6A72",
        "accent": "#5546D6",
        "accent_hover": "#5F51DE",
        "accent_pressed": "#4A3CC4",
        "accent_text": "#FFFFFF",
        "accent_tint": "#F0EEFC",
        "accent_fg": "#5546D6",
        "teal": "#5546D6",
        "violet": "#5546D6",
        "subtle_hover": "#EFEFEC",
        "nav_selected": "#E6E6E2",
        "seg_bg": "#EEEEEB",
        "seg_on": "#FFFFFF",
        "chip_on": "#E9E9E5",
        "sel": "#ECEAFB",
        "focus": "#5546D6",
        "disabled_bg": "#F0F0ED",
        "disabled_text": "#6A6A72",
        "error": "#B3261E",
        "error_tint": "#FBEEED",
        "review": "#8A5A00",
        "review_tint": "#F7F1E4",
        "amber": "#8A5A00",
        "warning": "#4762D8",
        "warning_tint": "#EEF1FD",
        "info": "#5E5E6E",
        "info_tint": "#F2F2F4",
        "success": "#17794E",
        "success_tint": "#EAF4EF",
        "tooltip": "#FFFFFF",
        "scroll": "#D2D2CB",
        "scroll_hover": "#B6B6AE",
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


INK = {"accent": "accent_fg"}  # the accent fills buttons; text and line icons use its lighter shade


def ink(tone: str) -> str:
    """The colour for text or a line icon in ``tone`` on a page or card.

    In the dark theme the accent is a deep violet made for filled buttons (white words on it);
    as text on the dark page it would fall to 3.3:1, so words and icons take ``accent_fg``."""
    if tone.startswith("#"):
        return tone
    return TOKENS[_current].get(INK.get(tone, tone), TOKENS[_current]["text"])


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
    QWidget#ContentLayer {{ background: {t["layer"]}; border: none; border-{lead}: 1px solid {t["line"]}; }}
    QWidget#TopBar {{ background: transparent; }}
    QWidget#Transparent, QScrollArea > QWidget > QWidget#Transparent {{ background: transparent; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}

    QLabel {{ background: transparent; }}
    QLabel[role="hero"] {{ font-size: 24pt; font-weight: 600; }}
    QLabel[role="display"] {{ font-size: 20pt; font-weight: 600; }}
    QLabel[role="title"] {{ font-size: 15pt; font-weight: 600; }}
    QLabel[role="lead"] {{ font-size: 12.5pt; color: {t["text2"]}; }}
    QLabel[role="say"] {{ font-size: 15pt; }}
    QLabel[role="rowtitle"] {{ font-size: 12.5pt; font-weight: 500; }}
    QLabel[role="subtitle"] {{ font-size: 12.5pt; font-weight: 600; }}
    QLabel[role="section"] {{ font-size: 11pt; font-weight: 600; color: {t["text2"]}; }}
    QLabel[role="body"] {{ color: {t["text"]}; }}
    QLabel[role="caption"] {{ color: {t["text2"]}; font-size: 11pt; }}
    QLabel[role="overline"] {{ color: {t["text3"]}; font-size: 10.5pt; font-weight: 500; }}
    QLabel[role="muted"] {{ color: {t["text2"]}; }}
    QLabel[role="metric"] {{ font-size: 20pt; font-weight: 600; }}
    QLabel[role="stat"] {{ font-size: 18pt; font-weight: 600; }}
    QLabel[role="th"] {{ color: {t["text2"]}; font-size: 10.5pt; font-weight: 500; }}
    QLabel[role="brand"] {{ font-size: 12.5pt; font-weight: 600; }}
    QLabel[tone="error"] {{ color: {t["error"]}; }}
    QLabel[tone="review"] {{ color: {t["review"]}; }}
    QLabel[tone="warning"] {{ color: {t["warning"]}; }}
    QLabel[tone="success"] {{ color: {t["success"]}; }}
    QLabel[tone="accent"] {{ color: {t["accent_fg"]}; }}
    QLabel[tone="teal"] {{ color: {t["teal"]}; }}
    QLabel[tone="amber"] {{ color: {t["amber"]}; }}

    QFrame[surface="card"] {{ background: {t["card"]}; border: 1px solid {t["line"]}; border-radius: 8px; }}
    QFrame[surface="card"][clickable="true"]:hover {{ background: {t["card_hover"]};
        border-color: {t["stroke"]}; }}
    QFrame[surface="flat"] {{ background: transparent; border: none; }}
    QFrame[surface="inspector"] {{ background: {t["card"]}; border: 1px solid {t["line"]}; border-radius: 8px; }}
    QFrame[surface="setup"] {{ background: {t["card"]}; border: 1px solid {t["line"]}; border-radius: 8px; }}
    QFrame[surface="group"] {{ background: {t["card"]}; border: 1px solid {t["line"]}; border-radius: 8px; }}
    QFrame[surface="grouprow"] {{ background: transparent; border: none; border-top: 1px solid {t["line"]}; }}
    QFrame[surface="grouprow"][first="true"] {{ border-top: none; border-top-left-radius: 7px;
        border-top-right-radius: 7px; }}
    QFrame[surface="grouprow"][last="true"] {{ border-bottom-left-radius: 7px; border-bottom-right-radius: 7px; }}
    QFrame[surface="grouprow"][clickable="true"]:hover {{ background: {t["subtle_hover"]}; }}
    QFrame[surface="config"] {{ background: transparent; border: none;
        border-{trail}: 1px solid {t["line"]}; }}
    QFrame[surface="banner"] {{ border-radius: 8px; border: 1px solid {t["line"]}; background: {t["card"]}; }}
    QFrame[surface="hairrow"] {{ background: transparent; border: none; border-top: 1px solid {t["line"]}; }}
    QFrame[surface="hairrow"][clickable="true"]:hover {{ background: {t["subtle_hover"]}; }}
    QFrame[surface="actionbar"] {{ background: {t["base"]}; border: none; border-top: 1px solid {t["line"]}; }}
    QFrame[surface="choice"] {{ background: transparent; border: 1px solid {t["stroke"]}; border-radius: 8px; }}
    QFrame[surface="choice"]:hover {{ border-color: {t["stroke_strong"]}; }}
    QFrame[surface="choice"][on="true"] {{ background: {t["accent_tint"]}; border-color: {t["accent"]}; }}
    QFrame[surface="valuecell"] {{ background: {t["card"]}; border: 1px solid {t["line"]}; border-radius: 8px; }}
    QFrame[surface="note"] {{ background: {t["card"]}; border: 1px solid {t["line"]}; border-radius: 8px; }}
    QFrame[surface="banner"][tone="error"] {{ background: {wash["error"]}; border-color: {soft["error"]}; }}
    QFrame[surface="banner"][tone="review"] {{ background: {wash["review"]}; border-color: {soft["review"]}; }}
    QFrame[surface="banner"][tone="success"] {{ background: {wash["success"]}; border-color: {soft["success"]}; }}
    QFrame[surface="banner"][tone="info"] {{ background: {t["card"]}; border-color: {t["line"]}; }}
    QFrame[surface="drop"] {{ background: {t["card2"]}; border: 1px dashed {t["stroke_strong"]};
        border-radius: 8px; }}
    QFrame[surface="drop"]:hover {{ border-color: {t["accent"]}; }}
    QFrame[surface="drop"][active="true"] {{ border: 1px solid {t["accent"]}; background: {t["accent_tint"]}; }}
    QFrame[surface="divider"] {{ background: {t["line"]}; border: none; }}
    QFrame#Toast {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 8px; }}
    QFrame#Palette {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 8px; }}

    QPushButton {{ background: transparent; color: {t["text"]}; border: 1px solid {t["stroke"]};
        border-radius: 6px; padding: 7px 14px; min-height: 20px; font-weight: 500; }}
    QPushButton:hover {{ background: {t["card_hover"]}; border-color: {t["stroke_strong"]}; }}
    QPushButton:pressed {{ background: {t["card_pressed"]}; color: {t["text2"]}; }}
    QPushButton:disabled {{ background: {t["disabled_bg"]}; color: {t["disabled_text"]};
        border-color: {t["disabled_bg"]}; }}
    QPushButton:focus {{ outline: none; }}
    QPushButton[kbfocus="true"], QToolButton[kbfocus="true"] {{ border: 2px solid {t["focus"]}; }}
    QPushButton::menu-indicator {{ subcontrol-origin: padding; subcontrol-position: center {trail};
        image: url({chevron}); width: 11px; height: 11px; }}
    QPushButton[variant="primary"] {{ background: {t["accent"]}; color: {t["accent_text"]};
        border: 1px solid {t["accent"]}; font-weight: 600; padding: 7px 16px; }}
    QPushButton[variant="primary"]:hover {{ background: {t["accent_hover"]}; border-color: {t["accent_hover"]}; }}
    QPushButton[variant="primary"]:pressed {{ background: {t["accent_pressed"]}; color: {t["accent_text"]}; }}
    QPushButton[variant="primary"]:disabled {{ background: {t["disabled_bg"]}; color: {t["disabled_text"]};
        border-color: {t["disabled_bg"]}; }}
    QPushButton[variant="ghost"] {{ background: transparent; border: 1px solid {t["stroke"]}; }}
    QPushButton[variant="ghost"]:hover {{ background: {t["subtle_hover"]}; border-color: {t["stroke_strong"]}; }}
    QPushButton[variant="subtle"] {{ background: transparent; border: 1px solid transparent; color: {t["text2"]};
        padding: 6px 10px; }}
    QPushButton[variant="subtle"]:hover {{ background: {t["subtle_hover"]}; border-color: transparent;
        color: {t["text"]}; }}
    QPushButton[variant="subtle"]:pressed {{ background: {t["card_pressed"]}; }}
    QPushButton[variant="subtle"]:checked {{ background: {t["nav_selected"]}; color: {t["text"]}; }}
    QPushButton[variant="link"] {{ background: transparent; border: none; color: {t["accent_fg"]};
        padding: 2px 4px; font-weight: 500; }}
    QPushButton[variant="link"]:hover {{ text-decoration: underline; }}
    QPushButton[variant="danger"] {{ color: {t["error"]}; }}
    QPushButton[variant="nav"] {{ background: transparent; border: none; border-radius: 6px;
        padding: 8px 10px; text-align: {lead}; color: {t["text2"]}; font-weight: 400; }}
    QPushButton[variant="nav"]:hover {{ color: {t["text"]}; }}
    QPushButton[variant="nav"]:checked {{ color: {t["text"]}; font-weight: 500; background: {t["nav_selected"]}; }}
    QPushButton[variant="chip"] {{ background: transparent; border: 1px solid {t["line"]}; border-radius: 6px;
        padding: 5px 12px; min-height: 20px; color: {t["text2"]}; }}
    QPushButton[variant="chip"]:hover {{ background: {t["subtle_hover"]}; color: {t["text"]};
        border-color: {t["stroke"]}; }}
    QPushButton[variant="chip"]:checked {{ background: {t["chip_on"]}; border-color: {t["stroke"]};
        color: {t["text"]}; font-weight: 600; }}
    QPushButton[variant="segment"] {{ background: transparent; border: 1px solid transparent; border-radius: 6px;
        padding: 6px 14px; color: {t["text2"]}; }}
    QPushButton[variant="segment"]:hover {{ color: {t["text"]}; }}
    QPushButton[variant="segment"]:checked {{ background: {t["seg_on"]}; color: {t["text"]}; font-weight: 500;
        border: 1px solid {t["line"]}; }}
    QFrame[surface="segmented"] {{ background: {t["seg_bg"]}; border: 1px solid {t["seg_bg"]}; border-radius: 8px; }}
    QPushButton[variant="tile"] {{ background: {t["card"]}; border: 1px solid {t["line"]}; border-radius: 8px;
        min-height: 40px; padding: 8px 10px; text-align: {lead}; }}
    QPushButton[variant="tile"]:hover {{ background: {t["card_hover"]}; border-color: {t["stroke"]}; }}
    QPushButton[variant="tile"]:checked {{ border: 2px solid {t["accent"]}; background: {t["accent_tint"]}; }}

    QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
        background: {t["input"]}; color: {t["text"]}; border: 1px solid {t["stroke"]};
        border-radius: 6px; padding: 7px 10px;
        selection-background-color: {t["accent"]}; selection-color: {t["accent_text"]}; }}
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDateEdit:hover, QPlainTextEdit:hover {{
        border-color: {t["stroke_strong"]}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus, QPlainTextEdit:focus {{
        border: 2px solid {t["focus"]}; padding: 6px 9px; background: {t["input"]}; }}
    QLineEdit[error="true"], QPlainTextEdit[error="true"], QComboBox[error="true"] {{
        border: 2px solid {t["error"]}; padding: 6px 9px; }}
    QFrame[surface="fieldmsg"] {{ background: transparent; border: none; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDateEdit:disabled {{
        color: {t["disabled_text"]}; background: {t["disabled_bg"]}; }}
    QComboBox[variant="pill"] {{ background: {t["card2"]}; border: 1px solid {t["stroke"]};
        border-radius: 6px; padding: 4px 10px; min-height: 18px; color: {t["text"]}; }}
    QFrame[surface="chip"] {{ background: {t["card2"]}; border: 1px solid {t["line"]}; border-radius: 6px; }}
    QFrame[surface="row"] {{ background: transparent; border: none; border-radius: 6px; }}
    QFrame[surface="row"]:hover {{ background: {t["row_hover"]}; }}
    QLineEdit[role="search"] {{ padding-{lead}: 30px; border-radius: 6px; }}
    QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({chevron}); width: 12px; height: 12px; }}
    QComboBox QAbstractItemView {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; padding: 4px;
        selection-background-color: {t["sel"]}; selection-color: {t["text"]}; outline: none; }}
    QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

    QCheckBox {{ spacing: 8px; background: transparent; }}
    QCheckBox::indicator, QListView::indicator {{ width: 18px; height: 18px; border-radius: 4px;
        border: 1px solid {t["text3"]}; background: {t["input"]}; }}
    QCheckBox::indicator:hover {{ border-color: {t["text2"]}; }}
    QCheckBox::indicator:checked, QListView::indicator:checked {{ background: {t["accent"]};
        border-color: {t["accent"]}; image: url({check}); }}
    QCheckBox:focus {{ outline: none; }}
    QCheckBox[kbfocus="true"], QRadioButton[kbfocus="true"] {{ border: 2px solid {t["focus"]};
        border-radius: 6px; padding: 2px 6px; }}
    QRadioButton {{ spacing: 12px; background: transparent; }}
    QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 9px; border: 1px solid {t["text3"]};
        background: {t["input"]}; }}
    QRadioButton::indicator:checked {{ background: {t["accent"]}; border: 4px solid {t["input"]}; }}

    QListWidget {{ background: {t["input"]}; border: 1px solid {t["line"]}; border-radius: 8px; padding: 3px;
        outline: none; }}
    QListWidget::item {{ padding: 7px 10px; border-radius: 4px; }}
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
        border: none; border-bottom: 1px solid {t["line"]}; padding: 8px 10px; }}
    QHeaderView::section:hover {{ color: {t["text"]}; background: {t["card_hover"]}; }}
    QFrame[surface="table"] {{ background: {t["card"]}; border: 1px solid {t["line"]}; border-radius: 8px; }}
    QFrame[surface="table"][active="true"] {{ border: 1px solid {t["accent"]}; }}

    QProgressBar {{ background: {t["line"]}; border: none; border-radius: 2px; max-height: 4px;
        min-height: 4px; text-align: center; color: transparent; }}
    QProgressBar::chunk {{ background: {t["accent"]}; border-radius: 2px; }}
    QProgressBar[state="done"]::chunk {{ background: {t["success"]}; }}

    QScrollBar:vertical {{ background: transparent; width: 9px; margin: 3px 2px; }}
    QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 2px 3px; }}
    QScrollBar::handle {{ background: {t["scroll"]}; border-radius: 3px; min-height: 28px; min-width: 28px; }}
    QScrollBar::handle:hover {{ background: {t["scroll_hover"]}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

    QSplitter::handle {{ background: transparent; }}
    QSplitter::handle:hover {{ background: {t["stroke"]}; }}

    QMenu {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 8px; padding: 4px; }}
    QMenu::item {{ padding: 7px 24px 7px 10px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {t["subtle_hover"]}; }}
    QMenu::separator {{ height: 1px; background: {t["line"]}; margin: 4px 6px; }}
    QToolTip {{ background: {t["tooltip"]}; color: {t["text"]}; border: 1px solid {t["stroke"]};
        padding: 5px 8px; border-radius: 4px; }}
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
