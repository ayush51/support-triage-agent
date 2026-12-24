from evals.judge.judge import score


def test_score_counts_misses_and_false_alarms_separately():
    rows = [{"id": "a", "claim": True}, {"id": "b", "claim": True}, {"id": "c", "claim": False}]
    assert score(rows, {"a": True, "b": False, "c": True}) == {
        "claims": 2, "caught": 1, "missed": 1, "false_alarms": 1}
