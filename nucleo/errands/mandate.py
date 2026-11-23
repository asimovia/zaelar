"""nucleo/errands/mandate.py — what an errand may SEND, read through the one consent door (V2-805).

An errand answers a third party under a MANDATE he granted with the order that opened it («contacta con X y
organiza…»): `mandate.may` names what it may do (`message`, `schedule`) and `mandate.channels` where. Before V2-805
the wake sent every reply the model wrote without reading either the mandate's `message` grant or his rules, so
«pregúntame antes de mandar un WhatsApp» never reached an errand's WhatsApp, and an errand whose mandate did not
grant messaging sent anyway.

Two halves, kept apart on purpose:

  · **The mandate is a CONSEQUENCE bound** (CRIT-E6): it is the operator's grant for THIS conversation, and a
    reply it does not cover never leaves on a class default — it is held for his word, like `book.may_schedule`
    holds a slot it may not write.
  · **Inside the mandate, the shared rule decides** (`consent.decide_act`, class `messaging.send_new`, the
    thread's channel): the mandate travels as `his_yes`, so the class default adds no question to a conversation
    he ordered, and his standing «ask»/«never» for that channel still stop it — the same answer an email or a
    cluster message gets.

Held = a draft row of the mail card for that conversation (`widgets/mensajeria/drafts.py`), the SAME row his
«send it» resolves by voice, by chat or by the card's own button (`send_draft`, CRIT-C9).
"""
from __future__ import annotations

from loguru import logger

CLASS = "messaging.send_new"

#: THE vocabulary of a grant (V2-857 P0-3): what an errand, a stream or a standing rule may do without asking — one
#: list, declared once with every other event type (`nucleo/events/vocabulary.GRANTS`), which the rule reader asks
#: the model for (`rules/subscriptions`) and every exit reads. A rule's `may: ["reply"]` used to be a word no exit knew
#: (`exit_gate.under_mandate` read `message`), so «when X writes, answer her» asked him at every item and the rule was
#: dead. Each grant: its name, what it lets do, and the older words rows written before the vocabulary was one used.
from nucleo.events.vocabulary import GRANTS as MAY  # noqa: E402
from nucleo.events.vocabulary import grants_of as acts  # noqa: E402,F401 — `may` in THE vocabulary, unknown words dropped


def watch_only(errand: dict) -> bool:
    """Does this errand only WATCH — her answer told to him, nothing sent or booked (`watch._mandate_for`)?"""
    mandate = errand.get("mandate") if isinstance(errand, dict) else None
    return isinstance(mandate, dict) and mandate.get("watch") is True


def covers(errand: dict, platform: str) -> bool:
    """Does the errand's mandate grant a message on this channel? Unreadable → no: a message to a person is not
    the direction to fail open in (the same choice `book.may_schedule` makes for his calendar)."""
    mandate = errand.get("mandate") if isinstance(errand, dict) else None
    if not isinstance(mandate, dict):
        return False
    if "message" not in acts(mandate.get("may")):
        return False
    channels = [str(c).strip().lower() for c in (mandate.get("channels") or []) if str(c).strip()]
    return not channels or str(platform or "").strip().lower() in channels


def verdict(errand: dict, platform: str, chat_id: str = "") -> dict:
    """The one consent rule for this reply. Outside the mandate it is a question, whatever the class default. The
    party is the SUBJECT (V2-857 phase 2): his rule about that one person outranks his rule for the channel."""
    from nucleo import consent
    if not covers(errand, platform):
        return {"verdict": consent.ASK_CONSENT, "why": "el mandato del encargo no cubre este mensaje",
                "level": "sensitive", "needs": [], "candidates": [], "n": 1}
    from widgets import directory as _directory
    return consent.decide_act(CLASS, channel=platform, his_yes=True, subject=_directory.subject_of(platform, chat_id))


