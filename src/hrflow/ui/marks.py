"""Selvedge marks: the HRFlow monogram, the navigation glyphs, the woven navigation thread and the
twelve tool emblems, drawn from the prototype's own path data.

Each tool emblem is a hand-drawn 32-unit mark in two parts: a fixed warp (text colour) and a weft in
the tool family's colour that seats itself when the tool is opened or hovered.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

from hrflow.ui import theme

# shell(): 'Dashboard', 'Inbox', 'Compare files', 'Employee review', 'Monthly closing', 'Tools', 'Settings'
NAV_GLYPHS = {
    "home": "M3 5h18M3 10h18M3 15h10m3-2 4 2-4 2M3 20h9",
    "inbox": "M3 14 6 5h12l3 9v5H3zM3 14h5l2 2h4l2-2h5",
    "reconcile": "M3 5h8v13H3zM14 7h7v13h-7M6 9h2m-2 3h2m8 0h3m-3 3h3",
    "review": "M14 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M3 20v-2a7 7 0 0 1 11-5m1 4 2 2 5-6",
    "operations": "M4 6h16v15H4zM7 3v5m10-5v5M4 11h16m-12 5 2 2 5-5",
    "tools": "M3 6h18M3 12h18M3 18h18M7 4v4m10 2v4m-7 2v4",
    "settings": (
        "M12 3l2 2 3-.2 1.1 2.8 2.4 1.7-.8 2.7.8 2.8-2.4 1.7-1.1 2.8-3-.2-2 2-2-2-3 .2-1.1-2.8-2.4-1.7"
        ".8-2.8-.8-2.7 2.4-1.7L7 4.8l3 .2zM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0"
    ),
    "collapse": "M3 4h18v16H3zM9 4v16m7-11-3 3 3 3",
}

# instrumentMarks: [warp, weft]
EMBLEMS = {
    "inspect": ("M5 6H20M5 12H15M5 18H12M5 24H14", "M23 12a6 6 0 1 0 .01 0M24 23l5 5"),
    "validate": ("M4 7h20M4 15h12M4 23h12", "M17 18l4 4 8-11"),
    "clean": ("M3 6q5 7 12 2M3 14q6 7 12 2M3 22q6 7 12 2", "M19 4l-4 24M21 8h8M20 16h9M18 24h11"),
    "compare": ("M3 8h7l6 7h13M3 24h7l6-7h13", "M19 5h10M19 27h10"),
    "monthly": ("M3 8v16h10M19 8v16h10M3 11h9M19 11h10", "M7 18h7l5-4h7"),
    "merge": ("M2 5h5c7 0 6 11 15 11h8M2 27h5c7 0 6-11 15-11", "M2 16h11M22 12h8M22 20h8"),
    "attendance": ("M3 22h26M6 19v7M26 19v7", "M5 15h4l3-9 4 16 3-10h7"),
    "leave": ("M3 8h17v7H3zM12 18h17v7H12z", "M13 10l4 3M14 20l4 3M15 15v3"),
    "payroll": ("M3 7h24M3 15h14M3 23h14", "M18 15l5-5h6M18 23l5 4h6"),
    "contracts": ("M7 4h16l3 3v20H7zM11 10h10M11 14h7", "M10 22l4-4 2 3 5-3"),
    "documents": ("M4 7l18-3 3 4M8 10h20v17H8z", "M12 15h5v6h-5zM20 15h5M20 19h5"),
    "department": ("M4 6h7v20H4M11 10h5M11 22h5", "M17 7h12v6H17zM17 19h8v6h-8z"),
}

# the four tool families of the directory, with the thread colour each one wears
FAMILIES = (
    ("tools.family.prepare", "sec", ("inspect", "validate", "clean")),
    ("tools.family.connect", "iris", ("compare", "monthly", "merge")),
    ("tools.family.time", "gold", ("attendance", "leave", "contracts", "documents")),
    ("tools.family.pay", "key", ("payroll", "department")),
)


def family_of(task_id: str) -> tuple[str, str]:
    """(family title key, colour token) of a tool."""
    for title, tone, keys in FAMILIES:
        if task_id in keys:
            return title, tone
    return FAMILIES[0][0], FAMILIES[0][1]


def _svg(view: int, parts: list[tuple[str, str, float]], cap: str = "round") -> bytes:
    body = "".join(
        f'<path d="{d}" stroke="{c}" stroke-width="{w}" fill="none" stroke-linecap="{cap}" stroke-linejoin="round"/>'
        for d, c, w in parts
    )
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {view} {view}">{body}</svg>'.encode()


@lru_cache(maxsize=256)
def _render(svg: bytes, size: int, dpr: float, view: int) -> QPixmap:
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    r = QSvgRenderer(QByteArray(svg))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p, QRectF(0, 0, size, size))
    p.end()
    return pm


def _dpr() -> float:
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance()
    return app.devicePixelRatio() if isinstance(app, QGuiApplication) else 1.0


def nav_glyph(name: str, tone: str, size: int = 20) -> QPixmap:
    d = NAV_GLYPHS.get(name, NAV_GLYPHS["tools"])
    return _render(_svg(24, [(d, theme.ink(tone), 1.65)]), size, _dpr(), 24)


def emblem(task_id: str, size: int = 32, accent: str | None = None, warp_tone: str = "text") -> QPixmap:
    warp, weft = EMBLEMS.get(task_id, EMBLEMS["inspect"])
    tone = accent or family_of(task_id)[1]
    return _render(
        _svg(32, [(warp, theme.ink(warp_tone), 1.65), (weft, theme.ink(tone), 1.65)]), size, _dpr(), 32
    )


def emblem_parts(task_id: str, size: int, accent: str | None = None) -> tuple[QPixmap, QPixmap]:
    """Warp and weft apart, so the weft can be animated into its seat."""
    warp, weft = EMBLEMS.get(task_id, EMBLEMS["inspect"])
    tone = accent or family_of(task_id)[1]
    a = _render(_svg(32, [(warp, theme.ink("text"), 1.65)]), size, _dpr(), 32)
    b = _render(_svg(32, [(weft, theme.ink(tone), 1.65)]), size, _dpr(), 32)
    return a, b


def paint_monogram(p: QPainter, rect: QRectF) -> None:
    """The HRFlow monogram: two woven chevrons, employees (sec) over exceptions (key)."""
    s = rect.width() / 40.0
    p.save()
    p.translate(rect.topLeft())
    p.scale(s, rect.height() / 40.0)
    for tone, d in (
        ("sec", ((4, 24), (19, 9), (34, 24), None, (4, 30), (19, 15), (34, 30))),
        ("key", ((6, 12), (21, 27), (35, 13), None, (6, 18), (21, 33), (35, 19))),
    ):
        pen = QPen(theme.qcolor(tone), 3.3)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        p.setPen(pen)
        pts: list[QPointF] = []
        for pt in (*d, None):
            if pt is None:
                if len(pts) > 1:
                    p.drawPolyline(pts)
                pts = []
            else:
                pts.append(QPointF(*pt))
    p.restore()


def paint_nav_thread(p: QPainter, rect: QRectF) -> None:
    """The selected item's woven thread (navThread: two strands crossing, sec and key)."""
    sx, sy = rect.width() / 12.0, rect.height() / 30.0
    p.save()
    p.translate(rect.topLeft())
    p.scale(sx, sy)
    from hrflow.ui import svgpath

    for tone, d in (("sec", "M2 1v7c0 6 7 7 7 13v8"), ("key", "M9 1v7c0 6-7 7-7 13v8")):
        pen = QPen(theme.qcolor(tone), 1.7)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(svgpath.to_qpath(svgpath.parse(d)))
    p.restore()
