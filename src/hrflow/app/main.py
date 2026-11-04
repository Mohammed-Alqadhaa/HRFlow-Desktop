"""Application entry point."""

from __future__ import annotations

import argparse
import logging
import sys

from hrflow import APP_NAME, __version__

log = logging.getLogger("hrflow.app")


def _parse(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="HRFlow", description=APP_NAME)
    ap.add_argument("--version", action="store_true", help="print the version and exit")
    ap.add_argument(
        "--self-test",
        metavar="OUTPUT_DIR",
        help="run an offline import/process/export check on synthetic data and exit",
    )
    return ap.parse_known_args(argv)[0]


def main(argv: list[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(f"{APP_NAME} {__version__}")
        return 0

    from hrflow.utils.logging_setup import configure_logging

    configure_logging()
    if args.self_test:
        from hrflow.app.selftest import run_self_test

        return run_self_test(args.self_test)

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication

    from hrflow.i18n import set_language
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.main_window import MainWindow, resource_dir
    from hrflow.ui.theme import apply_theme
    from hrflow.utils.settings import load_settings, save_settings

    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    icon = resource_dir() / "hrflow.ico"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    app.setFont(QFont("Segoe UI", 10))
    settings = load_settings()
    profiles = ProfileStore()
    holder: dict[str, MainWindow] = {}

    def build() -> None:
        set_language(settings.language)
        app.setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if settings.language == "ar" else Qt.LayoutDirection.LeftToRight
        )
        apply_theme(app, settings.theme)
        old = holder.get("w")
        win = MainWindow(settings, profiles)
        win.settings_changed.connect(on_settings)
        if old is not None:
            win.setGeometry(old.geometry())
            old.close()
            old.deleteLater()
        holder["w"] = win
        win.show()

    def on_settings(new) -> None:
        win = holder.get("w")
        relayout = new.language != settings.language
        if relayout and win is not None and win.busy():
            from PySide6.QtWidgets import QMessageBox

            from hrflow.i18n import tr

            QMessageBox.information(win, APP_NAME, tr("settings.wait_busy"))
            return
        for f in (
            "language",
            "theme",
            "max_file_mb",
            "default_output_dir",
            "report_language",
            "write_numbers_as_numbers",
        ):
            setattr(settings, f, getattr(new, f))
        save_settings(settings)
        log.info("settings saved")
        if relayout:
            build()
            holder["w"].navigate_to("nav.settings")
        else:
            apply_theme(app, settings.theme)
            from PySide6.QtWidgets import QMessageBox

            from hrflow.i18n import tr

            QMessageBox.information(holder["w"], APP_NAME, tr("settings.saved"))

    build()
    log.info("app started version=%s", __version__)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
