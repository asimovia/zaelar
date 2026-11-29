"""nucleo/circuit/later_card.py — a CARD's face of the tasks for later (V2-955, on V2-953 #6).

A task for later holds a card's act (`widget_data`) whatever the card is. This is what the card sees of it: the row's
name (by what its act declares), the card it belongs to, and the card's own live rows, served with its data
(`widgets/server_api.widget_data` → `_later`); a row kept or ended tells the card to read them again.
"""
from __future__ import annotations

from loguru import logger

from nucleo.circuit import later as _l


def _named(action: str, payload: dict) -> str:
    """A row with no task behind it (his own tap) is named by what its act DECLARES — the facts its question names: to
    whom, by which channel, its first words (`confirm_gate.facts`) — never by the action's id; any card the same way."""
    if action != "widget_data":
        return action
    from nucleo import on_his_behalf as _ob
    wid, act, inner = _ob._resolve(payload or {})
    try:
        from widgets import confirm_gate
        f = confirm_gate.facts(wid, act, inner) or {}
    except Exception as e:  # noqa: BLE001 — unnamed facts: the row keeps the act's own name
        logger.debug(f"later: the facts of {wid}.{act} unreadable ({e!r})")
        f = {}
    bits = [f.get("who") or f.get("item") or "", f"«{f['text']}»" if f.get("text") else ""]
    return " · ".join(b for b in bits if b) or act or action


def card_of(payload) -> str:
    """The card a held `widget_data` act belongs to, or ""."""
    p = payload if isinstance(payload, dict) else {}
    return str(p.get("widget_id") or p.get("id") or "").strip().lower()


def tell_card(action: str, payload) -> None:
    """A task for later of a card was kept or ended: the card's data changes (`_later`, `of_card`), so its open face
    is told to read it again — the same one event a store write sends."""
    wid = card_of(payload) if action == "widget_data" else ""
    if not wid:
        return
    try:
        from voice.observer import emit
        emit("widget", "data", extra={"id": wid, "src": "user"})
    except Exception as e:  # noqa: BLE001 — the row is the truth; the card reads it on its next fetch
        logger.debug(f"later: card {wid} not told ({e!r})")


def of_card(wid: str) -> list[dict]:
    """The live tasks for later whose held act belongs to card `wid` — any card — as its face shows them: the row, when
    (an epoch, drawn in HIS zone by the screen), the act's own payload (the card filters by what it holds open), and
    whether it waits for its time or needs him (with why)."""
    out = []
    for r in __import__("nucleo.circuit.later_fire", fromlist=["x"])._rows(("waiting", "running")):
        art = _l._ts().artifact_get(str(r["id"]), _l.SLOT) or {}
        ret = art.get("retained") or {}
        if ret.get("action") != "widget_data" or card_of(ret.get("payload")) != str(wid or "").lower():
            continue
        waits = r.get("state") == "waiting" and r.get("waiting_for") == _l.TIME
        out.append({"id": str(r["id"]), "title": str(r.get("title") or ""), "at": float(art.get("at") or 0),
                    "action": str((ret.get("payload") or {}).get("action") or ""),
                    "payload": {k: v for k, v in ((ret.get("payload") or {}).get("payload") or {}).items()
                                if not str(k).startswith("_")},
                    "state": "waiting" if waits else "needs_you", "why": "" if waits else str(art.get("why") or r.get("outcome") or "")})
    return sorted(out, key=lambda x: x["at"])
