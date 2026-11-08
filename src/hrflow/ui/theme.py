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
SIDEBAR_EXPANDED = 236
SIDEBAR_COLLAPSED = 64
INSPECTOR_WIDTH = 320
CONFIG_WIDTH = 330

# "Midnight Indigo": layered navy surfaces, one indigo accent, teal for data highlights.
TOKENS: dict[str, dict[str, str]] = {
    "dark": {
        "base": "#090E1C",
        "sidebar": "#0C1225",
        "layer": "#0D1428",
        "card": "#111932",
        "card2": "#0F162D",
        "card_hover": "#16203E",
        "card_pressed": "#0F172E",
        "input": "#0D1429",
        "stroke": "#1E2848",
        "stroke_strong": "#2D3964",
        "highlight": "#FFFFFF",
        "row_stroke": "#172039",
        "row_hover": "#151E3B",
        "row_alt": "#0F172F",
        "text": "#E9ECF8",
        "text2": "#A3ACCB",
        "text3": "#6E7899",
        "accent": "#6F7DFF",
        "accent_hover": "#8591FF",
        "accent_pressed": "#5965EC",
        "accent_text": "#FFFFFF",
        "accent_tint": "#1B2352",
        "accent_fg": "#A9B3FF",
        "teal": "#2CC5D9",
        "violet": "#8B6CFF",
        "subtle_hover": "#172142",
        "nav_selected": "#1A2252",
        "sel": "#1E2A5E",
        "focus": "#8591FF",
        "disabled_bg": "#121A31",
        "disabled_text": "#56607F",
        "error": "#FF6B7A",
        "error_tint": "#361A29",
        "review": "#F5B547",
        "review_tint": "#33270F",
        "warning": "#79A6FF",
        "warning_tint": "#15234A",
        "info": "#9AA3C4",
        "info_tint": "#151D37",
        "success": "#2FD3A7",
        "success_tint": "#0E2C2B",
        "tooltip": "#18213F",
        "scroll": "#26315A",
        "scroll_hover": "#38457A",
        "hero_a": "#17204B",
        "hero_b": "#1A1E4C",
        "hero_c": "#11294A",
        "hero_stroke": "#283270",
        "glow_a": "#7C6CFF",
        "glow_b": "#2CC5D9",
        "shadow": "#000000",
    },
    "light": {
        "base": "#EDF0F8",
        "sidebar": "#E9EDF7",
        "layer": "#F5F7FC",
        "card": "#FFFFFF",
        "card2": "#FBFCFF",
        "card_hover": "#F7F8FE",
        "card_pressed": "#EEF1F9",
        "input": "#FFFFFF",
        "stroke": "#E0E5F1",
        "stroke_strong": "#C8D0E4",
        "highlight": "#FFFFFF",
        "row_stroke": "#EDF0F7",
        "row_hover": "#F3F5FD",
        "row_alt": "#FAFBFE",
        "text": "#131A33",
        "text2": "#525B7A",
        "text3": "#7D86A3",
        "accent": "#4F5BD8",
        "accent_hover": "#5E6AE6",
        "accent_pressed": "#414CC2",
        "accent_text": "#FFFFFF",
        "accent_tint": "#ECEEFF",
        "accent_fg": "#3F4AC4",
        "teal": "#0E9CB0",
        "violet": "#7457F0",
        "subtle_hover": "#E7EAF7",
        "nav_selected": "#E1E5FB",
        "sel": "#E0E4FD",
        "focus": "#4F5BD8",
        "disabled_bg": "#EFF1F7",
        "disabled_text": "#A2A9C0",
        "error": "#D23B53",
        "error_tint": "#FDECEF",
        "review": "#A35E00",
        "review_tint": "#FDF3E2",
        "warning": "#2F62D0",
        "warning_tint": "#E9F0FD",
        "info": "#5B6380",
        "info_tint": "#F0F2F8",
        "success": "#0E8A5F",
        "success_tint": "#E4F6EF",
        "tooltip": "#FFFFFF",
        "scroll": "#C6CCE0",
        "scroll_hover": "#A6AFCA",
        "hero_a": "#E8EAFF",
        "hero_b": "#E9EEFF",
        "hero_c": "#E2F4F8",
        "hero_stroke": "#D5DAF5",
        "glow_a": "#8B7BFF",
        "glow_b": "#33C3D6",
        "shadow": "#1B2550",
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
    QWidget#ContentLayer {{ background: {t["layer"]}; border: 1px solid {t["stroke"]};
        border-top-{lead}-radius: 16px; border-{trail}: none; border-bottom: none; }}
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
    QLabel[role="brand"] {{ font-size: 12pt; font-weight: 700; }}
    QLabel[tone="error"] {{ color: {t["error"]}; }}
    QLabel[tone="review"] {{ color: {t["review"]}; }}
    QLabel[tone="warning"] {{ color: {t["warning"]}; }}
    QLabel[tone="success"] {{ color: {t["success"]}; }}
    QLabel[tone="accent"] {{ color: {t["accent_fg"]}; }}
    QLabel[tone="teal"] {{ color: {t["teal"]}; }}

    QFrame[surface="card"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 14px; }}
    QFrame[surface="card"][clickable="true"]:hover {{ background: {t["card_hover"]};
        border-color: {t["stroke_strong"]}; }}
    QFrame[surface="flat"] {{ background: transparent; border: none; }}
    QFrame[surface="inspector"] {{ background: {t["card2"]}; border: none;
        border-{lead}: 1px solid {t["stroke"]}; }}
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
    QTableView QTableCornerButton::section {{ background: {t["card2"]}; border: none; }}
    QHeaderView {{ background: {t["card2"]}; }}
    QHeaderView::section {{ background: {t["card2"]}; color: {t["text3"]}; font-weight: 600; font-size: 8.5pt;
        border: none; border-bottom: 1px solid {t["stroke"]}; padding: 9px 10px; }}
    QHeaderView::section:hover {{ color: {t["text"]}; background: {t["card_hover"]}; }}
    QFrame[surface="table"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 14px; }}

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
