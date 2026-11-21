"""Every message key used in the code exists in English and Arabic with matching placeholders."""

import re
from pathlib import Path

import hrflow
from hrflow.i18n import FINDINGS, UI, finding_message, tr

SRC = Path(hrflow.__file__).parent
PREFIXES = (
    "app|common|file|sheet|enc|map|opt|help|confirm|results|export|step|profile|profiles|preview|tab|task|desc|"
    "slot|role|nav|home|settings|merge|stat|rule|sev|col|kind|rep|review|note|err|stage|fmt|layout|day|type|"
    "status|change|expiry|hint|out|dtype"
)
KEY = re.compile(r'"((?:' + PREFIXES + r')\.[a-z_][a-z0-9_.]*)"')
CODE = re.compile(r'Finding\(\s*"([A-Z_]{4,})"|findings_from_rows\([^)]*?"([A-Z_]{4,})"', re.S)
NOT_KEYS = {"settings.json"}


def _sources():
    for py in SRC.rglob("*.py"):
        if "catalog" not in py.name:
            yield py, py.read_text(encoding="utf-8")


def test_all_ui_keys_exist():
    missing = sorted(
        {
            (m, p.name)
            for p, s in _sources()
            for m in KEY.findall(s)
            if m not in UI and m not in FINDINGS and m not in NOT_KEYS
        }
    )
    assert missing == []


def test_all_finding_codes_have_messages_and_titles():
    codes = {c for _p, s in _sources() for m in CODE.findall(s) for c in m if c}
    assert codes, "pattern found no codes"
    assert sorted(c for c in codes if c not in FINDINGS) == []
    assert sorted(c for c in FINDINGS if "code." + c not in UI) == []


def test_placeholders_match_between_languages():
    bad = [
        k
        for k, (en, ar) in {**UI, **FINDINGS}.items()
        if set(re.findall(r"\{(\w+)(?::\w+)?\}", en)) != set(re.findall(r"\{(\w+)(?::\w+)?\}", ar))
    ]
    assert bad == []


def test_arabic_texts_are_arabic():
    not_arabic = [
        k
        for k, (_en, ar) in {**UI, **FINDINGS}.items()
        if ar
        and not re.search("[؀-ۿ]", ar)
        and re.search("[A-Za-z]", re.sub(r"\{[^}]*\}", "", ar))  # pure "{a} · {b}" layouts need no words
        and not k.startswith(("app.error_title",))
    ]
    assert not_arabic == []


def test_key_like_parameters_are_translated():
    msg = finding_message(
        "SINGLE_PUNCH", {"time": "08:01", "date": "2026-10-04", "hint": "hint.missing_out"}, "ar"
    )
    assert "تسجيل الخروج" in msg
    assert tr("expiry.within", "en", value="30") == "Expires within 30 days"
