import json
from datetime import date, datetime, time, timedelta, timezone
from time import sleep
import httpx
from opentelemetry.util import re

from price_agent.config import API_URL, LOCAL_TZ, PRICE_AREAS
from price_agent.models import Price
from price_agent.verify import check_prices

PERIODS = {"today": (0, 1), "tomorrow": (1, 2), "last_7_days": (-7, 0)}


def day_range(period: str, today: date | None = None) -> tuple[datetime, datetime]:
    """Start and end (in UTC) of a period, counted from Danish midnight."""
    if period not in PERIODS:
        raise ValueError(f"Unknown period '{period}'. Use one of {list(PERIODS)}.")
    today = today or datetime.now(LOCAL_TZ).date()
    first, last = PERIODS[period]

    def midnight(offset: int) -> datetime:
        day = today + timedelta(days=offset)
        return datetime.combine(day, time.min, tzinfo=LOCAL_TZ).astimezone(timezone.utc)

    return midnight(first), midnight(last)

def fetch_records(area: str, start: datetime, end: datetime) -> list[dict]:
    """Raw call to the API. This is the only function that touches the network."""
    params = {
        "start": start.astimezone(LOCAL_TZ).strftime("%Y-%m-%dT%H:%M"),
        "end": end.astimezone(LOCAL_TZ).strftime("%Y-%m-%dT%H:%M"),
        "filter": json.dumps({"PriceArea": [area]}),
        "sort": "TimeUTC asc",
        "limit": 0,  # 0 means no limit; the API default would cut long periods short
    }
    for attempt in range(5):
        response = httpx.get(API_URL, params=params, timeout=30)
        if response.status_code != 429:
            break
        match = re.search(r"in (\d+) seconds", response.text)
        sleep(min(int(match.group(1)) + 1 if match else 2 ** attempt, 60))
    response.raise_for_status()
    return response.json()["records"]


def parse_records(records: list[dict]) -> list[Price]:
    """Turn raw API rows into Price objects (DKK/MWh becomes DKK/kWh)."""
    return [
        Price(
            start=datetime.fromisoformat(r["TimeUTC"]).replace(tzinfo=timezone.utc),
            dkk_per_kwh=r["DayAheadPriceDKK"] / 1000,
        )
        for r in records
        if r["DayAheadPriceDKK"] is not None
    ]


def get_prices(area: str, period: str, fetch=fetch_records) -> list[Price]:
    if area not in PRICE_AREAS:
        raise ValueError(f"Unknown price area '{area}'. Use one of {sorted(PRICE_AREAS)}.")
    start, end = day_range(period)
    prices = parse_records(fetch(area, start, end))
    check_prices(prices)
    return prices