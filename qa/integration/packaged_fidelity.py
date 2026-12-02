"""QA only: the packaged HRFlow.exe against the reference browser (Edge) on the same data, viewport, scale,
language, finish and still presentation.

    python qa/integration/packaged_fidelity.py FRONTEND_DIR OUT_DIR [--lang en|ar] [--finish F] [--appearance A]

1. ``webengine_check.py`` builds the synthetic workspace in OUT_DIR/home, records the answers its host
   received and renders them in headless Edge (OUT_DIR/host/edge_*.png).
2. The packaged app opens that same workspace (its own settings: motion off, still stars), its window's page
   area set to the same 1500 x 920, on the QA screen without focus; each screen is opened through UI
   Automation and captured with PrintWindow (OUT_DIR/packaged_*.png).
3. Each capture is compared with the Edge image (pixels over the threshold, after blur) and with the source
   host's own capture. Screens whose content is kept only in a process's memory (tool desk results) are not
   comparable across processes and are left out.
Needs the WebEngine test interpreter (numpy, PIL) for step 1 and this script.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import packaged_app as P  # noqa: E402

STATES = {"dashboard": "Dashboard", "inbox": "Inbox", "review": "Employee review", "compare": "Compare files",
          "closing": "Monthly closing", "settings": "Settings"}  # fmt: skip
user32 = ctypes.WinDLL("user32", use_last_error=True)


def set_client(hwnd: int, w: int, h: int) -> tuple[int, int]:
    """Size the window so that its page area (the client area) is exactly w x h."""
    for _ in range(4):
        rc, wr = wintypes.RECT(), wintypes.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(rc))
        user32.GetWindowRect(hwnd, ctypes.byref(wr))
        dw, dh = w - rc.right, h - rc.bottom
        if dw == 0 and dh == 0:
            break
        user32.SetWindowPos(hwnd, None, wr.left, wr.top, wr.right - wr.left + dw, wr.bottom - wr.top + dh,
                            0x0010 | 0x0004)  # SWP_NOACTIVATE | SWP_NOZORDER  # fmt: skip
        time.sleep(0.4)
    rc = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rc))
    return rc.right, rc.bottom


def capture(hwnd: int, path: Path) -> tuple[int, int]:
    """The client area through PrintWindow (PW_CLIENTONLY | PW_RENDERFULLCONTENT): nothing is focused."""
    from PIL import Image

    gdi32 = ctypes.WinDLL("gdi32")
    rc = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rc))
    w, h = rc.right, rc.bottom
    hdc = user32.GetDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mem, bmp)
    user32.PrintWindow(hwnd, mem, 3)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]  # fmt: skip

    bi = BITMAPINFOHEADER()
    bi.biSize, bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = ctypes.sizeof(bi), w, -h, 1, 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0)
    Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB").save(path)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)
    return w, h


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("frontend", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--finish", default="selvedge")
    ap.add_argument("--appearance", default="dark")
    ap.add_argument("--exe", type=Path, default=ROOT / "dist" / "HRFlow" / "HRFlow.exe")
    ap.add_argument("--reuse", action="store_true", help="keep the host run and Edge images already in OUT_DIR/host")
    args = ap.parse_args()
    out: Path = args.out
    home = out / "home"
    home.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "HRFLOW_QA_HOME": str(home)}
    states = ",".join(STATES)
    if not (args.reuse and (out / "host" / "report.json").exists()):
        r = subprocess.run([sys.executable, str(HERE / "webengine_check.py"), str(args.frontend), str(out / "host"),  # noqa: S603
                            "--lang", args.lang, "--states", states, "--finish", args.finish,
                            "--appearance", args.appearance], env=env, capture_output=True, text=True, timeout=1800)  # fmt: skip
        if r.returncode != 0:
            raise SystemExit("webengine_check failed:\n" + r.stderr[-3000:])
    # the harness keeps its synthetic store in state/ops.db; the app reads operations/hrflow_operations.db
    import shutil

    store = home / "operations" / "hrflow_operations.db"
    store.parent.mkdir(exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        src = home / "state" / f"ops.db{suffix}"
        if src.exists():
            shutil.copyfile(src, store.with_name(store.name + suffix))
    sys.path.insert(0, str(HERE))
    from webengine_check import compare

    report: dict[str, Any] = {"lang": args.lang, "finish": args.finish, "appearance": args.appearance, "states": {}}
    app = P.App(args.exe, home)
    try:
        report["client"] = set_client(app.hwnd, 1500, 920)
        app.plan([{"do": "wait", "name": "Dashboard", "timeout": 90}], out / "start.log")
        for state, button in STATES.items():
            steps: list[dict[str, Any]] = [{"do": "invoke", "name": button}, {"do": "sleep", "ms": 1200}]
            if state == "compare":  # opening a comparison loads its files: show it loaded, as the host check does
                steps += [{"do": "wait", "name": "Cancel", "gone": True, "timeout": 120}, {"do": "invoke", "name": button},
                          {"do": "sleep", "ms": 1200}]  # fmt: skip
            if state == "closing":  # its files load on opening; invoking a lower button would scroll the page
                steps += [{"do": "wait", "name": "Cancel", "gone": True, "timeout": 120}, {"do": "sleep", "ms": 1000}]
            log = app.plan(steps, out / f"{state}.log")
            png = out / f"packaged_{state}.png"
            size = capture(app.hwnd, png)
            entry: dict[str, Any] = {"steps_ok": all(x.get("ok") for x in log), "size": size}
            edge = out / "host" / f"edge_{state}.png"
            if edge.exists():
                entry["vs_edge"] = compare(png, edge, out / f"pair_packaged_edge_{state}.png")
            host = out / "host" / f"host_{state}.png"
            if host.exists():
                entry["vs_source_host"] = compare(png, host, out / f"pair_packaged_host_{state}.png")
            report["states"][state] = entry
            print(state, json.dumps({k: (v if not isinstance(v, dict) else {x: v[x] for x in v if "pct" in x})
                                     for k, v in entry.items()}), flush=True)  # fmt: skip
    finally:
        report["exit_code"] = app.close()
    (out / "packaged_fidelity.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
