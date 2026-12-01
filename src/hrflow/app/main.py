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
    ap.add_argument(
        "--classic",
        action="store_true",
        help="start the classic native screens instead of the web screens (same data and settings)",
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

    if not args.classic:  # the web screens (Astra's frontend) unless the classic screens are asked for
        from hrflow.webhost import launch

        reason = launch.unavailable()
        if reason is None:
            return launch.run()
        log.warning("web screens unavailable (%s): starting the classic screens", reason)

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from hrflow.i18n import set_language
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.main_window import MainWindow, carry_window, resource_dir
    from hrflow.ui.theme import apply_theme, set_text_scale, stylesheet
    from hrflow.utils.settings import load_settings, save_settings

    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    icon = resource_dir() / "hrflow.ico"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    settings = load_settings()
    profiles = ProfileStore()
    holder: dict[str, MainWindow] = {}

    def build(page: str | None = None) -> None:
        set_language(settings.language)
        app.setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if settings.language == "ar" else Qt.LayoutDirection.LeftToRight
        )
        # Build the window before the style sheet is applied: one polish pass instead of
        # re-polishing every widget as it is added (roughly halves start-up time).
        set_text_scale(settings.text_scale)
        apply_theme(app, settings.theme, settings.language, settings.finish)  # tokens, palette, font
        app.setStyleSheet("")
        old = holder.get("w")
        win = MainWindow(settings, profiles)
        app.setStyleSheet(stylesheet(settings.theme, rtl=settings.language == "ar"))
        win.settings_changed.connect(on_settings)
        if old is not None:
            carry_window(old, win)  # size, place and maximized state; edges keep working (D-43)
            old.close()
            old.deleteLater()
        holder["w"] = win
        if page:
            win.navigate_to(page)
        win.show()

    def on_settings(new) -> None:
        from PySide6.QtWidgets import QMessageBox

        from hrflow.i18n import tr
        from hrflow.ui import motion

        win = holder.get("w")
        rebuild = (
            new.language != settings.language
            or new.theme != settings.theme
            or new.text_scale != settings.text_scale
            or new.finish != settings.finish
        )
        if rebuild and win is not None and win.busy():
            QMessageBox.information(win, APP_NAME, tr("settings.wait_busy"))
            return
        for f in (
            "language",
            "theme",
            "max_file_mb",
            "default_output_dir",
            "report_language",
            "write_numbers_as_numbers",
            "reduce_motion",
            "keep_history",
            "text_scale",
            "remember_names",
            "finish",
            "motion",
            "stars",
        ):
            setattr(settings, f, getattr(new, f))
        save_settings(settings)
        settings.validate()
        motion.set_mode(settings.motion)
        log.info("settings saved")
        if rebuild:
            build(getattr(win, "current", "") or "nav.settings")  # stay on the same page

    build()
    log.info("app started version=%s", __version__)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
