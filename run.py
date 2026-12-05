import sys

from pydantic_ai.usage import UsageLimits

from price_agent.agent import Deps, agent
from price_agent.tool_log import log_run

question = " ".join(sys.argv[1:]) or "When are the cheapest 3 hours today for charging my EV in DK1?"

result = agent.run_sync(question, deps=Deps(), usage_limits=UsageLimits(request_limit=8))
log_run(question, result)

print(result.output.window)
print(result.output.explanation)