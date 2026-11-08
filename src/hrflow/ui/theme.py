"""Design tokens and the application style sheet (Fluent-inspired dark and light themes).

Widgets never hard-code colours: they set semantic properties such as
``variant="primary"``, ``role="title"`` or ``surface="card"`` and the style sheet
below maps those to the active theme.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QWidget

# Spacing scale (px) and fixed sizes.
SPACE = {1: 4, 2: 8, 3: 12, 4: 16, 5: 24, 6: 32}
SIDEBAR_EXPANDED = 228
SIDEBAR_COLLAPSED = 60
INSPECTOR_WIDTH = 320
CONFIG_WIDTH = 330

TOKENS: dict[str, dict[str, str]] = {
    "dark": {
        "base": "#1C1C1F",
        "layer": "#232327",
        "card": "#2A2A2F",
        "card_hover": "#323238",
        "card_pressed": "#26262B",
        "input": "#1E1E22",
        "stroke": "#36363D",
        "stroke_strong": "#4A4A53",
        "row_stroke": "#2F2F35",
        "row_hover": "#2E2E34",
        "row_alt": "#26262B",
        "text": "#F2F2F4",
        "text2": "#B3B3BC",
        "text3": "#83838D",
        "accent": "#6CB4FF",
        "accent_hover": "#86C2FF",
        "accent_pressed": "#5AA2EE",
        "accent_text": "#08111F",
        "accent_tint": "#203247",
        "accent_fg": "#9CCBFF",
        "subtle_hover": "#2C2C32",
        "nav_selected": "#2E2E35",
        "sel": "#24384F",
        "focus": "#6CB4FF",
        "disabled_bg": "#2A2A2F",
        "disabled_text": "#6A6A73",
        "error": "#FF8A80",
        "error_tint": "#3A2224",
        "review": "#F7C04A",
        "review_tint": "#382F1B",
        "warning": "#8AB4F8",
        "warning_tint": "#1F2C40",
        "info": "#A9A9B3",
        "info_tint": "#2C2C31",
        "success": "#6CCB8B",
        "success_tint": "#1E3326",
        "tooltip": "#2F2F35",
        "scroll": "#46464F",
        "scroll_hover": "#5E5E69",
    },
    "light": {
        "base": "#EEF0F3",
        "layer": "#F8F9FA",
        "card": "#FFFFFF",
        "card_hover": "#F6F7F9",
        "card_pressed": "#EEF0F3",
        "input": "#FFFFFF",
        "stroke": "#E1E3E8",
        "stroke_strong": "#C9CCD3",
        "row_stroke": "#ECEEF1",
        "row_hover": "#F3F6FA",
        "row_alt": "#FAFBFC",
        "text": "#1A1C20",
        "text2": "#5B606B",
        "text3": "#868B96",
        "accent": "#0F6CBD",
        "accent_hover": "#1A7AD0",
        "accent_pressed": "#0C5CA3",
        "accent_text": "#FFFFFF",
        "accent_tint": "#E6F0FA",
        "accent_fg": "#0F5FA8",
        "subtle_hover": "#E6E8EC",
        "nav_selected": "#E1E5EB",
        "sel": "#DCEBFA",
        "focus": "#0F6CBD",
        "disabled_bg": "#F0F1F3",
        "disabled_text": "#A3A7AF",
        "error": "#C4314B",
        "error_tint": "#FCEBEE",
        "review": "#9A5B00",
        "review_tint": "#FDF3E1",
        "warning": "#1D5FB0",
        "warning_tint": "#E8F0FB",
        "info": "#5B606B",
        "info_tint": "#F0F1F3",
        "success": "#107C41",
        "success_tint": "#E6F4EC",
        "tooltip": "#FFFFFF",
        "scroll": "#C6C9D0",
        "scroll_hover": "#A8ACB5",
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


def stylesheet(theme: str, rtl: bool = False) -> str:
    t = TOKENS[theme]
    check = _resource("check-dark.svg" if theme == "dark" else "check.svg")
    chevron = _resource("chevron-down-dark.svg" if theme == "dark" else "chevron-down-light.svg")
    lead = "right" if rtl else "left"
    trail = "left" if rtl else "right"
    return f"""
    QMainWindow, QWidget#AppRoot, QWidget#Sidebar {{ background: {t["base"]}; }}
    QDialog {{ background: {t["layer"]}; }}
    QWidget#ContentLayer {{ background: {t["layer"]}; border: 1px solid {t["stroke"]};
        border-top-{lead}-radius: 10px; border-{trail}: none; border-bottom: none; }}
    QWidget#Transparent, QScrollArea > QWidget > QWidget#Transparent {{ background: transparent; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}

    QLabel {{ background: transparent; }}
    QLabel[role="display"] {{ font-size: 19pt; font-weight: 600; }}
    QLabel[role="title"] {{ font-size: 13pt; font-weight: 600; }}
    QLabel[role="subtitle"] {{ font-size: 10.5pt; font-weight: 600; }}
    QLabel[role="body"] {{ color: {t["text"]}; }}
    QLabel[role="caption"] {{ color: {t["text2"]}; font-size: 9pt; }}
    QLabel[role="muted"] {{ color: {t["text2"]}; }}
    QLabel[role="metric"] {{ font-size: 20pt; font-weight: 600; }}
    QLabel[role="brand"] {{ font-size: 12pt; font-weight: 700; }}
    QLabel[tone="error"] {{ color: {t["error"]}; }}
    QLabel[tone="review"] {{ color: {t["review"]}; }}
    QLabel[tone="warning"] {{ color: {t["warning"]}; }}
    QLabel[tone="success"] {{ color: {t["success"]}; }}
    QLabel[tone="accent"] {{ color: {t["accent_fg"]}; }}

    QFrame[surface="card"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 8px; }}
    QFrame[surface="card"][clickable="true"]:hover {{ background: {t["card_hover"]};
        border-color: {t["stroke_strong"]}; }}
    QFrame[surface="flat"] {{ background: transparent; border: none; }}
    QFrame[surface="inspector"] {{ background: {t["card"]}; border: none;
        border-{lead}: 1px solid {t["stroke"]}; }}
    QFrame[surface="config"] {{ background: transparent; border: none;
        border-{trail}: 1px solid {t["stroke"]}; }}
    QFrame[surface="banner"] {{ border-radius: 6px; border: 1px solid {t["stroke"]}; background: {t["card"]}; }}
    QFrame[surface="banner"][tone="error"] {{ background: {t["error_tint"]}; border-color: {t["error"]}; }}
    QFrame[surface="banner"][tone="review"] {{ background: {t["review_tint"]}; border-color: {t["review"]}; }}
    QFrame[surface="banner"][tone="success"] {{ background: {t["success_tint"]}; border-color: {t["success"]}; }}
    QFrame[surface="banner"][tone="info"] {{ background: {t["accent_tint"]}; border-color: {t["accent"]}; }}
    QFrame[surface="drop"] {{ background: {t["input"]}; border: 1px dashed {t["stroke_strong"]};
        border-radius: 8px; }}
    QFrame[surface="drop"][active="true"] {{ border: 1px solid {t["accent"]}; background: {t["accent_tint"]}; }}
    QFrame[surface="divider"] {{ background: {t["stroke"]}; border: none; }}
    QFrame#Toast {{ background: {t["card"]}; border: 1px solid {t["stroke_strong"]}; border-radius: 8px; }}
    QFrame#Palette {{ background: {t["card"]}; border: 1px solid {t["stroke_strong"]}; border-radius: 10px; }}

    QPushButton {{ background: {t["card"]}; color: {t["text"]}; border: 1px solid {t["stroke"]};
        border-bottom-color: {t["stroke_strong"]}; border-radius: 6px; padding: 6px 14px; min-height: 20px; }}
    QPushButton:hover {{ background: {t["card_hover"]}; }}
    QPushButton:pressed {{ background: {t["card_pressed"]}; color: {t["text2"]}; }}
    QPushButton:disabled {{ background: {t["disabled_bg"]}; color: {t["disabled_text"]};
        border-color: {t["stroke"]}; }}
    QPushButton:focus {{ outline: none; }}
    QPushButton[variant="primary"] {{ background: {t["accent"]}; color: {t["accent_text"]};
        border: 1px solid {t["accent_pressed"]}; font-weight: 600; }}
    QPushButton[variant="primary"]:hover {{ background: {t["accent_hover"]}; }}
    QPushButton[variant="primary"]:pressed {{ background: {t["accent_pressed"]}; color: {t["accent_text"]}; }}
    QPushButton[variant="primary"]:disabled {{ background: {t["disabled_bg"]}; color: {t["disabled_text"]};
        border-color: {t["stroke"]}; }}
    QPushButton[variant="subtle"] {{ background: transparent; border: 1px solid transparent; }}
    QPushButton[variant="subtle"]:hover {{ background: {t["subtle_hover"]}; }}
    QPushButton[variant="subtle"]:pressed {{ background: {t["card_pressed"]}; }}
    QPushButton[variant="subtle"]:checked {{ background: {t["nav_selected"]}; }}
    QPushButton[variant="link"] {{ background: transparent; border: none; color: {t["accent_fg"]};
        padding: 2px 4px; }}
    QPushButton[variant="link"]:hover {{ text-decoration: underline; }}
    QPushButton[variant="danger"] {{ color: {t["error"]}; }}
    QPushButton[variant="nav"] {{ background: transparent; border: 1px solid transparent; border-radius: 6px;
        padding: 7px 10px; text-align: {lead}; color: {t["text"]}; }}
    QPushButton[variant="nav"]:hover {{ background: {t["subtle_hover"]}; }}
    QPushButton[variant="nav"]:checked {{ background: {t["nav_selected"]}; font-weight: 600; }}
    QPushButton[variant="chip"] {{ background: transparent; border: 1px solid {t["stroke"]}; border-radius: 13px;
        padding: 3px 11px; min-height: 18px; color: {t["text2"]}; }}
    QPushButton[variant="chip"]:hover {{ background: {t["subtle_hover"]}; color: {t["text"]}; }}
    QPushButton[variant="chip"]:checked {{ background: {t["accent_tint"]}; border-color: {t["accent"]};
        color: {t["accent_fg"]}; font-weight: 600; }}
    QPushButton[variant="segment"] {{ background: transparent; border: 1px solid transparent; border-radius: 6px;
        padding: 5px 14px; color: {t["text2"]}; }}
    QPushButton[variant="segment"]:hover {{ color: {t["text"]}; background: {t["subtle_hover"]}; }}
    QPushButton[variant="segment"]:checked {{ background: {t["card"]}; color: {t["text"]}; font-weight: 600;
        border: 1px solid {t["stroke"]}; }}
    QFrame[surface="segmented"] {{ background: {t["base"]}; border: 1px solid {t["stroke"]}; border-radius: 8px; }}
    QPushButton[variant="tile"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 8px; min-height: 40px;
        padding: 8px 10px; text-align: {lead}; }}
    QPushButton[variant="tile"]:hover {{ background: {t["card_hover"]}; border-color: {t["stroke_strong"]}; }}
    QPushButton[variant="tile"]:checked {{ border: 2px solid {t["accent"]}; background: {t["accent_tint"]}; }}

    QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
        background: {t["input"]}; color: {t["text"]}; border: 1px solid {t["stroke"]};
        border-bottom: 1px solid {t["stroke_strong"]}; border-radius: 6px; padding: 5px 8px;
        selection-background-color: {t["accent"]}; selection-color: {t["accent_text"]}; }}
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDateEdit:hover, QPlainTextEdit:hover {{
        border-color: {t["stroke_strong"]}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus, QPlainTextEdit:focus {{
        border-bottom: 2px solid {t["focus"]}; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDateEdit:disabled {{
        color: {t["disabled_text"]}; background: {t["disabled_bg"]}; }}
    QLineEdit[role="search"] {{ padding-{lead}: 30px; border-radius: 6px; }}
    QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({chevron}); width: 12px; height: 12px; }}
    QComboBox QAbstractItemView {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; padding: 4px;
        selection-background-color: {t["sel"]}; selection-color: {t["text"]}; outline: none; }}
    QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

    QCheckBox {{ spacing: 8px; background: transparent; }}
    QCheckBox::indicator, QListView::indicator {{ width: 16px; height: 16px; border-radius: 4px;
        border: 1px solid {t["text3"]}; background: {t["input"]}; }}
    QCheckBox::indicator:hover {{ border-color: {t["text2"]}; }}
    QCheckBox::indicator:checked, QListView::indicator:checked {{ background: {t["accent"]};
        border-color: {t["accent"]}; image: url({check}); }}
    QCheckBox:focus {{ outline: none; }}
    QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1px solid {t["text3"]};
        background: {t["input"]}; }}
    QRadioButton::indicator:checked {{ background: {t["accent"]}; border: 4px solid {t["input"]}; }}

    QListWidget {{ background: {t["input"]}; border: 1px solid {t["stroke"]}; border-radius: 6px; padding: 2px;
        outline: none; }}
    QListWidget::item {{ padding: 4px 6px; border-radius: 4px; }}
    QListWidget::item:hover {{ background: {t["row_hover"]}; }}
    QListWidget::item:selected {{ background: {t["sel"]}; color: {t["text"]}; }}
    QListWidget[surface="plain"] {{ background: transparent; border: none; }}

    QTableView {{ background: {t["card"]}; alternate-background-color: {t["row_alt"]}; border: none;
        gridline-color: transparent; selection-background-color: {t["sel"]}; selection-color: {t["text"]};
        outline: none; }}
    QTableView::item {{ padding: 0 8px; border-bottom: 1px solid {t["row_stroke"]}; }}
    QTableView::item:hover {{ background: {t["row_hover"]}; }}
    QTableView::item:selected {{ background: {t["sel"]}; color: {t["text"]}; }}
    QTableView QTableCornerButton::section {{ background: {t["card"]}; border: none; }}
    QHeaderView {{ background: {t["card"]}; }}
    QHeaderView::section {{ background: {t["card"]}; color: {t["text2"]}; font-weight: 600; border: none;
        border-bottom: 1px solid {t["stroke"]}; padding: 7px 8px; }}
    QHeaderView::section:hover {{ color: {t["text"]}; background: {t["card_hover"]}; }}
    QFrame[surface="table"] {{ background: {t["card"]}; border: 1px solid {t["stroke"]}; border-radius: 8px; }}

    QProgressBar {{ background: {t["stroke"]}; border: none; border-radius: 2px; max-height: 4px;
        min-height: 4px; text-align: center; color: transparent; }}
    QProgressBar::chunk {{ background: {t["accent"]}; border-radius: 2px; }}
    QProgressBar[state="done"]::chunk {{ background: {t["success"]}; }}

    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle {{ background: {t["scroll"]}; border-radius: 3px; min-height: 28px; min-width: 28px; }}
    QScrollBar::handle:hover {{ background: {t["scroll_hover"]}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

    QSplitter::handle {{ background: transparent; }}
    QSplitter::handle:hover {{ background: {t["stroke_strong"]}; }}

    QMenu {{ background: {t["card"]}; border: 1px solid {t["stroke_strong"]}; border-radius: 8px; padding: 4px; }}
    QMenu::item {{ padding: 7px 28px 7px 12px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {t["subtle_hover"]}; }}
    QMenu::separator {{ height: 1px; background: {t["stroke"]}; margin: 4px 6px; }}
    QToolTip {{ background: {t["tooltip"]}; color: {t["text"]}; border: 1px solid {t["stroke_strong"]};
        padding: 6px 8px; border-radius: 6px; }}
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
