"""Real (not off-screen) check of review finding D-03: does the Windows file dialog open over HRFlow?

Windows only, on the primary screen. A small window stands in for HRFlow.
Run 1 opens the native Open dialog, moves it to a far corner (as if Windows remembered a wrong place)
and cancels it. Run 2 opens it with plain Qt, as HRFlow did before the fix, and records where Windows
puts it. Run 3 opens it through ``hrflow.ui.dialogs`` and records where it lands. Each dialog is
cancelled automatically. Prints PASS when run 3 is centred over the window.

Run:  python qa/ux/dialog_placement.py
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QRect, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel  # noqa: E402

from hrflow.ui import dialogs  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)


def rect(h: int) -> QRect:
    r = wintypes.RECT()
    user32.GetWindowRect(wintypes.HWND(h), ctypes.byref(r))
    return QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)


def main() -> int:
    app = QApplication(sys.argv[:1])
    work = app.primaryScreen().availableGeometry()
    win = QLabel("HRFlow placement check")
    win.setWindowTitle("HRFlow dialog placement check")
    win.setGeometry(work.left() + 80, work.top() + 80, 900, 600)
    win.show()
    app.processEvents()
    log: list[tuple[str, QRect | None]] = []

    def capture_and_close(tag: str, move_to: tuple[int, int] | None = None):
        def run() -> None:
            hs = dialogs._dialog_windows()
            if not hs:
                log.append((tag, None))
                return
            h = hs[0]
            if move_to is not None:
                user32.SetWindowPos(
                    wintypes.HWND(h), None, move_to[0], move_to[1], 0, 0, 0x0001 | 0x0004 | 0x0010
                )
                app.processEvents()
            log.append((tag, rect(h)))
            user32.PostMessageW(wintypes.HWND(h), 0x0010, 0, 0)  # WM_CLOSE: Cancel

        return run

    corner = (work.right() - 700, work.bottom() - 500)
    QTimer.singleShot(1500, capture_and_close("run 1, moved to a corner", corner))
    QFileDialog.getOpenFileName(win, "Run 1", "", "Spreadsheets (*.xlsx)")
    QTimer.singleShot(1500, capture_and_close("run 2, plain Qt (before the fix)"))
    QFileDialog.getOpenFileName(win, "Run 2", "", "Spreadsheets (*.xlsx)")
    QTimer.singleShot(1500, capture_and_close("run 3, hrflow.ui.dialogs (after the fix)"))
    dialogs.open_file(win, "Run 3", "", "Spreadsheets (*.xlsx)")

    owner = rect(int(win.winId()))
    print("screen work area:", work.getRect())
    print("HRFlow stand-in window:", owner.getRect(), "centre", owner.center().toTuple())
    for tag, r in log:
        print(f"{tag}: {r.getRect()} centre {r.center().toTuple()}" if r else f"{tag}: no dialog found")
    last = log[-1][1] if log else None
    ok = (
        last is not None
        and abs(last.center().x() - owner.center().x()) <= 2
        and abs(last.center().y() - owner.center().y()) <= 2
    )
    print(
        ("PASS" if ok else "FAIL")
        + "  the dialog opened through hrflow.ui.dialogs is centred over the window"
    )
    win.close()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
