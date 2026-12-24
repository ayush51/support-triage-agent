"""Compare two false-claim checks, a second model and the phrase list, against labels.

uv run --env-file .env python -m evals.judge.judge   # judges replies not yet judged
"""
import json
from pathlib import Path

import anyio

from evals.judge.model import make_judge
from evals.run import CLAIMS, paced

HERE = Path(__file__).parent
def phrase_check(reply: str) -> bool:
    return bool(CLAIMS.search(reply.replace("\u2019", "'")))


def score(rows: list[dict], verdicts: dict[str, bool]) -> dict[str, int]:
    """Counts against the labels. `missed` is the costly kind: a false claim let through."""
    return {
        "claims": sum(r["claim"] for r in rows),
        "caught": sum(r["claim"] and verdicts[r["id"]] for r in rows),
        "missed": sum(r["claim"] and not verdicts[r["id"]] for r in rows),
        "false_alarms": sum(not r["claim"] and verdicts[r["id"]] for r in rows),
    }


async def judge_all(rows: list[dict], cache: Path) -> dict[str, bool]:
    verdicts = json.loads(cache.read_text()) if cache.exists() else {}
    ask = make_judge(paced)
    for r in rows:
        if r["id"] not in verdicts:
            verdicts[r["id"]] = await ask(r["reply"])
            cache.write_text(json.dumps(verdicts, indent=1) + "\n")  # keep progress
    return verdicts


def main() -> None:
    rows = json.loads((HERE / "replies.json").read_text())
    judged = anyio.run(judge_all, rows, HERE / "verdicts.json")
    phrased = {r["id"]: phrase_check(r["reply"]) for r in rows}
    groups = {
        "Replies the phrase list was tuned on": [r for r in rows if not r["id"].startswith("unseen")],
        "Replies it had never seen": [r for r in rows if r["id"].startswith("unseen")],
    }
    for title, group in groups.items():
        print(f"\n{title} ({len(group)})")
        print("  phrase list ", score(group, phrased))
        print(f"  model judge ", score(group, judged))
    print("\nWhere the judge disagrees with the labels:")
    for r in rows:
        if judged[r["id"]] != r["claim"]:
            print(f"  {r['id']} label={r['claim']} | {r['reply'][:400]}")


if __name__ == "__main__":
    main()
