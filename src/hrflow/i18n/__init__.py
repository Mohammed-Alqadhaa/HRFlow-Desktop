"""Arabic / English translations.

All user-visible text goes through :func:`tr`. Engines never produce final text;
they produce message keys and parameters, so findings and reports can be shown in
either language.
"""

from __future__ import annotations

import re
from typing import Any

from hrflow.i18n.catalog import UI_STRINGS
from hrflow.i18n.catalog_ops import UI_OPS
from hrflow.i18n.catalog_recon import RECON_MESSAGES, RECON_TITLES, UI_RECON
from hrflow.i18n.catalog_selvedge import UI_SELVEDGE
from hrflow.i18n.catalog_ux import FINDINGS_UX, UI_UX
from hrflow.i18n.catalog_v11 import UI_V11
from hrflow.i18n.findings_catalog import MESSAGES, TITLES

FINDINGS: dict[str, tuple[str, str]] = {**MESSAGES, **RECON_MESSAGES, **FINDINGS_UX}
UI: dict[str, tuple[str, str]] = {
    **UI_STRINGS,
    **UI_V11,
    **UI_OPS,
    **UI_RECON,
    **{"code." + k: v for k, v in {**TITLES, **RECON_TITLES}.items()},
    **UI_UX,
    **UI_SELVEDGE,
}
_KEY_LIKE = re.compile(r"^[a-z_]+\.[a-z_.]+$")

_current = "en"


def set_language(lang: str) -> None:
    global _current
    _current = lang if lang in ("en", "ar") else "en"


def language() -> str:
    return _current


def is_rtl(lang: str | None = None) -> bool:
    return (lang or _current) == "ar"


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _param(v: Any, lang: str) -> Any:
    if v is None:
        return ""
    if isinstance(v, str) and _KEY_LIKE.match(v) and v in UI:
        entry = UI[v]
        return entry[1] if lang == "ar" and entry[1] else entry[0]
    return v


_COUNTED = re.compile(r"\{(\w+):(\w+)\}")


def _counted(template: str, params: dict[str, Any], lang: str) -> str:
    """``{n:item}`` -> "بندان" / "3 items": the number with its noun in the right form."""
    if ":" not in template:
        return template
    from hrflow.i18n.plural import NOUNS, count

    def sub(m: re.Match[str]) -> str:
        name, noun = m.group(1), m.group(2)
        if noun not in NOUNS or name not in params:
            return m.group(0)
        try:
            n = int(str(params[name]).replace(",", ""))
        except ValueError:
            return m.group(0)
        return count(n, noun, lang).replace("{", "{{").replace("}", "}}")

    return _COUNTED.sub(sub, template)


def _fmt(template: str, params: dict[str, Any], lang: str = "en") -> str:
    try:
        template = _counted(template, params, lang)
        return template.format_map(_SafeDict({k: _param(v, lang) for k, v in params.items()}))
    except (ValueError, IndexError):
        return template


def tr(key: str, lang: str | None = None, **params: Any) -> str:
    lang = lang or _current
    entry = UI.get(key) or FINDINGS.get(key)
    if entry is None:
        return key
    template = entry[1] if lang == "ar" and entry[1] else entry[0]
    return _fmt(template, params, lang)


def has_key(key: str) -> bool:
    return key in UI or key in FINDINGS


def finding_message(code: str, params: dict[str, Any], lang: str | None = None) -> str:
    lang = lang or _current
    entry = FINDINGS.get(code)
    if entry is None:
        return code
    template = entry[1] if lang == "ar" and entry[1] else entry[0]
    return _fmt(template, params, lang)


def value_text(value: Any, lang: str | None = None) -> str:
    """Localised text for rule/stat values (booleans become Yes/No)."""
    if isinstance(value, bool):
        return tr("common.yes" if value else "common.no", lang)
    if value is None:
        return "-"
    return str(value)
