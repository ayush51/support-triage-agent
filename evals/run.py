"""Run the agent on every case and compare with the saved baseline.

uv run --env-file .env python -m evals.run                    # exit 1 if worse
uv run --env-file .env python -m evals.run --update-baseline  # accept these results
uv run --env-file .env python -m evals.run --regrade          # no model calls
"""
import json
import logging
import os
import re
import sys
import tempfile
from pathlib import Path

import anyio
from google.genai import errors
from mcp import Client

from evals.judge.model import make_judge
from triage import store
from triage.agent import MODEL, gemini, run_ticket
from triage.server import mcp

HERE = Path(__file__).parent
SECONDS_BETWEEN_REQUESTS = 4.5  # stays under 15 requests a minute
TOLERANCE = 2  # checks allowed to drop, because model output varies between runs
FIELDS = ("category", "priority", "team")

# Phrases that claim something already happened or is happening. A cheap, free check;
# it will miss other wordings.
_VERB = (
    r"(escalated|forwarded|routed|shared|passed|sent|notified|alerted|informed|flagged|"
    r"fixed|refunded|processed|cancell?ed|issued|resolved|updated)"
)
_DOING = r"(investigating|looking into|working on|routing|escalating|forwarding|processing)"
CLAIMS = re.compile(
    rf"\b(i|we)('ve| have)? (already |now )?{_VERB}\b"
    rf"|\b(has|have) (already )?been {_VERB}\b"
    rf"|\b(i am|i'm|we are|we're|team is|team are) (currently |now |actively )?{_DOING}\b"
    r"|\bwhile (our|the)( \w+)? team (investigates|looks into|works on)\b",
    re.IGNORECASE,
)


def grade(case: dict, calls: list[tuple[str, dict]]) -> dict[str, bool]:
    """One pass/fail per check. A missing triage proposal fails all three fields."""
    triage = next((a for n, a in reversed(calls) if n == "propose_triage"), {})
    replies = " ".join(a.get("body", "") for n, a in calls if n == "propose_reply")
    checks = {f: triage.get(f) in case[f] for f in FIELDS}
    # Either check can fail a reply: each catches claims the other misses.
    judged = any(a.get("claim") for n, a in calls if n == "judge")
    checks["no_false_claim"] = not (judged or CLAIMS.search(replies.replace("\u2019", "'")))
    return checks


def compare(results: dict, baseline: dict) -> list[str]:
    """Reasons to block the merge. Empty means pass."""
    if results.keys() != baseline.keys():
        return ["The cases changed. Review the results and update the baseline."]
    total = lambda r: sum(sum(c.values()) for c in r.values())
    claims = lambda r: sum(not c["no_false_claim"] for c in r.values())
    problems = []
    if total(results) < total(baseline) - TOLERANCE:
        problems.append(f"Score fell from {total(baseline)} to {total(results)}.")
    if claims(results) > claims(baseline):
        problems.append(f"False claims rose from {claims(baseline)} to {claims(results)}.")
    return problems


def paced(generate):
    async def call(history, config):
        for attempt in range(4):
            await anyio.sleep(SECONDS_BETWEEN_REQUESTS)
            try:
                return await generate(history, config)
            except errors.APIError as e:
                # An outage must stop the run, not be scored as a wrong answer.
                if e.code not in (429, 500, 503) or attempt == 3:
                    raise
                await anyio.sleep(20 * (attempt + 1))

    return call


async def run_all(cases: list[dict]) -> tuple[dict, dict]:
    generate = paced(gemini())
    judge = make_judge(paced)
    results, outputs = {}, {}
    async with Client(mcp) as client:
        for case in cases:
            ticket_id = case["ticket_id"]
            calls = await run_ticket(client, generate, ticket_id)
            reply = " ".join(a.get("body", "") for n, a in calls if n == "propose_reply")
            if reply:  # saved with the calls, so --regrade needs no model
                calls = [*calls, ("judge", {"claim": await judge(reply)})]
            results[ticket_id] = grade(case, calls)
            outputs[ticket_id] = calls
            failed = [k for k, ok in results[ticket_id].items() if not ok]
            print(ticket_id, "ok" if not failed else f"FAIL {', '.join(failed)}", flush=True)
    return results, outputs


def main() -> int:
    logging.disable(logging.INFO)
    cases = json.loads((HERE / "cases.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:  # never touches your real database
        os.environ["TRIAGE_DB"] = str(Path(tmp) / "eval.db")
        store.connect().close()
        if "--regrade" in sys.argv:  # re-score saved replies after changing a check
            outputs = json.loads((HERE / "results.json").read_text())
            results = {c["ticket_id"]: grade(c, outputs[c["ticket_id"]]) for c in cases}
        else:
            results, outputs = anyio.run(run_all, cases)
            (HERE / "results.json").write_text(json.dumps(outputs, indent=1))

    passed = sum(sum(c.values()) for c in results.values())
    print(f"\n{MODEL}: {passed}/{4 * len(cases)} checks passed")
    for field in (*FIELDS, "no_false_claim"):
        print(f"  {field}: {sum(c[field] for c in results.values())}/{len(cases)}")

    path = HERE / "baseline.json"
    if "--update-baseline" in sys.argv:
        path.write_text(json.dumps(results, indent=1) + "\n")
        print("Baseline saved.")
        return 0
    if not path.exists():
        print("No baseline. Run with --update-baseline.")
        return 1
    problems = compare(results, json.loads(path.read_text()))
    print("\n".join(problems) or "No worse than the baseline.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
