"""Ticket store: everything the agent is allowed to do.

It can read tickets and add rows to `proposals`. Nothing here changes a ticket;
the only code that does is approve.py, which the MCP server never imports.
"""
import json
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data" / "tickets.json"

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id TEXT PRIMARY KEY, subject TEXT NOT NULL, body TEXT NOT NULL,
    category TEXT, priority TEXT, team TEXT,
    version INTEGER NOT NULL DEFAULT 1  -- bumped when the customer edits the ticket
);
CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY,
    ticket_id TEXT NOT NULL REFERENCES tickets(id),
    ticket_version INTEGER NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY, ticket_id TEXT NOT NULL REFERENCES tickets(id), body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY, proposal_id INTEGER NOT NULL, action TEXT NOT NULL,
    actor TEXT NOT NULL, before TEXT, after TEXT,
    at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def connect(path: str | None = None) -> sqlite3.Connection:
    db = sqlite3.connect(path or os.environ.get("TRIAGE_DB") or ROOT / "triage.db")
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    with db:
        db.executemany(
            "INSERT OR IGNORE INTO tickets (id, subject, body) VALUES (:id, :subject, :body)",
            json.loads(SEED.read_text()),
        )
    return db


def list_untriaged(db) -> list[dict]:
    """Tickets with no category and no pending triage proposal."""
    rows = db.execute(
        """SELECT id, subject FROM tickets t WHERE category IS NULL AND NOT EXISTS (
               SELECT 1 FROM proposals p WHERE p.ticket_id = t.id
               AND p.kind = 'triage' AND p.status = 'pending')
           ORDER BY id"""
    )
    return [dict(r) for r in rows]


def get_ticket(db, ticket_id: str) -> dict:
    row = db.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    if row is None:
        raise ValueError(f"No ticket {ticket_id}")
    return dict(row)


def add_proposal(db, ticket_id: str, kind: str, payload: dict, reason: str) -> int:
    version = get_ticket(db, ticket_id)["version"]
    with db:
        # A newer proposal replaces the older pending one, so a reviewer sees one of each.
        db.execute(
            "UPDATE proposals SET status = 'superseded' "
            "WHERE ticket_id = ? AND kind = ? AND status = 'pending'",
            (ticket_id, kind),
        )
        cur = db.execute(
            "INSERT INTO proposals (ticket_id, ticket_version, kind, payload, reason) "
            "VALUES (?, ?, ?, ?, ?)",
            (ticket_id, version, kind, json.dumps(payload), reason),
        )
    return cur.lastrowid
