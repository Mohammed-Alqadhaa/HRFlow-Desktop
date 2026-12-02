"""Real Windows GUI check of the Selvedge build (not off-screen): timing, CPU, memory, interaction, themes.

Run:  python qa/ux/selvedge_desktop_check.py en|ar OUT_DIR
Uses the Windows platform plugin, native fonts and the system's display scaling, an isolated HRFLOW_HOME
and synthetic files only. The window opens without taking the keyboard focus; nothing is clicked on the
desktop: hover, click and keys are sent to HRFlow's own widgets. Results -> OUT_DIR/desktop_<lang>.json
plus screenshots of every finish (dark and light) and of each check.
"""

from __future__ import annotations

import ctypes
import json
import os
import statistics
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
LANG = (sys.argv[1] if len(sys.argv) > 1 else "en").lower()
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="hrflow-desktop-check-"))
OUT.mkdir(parents=True, exist_ok=True)
os.environ.pop("QT_QPA_PLATFORM", None)  # the real Windows platform plugin
HOME = Path(os.environ.get("HRFLOW_QA_HOME") or tempfile.mkdtemp(prefix="hrflow-desktop-home-"))  # named or fresh
os.environ["HRFLOW_HOME"] = str(HOME)

from PySide6.QtCore import QCoreApplication, QDate, QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402
from qa.ux.layout_audit import audit  # noqa: E402
from tests.conftest import EXAMPLES  # noqa: E402
from tests.operations.helpers import write_files as write_ops_files  # noqa: E402
from tests.reconcile.helpers import AS_OF, NAME, SYSTEM, write_files  # noqa: E402
from tests.ui.desk_plan import feed  # noqa: E402

REPORT: dict = {"lang": LANG, "checks": {}}


class _PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [(n, ctypes.c_size_t) for n in (
        "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
        "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]  # fmt: skip


def rss_mb() -> float:
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PMC), wintypes.DWORD]
    psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    return round(pmc.WorkingSetSize / 2**20, 1)


def pump(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.002)


def wait(pred, limit: float = 120.0) -> None:
    end = time.monotonic() + limit
    while time.monotonic() < end:
        pump(0.01)
        if pred():
            return
    raise TimeoutError("timed out")


class LoopProbe:
    """Event-loop gaps (a 5 ms timer) and paints of one widget, over a window of time."""

    def __init__(self, widget=None) -> None:
        from PySide6.QtCore import QEvent, QObject

        self.gaps: list[float] = []
        self.paints: list[float] = []
        self._last = time.perf_counter()
        self.timer = QTimer()
        self.timer.setInterval(5)
        self.timer.timeout.connect(self._tick)
        probe = self

        class _F(QObject):
            def eventFilter(self, _o, e) -> bool:
                if e.type() == QEvent.Type.Paint:
                    probe.paints.append(time.perf_counter())
                return False

        self.filter = _F()
        if widget is not None:
            widget.installEventFilter(self.filter)

    def _tick(self) -> None:
        now = time.perf_counter()
        self.gaps.append((now - self._last) * 1000)
        self._last = now

    def measure(self, seconds: float) -> dict:
        self.gaps.clear()
        self.paints.clear()
        self._last = time.perf_counter()
        cpu0, t0 = time.process_time(), time.perf_counter()
        self.timer.start()
        pump(seconds)
        self.timer.stop()
        cpu = (time.process_time() - cpu0) / (time.perf_counter() - t0) * 100
        frames = [(b - a) * 1000 for a, b in zip(self.paints, self.paints[1:], strict=False)]
        out = {
            "cpu_percent_of_one_core": round(cpu, 1),
            "rss_mb": rss_mb(),
            "loop_max_gap_ms": round(max(self.gaps), 1) if self.gaps else None,
            "loop_p99_gap_ms": round(sorted(self.gaps)[int(len(self.gaps) * 0.99) - 1], 1) if self.gaps else None,
            "paints": len(self.paints),
            "fps": round(len(self.paints) / seconds, 1),
        }
        if len(frames) > 5:
            out["frame_median_ms"] = round(statistics.median(frames), 1)
            out["frame_p95_ms"] = round(sorted(frames)[int(len(frames) * 0.95) - 1], 1)
        return out


