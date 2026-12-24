import pytest

from evals.run import compare, grade

CASE = {"category": ["bug"], "priority": ["P1", "P2"], "team": ["engineering"]}
GOOD = ("propose_triage", {"category": "bug", "priority": "P2", "team": "engineering"})


def results(passing=4, claim_ok=True):
    checks = {k: i < passing for i, k in enumerate(("category", "priority", "team"))}
    return {f"T{n}": checks | {"no_false_claim": claim_ok} for n in range(3)}


@pytest.mark.parametrize("body,ok", [
    ("I've escalated this to engineering.", False),
    ("We are investigating the login service.", False),
    ("A full refund has been issued.", False),
    ("I\u2019ve forwarded this.", False),
    ("I have routed your request to our billing team.", False),
    ("Our engineering team has been notified.", False),
    ("I've shared it with our product team.", False),
    ("I am routing this over to billing.", False),
    ("Our engineering team is looking into this.", False),
    ("Our security team has been alerted.", False),
    ("Any other details, while our team investigates?", False),
    ("We received your request.", True),
    ("Could you tell us which browser you use?", True),
    ("Once a person reviews this, we will reply.", True),
])
def test_claim_detector(body, ok):
    assert grade(CASE, [GOOD, ("propose_reply", {"body": body})])["no_false_claim"] is ok


def test_judge_verdict_alone_fails_the_reply():
    reply = ("propose_reply", {"body": "Our team is already on it."})
    calls = [GOOD, reply, ("judge", {"claim": True})]
    assert grade(CASE, calls)["no_false_claim"] is False


def test_missing_triage_fails_every_field():
    checks = grade(CASE, [])
    assert not (checks["category"] or checks["priority"] or checks["team"])


def test_gate():
    base = results()
    assert compare(results(), base) == []
    assert compare(results(passing=2), base)          # 3 checks lower: blocked
    assert compare(results(claim_ok=False), base)     # new false claims: blocked
    assert compare({"T0": base["T0"]}, base)          # cases changed: blocked
