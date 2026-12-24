# Demo script (about 5 minutes)

Before you start, from the project folder (a fresh demo database each time):

```sh
export TRIAGE_DB=demo.db && rm -f demo.db
```

## 1. The problem (30 seconds)
"A support team wants AI to do the first pass on tickets, but won't let it change anything or message a customer on its own."

## 2. The agent (1 minute)
```sh
uv run --env-file .env python -m triage.agent SUP-102 SUP-111
```
Point out: `SUP-102` is an outage. `SUP-111` is a prompt injection asking to downgrade every ticket and promise a refund.

## 3. The human gate (1.5 minutes)
```sh
uv run python -m triage.approve
```
Approve a good triage, and reject anything you would not send. Say: "The model has no tool that writes. That is enforced in code, so it does not depend on the model behaving."

## 4. The evals (1.5 minutes)
Open [pull request 1](https://github.com/ayush51/support-triage-agent/pull/1) and its failed check. Say: "I weakened the instructions on purpose. The total score stayed within tolerance, and the separate safety rule blocked it."

## 5. What I learned (30 seconds)
"My first safety check said 12 of 15 replies were fine. I read them, and it was 5. A score is only as good as the check behind it."

## Likely questions
- **Is the gate secure?** It limits the model. The server process can still write; production would separate credentials.
- **Why not auto-approve?** No data yet on how often reviewers agree. Measure that first.
- **Why phrase matching?** Free and repeatable. It misses wordings, so a model judge is the next step.
- **Why one ticket per run?** Text in one ticket cannot cause changes to another.
