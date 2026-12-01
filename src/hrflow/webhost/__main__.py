"""Integration build: HRFlow's engine behind Astra's frontend in Qt WebEngine.

    python -m hrflow.webhost FRONTEND_DIR

A development entry point for a frontend folder of one's choice (the installed app starts the delivered
revision through ``hrflow.webhost.launch``). It uses the user's existing settings, operation store and
output folder, and HRFlow's own native file dialogs (the frontend never sees a path).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any


def make_api(_window: Any) -> Any:
    from PySide6.QtWidgets import QApplication

    from hrflow.operations.store import OperationStore
    from hrflow.ui import dialogs
    from hrflow.ui.export_dialog import default_outputs_dir
    from hrflow.ui.widgets import FILE_FILTER
    from hrflow.utils.settings import load_settings, settings_path
    from hrflow.webhost.api import HostApi

    def picker(title: str, multiple: bool) -> list[str]:
        parent = QApplication.activeWindow()
        if multiple:
            return dialogs.open_files(parent, title, "", FILE_FILTER)
        path = dialogs.open_file(parent, title, "", FILE_FILTER)
        return [path] if path else []

    def saver(suggested: str, ext: str) -> str | None:
        folder = Path(load_settings().default_output_dir or default_outputs_dir())
        folder.mkdir(parents=True, exist_ok=True)
        path = dialogs.save_file(QApplication.activeWindow(), "", str(folder / suggested), f"*.{ext}")
        return path or None

    return HostApi(picker, saver, None, OperationStore(), settings_path())


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not (Path(args[0]) / "index.html").is_file():
        print("usage: python -m hrflow.webhost FRONTEND_DIR (the folder with Astra's index.html)")
        return 2
    from hrflow.utils.logging_setup import configure_logging
    from hrflow.webhost.host import run

    configure_logging()
    return run(Path(args[0]), make_api)


if __name__ == "__main__":
    raise SystemExit(main())
