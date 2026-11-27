"""Design tokens and the application style sheet: the approved Selvedge / النسيج design.

The binding reference is the owner-approved interactive prototype ``HRFlow-Selvedge-Studio.html``
(docs/ux/SELVEDGE_IMPLEMENTATION.md). Its values are reproduced here, not reinterpreted:

- six finishes (Selvedge, Obsidian, Sapphire, Amethyst, Emerald, Copper), each dark and light, with
  the prototype's fourteen surface keys (bg, surface, paper, side, text, muted, line, key, sec, iris,
  gold, tint, band, faint);
- the thread colours keep one meaning everywhere: ``sec`` employees, ``iris`` payroll, ``gold``
  attendance, ``key`` exceptions and the one filled action of a screen;
- Georgia / Traditional Arabic for page titles, Segoe UI for reading, Consolas for IDs and file names;
- 4-5 px corners, hairline rules, ledger tables with a tinted header row.

Widgets never hard-code colours: they set semantic properties (``variant="primary"``, ``role="title"``,
``surface="card"``) that the style sheet maps to the active finish, or read tokens by name. The older
token names (``card``, ``accent``, ``text2`` ...) are kept as aliases of the Selvedge keys so every screen
reads from one table.
"""

from __future__ import annotations

import re

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QWidget

# Fixed sizes from the prototype (px).
SIDEBAR_EXPANDED = 224  # .desktop grid column
SIDEBAR_COLLAPSED = 75  # .desktop.fold
CHROME_HEIGHT = 45  # .chrome
CONTENT_MAX = 1620  # .content max-width
DESIGN_PT = 12.0  # sizes below are the prototype's px x 0.75 (16 px body = 12 pt)
BASE_PT = 12.0
READING_WIDTH = 920
INSPECTOR_WIDTH = 320
CONFIG_WIDTH = 330
_user_scale = 1.0  # Settings > Text size (1.0, 1.15, 1.3, 1.5)


def set_text_scale(percent: int) -> None:
    global _user_scale
    _user_scale = max(0.8, min(2.0, (percent or 100) / 100))


def text_factor() -> float:
    """How much larger than the design sizes text is drawn (base size and the user's text size)."""
    return BASE_PT / DESIGN_PT * _user_scale


def pt(size: float) -> float:
    """A design point size, scaled to the current text size."""
    return round(size * text_factor(), 1)


def px(size: float) -> float:
    """A prototype pixel size as a scaled point size (16 px -> 12 pt at 100 %)."""
    return pt(size * 0.75)


def scaled_sheet(css: str) -> str:
    """Scale every ``font-size: Npt`` of a style sheet to the current text size."""
    return re.sub(r"font-size:\s*([0-9.]+)pt", lambda m: f"font-size: {pt(float(m.group(1)))}pt", css)


