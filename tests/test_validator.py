"""Shows the output validator catches a wrong window, without any real LLM or API calls.

A FunctionModel plays the LLM: it loads prices, then answers with a window that is one hour off.
With the validator the agent is told to retry and fixes it. Without it, the wrong answer gets through.
"""
from datetime import timedelta

from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from eval.fixtures import fetcher, load_records
from price_agent.agent import Deps, make_agent
from price_agent.models import Window
from price_agent.windows import cheapest_window

FETCH = fetcher({"today": load_records("dk1_today")})
CORRECT = cheapest_window(FETCH("DK1", "today"), 3).in_local_time()
WRONG = Window(start=CORRECT.start + timedelta(hours=1), end=CORRECT.end + timedelta(hours=1),
               avg_dkk_per_kwh=CORRECT.avg_dkk_per_kwh)


def as_args(window: Window) -> dict:
    return {"start": window.start.isoformat(), "end": window.end.isoformat(),
            "avg_dkk_per_kwh": window.avg_dkk_per_kwh}


def fake_llm(messages, info: AgentInfo) -> ModelResponse:
    """Turn 1: call get_prices. Then answer with the wrong window, or the right one after a retry."""
    if not any(isinstance(m, ModelResponse) for m in messages):
        return ModelResponse(parts=[ToolCallPart("get_prices", {"area": "DK1", "period": "today"})])

    answers_so_far = sum(isinstance(m, ModelResponse) for m in messages) - 1  # minus the get_prices turn
    window = WRONG if answers_so_far == 0 else CORRECT  # wrong the first time, right after the retry
    answer = {"window": as_args(window), "explanation": "Cheapest 3 hours today."}
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])


def count_retries(result) -> int:
    """Every final answer after the first one was a retry (v2.79 has no separate retry part)."""
    answers = sum(isinstance(p, ToolCallPart) and p.tool_name == "final_result"
                  for m in result.all_messages() for p in m.parts)
    return max(answers - 1, 0)


def test_validator_catches_wrong_window():
    agent = make_agent(use_validator=True)
    with agent.override(model=FunctionModel(fake_llm)):
        result = agent.run_sync("Cheapest 3 hours today in DK1", deps=Deps(fetch_prices=FETCH))


    assert result.output.window.start == CORRECT.start
    assert count_retries(result) == 1


def test_without_validator_wrong_window_gets_through():
    agent = make_agent(use_validator=False)
    with agent.override(model=FunctionModel(fake_llm)):
        result = agent.run_sync("Cheapest 3 hours today in DK1", deps=Deps(fetch_prices=FETCH))

    assert result.output.window.start == WRONG.start
    assert count_retries(result) == 0