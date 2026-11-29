"""The desktop window that runs Astra's frontend in Qt WebEngine (needs PySide6-Addons).

Security boundary:
- Astra's files are served unchanged from a private ``hrflow://app/`` scheme; the page's own
  Content-Security-Policy stays in force (``script-src 'self'``, ``connect-src 'none'``).
- Every request outside ``hrflow://app/`` is blocked by a request interceptor: no network, no remote fonts,
  no file:// reads. Navigation is locked to the app; new windows, plugins and remote access are off.
- The profile is off-the-record: no disk cache, cookies or local storage outside the app's control.
- The only bridge is the QWebChannel object ``hrflow`` (``channel.py``) with read/act/event; its helper
  scripts are injected by the host into the main world, so Astra's files need no change.

Memory: Qt WebEngine 6.12's renderer does not collect the garbage that script-driven animation leaves
(SVG paths rewritten every frame, short-lived animated elements) on its own; measured, it grows tens of MB
per minute with motion on, where Edge stays flat. The host therefore starts the engine with ``gc`` exposed
and runs a collection in its own script world every few seconds while the window is shown (no visible
frame cost in the measurements). See docs/integration/WEBENGINE_HOST_CHECK.md.

The QtWebEngine modules are imported when the window is built, so the rest of HRFlow runs without them.
"""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

SCHEME = b"hrflow"
ORIGIN = "hrflow://app/"
# A fixed table, not the Windows registry (which maps .js to text/plain on some PCs).
_MIME = {
    ".html": b"text/html",
    ".js": b"text/javascript",
    ".css": b"text/css",
    ".svg": b"image/svg+xml",
    ".png": b"image/png",
    ".woff2": b"font/woff2",
    ".woff": b"font/woff",
    ".ttf": b"font/ttf",
    ".json": b"application/json",
}
_ALLOWED_TYPES = set(_MIME)
COLLECT_EVERY_MS = 5000  # periodic renderer garbage collection (see the module notes)
_GC_FLAG = "--js-flags=--expose-gc"


def configure_engine() -> None:
    """Call once before QApplication is created: the engine flags and the private scheme."""
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if _GC_FLAG not in flags:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f"{flags} {_GC_FLAG}".strip()
    register_scheme()


def register_scheme() -> None:
    """Call once before QApplication is created (Qt requires schemes to be known up front)."""
    core = importlib.import_module("PySide6.QtWebEngineCore")
    s = core.QWebEngineUrlScheme(SCHEME)
    s.setSyntax(core.QWebEngineUrlScheme.Syntax.Host)
    F = core.QWebEngineUrlScheme.Flag  # local (unreachable from web content) and allowed to load itself
    s.setFlags(F.SecureScheme | F.LocalScheme | F.LocalAccessAllowed)
    core.QWebEngineUrlScheme.registerScheme(s)


def resolve(root: Path, url_path: str) -> Path | None:
    """The frontend file a URL path names, only inside ``root`` and only of an allowed type."""
    rel = url_path.lstrip("/") or "index.html"
    target = (root / rel).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError:
        return None
    if target.suffix.lower() not in _ALLOWED_TYPES or not target.is_file():
        return None
    return target


