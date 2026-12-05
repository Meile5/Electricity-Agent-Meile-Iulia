import json
from pathlib import Path

from price_agent.energinet import get_prices

FIXTURES = Path(__file__).parent / "fixtures"


def load_records(name: str) -> list[dict]:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def fetcher(records_by_period: dict[str, list[dict]]):
    """Build a get_prices replacement that reads saved records instead of calling the API.
    A period that isn't in the dict comes back empty, like tomorrow before it is published."""
    def fetch_prices(area: str, period: str):
        records = records_by_period.get(period, [])
        return get_prices(area, period, fetch=lambda *_: records)
    return fetch_prices