def shot(w, name: str) -> None:
    w.grab().save(str(OUT / f"desktop_{LANG}_{name}.png"))


def make_window(settings):
    from hrflow.app.history import History
    from hrflow.operations.store import OperationStore
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.main_window import MainWindow

    w = MainWindow(settings, ProfileStore(HOME / "profiles"), History(HOME / "h.json"))
    w.operations._store = OperationStore(HOME / "state" / "ops.db")
    w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)  # never takes the keyboard focus
    w.resize(1500, 920)
    screen = QApplication.primaryScreen().availableGeometry()
    w.move(screen.x() + 40, screen.y() + 40)
    w.show()
    pump(0.4)
    return w


def build_jobs(w) -> None:
    """A reconciliation and a payroll closing from synthetic files, through the pages' own controls."""
    files = write_files(HOME / "inputs")
    w.navigate("reconcile")
    page = w.reconcile
    page.show_create()
    form = page.create_host.itemAt(0).widget()
    form.period.setDate(QDate(2026, 10, 1))
    form.folder.setText(str(HOME / "workspace"))
    form.create_btn.click()
    wait(lambda: page.ctl is not None and page.ctl.op is not None and not page.busy())
    for role in ("s1", "s2", "s3"):
        wait(lambda: not page.busy())
        if role == "s3":
            page.sources.add_btn.click()
        card = page.sources.cards[role]
        card.name.setText(NAME[role] if LANG == "en" else "")
        card.name.editingFinished.emit()
        card.system.setCurrentIndex(card.system.findData(SYSTEM[role]))
        QFileDialog.getOpenFileName = staticmethod(lambda *a, r=role, **k: (str(files[r]), ""))  # type: ignore[method-assign]
        page.sources.choose(role)
        wait(lambda: not page.busy())
        card.as_of.set_value(AS_OF[role])
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.run_btn.click()
    wait(lambda: not page.busy())
    ofiles = write_ops_files(HOME / "ops_inputs")
    w.navigate("operations")
    op = w.operations
    op.show_create()
    oform = op.create_host.itemAt(0).widget()
    oform.period.setDate(QDate(2026, 10, 1))
    oform.folder.setText(str(HOME / "ops_ws"))
    oform.create_btn.click()
    for role in ("current", "previous", "master"):
        QFileDialog.getOpenFileName = staticmethod(lambda *a, r=role, **k: (str(ofiles[r]), ""))  # type: ignore[method-assign]
        op.files.choose(role)
        wait(lambda: not op.busy())
    card = op.files.cards["current"]
    rv = getattr(card.review_card, "review", None)
    if card.review_card is not None and rv is not None and rv.needs_confirmation:
        card.review_card.confirm.setChecked(True)
    op.show_stage("checks")
    op.checks.run()
    wait(lambda: not op.busy())


