"""Run the 10 fixed cases on saved price data (no live API calls).

    python -m eval.run_eval                  # with the output validator
    python -m eval.run_eval --no-validator   # same cases, validator switched off
"""
import json
import sys
import time
from pathlib import Path
from statistics import mean

import httpx
from pydantic_ai import UsageLimits, exceptions  # same UsageLimits import as in run.py
from pydantic_ai.messages import ToolCallPart, ToolReturnPart

from eval.fixtures import fetcher, load_records
from price_agent.agent import Deps, make_agent
from price_agent.tool_log import log_run
from price_agent.windows import cheapest_window

EVAL_DIR = Path(__file__).parent
PAUSE_SECONDS = 10  # Gemini free tier allows about 30 requests per minute
INFRA_ATTEMPTS = 3        # try a case up to 3 times if the provider fails (503, 429 ...)
INFRA_WAIT_SECONDS = 30

# Problems with the model provider, not wrong answers. Looked up by name so it works across versions.
INFRA_ERRORS = tuple(
    getattr(exceptions, name)
    for name in ["ModelHTTPError", "ModelAuthenticationError", "ModelRequestRejectedError", "ModelAPIError"]
    if hasattr(exceptions, name)
)


def build_fetch(case):
    """A fetch_prices replacement that reads fixtures, or simulates a broken API."""
    if case.get("fail") == "connect_error":
        def broken(area, period):
            raise httpx.ConnectError("Price API unreachable (simulated)")
        return broken

    records = {period: load_records(name) for period, name in case["fixtures"].items()}
    if "drop_slot" in case:  # remove one 15 min slot to create a gap
        for period, rows in records.items():
            records[period] = rows[:case["drop_slot"]] + rows[case["drop_slot"] + 1:]
    return fetcher(records)


def run_checks(case, output, messages, fetch):
    """Deterministic checks from cases.json. Returns {check name: passed}."""
    want = case["checks"]
    window = output.window
    text = output.explanation
    results = {}

    if want["window"] == "null":
        results["window is null"] = window is None
    elif want["window"] in ("cheapest", "null_or_cheapest"):
        if window is None:
            results["window given"] = want["window"] == "null_or_cheapest"
        else:
            hours = want.get("hours") or (window.end - window.start).total_seconds() / 3600
            correct = cheapest_window(fetch("DK1", want["period"]), hours)
            results["same start as code"] = window.start == correct.start
            results["same avg as code"] = abs(window.avg_dkk_per_kwh - correct.avg_dkk_per_kwh) < 0.01
            if "avg_below" in want:
                results[f"avg below {want['avg_below']}"] = window.avg_dkk_per_kwh < want["avg_below"]

    for word in want.get("mentions_all", []):
        results[f"mentions {word}"] = word.lower() in text.lower()
    if "mentions_any" in want:
        results[f"mentions one of {want['mentions_any']}"] = any(w.lower() in text.lower() for w in want["mentions_any"])
    for period in want.get("mentions_averages", []):
        avg = mean(p.dkk_per_kwh for p in fetch("DK1", period))
        results[f"quotes {period} avg {avg:.2f}"] = f"{avg:.2f}" in text

    called = [p.tool_name for m in messages for p in m.parts if isinstance(p, ToolCallPart)]
    for tool in want.get("tools_called", []):
        results[f"called {tool}"] = tool in called
    return results


def run_case(agent, case):
    fetch = build_fetch(case)
    row = {"id": case["id"], "question": case["question"], "expected": case["expected"]}
    for attempt in range(1, INFRA_ATTEMPTS + 1):
        start = time.perf_counter()  # runtime of the last attempt only, not the waiting
        try:
            result = agent.run_sync(case["question"], deps=Deps(fetch_prices=fetch),
                                    usage_limits=UsageLimits(request_limit=8))
            break
        except INFRA_ERRORS as error:
            if attempt == INFRA_ATTEMPTS:
                return row | {"status": "infra_error", "error": repr(error), "seconds": time.perf_counter() - start}
            print(f"  provider error, waiting {INFRA_WAIT_SECONDS} s (attempt {attempt}/{INFRA_ATTEMPTS})")
            time.sleep(INFRA_WAIT_SECONDS)
        except Exception as error:  # e.g. retries used up or request limit hit: the agent failed, not the provider
            return row | {"status": "agent_error", "error": repr(error), "seconds": time.perf_counter() - start, "infra_attempts": attempt,}

    seconds = time.perf_counter() - start
    log_run(case["question"], result)
    messages = result.all_messages()
    checks = run_checks(case, result.output, messages, fetch)
    usage = result.usage  # a property in pydantic-ai v2
    return row | {
        "status": "pass" if all(checks.values()) else "fail",
        "answer": result.output.model_dump(mode="json"),
        "checks": checks,
        "tool_results": [{"tool": p.tool_name, "content": str(p.content)}  # evidence for the judge
                         for m in messages for p in m.parts
                         if isinstance(p, ToolReturnPart) and p.tool_name != "final_result"],
        "retries": max(sum(isinstance(p, ToolCallPart) and p.tool_name == "final_result"
                           for m in messages for p in m.parts) - 1, 0),  # extra final answers = retries
        "infra_attempts": attempt,
        "seconds": seconds,
        "requests": getattr(usage, "requests", None),
        "input_tokens": getattr(usage, "input_tokens", None),
        "output_tokens": getattr(usage, "output_tokens", None),
    }


def write_markdown(rows, label, path):
    answered = [r for r in rows if r["status"] in ("pass", "fail")]
    passed = sum(r["status"] == "pass" for r in rows)
    lines = [
        f"# Eval results: {label}",
        "",
        f"Passed {passed}/{len(answered)} answered cases "
        f"({len(rows) - len(answered)} errors). "
        f"Total retries: {sum(r.get('retries', 0) for r in rows)}. "
        f"Average runtime: {mean(r['seconds'] for r in rows):.1f} s.",
        "",
        "| Case | Status | Retries | Seconds | Failed checks |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        failed = [name for name, ok in r.get("checks", {}).items() if not ok]
        lines.append(f"| {r['id']} | {r['status']} | {r.get('retries', '-')} | {r['seconds']:.1f} | {', '.join(failed)} |")

    for r in rows:
        lines += ["", f"## {r['id']}", "", f"**Question:** {r['question']}", "", f"**Expected:** {r['expected']}", ""]
        if "answer" in r:
            lines += [f"**Window:** {r['answer']['window']}", "", f"**Explanation:** {r['answer']['explanation']}", ""]
            lines += [f"- {'PASS' if ok else 'FAIL'}: {name}" for name, ok in r["checks"].items()]
        else:
            lines.append(f"**Error ({r['status']}):** {r['error']}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    use_validator = "--no-validator" not in sys.argv
    label = "with_validator" if use_validator else "without_validator"
    agent = make_agent(use_validator)
    cases = json.loads((EVAL_DIR / "cases.json").read_text(encoding="utf-8-sig"))  # utf-8-sig also accepts a Windows BOM

    rows = []
    for i, case in enumerate(cases):
        if i > 0:
            time.sleep(PAUSE_SECONDS)
        print(f"Running {case['id']} ...", flush=True)
        rows.append(run_case(agent, case))
        print(f"  -> {rows[-1]['status']}")

    (EVAL_DIR / f"results_{label}.json").write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    write_markdown(rows, label, EVAL_DIR / f"results_{label}.md")
    print(f"Saved eval/results_{label}.md and .json")


if __name__ == "__main__":
    main()