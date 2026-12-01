"""Live check: Astra's unchanged frontend inside the real Qt WebEngine host, on the real HRFlow backend,
compared with the same frontend in the reference browser (Edge) at the same viewport, scale, language,
theme, data and interface state.

Run with an interpreter that has PySide6-Addons and PySide6_WebEngine 6.12 (an isolated test environment):
    python qa/integration/webengine_check.py FRONTEND_DIR OUT_DIR [--lang en|ar] [--scale 1.25]
           [--size 1500x920] [--states dashboard,tools/payroll,...] [--measure] [--actions] [--security]

- A real Windows window (WA_ShowWithoutActivating: it never takes the keyboard focus; no desktop clicks).
  Navigation inside the page is done by clicking Astra's own buttons from script (QA only).
- Isolated HRFLOW_HOME and synthetic files only. Pinned to the performance cores for the numbers.
- The reference side replays the exact answers the live host received, through Astra's own adapter.
Writes OUT_DIR/report.json, host_*.png, edge_*.png and pair_*.png (host | reference | difference).
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import http.server
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, ClassVar

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reference_harness as H  # noqa: E402  (sets an isolated HRFLOW_HOME and the import paths)

EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
STATES: dict[str, list[tuple[str, str, str | None]]] = {
    "dashboard": [("button[data-route='dashboard']", "dashboard", None)],
    "settings": [("button[data-route='settings']", "settings", None)],
}
for _r in ("inbox", "review", "compare", "closing"):
    STATES[_r] = [(f"button[data-route='{_r}']", _r, None)]
for _t in ("payroll", "leave", "contracts", "inspect", "attendance", "documents"):
    STATES[f"tools/{_t}"] = [
        ("button[data-route='tools']", "tools", None),
        (f"button[data-tool='{_t}']", "tools", _t),
    ]

READY = (
    "(()=>{try{return host!==null&&!loading&&!writing&&model!==null&&!!document.querySelector('.desktop')"
    "&&document.fonts.status==='loaded'}catch(e){return false}})()"
)
LAYOUT_JS = r"""
window.__layout = function () {
  const sel = 'h1,h2,h3,p,button,label,select,input,table,th,td,svg,section,article,aside,nav,header,.chrome';
  return [...document.querySelectorAll('#mount ' + sel.split(',').join(',#mount '))].map((e) => {
    const r = e.getBoundingClientRect();
    return [e.tagName.toLowerCase(), String(e.getAttribute('class') || '').slice(0, 40),
            Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height),
            (e.textContent || '').trim().slice(0, 24)];
  });
};
"""
REPORT: dict[str, Any] = {}


# ------------------------------------------------------------------------------------------------ helpers
def pump(seconds: float) -> None:
    from PySide6.QtCore import QCoreApplication

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.003)


def idle(seconds: float) -> None:
    """Let the app run its own event loop for a while (no polling: nothing of ours uses CPU)."""
    from PySide6.QtCore import QEventLoop, QTimer

    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def tree(proc: Any) -> list[Any]:
    out = [proc]
    with contextlib.suppress(Exception):
        out += proc.children(recursive=True)
    return out


def memory(proc: Any) -> dict[str, float]:
    rss = priv = web_priv = 0
    web = 0
    for p in tree(proc):
        try:
            mi = p.memory_info()
            rss += mi.rss
            priv += getattr(mi, "private", mi.rss)
            if "QtWebEngineProcess" in p.name():
                web += 1
                web_priv += getattr(mi, "private", mi.rss)
        except Exception:  # noqa: S110  (a process that just ended)
            pass
    return {
        "rss_mb": round(rss / 2**20, 1),
        "private_mb": round(priv / 2**20, 1),
        "web_processes": web,
        "web_private_mb": round(web_priv / 2**20, 1),
        "python_private_mb": round((priv - web_priv) / 2**20, 1),
    }


def cpu_seconds(proc: Any, web_only: bool = False) -> float:
    total = 0.0
    for p in tree(proc):
        try:
            if web_only and "QtWebEngineProcess" not in p.name():
                continue
            t = p.cpu_times()
            total += t.user + t.system
        except Exception:  # noqa: S110  (a process that just ended)
            pass
    return total


def connections(proc: Any) -> list[str]:
    seen = []
    for p in tree(proc):
        try:
            for c in p.net_connections(kind="inet"):
                seen.append(f"{p.name()} {c.status} {c.laddr} -> {c.raddr or '-'}")
        except Exception:  # noqa: S110  (a process that just ended)
            pass
    return seen


class Page:
    """Synchronous helpers over the live page (QA only)."""

    def __init__(self, view: Any) -> None:
        self.view, self.page = view, view.page()

    def js(self, code: str, timeout: float = 15.0) -> Any:
        box: dict[str, Any] = {}
        self.page.runJavaScript(code, 0, lambda v: box.setdefault("v", v))
        H.pump_until(lambda: "v" in box, timeout)
        return box["v"]

    def wait_ready(self, route: str | None = None, tool: str | None = None, timeout: float = 60.0) -> float:
        t0 = time.perf_counter()
        cond = (
            READY if route is None else f"(route==={json.dumps(route)}&&tool==={json.dumps(tool)}&&{READY})"
        )
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.js(cond):
                return (time.perf_counter() - t0) * 1000
            pump(0.02)
        state = self.js("JSON.stringify({href:location.href,qt:typeof qt,qwc:typeof QWebChannel,"
                        "host:typeof host==='undefined'?'undef':String(host),loading:typeof loading==='undefined'?"
                        "'undef':loading,model:typeof model==='undefined'?'undef':!!model,fonts:document.fonts.status,"
                        "body:document.body?document.body.innerText.slice(0,200):null})")  # fmt: skip
        raise TimeoutError(f"page not ready for {route}/{tool}: {state}")

    def click(self, selector: str) -> bool:
        return bool(self.js(f"(()=>{{const b=document.querySelector({json.dumps(selector)});"
                            f"if(!b)return false;b.click();return true}})()"))  # fmt: skip

    def go(self, state: str, api: Any = None) -> float:
        ms = 0.0
        for selector, route, tool in STATES[state]:
            t0 = time.perf_counter()
            if not self.click(selector):
                raise RuntimeError(f"no button {selector}")
            self.wait_ready(route, tool)
            ms = (time.perf_counter() - t0) * 1000
        if api is not None and state == "compare":  # opening a comparison loads its files: show it loaded
            H.pump_until(lambda: api.flow._job("compare") is None, 60)
            self.click("button[data-route='compare']")
            self.wait_ready("compare", None)
        if api is not None and state == "closing" and self.js("!(model.results&&model.results.rows)"):
            self.action("checkClosing")  # the checklist, through Astra's own button
        pump(0.6)  # fonts, layout and the last paint
        return ms

    def action(self, operation: str) -> dict[str, Any]:
        """Click the desk action with this operation; wait until act settled; answer error text and time."""
        idx = self.js(f"(model.actions||[]).findIndex(a=>a.operation==={json.dumps(operation)})")
        if idx is None or idx < 0:
            return {"clicked": False, "reason": "no such action"}
        t0 = time.perf_counter()
        clicked = self.js(f"(()=>{{const b=document.querySelector('[data-action=\"{int(idx)}\"]');"
                          f"if(!b||b.disabled)return false;b.click();return writing}})()")  # fmt: skip
        if not clicked:
            return {"clicked": False, "reason": "button missing or disabled"}
        self.wait_ready(timeout=180)
        err = self.js("(document.querySelector('.actionError')||{}).textContent||''")
        return {"clicked": True, "ms": round((time.perf_counter() - t0) * 1000), "error": err}


# ------------------------------------------------------------------------------------------------ reference
class _Quiet(http.server.SimpleHTTPRequestHandler):
    """Serves the reference copy; ``/__layout`` receives the page's layout in chunks (same-origin images
    are the one channel Astra's CSP leaves open: connect-src is 'none')."""

    layout: ClassVar[dict[str, Any]] = {}

    def log_message(self, *_a: Any) -> None:
        pass

    def do_GET(self) -> None:
        if self.path.startswith("/__layout?"):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            _Quiet.layout["n"] = int(q["n"][0])
            _Quiet.layout[int(q["i"][0])] = q.get("d", [""])[0]
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()


