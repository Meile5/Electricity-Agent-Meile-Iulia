from datetime import timedelta
from price_agent.models import Price

SLOT = timedelta(minutes=15)


class PricesNotAvailable(Exception):
    """Nothing published for the requested period (e.g. tomorrow before ~13:00)."""


class BadPriceData(Exception):
    """The data came back, but it looks wrong."""


def check_prices(prices: list[Price]) -> None:
    if not prices:
        raise PricesNotAvailable("No prices are published for this period yet.")

    for before, after in zip(prices, prices[1:]):
        if after.start - before.start != SLOT:
            raise BadPriceData(f"Gap or duplicate in timestamps at {after.start}.")

    for price in prices:
        if not -5 < price.dkk_per_kwh < 20:
            raise BadPriceData(f"Implausible price {price.dkk_per_kwh} at {price.start}.")