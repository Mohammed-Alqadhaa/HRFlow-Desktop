"""Arabic texts for Qt's own standard buttons (review finding D-22: "Cancel / OK" in the Arabic screens).

Qt names the standard buttons of message boxes and dialogs itself. The installer leaves out Qt's
translation files, so this small translator answers for those few texts when the interface is Arabic.
"""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QTranslator

CONTEXTS = {"QPlatformTheme", "QDialogButtonBox", "QMessageBox", "QFileDialog", "QWizard"}
ARABIC = {
    "OK": "موافق",
    "&OK": "موافق",
    "Save": "حفظ",
    "&Save": "حفظ",
    "Save All": "حفظ الكل",
    "Open": "فتح",
    "&Open": "فتح",
    "&Yes": "نعم",
    "Yes": "نعم",
    "Yes to &All": "نعم للكل",
    "&No": "لا",
    "No": "لا",
    "N&o to All": "لا للكل",
    "Abort": "إيقاف",
    "Retry": "إعادة المحاولة",
    "Ignore": "تجاهل",
    "Close": "إغلاق",
    "&Close": "إغلاق",
    "Cancel": "إلغاء",
    "&Cancel": "إلغاء",
    "Discard": "تجاهل التغييرات",
    "Don't Save": "عدم الحفظ",
    "Help": "مساعدة",
    "Apply": "تطبيق",
    "Reset": "إعادة تعيين",
    "Restore Defaults": "استعادة الافتراضي",
}


class ArabicStandardTexts(QTranslator):
    def translate(self, context: str, source: str, disambiguation: str | None = None, n: int = -1) -> str:
        if context in CONTEXTS:
            return ARABIC.get(source, "")
        return ""

    def isEmpty(self) -> bool:
        return False


_translator: ArabicStandardTexts | None = None
_installed = False


def apply(lang: str) -> None:
    """Install the Arabic button texts when the interface is Arabic, remove them otherwise.

    Installing or removing a translator makes Qt notify every widget, so it happens only on a change.
    """
    global _translator, _installed
    app = QCoreApplication.instance()
    if app is None:
        return
    want = lang == "ar"
    if want == _installed and (_translator is None or _translator.parent() is app):
        return
    if _translator is None or _translator.parent() is not app:
        _translator = ArabicStandardTexts(app)
        _installed = False
    if want:
        app.installTranslator(_translator)
    else:
        app.removeTranslator(_translator)
    _installed = want
