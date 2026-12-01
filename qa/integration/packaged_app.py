"""QA only: start the packaged HRFlow.exe on an isolated workspace, on the QA screen, without taking focus,
and drive it through UI Automation (``uia_plan.ps1``): no mouse, no keyboard, no focus change.

- The process starts minimized and not activated (STARTUPINFO), then its window is restored on the QA
  screen (the second monitor unless ``HRFLOW_QA_SCREEN=primary``) without activation.
- ``HRFLOW_HOME`` points at a scratch folder, so settings, history and the operations store are the test's
  own; the owner's ``%APPDATA%\\HRFlow`` is never read or written.
- The app is closed with WM_CLOSE (its normal close path).
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
user32 = ctypes.WinDLL("user32", use_last_error=True)
SW_SHOWMINNOACTIVE, SW_SHOWNOACTIVATE = 7, 4
WM_CLOSE = 0x0010


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT),
                ("rcNormalPosition", wintypes.RECT)]  # fmt: skip


def monitors() -> list[tuple[int, int, int, int, bool]]:
    """(left, top, right, bottom, primary) of every monitor's work area."""
    out: list[tuple[int, int, int, int, bool]] = []

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]  # fmt: skip

    proc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                              wintypes.LPARAM)  # fmt: skip

    def cb(hmon: Any, _hdc: Any, _rc: Any, _lp: Any) -> int:
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        r = mi.rcWork
        out.append((r.left, r.top, r.right, r.bottom, bool(mi.dwFlags & 1)))
        return 1

    user32.EnumDisplayMonitors(None, None, proc(cb), 0)
    return out


def qa_area() -> tuple[int, int, int, int]:
    mons = monitors()
    want_primary = os.environ.get("HRFLOW_QA_SCREEN") == "primary"
    pick = next((m for m in mons if m[4] == want_primary), mons[0])
    return pick[:4]


def window_of(pid: int, timeout: float = 60) -> int:
    end = time.monotonic() + timeout
    found: list[int] = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd: int, _lp: Any) -> bool:
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            if buf.value.startswith("HRFlow"):
                found.append(hwnd)
        return True

    while time.monotonic() < end:
        found.clear()
        user32.EnumWindows(proc(cb), 0)
        if found:
            return found[0]
        time.sleep(0.25)
    raise TimeoutError("the HRFlow window did not appear")


def place(hwnd: int, size: tuple[int, int] = (1500, 920)) -> None:
    """Restore the window on the QA screen, centred, without activating it."""
    left, top, right, bottom = qa_area()
    w, h = min(size[0], right - left), min(size[1], bottom - top)
    x, y = left + (right - left - w) // 2, top + (bottom - top - h) // 2
    wp = WINDOWPLACEMENT()
    wp.length = ctypes.sizeof(WINDOWPLACEMENT)
    user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
    wp.showCmd = SW_SHOWNOACTIVATE
    wp.rcNormalPosition = wintypes.RECT(x, y, x + w, y + h)
    if not user32.SetWindowPlacement(hwnd, ctypes.byref(wp)):
        raise OSError(ctypes.get_last_error(), "SetWindowPlacement failed")


class App:
    def __init__(self, exe: Path, home: Path, args: list[str] | None = None) -> None:
        self.exe, self.home = exe, home
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = SW_SHOWMINNOACTIVE
        env = {**os.environ, "HRFLOW_HOME": str(home)}
        for k in [k for k in env if k.startswith("QTWEBENGINE") or k.startswith("QT_")]:
            env.pop(k)  # the app as a user starts it: no inherited Qt or Chromium settings
        self.t0 = time.perf_counter()
        self.proc = subprocess.Popen([str(exe), *(args or [])], env=env, startupinfo=si)  # noqa: S603
        self.pid = self.proc.pid
        self.hwnd = window_of(self.pid)
        self.window_s = round(time.perf_counter() - self.t0, 2)
        place(self.hwnd)

    def plan(self, steps: list[dict[str, Any]], log: Path, timeout: float = 900) -> list[dict[str, Any]]:
        plan = log.with_suffix(".plan.json")
        plan.write_text(json.dumps(steps, ensure_ascii=False), encoding="utf-8")
        log.unlink(missing_ok=True)
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",  # noqa: S607
                        str(HERE / "uia_plan.ps1"), "-ProcessId", str(self.pid), "-Plan", str(plan), "-Log", str(log)],
                       timeout=timeout, capture_output=True)  # fmt: skip
        if not log.exists():
            return [{"ok": False, "error": "no log"}]
        return [json.loads(x) for x in log.read_text(encoding="utf-8-sig").splitlines() if x.strip()]

    def close(self, timeout: float = 30) -> int:
        user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        try:
            return self.proc.wait(timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            return -1
