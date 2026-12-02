"""QA only: the installed HRFlow.exe itself on a copy of a synthetic workspace, its dashboard for one job
captured from the window (PrintWindow, page area 1500 x 920) and compared with the capture made of the same
state by production_capture.py — showing that the evidence is what the installed app displays.

    python qa/integration/installed_equivalence.py HOME_DIR PROD_PNG OUT_DIR --operation-name NAME [--lang ar]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import packaged_app as P  # noqa: E402
from packaged_fidelity import capture, set_client  # noqa: E402

INSTALLED = Path.home() / "AppData" / "Local" / "Programs" / "HRFlow Desktop" / "HRFlow.exe"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("home", type=Path)
    ap.add_argument("prod_png", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--operation-name", required=True)
    ap.add_argument("--lang", default="ar")
    ap.add_argument("--dashboard-label", default="")
    args = ap.parse_args()
    out: Path = args.out
    shutil.rmtree(out, ignore_errors=True)
    home = out / "home"
    shutil.copytree(args.home, home, ignore=shutil.ignore_patterns("frontend_copy", "logs"))
    settings = json.loads((home / "settings.json").read_text(encoding="utf-8"))
    settings.update({"language": args.lang, "motion": "off", "stars": "static"})
    (home / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    app = P.App(INSTALLED, home)
    try:
        set_client(app.hwnd, 1500, 920)
        dash = args.dashboard_label or ("لوحة المتابعة" if args.lang == "ar" else "Dashboard")
        log = app.plan([{"do": "wait", "name": dash, "timeout": 90}, {"do": "invoke", "name": dash},
                        {"do": "sleep", "ms": 1200},
                        {"do": "select", "type": "Menu", "name": "العملية" if args.lang == "ar" else "Operation",
                         "option": args.operation_name},
                        {"do": "sleep", "ms": 2500}], out / "steps.log")  # fmt: skip
        png = out / "installed_dashboard.png"
        capture(app.hwnd, png)
    finally:
        code = app.close()
    from webengine_check import compare

    result = {"steps": log, "exit": code, "vs_production_capture": compare(png, args.prod_png, out / "pair.png")}
    (out / "equivalence.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in result["vs_production_capture"].items() if "pct" in k}),
          [s.get("ok") for s in log])  # fmt: skip


if __name__ == "__main__":
    main()
