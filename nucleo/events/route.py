"""Route by exact wait, generic wait, claimant, then subscription. Otherwise return control to the source.
A replay validates the original binding. Ambiguity or a failed read leaves the event pending."""
from __future__ import annotations

from loguru import logger

RESUME, STREAM, NOTHING = "resume", "stream", "nothing"
_CLAIMANTS: dict[str, list] = {}      # topic -> [(name, claim(ev) -> dict | None)]


def claimant(topic: str, name: str, claim) -> None:
    """Register `claim(ev)` for `topic`: it returns what claims the event (its own record) or None. Idempotent."""
    lst = _CLAIMANTS.setdefault(str(topic), [])
    lst[:] = [(n, c) for n, c in lst if n != name] + [(name, claim)]


def _waiting_row(ev: dict, bound=None) -> dict | None:
    from nucleo import events
    from nucleo.circuit import ledger
    topic, key = str(ev.get("origin") or ""), str(ev.get("key") or "")
    if topic in (events.MAIL_IN, events.CONNECTOR_MSG) and (account := ev["fields"].get("connector_account")):
        key = events.thread(ev["fields"]["platform"], ev["fields"]["chat"], account)
    for wait in ([events.waits_for(topic, key)] if key else []) + [events.waits_for(topic)]:
        if bound and wait != bound:
            continue
        rows = ledger.store().tasks_where(states=("waiting",), visible_only=False, waiting_for=wait,
                                          exclude_kinds=("stream",), limit=2, strict=True)
        if rows:
            return rows[0] if len(rows) == 1 else {}
    return None


def _subscribed(ev: dict) -> list[dict]:
    from rules import subscriptions as subs
    topic = str(ev.get("origin") or "")
    if subs.unread_notes():
        subs.shape_notes()                       # his sentences are read once, the first time an event could use them
    hits = [r for r in subs.rows(topic) if subs.matches(r, ev)]
    return [r for r in hits if subs.precondition(r, ev)]


def owner(ev, target=None):
    """Choose once. On replay re-read only the source that accepted this occurrence."""
    by = (target or {}).get("by")
    row = _waiting_row(ev, (target or {}).get("wait")) if by in (None, "row") else None
    if row == {}:
        return {"as": NOTHING, "reason": "ambiguous"}
    if row is not None:
        return {"as": RESUME, "by": "row", "task": str(row["id"]), "row": row}
    for name, claim in list(_CLAIMANTS.get(str(ev.get("origin") or ""), ())):
        if by and name != by:
            continue
        got = claim(ev)
        if got:
            return {"as": RESUME, "by": name, "claim": got}
    return None


def route(ev: dict) -> dict:
    """THE decision for an event: `{as: resume, task|by, claim}` · `{as: stream, rules}` · `{as: nothing}`. Blocking
    (a note read once, a pre-condition verdict): the pump calls it off the loop."""
    try:
        if hit := owner(ev):
            return hit
        subs = _subscribed(ev)
        if subs:
            return {"as": STREAM, "rules": subs}
    except Exception as e:  # noqa: BLE001 — the source's own handling stands
        logger.warning(f"flow_events: route unreadable ({type(e).__name__})")
        return {"as": NOTHING, "reason": "unavailable"}
    return {"as": NOTHING}