def serve(root: Path) -> tuple[Any, int]:
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def edge(url: str, size: tuple[int, ...], scale: float, png: Path) -> dict[str, Any]:
    """A headless Edge screenshot; answers the page's layout. msedge.exe hands over to the real browser
    process and returns at once, so the file and the layout are waited for."""
    _Quiet.layout.clear()
    png.unlink(missing_ok=True)
    prof = tempfile.mkdtemp(prefix="edge-ref-")
    cmd = [str(EDGE), "--headless=new", f"--user-data-dir={prof}", "--no-first-run", "--no-default-browser-check",
           "--disable-extensions", "--disable-sync", f"--window-size={size[0]},{size[1]}",
           f"--force-device-scale-factor={scale}", "--virtual-time-budget=5000", f"--screenshot={png}", url]  # fmt: skip
    subprocess.run(cmd, capture_output=True, timeout=120)  # noqa: S603  (the installed Edge, a local URL)
    end, last = time.monotonic() + 90, -1
    while time.monotonic() < end:
        size_now = png.stat().st_size if png.exists() else -1
        got = "n" in _Quiet.layout and all(i in _Quiet.layout for i in range(_Quiet.layout["n"]))
        if size_now > 0 and size_now == last and got:
            break
        last = size_now
        time.sleep(0.5)
    time.sleep(2)  # let the headless browser exit before its profile folder is removed
    shutil.rmtree(prof, ignore_errors=True)
    if "n" not in _Quiet.layout:
        return {}
    return json.loads("".join(_Quiet.layout.get(i, "") for i in range(_Quiet.layout["n"])))


