from datetime import datetime, timedelta, timezone

import pytest

from price_agent.models import Price
from price_agent.windows import cheapest_window

START = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc)


def make_prices(values: list[float]) -> list[Price]:
    return [
        Price(start=START + timedelta(minutes=15 * i), dkk_per_kwh=v)
        for i, v in enumerate(values)
    ]


def test_finds_cheapest_block():
    # Hour 1 is expensive, hour 2 is cheap, hour 3 is medium
    prices = make_prices([2.0] * 4 + [0.5] * 4 + [1.0] * 4)
    window = cheapest_window(prices, hours=1)
    assert window.start == START + timedelta(hours=1)
    assert window.end == START + timedelta(hours=2)
    assert window.avg_dkk_per_kwh == pytest.approx(0.5)


def test_handles_negative_prices():
    prices = make_prices([1.0] * 4 + [-0.2] * 4)
    window = cheapest_window(prices, hours=1)
    assert window.avg_dkk_per_kwh == pytest.approx(-0.2)


def test_rejects_zero_hours():
    with pytest.raises(ValueError):
        cheapest_window(make_prices([1.0] * 8), hours=0)


def test_rejects_duration_not_multiple_of_15_minutes():
    with pytest.raises(ValueError):
        cheapest_window(make_prices([1.0] * 8), hours=0.1)


def test_rejects_duration_longer_than_data():
    with pytest.raises(ValueError):
        cheapest_window(make_prices([1.0] * 4), hours=2)