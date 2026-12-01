"""Astra's frontend, unchanged, rendering real HRFlow engine answers in the reference browser (Chromium).

Run:  python qa/integration/reference_harness.py FRONTEND_DIR OUT_DIR
1. Runs real work through ``HostApi`` on synthetic files (a reconciliation job for the dashboard, the
   payroll pre-check for a tool desk) and records the ``read`` answers.
2. Copies Astra's files byte for byte into OUT_DIR/site (hashes checked) and writes ``harness.html`` (the
   same markup as Astra's index.html plus two scripts that replay the recorded answers through Astra's own
   ``window.attachHRFlow`` adapter). Astra's ``index.html`` is copied untouched beside it.
OUT_DIR/site can then be opened in Edge (``harness.html?route=dashboard`` / ``?route=tools&tool=payroll``).
The pieces (``prepare``, ``copy_frontend``, ``write_site``) are reused by ``webengine_check.py``, which runs
the same frontend live in the Qt WebEngine host and compares the two.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "qa" / "ux"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
# never the user's own data: a fresh scratch folder, or the one a QA run names (HRFLOW_QA_HOME)
os.environ["HRFLOW_HOME"] = os.environ.get("HRFLOW_QA_HOME") or tempfile.mkdtemp(prefix="hrflow-harness-")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

FILES = tuple(  # Astra's production files (the dev/ harness folder is not part of production)
    [
        "index.html",
        "selvedge.css",
        "identity.js",
        "motion.js",
        "dashboard.js",
        "decision.js",
        "palette-widgets.js",
        "tool-visuals.js",
        "evidence.js",
        "screens.js",
        "app.js",
    ]
)  # the 11 files of Astra's frontend.sha256 (her documents travel beside the folder, not in it)


def pump_until(pred, limit: float = 120.0) -> None:
    end = time.monotonic() + limit
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.005)
        if pred():
            return
    raise TimeoutError("timed out")


def qa_screen(app: Any) -> Any:
    """The monitor for QA windows. The owner works on the primary screen, so test windows open on another
    one when there is one (HRFLOW_QA_SCREEN=primary keeps them on the primary)."""
    screens = app.screens()
    if os.environ.get("HRFLOW_QA_SCREEN") == "primary" or len(screens) < 2:
        return app.primaryScreen()
    return next(s for s in screens if s != app.primaryScreen())


def place(w: Any, app: Any) -> None:
    g = qa_screen(app).availableGeometry()
    w.move(
        g.x() + 40, g.y() + max(0, min(40, g.height() - w.height() - 40))
    )  # large windows start at the top


def native_window(C: Any, settings: Any) -> Any:
    """selvedge_desktop_check.make_window, opened on the QA screen (it never takes the keyboard focus)."""
    from PySide6.QtCore import Qt

    from hrflow.app.history import History
    from hrflow.operations.store import OperationStore
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.main_window import MainWindow

    w = MainWindow(settings, ProfileStore(C.HOME / "profiles"), History(C.HOME / "h.json"))
    w.operations._store = OperationStore(C.HOME / "state" / "ops.db")
    w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    w.resize(1500, 920)
    place(w, QApplication.instance())
    w.show()
    C.pump(0.4)
    return w


def copy_frontend(frontend: Path, site: Path, manifest: bool = False) -> dict[str, str]:
    """Astra's production files, byte for byte (SHA-256 checked); answers the hashes.

    ``manifest``: also place Astra's ``frontend.sha256`` beside the copy, so the host serves it under the
    installed app's rule (listed files with their delivered bytes only)."""
    if site.exists():
        shutil.rmtree(site)
    site.mkdir(parents=True)
    hashes = {}
    for name in FILES:
        src = frontend / name
        shutil.copyfile(src, site / name)
        hashes[name] = hashlib.sha256(src.read_bytes()).hexdigest()
        assert hashlib.sha256((site / name).read_bytes()).hexdigest() == hashes[name]
    if manifest:
        assert site.name == frontend.name, "the manifest names the folder"
        shutil.copyfile(frontend.parent / "frontend.sha256", site.parent / "frontend.sha256")
    return hashes


