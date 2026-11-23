"""nucleo/errands/mandate.py — what an errand's mandate GRANTS (V2-805), in the one grant vocabulary.

An errand answers a third party under a MANDATE he granted with the order that opened it («contacta con X y
organiza…»): `mandate.may` names what it may do (`message`, `schedule`) and `mandate.channels` where. The errand's
reply is a worker task that runs under that mandate (`watch._fire_wakes`); its exit door reads it
(`exit_gate.under_mandate` → `covers`), and inside the mandate his standing rules still decide.
"""
from __future__ import annotations

from loguru import logger

#: THE vocabulary of a grant (V2-857 P0-3): what an errand, a stream or a standing rule may do without asking — one
#: list, declared once with every other event type (`nucleo/events/vocabulary.GRANTS`), which the rule reader asks
#: the model for (`rules/subscriptions`) and every exit reads. A rule's `may: ["reply"]` used to be a word no exit knew
#: (`exit_gate.under_mandate` read `message`), so «when X writes, answer her» asked him at every item and the rule was
#: dead. Each grant: its name, what it lets do, and the older words rows written before the vocabulary was one used.
from nucleo.events.vocabulary import GRANTS as MAY  # noqa: E402,F401 — re-exported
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