# ---------------------------------------------------------------------------------------------- finishes
# The prototype's ``finishes`` table, key order: bg surface paper side text muted line key sec iris gold
# tint band faint. Selvedge is the prototype's :root (dark) and :root[data-light] (light).
SURFACE_KEYS = (
    "bg",
    "surface",
    "paper",
    "side",
    "text",
    "muted",
    "line",
    "key",
    "sec",
    "iris",
    "gold",
    "tint",
    "band",
    "faint",
)
FINISHES: dict[str, tuple[str, str, str, str]] = {
    "selvedge": (
        "Selvedge",
        "النسيج",
        "#171719 #201f22 #252428 #171f21 #f2efe7 #b4b2b5 #39383c #f0a67e #93c9bf #bbb4db #d2c18e #3a2d29 #2c2b30 #232427",
        "#f6f2e9 #fbf8f0 #fffdf6 #e6ece6 #292725 #5f5e61 #ccc9c0 #984521 #26695e #635785 #796030 #efdfd2 #e8e6df #f1eee6",
    ),
    "obsidian": (
        "Obsidian",
        "سبج",
        "#101113 #191b1d #232528 #17191b #f4f3ee #b8b9bb #393d40 #e5a381 #9fc9c0 #beb5ce #cec092 #3c2c25 #26282a #1b1d20",
        "#f4f4ef #fbfbf8 #ffffff #e6e7e3 #272a2a #53595a #c9cdcb #854322 #30685d #695a86 #725e30 #ebded5 #e6e8e5 #eceeeb",
    ),
    "sapphire": (
        "Sapphire",
        "ياقوت أزرق",
        "#101924 #172534 #203141 #101f2c #ecf2f5 #acbdca #324659 #f0ae88 #92d4c9 #c0bce8 #dec994 #3a2c2b #243545 #162332",
        "#edf2f5 #f7fafb #ffffff #e0e9ef #1d2c39 #4a6172 #c3d0d8 #90421d #216459 #61528c #745c25 #f2e0d4 #e0e9ef #e6edf2",
    ),
    "amethyst": (
        "Amethyst",
        "جمشت",
        "#1b1820 #251f2c #302a38 #201d28 #f3edf3 #bdb1c2 #44394b #efad89 #9bcac0 #c8b3ec #d9c397 #423029 #332938 #211c26",
        "#f3eff4 #fbf8fc #ffffff #e9e2ed #302837 #655a69 #d3c8d6 #90431f #26665b #6e4f8e #785d28 #f0dfd6 #eae1ed #f0eaf2",
    ),
    "emerald": (
        "Emerald",
        "زمرد",
        "#121c19 #192923 #24342e #10221c #eaf2ea #afc0b5 #35483d #efac85 #91d7bb #c5b9de #dbc58f #3c3026 #263a30 #17241e",
        "#edf3ec #f6faf4 #fcfff9 #dfe9df #203329 #4c6154 #c2d2c2 #934521 #196448 #635586 #735d28 #efe0d2 #dfeadf #e8f0e7",
    ),
    "copper": (
        "Copper",
        "نحاس",
        "#211b18 #2b221d #382f29 #211e1c #f5ece0 #c3b3a6 #4e3e33 #f2a67b #a0cec1 #c9b8dc #dfc48a #463027 #372b24 #27201c",
        "#f6efe5 #fff8ed #fffdf7 #eae1d5 #382a22 #695b50 #d8c8b8 #91401d #28665b #6c557e #785c25 #f0dbcd #eaded1 #f2e9dd",
    ),
}
FINISH_ORDER = tuple(FINISHES)
# :root values the finishes do not override
_ROOT_EXTRA = {
    "dark": {"ink": "#291810", "hdr": "#1e2425", "shadow_c": "#080808"},
    "light": {"ink": "#ffffff", "hdr": "#e8eae3", "shadow_c": "#413a25"},
}


def mix(a: str, b: str, t: float) -> str:
    """CSS ``color-mix(in srgb, a t*100%, b)``."""
    ca, cb = QColor(a), QColor(b)
    r = round(ca.red() * t + cb.red() * (1 - t))
    g = round(ca.green() * t + cb.green() * (1 - t))
    bl = round(ca.blue() * t + cb.blue() * (1 - t))
    return f"#{r:02x}{g:02x}{bl:02x}"


def _lighter(c: str, f: float) -> str:
    q = QColor(c)
    return q.lighter(int(f * 100)).name() if f >= 1 else q.darker(int(100 / f)).name()


def build_tokens(finish_name: str, mode: str) -> dict[str, str]:
    """Every token for one finish and mode: the Selvedge keys, derived keys and the older aliases."""
    entry = FINISHES.get(finish_name, FINISHES["selvedge"])
    vals = (entry[2] if mode == "dark" else entry[3]).split()
    s = dict(zip(SURFACE_KEYS, vals, strict=True))
    s.update(_ROOT_EXTRA[mode])
    s["warn"] = s["key"]
    dark = mode == "dark"
    s["line_hi"] = mix(s["muted"], s["line"], 0.55)
    s["wash"] = mix(s["side"], s["bg"], 0.60)
    s["nav_sel"] = mix(s["sec"], s["side"], 0.08)
    s["key_hover"] = _lighter(s["key"], 1.1) if dark else _lighter(s["key"], 0.9)
    s["key_pressed"] = _lighter(s["key"], 0.92) if dark else _lighter(s["key"], 0.82)
    s["gold_tint"] = mix(s["gold"], s["surface"], 0.12)
    s["sec_tint"] = mix(s["sec"], s["surface"], 0.12)
    s["iris_tint"] = mix(s["iris"], s["surface"], 0.12)
    aliases = {
        # surfaces
        "base": s["bg"],
        "sidebar": s["side"],
        "layer": s["bg"],
        "card": s["surface"],
        "card2": s["surface"],
        "card_hover": s["band"],
        "card_pressed": s["surface"],
        "input": s["surface"],
        "stroke": s["line_hi"],
        "stroke_strong": s["line_hi"],
        "highlight": s["paper"],
        "row_stroke": s["line"],
        "row_hover": s["wash"],
        "row_alt": s["bg"],
        "text2": s["muted"],
        "text3": s["muted"],
        # the one filled action, selection marks and exceptions
        "accent": s["key"],
        "accent_hover": s["key_hover"],
        "accent_pressed": s["key_pressed"],
        "accent_text": s["ink"],
        "accent_tint": s["tint"],
        "accent_fg": s["key"],
        "subtle_hover": s["band"],
        "nav_selected": s["nav_sel"],
        "seg_bg": s["surface"],
        "seg_on": s["band"],
        "chip_on": s["band"],
        "sel": s["tint"],
        "focus": s["key"],
        "disabled_bg": s["faint"],
        "disabled_text": s["muted"],
        # status: discrepancies keep the exception colour, the threads keep their meaning
        "error": s["warn"],
        "error_tint": s["tint"],
        "review": s["gold"],
        "review_tint": s["gold_tint"],
        "amber": s["gold"],
        "warning": s["iris"],
        "warning_tint": s["iris_tint"],
        "info": s["muted"],
        "info_tint": s["faint"],
        "success": s["sec"],
        "success_tint": s["sec_tint"],
        "teal": s["sec"],
        "violet": s["iris"],
        "tooltip": s["paper"],
        "scroll": s["line"],
        "scroll_hover": s["line_hi"],
        "shadow": "#000000" if dark else s["shadow_c"],
        "hue_violet": s["iris"],
        "hue_teal": s["sec"],
        "hue_blue": s["iris"],
        "hue_amber": s["gold"],
        "hue_green": s["sec"],
        "hue_pink": s["key"],
        "hue_orange": s["key"],
    }
    s.update(aliases)
    return s


