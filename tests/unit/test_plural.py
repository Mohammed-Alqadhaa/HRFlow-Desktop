"""Arabic number agreement (review finding D-23)."""

from __future__ import annotations

import pytest

from hrflow.i18n.plural import count


@pytest.mark.parametrize(
    ("n", "text"),
    [
        (1, "بند واحد"),
        (2, "بندان"),
        (3, "3 بنود"),
        (10, "10 بنود"),
        (11, "11 بندًا"),
        (99, "99 بندًا"),
        (100, "100 بند"),
        (103, "103 بنود"),
        (151, "151 بندًا"),
        (0, "0 بند"),
    ],
)
def test_arabic_items(n: int, text: str) -> None:
    assert count(n, "item", "ar") == text


def test_feminine_and_english() -> None:
    assert count(1, "problem", "ar") == "مشكلة واحدة"
    assert count(4, "problem", "ar") == "4 مشكلات"
    assert count(4, "matter", "ar") == "4 أمور"
    assert count(2, "number", "ar") == "رقمان"
    assert count(1, "case", "en") == "1 case"
    assert count(1500, "case", "en") == "1,500 cases"
