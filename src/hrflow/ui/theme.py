"""Design tokens and the application style sheet (Fluent-inspired dark and light themes).

Widgets never hard-code colours: they set semantic properties such as
``variant="primary"``, ``role="title"`` or ``surface="card"`` and the style sheet
below maps those to the active theme.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QWidget

# Spacing scale (px), radii and fixed sizes.
SPACE = {1: 4, 2: 8, 3: 12, 4: 16, 5: 24, 6: 32}
RADIUS = {"sm": 7, "md": 10, "lg": 14, "xl": 18}
SIDEBAR_EXPANDED = 252
SIDEBAR_COLLAPSED = 64
INSPECTOR_WIDTH = 320
CONFIG_WIDTH = 330

# "Night Violet": near-black surfaces, one violet accent, quiet hairline borders.
TOKENS: dict[str, dict[str, str]] = {
    "dark": {
        "hue_violet": "#A08CFF",
        "hue_teal": "#3CCFE0",
        "hue_blue": "#74A3FF",
        "hue_amber": "#F7BC4E",
        "hue_green": "#4FDB92",
        "hue_pink": "#F577B9",
        "hue_orange": "#FF9D61",
        "base": "#0B0B10",
        "sidebar": "#0B0B10",
        "layer": "#0D0D13",
        "card": "#16161E",
        "card2": "#121219",
        "card_hover": "#1B1B25",
        "card_pressed": "#121219",
        "input": "#121219",
        "stroke": "#24242F",
        "stroke_strong": "#34343F",
        "highlight": "#FFFFFF",
        "row_stroke": "#1E1E28",
        "row_hover": "#191922",
        "row_alt": "#16161E",
        "text": "#F3F3F7",
        "text2": "#A4A4B5",
        "text3": "#6E6E80",
        "accent": "#7B5CFA",
        "accent_hover": "#9077FF",
        "accent_pressed": "#6545E6",
        "accent_text": "#FFFFFF",
        "accent_tint": "#221A42",
        "accent_fg": "#B6A5FF",
        "teal": "#38C9DB",
        "violet": "#A58CFF",
        "subtle_hover": "#1A1A23",
        "nav_selected": "#1C1C26",
        "sel": "#2A2152",
        "focus": "#9077FF",
        "disabled_bg": "#16161E",
        "disabled_text": "#55556A",
        "error": "#FF6B7A",
        "error_tint": "#341A23",
        "review": "#F5C451",
        "review_tint": "#2F2610",
        "amber": "#F5C451",
        "warning": "#8FA8FF",
        "warning_tint": "#1A1F3A",
        "info": "#9A9AAE",
        "info_tint": "#18181F",
        "success": "#4CD98C",
        "success_tint": "#102A1D",
        "tooltip": "#1E1E28",
        "scroll": "#2A2A36",
        "scroll_hover": "#3B3B49",
        "hero_a": "#1A1530",
        "hero_b": "#171528",
        "hero_c": "#141424",
        "hero_stroke": "#2A2442",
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
        "base": "#F5F5F9",
        "sidebar": "#FFFFFF",
        "layer": "#F5F5F9",
        "card": "#FFFFFF",
        "card2": "#FFFFFF",
        "card_hover": "#FBFAFF",
        "card_pressed": "#F1F1F6",
        "input": "#FFFFFF",
        "stroke": "#E6E6EE",
        "stroke_strong": "#D3D3DE",
        "highlight": "#FFFFFF",
        "row_stroke": "#EFEFF4",
        "row_hover": "#F7F5FF",
        "row_alt": "#FFFFFF",
        "text": "#16161F",
        "text2": "#5C5C6F",
        "text3": "#8B8B9D",
        "accent": "#6D4AFF",
        "accent_hover": "#7E61FF",
        "accent_pressed": "#5A38EA",
        "accent_text": "#FFFFFF",
        "accent_tint": "#F0ECFF",
        "accent_fg": "#5A38EA",
        "teal": "#0E9CB0",
        "violet": "#8B6CFF",
        "subtle_hover": "#F1F1F7",
        "nav_selected": "#F2EFFF",
        "sel": "#EAE4FF",
        "focus": "#6D4AFF",
        "disabled_bg": "#F1F1F5",
        "disabled_text": "#A6A6B6",
        "error": "#D9384F",
        "error_tint": "#FDECEF",
        "review": "#B07800",
        "review_tint": "#FDF4E0",
        "amber": "#F0B429",
        "warning": "#4762D8",
        "warning_tint": "#ECEFFD",
        "info": "#5E5E72",
        "info_tint": "#F2F2F6",
        "success": "#14905A",
        "success_tint": "#E5F6EC",
        "tooltip": "#FFFFFF",
        "scroll": "#CFCFDA",
        "scroll_hover": "#ADADBE",
        "hero_a": "#F1EDFF",
        "hero_b": "#F3F0FF",
        "hero_c": "#F0F0FA",
        "hero_stroke": "#E2DCFA",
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


def ui_font_family(lang: str) -> str:
    families = set(QFontDatabase.families())
    # Segoe UI Variable has no Arabic glyphs; Segoe UI renders Arabic cleanly on Windows.
    if lang != "ar" and "Segoe UI Variable Text" in families:
        return "Segoe UI Variable Text"
    return "Segoe UI" if "Segoe UI" in families else QFont().defaultFamily()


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
    grad = (
        f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['accent_hover']}, stop:1 {t['accent_pressed']})"
    )
    grad_hover = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['accent_hover']}, stop:1 {t['accent']})"
    bar = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent']}, stop:1 {t['teal']})"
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
    QLabel[role="hero"] {{ font-size: 21pt; font-weight: 600; }}
    QLabel[role="display"] {{ font-size: 18pt; font-weight: 600; }}
    QLabel[role="title"] {{ font-size: 12.5pt; font-weight: 600; }}
    QLabel[role="subtitle"] {{ font-size: 10.5pt; font-weight: 600; }}
    QLabel[role="body"] {{ color: {t["text"]}; }}
    QLabel[role="caption"] {{ color: {t["text2"]}; font-size: 9pt; }}
    QLabel[role="overline"] {{ color: {t["text3"]}; font-size: 8pt; font-weight: 600; }}
    QLabel[role="muted"] {{ color: {t["text2"]}; }}
    QLabel[role="metric"] {{ font-size: 22pt; font-weight: 600; }}
    QLabel[role="stat"] {{ font-size: 20pt; font-weight: 600; }}
    QLabel[role="th"] {{ color: {t["text3"]}; font-size: 9pt; }}
    QLabel[role="brand"] {{ font-size: 12pt; font-weight: 700; }}
    QLabel[tone="error"] {{ color: {t["error"]}; }}
    QLabel[tone="review"] {{ color: {t["review"]}; }}
    QLabel[tone="warning"] {{ color: {t["warning"]}; }}
    QLabel[tone="success"] {{ color: {t["success"]}; }}
    QLabel[tone="accent"] {{ color: {t["accent_fg"]}; }}
    QLabel[tone="teal"] {{ color: {t["teal"]}; }}
    QLabel[tone="amber"] {{ color: {t["amber"]}; }}

    QFrame[surface="card"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 14px; }}
    QFrame[surface="card"][clickable="true"]:hover {{ background: {t["card_hover"]};
        border-color: {t["stroke_strong"]}; }}
    QFrame[surface="flat"] {{ background: transparent; border: none; }}
    QFrame[surface="inspector"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 14px; }}
    QFrame[surface="setup"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 14px; }}
    QFrame[surface="config"] {{ background: transparent; border: none;
        border-{trail}: 1px solid {t["stroke"]}; }}
    QFrame[surface="banner"] {{ border-radius: 12px; border: 1px solid {t["stroke"]}; background: {t["card"]}; }}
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

    QPushButton {{ background: {t["card"]}; color: {t["text"]}; border: 1px solid {t["stroke_strong"]};
        border-radius: 9px; padding: 7px 14px; min-height: 20px; }}
    QPushButton:hover {{ background: {t["card_hover"]}; border-color: {t["accent"]}; }}
    QPushButton:pressed {{ background: {t["card_pressed"]}; color: {t["text2"]}; }}
    QPushButton:disabled {{ background: {t["disabled_bg"]}; color: {t["disabled_text"]};
        border-color: {t["stroke"]}; }}
    QPushButton:focus {{ outline: none; }}
    QPushButton::menu-indicator {{ subcontrol-origin: padding; subcontrol-position: center {trail};
        image: url({chevron}); width: 11px; height: 11px; }}
    QPushButton[variant="primary"] {{ background: {grad}; color: {t["accent_text"]};
        border: 1px solid {t["accent_pressed"]}; font-weight: 600; padding: 7px 16px; }}
    QPushButton[variant="primary"]:hover {{ background: {grad_hover}; border-color: {t["accent_hover"]}; }}
    QPushButton[variant="primary"]:pressed {{ background: {t["accent_pressed"]}; color: {t["accent_text"]}; }}
    QPushButton[variant="primary"]:disabled {{ background: {t["disabled_bg"]}; color: {t["disabled_text"]};
        border-color: {t["stroke"]}; }}
    QPushButton[variant="ghost"] {{ background: transparent; border: 1px solid {t["stroke_strong"]}; }}
    QPushButton[variant="ghost"]:hover {{ background: {t["subtle_hover"]}; border-color: {t["accent"]}; }}
    QPushButton[variant="subtle"] {{ background: transparent; border: 1px solid transparent; }}
    QPushButton[variant="subtle"]:hover {{ background: {t["subtle_hover"]}; border-color: transparent; }}
    QPushButton[variant="subtle"]:pressed {{ background: {t["card_pressed"]}; }}
    QPushButton[variant="subtle"]:checked {{ background: {t["nav_selected"]}; }}
    QPushButton[variant="link"] {{ background: transparent; border: none; color: {t["accent_fg"]};
        padding: 2px 4px; }}
    QPushButton[variant="link"]:hover {{ text-decoration: underline; }}
    QPushButton[variant="danger"] {{ color: {t["error"]}; }}
    QPushButton[variant="nav"] {{ background: transparent; border: none; border-radius: 10px;
        padding: 8px 12px; text-align: {lead}; color: {t["text2"]}; }}
    QPushButton[variant="nav"]:hover {{ color: {t["text"]}; }}
    QPushButton[variant="nav"]:checked {{ color: {t["text"]}; font-weight: 600; }}
    QPushButton[variant="chip"] {{ background: transparent; border: 1px solid {t["stroke"]}; border-radius: 14px;
        padding: 4px 12px; min-height: 18px; color: {t["text2"]}; }}
    QPushButton[variant="chip"]:hover {{ background: {t["subtle_hover"]}; color: {t["text"]};
        border-color: {t["stroke_strong"]}; }}
    QPushButton[variant="chip"]:checked {{ background: {t["accent_tint"]}; border-color: {t["accent"]};
        color: {t["accent_fg"]}; font-weight: 600; }}
    QPushButton[variant="segment"] {{ background: transparent; border: 1px solid transparent; border-radius: 8px;
        padding: 5px 14px; color: {t["text2"]}; }}
    QPushButton[variant="segment"]:hover {{ color: {t["text"]}; background: {t["subtle_hover"]}; }}
    QPushButton[variant="segment"]:checked {{ background: {t["card_hover"]}; color: {t["text"]}; font-weight: 600;
        border: 1px solid {t["stroke_strong"]}; }}
    QFrame[surface="segmented"] {{ background: {t["card2"]}; border: 1px solid {t["stroke"]}; border-radius: 11px; }}
    QPushButton[variant="tile"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 12px;
        min-height: 40px; padding: 8px 10px; text-align: {lead}; }}
    QPushButton[variant="tile"]:hover {{ background: {t["card_hover"]}; border-color: {t["stroke_strong"]}; }}
    QPushButton[variant="tile"]:checked {{ border: 2px solid {t["accent"]}; background: {t["accent_tint"]}; }}

    QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
        background: {t["input"]}; color: {t["text"]}; border: 1px solid {t["stroke"]};
        border-radius: 9px; padding: 6px 9px;
        selection-background-color: {t["accent"]}; selection-color: {t["accent_text"]}; }}
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDateEdit:hover, QPlainTextEdit:hover {{
        border-color: {t["stroke_strong"]}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus, QPlainTextEdit:focus {{
        border: 1px solid {t["focus"]}; background: {t["card"]}; }}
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
    QCheckBox::indicator, QListView::indicator {{ width: 16px; height: 16px; border-radius: 5px;
        border: 1px solid {t["text3"]}; background: {t["input"]}; }}
    QCheckBox::indicator:hover {{ border-color: {t["accent"]}; }}
    QCheckBox::indicator:checked, QListView::indicator:checked {{ background: {t["accent"]};
        border-color: {t["accent"]}; image: url({check}); }}
    QCheckBox:focus {{ outline: none; }}
    QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1px solid {t["text3"]};
        background: {t["input"]}; }}
    QRadioButton::indicator:checked {{ background: {t["accent"]}; border: 4px solid {t["input"]}; }}

    QListWidget {{ background: {t["input"]}; border: 1px solid {t["stroke"]}; border-radius: 10px; padding: 3px;
        outline: none; }}
    QListWidget::item {{ padding: 5px 8px; border-radius: 7px; }}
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
    QHeaderView::section {{ background: {t["card"]}; color: {t["text3"]}; font-weight: 600; font-size: 8.5pt;
        border: none; border-bottom: 1px solid {t["stroke"]}; padding: 9px 10px; }}
    QHeaderView::section:hover {{ color: {t["text"]}; background: {t["card_hover"]}; }}
    QFrame[surface="table"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 14px; }}
    QFrame[surface="table"][active="true"] {{ border: 1px solid {t["accent"]}; }}

    QProgressBar {{ background: {t["stroke"]}; border: none; border-radius: 3px; max-height: 6px;
        min-height: 6px; text-align: center; color: transparent; }}
    QProgressBar::chunk {{ background: {bar}; border-radius: 3px; }}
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
    QMenu::item {{ padding: 7px 28px 7px 12px; border-radius: 7px; }}
    QMenu::item:selected {{ background: {t["subtle_hover"]}; }}
    QMenu::separator {{ height: 1px; background: {t["stroke"]}; margin: 4px 6px; }}
    QToolTip {{ background: {t["tooltip"]}; color: {t["text"]}; border: 1px solid {t["stroke_strong"]};
        padding: 6px 9px; border-radius: 8px; }}
    QMessageBox QLabel {{ color: {t["text"]}; }}
    """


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
    font = QFont(ui_font_family(lang), 10)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    app.setStyleSheet(stylesheet(_current, rtl=lang == "ar"))


def set_props(w: QWidget, **props: object) -> QWidget:
    """Set dynamic style properties and re-polish so the style sheet applies."""
    for k, v in props.items():
        w.setProperty(k, v)
    w.style().unpolish(w)
    w.style().polish(w)
    return w