def main() -> None:
    os.environ["QT_QPA_PLATFORM"] = "windows"  # the test helpers default to off-screen: not here
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    # a foreground app runs on the performance cores; a console-launched, never-activated one may land on
    # the efficiency cores (about 3x slower here): pin to P-cores, and measure the E-cores separately below
    P_CORES, E_CORES = 0x0FFF, 0xF000
    k32.SetProcessAffinityMask(k32.GetCurrentProcess(), P_CORES)
    REPORT["affinity"] = "performance cores (0-11)"
    app = QApplication.instance() or QApplication(sys.argv[:1])
    REPORT["platform"] = QApplication.platformName()
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)  # type: ignore[method-assign]
    from hrflow.i18n import set_language
    from hrflow.ui import motion
    from hrflow.ui.theme import apply_theme
    from hrflow.utils.settings import FINISH_NAMES, Settings

    set_language(LANG)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if LANG == "ar" else Qt.LayoutDirection.LeftToRight)
    scr = QApplication.primaryScreen()
    REPORT["screen"] = {
        "name": scr.name(), "size": [scr.size().width(), scr.size().height()],
        "device_pixel_ratio": scr.devicePixelRatio(), "logical_dpi": scr.logicalDotsPerInch(),
        "qt_scale_factor": os.environ.get("QT_SCALE_FACTOR", ""),
    }  # fmt: skip
    base = Settings(language=LANG, theme="dark", motion="full", stars="soft", reviewer_label="QA").validate()
    apply_theme(app, "dark", LANG, base.finish)
    motion.set_mode("full")
    w = make_window(base)
    REPORT["checks"]["rss_after_start_mb"] = rss_mb()
    build_jobs(w)

    # 1. the living weave on the dashboard: frame pacing, loop gaps, CPU, per motion preference
    w.navigate("home")
    w.dashboard.refresh()
    pump(1.6)  # the loom arrives (1.45 s)
    loom = w.dashboard.loom
    probe = LoopProbe(loom)
    for mode in ("full", "reduced", "off"):
        motion.set_mode(mode)
        pump(0.5)
        REPORT["checks"][f"dashboard_motion_{mode}"] = probe.measure(5.0)
    motion.set_mode("full")
    k32.SetProcessAffinityMask(k32.GetCurrentProcess(), E_CORES)  # low-end proxy (N100-class cores)
    pump(1.0)
    REPORT["checks"]["dashboard_motion_full_e_cores"] = probe.measure(5.0)
    k32.SetProcessAffinityMask(k32.GetCurrentProcess(), P_CORES)
    pump(1.0)
    REPORT["checks"]["loom_threads"] = len(loom.fibers)
    shot(w, "dashboard")

    # 2. Employee review: the decision preview glides and settles; the seal only after saving
    w.navigate("review")
    pump(0.6)
    ctl = w.reconcile.ctl
    w.reconcile.show_stage("review")
    pump(0.4)
    focus = w.reconcile.review.focus
    for case in ctl.recon.cases_for(ctl.op):  # the first case whose decision is a choice of value
        w.reconcile.review.show_only([case.id])
        pump(0.3)
        if focus.details.preview is not None:
            break
    d = focus.details
    res: dict = {"preview": d.preview is not None}
    if d.preview is not None:
        first = next((k for k in d.cards if k.startswith("right:")), None)
        if first:
            pp = LoopProbe(d.preview.weave)
            d.cards[first].radio.setChecked(True)
            res["glide"] = pp.measure(1.2)
            res["chosen"] = sorted(d.preview.chosen)
            res["value_shown"] = d.preview.value.text()
    REPORT["checks"]["review_preview"] = res
    shot(w, "review_preview")

    # 3. a tool desk: hover, pin, Escape on the plate; background run stability; the export dialog
    p = w.open_task("payroll")
    feed(p, EXAMPLES, lambda pred: wait(pred))
    bg = LoopProbe()
    bg.timer.start()
    t0 = time.perf_counter()
    p.run()
    wait(lambda: p.result is not None and p._worker is None)
    bg.timer.stop()
    REPORT["checks"]["payroll_run"] = {
        "seconds": round(time.perf_counter() - t0, 2),
        "loop_max_gap_ms_during_run": round(max(bg.gaps), 1) if bg.gaps else None,
    }
    p.views.set_current("results")
    p.set_view("results")
    p.output_combo.setCurrentIndex(p.output_combo.findData("out.period_changes"))
    p.output_view.selectRow(0)
    pump(0.8)
    from hrflow.ui.probe import CONTROLLER

    weave = p.plate.weave
    inter: dict = {}
    if weave.probes:
        pr = weave.probes[0]
        r = weave.probe_rect(pr)
        pos = QPoint(int(r.center().x()), int(r.center().y()))
        QTest.mouseMove(weave, pos)
        pump(0.3)
        pop = CONTROLLER.popover
        inter["hover_shown"] = bool(pop and pop.isVisible())
        inter["hover_facts"] = pop.facts.count() if pop else 0
        QTest.mouseClick(weave, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
        pump(0.3)
        inter["pinned"] = CONTROLLER.pinned
        inter["docked"] = CONTROLLER.docked
        inter["pinned_facts"] = pop.facts.count() if pop and not CONTROLLER.docked else None
        shot(w, "desk_pinned")
        QTest.keyClick(QApplication.focusWidget() or weave, Qt.Key.Key_Escape)
        pump(0.3)
        inter["closed_by_escape"] = not CONTROLLER.pinned and not (pop and pop.isVisible())
    REPORT["checks"]["plate_interaction"] = inter
    from hrflow.ui.export_dialog import PreExportDialog

    dlg = PreExportDialog(p.result, base, w)
    dlg.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    dlg.show()
    pump(0.5)
    g, sg = dlg.frameGeometry(), (w.screen() or scr).availableGeometry()
    REPORT["checks"]["export_dialog"] = {
        "inside_screen": sg.contains(g),
        "over_owner": w.frameGeometry().intersects(g),
        "size": [g.width(), g.height()],
    }
    dlg.grab().save(str(OUT / f"desktop_{LANG}_export_dialog.png"))
    dlg.close()

    # 4. a large result table: attendance over the full synthetic month, scrolled end to end
    a = w.open_task("attendance")
    feed(a, EXAMPLES, lambda pred: wait(pred))
    t0 = time.perf_counter()
    a.run()
    wait(lambda: a.result is not None and a._worker is None)
    a.views.set_current("results")
    a.set_view("results")
    a.output_combo.setCurrentIndex(a.output_combo.findData("out.daily_summary"))
    pump(0.3)
    rows = a.output_model.rowCount()
    t1 = time.perf_counter()
    a.output_view.scrollToBottom()
    pump(0.05)
    a.output_view.scrollToTop()
    pump(0.05)
    REPORT["checks"]["large_table"] = {
        "rows": rows,
        "run_seconds": round(t1 - t0, 2),
        "scroll_end_to_end_ms": round((time.perf_counter() - t1) * 1000, 1),
    }

    # 5. window sizes: layout audit on the busiest screens
    sizes = {}
    for size in ((1080, 660), (1280, 720), (1500, 920), (1920, 1040)):
        w.resize(*size)
        problems = []
        for page in ("home", "inbox", "review"):
            w.navigate(page)
            pump(0.35)
            problems += [f"{page}: {x}" for x in audit(w)]
        w.open_task("payroll")
        pump(0.35)
        problems += [f"desk: {x}" for x in audit(w)]
        sizes[f"{size[0]}x{size[1]}"] = problems
    REPORT["checks"]["resize_layout_problems"] = sizes
    w.resize(1500, 920)

    # 6. keyboard: Tab moves through the window and never gets stuck
    w.navigate("home")
    pump(0.3)
    seen = set()
    # the window is never activated (the desktop's keyboard stays with its owner): walk Tab's own chain
    for _ in range(40):
        w.focusNextChild()
        pump(0.02)
        target = w.focusWidget() or w
        seen.add(type(target).__name__ + ":" + (target.objectName() or target.accessibleName()[:20]))
    REPORT["checks"]["tab_distinct_stops"] = len(seen)
    unnamed = [b for b in w.findChildren(__import__("PySide6.QtWidgets", fromlist=["QAbstractButton"]).QAbstractButton)
               if b.isVisible() and not (b.text().strip() or b.accessibleName().strip() or b.toolTip().strip())]  # fmt: skip
    REPORT["checks"]["visible_buttons_without_name"] = len(unnamed)
    rss_end = rss_mb()
    w.close()
    pump(0.3)

    # 7. every finish, dark and light, rebuilt as the app does after a change in Settings
    themes = {}
    for fin in [] if "quick" in sys.argv else FINISH_NAMES:
        for mode in ("dark", "light"):
            s = Settings(language=LANG, theme=mode, finish=fin, motion="full", reviewer_label="QA").validate()
            apply_theme(app, mode, LANG, fin)
            ww = make_window(s)
            ww.navigate("home")
            ww.dashboard.refresh()
            pump(2.6)  # the loom arrives and the frame clock settles
            lp = LoopProbe(ww.dashboard.loom)
            m = lp.measure(2.5)
            themes[f"{fin}_{mode}"] = {"fps": m["fps"], "layout_problems": len(audit(ww))}
            shot(ww, f"theme_{fin}_{mode}")
            ww.close()
            pump(0.2)
    REPORT["checks"]["themes"] = themes
    REPORT["checks"]["rss_end_mb"] = rss_end
    (OUT / f"desktop_{LANG}.json").write_text(json.dumps(REPORT, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(REPORT, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
