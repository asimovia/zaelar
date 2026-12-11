"""widgets/messages/outbound/targets.py — WHO a send goes to: the conversation a reply answers, the person a new
message is for (resolved through `widgets/directory.py`, refused when in doubt), and the one message he points at.
"""
from __future__ import annotations

import re
import time

from widgets.messages import thread as _th

from ..words import say as _say
from . import several as _several

def platforms(card=None) -> tuple:
    """The platforms a send may take: the card's, or every platform the store declares (a caller with no card)."""
    from ..card import platforms_of
    return platforms_of(card)


def label(platform: str) -> str:
    """How a platform is named to him: its catalogue label (a brand), or — for one whose name is a common noun, not a
    brand (`abilities.label_is_common_noun`) — that noun in his language, said through the `<platform>_word` key."""
    from .. import abilities
    p = str(platform or "").strip().lower()
    ab = abilities.of(p)
    if ab.get("label_is_common_noun"):
        return _say(f"{p}_word", str(ab["label_is_common_noun"]))
    return str(ab.get("label") or platform or "")


def _address_platform(who: str, card=None) -> str:
    """The platform whose DECLARED address pattern this text is (`abilities.address`): a complete way to reach
    somebody said out loud. '' when it is none — and a shape declared `by_hand_only` is never one here: it is his
    hand's to choose on the screen, not a send's to take from words."""
    from .. import abilities
    for p in platforms(card):
        pat, by_hand_only = abilities.address(p)
        if pat and not by_hand_only and re.match(pat, who):
            return p
    return ""


def to_self(want: str = "", said: str = "") -> dict:
    """The operator himself (V2-965): the address of the account each connector is SIGNED INTO, as it reported it
    with its link state (`platforms[p].own`) — never a contact searched by words. On `want`, that platform's; without
    it, the one platform that reported one. None reported, or several and no channel: a refusal that says which."""
    from .. import shape as _md
    plats = (_md.load_db() or {}).get("platforms") or {}
    own = {p: str(r.get("own")) for p, r in plats.items() if isinstance(r, dict) and r.get("own")}
    if want:
        own = {want: own[want]} if want in own else {}
    if len(own) != 1:
        return {"ok": False, "say": "widgets.messages.refusal_who_to",
                "error": (f"several channels hold his own address ({', '.join(sorted(own))}) — call send_to again "
                          "with `channel`") if own else
                         f"no connected channel{' ' + want if want else ''} has reported its own account address"}
    (p, to), = own.items()
    return {"ok": True, "platform": p, "to": to, "chatId": to, "name": said or to, "contactId": "", "known": True,
            "self": True}


def _directory():
    from widgets import directory
    return directory


# ── ANSWERING a conversation ───────────────────────────────────────────────────────────────────────────
# One direction only, the `views` contract: data.py imports this at the top, and the store-shape helpers these
# need (`_renumber`, `_key`) are read back LAZILY.

def resolve_reply_target(db: dict, mid: str | None = None) -> dict | None:
    """The identity a reply answers (V2-611, V2-965): the message its STABLE id names (`rowid.find` — the pending list,
    the kept conversations, the archive), never a position. With no id and a thread open, it is the conversation
    itself: «the person I'm talking to», not a specific past message. None when nothing is named or found."""
    from .. import rowid
    if mid:
        hit, _no = rowid.find(db, mid)
        if hit is None:
            return None
        if hit.get("in_list"):          # the live row, so the queue drops it from the list once answered
            live = next((it for it in db.get("items", []) if rowid.key(it) == rowid.key(hit)), None)
            return live if live is not None else hit
        return hit
    active = db.get("active_chat")
    if active is None:
        return None
    key = (active.get("platform"), str(active.get("chatId")))
    msgs = [it for it in db.get("items", []) if (it.get("platform"), str(it.get("chatId"))) == key]
    if msgs:
        return msgs[-1]
    # Nothing pending in this thread, but the conversation still has an identity to reply to: answering never
    # requires an unread message (V2-546). `enqueue_reply` reads only platform/chatId/senderId from this shape.
    return {"platform": key[0], "chatId": key[1]}


def _resolve_recipient(who: str, want: str = ""):
    """Resolve a recipient reference to its directory contacts, tolerating the DECORATION the model appends.

    «Name (Telegram @handle)»: the name is the durable part, the parenthetical and trailing clauses are decoration,
    peeled through the ONE shared matcher (`widgets/textmatch.spans`, V2-705). The FIRST span that resolves wins,
    returned verbatim — several contacts are still the answer (the caller asks which), never silently the first.

    V2-854 — the channel the send goes by (`want`) reaches the resolver, so the act filters the candidates first (a
    mail never offers a phone-only contact); passed only to a resolver that takes `platform`."""
    from ... import textmatch
    d = _directory()
    extra = {"platform": want or ""} if _takes_platform(d.resolve) else {}   # "" = any send: the unclassified are out
    for span in textmatch.spans(who):
        hits = d.resolve(span, tolerant=False, **extra)
        if hits:
            return hits
    return []


