"""File and folder dialogs that open over the HRFlow window (review finding D-03).

The Windows file dialog remembers where it was last shown. On a desk with two screens it therefore
opened on the other screen, out of sight. These helpers keep the familiar Windows dialog and, while it
opens, move it to the centre of the HRFlow window on HRFlow's screen.

The standard ``QFileDialog`` static functions are still what runs (tests replace them as before); the
placement is a small timer that looks for the new dialog window of this process and moves it once.
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from collections.abc import Callable
from typing import Any, TypeVar

from PySide6.QtCore import QDir, QObject, QRect, QTimer
from PySide6.QtWidgets import QFileDialog, QWidget

log = logging.getLogger(__name__)
T = TypeVar("T")

POLL_MS = 25
GIVE_UP_MS = 4000


def centred(dialog: QRect, owner: QRect, work: QRect) -> QRect:
    """``dialog`` moved to the centre of ``owner``, kept inside the screen's work area ``work``."""
    x = owner.center().x() - dialog.width() // 2
    y = owner.center().y() - dialog.height() // 2
    x = max(work.left(), min(x, work.right() - dialog.width() + 1))
    y = max(work.top(), min(y, work.bottom() - dialog.height() + 1))
    return QRect(x, y, dialog.width(), dialog.height())


class _Placer(QObject):
    """Moves the next dialog window of this process over ``owner`` (Windows only)."""

    def __init__(self, owner: QWidget) -> None:
        super().__init__(owner)
        self.owner = owner.window()
        self.moved = False
        self._waited = 0
        self._before = set(_dialog_windows()) if _WIN else set()
        self.timer = QTimer(self)
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self._poll)

    def start(self) -> None:
        if _WIN:
            self.timer.start()

    def stop(self) -> None:
        self.timer.stop()
        self.deleteLater()

    def _poll(self) -> None:
        self._waited += POLL_MS
        if self._waited > GIVE_UP_MS:
            self.timer.stop()
            return
        new = [h for h in _dialog_windows() if h not in self._before]
        if not new:
            return
        try:
            owner_hwnd = int(self.owner.winId())
            _move_over(new[0], owner_hwnd)
            self.moved = True
        except Exception:  # placement is a convenience; the dialog itself must always work
            log.debug("could not move the file dialog", exc_info=True)
        self.timer.stop()


def _placed(parent: QWidget | None, run: Callable[[], T]) -> T:
    placer = _Placer(parent) if parent is not None and _WIN else None
    if placer is not None:
        placer.start()
    try:
        return run()
    finally:
        if placer is not None:
            placer.stop()


_last_folder = ""  # the folder of the last file chosen, for this session only (never saved)


def _start_in(directory: str) -> str:
    return directory or _last_folder


def _remember(path: str) -> None:
    global _last_folder
    if path:
        _last_folder = os.path.dirname(native(path))


def open_file(parent: QWidget | None, title: str, directory: str = "", filters: str = "") -> str:
    # opens where the previous file was chosen: picking the next source file of the same set
    # no longer starts from the program folder each time (hands-on test)
    start = _start_in(directory)
    path, _ = _placed(parent, lambda: QFileDialog.getOpenFileName(parent, title, start, filters))
    _remember(path)
    return native(path)


def open_files(parent: QWidget | None, title: str, directory: str = "", filters: str = "") -> list[str]:
    start = _start_in(directory)
    paths, _ = _placed(parent, lambda: QFileDialog.getOpenFileNames(parent, title, start, filters))
    if paths:
        _remember(paths[0])
    return [native(p) for p in paths]


def save_file(parent: QWidget | None, title: str, suggested: str = "", filters: str = "") -> str:
    path, _ = _placed(parent, lambda: QFileDialog.getSaveFileName(parent, title, suggested, filters))
    return native(path)


def folder(parent: QWidget | None, title: str, directory: str = "") -> str:
    return native(_placed(parent, lambda: QFileDialog.getExistingDirectory(parent, title, directory)))


def native(path: str) -> str:
    """One path style everywhere: Windows back-slashes (review finding UX: mixed path styles)."""
    return QDir.toNativeSeparators(path) if path else path


# ---------------------------------------------------------------------------- Windows specifics
_WIN = sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM", "") not in ("offscreen", "minimal")

if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]


def _dialog_windows() -> list[int]:
    """Visible top-level dialog windows (class #32770) that belong to this process."""
    if sys.platform != "win32":
        return []
    pid = os.getpid()
    found: list[int] = []

    def visit(hwnd: Any, _lparam: Any) -> bool:
        if not _user32.IsWindowVisible(hwnd):
            return True
        owner_pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner_pid))
        if owner_pid.value != pid:
            return True
        buf = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(hwnd, buf, 64)
        if buf.value == "#32770":
            found.append(int(hwnd))
        return True

    _user32.EnumWindows(_EnumProc(visit), 0)
    return found


def _rect(hwnd: int) -> QRect:
    r = wintypes.RECT()
    _user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
    return QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)


def _work_area(hwnd: int) -> QRect:
    mon = _user32.MonitorFromWindow(wintypes.HWND(hwnd), 2)  # MONITOR_DEFAULTTONEAREST
    info = _MONITORINFO()
    info.cbSize = ctypes.sizeof(_MONITORINFO)
    _user32.GetMonitorInfoW(mon, ctypes.byref(info))
    w = info.rcWork
    return QRect(w.left, w.top, w.right - w.left, w.bottom - w.top)


def _move_over(dialog_hwnd: int, owner_hwnd: int) -> QRect:
    """Centre the dialog over the owner window, on the owner's screen. Returns the new rectangle."""
    target = centred(_rect(dialog_hwnd), _rect(owner_hwnd), _work_area(owner_hwnd))
    swp_nosize, swp_nozorder, swp_noactivate = 0x0001, 0x0004, 0x0010
    _user32.SetWindowPos(
        wintypes.HWND(dialog_hwnd),
        None,
        target.x(),
        target.y(),
        0,
        0,
        swp_nosize | swp_nozorder | swp_noactivate,
    )
    return target
