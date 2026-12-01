"""How the installed app starts: Astra's frontend in Qt WebEngine, or the classic native screens.

- The frontend is the delivered revision in ``hrflow/webui``: Astra's 11 production files and her
  ``frontend.sha256``. Only the files the manifest lists, with their delivered bytes, are served
  (``host.build_window`` with the manifest required); nothing else from that folder reaches the page.
- ``HRFlow.exe --classic`` starts the native screens: the rollback, on the same settings, history and
  operations store.
- When Qt WebEngine, the frontend or its manifest is missing or does not match, the native screens start
  and the reason is written to HRFlow's local log (a reason only: never a path or a file's contents).
- The engine runs with its normal protections (``host.configure_engine``): no diagnostic flags here.
"""

from __future__ import annotations

import hashlib
import importlib.util
import logging
import sys
from pathlib import Path
from typing import Any

log = logging.getLogger("hrflow.webhost.launch")

# the revision this build ships: SHA-256 of Astra's frontend.sha256 (her REVISION.txt), checked at start
FRONTEND_REVISION = "selvedge-caca2bb28f2a9c01"
MANIFEST_SHA256 = "caca2bb28f2a9c019c1dc3f2f0bb1c2b10dbdf2634c1ad9ae1549107e016c098"


def frontend_dir() -> Path:
    import hrflow

    return Path(hrflow.__file__).resolve().parent / "webui" / "frontend"


def unavailable(frontend: Path | None = None) -> str | None:
    """Why the web screens cannot start (None when they can). Checks the engine and every delivered byte."""
    for mod in ("PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel"):
        if importlib.util.find_spec(mod) is None:
            return f"{mod} is not installed"
    front = frontend or frontend_dir()
    manifest = front.parent / "frontend.sha256"
    if not (front / "index.html").is_file() or not manifest.is_file():
        return "the frontend files are missing"
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != MANIFEST_SHA256:
        return "the frontend manifest is not the delivered revision"
    from hrflow.webhost.host import load_manifest

    listed = load_manifest(front) or {}
    for rel, digest in listed.items():
        f = front / rel
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != digest:
            return "a frontend file does not match the delivered revision"
    return None


def _fit(win: Any, app: Any) -> None:
    """The designed 1500 x 920 window, made smaller on a smaller screen and centred on it."""
    screen = app.primaryScreen()
    if screen is None:
        return
    area = screen.availableGeometry()
    w, h = min(1500, int(area.width() * 0.94)), min(920, int(area.height() * 0.92))
    win.resize(w, h)
    win.move(area.x() + (area.width() - w) // 2, area.y() + (area.height() - h) // 2)


def run(frontend: Path | None = None) -> int:
    """Start the web screens. Call before any QApplication exists (the engine is configured first)."""
    from hrflow import APP_NAME, __version__
    from hrflow.webhost.host import build_window, configure_engine

    configure_engine()
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from hrflow.ui.main_window import resource_dir
    from hrflow.webhost.__main__ import make_api

    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    icon = resource_dir() / "hrflow.ico"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    api = make_api(None)
    win = build_window(frontend or frontend_dir(), api, APP_NAME, manifest_required=True)
    app.aboutToQuit.connect(api.shutdown)
    _fit(win, app)
    win.show()
    log.info("app started version=%s screens=web frontend=%s", __version__, FRONTEND_REVISION)
    return int(app.exec())