def deliver(errand: dict, platform: str, chat_id: str, text: str, party: str, send, tell) -> bool:
    """Send under the mandate when the shared rule says so; otherwise hold it as a draft row (asked) or drop it
    (his «never»), and tell him. `send(...)` and `tell(text)` are the wake's own doors. True = it went out."""
    from connectors import exit as door           # the install's outbound switch: held = kept as a draft, said once
    if door.check("send", door.ERRAND, {"platform": platform}):
        tell(_held_line(errand, party or chat_id, text, hold(platform, chat_id, text, party)))
        return False
    from nucleo import consent
    v = verdict(errand, platform, chat_id)
    if not consent.asks(v):
        return send(errand, platform, chat_id, text, party)
    topic = str(errand.get("objective") or "")[:80]
    if v.get("verdict") == consent.REFUSE:
        tell(f"[SISTEMA] Sobre «{topic}»: {party or 'la otra persona'} espera respuesta y su regla prohíbe mandarla "
             f"por {platform}. No se ha enviado nada. Díselo al operador.")
        return False
    if hold(platform, chat_id, text, party):
        tell(f"[SISTEMA] Sobre «{topic}»: he dejado en borrador la respuesta para {party or chat_id} "
             f"({v.get('why') or 'su regla'}): «{text[:160]}». Pregúntale al operador si la mando.")
    return False


def _held_line(errand: dict, party: str, text: str, kept: bool) -> str:
    """The one line he hears when the install holds an errand's reply, in his language (`errands.reply_held`)."""
    from i18n import langs as _langs
    keep = str(_langs.words("errands.reply_held_kept", default="")).replace("{text}", text[:160]) if kept else ""
    return str(_langs.words("errands.reply_held", default="{party}: nothing was sent (held).{kept}")).replace(
        "{topic}", str(errand.get("objective") or "")[:80]).replace("{party}", party or "?").replace("{kept}", keep)


def hold(platform: str, chat_id: str, text: str, party: str) -> bool:
    """The reply as a draft row of the mail card for this conversation — what his «send it» sends."""
    try:
        from connectors.messaging import store as msgstore
        from widgets.mensajeria import drafts
        db = msgstore.load()
        drafts.write(db, {"platform": platform, "to": chat_id, "chatId": chat_id, "name": party,
                          "contactId": "", "new": True}, text, False)
        msgstore.save(db)
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning(f"errands: could not hold the reply for {chat_id} as a draft ({e!r}) — nothing was sent")
        return False


def reaches(mandate: dict, wid: str, act: str, inner: dict, platform: str) -> bool:
    """Does this message go ONLY to the conversation the mandate is bound to — its `chats` (`platform:chatId`, the
    errand's threads or the stream item's own) or its `parties` (contact ids, or a stream item's sender)? Every
    recipient the call names must be one of them; a recipient it cannot place, or no recipient at all, is not.
    A grant for a channel is never a grant to write to anybody on it: the address is the binding."""
    m = mandate if isinstance(mandate, dict) else {}
    chats = {str(c) for c in (m.get("chats") or []) if str(c).strip()}
    parties = {str(p) for p in (m.get("parties") or []) if str(p).strip()}
    if not (chats or parties):
        return False
    try:
        from nucleo import on_his_behalf as _ob
        from widgets import directory
        who = _ob.who_of(wid, act, inner or {})
    except Exception as e:  # noqa: BLE001 — unread: not placed, so not covered (he is asked)
        logger.debug(f"mandate: the recipients of {wid}:{act} unread ({e!r}) — not covered")
        return False
    if not who:
        return False
    plat = str(platform or "").strip().lower()
    ids = {c.split(":", 1)[1] for c in chats if ":" in c and (not plat or c.split(":", 1)[0].lower() == plat)}

    def _bound(r: str) -> bool:
        return r in ids or r in parties or (directory.subject_id(r, plat) or "\0") in parties
    return all(_bound(str(r)) for r in who)
