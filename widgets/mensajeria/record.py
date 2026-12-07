"""What this card SENT, as entries of his memory (INI-084 step 1): one per order, with WHO it was for.

Declared on the `sends` collection (the store's own outbox list, not its ten-minute view): the entry's time is the
moment it was ordered, its people are the person of the order (`contactId`) and, when the receipt's chat was somebody
else's, that person too (`reached`) — ids, never names — and its line says how it ended, as the outbox row does. A send
happened: its entry lasts after the row leaves the outbox (`lasts`).
"""
from __future__ import annotations

#: How much of the message the line keeps.
TEXT_MAX = 240

_ENDS = {"sent": "sent", "failed": "NOT sent", "queued": "waiting to leave"}


def _line(r: dict) -> str:
    who = str(r.get("name") or "somebody")
    state = str(r.get("state") or "queued")
    if state == "other":
        how = f"it left, but to the chat of {r.get('reachedName') or 'another person'}, not to {who}"
    else:
        how = _ENDS.get(state, state) + (f" ({r['reason']})" if state == "failed" and r.get("reason") else "")
    body = str(r.get("text") or "").strip()
    body = body if len(body) <= TEXT_MAX else body[:TEXT_MAX].rstrip() + "…"
    return f"Message to {who}, {how}" + (f": «{body}»" if body else "")


def entries(rows: list[dict]) -> list[dict]:
    """One entry per order to a person; an order that is not a message to a person (a group, an unsend) has none."""
    return [{"id": str(r["ref"]), "text": _line(r), "meta": {}, "row": r}
            for r in rows if isinstance(r, dict) and r.get("ref") and not r.get("kind")]
