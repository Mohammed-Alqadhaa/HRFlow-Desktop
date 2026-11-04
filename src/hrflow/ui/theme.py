"""Dark (default) and light themes as Qt style sheets built from colour tokens."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

TOKENS = {
    "dark": {
        "bg": "#14181F",
        "panel": "#1B212B",
        "card": "#222A36",
        "border": "#2F3A4A",
        "text": "#E6EAF0",
        "muted": "#9AA6B6",
        "accent": "#3D8BFD",
        "accent_text": "#FFFFFF",
        "input": "#11151B",
        "hover": "#2A3444",
        "sel": "#2D5DA8",
        "error": "#FF6B6B",
        "review": "#F2B33D",
        "warning": "#5AA9FF",
        "info": "#9AA6B6",
        "ok": "#3FC27A",
        "header": "#263041",
    },
    "light": {
        "bg": "#F4F6F9",
        "panel": "#FFFFFF",
        "card": "#FFFFFF",
        "border": "#D5DBE3",
        "text": "#1C2430",
        "muted": "#5D6B7E",
        "accent": "#1F6FEB",
        "accent_text": "#FFFFFF",
        "input": "#FFFFFF",
        "hover": "#E8EEF6",
        "sel": "#CFE0FA",
        "error": "#C62828",
        "review": "#A86400",
        "warning": "#0B5CAD",
        "info": "#5D6B7E",
        "ok": "#1B7F3B",
        "header": "#E9EEF5",
    },
}

_current = "dark"


def color(name: str) -> str:
    return TOKENS[_current][name]


def severity_color(sev: str) -> str:
    return TOKENS[_current].get(sev, TOKENS[_current]["text"])


def _check_image() -> str:
    from hrflow.ui.main_window import resource_dir

    return (resource_dir() / "check.svg").as_posix()


def stylesheet(theme: str) -> str:
    t = TOKENS[theme]
    check = _check_image()
    return f"""
    QWidget {{ background: {t["bg"]}; color: {t["text"]}; font-size: 10pt; }}
    QMainWindow, QDialog {{ background: {t["bg"]}; }}
    QFrame#Sidebar {{ background: {t["panel"]}; border-right: 1px solid {t["border"]}; }}
    QListWidget#Nav {{ background: {t["panel"]}; border: none; outline: 0; }}
    QListWidget#Nav::item {{ padding: 9px 14px; border-radius: 6px; margin: 2px 8px; }}
    QListWidget#Nav::item:hover {{ background: {t["hover"]}; }}
    QListWidget#Nav::item:selected {{ background: {t["accent"]}; color: {t["accent_text"]}; }}
    QLabel#AppTitle {{ font-size: 15pt; font-weight: 700; padding: 14px 16px 2px 16px; background: transparent; }}
    QLabel#AppSubtitle {{ color: {t["muted"]}; padding: 0 16px 12px 16px; background: transparent; }}
    QLabel#PageTitle {{ font-size: 16pt; font-weight: 700; background: transparent; }}
    QLabel#Muted, QLabel#Help {{ color: {t["muted"]}; background: transparent; }}
    QLabel#SectionTitle {{ font-size: 11pt; font-weight: 700; background: transparent; padding-top: 6px; }}
    QLabel#Banner {{ background: {t["card"]}; border: 1px solid {t["review"]}; border-radius: 6px; padding: 8px; }}
    QLabel#ErrorText {{ color: {t["error"]}; background: transparent; }}
    QLabel#OkText {{ color: {t["ok"]}; background: transparent; }}
    QFrame#Card, QGroupBox {{ background: {t["card"]}; border: 1px solid {t["border"]}; border-radius: 8px; }}
    QGroupBox {{ margin-top: 14px; padding: 12px 8px 8px 8px; font-weight: 600; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; right: 10px; padding: 0 4px; }}
    QFrame#Card QLabel, QGroupBox QLabel, QGroupBox QCheckBox {{ background: transparent; }}
    QFrame#DropZone {{ border: 2px dashed {t["border"]}; border-radius: 8px; background: {t["panel"]}; }}
    QFrame#DropZone[active="true"] {{ border-color: {t["accent"]}; }}
    QPushButton {{ background: {t["card"]}; border: 1px solid {t["border"]}; border-radius: 6px; padding: 6px 14px; }}
    QPushButton:hover {{ background: {t["hover"]}; }}
    QPushButton:disabled {{ color: {t["muted"]}; }}
    QPushButton#Primary {{ background: {t["accent"]}; color: {t["accent_text"]}; border: none; font-weight: 600; }}
    QPushButton#Primary:disabled {{ background: {t["border"]}; color: {t["muted"]}; }}
    QPushButton#TaskCard {{ text-align: left; padding: 14px; font-size: 10.5pt; }}
    QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
        background: {t["input"]}; border: 1px solid {t["border"]}; border-radius: 5px; padding: 4px 6px; }}
    QComboBox QAbstractItemView {{ background: {t["input"]}; selection-background-color: {t["sel"]}; }}
    QListWidget {{ background: {t["input"]}; border: 1px solid {t["border"]}; border-radius: 5px; }}
    QTableView {{ background: {t["input"]}; alternate-background-color: {t["panel"]}; gridline-color: {t["border"]};
        selection-background-color: {t["sel"]}; border: 1px solid {t["border"]}; }}
    QHeaderView::section {{ background: {t["header"]}; color: {t["text"]}; padding: 5px; border: none;
        border-right: 1px solid {t["border"]}; border-bottom: 1px solid {t["border"]}; font-weight: 600; }}
    QTabWidget::pane {{ border: 1px solid {t["border"]}; border-radius: 6px; top: -1px; }}
    QTabBar::tab {{ background: {t["panel"]}; padding: 7px 14px; border: 1px solid {t["border"]};
        border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }}
    QTabBar::tab:selected {{ background: {t["card"]}; font-weight: 600; }}
    QProgressBar {{ border: 1px solid {t["border"]}; border-radius: 5px; text-align: center; background: {t["input"]}; }}
    QProgressBar::chunk {{ background: {t["accent"]}; border-radius: 4px; }}
    QScrollArea {{ border: none; }}
    QSplitter::handle {{ background: {t["border"]}; }}
    QToolTip {{ background: {t["card"]}; color: {t["text"]}; border: 1px solid {t["border"]}; }}
    QCheckBox::indicator, QListView::indicator {{ width: 15px; height: 15px; border: 1px solid {t["muted"]};
        border-radius: 3px; background: {t["input"]}; }}
    QCheckBox::indicator:checked, QListView::indicator:checked {{ background: {t["accent"]};
        border-color: {t["accent"]}; image: url({check}); }}
    QRadioButton::indicator {{ width: 14px; height: 14px; border: 1px solid {t["muted"]}; border-radius: 8px;
        background: {t["input"]}; }}
    QRadioButton::indicator:checked {{ background: {t["accent"]}; border: 3px solid {t["input"]};
        outline: 1px solid {t["accent"]}; }}
    QScrollBar:vertical {{ background: {t["panel"]}; width: 11px; margin: 0; }}
    QScrollBar:horizontal {{ background: {t["panel"]}; height: 11px; margin: 0; }}
    QScrollBar::handle {{ background: {t["border"]}; border-radius: 5px; min-height: 24px; min-width: 24px; }}
    QScrollBar::handle:hover {{ background: {t["muted"]}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
    """


def apply_theme(app: QApplication, theme: str) -> None:
    global _current
    _current = theme if theme in TOKENS else "dark"
    t = TOKENS[_current]
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(t["bg"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(t["input"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(t["panel"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(t["card"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(t["sel"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(t["muted"]))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(_current))
