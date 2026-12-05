from datetime import date, datetime, timezone

import pytest

from eval.fixtures import fetcher, load_records
from price_agent.energinet import day_range
from price_agent.verify import BadPriceData, PricesNotAvailable


def test_today_fixture_loads():
    prices = fetcher({"today": load_records("dk1_today")})("DK1", "today")
    assert len(prices) == 96


def test_week_fixture_loads():
    prices = fetcher({"last_7_days": load_records("dk1_last_7_days")})("DK1", "last_7_days")
    assert len(prices) == 672


def test_negative_day_has_negative_prices():
    prices = fetcher({"today": load_records("dk1_negative_day")})("DK1", "today")
    assert min(p.dkk_per_kwh for p in prices) < 0


def test_unpublished_period_is_reported():
    with pytest.raises(PricesNotAvailable):
        fetcher({})("DK1", "tomorrow")


def test_gap_in_data_is_caught():
    records = load_records("dk1_today")
    del records[40]  # remove one slot
    with pytest.raises(BadPriceData):
        fetcher({"today": records})("DK1", "today")


def test_unknown_area_is_rejected():
    with pytest.raises(ValueError):
        fetcher({"today": load_records("dk1_today")})("DK3", "today")


def test_day_range_boundaries():
    start, end = day_range("today", today=date(2026, 12, 5))
    assert start == datetime(2026, 12, 4, 23, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 5, 23, 0, tzinfo=timezone.utc)