def build_window(frontend: Path, api: Any, title: str = "HRFlow Desktop") -> Any:
    qtcore = importlib.import_module("PySide6.QtCore")
    core = importlib.import_module("PySide6.QtWebEngineCore")
    widgets = importlib.import_module("PySide6.QtWebEngineWidgets")
    webchannel = importlib.import_module("PySide6.QtWebChannel")
    qtw = importlib.import_module("PySide6.QtWidgets")
    from hrflow.webhost.channel import make_channel_object

    class FrontendScheme(core.QWebEngineUrlSchemeHandler):  # type: ignore[name-defined]
        def requestStarted(self, job: Any) -> None:
            url = job.requestUrl()
            target = resolve(frontend, url.path()) if url.host() == "app" else None
            if target is None:
                job.fail(core.QWebEngineUrlRequestJob.Error.UrlNotFound)
                return
            buf = qtcore.QBuffer(job)
            buf.setData(target.read_bytes())
            buf.open(qtcore.QIODevice.OpenModeFlag.ReadOnly)  # an unopened device reaches the page empty
            job.reply(_MIME[target.suffix.lower()], buf)

    class LocalOnly(core.QWebEngineUrlRequestInterceptor):  # type: ignore[name-defined]
        blocked = 0  # how many requests were refused (a count only: URLs are never logged)

        def interceptRequest(self, info: Any) -> None:
            u = info.requestUrl()
            if not (u.scheme() == "hrflow" and u.host() == "app"):
                self.blocked += 1
                info.block(True)

    class HostPage(core.QWebEnginePage):  # type: ignore[name-defined]
        def acceptNavigationRequest(self, url: Any, nav_type: Any, is_main: bool) -> bool:
            return bool(url.toString().startswith(ORIGIN))

        def createWindow(self, _type: Any) -> Any:
            return None

    profile = core.QWebEngineProfile()  # off-the-record
    profile.setHttpCacheType(core.QWebEngineProfile.HttpCacheType.NoCache)
    profile.setPersistentCookiesPolicy(core.QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
    scheme = FrontendScheme(profile)
    profile.installUrlSchemeHandler(SCHEME, scheme)
    interceptor = LocalOnly(profile)
    profile.setUrlRequestInterceptor(interceptor)
    page = HostPage(profile)
    st = page.settings()
    A = core.QWebEngineSettings.WebAttribute
    for attr, on in (
        (A.LocalContentCanAccessRemoteUrls, False),
        (A.LocalContentCanAccessFileUrls, False),
        (A.JavascriptCanOpenWindows, False),
        (A.PluginsEnabled, False),
        (A.PdfViewerEnabled, False),
        (A.LocalStorageEnabled, False),
        (A.Accelerated2dCanvasEnabled, True),
        (A.WebGLEnabled, False),
    ):
        st.setAttribute(attr, on)
    channel = webchannel.QWebChannel(page)
    obj = make_channel_object(api)
    channel.registerObject("hrflow", obj)
    page.setWebChannel(channel)
    qrc = qtcore.QFile(":/qtwebchannel/qwebchannel.js")
    qrc.open(qtcore.QIODevice.OpenModeFlag.ReadOnly)
    helper = bytes(qrc.readAll()).decode("utf-8")
    boot = (Path(__file__).with_name("bootstrap.js")).read_text(encoding="utf-8")
    for name, source in (("qwebchannel", helper), ("hrflow-bootstrap", boot)):
        sc = core.QWebEngineScript()
        sc.setName(name)
        sc.setSourceCode(source)
        sc.setWorldId(core.QWebEngineScript.ScriptWorldId.MainWorld)
        sc.setInjectionPoint(core.QWebEngineScript.InjectionPoint.DocumentReady)
        sc.setRunsOnSubFrames(False)
        page.scripts().insert(sc)
    view = widgets.QWebEngineView()
    view.setPage(page)
    view.setContextMenuPolicy(qtcore.Qt.ContextMenuPolicy.NoContextMenu)
    win = qtw.QMainWindow()
    win.setWindowTitle(title)
    win.setCentralWidget(view)
    win.resize(1500, 920)
    world = core.QWebEngineScript.ScriptWorldId.ApplicationWorld  # the host's own world, not the page's

    def collect() -> None:
        if win.isVisible() and not win.isMinimized():
            page.runJavaScript("typeof gc==='function'&&gc()", world, lambda _r: None)

    collector = qtcore.QTimer(win)
    collector.setInterval(COLLECT_EVERY_MS)
    collector.timeout.connect(collect)
    collector.start()
    win._keep = (profile, scheme, interceptor, page, channel, obj, collector)  # live as long as the window
    view.load(qtcore.QUrl(ORIGIN + "index.html"))
    return win


def run(frontend: Path, make_api: Callable[[Any], Any]) -> int:
    """Start the host: ``make_api(window)`` builds the HostApi with the window's native file pickers."""
    configure_engine()
    qtw = importlib.import_module("PySide6.QtWidgets")
    app = qtw.QApplication.instance() or qtw.QApplication([])
    api = make_api(None)
    win = build_window(frontend, api)
    app.aboutToQuit.connect(api.shutdown)
    win.show()
    return int(app.exec())
