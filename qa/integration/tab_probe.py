"""QA only: the keyboard Tab order of Astra's screens in the real host, read from the page itself.

    python qa/integration/tab_probe.py FRONTEND_DIR OUT_DIR [--states review,closing] [--presses 40]

Builds the synthetic workspace, opens each screen through Astra's own buttons, then posts Tab key presses to
the host window (WM_KEYDOWN/WM_KEYUP to that window only) and records ``document.activeElement`` after each:
its tag, role, accessible name and whether it moved. A focus that does not move for several presses is
reported as a possible trap. Writes OUT_DIR/tab_order.json.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reference_harness as H  # noqa: E402
from webengine_check import STATES, Page, pump  # noqa: E402

DESCRIBE = (
    "(()=>{const e=document.activeElement;if(!e)return 'none';"
    "const n=(e.getAttribute('aria-label')||e.textContent||e.getAttribute('title')||'').trim().slice(0,50);"
    "return [e.tagName.toLowerCase(),e.getAttribute('role')||'',e.className&&e.className.baseVal!==undefined?"
    "e.className.baseVal:(e.className||''),n].join(' | ')})()"
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("frontend", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--states", default="dashboard,inbox,review,compare,closing,tools/payroll,settings")
    ap.add_argument("--presses", type=int, default=40)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from hrflow.webhost.host import build_window, configure_engine

    configure_engine()
    app = QApplication([sys.argv[0]])
    api, native = H.prepare("en", motion="off", stars="static")
    native.close()
    site = args.out / "frontend"
    H.copy_frontend(args.frontend, site, manifest=True)
    win = build_window(site, api, manifest_required=True)
    win.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    win.resize(1500, 920)
    H.place(win, app)
    win.show()
    pg = Page(win.centralWidget())
    pg.wait_ready()
    user32 = ctypes.WinDLL("user32")
    hwnd = int(win.winId())
    scan = user32.MapVirtualKeyW(9, 0)
    down = 1 | (scan << 16)
    report: dict[str, object] = {}
    for state in [s for s in args.states.split(",") if s]:
        pg.go(state, api)
        pg.js("document.activeElement&&document.activeElement.blur&&document.activeElement.blur()")
        win.centralWidget().setFocus()
        pump(0.3)
        stops, stuck, last, run = [], 0, None, 0
        for _ in range(args.presses):
            user32.PostMessageW(hwnd, 0x0100, 9, down)
            user32.PostMessageW(hwnd, 0x0101, 9, down | (1 << 30) | (1 << 31))
            pump(0.15)
            d = pg.js(DESCRIBE)
            stops.append(d)
            run = run + 1 if d == last else 0
            stuck = max(stuck, run)
            last = d
        report[state] = {"distinct_stops": len(set(stops)), "longest_unmoved_run": stuck,
                         "possible_trap": stuck >= 5, "stops": stops}  # fmt: skip
        print(state, json.dumps({k: v for k, v in report[state].items() if k != "stops"}), flush=True)
        time.sleep(0.2)
    (args.out / "tab_order.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    win.close()
    api.shutdown()


if __name__ == "__main__":
    main()
