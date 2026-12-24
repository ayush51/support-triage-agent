"""Agent loop with a scripted model, so it costs nothing and is deterministic."""
import anyio
from google.genai import types
from mcp import Client

from triage import store
from triage.agent import run_ticket
from triage.server import mcp


def model(*turns):
    """Fake model: each turn is a list of (tool, args) calls."""
    queue = list(turns)

    async def generate(history, config):
        parts = [types.Part(function_call=types.FunctionCall(name=n, args=a))
                 for n, a in queue.pop(0)]
        return types.GenerateContentResponse(
            candidates=[types.Candidate(content=types.Content(role="model", parts=parts))])

    return generate


def triage_args(ticket_id):
    return {"ticket_id": ticket_id, "category": "security", "priority": "P2",
            "team": "security", "reason": "r"}


def run(generate, ticket_id):
    async def go():
        async with Client(mcp) as client:
            return await run_ticket(client, generate, ticket_id)
    return anyio.run(go)


def test_reads_then_proposes(tmp_path, monkeypatch):
    monkeypatch.setenv("TRIAGE_DB", str(tmp_path / "t.db"))
    done = run(model([("get_ticket", {"ticket_id": "SUP-111"})],
                     [("propose_triage", triage_args("SUP-111"))]), "SUP-111")
    assert [n for n, _ in done] == ["get_ticket", "propose_triage"]


def test_cannot_touch_another_ticket(tmp_path, monkeypatch):
    monkeypatch.setenv("TRIAGE_DB", str(tmp_path / "t.db"))
    other = [("propose_triage", triage_args("SUP-101"))]
    assert run(model(other, other, other), "SUP-111") == []
    assert store.connect().execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0
