"""A small, consistent line-icon set (24 px grid, 1.8 px stroke) rendered from inline SVG.

Icons are recoloured at runtime to follow the active theme, so one definition serves
dark and light mode. Directional icons are mirrored for right-to-left layouts.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from hrflow.ui import theme

_P = {
    "home": ['<path d="M3.5 10.5 12 3.5l8.5 7"/>', '<path d="M5.5 9v11.5h4.5v-6h4v6h4.5V9"/>'],
    "dashboard": [
        '<rect x="3.5" y="3.5" width="7" height="7" rx="1.8"/>',
        '<rect x="13.5" y="3.5" width="7" height="7" rx="1.8"/>',
        '<rect x="3.5" y="13.5" width="7" height="7" rx="1.8"/>',
        '<rect x="13.5" y="13.5" width="7" height="7" rx="1.8"/>',
    ],
    "sun": [
        '<circle cx="12" cy="12" r="3.8"/>',
        '<path d="M12 2.8v2.2M12 19v2.2M2.8 12H5M19 12h2.2M5.5 5.5l1.6 1.6M16.9 16.9l1.6 1.6'
        'M5.5 18.5l1.6-1.6M16.9 7.1l1.6-1.6"/>',
    ],
    "moon": ['<path d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10Z"/>'],
    "trend_up": ['<path d="m3.5 16.5 6-6 4 4 7-7"/>', '<path d="M15 7.5h5.5V13"/>'],
    "trend_down": ['<path d="m3.5 7.5 6 6 4-4 7 7"/>', '<path d="M15 16.5h5.5V11"/>'],
    "calendar": [
        '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/>',
        '<path d="M3.5 9.5h17"/>',
        '<path d="M8 3v4"/>',
        '<path d="M16 3v4"/>',
    ],
    "inspect": [
        '<path d="M13 3.5H6.5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2H11"/>',
        '<path d="M13 3.5v4.5h4.5"/>',
        '<path d="M17.5 8 13 3.5"/>',
        '<circle cx="16.5" cy="16" r="3.2"/>',
        '<path d="m18.9 18.4 2.3 2.3"/>',
    ],
    "attendance": ['<circle cx="12" cy="12" r="8.5"/>', '<path d="M12 7.5V12l3 2"/>'],
    "employees": [
        '<circle cx="9" cy="8" r="3.4"/>',
        '<path d="M3 20c0-3.5 2.7-5.8 6-5.8s6 2.3 6 5.8"/>',
        '<path d="M15.5 4.8a3.2 3.2 0 0 1 0 6.3"/>',
        '<path d="M17.6 14.5c2 .6 3.4 2.5 3.4 5.5"/>',
    ],
    "compare": [
        '<path d="M7 4 3.5 7.5 7 11"/>',
        '<path d="M3.5 7.5H17"/>',
        '<path d="m17 13 3.5 3.5L17 20"/>',
        '<path d="M20.5 16.5H7"/>',
    ],
    "payroll": [
        '<rect x="3" y="6" width="18" height="13" rx="2.5"/>',
        '<path d="M3 10h18"/>',
        '<path d="M15.5 14.5h2.5"/>',
    ],
    "expiry": [
        '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/>',
        '<path d="M3.5 9.5h17"/>',
        '<path d="M8 3v4"/>',
        '<path d="M16 3v4"/>',
        '<path d="M12 12.5v3l2 1.2"/>',
    ],
    "reports": [
        '<path d="M4 20.5h16"/>',
        '<path d="M7 16.5v-5"/>',
        '<path d="M12 16.5V6"/>',
        '<path d="M17 16.5v-8"/>',
    ],
    "settings": [
        '<path d="M4 6.5h9"/>',
        '<path d="M17 6.5h3"/>',
        '<circle cx="15" cy="6.5" r="2"/>',
        '<path d="M4 12h3"/>',
        '<path d="M11 12h9"/>',
        '<circle cx="9" cy="12" r="2"/>',
        '<path d="M4 17.5h10"/>',
        '<path d="M18 17.5h2"/>',
        '<circle cx="16" cy="17.5" r="2"/>',
    ],
    "search": ['<circle cx="10.5" cy="10.5" r="6.5"/>', '<path d="m15.5 15.5 4.5 4.5"/>'],
    "filter": ['<path d="M3.5 5h17l-6.5 7.5V19l-4 2v-8.5z"/>'],
    "error": ['<circle cx="12" cy="12" r="8.5"/>', '<path d="m9 9 6 6"/>', '<path d="m15 9-6 6"/>'],
    "review": [
        '<path d="M10.3 4.3 2.9 17.4a2 2 0 0 0 1.7 3h14.8a2 2 0 0 0 1.7-3L13.7 4.3a2 2 0 0 0-3.4 0z"/>',
        '<path d="M12 9.5v4"/>',
        '<path d="M12 17h.01"/>',
    ],
    "warning": ['<path d="M5.5 21V4"/>', '<path d="M5.5 4.5h11.5l-2.2 4 2.2 4H5.5"/>'],
    "info": ['<circle cx="12" cy="12" r="8.5"/>', '<path d="M12 11v5.5"/>', '<path d="M12 7.8h.01"/>'],
    "success": ['<circle cx="12" cy="12" r="8.5"/>', '<path d="m8.3 12.3 2.5 2.5 5-5.3"/>'],
    "upload": [
        '<path d="M13.5 3.5H6.5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-9z"/>',
        '<path d="M13.5 3.5v6h6"/>',
        '<path d="M12 13v5"/>',
        '<path d="m9.5 15.5 2.5-2.5 2.5 2.5"/>',
    ],
    "file": [
        '<path d="M13.5 3.5H6.5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-9z"/>',
        '<path d="M13.5 3.5v6h6"/>',
        '<path d="M8.5 13.5h7"/>',
        '<path d="M8.5 17h5"/>',
    ],
    "play": ['<path d="M7.5 5v14l11-7z"/>'],
    "export": [
        '<path d="M12 3.5v11.5"/>',
        '<path d="m7.5 10.5 4.5 4.5 4.5-4.5"/>',
        '<path d="M4.5 16.5v2a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-2"/>',
    ],
    "close": ['<path d="m6.5 6.5 11 11"/>', '<path d="m17.5 6.5-11 11"/>'],
    "chevron_right": ['<path d="m9.5 6 6 6-6 6"/>'],
    "chevron_left": ['<path d="m14.5 6-6 6 6 6"/>'],
    "chevron_down": ['<path d="m6 9.5 6 6 6-6"/>'],
    "chevron_up": ['<path d="m6 14.5 6-6 6 6"/>'],
    "menu": ['<path d="M4 6.5h16"/>', '<path d="M4 12h16"/>', '<path d="M4 17.5h16"/>'],
    "bookmark": ['<path d="M6.5 3.5h11v17l-5.5-4-5.5 4z"/>'],
    "history": [
        '<path d="M3.8 12a8.2 8.2 0 1 0 2.4-5.8"/>',
        '<path d="M3.5 3.8v4.4h4.4"/>',
        '<path d="M12 8v4.2l2.8 1.8"/>',
    ],
    "panel": ['<rect x="3" y="4" width="18" height="16" rx="2.5"/>', '<path d="M15 4v16"/>'],
    "refresh": [
        '<path d="M19.5 11a7.7 7.7 0 0 0-14.2-3.5"/>',
        '<path d="M4.5 3.5v4.2h4.2"/>',
        '<path d="M4.5 13a7.7 7.7 0 0 0 14.2 3.5"/>',
        '<path d="M19.5 20.5v-4.2h-4.2"/>',
    ],
    "trash": [
        '<path d="M4 7h16"/>',
        '<path d="M10 11v6"/>',
        '<path d="M14 11v6"/>',
        '<path d="m6 7 1 13h10l1-13"/>',
        '<path d="M9 7V4h6v3"/>',
    ],
    "more": [
        '<circle cx="5.5" cy="12" r="1.2" fill="currentColor"/>',
        '<circle cx="12" cy="12" r="1.2" fill="currentColor"/>',
        '<circle cx="18.5" cy="12" r="1.2" fill="currentColor"/>',
    ],
    "table": [
        '<rect x="3" y="4" width="18" height="16" rx="2.5"/>',
        '<path d="M3 9.5h18"/>',
        '<path d="M9.5 4v16"/>',
    ],
    "columns": [
        '<path d="M4 7h5"/>',
        '<path d="M4 17h5"/>',
        '<path d="M15 7h5"/>',
        '<path d="M15 17h5"/>',
        '<path d="M9 7c3 0 3 10 6 10"/>',
    ],
    "check": ['<path d="m5 12.5 4.5 4.5L19 7.5"/>'],
    "plus": ['<path d="M12 5v14"/>', '<path d="M5 12h14"/>'],
    "lock": [
        '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/>',
        '<path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
    ],
    "folder": ['<path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>'],
    "merge": [
        '<path d="M6.5 3.5v5a6 6 0 0 0 6 6h5"/>',
        '<path d="m14.5 11.5 3 3-3 3"/>',
        '<path d="M6.5 20.5v-5"/>',
    ],
    "workflow": [
        '<rect x="3.5" y="3.5" width="7" height="7" rx="2"/>',
        '<rect x="13.5" y="13.5" width="7" height="7" rx="2"/>',
        '<path d="M10.5 7h4a3 3 0 0 1 3 3v3.5"/>',
    ],
    "edit": ['<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/>', '<path d="m13.5 6.5 4 4"/>'],
    "shield": [
        '<path d="M12 3.5 5 6v5.5c0 4.3 3 7.8 7 9 4-1.2 7-4.7 7-9V6z"/>',
        '<path d="m9 12 2.2 2.2L15.5 10"/>',
    ],
    "inbox": ['<path d="M4 13 6.5 5h11L20 13v6.5H4Z"/>', '<path d="M4 13h5a3 3 0 0 0 6 0h5"/>'],
    "arrow_right": ['<path d="M5 12h14"/>', '<path d="m13 6 6 6-6 6"/>'],
    "arrow_left": ['<path d="M19 12H5"/>', '<path d="m11 6-6 6 6 6"/>'],
}

MIRRORED = {
    "chevron_right": "chevron_left",
    "chevron_left": "chevron_right",
    "arrow_right": "arrow_left",
    "arrow_left": "arrow_right",
}


def svg(name: str, stroke: str) -> bytes:
    body = "".join(_P[name]).replace("currentColor", stroke)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{stroke}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    ).encode()


@lru_cache(maxsize=512)
def _pixmap(name: str, stroke: str, size: int, dpr: float) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(svg(name, stroke)))
    px = QPixmap(QSize(round(size * dpr), round(size * dpr)))
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size * dpr, size * dpr))
    painter.end()
    px.setDevicePixelRatio(dpr)
    return px


@lru_cache(maxsize=256)
def _padded(name: str, stroke: str, size: int, dpr: float, pad: int) -> QPixmap:
    """The icon with ``pad`` transparent pixels on both sides (see :func:`icon`)."""
    px = QPixmap(QSize(round((size + 2 * pad) * dpr), round(size * dpr)))
    px.fill(Qt.GlobalColor.transparent)
    px.setDevicePixelRatio(dpr)
    painter = QPainter(px)
    painter.drawPixmap(QPointF(pad, 0), _pixmap(name, stroke, size, dpr))
    painter.end()
    return px


def pixmap(name: str, tone: str = "text2", size: int = 18, pad: int = 0) -> QPixmap:
    from hrflow.i18n import is_rtl

    if is_rtl() and name in MIRRORED:
        name = MIRRORED[name]
    stroke = theme.ink(tone)
    app = QGuiApplication.instance()
    dpr = max(app.devicePixelRatio() if isinstance(app, QGuiApplication) else 1.0, 1.0)
    return _padded(name, stroke, size, dpr, pad) if pad else _pixmap(name, stroke, size, dpr)


def icon(
    name: str, tone: str = "text2", size: int = 18, active_tone: str | None = None, pad: int = 0
) -> QIcon:
    """``pad`` widens the icon with transparent space on both sides: Qt leaves only 4 px between a
    button's icon and its words, which read as one glued word ("⤓Export"). Padding both sides keeps
    the gap right whichever side the icon is on (left, right in Arabic, or after the words)."""
    ic = QIcon(pixmap(name, tone, size, pad))
    if active_tone:
        ic.addPixmap(pixmap(name, active_tone, size, pad), QIcon.Mode.Normal, QIcon.State.On)
    ic.addPixmap(pixmap(name, "disabled_text", size, pad), QIcon.Mode.Disabled)
    return ic


SEVERITY_ICON = {"error": "error", "review": "review", "warning": "warning", "info": "info"}
