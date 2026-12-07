from dataclasses import dataclass, field
from typing import Callable

import httpx
from pydantic_ai import Agent, ModelRetry, RunContext

from price_agent import energinet
from price_agent.config import build_model
from price_agent.models import Advice, Price, Window
from price_agent.verify import BadPriceData, PricesNotAvailable
from price_agent.windows import cheapest_window, summarize


EXPECTED_ERRORS = (PricesNotAvailable, BadPriceData, ValueError, httpx.HTTPError)

INSTRUCTIONS = """
You help people in Denmark choose when to use electricity.
Call get_prices first, then find_cheapest_window if they want a time slot.
Use only what the tools return, never invent prices or times.
If a tool returns an ERROR, explain it and set window to null.
Prices are spot prices in DKK/kWh, without tariffs, taxes or VAT.
"""


@dataclass
class Deps:
    fetch_prices: Callable[[str, str], list[Price]] = energinet.get_prices  # tests can swap this
    prices: list[Price] = field(default_factory=list)


def get_prices(ctx: RunContext[Deps], area: str, period: str) -> str:
    """Load day-ahead prices. area is DK1 or DK2. period is today, tomorrow or last_7_days."""
    try:
        ctx.deps.prices = ctx.deps.fetch_prices(area, period)
    except EXPECTED_ERRORS as error:
        ctx.deps.prices = []
        return f"ERROR: {error}"
    return summarize(ctx.deps.prices)


def find_cheapest_window(ctx: RunContext[Deps], hours: float) -> Window | str:
    """Find the cheapest block of consecutive hours in the loaded prices."""
    try:
        return cheapest_window(ctx.deps.prices, hours).in_local_time()
    except ValueError as error:
        return f"ERROR: {error}"


def check_against_code(ctx: RunContext[Deps], output: Advice) -> Advice:
    """Recompute the window in code. If the answer differs, make the LLM try again."""
    if output.window is None:
        return output

    hours = (output.window.end - output.window.start).total_seconds() / 3600
    try:
        correct = cheapest_window(ctx.deps.prices, hours)
    except ValueError as error:
        raise ModelRetry(f"That window is not valid: {error}")

    same_time = output.window.start == correct.start
    same_price = abs(output.window.avg_dkk_per_kwh - correct.avg_dkk_per_kwh) < 0.01
    if not (same_time and same_price):
        local = correct.in_local_time()
        raise ModelRetry(f"Wrong window. The cheapest is {local.start:%H:%M}-{local.end:%H:%M} "
                         f"at {local.avg_dkk_per_kwh:.3f} DKK/kWh.")
    return output


def make_agent(use_validator: bool = True) -> Agent:
    """Same agent, with or without the output validator (for the eval comparison)."""
    agent = Agent(build_model(), deps_type=Deps, output_type=Advice, instructions=INSTRUCTIONS,
                  retries=2, tools=[get_prices, find_cheapest_window])
    if use_validator:
        agent.output_validator(check_against_code)
    return agent


agent = make_agent()  # run.py keeps using this