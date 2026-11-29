"""The desktop window that runs Astra's frontend in Qt WebEngine (needs PySide6-Addons).

Security boundary:
- Astra's files are served unchanged from a private ``hrflow://app/`` scheme; the page's own
  Content-Security-Policy stays in force (``script-src 'self'``, ``connect-src 'none'``).
- Every request outside ``hrflow://app/`` is blocked by a request interceptor: no network, no remote fonts,
  no file:// reads. Navigation is locked to the app; new windows, plugins and remote access are off.
- The profile is off-the-record: no disk cache, cookies or local storage outside the app's control.
- The only bridge is the QWebChannel object ``hrflow`` (``channel.py``) with read/act/event; its helper
  scripts are injected by the host into the main world, so Astra's files need no change.

The QtWebEngine modules are imported when the window is built, so the rest of HRFlow runs without them.
"""

from __future__ import annotations

import importlib
import mimetypes
from collections.abc import Callable
from pathlib import Path
from typing import Any

SCHEME = b"hrflow"
ORIGIN = "hrflow://app/"
_ALLOWED_TYPES = {".html", ".js", ".css", ".svg", ".png", ".woff2", ".woff", ".ttf", ".json"}


def register_scheme() -> None:
    """Call once before QApplication is created (Qt requires schemes to be known up front)."""
    core = importlib.import_module("PySide6.QtWebEngineCore")
    s = core.QWebEngineUrlScheme(SCHEME)
    s.setSyntax(core.QWebEngineUrlScheme.Syntax.Host)
    s.setFlags(core.QWebEngineUrlScheme.Flag.SecureScheme | core.QWebEngineUrlScheme.Flag.LocalScheme)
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
            mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            job.reply(mime.encode(), buf)

    class LocalOnly(core.QWebEngineUrlRequestInterceptor):  # type: ignore[name-defined]
        def interceptRequest(self, info: Any) -> None:
            u = info.requestUrl()
            if not (u.scheme() == "hrflow" and u.host() == "app"):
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
    win._keep = (profile, scheme, interceptor, page, channel, obj)  # Qt objects live as long as the window
    view.load(qtcore.QUrl(ORIGIN + "index.html"))
    return win


def run(frontend: Path, make_api: Callable[[Any], Any]) -> int:
    """Start the host: ``make_api(window)`` builds the HostApi with the window's native file pickers."""
    register_scheme()
    qtw = importlib.import_module("PySide6.QtWidgets")
    app = qtw.QApplication.instance() or qtw.QApplication([])
    api = make_api(None)
    win = build_window(frontend, api)
    app.aboutToQuit.connect(api.shutdown)
    win.show()
    return int(app.exec())
