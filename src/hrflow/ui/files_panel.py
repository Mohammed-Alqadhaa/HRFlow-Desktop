"""The files HRFlow wrote, listed inside the window (review finding D-03).

"Open folder" started Windows Explorer, which opened on whichever screen it was last used, often the
other one. The written files are now listed where the user is looking, each with its own Open button;
the folder is one secondary link away.
"""

from __future__ import annotations

import sys
from functools import partial
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from hrflow.i18n import tr
from hrflow.ui.components import button, label
from hrflow.utils.text import isolate

KIND_KEYS = {
    ".xlsx": "files.kind.excel",
    ".csv": "files.kind.csv",
    ".pdf": "files.kind.pdf",
    ".json": "files.kind.json",
}


def open_file(path: str | Path) -> None:
    """Open a file with the program Windows uses for it."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def show_in_folder(path: str | Path) -> None:
    """Show a file (selected) or a folder in Windows Explorer."""
    p = Path(path)
    if sys.platform == "win32":
        QProcess.startDetached("explorer.exe", [f"/select,{p}"] if p.is_file() else [str(p)])
        return
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p if p.is_dir() else p.parent)))


class FileList(QWidget):
    """One row per written file: what it is, its name, and an Open button."""

    def __init__(self, folder: str | Path, names: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.folder = Path(folder)
        self.setProperty("file_list", True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(2)
        self.open_buttons: dict[str, QWidget] = {}
        for name in names:
            path = self.folder / name
            row = QHBoxLayout()
            row.setSpacing(10)
            kind = tr(KIND_KEYS.get(path.suffix.lower(), "files.kind.other"))
            row.addWidget(label(kind, "body"))
            row.addWidget(label(isolate(name), "caption"), 1)
            b = button(tr("files.open"), "link", on_click=partial(open_file, path))
            b.setEnabled(path.is_file())
            b.setProperty("file_open", name)
            self.open_buttons[name] = b
            row.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
            lay.addLayout(row)
        more = QHBoxLayout()
        self.folder_btn = button(
            tr("files.show_in_folder"), "link", on_click=partial(show_in_folder, self.folder)
        )
        self.folder_btn.setEnabled(self.folder.is_dir())
        more.addWidget(self.folder_btn)
        more.addStretch(1)
        lay.addLayout(more)