def compare(host_png: Path, ref_png: Path, out_png: Path) -> dict[str, Any]:
    import numpy as np
    from PIL import Image, ImageChops, ImageFilter

    a, b = Image.open(host_png).convert("RGB"), Image.open(ref_png).convert("RGB")
    res: dict[str, Any] = {"host_size": a.size, "reference_size": b.size}
    w, h = min(a.width, b.width), min(a.height, b.height)
    a, b = a.crop((0, 0, w, h)), b.crop((0, 0, w, h))
    d = np.asarray(ImageChops.difference(a, b)).max(axis=2)
    soft = np.asarray(ImageChops.difference(a.filter(ImageFilter.GaussianBlur(2)),
                                            b.filter(ImageFilter.GaussianBlur(2)))).max(axis=2)  # fmt: skip
    res["pixels_differing_pct"] = round(float((d > 24).mean() * 100), 3)
    res["mean_abs_diff"] = round(float(d.mean()), 3)
    res["blurred_differing_pct"] = round(float((soft > 24).mean() * 100), 3)  # ignores anti-aliasing
    heat = Image.fromarray(((d > 24) * 255).astype("uint8")).convert("RGB")
    pair = Image.new("RGB", (w * 3 + 40, h), (40, 40, 40))
    for i, im in enumerate((a, b, heat)):
        pair.paste(im, (i * (w + 20), 0))
    pair.thumbnail((2400, 2400))
    pair.save(out_png)
    return res


def layout_diff(host: list, ref: list) -> dict[str, Any]:
    out: dict[str, Any] = {"host_elements": len(host), "reference_elements": len(ref)}
    same = [x for x, y in zip(host, ref, strict=False) if x[0] == y[0] and x[1] == y[1]]
    out["same_structure"] = len(host) == len(ref) and len(same) == len(host)
    deltas = [max(abs(x[i] - y[i]) for i in (2, 3, 4, 5)) for x, y in zip(host, ref, strict=False)]
    out["max_position_delta_px"] = max(deltas) if deltas else None
    out["elements_moved_over_1px"] = sum(1 for d in deltas if d > 1)
    out["text_mismatches"] = sum(1 for x, y in zip(host, ref, strict=False) if x[6] != y[6])
    return out


