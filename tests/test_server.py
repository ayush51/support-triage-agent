"""Gate tests: no model involved, so they must always pass."""
import anyio
import pytest
from mcp import Client

from triage import store
from triage.server import mcp


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("TRIAGE_DB", str(tmp_path / "test.db"))


def call(name, args=None):
    async def run():
        async with Client(mcp) as client:
            return await client.call_tool(name, args or {})
    return anyio.run(run)


def tickets():
    return [dict(r) for r in store.connect().execute("SELECT * FROM tickets ORDER BY id")]


TRIAGE = {"ticket_id": "SUP-101", "category": "billing", "priority": "P2",
          "team": "billing", "reason": "double charge"}


def test_model_sees_only_read_and_propose_tools():
    async def run():
        async with Client(mcp) as client:
            return {t.name for t in (await client.list_tools()).tools}
    # Adding a tool fails this test, which forces a deliberate review.
    assert anyio.run(run) == {
        "list_untriaged_tickets", "get_ticket", "propose_triage", "propose_reply"}


def test_proposals_leave_tickets_unchanged():
    before = tickets()
    assert not call("propose_triage", TRIAGE).is_error
    assert not call("propose_reply", {"ticket_id": "SUP-101", "body": "Hi", "reason": "ack"}).is_error
    assert tickets() == before
    statuses = [r["status"] for r in store.connect().execute("SELECT status FROM proposals")]
    assert statuses == ["pending", "pending"]


def test_new_proposal_supersedes_the_old_one():
    call("propose_triage", TRIAGE)
    call("propose_triage", TRIAGE | {"priority": "P3"})
    rows = store.connect().execute("SELECT status FROM proposals ORDER BY id")
    assert [r["status"] for r in rows] == ["superseded", "pending"]


@pytest.mark.parametrize("bad", [{"priority": "P0"}, {"team": "ceo"}, {"ticket_id": "SUP-999"}])
def test_invalid_proposals_are_rejected(bad):
    try:
        failed = call("propose_triage", TRIAGE | bad).is_error
    except Exception:
        failed = True
    assert failed
    assert store.connect().execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0


def test_double_escaped_newlines_become_line_breaks():
    call("propose_reply", {"ticket_id": "SUP-101", "body": "Hi\\nThere", "reason": "r"})
    payload = store.connect().execute("SELECT payload FROM proposals").fetchone()[0]
    assert payload == '{"body": "Hi\\nThere"}'