_finish = "selvedge"
TOKENS: dict[str, dict[str, str]] = {
    "dark": build_tokens(_finish, "dark"),
    "light": build_tokens(_finish, "light"),
}
SEVERITY_TOKEN = {"error": "error", "review": "review", "warning": "warning", "info": "info"}
_current = "dark"


def set_finish(name: str) -> None:
    """Switch the finish; the token table is updated in place so every holder sees the change."""
    global _finish
    _finish = name if name in FINISHES else "selvedge"
    for mode in ("dark", "light"):
        TOKENS[mode].clear()
        TOKENS[mode].update(build_tokens(_finish, mode))


def finish() -> str:
    return _finish


def finish_label(name: str, lang: str) -> str:
    entry = FINISHES.get(name, FINISHES["selvedge"])
    return entry[1] if lang == "ar" else entry[0]


def current() -> str:
    return _current


def color(name: str) -> str:
    return TOKENS[_current][name]


def qcolor(name: str, alpha: int | None = None) -> QColor:
    c = QColor(TOKENS[_current][name] if not name.startswith("#") else name)
    if alpha is not None:
        c.setAlpha(alpha)
    return c


INK = {"accent": "accent_fg"}  # kept for callers that ask for "the accent as text"


def ink(tone: str) -> str:
    """The colour for text or a line icon in ``tone`` on a page or card."""
    if tone.startswith("#"):
        return tone
    return TOKENS[_current].get(INK.get(tone, tone), TOKENS[_current]["text"])


def severity_color(sev: str) -> str:
    return TOKENS[_current].get(SEVERITY_TOKEN.get(sev, sev), TOKENS[_current]["text"])


# ------------------------------------------------------------------------------------------------- fonts
_fonts_loaded = False


def load_bundled_fonts() -> None:
    """Register the fonts shipped with the app (resources/fonts): the fallback where the Windows faces
    the design names are missing. Nothing is downloaded at run time."""
    global _fonts_loaded
    if _fonts_loaded:
        return
    _fonts_loaded = True
    from hrflow.ui.main_window import resource_dir

    folder = resource_dir() / "fonts"
    if folder.is_dir():
        for f in sorted(folder.glob("*.ttf")):
            QFontDatabase.addApplicationFont(str(f))


def _first(families: tuple[str, ...]) -> str:
    load_bundled_fonts()
    have = set(QFontDatabase.families())
    return next((f for f in families if f in have), QFont().defaultFamily())


def ui_font_family(lang: str) -> str:
    """Reading text: Segoe UI Variable Text (Latin) / Segoe UI (Arabic), as in the prototype."""
    if lang == "ar":
        return _first(("Segoe UI", "IBM Plex Sans Arabic", "Tahoma"))
    return _first(("Segoe UI Variable Text", "Segoe UI", "IBM Plex Sans", "Tahoma"))


def ui_font_families(lang: str) -> list[str]:
    """The UI font, then the faces for the other script (an Arabic name in the English UI)."""
    have = set(QFontDatabase.families())
    chain = [ui_font_family(lang)]
    for f in ("Segoe UI", "IBM Plex Sans Arabic", "IBM Plex Sans", "Tahoma"):
        if f in have and f not in chain:
            chain.append(f)
    return chain


def display_family(lang: str) -> str:
    """Page and record titles: Georgia, or Traditional Arabic in the Arabic interface."""
    if lang == "ar":
        return _first(("Traditional Arabic", "Segoe UI", "IBM Plex Sans Arabic"))
    return _first(("Georgia", "Times New Roman", "IBM Plex Sans"))


