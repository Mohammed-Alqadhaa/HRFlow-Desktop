"""The QWebChannel object the frontend talks to: JSON text in, JSON text out, nothing else.

Exactly three members are visible to JavaScript: ``read(text)``, ``act(text)`` (each answering
``{"ok": true, "value": ...}`` or ``{"ok": false, "error": {code, message, field?, retryable}}``) and the
``event`` signal (job and revision events as JSON). There is no generic call, no evaluation, no path and
no Python object crossing the boundary. ``dispatch`` holds the logic so it is tested without a browser.
"""

from __future__ import annotations

import importlib
import json
import logging
from typing import Any

from hrflow.webhost.contract import ContractError

log = logging.getLogger("hrflow.webhost")
MAX_REQUEST = 256 * 1024  # a request larger than this is refused before parsing


def dispatch(api: Any, method: str, text: str) -> str:
    """Run ``api.read`` or ``api.act`` on one JSON request; always answer JSON, never raise."""
    try:
        if method not in ("read", "act"):
            raise ContractError("unknown_operation", "unknown method")
        if not isinstance(text, str) or len(text) > MAX_REQUEST:
            raise ContractError("bad_request", "request too large or not text")
        try:
            req = json.loads(text)
        except ValueError as exc:
            raise ContractError("bad_request", "request is not JSON") from exc
        value = api.read(req) if method == "read" else api.act(req)
        return json.dumps({"ok": True, "value": value}, ensure_ascii=False, default=str)
    except ContractError as exc:
        return json.dumps({"ok": False, "error": exc.to_json()}, ensure_ascii=False)
    except Exception:
        log.exception("frontend request failed")
        from hrflow.i18n import tr

        err = ContractError("engine_error", tr("webhost.engine_failed"))
        return json.dumps({"ok": False, "error": err.to_json()}, ensure_ascii=False)


def make_channel_object(api: Any) -> Any:
    """The QObject registered on the QWebChannel as ``hrflow`` (needs PySide6-Addons: QtWebChannel)."""
    qtcore = importlib.import_module("PySide6.QtCore")

    class HRFlowChannel(qtcore.QObject):  # type: ignore[name-defined]
        event = qtcore.Signal(str)

        def __init__(self) -> None:
            super().__init__()
            api.emit = lambda e: self.event.emit(json.dumps(e, ensure_ascii=False, default=str))

        @qtcore.Slot(str, result=str)
        def read(self, text: str) -> str:
            return dispatch(api, "read", text)

        @qtcore.Slot(str, result=str)
        def act(self, text: str) -> str:
            return dispatch(api, "act", text)

    return HRFlowChannel()
