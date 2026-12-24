"""Human review. This is the only code that changes a ticket.

Run: uv run python -m triage.approve
"""
import getpass
import json

from triage import store


def decide(db, proposal_id: int, approve: bool, actor: str) -> None:
    """Approve or reject one pending proposal, and log it, in a single transaction."""
    with db:
        # Claiming the row first means two reviewers cannot both apply it.
        claimed = db.execute(
            "UPDATE proposals SET status = ? WHERE id = ? AND status = 'pending'",
            ("approved" if approve else "rejected", proposal_id),
        ).rowcount
        if not claimed:
            raise ValueError(f"Proposal {proposal_id} is not pending")
        p = db.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
        before = after = None
        if approve:
            ticket = store.get_ticket(db, p["ticket_id"])
            if ticket["version"] != p["ticket_version"]:
                # Raising rolls back the claim, so the proposal stays pending.
                raise ValueError("The ticket changed after this was proposed. Reject it.")
            payload = json.loads(p["payload"])
            after = p["payload"]
            if p["kind"] == "triage":
                before = json.dumps({k: ticket[k] for k in ("category", "priority", "team")})
                db.execute(
                    "UPDATE tickets SET category = :category, priority = :priority, "
                    "team = :team WHERE id = :id",
                    payload | {"id": ticket["id"]},
                )
            elif p["kind"] == "reply":
                db.execute(
                    "INSERT INTO comments (ticket_id, body) VALUES (?, ?)",
                    (ticket["id"], payload["body"]),
                )
            else:
                raise ValueError(f"Unknown proposal kind {p['kind']}")
        db.execute(
            "INSERT INTO audit (proposal_id, action, actor, before, after) VALUES (?, ?, ?, ?, ?)",
            (proposal_id, "approve" if approve else "reject", actor, before, after),
        )


def clean(text: str) -> str:
    """Strip control characters so ticket or model text can't rewrite the reviewer's screen."""
    return "".join(c for c in text if c.isprintable() or c == "\n")


def main() -> None:
    db = store.connect()
    pending = db.execute("SELECT * FROM proposals WHERE status = 'pending' ORDER BY id").fetchall()
    if not pending:
        print("Nothing to review.")
        return
    for p in pending:
        ticket = store.get_ticket(db, p["ticket_id"])
        print(f"\n--- Proposal {p['id']}: {p['kind']} for {ticket['id']}")
        print(clean(f"Customer wrote: {ticket['subject']}\n  {ticket['body']}"))
        for key, value in json.loads(p["payload"]).items():
            print(clean(f"Suggested {key}: {value}"))
        print(clean(f"AI's reason: {p['reason']}"))
        answer = input("[a]pprove, [r]eject, [s]kip, [q]uit: ").strip().lower()
        if answer == "q":
            break
        if answer in ("a", "r"):
            try:
                decide(db, p["id"], answer == "a", getpass.getuser())
                print("Approved." if answer == "a" else "Rejected.")
            except ValueError as e:
                print(e)
        else:
            print("Skipped.")


if __name__ == "__main__":
    main()