def display_families(lang: str) -> list[str]:
    have = set(QFontDatabase.families())
    chain = [display_family(lang)]
    for f in ("Georgia", "Traditional Arabic", "Segoe UI"):
        if f in have and f not in chain:
            chain.append(f)
    return chain


def mono_family() -> str:
    """Employee IDs, file names and column names."""
    return _first(("Consolas", "Cascadia Mono", "Courier New"))


def display_font(size_px: float, lang: str | None = None, weight: QFont.Weight | None = None) -> QFont:
    """A Georgia / Traditional Arabic font at a prototype pixel size (scaled with Settings)."""
    if lang is None:
        from hrflow.i18n import language

        lang = language()
    f = QFont(display_family(lang))
    f.setFamilies(display_families(lang))
    f.setPointSizeF(px(size_px * (1.13 if lang == "ar" else 1.0)))
    if weight is not None:
        f.setWeight(weight)
    elif lang == "ar":
        f.setWeight(QFont.Weight.Bold)  # html[dir=rtl] h1: Traditional Arabic 700
    return f


def ui_font(size_px: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    from hrflow.i18n import language

    lang = language()
    f = QFont(ui_font_family(lang))
    f.setFamilies(ui_font_families(lang))
    f.setPointSizeF(px(size_px))
    f.setWeight(weight)
    return f


def mono_font(size_px: float) -> QFont:
    f = QFont(mono_family())
    f.setPointSizeF(px(size_px))
    return f


def _resource(name: str) -> str:
    from hrflow.ui.main_window import resource_dir

    return (resource_dir() / name).as_posix()


def rgba(theme: str, token: str, alpha: float) -> str:
    c = QColor(TOKENS[theme][token])
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {int(alpha * 255)})"


def stylesheet(theme: str, rtl: bool = False) -> str:
    t = TOKENS[theme]
    check = _resource("check-dark.svg" if theme == "dark" else "check.svg")
    chevron = _resource("chevron-down-dark.svg" if theme == "dark" else "chevron-down-light.svg")
    lead = "right" if rtl else "left"
    trail = "left" if rtl else "right"
    lang = "ar" if rtl else "en"
    fonts = {
        "display": ", ".join(f'"{f}"' for f in display_families(lang)),
        "mono": f'"{mono_family()}"',
        "h1": 37.0 if rtl else 31.5,  # h1 clamp(32px,2.8vw,44px) at the reference width; rtl 700
        "h1w": 700 if rtl else 400,
    }
    return scaled_sheet(_sheet(t, theme, check, chevron, lead, trail, fonts))