# ------------------------------------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("frontend", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--size", default="1500x920")
    ap.add_argument(
        "--states",
        default="dashboard,inbox,review,compare,closing,tools/payroll,tools/leave,tools/contracts,settings",
    )
    ap.add_argument("--finish", default="selvedge", help="one of the six finishes")
    ap.add_argument("--appearance", default="dark", help="dark or light")
    ap.add_argument("--measure", action="store_true")
    ap.add_argument("--actions", action="store_true")
    ap.add_argument("--security", action="store_true")
    ap.add_argument("--startup", action="store_true", help="only time a fresh start (empty workspace)")
    ap.add_argument("--soak", type=int, default=0, help="seconds of full motion, memory sampled every 15 s")
    ap.add_argument("--soak-state", default="dashboard")
    args = ap.parse_args()
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    size = tuple(int(x) for x in args.size.split("x"))
    states = [s for s in args.states.split(",") if s]

    import psutil

    me = psutil.Process()
    me.cpu_affinity(list(range(12)))  # performance cores; QtWebEngineProcess children inherit it
    os.environ["QT_QPA_PLATFORM"] = "windows"  # a real window
    if args.scale != 1.0:
        os.environ["QT_SCALE_FACTOR"] = str(args.scale)
    t_process = time.perf_counter()
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from hrflow.webhost.host import build_window, configure_engine

    configure_engine()
    app = QApplication([sys.argv[0]])
    REPORT["run"] = {"lang": args.lang, "scale": args.scale, "finish": args.finish, "appearance": args.appearance, "viewport_css_px": size, "states": states,
                     "qt": __import__("PySide6.QtCore", fromlist=["qVersion"]).qVersion(),
                     "screen": H.qa_screen(app).name(), "screen_dpr": H.qa_screen(app).devicePixelRatio(),
                     "screen_rect": H.qa_screen(app).geometry().getRect()}  # fmt: skip

    if args.startup:
        startup_only(args, app, me, out, size)
        return
    api, native = H.prepare(args.lang, motion="off", stars="static", finish=args.finish, appearance=args.appearance)
    native.close()
    pump(0.3)
    answers: dict[str, Any] = {}
    real_read = api.read

    def logged_read(req: dict[str, Any]) -> dict[str, Any]:
        value = real_read(req)
        answers[req["route"] + ("/" + req["tool"] if req.get("tool") else "")] = json.loads(
            json.dumps(value, default=str)
        )
        return value

    api.read = logged_read
    site = out / "frontend"  # served under the installed app's rule: Astra's manifest beside it
    REPORT["frontend_sha256"] = H.copy_frontend(args.frontend, site, manifest=True)
    if args.security:  # a file in the folder that the manifest does not list: must never be served
        (site / "unlisted.js").write_text("window.__unlisted=1", encoding="utf-8")

    t0 = time.perf_counter()
    win = build_window(site, api, manifest_required=True)
    t_built = time.perf_counter()
    events: list[dict[str, Any]] = []
    live_emit = api.emit

    def emit(e: dict[str, Any]) -> None:
        events.append(e)
        live_emit(e)

    api.emit = emit
    view = win.centralWidget()
    loads: dict[str, float] = {}
    view.page().loadFinished.connect(lambda ok: loads.setdefault("t", time.perf_counter()) and None)
    win.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    win.resize(*size)
    H.place(win, app)
    win.show()
    pg = Page(view)
    pg.wait_ready()
    t_ready = time.perf_counter()
    pg.js(LAYOUT_JS)
    REPORT["startup_ms"] = {
        "build_window": round((t_built - t0) * 1000),
        "page_loaded": round((loads.get("t", t_ready) - t0) * 1000),
        "first_answer_rendered": round((t_ready - t0) * 1000),
        "viewport": [view.width(), view.height()],
        "process_to_qt_ready_s": round(t0 - t_process, 1),  # includes the synthetic jobs (not startup)
    }
    pump(0.5)
    REPORT["memory_after_start"] = memory(me)
    REPORT["affinity"] = {p.name(): p.cpu_affinity() == list(range(12)) for p in tree(me)}
    REPORT["network_after_start"] = connections(me)
    REPORT["injected_adapter"] = pg.js("typeof host==='object'&&host!==null&&host.contract")

    # 1. the states, captured live
    shots: dict[str, Any] = {}
    for state in states:
        ms = pg.go(state, api)
        name = state.replace("/", "_")
        pix = view.grab()
        pix.save(str(out / f"host_{name}.png"))
        shots[state] = {
            "navigate_ms": round(ms),
            "png": pix.width(),
            "layout": json.loads(pg.js("JSON.stringify(__layout())")),
        }
    REPORT["navigation_ms"] = {s: v["navigate_ms"] for s, v in shots.items()}
    REPORT["host_viewport"] = pg.js("[innerWidth,innerHeight,devicePixelRatio].join(' x ')")
    page_dpr = float(pg.js("devicePixelRatio"))  # the reference renders at the same device pixel ratio
    captured = json.loads(json.dumps(answers))

    # 2. performance with motion on (through Astra's own settings panel and the backend's save action)
    if args.measure:
        perf: dict[str, Any] = {}
        pg.go("dashboard")
        perf["idle_motion_off"] = sample(pg, me, 6)
        pg.go("settings")
        pg.js("(()=>{const s=(id,v)=>{const e=document.querySelector('[data-field=\"'+id+'\"]');e.value=v;};"
              "s('motion','full');s('stars','soft');})()")  # fmt: skip
        perf["save_preferences"] = pg.action("savePreferences")
        perf["motion_after_save"] = pg.js("document.documentElement.dataset.motion")
        for state in ("dashboard", "tools/payroll", "tools/leave"):
            pg.go(state)
            pump(1.5)
            perf[f"motion_full_{state}"] = sample(pg, me, 8)
        pg.go("dashboard")
        for p in tree(me):  # the efficiency cores: a low-end proxy (about 3x slower than the P-cores)
            with contextlib.suppress(Exception):
                p.cpu_affinity([12, 13, 14, 15])
        pump(1.5)
        perf["motion_full_dashboard_e_cores"] = sample(pg, me, 8)
        for p in tree(me):
            with contextlib.suppress(Exception):
                p.cpu_affinity(list(range(12)))
        perf["memory_after_motion"] = memory(me)
        if args.soak:
            series = []
            pg.go(args.soak_state)
            for i in range(max(1, args.soak // 15)):
                idle(15)
                heap = pg.js("performance.memory?Math.round(performance.memory.usedJSHeapSize/1048576):null")
                series.append({"t_s": (i + 1) * 15, **memory(me), "js_heap_mb": heap})
            perf["soak_motion_full"] = {"state": args.soak_state, "series": series}
        REPORT["performance"] = perf

    # 3. real actions through the live channel: choose a file (host picker), run, error path, export
    if args.actions:
        from tests.conftest import EXAMPLES

        acts: dict[str, Any] = {}
        pg.go("tools/contracts")
        api.qa_picks[:] = [str(EXAMPLES / "employees_master.xlsx")]
        n0 = len(events)
        acts["contracts_select_file"] = pg.action("selectFiles")
        acts["contracts_run"] = pg.action("runTool")
        acts["contracts_rows_after_run"] = pg.js("(model.results&&model.results.rows||[]).length")
        acts["contracts_prepare_export"] = pg.action("prepareExport")
        acts["contracts_export_view"] = pg.js("!!model.export&&model.export.fields.length")
        acts["job_events"] = [(e["job"]["operation"], e["job"]["state"], (e["job"].get("progress") or {}).get("stage"))
                              for e in events[n0:] if e["type"] == "job"]  # fmt: skip
        pg.go("tools/payroll")
        acts["payroll_run"] = pg.action("runTool")
        # inbox filter, through Astra's own Apply button
        from hrflow.ui.inbox_page import OPEN_STATES

        pg.go("inbox")
        pg.js("document.querySelector('[data-field=\"inbox.critical\"]').value='true'")
        pg.click("button[data-filter]")
        pump(0.05)
        pg.wait_ready()
        shown = pg.js("(model.results&&model.results.rows||[]).length")
        acts["inbox_critical_filter"] = {"rows": shown,
                                         "store": api.store.inbox(OPEN_STATES, critical_only=True)[1]}  # fmt: skip
        pg.js("document.querySelector('[data-field=\"inbox.critical\"]').value='false'")
        pg.click("button[data-filter]")
        pump(0.05)
        pg.wait_ready()
        # a review decision through the decision box: the answer, then Save; the seal needs the stored record
        pg.go("review")
        case_id = pg.js("model.review&&model.review.id")
        before = api.store.case(case_id).version if case_id else None
        pg.js("document.querySelector('[data-field=\"decision.answer\"]').value='ask'")
        acts["review_save"] = pg.action("saveDecision")
        after = api.store.case(case_id) if case_id else None
        acts["review_recorded"] = {"case": case_id, "version_before": before,
                                   "version_after": after.version if after else None,
                                   "state": str(after.state) if after else None,
                                   "committed_shown": pg.js("!!(model.review&&model.review.committed)"),
                                   "seal_drawn": pg.js("!!document.querySelector('.motion-seal')")}  # fmt: skip
        REPORT["actions"] = acts

    # 4. security of the running host
    if args.security:
        REPORT["security"] = security(pg, win, me, out)

    REPORT["memory_end"] = memory(me)
    REPORT["network_end"] = connections(me)
    win.close()
    api.shutdown()
    pump(0.5)

    # 5. the reference browser: the same files, the exact answers the host received, same viewport and scale
    ref = out / "reference"
    H.copy_frontend(args.frontend, ref)
    H.write_site(ref, captured)
    (ref / "layout.js").write_text(
        LAYOUT_JS
        + "setTimeout(()=>{const s=JSON.stringify({vw:innerWidth,vh:innerHeight,items:window.__layout()}),"
        "n=Math.ceil(s.length/3000)||1;"
        "for(let i=0;i<n;i++)new Image().src='/__layout?n='+n+'&i='+i+'&d='+"
        "encodeURIComponent(s.slice(i*3000,(i+1)*3000))},1500);\n",
        encoding="utf-8",
    )
    html = (ref / "harness.html").read_text(encoding="utf-8")
    (ref / "harness.html").write_text(html.replace('<script src="harness.js"></script>',
                                      '<script src="harness.js"></script><script src="layout.js"></script>'),
                                      encoding="utf-8")  # fmt: skip
    httpd, port = serve(ref)
    comparison: dict[str, Any] = {}
    try:
        for state in states:
            name = state.replace("/", "_")
            route, _, tool = state.partition("/")
            url = f"http://127.0.0.1:{port}/harness.html?route={route}" + (f"&tool={tool}" if tool else "")
            lay = edge(url, size, page_dpr, out / f"edge_{name}.png")
            seen = [(lay.get("vw"), lay.get("vh"))]
            if lay and (lay["vw"], lay["vh"]) != tuple(size):
                # headless Edge lays out in a viewport smaller than its window until the screenshot:
                # measure the layout again in a window grown by that difference
                extra = out / f"edge_{name}_layout.png"
                lay = edge(url, (2 * size[0] - lay["vw"], 2 * size[1] - lay["vh"]), page_dpr, extra)
                extra.unlink(missing_ok=True)
                seen.append((lay.get("vw"), lay.get("vh")))
            ok = bool(lay) and (lay["vw"], lay["vh"]) == tuple(size)
            ref_layout = lay.get("items", []) if ok else []
            (out / f"layout_host_{name}.json").write_text(json.dumps(shots[state]["layout"], ensure_ascii=False),
                                                         encoding="utf-8")  # fmt: skip
            (out / f"layout_edge_{name}.json").write_text(
                json.dumps(ref_layout, ensure_ascii=False), encoding="utf-8"
            )
            comparison[state] = {
                **compare(out / f"host_{name}.png", out / f"edge_{name}.png", out / f"pair_{name}.png"),
                "layout": {**layout_diff(shots[state]["layout"], ref_layout), "reference_viewports": seen},
            }
    finally:
        httpd.shutdown()
    REPORT["comparison"] = comparison
    (out / "answers.json").write_text(json.dumps(captured, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "report.json").write_text(
        json.dumps(REPORT, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
    )
    print(json.dumps({k: REPORT[k] for k in REPORT if k not in ("frontend_sha256",)}, indent=1, default=str))


def startup_only(args: Any, app: Any, me: Any, out: Path, size: tuple[int, ...]) -> None:
    """A fresh start with an empty workspace: process start -> Astra's first screen rendered."""
    from PySide6.QtCore import Qt

    from hrflow.operations.store import OperationStore
    from hrflow.utils.settings import Settings, save_settings
    from hrflow.webhost.api import HostApi
    from hrflow.webhost.host import build_window

    home = Path(os.environ["HRFLOW_HOME"])
    save_settings(Settings(language=args.lang, motion="full").validate(), home / "settings.json")
    api = HostApi(lambda _l, _m: [], lambda _s, _e: None, None, OperationStore(home / "state" / "ops.db"),
                  home / "settings.json")  # fmt: skip
    site = out / "frontend"
    H.copy_frontend(args.frontend, site, manifest=True)
    t_qt = time.time()
    win = build_window(site, api, manifest_required=True)
    win.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    win.resize(*size)
    H.place(win, app)
    win.show()
    Page(win.centralWidget()).wait_ready()
    done = time.time()
    res = {"process_start_to_first_screen_s": round(done - me.create_time(), 2),
           "imports_and_qt_s": round(t_qt - me.create_time(), 2),
           "window_to_first_screen_ms": round((done - t_qt) * 1000), "memory": memory(me)}  # fmt: skip
    win.close()
    api.shutdown()
    (out / "startup.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res))


def sample(pg: Page, me: Any, seconds: float) -> dict[str, Any]:
    """CPU of the whole process tree (nothing injected), then rAF intervals inside the page."""
    c0, r0, w0 = cpu_seconds(me), cpu_seconds(me, True), time.perf_counter()
    idle(seconds)
    c1, r1, w1 = cpu_seconds(me), cpu_seconds(me, True), time.perf_counter()
    quiet = round((c1 - c0) / (w1 - w0) * 100, 1)
    renderer = round((r1 - r0) / (w1 - w0) * 100, 1)
    pg.js(
        "window.__frId=(window.__frId||0)+1;window.__fr=[];(function(id){(function f(t){if(window.__frId!==id)"
        "return;window.__fr.push(t);requestAnimationFrame(f)})(performance.now())})(window.__frId);"
    )
    c0, w0 = cpu_seconds(me), time.perf_counter()
    idle(seconds)
    c1, w1 = cpu_seconds(me), time.perf_counter()
    fr = json.loads(pg.js("JSON.stringify(window.__fr)") or "[]")
    iv = sorted(b - a for a, b in itertools.pairwise(fr))
    res: dict[str, Any] = {"cpu_pct_of_one_core": quiet, "cpu_pct_of_machine": round(quiet / psutil_count(), 2),
                           "renderer_cpu_pct_of_one_core": renderer,
                           "cpu_pct_while_counting_frames": round((c1 - c0) / (w1 - w0) * 100, 1)}  # fmt: skip
    if len(iv) > 2:
        span = fr[-1] - fr[0]
        res.update({"fps": round((len(fr) - 1) / span * 1000, 1), "frame_ms_p50": round(iv[len(iv) // 2], 1),
                    "frame_ms_p95": round(iv[int(len(iv) * 0.95)], 1), "frame_ms_max": round(iv[-1], 1),
                    "frames_over_50ms": sum(1 for x in iv if x > 50)})  # fmt: skip
    res["memory"] = memory(me)
    res["page_visibility"] = pg.js("document.visibilityState")
    res["frames_counted"] = len(fr)
    return res


def psutil_count() -> int:
    import psutil

    return psutil.cpu_count() or 1


def security(pg: Page, win: Any, me: Any, out: Path) -> dict[str, Any]:
    from PySide6.QtCore import QUrl
    from PySide6.QtWebEngineCore import QWebEnginePage

    sec: dict[str, Any] = {}
    profile, _scheme, interceptor, page, _channel, _obj, _collector = win._keep
    start_url = page.url().toString()
    sec["csp_eval"] = pg.js("(()=>{try{eval('1');return 'allowed'}catch(e){return 'blocked'}})()")
    pg.js("window.__x=0;document.body.insertAdjacentHTML('beforeend','<img src=x onerror=\"window.__x=1\">')")
    pump(0.5)
    sec["csp_inline_handler"] = "allowed" if pg.js("window.__x") == 1 else "blocked"
    sec["local_storage"] = pg.js(
        "(()=>{try{localStorage.setItem('a','1');return 'enabled'}catch(e){return 'off'}})()"
    )
    sec["window_open"] = pg.js("String(window.open('hrflow://app/index.html'))")
    for name, url in (
        ("external_navigation", "https://example.com/"),
        ("file_navigation", "file:///C:/Windows/win.ini"),
    ):
        pg.js(f"location.href={json.dumps(url)}")
        pump(1.5)
        sec[name] = (
            "blocked" if page.url().toString() == start_url else f"navigated to {page.url().toString()}"
        )
    # the profile-level block, independent of the page's CSP: a second page with no CSP in the same profile
    before = interceptor.blocked
    probe = QWebEnginePage(profile)
    results: dict[str, bool] = {}
    probe.loadFinished.connect(lambda ok: results.setdefault("ok", ok))
    probe.setHtml("<img src='https://example.com/x.png'><script src='http://127.0.0.1:9/x.js'></script>"
                  "<link rel=stylesheet href='https://fonts.googleapis.com/css'>", QUrl("hrflow://app/probe.html"))  # fmt: skip
    pump(3)
    sec["interceptor_blocked_subresources"] = interceptor.blocked - before
    direct = {}
    for url in (
        "https://example.com/",
        "http://127.0.0.1:9/",
        "file:///C:/Windows/win.ini",
        "data:text/html,x",
    ):
        b0 = interceptor.blocked
        results.clear()
        probe.load(QUrl(url))
        H.pump_until(lambda: "ok" in results, 15)
        direct[url] = {"loaded": results["ok"], "blocked_by_interceptor": interceptor.blocked - b0}
    sec["interceptor_direct_loads"] = direct
    traversal = {}
    for url in (
        "hrflow://app/../report.json",
        "hrflow://app/%2e%2e/%2e%2e/pyproject.toml",
        "hrflow://app/..%5c..%5creport.json",
        "hrflow://other/index.html",
        "hrflow://app/unlisted.js",
        "hrflow://app/../frontend.sha256",
    ):
        results.clear()
        probe.load(QUrl(url))
        H.pump_until(lambda: "ok" in results, 10)
        text: dict[str, str] = {}
        probe.toPlainText(lambda t, box=text: box.setdefault("t", t))
        H.pump_until(lambda box=text: "t" in box, 10)
        traversal[url] = {"loaded": results["ok"], "served_bytes": len(text["t"])}
    sec["scheme_requests_outside_frontend"] = traversal
    sec["network_connections"] = connections(me)
    import sandbox_probe  # the renderer sandbox, read from the processes themselves

    sec["sandbox"] = sandbox_probe.probe(me.pid)
    # the members the channel exposes to JavaScript (done last: a second client takes over the transport)
    pg.js("new QWebChannel(qt.webChannelTransport,c=>{window.__members=Object.keys(c.objects.hrflow)"
          ".filter(k=>!k.startsWith('__'))})")  # fmt: skip
    pump(1.0)
    H.pump_until(lambda: pg.js("Array.isArray(window.__members)"), 10)
    sec["channel_members"] = json.loads(pg.js("JSON.stringify(window.__members)"))
    # QObject.deleteLater is published too: the bridge must survive it and keep answering
    pg.js(
        "new QWebChannel(qt.webChannelTransport,c=>{c.objects.hrflow.deleteLater();setTimeout(()=>"
        "c.objects.hrflow.read(JSON.stringify({version:1,route:'settings'}),r=>{window.__after=r}),500)})"
    )
    pump(2.5)
    sec["bridge_after_page_deleteLater"] = "still answering" if pg.js("!!window.__after") else "gone"
    probe.deleteLater()
    return sec


if __name__ == "__main__":
    main()
