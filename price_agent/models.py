from datetime import datetime

from pydantic import BaseModel

from price_agent.config import LOCAL_TZ


def to_local(moment: datetime) -> datetime:
    return moment.astimezone(LOCAL_TZ)


class Price(BaseModel):
    """The price for one 15-minute slot."""
    start: datetime
    dkk_per_kwh: float


class Window(BaseModel):
    """A block of consecutive slots and its average price."""
    start: datetime
    end: datetime
    avg_dkk_per_kwh: float

    def in_local_time(self) -> "Window":
        return self.model_copy(update={"start": to_local(self.start), "end": to_local(self.end)})


class Advice(BaseModel):
    """The agent's final answer."""
    window: Window | None
    explanation: str