def _sheet(t: dict[str, str], theme: str, check: str, chevron: str, lead: str, trail: str, f: dict) -> str:
    return f"""
    QMainWindow, QWidget#AppRoot {{ background: {t["bg"]}; }}
    QWidget#Sidebar {{ background: {t["side"]}; border: none; border-{trail}: 1px solid {t["line"]}; }}
    QDialog {{ background: {t["paper"]}; }}
    QWidget#ContentLayer {{ background: {t["bg"]}; border: none; }}
    QWidget#Chrome {{ background: {t["bg"]}; border: none; border-bottom: 1px solid {t["line"]}; }}
    QWidget#TopBar {{ background: transparent; }}
    QWidget#Transparent, QScrollArea > QWidget > QWidget#Transparent {{ background: transparent; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}

    QLabel {{ background: transparent; }}
    QLabel[role="hero"], QLabel[role="display"], QLabel[role="h1"] {{ font-family: {f["display"]};
        font-size: {f["h1"]}pt; font-weight: {f["h1w"]}; }}
    QLabel[role="record"] {{ font-family: {f["display"]}; font-size: {f["h1"]}pt; font-weight: {f["h1w"]}; }}
    QLabel[role="serif"] {{ font-family: {f["display"]}; font-size: 22pt; font-weight: {f["h1w"]}; }}
    QLabel[role="serif_sm"] {{ font-family: {f["display"]}; font-size: 18.75pt; font-weight: {f["h1w"]}; }}
    QLabel[role="title"] {{ font-size: 15pt; font-weight: 600; }}
    QLabel[role="strip"] {{ font-size: 12.75pt; font-weight: 600; }}
    QLabel[role="lead"] {{ font-size: 11.25pt; color: {t["muted"]}; }}
    QLabel[role="say"] {{ font-size: 15pt; }}
    QLabel[role="rowtitle"] {{ font-size: 12pt; font-weight: 600; }}
    QLabel[role="subtitle"] {{ font-size: 12pt; font-weight: 600; }}
    QLabel[role="section"] {{ font-size: 9pt; font-weight: 600; color: {t["muted"]}; }}
    QLabel[role="body"] {{ color: {t["text"]}; }}
    QLabel[role="caption"] {{ color: {t["muted"]}; font-size: 9.75pt; }}
    QLabel[role="small"] {{ color: {t["muted"]}; font-size: 9pt; }}
    QLabel[role="overline"] {{ color: {t["muted"]}; font-size: 9.75pt; }}
    QLabel[role="muted"] {{ color: {t["muted"]}; }}
    QLabel[role="metric"] {{ font-size: 23.25pt; font-weight: 400; }}
    QLabel[role="stat"] {{ font-size: 20pt; font-weight: 400; }}
    QLabel[role="th"] {{ color: {t["muted"]}; font-size: 9pt; font-weight: 600; }}
    QLabel[role="brand"] {{ font-family: {f["display"]}; font-size: 19.5pt; font-weight: 600; }}
    QLabel[role="mono"] {{ font-family: {f["mono"]}; font-size: 9pt; color: {t["muted"]}; }}
    QLabel[role="filecode"] {{ font-family: {f["mono"]}; font-size: 10.5pt; }}
    QLabel[tone="error"], QLabel[tone="warn"], QLabel[tone="key"] {{ color: {t["key"]}; }}
    QLabel[tone="review"], QLabel[tone="gold"], QLabel[tone="amber"] {{ color: {t["gold"]}; }}
    QLabel[tone="warning"], QLabel[tone="iris"] {{ color: {t["iris"]}; }}
    QLabel[tone="success"], QLabel[tone="sec"], QLabel[tone="teal"] {{ color: {t["sec"]}; }}
    QLabel[tone="accent"] {{ color: {t["key"]}; }}
    QLabel[tone="muted"] {{ color: {t["muted"]}; }}

    QFrame[surface="card"] {{ background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 4px; }}
    QFrame[surface="card"][clickable="true"]:hover {{ background: {t["band"]}; }}
    QFrame[surface="flat"] {{ background: transparent; border: none; }}
    QFrame[surface="wash"] {{ background: {t["wash"]}; border: none; border-top: 1px solid {t["line"]};
        border-bottom: 1px solid {t["line"]}; }}
    QFrame[surface="band"] {{ background: {t["wash"]}; border: none; border-top: 1px solid {t["line"]};
        border-bottom: 1px solid {t["line"]}; }}
    QFrame[surface="paper"] {{ background: {t["surface"]}; border: none; }}
    QFrame[surface="decision"] {{ background: {t["surface"]}; border: none; border-{lead}: 2px solid {t["key"]}; }}
    QFrame[surface="profile"] {{ background: {t["wash"]}; border: none; border-top: 2px solid {t["key"]}; }}
    QFrame[surface="inspector"] {{ background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 4px; }}
    QFrame[surface="setup"] {{ background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 4px; }}
    QFrame[surface="group"] {{ background: transparent; border: none; border-top: 1px solid {t["line"]};
        border-bottom: 1px solid {t["line"]}; }}
    QFrame[surface="grouprow"] {{ background: transparent; border: none; border-top: 1px solid {t["line"]}; }}
    QFrame[surface="grouprow"][first="true"] {{ border-top: none; }}
    QFrame[surface="grouprow"][clickable="true"]:hover {{ background: {t["wash"]}; }}
    QFrame[surface="config"] {{ background: transparent; border: none; border-{trail}: 1px solid {t["line"]}; }}
    QFrame[surface="banner"] {{ border-radius: 0; border: none; border-{lead}: 3px solid {t["line_hi"]};
        background: {t["surface"]}; }}
    QFrame[surface="hairrow"] {{ background: transparent; border: none; border-top: 1px solid {t["line"]}; }}
    QFrame[surface="hairrow"][clickable="true"]:hover {{ background: {t["wash"]}; }}
    QFrame[surface="actionbar"] {{ background: {t["bg"]}; border: none; border-top: 1px solid {t["line"]}; }}
    QFrame[surface="choice"] {{ background: transparent; border: none; border-bottom: 1px solid {t["line"]}; }}
    QFrame[surface="choice"]:hover {{ background: {t["band"]}; }}
    QFrame[surface="choice"][on="true"] {{ background: {t["tint"]}; }}
    QFrame[surface="valuecell"] {{ background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 4px; }}
    QFrame[surface="note"] {{ background: {t["surface"]}; border: none; border-{lead}: 2px solid {t["iris"]}; }}
    QFrame[surface="banner"][tone="error"] {{ background: {t["tint"]}; border-{lead}-color: {t["key"]}; }}
    QFrame[surface="banner"][tone="review"] {{ background: {t["gold_tint"]}; border-{lead}-color: {t["gold"]}; }}
    QFrame[surface="banner"][tone="success"] {{ background: {t["sec_tint"]}; border-{lead}-color: {t["sec"]}; }}
    QFrame[surface="banner"][tone="info"] {{ background: {t["surface"]}; border-{lead}-color: {t["line_hi"]}; }}
    QFrame[surface="drop"] {{ background: {t["wash"]}; border: 1px dashed {t["line_hi"]}; border-radius: 4px; }}
    QFrame[surface="drop"]:hover {{ border-color: {t["key"]}; }}
    QFrame[surface="drop"][active="true"] {{ border: 1px solid {t["key"]}; background: {t["tint"]}; }}
    QFrame[surface="divider"] {{ background: {t["line"]}; border: none; }}
    QFrame#Toast {{ background: {t["paper"]}; border: 1px solid {t["sec"]}; border-radius: 4px; }}
    QFrame#Palette {{ background: {t["paper"]}; border: 1px solid {t["line"]}; border-radius: 4px; }}

    QPushButton {{ background: {t["surface"]}; color: {t["text"]}; border: 1px solid {t["line"]};
        border-radius: 5px; padding: 6px 12px; min-height: 18px; }}
    QPushButton:hover {{ background: {t["band"]}; }}
    QPushButton:pressed {{ background: {t["surface"]}; padding-top: 7px; padding-bottom: 5px; }}
    QPushButton:disabled {{ color: {t["muted"]}; background: {t["faint"]}; border-color: {t["line"]}; }}
    QPushButton:focus {{ outline: none; }}
    QPushButton[kbfocus="true"], QToolButton[kbfocus="true"] {{ border: 2px solid {t["key"]}; }}
    QPushButton::menu-indicator {{ subcontrol-origin: padding; subcontrol-position: center {trail};
        image: url({chevron}); width: 11px; height: 11px; }}
    QPushButton[variant="primary"] {{ background: {t["key"]}; color: {t["ink"]}; border: 1px solid transparent;
        font-weight: 600; padding: 8px 14px; min-height: 19px; }}
    QPushButton[variant="primary"]:hover {{ background: {t["key_hover"]}; }}
    QPushButton[variant="primary"]:pressed {{ background: {t["key_pressed"]}; color: {t["ink"]}; }}
    QPushButton[variant="primary"]:disabled {{ background: {t["key"]}; color: {t["ink"]}; }}
    QPushButton[variant="ghost"] {{ background: {t["surface"]}; border: 1px solid {t["line"]}; }}
    QPushButton[variant="ghost"]:hover {{ background: {t["band"]}; }}
    QPushButton[variant="subtle"] {{ background: transparent; border: 1px solid transparent; color: {t["muted"]};
        padding: 5px 10px; }}
    QPushButton[variant="subtle"]:hover {{ background: {t["band"]}; color: {t["text"]}; }}
    QPushButton[variant="subtle"]:checked {{ background: {t["nav_sel"]}; color: {t["text"]}; }}
    QPushButton[variant="link"] {{ background: transparent; border: none; color: {t["sec"]};
        padding: 4px 6px; font-size: 10.5pt; border-radius: 4px; min-height: 0; }}
    QPushButton[variant="link"]:hover {{ background: {t["band"]}; }}
    QPushButton[variant="quiet"] {{ background: transparent; border: none; color: {t["muted"]};
        padding: 5px 0; min-height: 0; }}
    QPushButton[variant="quiet"]:hover {{ color: {t["text"]}; }}
    QPushButton[variant="danger"] {{ color: {t["key"]}; }}
    QPushButton[variant="nav"] {{ background: transparent; border: none; border-radius: 3px;
        padding: 8px 12px; text-align: {lead}; color: {t["muted"]}; }}
    QPushButton[variant="nav"]:hover {{ color: {t["text"]}; background: {t["band"]}; }}
    QPushButton[variant="nav"]:checked {{ color: {t["text"]}; font-weight: 600; background: {t["nav_sel"]}; }}
    QPushButton[variant="chip"], QPushButton[variant="segment"] {{ background: transparent; border: none;
        border-radius: 3px; padding: 5px 10px; min-height: 0; color: {t["muted"]}; font-size: 10.5pt; }}
    QPushButton[variant="chip"]:hover, QPushButton[variant="segment"]:hover {{ background: {t["band"]};
        color: {t["text"]}; }}
    QPushButton[variant="chip"]:checked, QPushButton[variant="segment"]:checked {{ background: {t["band"]};
        color: {t["text"]}; }}
    QFrame[surface="segmented"] {{ background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 6px; }}
    QPushButton[variant="tab"] {{ background: transparent; border: none; border-bottom: 2px solid transparent;
        border-radius: 0; padding: 9px 2px; min-height: 0; color: {t["text"]}; }}
    QPushButton[variant="tab"]:hover {{ background: transparent; color: {t["text"]}; }}
    QPushButton[variant="tab"]:checked {{ border-bottom: 2px solid {t["key"]}; font-weight: 600; }}
    QPushButton[variant="tile"] {{ background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 4px;
        min-height: 40px; padding: 8px 10px; text-align: {lead}; }}
    QPushButton[variant="tile"]:hover {{ background: {t["band"]}; }}
    QPushButton[variant="tile"]:checked {{ border: 2px solid {t["key"]}; background: {t["surface"]}; }}

    QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
        background: {t["surface"]}; color: {t["text"]}; border: 1px solid {t["line_hi"]};
        border-radius: 5px; padding: 6px 12px;
        selection-background-color: {t["key"]}; selection-color: {t["ink"]}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus, QPlainTextEdit:focus {{
        border: 2px solid {t["key"]}; padding: 5px 11px; }}
    QLineEdit[error="true"], QPlainTextEdit[error="true"], QComboBox[error="true"] {{
        border: 2px solid {t["key"]}; padding: 5px 11px; }}
    QFrame[surface="fieldmsg"] {{ background: transparent; border: none; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDateEdit:disabled {{
        color: {t["muted"]}; background: {t["faint"]}; }}
    QComboBox[variant="pill"] {{ background: {t["surface"]}; border: 1px solid {t["line"]};
        border-radius: 5px; padding: 4px 10px; min-height: 18px; color: {t["text"]}; }}
    QFrame[surface="chip"] {{ background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 4px; }}
    QFrame[surface="row"] {{ background: transparent; border: none; border-radius: 3px; }}
    QFrame[surface="row"]:hover {{ background: {t["wash"]}; }}
    QLineEdit[role="search"] {{ padding-{lead}: 30px; }}
    QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({chevron}); width: 12px; height: 12px; }}
    QComboBox QAbstractItemView {{ background: {t["paper"]}; border: 1px solid {t["line"]}; padding: 4px;
        selection-background-color: {t["tint"]}; selection-color: {t["text"]}; outline: none; }}
    QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

    QCheckBox {{ spacing: 9px; background: transparent; }}
    QCheckBox::indicator, QListView::indicator {{ width: 16px; height: 16px; border-radius: 3px;
        border: 1px solid {t["line_hi"]}; background: {t["surface"]}; }}
    QCheckBox::indicator:hover {{ border-color: {t["muted"]}; }}
    QCheckBox::indicator:checked, QListView::indicator:checked {{ background: {t["key"]};
        border-color: {t["key"]}; image: url({check}); }}
    QCheckBox:focus {{ outline: none; }}
    QCheckBox[kbfocus="true"], QRadioButton[kbfocus="true"] {{ border: 2px solid {t["key"]};
        border-radius: 4px; padding: 2px 6px; }}
    QRadioButton {{ spacing: 9px; background: transparent; }}
    QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1px solid {t["line_hi"]};
        background: {t["surface"]}; }}
    QRadioButton::indicator:checked {{ background: {t["key"]}; border: 3px solid {t["surface"]};
        outline: 1px solid {t["key"]}; }}

    QListWidget {{ background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 4px; padding: 3px;
        outline: none; }}
    QListWidget::item {{ padding: 7px 10px; border-radius: 3px; }}
    QListWidget::item:hover {{ background: {t["band"]}; }}
    QListWidget::item:selected {{ background: {t["tint"]}; color: {t["text"]}; }}
    QListWidget[surface="plain"] {{ background: transparent; border: none; }}

    QTableView {{ background: {t["bg"]}; alternate-background-color: {t["bg"]}; border: none;
        gridline-color: transparent; selection-background-color: {t["surface"]}; selection-color: {t["text"]};
        outline: none; }}
    QTableView::item {{ padding: 0 12px; border-bottom: 1px solid {t["line"]}; }}
    QTableView::item:hover {{ background: {t["wash"]}; }}
    QTableView::item:selected {{ background: {t["surface"]}; color: {t["text"]}; }}
    QTableView QTableCornerButton::section {{ background: {t["surface"]}; border: none; }}
    QHeaderView {{ background: {t["surface"]}; }}
    QHeaderView::section {{ background: {t["surface"]}; color: {t["muted"]}; font-weight: 600; font-size: 9pt;
        border: none; border-top: 1px solid {t["line"]}; border-bottom: 1px solid {t["line"]}; padding: 8px 12px; }}
    QHeaderView::section:hover {{ color: {t["text"]}; }}
    QFrame[surface="table"] {{ background: {t["bg"]}; border: none; }}
    QFrame[surface="table"][active="true"] {{ border-top: 2px solid {t["key"]}; }}

    QProgressBar {{ background: {t["line"]}; border: none; border-radius: 0; max-height: 4px;
        min-height: 4px; text-align: center; color: transparent; }}
    QProgressBar::chunk {{ background: {t["sec"]}; border-radius: 0; }}
    QProgressBar[state="done"]::chunk {{ background: {t["sec"]}; }}

    QScrollBar:vertical {{ background: transparent; width: 9px; margin: 3px 2px; }}
    QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 2px 3px; }}
    QScrollBar::handle {{ background: {t["line"]}; border-radius: 3px; min-height: 28px; min-width: 28px; }}
    QScrollBar::handle:hover {{ background: {t["line_hi"]}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

    QSplitter::handle {{ background: transparent; }}
    QSplitter::handle:hover {{ background: {t["line"]}; }}

    QMenu {{ background: {t["paper"]}; border: 1px solid {t["line"]}; border-radius: 4px; padding: 4px; }}
    QMenu::item {{ padding: 7px 24px 7px 10px; border-radius: 3px; }}
    QMenu::item:selected {{ background: {t["band"]}; }}
    QMenu::separator {{ height: 1px; background: {t["line"]}; margin: 4px 6px; }}
    QToolTip {{ background: {t["paper"]}; color: {t["text"]}; border: 1px solid {t["line"]};
        padding: 5px 8px; border-radius: 4px; }}
    QMessageBox QLabel {{ color: {t["text"]}; }}
    QMessageBox {{ background: {t["paper"]}; border-top: 3px solid {t["key"]}; }}
    QMessageBox QLabel#qt_msgbox_label {{ font-size: 17px; font-weight: 600; }}
    QMessageBox QLabel#qt_msgbox_informativelabel {{ color: {t["muted"]}; }}
    QMessageBox QPushButton:default {{ background: {t["key"]}; color: {t["ink"]}; border: 1px solid {t["key"]}; }}
    QDialog#EncodingDialog, QDialog#PreExport {{ background: {t["paper"]}; border-top: 3px solid {t["key"]}; }}
    """


