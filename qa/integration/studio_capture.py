"""QA only: Astra's approved Selvedge Studio (v8) rendered page by page and tool by tool, for side-by-side
comparison with the production frontend.

    python qa/integration/studio_capture.py STUDIO_HTML OUT_DIR [--size 1500x920] [--langs ar,en]

The Studio file is read, never changed: it is loaded as it is from disk (``?lang=…&still&page=N``, its own
switches) in a plain Qt WebEngine view (Chromium, the engine Edge also uses), and tool desks are opened with
its own functions (``openInstrument``, ``sampleInput``, ``sampleResult``). Writes OUT_DIR/studio_<state>_<lang>.png
and studio_index.json (the file's SHA-256 and every state captured).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGES = ["dashboard", "inbox", "compare", "review", "closing", "tools", "settings"]
TOOLS = ["inspect", "validate", "clean", "compare", "monthly", "merge", "attendance", "leave", "payroll",
         "contracts", "documents", "department"]  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("studio", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--size", default="1500x920")
    ap.add_argument("--langs", default="ar,en")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    w, h = (int(x) for x in args.size.split("x"))
    os.environ["QT_QPA_PLATFORM"] = "windows"
    sys.path.insert(0, str(HERE))
    from PySide6.QtCore import QCoreApplication, Qt, QUrl
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    import reference_harness as H

    app = QApplication([sys.argv[0]])
    view = QWebEngineView()
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    view.resize(w, h)
    H.place(view, app)
    view.show()
    done: dict[str, bool] = {}
    view.loadFinished.connect(lambda ok: done.__setitem__("ok", ok))

    def pump(s: float) -> None:
        end = time.monotonic() + s
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.01)

    def js(code: str) -> object:
        box: dict[str, object] = {}
        view.page().runJavaScript(code, 0, lambda r: box.__setitem__("r", r))
        end = time.monotonic() + 10
        while "r" not in box and time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.005)
        return box.get("r")

    def load(query: str) -> None:
        done.clear()
        url = QUrl.fromLocalFile(str(args.studio.resolve()))
        url.setQuery(query)
        view.load(url)
        end = time.monotonic() + 30
        while "ok" not in done and time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.01)
        pump(1.2)
        js("document.fonts && document.fonts.ready.then(()=>1)")
        pump(0.6)

    index: dict[str, object] = {"studio_sha256": hashlib.sha256(args.studio.read_bytes()).hexdigest(),
                                "size": [w, h], "states": []}  # fmt: skip
    for lang in [x for x in args.langs.split(",") if x]:
        for i, page in enumerate(PAGES):
            load(f"lang={lang}&still&page={i}")
            js("scrollTo(0,0)")
            pump(0.4)
            name = f"studio_{page}_{lang}.png"
            view.grab().save(str(args.out / name))
            index["states"].append({"state": page, "lang": lang, "png": name})  # type: ignore[union-attr]
            print(name, flush=True)
        for tool in TOOLS:
            load(f"lang={lang}&still&page=5")
            js(f"openInstrument('{tool}')")
            pump(0.5)
            js("sampleInput()")
            pump(0.5)
            js("sampleResult()")
            pump(0.8)
            js("scrollTo(0,0)")
            pump(0.4)
            name = f"studio_desk_{tool}_{lang}.png"
            view.grab().save(str(args.out / name))
            index["states"].append({"state": f"desk_{tool}", "lang": lang, "png": name})  # type: ignore[union-attr]
            print(name, flush=True)
    (args.out / "studio_index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    view.close()


if __name__ == "__main__":
    main()
