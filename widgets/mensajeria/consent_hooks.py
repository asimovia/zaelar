#
# consent_hooks.py — the hooks the consent rule and the pending-work reader ask this card (V2-800, V2-799, V2-807):
# the held row an order confirms, the channel that refines a send's class, the rows held for his word, a text that
# belongs on one of them, and what the card sent lately. Each hook never raises.
#
from widgets.messages import held as _held
from widgets.messages import outbound as _outbound
from widgets.messages.shape import load_db


# ── V2-800 · the consent rule's two hooks (`consent_scope` read by `nucleo/acts/act_policy.py`, same shape as the agenda's) ─────────

def held_row(action: str, payload: dict | None = None) -> dict | None:
    """The draft this send would deliver when he has already SEEN it — the row his explicit order confirms."""
    try:
        from nucleo import his_words
        return _held.held_row(str(action or ""), dict(payload or {}), load_db(), his_words.since)
    except Exception as e:  # noqa: BLE001 — an unreadable hook leaves the friction where it was
        _held.logger.info(f"held_row unreadable ({e}) — the send keeps its question")
        return None


def consent_scope(action: str, payload: dict | None = None) -> dict:
    """The CHANNEL refines a send's class (`messaging.send_new@email`), so a rule he gives for one channel («no me
    pidas confirmación para los correos») governs that channel only; `consent.class_policy` falls back to the bare
    class when the channel has no rule of its own. A call whose channel cannot be read keeps the declared class."""
    try:
        p = dict(payload or {})
        if action == "create_group":    # born with a first message or a file it IS a send; bare, its declared class
            plat = str(p.get("platform") or p.get("channel") or "").strip().lower()
            cls = "messaging.send_new" if str(p.get("text") or "").strip() or p.get("files") else "messaging.create_group"
            return {"class": f"{cls}@{plat}" if plat else cls}
        if action == "edit_group":      # a name, a description, a role are undone by the same act; a revoked link is not
            return {"class": "messaging.group_link_revoke"} if p.get("revoke_link") is True else {}
        if action not in ("send_draft", "send_to", "reply", "forward"):
            return {}
        plat = ""
        if action == "send_draft":
            db = load_db()
            k = _held.draft_for(db, str(p.get("contact") or "")) if p.get("contact") else None
            k = str(p["key"]) if str(p.get("key") or "") in (db.get("drafts") or {}) else k
            d = ((db.get("drafts") or {}).get(k) if k else None) or db.get("draft") or {}
            plat = str((d.get("target") or {}).get("platform") or "")
        elif action == "reply" or p.get("sends"):    # V2-965: the channel of the messages it answers or sends
            from .actions.send import reply_parts, send_parts
            parts, refused = reply_parts(load_db(), p) if action == "reply" else send_parts(p)
            plats = {str(t.get("platform") or "") for t, _x in parts} if refused is None else set()
            plat = plats.pop() if len(plats) == 1 else ""
        elif p.get("contact") or p.get("to"):
            t = _outbound.resolve_target({**p, "text": p.get("text") or "-"})
            plat = str(t.get("platform") or "") if t.get("ok") else ""
        return {"class": f"messaging.send_new@{plat}"} if plat else {}
    except Exception as e:  # noqa: BLE001 — the declared class stands
        _held.logger.info(f"consent_scope unreadable ({e}) — the declared class stands")
        return {}


def recipients_of(action: str, payload: dict | None = None) -> list[str]:
    """WHO this act reaches when the call names nobody (V2-847) — read by `on_his_behalf.who_of`, so the send rule
    compares a person with his words instead of seeing «nobody». A `reply` names its messages by id (V2-965, a batch
    several): this answers with each conversation's name — the contact holding it, else the platform's name for it.

    [] when there is nothing to doubt: the call already names someone (the rule reads that), an id resolves to nothing
    (the act refuses on its own), or every reply goes to the conversation OPEN on a visible card — «contéstale que sí»
    answers the person on screen, and naming him again would be friction. A feed is never «on screen enough»: its
    name is returned so the rule asks. Never raises."""
    try:
        p = dict(payload or {})
        if action == "send_to" and p.get("sends"):     # a batch of new sends: each person it resolves to (V2-965)
            from .actions.send import send_parts
            parts, refused = send_parts(p)
            return [] if refused is not None else list(dict.fromkeys(str(t.get("name") or "") for t, _p in parts))
        if action != "reply" or any(str(p.get(k) or "").strip() for k in ("contact", "to", "recipient", "chat")):
            return []
        from .actions.send import reply_parts, who_of
        db = load_db()
        parts, refused = reply_parts(db, p)
        if refused is not None or not parts:
            return []
        from connectors.messaging.ingest import is_feed
        active = db.get("active_chat") or {}
        open_key = (active.get("platform"), str(active.get("chatId") or ""))
        keys = {(str(t.get("platform") or ""), str(t.get("chatId") or "")) for t, _x in parts}
        if keys == {open_key} and not is_feed(open_key[1]):
            from nucleo import truth
            if truth.canvas_state("mensajeria") in ("visible", "maximized"):
                return []
        return list(dict.fromkeys(who_of(db, t) for t, _x in parts))
    except Exception as e:  # noqa: BLE001 — unreadable: the call's own keys stand
        _held.logger.info(f"recipients_of unreadable ({e})")
        return []


def pending_rows() -> list[dict]:
    """What this card holds for his word, for `nucleo/pending_work.py` (V2-799, V2-807): each held draft — to whom
    and what. This row is the one place a held draft reaches the prompt (OPEN); sending it is a task (`send_draft`)."""
    try:
        return [{"id": d["key"], "title": f"{d['platform'] or 'message'} → {d['to']}: {d['subject'] or d['text'][:60]}",
                 "state": "draft waiting for his OK", "at": d["at"]}
                for d in _held.held(load_db()) if d["to"]]
    except Exception as e:  # noqa: BLE001
        _held.logger.info(f"pending_rows unreadable ({e})")
        return []


def claim_text(text: str, title: str = "") -> dict | None:
    """The hook `widgets/text_home.py` asks (V2-807): is this text, about to be written on another card, a
    version of a message held here? Then it belongs on its row (`held.claim`). None when it is not, or unreadable."""
    try:
        return _held.claim(load_db(), str(text or ""), str(title or ""))
    except Exception as e:  # noqa: BLE001 — an unreadable store claims nothing: the text goes where it was sent
        _held.logger.info(f"claim_text unreadable ({e})")
        return None


def recent_facts() -> list[str]:
    """What this card SENT lately (V2-807) and what is still leaving, as the record every turn reads
    (`nucleo/pending_work.fact_lines`): a claim about what left is read from the body as it left."""
    try:
        from . import inbox_read
        return inbox_read.sent_facts()
    except Exception as e:  # noqa: BLE001
        _held.logger.info(f"recent_facts unreadable ({e})")
        return []


def needs_of(action: str, payload: dict | None = None) -> list[str]:
    """The FACTS this act lacks before it can reach anyone — [] when it lacks none (V2-851 F5b). A send that names
    nobody is a missing fact the door asks for itself (ASK_FACT, `outbound.resolve_target`); a gate asking his consent
    for it would put the wrong question. Read-only: an unnamed recipient is answered before the directory is read.
    Never raises."""
    try:
        if action != "send_to":
            return []
        p = dict(payload or {})
        return [str(n) for n in (_outbound.resolve_target({**p, "text": p.get("text") or "-"}).get("needs") or [])]
    except Exception as e:  # noqa: BLE001 — unreadable: nothing is missing, the gate asks as before
        _held.logger.info(f"needs_of unreadable ({e})")
        return []