INTERFACE_FONT_CLASSES = (
    "QMenu",
    "QMenuBar",
    "QToolTip",
    "QMessageBox",
    "QAbstractItemView",
    "QListView",
    "QListWidget",
    "QComboBox",
    "QLineEdit",
    "QHeaderView",
)


def apply_theme(app: QApplication, theme: str, lang: str = "en", finish_name: str | None = None) -> None:
    global _current
    if finish_name is not None:
        set_finish(finish_name)
    _current = theme if theme in TOKENS else "dark"
    t = TOKENS[_current]
    pal = QPalette()
    for role, key in (
        (QPalette.ColorRole.Window, "bg"),
        (QPalette.ColorRole.WindowText, "text"),
        (QPalette.ColorRole.Base, "surface"),
        (QPalette.ColorRole.AlternateBase, "bg"),
        (QPalette.ColorRole.Text, "text"),
        (QPalette.ColorRole.Button, "surface"),
        (QPalette.ColorRole.ButtonText, "text"),
        (QPalette.ColorRole.Highlight, "tint"),
        (QPalette.ColorRole.HighlightedText, "text"),
        (QPalette.ColorRole.PlaceholderText, "muted"),
        (QPalette.ColorRole.ToolTipBase, "paper"),
        (QPalette.ColorRole.ToolTipText, "text"),
        (QPalette.ColorRole.Link, "sec"),
    ):
        pal.setColor(role, QColor(t[key]))
    app.setPalette(pal)
    font = QFont(ui_font_family(lang))
    font.setFamilies(ui_font_families(lang))
    font.setPointSizeF(BASE_PT * _user_scale)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    # Windows gives menus, lists, tables and tooltips their own 9 pt system font, which the application
    # font does not replace; every class reads in the interface font.
    for cls in INTERFACE_FONT_CLASSES:
        QApplication.setFont(font, cls)  # type: ignore[arg-type]  # the stubs say bytes; only str works
    data = QFont(font)
    data.setPointSizeF(px(15))  # .ledger td: 15 px
    for cls in ("QTableView", "QTreeView"):
        QApplication.setFont(data, cls)  # type: ignore[arg-type]
    app.setStyleSheet(stylesheet(_current, rtl=lang == "ar"))
    from hrflow.ui import qt_texts  # imported here: it needs a QApplication

    qt_texts.apply(lang)


def set_props(w: QWidget, **props: object) -> QWidget:
    """Set dynamic style properties and re-polish so the style sheet applies."""
    for k, v in props.items():
        w.setProperty(k, v)
    w.style().unpolish(w)
    w.style().polish(w)
    return w
