"""Layout audit of a live HRFlow window (off-screen): what a person would see as cut off or cramped.

Used by ``calm_ledger_gallery.py`` on every screen it captures, at every size and language:

- a page that scrolls sideways (a scroll area that is not a table, wider than its window);
- a button, field or list cut off at the side by what holds it;
- a button or list too narrow for its own text (the text is clipped, not elided).

Tables may scroll sideways; text may wrap. Nothing here changes the window.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractScrollArea,
    QComboBox,
    QLineEdit,
    QWidget,
)


def _name(w: QWidget) -> str:
    text = ""
    if isinstance(w, QAbstractButton):
        text = w.text()
    elif isinstance(w, QComboBox):
        text = w.currentText()
    elif isinstance(w, QLineEdit):
        text = w.placeholderText() or w.text()
    props = ",".join(
        f"{k}" for k in (bytes(p).decode() for p in w.dynamicPropertyNames()) if not k.startswith("_q")
    )
    name = f" #{w.objectName()}" if w.objectName() else ""
    return f"{type(w).__name__}{name}({text[:40]!r}{', ' + props if props else ''})"


def _shown(w: QWidget, root: QWidget) -> bool:
    return w.isVisibleTo(root) and w.width() > 0 and w.height() > 0


def audit(root: QWidget) -> list[str]:
    """Problems on the screen as it is now (empty when the layout is sound)."""
    problems: list[str] = []
    for area in root.findChildren(QAbstractScrollArea):
        if isinstance(area, QAbstractItemView) or not _shown(area, root):
            continue
        bar = area.horizontalScrollBar()
        if bar.maximum() > 0:
            problems.append(f"scrolls sideways by {bar.maximum()} px: {_name(area)}")
    for w in root.findChildren(QWidget):
        if not isinstance(w, QAbstractButton | QComboBox | QLineEdit) or not _shown(w, root):
            continue
        if w.window() is not root:
            continue
        seen = w.visibleRegion().boundingRect()
        if not seen.isEmpty() and seen.height() >= w.height() - 1 and seen.width() < w.width() - 2:
            problems.append(f"cut off at the side ({seen.width()} of {w.width()} px): {_name(w)}")
        need = 0
        if isinstance(w, QAbstractButton) and w.text():
            need = w.sizeHint().width()
        elif isinstance(w, QComboBox) and w.currentText():
            need = w.fontMetrics().horizontalAdvance(w.currentText()) + 48  # text, padding and the arrow
        if need > w.width() + 4:
            problems.append(f"too narrow for its text ({w.width()} of {need} px): {_name(w)}")
    return sorted(set(problems))
