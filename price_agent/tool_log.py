import json
from datetime import datetime, timezone
from pathlib import Path

from pydantic_ai.messages import RetryPromptPart, ToolCallPart, ToolReturnPart

LOG_FILE = Path("logs/tool_calls.jsonl")


def log_run(question: str, result, path: Path = LOG_FILE) -> None:
    """Append one line per agent run: the question, every tool call and result, and the answer."""
    events = []
    for message in result.all_messages():
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                events.append({"event": "call", "tool": part.tool_name, "args": part.args_as_dict()})
            elif isinstance(part, ToolReturnPart):
                events.append({"event": "result", "tool": part.tool_name, "content": str(part.content)[:500]})
            elif isinstance(part, RetryPromptPart):
                events.append({"event": "retry", "reason": str(part.content)[:500]})

    record = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "question": question,
        "events": events,
        "answer": result.output.model_dump(mode="json"),
    }
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")