from price_agent.verify import SLOT
from price_agent.models import Price, Window, to_local

SLOTS_PER_HOUR = 4


def cheapest_window(prices: list[Price], hours: float) -> Window:
    """Find the block of `hours` with the lowest average price."""
    if hours <= 0:
        raise ValueError("Duration must be more than 0 hours.")

    slots = hours * SLOTS_PER_HOUR
    if slots != int(slots):
        raise ValueError("Duration must be a multiple of 15 minutes.")
    slots = int(slots)

    if slots > len(prices):
        raise ValueError(
            f"Duration of {hours} hours is longer than the {len(prices) / SLOTS_PER_HOUR} hours of data."
        )

    def total(first: int) -> float:
        return sum(p.dkk_per_kwh for p in prices[first:first + slots])

    best = min(range(len(prices) - slots + 1), key=total)
    block = prices[best:best + slots]

    return Window(
        start=block[0].start,
        end=block[-1].start + SLOT,
        avg_dkk_per_kwh=total(best) / slots,
    )


def summarize(prices: list[Price]) -> str:
    """One-line description of loaded prices, written for the LLM to read."""
    values = [p.dkk_per_kwh for p in prices]
    first, last = to_local(prices[0].start), to_local(prices[-1].start)
    return (
        f"Loaded {len(values)} slots from {first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M} Danish time. "
        f"Lowest {min(values):.2f}, highest {max(values):.2f}, "
        f"average {sum(values) / len(values):.2f} DKK/kWh."
    )