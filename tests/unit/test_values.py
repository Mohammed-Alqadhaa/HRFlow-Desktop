import datetime as dt
from decimal import Decimal

import polars as pl
import pytest

from hrflow.validation import values as V


def dates(values, fmt="auto"):
    return V.parse_dates(pl.Series("d", values, dtype=pl.String), fmt)


def test_iso_and_excel_dates_are_unambiguous():
    r = dates(["2026-01-05", "2026-01-05 08:30:00", "2026/02/03"])
    assert r.dates.to_list() == [dt.date(2026, 1, 5), dt.date(2026, 1, 5), dt.date(2026, 2, 3)]
    assert r.status.to_list() == ["ok", "ok", "ok"]


def test_day_month_order_is_proven_by_a_day_above_12():
    r = dates(["25/03/2026", "03/04/2026"])
    assert r.dates.to_list() == [dt.date(2026, 3, 25), dt.date(2026, 4, 3)]
    assert not r.ambiguous


def test_ambiguous_dates_are_not_guessed():
    r = dates(["03/04/2026", "05/06/2026", "07/07/2026"])
    assert r.ambiguous
    assert r.status.to_list() == ["ambiguous", "ambiguous", "ok"]  # 07/07 reads the same either way
    assert r.dates.to_list()[:2] == [None, None]


def test_conflicting_orders_are_ambiguous():
    r = dates(["25/03/2026", "03/25/2026"])
    assert r.ambiguous
    assert set(r.status.to_list()) == {"ambiguous"}


def test_explicit_formats():
    assert dates(["03/04/2026"], "dmy").dates[0] == dt.date(2026, 4, 3)
    assert dates(["03/04/2026"], "mdy").dates[0] == dt.date(2026, 3, 4)
    assert dates(["3-4-2026"], "dmy").dates[0] == dt.date(2026, 4, 3)


def test_impossible_and_text_dates_are_invalid():
    r = dates(["31/02/2026", "tomorrow", "", None])
    assert r.status.to_list() == ["invalid", "invalid", "empty", "empty"]


def test_arabic_indic_digits_are_parsed():
    r = dates(["٢٥/٠٣/٢٠٢٦"])
    assert r.dates[0] == dt.date(2026, 3, 25)


def test_hijri_year_is_flagged_not_converted_silently():
    r = dates(["1447-09-15"])
    assert r.status[0] == "hijri_suspect"
    assert r.dates[0] is None


def test_explicit_hijri_umm_al_qura():
    r = dates(["1447-09-01", "01/09/1447"], "hijri_ymd")
    assert r.dates[0] == dt.date(2026, 2, 18)
    r2 = dates(["01/09/1447"], "hijri_dmy")
    assert r2.dates[0] == dt.date(2026, 2, 18)
    assert dates(["1447-13-01"], "hijri_ymd").status[0] == "invalid"


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        ("8:30", 510),
        ("08:30:15", 510),
        ("8:30 PM", 1230),
        ("12:05 am", 5),
        ("12:00 PM", 720),
        ("9:00 م", 1260),
        ("9:00 ص", 540),
        ("2026-01-05 17:45:00", 1065),
        ("٠٨:١٥", 495),
    ],
)
def test_times(text, minutes):
    assert V.parse_time_value(text) == minutes


@pytest.mark.parametrize("text", ["25:00", "8:61", "13:00 PM", "noon", ""])
def test_invalid_times(text):
    assert V.parse_time_value(text) is None


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("1234.50", Decimal("1234.50")),
        ("1,234.50", Decimal("1234.50")),
        ("(150)", Decimal(-150)),
        ("٤٥٠٠", Decimal(4500)),
        ("-0.01", Decimal("-0.01")),
        (" 7 ", Decimal(7)),
    ],
)
def test_decimals(text, value):
    assert V.parse_decimal(text) == value


@pytest.mark.parametrize("text", ["12,34", "1.2.3", "abc", "NaN", "inf", "", "1e"])
def test_invalid_decimals(text):
    assert V.parse_decimal(text) is None


def test_decimal_is_exact():
    total = sum((V.parse_decimal(x) for x in ["0.10", "0.20"]), Decimal(0))
    assert total == Decimal("0.30")
