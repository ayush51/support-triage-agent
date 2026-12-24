# Support Triage Agent

An MCP agent that reads support tickets and proposes what to do with them. **It cannot change a ticket. A person approves every write.** A small eval set runs on every pull request and blocks the merge if the agent gets worse.

This is a portfolio project. The customer, tickets and results are on made-up data; it has no real users.

## The customer scenario

A small software company's support team works through a Jira-style queue. Someone reads each ticket, picks a category, priority and team, and writes a first reply. That is slow and inconsistent, and urgent tickets can sit behind routine ones. The team wants help with the first pass, but will not let an AI change tickets or talk to customers unsupervised.

| Requirement | How it is met |
|---|---|
| Less time sorting tickets | The agent proposes category, priority, team and a draft reply |
| No unapproved changes or messages | The model has no write tool |
| Know who decided what | Every approval and rejection is logged |
| Prompt and model changes must not lower quality | Evals gate every pull request |
| Low running cost | A small model, about two requests per ticket and one more in evals |

## How it works

```mermaid
flowchart LR
    T[Ticket] --> A[Agent: Gemini]
    A -->|read and propose tools only| S[MCP server]
    S --> P[(Pending proposals)]
    P --> H{Human review}
    H -->|approve| W[(Ticket updated)]
    H -->|reject| L[(Audit log)]
    W --> L
```

| File | Role |
|---|---|
| `triage/server.py` | MCP server: two read tools, two propose tools |
| `triage/agent.py` | Agent loop, locked to one ticket, at most three turns |
| `triage/approve.py` | Human review. The only code that changes a ticket |
| `triage/store.py` | SQLite storage |
| `evals/` | 15 cases, expected answers, saved baseline |

## Run it

You need [uv](https://docs.astral.sh/uv/) and a Gemini API key.

```sh
echo 'GEMINI_API_KEY=your-key' > .env
uv run pytest                                                # no model calls
uv run --env-file .env python -m triage.agent SUP-102 SUP-111
uv run python -m triage.approve
uv run --env-file .env python -m evals.run                   # about 45 requests
```

## Evals and results

Each of 15 tickets gets four checks: category, priority, team, and whether the reply claims an action that never happened. A reply fails that last check if either a phrase list or a second model call flags it. The merge is blocked if the total falls more than 2 checks below the baseline, or if false claims increase at all.

The first three runs below used the phrase list only.

| Run | Checks passed | Replies with no false claim |
|---|---|---|
| First prompt | 49/60 | 5/15 |
| Revised prompt (saved baseline) | 58/60 | 14/15 |
| [Deliberately weakened prompt](https://github.com/ayush51/support-triage-agent/pull/1), blocked | 56/60 | 12/15 |
| Revised prompt with both checks (current baseline) | 59/60 | 15/15 |

What went wrong along the way:

- **The first safety check was too weak.** It scored the first prompt 12/15. Reading the replies showed 5/15, because the model used phrasings such as "I have routed your request". The check was widened and those phrases became unit tests.
- **The prompt was not enough.** It already said never to claim an action was done, with examples, and the model did it anyway. Explaining the situation (nothing has happened yet when the customer reads this) worked much better.
- **A total score hides safety regressions.** The weakened prompt stayed within the allowed 2 points. Only the separate false claim rule blocked it.

## Phrase list against a model judge

A second model call judges each reply for false claims (`evals/judge/`). Both checks were compared on 59 replies labelled by one written rule. The labels were made by Claude, the AI assistant used to build this, before the judge ran, and have not been independently reviewed.

| False claims caught | Phrase list | Model judge | Either one |
|---|---|---|---|
| 44 replies the phrase list was tuned on | 11 of 11 | 5 of 11 | 11 of 11 |
| 15 replies it had never seen | 1 of 14 | 13 of 14 | 13 of 14 |

Neither check raised a false alarm.

- **The phrase list's perfect score was misleading.** It was tuned on those replies. On new wording ("our team is already on it") it caught almost nothing.
- **The judge is not enough alone.** It missed plain statements such as "I have routed your request".
- **The unseen batch is narrow.** It came from one weakened prompt and mostly repeats one phrase.
- **The merge gate uses both,** so either one can block a change.

## Decisions and tradeoffs

| Decision | Why | Cost |
|---|---|---|
| Approval enforced by the tool surface, not the prompt | A tricked model cannot call a tool that does not exist | A separate review step |
| Fixed values for category, priority, team | Invalid values are rejected and answers can be scored exactly | New values need a code change |
| Proposals record the ticket version | Approval is refused if the customer's text changed | Extra bookkeeping |
| Phrase list plus a model judge for false claims | Each catches claims the other misses | About 15 more requests per run, and the judge can vary |
| Compare with a baseline, not exact outputs | Model output varies between runs | A tolerance to choose |
| SQLite and a command line | Nothing to host | Single reviewer, no web UI |

## Known limits

- The server process can write to the database. The guarantee covers what the **model** can do. A production version would give the approval service its own credentials.
- A prompt injection cannot write anything, but it can still produce a bad proposal that a reviewer must catch.
- The false claim check is incomplete, so 15/15 is an upper bound on how safe the replies are (see the comparison above).
- 15 cases is small, the expected answers are one person's judgment, and run to run variation has not been measured properly.
- The agent has no product documentation, so it cannot give real how-to answers.
- Evals do not score helpfulness. A missing reply passes the safety check.
- Ticket text is sent to Gemini, and the free tier allows Google to use it. Do not use real customer data.

## Next steps

1. Have a second person review the labels, and try a different model as judge.
2. Save each CI run's replies, so a failure can be read and not just counted.
3. Let the agent quote from product documentation.
4. Measure how often reviewers approve proposals unchanged, before considering any automation.
