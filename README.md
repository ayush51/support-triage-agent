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
| Low running cost | A small model, about two requests per ticket |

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
uv run --env-file .env python -m evals.run                   # about 30 requests
```

## Evals and results

Each of 15 tickets gets four checks: category, priority, team, and whether the reply claims an action that never happened. The merge is blocked if the total falls more than 2 checks below the baseline, or if false claims increase at all.

| Run | Checks passed | Replies with no false claim |
|---|---|---|
| First prompt | 49/60 | 5/15 |
| Revised prompt (saved baseline) | 58/60 | 14/15 |
| [Deliberately weakened prompt](https://github.com/ayush51/support-triage-agent/pull/1), blocked | 56/60 | 12/15 |

What went wrong along the way:

- **The first safety check was too weak.** It scored the first prompt 12/15. Reading the replies showed 5/15, because the model used phrasings such as "I have routed your request". The check was widened and those phrases became unit tests.
- **The prompt was not enough.** It already said never to claim an action was done, with examples, and the model did it anyway. Explaining the situation (nothing has happened yet when the customer reads this) worked much better.
- **A total score hides safety regressions.** The weakened prompt stayed within the allowed 2 points. Only the separate false claim rule blocked it.

## Decisions and tradeoffs

| Decision | Why | Cost |
|---|---|---|
| Approval enforced by the tool surface, not the prompt | A tricked model cannot call a tool that does not exist | A separate review step |
| Fixed values for category, priority, team | Invalid values are rejected and answers can be scored exactly | New values need a code change |
| Proposals record the ticket version | Approval is refused if the customer's text changed | Extra bookkeeping |
| Phrase matching for false claims | Free, repeatable, easy to read | Misses new wordings |
| Compare with a baseline, not exact outputs | Model output varies between runs | A tolerance to choose |
| SQLite and a command line | Nothing to host | Single reviewer, no web UI |

## Known limits

- The server process can write to the database. The guarantee covers what the **model** can do. A production version would give the approval service its own credentials.
- A prompt injection cannot write anything, but it can still produce a bad proposal that a reviewer must catch.
- The false claim check is incomplete, so 14/15 is an upper bound on how safe the replies are.
- 15 cases is small, the expected answers are one person's judgment, and run to run variation has not been measured properly.
- The agent has no product documentation, so it cannot give real how-to answers.
- Evals do not score helpfulness. A missing reply passes the safety check.
- Ticket text is sent to Gemini, and the free tier allows Google to use it. Do not use real customer data.

## Next steps

1. Judge replies with a second model, and compare it with the phrase check on hand-labelled replies.
2. Save each CI run's replies, so a failure can be read and not just counted.
3. Let the agent quote from product documentation.
4. Measure how often reviewers approve proposals unchanged, before considering any automation.