def _takes_platform(fn) -> bool:
    import inspect
    try:
        return "platform" in inspect.signature(fn).parameters
    except (TypeError, ValueError) as _e:
        __import__("loguru").logger.debug(f"mensajeria: the resolver's signature unreadable, sent without the act filter — {type(_e).__name__}: {_e}")
        return False


def _takes_kw(fn, name: str) -> bool:
    import inspect
    try:
        return name in inspect.signature(fn).parameters
    except (TypeError, ValueError) as e:
        import logging
        logging.getLogger("zaelar.widgets.mensajeria").debug(f"targets: unreadable link stamp: {e!r}")
        return False


def connected_platforms(db: dict | None = None) -> set[str] | None:
    """The platforms whose link is up, as this card's store reflects it (`platforms[p].status`). None when that is
    UNKNOWN: unreadable, or no link is up and some connector has not REPORTED yet — the store's resting value («off»)
    is what a connector that has not spoken looks like, and a guess of «all down» would refuse sends that can leave.
    An empty set is KNOWN: every connector reported its state (`reported`, written with each report) and none is
    connected — an order queued there would wait on a loop that never drains it."""
    try:
        if db is None:
            from .. import shape as _d
            db = _d.load_db()
        plats = (db or {}).get("platforms")
        if not isinstance(plats, dict):
            return None
        known = platforms()
        up = {p for p in known if str((plats.get(p) or {}).get("status") or "") == "connected"}
        if up:
            return up
        return set() if all((plats.get(p) or {}).get("reported") for p in known) else None
    except Exception as e:  # noqa: BLE001 — unknown is not «down»: the usual choice stands
        import logging
        logging.getLogger("zaelar.widgets.mensajeria").debug(f"targets: link state unreadable: {e!r}")
        return None


def alternatives(contact: dict, up: set[str] | None, d=None, *, but: str = "") -> list[str]:
    """The contact's OTHER channels whose link is up — what an offer names. [] when none, or the state is unknown."""
    if not up or not isinstance(contact, dict):
        return []
    d = d or _directory()
    out: list[str] = []
    for ch in d.channels(contact):
        p = str(ch.get("platform") or "").strip().lower()
        if p in up and p != but and p not in out:
            out.append(p)
    return out


def channel_down(name: str, platform: str, alts: list[str]) -> dict:
    """The refusal of a send whose channel is down, with the OFFER of the contact's connected channels (no send)."""
    tail = (_say("channel_offer", " I can write to them on {channels}: tell me if I should send it that way.",
                 channels=", ".join(label(p) for p in alts)) if alts else _say("channel_none", " I have no other channel of theirs connected right now."))
    return {"ok": False, "error": "channel_down", "channel": platform, "offer": list(alts),
            "message": _say("channel_down", "{channel} is not connected right now, so nothing was sent to {name}.",
                            channel=label(platform), name=name) + tail}


def _near_recipient(who: str) -> list[dict]:
    """The contacts only a spelling-tolerant match finds — never written to, named back as a question: «¿te refieres
    a Cryptonite?» costs one turn; the wrong person costs what cannot be taken back."""
    from ... import textmatch
    d = _directory()
    for span in textmatch.spans(who):
        hits = d.near(span)
        if hits:
            return hits
    return []


def _one_mailbox(hits: list[dict], want: str, d) -> list[dict]:
    """Several contacts that all reach the SAME place are one recipient — [the first], read only for its channel: the
    order names the address, never that contact (`resolve_target`) — else [].

    Asking which cannot change where the mail goes. Two contacts with DIFFERENT channels stay an ambiguity."""
    keys = set()
    for c in hits:
        ch = d.channel_for(c, want)
        if not ch:
            return []
        keys.add((str(ch.get("platform") or ""), str(ch.get("handle") or ch.get("chatId") or "").strip().lower()))
    return [hits[0]] if len(keys) == 1 else []


