"""The reference-driven refinement (docs/ux/REFERENCE_REFINEMENT.md), pinned where a look became a rule.

A button's icon follows it from primary to plain; accent words stay readable on the dark theme; the
size list reads "300 MB" in Arabic; one case is "1 case"; Today names itself instead of greeting; the
case facts are label / value pairs; figures are shown at once.
"""

from __future__ import annotations

import pytest

from hrflow.i18n import set_language, tr
from hrflow.ui import components, icons, motion, theme

pytestmark = pytest.mark.timeout(120)


def _contrast(a: str, b: str) -> float:
    def lum(h: str) -> float:
        h = h.lstrip("#")
        r, g, bl = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))

        def ch(c: float) -> float:
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

        return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(bl)

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.fixture(autouse=True)
def _reset():
    yield
    set_language("en")


def test_a_buttons_icon_follows_it_from_primary_to_plain(qtbot, monkeypatch) -> None:
    tones: list[str] = []
    real = icons.icon

    def record(name, tone="text2", size=18, active_tone=None, pad=0):
        tones.append(tone)
        return real(name, tone, size, active_tone, pad)

    monkeypatch.setattr(icons, "icon", record)
    b = components.button("Choose file", "primary", "upload")
    qtbot.addWidget(b)
    assert tones[-1] == "accent_text"  # white on the violet button
    components.set_variant(b, "ghost")
    assert b.property("variant") == "ghost"
    assert tones[-1] == "text"  # a white icon left on a plain button vanished in the light theme
    assert b.iconSize().width() == 16 + 2 * components.ICON_GAP  # air between the icon and the words


@pytest.mark.parametrize("name", ["dark", "light"])
def test_words_in_the_accent_stay_readable(name, monkeypatch) -> None:
    monkeypatch.setattr(theme, "_current", name)
    t = theme.TOKENS[name]
    for surface in ("base", "card"):
        assert _contrast(theme.ink("accent"), t[surface]) >= 4.5
        for role in ("text", "text2", "error", "review", "success"):
            assert _contrast(t[role], t[surface]) >= 4.5, (role, surface)
    assert _contrast(t["accent_text"], t["accent"]) >= 4.5  # the main button's words (ink on key)
    assert _contrast(t["stroke"], t["base"]) >= 2.0  # a field's outline can be found


def test_the_file_size_reads_left_to_right_in_arabic(qtbot) -> None:
    from hrflow.ui.pages import SettingsPage
    from hrflow.utils.settings import Settings

    set_language("ar")
    page = SettingsPage(Settings())
    qtbot.addWidget(page)
    text = page.max_mb.currentText()
    assert text.startswith("‎") and text.endswith("‎") and "300 MB" in text


def test_one_case_is_one_case() -> None:
    assert tr("ops.chk.code_counts", n=1, open=1).startswith("1 case ·")
    assert tr("ops.chk.code_counts", n=3, open=1).startswith("3 cases ·")


def test_today_names_itself_and_shows_figures_at_once(qtbot, tmp_path) -> None:
    from hrflow.app.history import History
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.dashboard import Dashboard, KpiCard

    d = Dashboard(History(tmp_path / "h.json"), ProfileStore(tmp_path / "p"))
    qtbot.addWidget(d)
    assert d.title_label.text() == tr("nav.home")
    motion.set_reduce_motion(False)
    try:
        card = KpiCard("x", "X", "review")
        qtbot.addWidget(card)
        card.set_value(1234, "scope")
        assert card.value.text() == "1,234"
    finally:
        motion.set_reduce_motion(True)


def test_facts_are_label_and_value_pairs(qtbot) -> None:
    from PySide6.QtWidgets import QGridLayout, QLabel

    w = components.facts_grid([("Employee", "Omar Saleh · 000102"), ("Reference", "C-1")])
    qtbot.addWidget(w)
    grid = w.layout()
    assert isinstance(grid, QGridLayout) and grid.rowCount() == 2 and grid.columnCount() == 2
    value = grid.itemAtPosition(0, 1).widget()
    assert isinstance(value, QLabel) and value.text() == "Omar Saleh · 000102"
