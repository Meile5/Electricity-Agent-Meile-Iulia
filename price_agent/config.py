import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

load_dotenv()

API_URL = "https://api.energidataservice.dk/dataset/DayAheadPrices"
PRICE_AREAS = {"DK1", "DK2"}
LOCAL_TZ = ZoneInfo("Europe/Copenhagen")


def build_model(name: str | None = None):
    """A Groq model through its OpenAI-compatible endpoint, or a plain model string like Gemini's."""
    name = name or os.environ["LLM_MODEL"]
    if "LLM_BASE_URL" not in os.environ:
        return name

    provider = OpenAIProvider(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["LLM_API_KEY"])
    return OpenAIChatModel(name, provider=provider)

def build_judge_model():
    """The judge runs on Groq, a different provider than the agent, so it isn't grading its own model."""
    provider = OpenAIProvider(base_url="https://api.groq.com/openai/v1", api_key=os.environ["GROQ_API_KEY"])
    return OpenAIChatModel(os.environ.get("JUDGE_MODEL", "openai/gpt-oss-120b"), provider=provider)