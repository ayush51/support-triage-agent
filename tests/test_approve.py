import pytest

from triage import store
from triage.approve import clean, decide

TRIAGE = {"category": "billing", "priority": "P2", "team": "billing"}


@pytest.fixture
def db(tmp_path):
    return store.connect(str(tmp_path / "test.db"))


def propose(db, kind="triage", payload=TRIAGE):
    return store.add_proposal(db, "SUP-101", kind, payload, "why")


def count(db, table):
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_approve_writes_and_logs(db):
    decide(db, propose(db), True, "tester")
    decide(db, propose(db, "reply", {"body": "Refund is under review."}), True, "tester")
    assert store.get_ticket(db, "SUP-101")["priority"] == "P2"
    assert count(db, "comments") == 1
    assert count(db, "audit") == 2


def test_reject_changes_nothing_but_is_logged(db):
    before = store.get_ticket(db, "SUP-101")
    decide(db, propose(db), False, "tester")
    assert store.get_ticket(db, "SUP-101") == before
    assert count(db, "audit") == 1


def test_cannot_decide_twice(db):
    n = propose(db)
    decide(db, n, False, "tester")
    with pytest.raises(ValueError):
        decide(db, n, True, "tester")
    assert store.get_ticket(db, "SUP-101")["priority"] is None


def test_stale_proposal_is_refused_and_stays_pending(db):
    n = propose(db)
    with db:
        db.execute("UPDATE tickets SET body = 'edited', version = 2 WHERE id = 'SUP-101'")
    with pytest.raises(ValueError):
        decide(db, n, True, "tester")
    assert store.get_ticket(db, "SUP-101")["priority"] is None
    assert db.execute("SELECT status FROM proposals").fetchone()[0] == "pending"
    assert count(db, "audit") == 0


def test_control_characters_are_stripped():
    assert clean("ok\x1b[2Jhidden\r") == "ok[2Jhidden"
