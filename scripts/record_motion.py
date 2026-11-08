"""Record short GIFs of the real application's animations and measure event-loop smoothness.

Usage: python scripts/record_motion.py [output_dir] [--no-gif]

Frames are grabbed from the live window (real Windows platform, synthetic example data).
Timing is measured in a separate pass without frame grabbing: the longest gap between two
event-loop iterations while each animation runs (a proxy for stutter and input latency).
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ["HRFLOW_HOME"] = tempfile.mkdtemp(prefix="hrflow-motion-")

import make_screenshots as ms  # noqa: E402
from PIL import Image  # noqa: E402
from PySide6.QtCore import QCoreApplication, QElapsedTimer  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hrflow.ui import motion  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
OUT = Path(args[0]) if args else ROOT / "docs" / "motion"
GIF = "--no-gif" not in sys.argv
SCALE = 0.5


def to_pil(img: QImage) -> Image.Image:
    img = img.convertToFormat(QImage.Format.Format_RGB888)
    w, h = img.width(), img.height()
    data = bytes(img.constBits())[: img.bytesPerLine() * h]
    return Image.frombuffer("RGB", (w, h), data, "raw", "RGB", img.bytesPerLine(), 1).copy()


def capture(w, action: Callable[[], None], ms_total: int, every: int = 33) -> list[Image.Image]:
    frames: list[Image.Image] = []
    t = QElapsedTimer()
    action()
    t.start()
    last = -every
    while t.elapsed() < ms_total:
        QCoreApplication.processEvents()
        if t.elapsed() - last >= every:
            last = t.elapsed()
            img = w.grab().toImage().scaled(int(w.width() * SCALE), int(w.height() * SCALE))
            frames.append(to_pil(img))
    return frames


def measure(action: Callable[[], None], ms_total: int) -> dict[str, float]:
    t = QElapsedTimer()
    action()
    t.start()
    prev = 0
    gaps: list[int] = []
    while t.elapsed() < ms_total:
        QCoreApplication.processEvents()
        now = t.elapsed()
        gaps.append(now - prev)
        prev = now
    gaps.sort()
    return {
        "max_gap_ms": float(gaps[-1]) if gaps else 0.0,
        "p95_gap_ms": float(gaps[int(len(gaps) * 0.95)]) if gaps else 0.0,
    }


def save_gif(frames: list[Image.Image], name: str, hold_last: int = 900) -> None:
    if not frames:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    pal = [f.convert("P", palette=Image.Palette.ADAPTIVE, colors=192) for f in frames]
    durations = [33] * (len(pal) - 1) + [hold_last]
    pal[0].save(OUT / name, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)
    print("saved", name, len(frames), "frames")


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    motion.set_reduce_motion(True)
    ms.populate(app)  # real recent work from the synthetic examples
    w = ms.window(app, "en", "dark", (1440, 900))
    motion.set_reduce_motion(False)
    ms.wait()

    def dashboard() -> None:
        w.navigate("home")
        w.dashboard.refresh()

    def to_task() -> None:
        w.navigate("employees")

    clean = w.open_task("clean")
    clean.slots["data"].add_files([str(ms.EX / "employees_master.xlsx")])
    ms.wait(lambda: bool(clean.datasets("data")) and not clean.slots["data"].busy())
    w.navigate("home")
    ms.wait()

    def run_task() -> None:
        w.navigate("employees")
        clean.run()

    def filter_errors() -> None:
        clean.views.set_current("issues", emit=True)
        clean.chips.select("sev:error")

    def open_details() -> None:
        clean.issues_view.selectRow(0)
        clean.set_inspector(True)

    def sidebar() -> None:
        w.sidebar.toggle_collapsed()

    scenes: list[tuple[str, Callable[[], None], int]] = [
        ("01_dashboard_entrance.gif", dashboard, 1100),
        ("02_page_switch.gif", to_task, 500),
        ("03_run_and_complete.gif", run_task, 1400),
        ("04_filter_issues.gif", filter_errors, 500),
        ("05_details_panel.gif", open_details, 500),
        ("06_sidebar_collapse.gif", sidebar, 450),
        ("07_sidebar_expand.gif", sidebar, 450),
    ]
    timings: dict[str, dict[str, float]] = {}
    for name, action, dur in scenes:
        if GIF:
            save_gif(capture(w, action, dur), name)
        else:
            timings[name] = measure(action, dur)
        ms.wait()
        if name == "05_details_panel.gif":
            clean.set_inspector(False)
            ms.wait()
    if not GIF:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "motion_timing.json").write_text(json.dumps(timings, indent=1), encoding="utf-8")
        print(json.dumps(timings, indent=1))
    w.close()


if __name__ == "__main__":
    main()