def _apart(c: dict, d) -> str:
    """What tells this person apart from a namesake, for the question: the channel he talks to them on and how long
    ago, else the city. Facts of the directory, never a label read aloud as a relation."""
    seen = [ch for ch in d.channels(c) if float(ch.get("last_seen") or 0) > 0]
    if seen:
        ch = max(seen, key=lambda x: float(x.get("last_seen") or 0))
        days = int((time.time() - float(ch["last_seen"])) // 86400)
        return f"{label(str(ch.get('platform')))}, " + ("hoy" if days < 1 else "ayer" if days == 1 else f"hace {days} días")
    return str(c.get("city") or "")


class _ReadOnly:
    """The directory as an act that only LOOKS someone up reads it (`resolve_target(sending=False)`: opening a
    conversation): everything it answers, and the send flow's «who did you mean?» note is NOT left — his next words
    must never answer a send that nobody ordered."""

    def __getattr__(self, name):
        return (lambda *a, **k: None) if name == "asked" else getattr(_directory(), name)


def resolve_target(payload: dict | None = None, card=None, *, sending: bool = True) -> dict:
    """WHO this is going to and HOW. Returns `{"ok": True, ...}` with the target, or `{"ok": False, "error"}`
    carrying a sentence that says what is missing — never a guess, never the first of several matches."""
    payload = payload or {}
    text = str(payload.get("text") or "").strip()
    who = str(payload.get("contact") or payload.get("to") or "").strip()
    want = str(payload.get("channel") or payload.get("platform") or "").strip().lower()
    if want and want not in platforms(card):
        return {"ok": False, "error": f"no reconozco el canal «{want}» — send_to admite {', '.join(platforms(card))}"}
    if sending and not text and not payload.get("files") and "attach_from" not in payload:   # a photo alone is a message
        return {"ok": False, "error": "no me ha llegado el mensaje — vuelve a llamar a send_to con `text` "
                                      "(lo que hay que decirle), sin volver a preguntárselo al operador si "
                                      "ya te lo dijo"}
    if payload.get("to_self") in (True, "true", "1", 1):    # himself: his connected account, never a contact
        return to_self(want, who)
    if not who:   # V2-851 F5b — a missing recipient is a missing FACT (V2-712): `needs`+`slot` make it ASK_FACT
        return {"ok": False, "say": "widgets.messages.refusal_who_to", "needs": ["contact"], "slot": "contact",
                "error": "no me ha llegado a quién — vuelve a llamar a send_to con `contact` "
                         "(el nombre tal y como lo dijo el operador)"}

    d = _directory() if sending else _ReadOnly()       # the read half needs no message and leaves no ask
    # V2-849 — named by WHO they are to him («mamá» → mother): only the people he said are that; never a name that
    # carries the word as a label. Nobody yet → the question, and his answer becomes the relation (`d.answered`).
    rel = str(payload.get("relation") or "").strip().lower()
    front: dict = {}
    cid = str(payload.get("contact_id") or "").strip()
    chat = str(payload.get("chat_id") or "").strip()
    if chat and want and not cid:    # a conversation already chosen by its id: that chat, as it is —
        from .. import shape as _md    # only when the card knows it on THAT platform
        db = _md.load_db()
        known = _md.chat_row(db, want, chat) or _th._thread(db, want, chat, create=False) or any(
            str(it.get("platform")) == want and str(it.get("chatId")) == chat for it in db.get("items") or [])
        if not known:
            return {"ok": False, "say": "widgets.messages.refusal_unknown_person",
                    "error": f"there is no {want} conversation with id {chat}"}
        return {"ok": True, "platform": want, "to": chat, "chatId": chat, "name": who or chat, "contactId": "",
                "known": False}
    if cid:      # the person was already chosen: that row, never the name read again
        hits = [c for c in d._contacts() if str(c.get("id") or "") == cid]
        if not hits:
            return {"ok": False, "say": "widgets.messages.refusal_unknown_person",
                    "error": f"the contact chosen for «{who}» is no longer in the directory"}
    elif rel:
        hits = d.by_relation(rel)
        if not hits:
            d.asked(who, [], rel)
            return {"ok": False, "say": "widgets.messages.refusal_who_is_relation", "relation": rel,
                    "error": f"no sé todavía quién es «{who}» ({rel}) en sus contactos — PREGÚNTASELO al operador y "
                             f"vuelve a llamar a send_to con el nombre de esa persona; nunca elijas un contacto porque "
                             f"su nombre lleve esa palabra."}
    else:
        from . import in_front               # the conversation he has open is the first reading of the name
        from .. import shape as _d
        front = in_front.named(_d.load_db(), who, want, d) or {}
        if front.get("ok"):
            return front
        hits = front.get("ask") or _resolve_recipient(who, want)
    one = _one_mailbox(hits, want or _address_platform(who, card), d) if len(hits) > 1 and not front.get("ask") else []
    shared, hits = bool(one), one or hits      # several contacts on ONE address: the recipient is it (T2b: no pick)
    if len(hits) > 1:
        d.asked(who, hits, rel)
        # V2-849 — the closest ones (the directory orders them), each with what tells them apart, and how many more.
        top = hits[:d.CANDIDATES_MAX]
        names = " · ".join(f"{c.get('name')}" + (f" ({_apart(c, d)})" if _apart(c, d) else "") for c in top)
        more = f" (y {len(hits) - len(top)} más, menos cercanos)" if len(hits) > len(top) else ""
        # The ambiguity is the answer: asking which one costs a turn, writing to the wrong person costs
        # something that cannot be taken back (the `refs.py` doctrine, at the one door where it is final).
        # V2-851: `slot` + `candidates` make it a consent ASK_WHICH — the row waits and his choice fills `contact`.
        return {"ok": False, "say": "widgets.messages.refusal_which_person", "candidates": [c.get("name") for c in top],
                "slot": "contact",
                "say_args": {"names": names},          # V2-850: the question he hears names the closest ones
                "error": f"tengo {len(hits)} contactos que encajan con «{who}»: {names}{more}. "
                         f"PREGÚNTALE al operador a cuál se refiere y vuelve a llamar a send_to "
                         f"con el nombre completo."}
    if not hits:
        # No contact — an ADDRESS said out loud is still a complete way to reach somebody.
        if (addr := _address_platform(who, card)) and want in ("", addr):
            return {"ok": True, "platform": addr, "to": who, "chatId": who, "name": who,
                    "contactId": "", "known": False}
        near = _near_recipient(who)
        d.asked(who, near, rel)
        if near:
            names = " · ".join(str(c.get("name") or "") for c in near[:3])
            return {"ok": False, "near": [c.get("name") for c in near[:3]], "say": "widgets.messages.refusal_near_name",
                    "error": f"no tengo a nadie que se llame exactamente «{who}»; el más parecido es {names}. "
                               f"PREGÚNTALE al operador si es ese y vuelve a llamar con el nombre exacto — "
                               f"nunca se escribe a alguien por parecido."}
        return {"ok": False, "say": "widgets.messages.refusal_unknown_person", "error": f"no tengo a «{who}» en el directorio. Si el operador te ha dado su "
                                      f"teléfono, su usuario o su correo, guárdalo primero con "
                                      f"contactos/add_contact (o set_channel) y vuelve a intentarlo; si no, "
                                      f"pregúntaselo."}

    if not (cid or rel or _address_platform(who, card)) and (several := _several.refusal(who, hits, d)):   # an address is one
        return several
    c = hits[0]
    up = connected_platforms()
    takes = _takes_kw(d.channel_for, "connected")
    ch = d.channel_for(c, want, **({"connected": up} if takes and not want else {}))
    if ch and up is not None and (down := str(ch.get("platform") or "").strip().lower()) not in up:
        # The channel he named — or the only one the choice leaves — has its link down: nothing leaves, and the reply
        # OFFERS the contact's channels that are up — never a resend through one of them on his behalf (a send to a
        # third party crosses his consent).
        return channel_down(c.get("name") or who, down, alternatives(c, up, d, but=down))
    if not ch:
        have = [str(x.get("platform")) for x in d.channels(c)]
        name = c.get("name") or who
        if want:
            tail = (f"lo que sí tengo suyo es {', '.join(label(p) for p in have)}"
                    if have else "no tengo ningún canal suyo")
            return {"ok": False, "say": "widgets.messages.refusal_no_channel", "error": f"no tengo el {label(want)} de {name} — {tail}. Pregúntale al "
                                          f"operador el dato que falta y guárdalo con contactos/set_channel."}
        if have:
            return {"ok": False, "say": "widgets.messages.refusal_which_channel", "slot": "channel", "candidates": have,
                    "error": f"{name} tiene varios canales ({', '.join(label(p) for p in have)}) "
                                          f"y ninguno marcado como preferido. PREGÚNTALE al operador por cuál "
                                          f"le escribe y vuelve a llamar a send_to con `channel`."}
        return {"ok": False, "say": "widgets.messages.refusal_no_channel", "error": f"no tengo ninguna forma de escribir a {name}: ni teléfono, ni usuario "
                                      f"de Telegram, ni correo. Pregúntaselo al operador y guárdalo con "
                                      f"contactos/set_channel."}

    to = str(ch.get("handle") or ch.get("chatId") or "")
    return {"ok": True, "platform": ch["platform"], "to": to, "chatId": str(ch.get("chatId") or ""), "known": True,
            "name": (to or who) if shared else (c.get("name") or who), "contactId": "" if shared else c.get("id") or ""}


def describe(payload: dict | None = None) -> dict:
    """What the CONFIRMATION needs to say, resolved read-only. `{"ok": False}` keeps its sentence so the
    caller can decide whether to ask at all; the wording itself lives in the confirm gate."""
    t = resolve_target(payload)
    if not t.get("ok"):
        return t
    p = payload or {}
    return {**t, "text": str(p.get("text") or "").strip(),
            "subject": str(p.get("subject") or "").strip(),
            "objective": str(p.get("objective") or "").strip()}


def _message_ref(db: dict, ref: dict) -> dict | None:
    """ONE message the operator points at: its `messageId` (V2-965: never a position), his words about it (`from`, or the
    words an `open` ref left where the id goes), or — with neither — the last message received in the conversation that
    is OPEN (what «this email» means)."""
    from .. import shape as _d
    from .. import rowid
    ref = ref if isinstance(ref, dict) else {}
    mid = str(ref.get("messageId") or "").strip()
    who = str(ref.get("from") or "").strip().lower()
    if mid and not who and rowid.find(db, mid)[0] is None and not rowid.split(mid)[0]:
        who, mid = mid.lower(), ""      # the act's ref is declared `open`: words that name no row are his description
    if who:
        # BY WHO SENT IT or WHAT IT IS ABOUT («the Inworld one») — the list on screen first, then every
        # conversation this card keeps, so the model never has to guess an `n`.
        def _hit(m) -> bool:
            hay = " ".join(str(m.get(k) or "") for k in ("from", "who", "senderId", "subject", "chatId")).lower()
            return who in hay
        for it in _d._visible_items(db):
            if _hit(it):
                return it
        best = None
        for tkey, th in (db.get("threads") or {}).items():
            plat, _, chat = str(tkey).partition("|")
            for m in (th or {}).get("msgs") or []:
                if m.get("dir") == "in" and _hit(m) and (best is None or float(m.get("ts") or 0) > best[0]):
                    best = (float(m.get("ts") or 0), {**m, "platform": plat, "chatId": chat, "messageId": m.get("id")})
        if best:
            return best[1]
        # …and a DESCRIPTION rather than a name: the message carrying most of its words wins; a tie or no word at
        # all finds nothing, it never picks one at random.
        import re as _re
        words = [w for w in _re.findall(r"[^\W\d_]{4,}", who)]
        if len(words) < 2:
            return None
        scored = []

        def _score(m) -> int:
            hay = (" ".join(str(m.get(k) or "") for k in ("from", "who", "senderId", "subject", "chatId"))
                   + " " + str(m.get("body") or "")[:200]).lower()   # a thread keeps the subject in its body
            return sum(1 for w in words if w in hay)
        for it in _d._visible_items(db):
            scored.append((_score(it), it))
        # …and the conversations this card keeps: a mail brought back from the history lands in a THREAD.
        seen = {str(it.get("messageId")) for _s, it in scored}
        for tkey, th in (db.get("threads") or {}).items():
            plat, _, chat = str(tkey).partition("|")
            for m in (th or {}).get("msgs") or []:
                if m.get("dir") == "in" and str(m.get("id")) not in seen:
                    scored.append((_score({**m, "chatId": chat}),
                                   {**m, "platform": plat, "chatId": chat, "messageId": m.get("id")}))
        scored.sort(key=lambda t: -t[0])
        if scored and scored[0][0] >= 2 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
            return scored[0][1]
        # …and the conversation that is OPEN, when it is the sender he described (one shared word is enough).
        # Another sender's open chat is never a stand-in.
        chat = db.get("active_chat") or {}
        th = (db.get("threads") or {}).get(f"{chat.get('platform')}|{chat.get('chatId')}") or {}
        hay = " ".join([str(chat.get(k) or "") for k in ("name", "chatId")]
                       + [str(m.get("who") or "") for m in (th.get("msgs") or []) if m.get("dir") == "in"]).lower()
        if not hay.strip() or not any(w in hay for w in words):
            return None
        mid = ""
    if mid:
        return rowid.find(db, mid)[0]
    chat = db.get("active_chat")
    if not chat:
        return None
    msgs = [m for m in _th.window(db, chat.get("platform"), chat.get("chatId")) if m.get("dir") == "in"]
    if not msgs:
        return None
    m = msgs[-1]
    return {**m, "platform": chat.get("platform"), "chatId": chat.get("chatId"), "messageId": m.get("id")}