def prepare(lang: str, motion: str = "full", stars: str = "soft", finish: str = "selvedge",
            appearance: str = "dark") -> tuple[Any, Any]:
    """Real jobs on synthetic files (needs a QApplication): answers ``(HostApi, native window)``."""
    from hrflow.i18n import set_language
    from hrflow.ui.theme import apply_theme
    from hrflow.utils.settings import Settings, save_settings

    app = QApplication.instance()
    set_language(lang)
    apply_theme(app, "dark", lang)
    import selvedge_desktop_check as C

    C.HOME = Path(os.environ["HRFLOW_HOME"])
    w = native_window(C, Settings(language=lang, motion="reduced").validate())
    save_settings(Settings(language=lang, motion=motion, stars=stars, finish=finish, theme=appearance).validate(),
                  C.HOME / "settings.json")
    C.build_jobs(w)  # a real reconciliation and payroll closing from synthetic files
    from tests.conftest import EXAMPLES
    from tests.ui.desk_plan import DESKS

    from hrflow.operations.store import OperationStore
    from hrflow.webhost.api import HostApi

    events: list[dict] = []
    picks: list[str] = []
    api = HostApi(lambda _l, _m: list(picks), lambda _s, _e: None, events.append,
                  OperationStore(C.HOME / "state" / "ops.db"), C.HOME / "settings.json")  # fmt: skip
    api.qa_picks = picks  # the synthetic files the host's picker answers with (QA only)

    def act(tool: str, op: str, fields: dict) -> dict:
        rev = api.read({"version": 1, "route": "tools", "tool": tool})["revision"]
        return api.act({"version": 1, "route": "tools", "tool": tool, "revision": rev, "id": op,
                        "operation": op, "fields": fields})  # fmt: skip

    def done(job: dict) -> bool:
        return any(e["type"] == "job" and e["job"]["id"] == job["id"] and e["job"]["state"] in
                   ("completed", "failed", "cancelled") for e in events)  # fmt: skip

    for tool in ("payroll", "leave", "contracts"):
        slots, options = DESKS[tool]
        for slot, names in slots.items():
            picks[:] = [str(EXAMPLES / n) for n in names]
            tokens = [f["token"] for f in act(tool, "selectFiles", {"slot": slot})["files"]]
            job = act(tool, "configureSource", {"slot": slot, "files": tokens})["job"]
            pump_until(lambda j=job: done(j))
        desk = api.read({"version": 1, "route": "tools", "tool": tool})["data"]
        fields = {"options": options}
        if desk.get("mappingReview", {}).get("needsConfirmation"):
            fields["confirmMapping"] = desk["mappingReview"]["fingerprint"]
        job = act(tool, "runTool", fields)["job"]
        pump_until(lambda j=job: done(j))
    return api, w


def record(api: Any) -> dict[str, Any]:
    reconcile = next(
        o["id"]
        for o in api.read({"version": 1, "route": "dashboard"})["data"]["operations"]
        if o["kind"] == "reconcile"
    )
    return {
        "dashboard": api.read({"version": 1, "route": "dashboard", "operation": reconcile}),
        "tools": api.read({"version": 1, "route": "tools"}),
        "tools/payroll": api.read({"version": 1, "route": "tools", "tool": "payroll"}),
        "tools/leave": api.read({"version": 1, "route": "tools", "tool": "leave"}),
        "tools/contracts": api.read({"version": 1, "route": "tools", "tool": "contracts"}),
        "settings": api.read({"version": 1, "route": "settings"}),
    }


def write_site(site: Path, recorded: dict[str, Any]) -> None:
    """recorded.js + harness.js + harness.html (index.html's markup plus the two replay scripts)."""
    (site / "recorded.js").write_text("window.__HRFLOW_RECORDED=" + json.dumps(recorded, ensure_ascii=False) + ";\n",
                                      encoding="utf-8")  # fmt: skip
    (site / "harness.js").write_text(HARNESS_JS, encoding="utf-8")
    index = (site / "index.html").read_text(encoding="utf-8")
    harness = index.replace(
        '<script src="app.js"></script>',
        '<script src="app.js"></script><script src="recorded.js"></script><script src="harness.js"></script>',
    )
    assert harness != index
    (site / "harness.html").write_text(harness, encoding="utf-8")


def main() -> None:
    frontend, out = Path(sys.argv[1]), Path(sys.argv[2])
    hashes = copy_frontend(frontend, out / "site")
    QApplication.instance() or QApplication(sys.argv[:1])
    lang = os.environ.get("HARNESS_LANG", "en")
    api, w = prepare(lang)
    recorded = record(api)
    for k in recorded:  # the language this run shows
        recorded[k]["preferences"] = {**recorded[k]["preferences"], "locale": lang, "motion": "full"}
    (out / "recorded_answers.json").write_text(
        json.dumps(recorded, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    write_site(out / "site", recorded)
    (out / "hashes.json").write_text(json.dumps(hashes, indent=1), encoding="utf-8")
    w.close()
    print(json.dumps({"dashboard": {k: recorded["dashboard"].get(k) for k in ("period", "cleared", "unresolved")},
                      "payroll_rows": recorded["tools/payroll"]["data"]["result"]["proof"]["total"],
                      "visuals": {t: sum(1 for r in recorded[f"tools/{t}"]["results"]["rows"] if r.get("visual"))
                                  for t in ("payroll", "leave", "contracts")}}))  # fmt: skip


HARNESS_JS = r"""'use strict';
// Reference-browser harness: replays answers the real backend gave, through Astra's own adapter API.
// The page state Astra's app.js reads (route, tool) is set before attaching, instead of clicking.
(function () {
  const rec = window.__HRFLOW_RECORDED;
  const q = new URLSearchParams(location.search);
  route = q.get('route') || 'dashboard';
  tool = q.get('tool') || null;
  window.attachHRFlow({  // the same envelope the host's adapter has (app.js checks contract and subscribe)
    version: 1,
    contract: '1.2',
    contractRevision: '1.3',
    subscribe: () => () => {},
    read: (r) => Promise.resolve(rec[r.route + (r.tool ? '/' + r.tool : '')] || rec[r.route] || rec.dashboard),
    act: () => Promise.reject(new Error('This page replays recorded answers; actions need the desktop host.')),
  });
})();
"""

if __name__ == "__main__":
    main()
