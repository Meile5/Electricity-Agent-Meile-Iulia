import json
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path

from price_agent.config import LOCAL_TZ
from price_agent.energinet import day_range, fetch_records

OUT = Path("eval/fixtures")
OUT.mkdir(parents=True, exist_ok=True)


def save(name: str, records: list[dict]) -> None:
    (OUT / f"{name}.json").write_text(json.dumps(records, indent=1), encoding="utf-8")
    print(f"{name}: {len(records)} records")


first, _ = day_range("last_7_days")
_, last = day_range("tomorrow")
records = fetch_records("DK1", first, last)  # one request for everything

today = datetime.now(LOCAL_TZ).date()


def days(from_offset: int, to_offset: int) -> list[dict]:
    wanted = {(today + timedelta(days=i)).isoformat() for i in range(from_offset, to_offset)}
    return [r for r in records if r["TimeDK"][:10] in wanted]


save("dk1_today", days(0, 1))
save("dk1_tomorrow", days(1, 2))
save("dk1_last_7_days", days(-7, 0))

# Synthetic negative-price day: today's data with 12:00-14:00 set to -0.15 DKK/kWh
negative = deepcopy(days(0, 1))
for record in negative[48:56]:
    record["DayAheadPriceDKK"] = -150.0
    record["DayAheadPriceEUR"] = -20.0
save("dk1_negative_day", negative)