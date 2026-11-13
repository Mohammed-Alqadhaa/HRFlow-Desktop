"""Screenshots of a standalone tool (Payroll Check) from the real application window.

Uses the application's own MainWindow and the synthetic Horizon files, like qa/horizon/gui_campaign.py,
and saves into docs/operations/evidence/ as tool_*.png.

Run:  python qa/ux/gui_tools.py [en|ar] [light]      (HRFLOW_QA_SIZE=1280x720 for a small window)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "qa" / "horizon"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))

import gui_campaign as G  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

THEME = "light" if "light" in sys.argv[2:] else "dark"
SIZE = os.environ.get("HRFLOW_QA_SIZE", "")
EVID = Path(os.environ.get("HRFLOW_QA_EVID") or ROOT / "docs" / "operations" / "evidence")


def shot(w, name: str) -> None:
    G.hide_toasts(w)
    G.settle(40)
    suffix = ("_light" if THEME == "light" else "") + (f"_{SIZE}" if SIZE else "")
    fname = ("arabic_" if G.LANG == "ar" else "") + f"tool_{name}{suffix}.png"
    w.grab().save(str(EVID / fname))
    print("  shot", fname)


def main() -> None:
    _app = QApplication.instance() or QApplication(sys.argv[:1])
    w = G.window(theme=THEME, size=tuple(int(x) for x in SIZE.split("x")) if SIZE else (1500, 920))
    w.navigate("payroll")
    G.settle()
    shot(w, "payroll_empty")
    p = G.load(w, "payroll", "current", G.DATA / "05_payroll_2026-10.xlsx")
    G.settle()
    shot(w, "payroll_file_added")

    def after_run(_w, name: str, **_k) -> str:
        # the campaign's own screenshots are not wanted here; its first one is taken right after the run
        if name == "payroll_discrepancy_findings":
            shot(w, "payroll_result")
        return ""

    G.shot = after_run
    G.wf_payroll(w)
    assert p.result is not None
    w.navigate("home")
    G.settle()
    shot(w, "today_after_a_check")
    w.close()


if __name__ == "__main__":
    main()
