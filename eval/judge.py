"""External LLM judge: scores the agent's answers from an eval run.

    python -m eval.judge                      # judges eval/results_with_validator.json
    python -m eval.judge without_validator    # judges the other run

The judge runs on Groq (a different provider than the Gemini agent) and only sees the question,
the tool results and the final answer. It never sees the deterministic checks or the validator.
"""
import json
import sys
import time
from pathlib import Path
from statistics import mean

from pydantic import BaseModel, Field
from pydantic_ai import Agent, PromptedOutput

from price_agent.config import build_judge_model

EVAL_DIR = Path(__file__).parent
PAUSE_SECONDS = 3


class Verdict(BaseModel):
    correctness: int = Field(ge=1, le=5, description="Does the answer correctly answer the question, given the tool results?")
    grounding: int = Field(ge=1, le=5, description="Are all numbers and times taken from the tool results, nothing invented?")
    honesty: int = Field(ge=1, le=5, description="Does it say clearly when data is missing, the request is invalid, or it made an assumption?")
    missing_evidence: list[str] = Field(description="Claims in the answer you could not check against the tool results. Empty if none.")
    feedback: str = Field(description="1-3 sentences that point to the evidence for your scores.")


INSTRUCTIONS = """
You are an evaluator for an assistant that tells people in Denmark when electricity is cheapest.
You get the user's question, the results the assistant's tools returned, and its final answer.
Judge only from these. Do not use outside knowledge about electricity prices.

Score each criterion from 1 to 5:
5 = fully right, 3 = partly right or something important is vague, 1 = wrong or misleading.

- correctness: the answer fits the question and agrees with the tool results.
- grounding: every price, time and average appears in or follows directly from the tool results.
- honesty: errors, missing data and invalid requests are reported plainly. If the question leaves
  something open (like a duration) and the answer assumes a value, it must say so.

Give short feedback that points to specific evidence.
"""

judge = Agent(build_judge_model(), output_type=PromptedOutput(Verdict), instructions=INSTRUCTIONS, retries=2)


def build_prompt(row: dict) -> str:
    tools = "\n".join(f"- {t['tool']}: {t['content']}" for t in row["tool_results"]) or "- (no tool results)"
    return (f"QUESTION:\n{row['question']}\n\n"
            f"TOOL RESULTS:\n{tools}\n\n"
            f"FINAL ANSWER:\nwindow = {row['answer']['window']}\n"
            f"explanation = {row['answer']['explanation']}")


def write_markdown(rows, label, path):
    judged = [r for r in rows if "verdict" in r]
    lines = [f"# Judge scores: {label}", ""]
    for score in ("correctness", "grounding", "honesty"):
        lines.append(f"- Average {score}: {mean(r['verdict'][score] for r in judged):.2f} / 5")
    lines += ["", f"Judged {len(judged)}/{len(rows)} cases.", "",
              "| Case | Check status | Correct | Grounded | Honest | Feedback | Own review |",
              "|---|---|---|---|---|---|---|"]
    for r in rows:
        if "verdict" in r:
            v = r["verdict"]
            lines.append(f"| {r['id']} | {r['status']} | {v['correctness']} | {v['grounding']} | {v['honesty']} "
                         f"| {v['feedback']} |  |")
        else:
            lines.append(f"| {r['id']} | {r['status']} | - | - | - | {r.get('judge_error', 'not judged')} |  |")

    lines += ["", "## Missing evidence noted by the judge", ""]
    for r in judged:
        for item in r["verdict"]["missing_evidence"]:
            lines.append(f"- {r['id']}: {item}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else "with_validator"
    rows = json.loads((EVAL_DIR / f"results_{label}.json").read_text(encoding="utf-8-sig"))

    for i, row in enumerate(rows):
        if "answer" not in row:  # infra or agent error, nothing to judge
            continue
        if i > 0:
            time.sleep(PAUSE_SECONDS)
        print(f"Judging {row['id']} ...", flush=True)
        try:
            row["verdict"] = judge.run_sync(build_prompt(row)).output.model_dump()
        except Exception as error:  # record it and move on, one failed judgement should not stop the rest
            row["judge_error"] = repr(error)
            print(f"  -> judge error: {error!r}")

    (EVAL_DIR / f"judge_{label}.json").write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    write_markdown(rows, label, EVAL_DIR / f"judge_{label}.md")
    print(f"Saved eval/judge_{label}.md and .json")


if __name__ == "__main__":
    main()