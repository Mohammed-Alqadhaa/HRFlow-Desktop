"""User-facing error types. Messages are message keys so the UI can translate them."""

from __future__ import annotations

from typing import Any


class HRFlowError(Exception):
    """Base error carrying a translatable message key and parameters.

    The string form never includes cell values, so these exceptions are safe to log.
    """

    def __init__(self, key: str, **params: Any) -> None:
        super().__init__(key)
        self.key = key
        self.params = params

    def user_message(self, lang: str | None = None) -> str:
        from hrflow.i18n import tr

        return tr(self.key, lang, **self.params)


class FileImportError(HRFlowError):
    pass


class EncodingConfirmationRequired(HRFlowError):
    """A CSV file is not valid UTF-8 and the encoding is ambiguous.

    ``candidates`` maps encoding name -> preview text of the first lines decoded with it.
    The UI asks the user to choose one and re-imports with that explicit encoding.
    """

    def __init__(self, path: str, candidates: dict[str, str], suggested: str | None) -> None:
        super().__init__("err.encoding_ambiguous", file=path)
        self.path = path
        self.candidates = candidates
        self.suggested = suggested


class ConfigError(HRFlowError):
    pass


class UnsafePathError(HRFlowError):
    pass
