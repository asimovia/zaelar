"""Messaging actions that WRITE to somebody: reply, draft, send_draft, cancel_send, send_to and forward.

Every module-level name of `data` is read through it (`_d.<name>`), so a patch on `data` still governs every call.
"""
from __future__ import annotations

from .. import data as _d
from widgets.contract import ORDER_REF
from ..words import say as _say


# Reply to a message (V2-051): enqueue into pending_reply for the platform's connector; the CONFIRM gate (V2-025)
# already asked. `n` is a message in the open thread, or a CHAT (its last message) in the chat list.
def _a_reply(action, payload) -> dict:
    # Contract kept (V2-521, tested): the same `n` duality as `hide`. `draft`/`send_draft` are the unambiguous
    # path, where `n`/`messageId` name one ITEM.
    n = payload.get("n")
    text = (payload.get("text") or "").strip()
    if n is not None and text:
        db = _d.load_db()
        target = reply_target(db, n)
        if target is not None:
            _d._outbound.enqueue_reply(db, target, text, ref=_d._outbound.ref_for(payload))
            _d.store.save(_d.WIDGET_ID, db)
            return _d.view_data()
        # A reply with nothing to answer is a send that did not happen and must SAY so: what leaves the machine is
        # never claimed without the act.
        return {"ok": False, "error": _NO_TARGET_FOR_THE_MODEL, "message": _no_reply_target(db), "say": _no_reply_say(db)}
    if n is not None and not text:
        return _d.view_data()                      # nothing dictated: nothing to send and nothing to claim
    db = _d.load_db()
    if text and db.get("active_chat") is not None:
        # No number, a conversation OPEN: «contéstale que sí» means the person on screen — the same resolution
        # the compose box uses (`resolve_reply_target`). Without it the model had to invent an `n` for a chat
        # it was already inside, and a reply dictated there was lost.
        target = _d._outbound.resolve_reply_target(db)
        if target is not None:
            _d._outbound.enqueue_reply(db, target, text, ref=_d._outbound.ref_for(payload))
            _d.store.save(_d.WIDGET_ID, db)
            return _d.view_data()
    return {"ok": False, "error": _NO_TARGET_FOR_THE_MODEL, "message": _no_reply_target(db), "say": _no_reply_say(db)}


def reply_target(db: dict, n):
    """The item `reply {n}` answers — the ONE reading of «number N» for this action (the act itself, the consent hook
    that names who it reaches, and the repair that turns it into a forward): a message of the open thread, or a CHAT
    of the list (its last message, for threading and the recipient). None when nothing has that number."""
    if db.get("active_chat") is not None:
        return next((it for it in _d._renumber(db.get("items", [])) if it.get("n") == n), None)
    chat = next((c for c in _d._group_chats(_d._visible_items(db)) if c.get("n") == n), None)
    if not chat:
        return None
    key = (chat["platform"], str(chat["chatId"]))
    msgs = [it for it in db.get("items", []) if (it.get("platform"), str(it.get("chatId"))) == key]
    return msgs[-1] if msgs else None


_NO_TARGET_FOR_THE_MODEL = ("no_target: no hay ningún mensaje con ese número al que contestar. Para escribir a alguien que no "
                            "ha escrito, llama a send_to con `contact` y `channel`; si el canal no está conectado, "
                            "díselo al operador y no afirmes ningún envío.")


def _no_reply_say(db: dict) -> str:
    """The same sentence as an i18n key, so a session in any language hears it (`refusal_line.speakable`)."""
    plats = db.get("platforms") or {}
    offline = all(str((plats.get(p) or {}).get("status") or "off") in ("off", "disconnected")
                  for p in _d._outbound.platforms())
    return "widgets.mensajeria.refusal_no_conversation" + ("_offline" if offline else "")


def _no_reply_target(db: dict) -> str:
    """The sentence a reply that had no message to answer comes back with: what is missing, and the way out."""
    plats = db.get("platforms") or {}
    off = [_d._outbound.label(p) for p in _d._outbound.platforms()
           if str((plats.get(p) or {}).get("status") or "off") in ("off", "disconnected")]
    tail = (f" {', '.join(off)} no {'está conectado' if len(off) == 1 else 'están conectados'} — se conectan en "
            f"⚙ Conectores.") if off else ""
    return "No tengo esa conversación para contestarla, así que no se ha enviado nada." + tail


# DRAFT then SEND (V2-611): a draft fills a visible box he reads before anything leaves; `send_draft` is the
# separate act that sends (button or «envíalo»). `reply` stays the one-shot, CONFIRM-gated path.
def _a_draft(action, payload) -> dict:
    db = _d.load_db()
    if str(payload.get("contact") or "").strip() and payload.get("n") is None and not payload.get("messageId"):
        return _draft_new(db, payload)
    target = _d._outbound.resolve_reply_target(db, payload.get("n"), payload.get("messageId"))
    if target is None:
        return {"ok": False, "error": "no_target",
                 "message": _say("draft_no_target", "I don't know which conversation or message the draft is for.")}
    out = _d._drafts.write(db, target, str(payload.get("text") or ""), bool(payload.get("reply_all")),
                           files=payload.get("files"))
    _d.store.save(_d.WIDGET_ID, db)
    return out


def _unresolved(db: dict, refusal: dict) -> dict:
    """WHO is still a question (V2-850): the card leaves whatever conversation it stood on and shows the list. Measured
    live: «which Raquel?» was asked over an unrelated group chat with an old draft in its box — what the card brings is
    the question, not somebody else's conversation."""
    if db.get("active_chat"):
        db["active_chat"] = None
        _d.store.save(_d.WIDGET_ID, db)
    return refusal


def _draft_new(db: dict, payload: dict) -> dict:
    """A NEW message held for his word (V2-800): resolved to WHO and HOW exactly like `send_to`, written into the
    card's draft box, and nothing leaves. `send_draft` (now, or with `at`/`in_minutes`) is what sends it."""
    t = _d._outbound.resolve_target(payload)
    if not t.get("ok"):
        return _unresolved(db, t)
    target = {**t, "new": True, "subject": str(payload.get("subject") or "").strip()}
    out = _d._drafts.write(db, target, str(payload.get("text") or ""), False, files=payload.get("files"))
    if t.get("platform") != "email" and str(t.get("chatId") or "").strip():
        # The draft is read where it will leave from: her conversation opens with the text in its box (as `send_to`
        # opens it) — a draft written into a chat that is not on screen is a draft he cannot check.
        db["active_chat"] = {"platform": t.get("platform"), "chatId": t.get("chatId")}
    _d.store.save(_d.WIDGET_ID, db)
    return {**out, "held": True, "to": t.get("name"), "channel": t.get("platform"),
            "message": _say("draft_ready", "It's written: check it and tell me whether to send it now or when.")}


def _a_cancel_send(action, payload) -> dict:
    """Stop a scheduled send before it leaves (V2-800) — by `ref`, by recipient, or the only one scheduled."""
    db = _d.load_db()
    out = _d._held.cancel(db, ref=str(payload.get("ref") or ""), contact=str(payload.get("contact") or ""))
    if out.get("ok"):
        _d.store.save(_d.WIDGET_ID, db)
    return out


def draft_named(db: dict, payload: dict) -> tuple:
    """The draft a `send_draft` call names — `(key, draft, text, files, refusal)`; the ONE reading for the act and for
    the confirmation gate's dry check (`would_refuse`), so the question is never asked about a draft that is not there."""
    key = _d._held.draft_for(db, str(payload.get("contact") or "")) if payload.get("contact") else None
    if str(payload.get("key") or "") in (db.get("drafts") or {}):
        key = str(payload["key"])         # the draft screen's own button names its draft exactly
    elif payload.get("contact") and key is None:
        return key, {}, "", [], {"ok": False, "error": "no_draft", "message": _say("no_draft_for", "I have no draft for that person.")}
    if key is None and (payload.get("n") is not None or payload.get("messageId")):
        t = _d._outbound.resolve_reply_target(db, payload.get("n"), payload.get("messageId"))
        if t is not None:
            key = _d._drafts.key(t)
    draft = _d._drafts.pick(db, key)
    text = str(draft.get("text") or "").strip()
    files = _d._media.local_paths(_d.store.data_dir(_d.WIDGET_ID), draft.get("files"))
    if not text and not files:
        return key, draft, text, files, {"ok": False, "error": "no_draft", "message": _say("no_draft_to_send", "There is no draft to send.")}
    return key, draft, text, files, None


def would_refuse(action: str, payload: dict) -> dict | None:
    """The refusal a send WOULD get, read before the confirmation is asked (`widgets.contract.would_refuse`): a reply
    whose number answers nothing, a draft that is not there. None when the act can run."""
    p = dict(payload or {})
    if action in ("send_to", "send_draft") and (bad := _d._held.when(p)[1]):   # a time it cannot read: said BEFORE
        return {"ok": False, "error": bad, "field": "at",                     # he is asked, never «now» after his yes
                "message": _say("when_unclear", "I don't understand when: tell me the time, or in how long."),
                "detail": f"`at` takes a local ISO date-time («2026-11-28T10:12»), `in_minutes` a number; "
                          f"«{p.get('at') or p.get('when') or p.get('in_minutes')}» is neither — call again with one."}
    if action == "leave_group":            # every group named must be found, one by one, before he is asked
        from .leave import refusal
        return refusal(p)
    if action in ("add_to_group", "remove_from_group"):     # the group found, and every person reached
        from .groups import members_refusal
        return members_refusal(p)
    if action == "send_draft" and not _card_send_of(p):
        return draft_named(_d.load_db(), p)[4]
    if action == "unsend":                 # the message of ours it names is found before he is asked
        from .fetch import unsent
        return unsent(_d.load_db(), p)[1]
    if action == "send_to":                # who and how, read as the send will read them: a channel that is down, or
        t = _sent_to(p)                    # several people his word names, is said BEFORE he is asked anything
        if not t.get("ok"):
            return {**t, "ok": False, "message": str(t.get("message") or t.get("error") or "")}
    if action == "reply" and not any(str(p.get(k) or "").strip() for k in ("contact", "to")):
        if p.get("n") is None and not p.get("messageId"):
            return {"ok": False, "error": "no_target", "message": _no_reply_say(_d.load_db())}
        if reply_target(_d.load_db(), p.get("n")) is None and not p.get("messageId"):
            return {"ok": False, "error": "no_target", "message": _no_reply_say(_d.load_db())}
    return None


def confirm_values(action: str, payload: dict) -> dict:
    """What the confirmation's blanks say for this call when the card knows better than the call's own words
    (read by the exit door before it formats `confirm_q`): the groups `leave_group` FOUND, never his raw names.
    {} when the call's words stand."""
    if action == "leave_group":
        from .leave import shown
        return shown(dict(payload or {}))
    if action in ("add_to_group", "remove_from_group"):
        from .groups import members_shown
        return members_shown(dict(payload or {}))
    if action in ("send_to", "send_draft"):   # a send asked for later says WHEN, whoever it goes to
        later = {"when": w} if (w := _d._held.said_when(dict(payload or {}))) else {}
    if action == "send_to":                # the person it resolves to and the channel it leaves by, as the send reads them
        t = _sent_to(dict(payload or {}))
        return {"who": str(t.get("name") or ""), "channel": _d._outbound.label(str(t.get("platform") or "")),
                **later} if t.get("ok") else {}
    if action == "send_draft" and not _card_send_of(dict(payload or {})):   # the draft it names: to whom, how, its text
        _key, draft, text, _files, refused = draft_named(_d.load_db(), dict(payload or {}))
        t = draft.get("target") or {}
        return {} if refused else {"who": str(t.get("name") or t.get("to") or ""), "text": text,
                                   "item": str(draft.get("subject") or t.get("name") or t.get("to") or ""),
                                   "channel": _d._outbound.label(str(t.get("platform") or "")), **later}
    if action in ("trash", "reply"):       # the mail it names; whom a reply goes to (V2-950 P5b)
        from .fetch import asked_mail, chat_of
        return (asked_mail if action == "trash" else chat_of)(dict(payload or {}))
    if action == "forward":                # what goes: the message it carries, as the forward itself finds it
        p = dict(payload or {})
        orig = _d._outbound._message_ref(_d.load_db(), {k: p[k] for k in ("n", "messageId", "from")
                                                         if p.get(k) not in (None, "")}) or {}
        return {"item": str(orig.get("subject") or orig.get("from") or "")} if orig else {}   # found, or «which?»
    if action == "compose":                # an email: to whom it goes (its open draft's, when the call names none)
        p = dict(payload or {})
        to = str(p.get("to") or ((_d.load_db().get("drafts") or {}).get(str(p.get("key") or "")) or {}).get("to") or "")
        return {"who": to, "channel": _d._outbound.label("email")} if to else {}
    if action == "unsend":                 # the message it found: its words and the chat it is in
        from .fetch import unsent
        m = unsent(_d.load_db(), dict(payload or {}))[0] or {}
        return {"who": m.get("name", ""), "text": " ".join(str(m.get("body") or "").split())[:160]} if m else {}
    return {}


def bound(action: str, payload: dict) -> dict:
    """The call bound to the item it names now, kept for his yes (V2-950 P5b): a trash by its mail's id."""
    if action == "trash":
        from .fetch import bound_mail
        return bound_mail(dict(payload or {}))
    return dict(payload or {})


def _sent_to(p: dict) -> dict:
    """WHO and HOW a `send_to` call reaches, read-only (`outbound.resolve_target`): what the send itself will read."""
    return _d._outbound.resolve_target({**p, "text": p.get("text") or "-"})


def _card_send_of(payload: dict) -> bool:
    from .. import card_send as _card
    return bool(_card.is_card_send(payload))


def _a_send_draft(action, payload, typed: bool = False) -> dict:
    from .. import card_send as _card
    # `at`/`in_minutes` schedule it, whichever door sends it (V2-800; V2-950 S0: the card's own Send ignored them)
    not_before, bad = _d._held.when(payload)
    if bad:
        return {"ok": False, "error": bad, "message": _say("when_unclear", "I don't understand when: tell me the time, or in how long.")}
    if _card.is_card_send(payload):     # V2-819: the card's own Send — its text, its conversation, answered
        return _card.send(payload, not_before=not_before)
    db = _d.load_db()
    # The widget's button names WHICH conversation; a bare voice «envíalo» gets the most recent draft. A held NEW
    # message is named by its recipient (`contact`).
    key, draft, text, files, refused = draft_named(db, payload)
    if refused:
        return refused
    stored = draft.get("target") or {}
    # Re-resolve against the LIVE item so a stale identity is not blindly replied to; the stored platform/chatId
    # are the fallback, enough to send with no pending item left.
    ref = _d._outbound.ref_for(payload)
    try:
        if stored.get("new"):
            order = _d._outbound.enqueue(db, stored, text, subject=str(stored.get("subject") or ""), ref=ref,
                                         attachments=files, not_before=not_before, scheduled=bool(not_before),
                                         typed=typed)      # the draft screen's own button: his to repeat
            _d._drafts.forget(db, draft.get("key") or key)
            _d.store.save(_d.WIDGET_ID, db)
            return {"ok": True, "to": stored.get("name") or stored.get("to"), "text": text, "ref": order.get("ref"),
                    "attachments": len(files), **({"scheduled_for": not_before} if not_before else {}),
                    **({"already_sent": True} if order.get("already_sent") else {})}
        target = _d._outbound.resolve_reply_target(db, stored.get("n"), stored.get("messageId")) or stored
        cc = _d._drafts.cc_for(draft)
        _d._outbound.enqueue_reply(db, target, text, cc=cc, attachments=files, not_before=not_before, ref=ref,
                                   typed=typed)
    except _d._outbound.Held as held:          # held at the exit: nothing left, the draft stays with his text
        return _held(db, ref, stored, text, held.why)
    _d._drafts.forget(db, draft.get("key") or key)
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "to": target.get("senderId") or target.get("chatId"), "text": text,
            "cc": list(cc), "attachments": len(files), **({"scheduled_for": not_before} if not_before else {})}


def _held(db: dict, ref: str, target: dict, text: str, why: str) -> dict:
    """A send the exit held: the order its ref names is settled with the reason (as the card's own Send does), so
    whoever follows that ref reads «not sent» at once — never a receipt that cannot come."""
    from widgets.messages import sent as _sent
    refusal = _d._outbound.lane.refusal(why)
    if ref:
        _sent.outbox_queue(db, ref, str(target.get("platform") or ""), target.get("chatId") or target.get("to") or "",
                           "", text)
        _sent.outbox_settle(db, ref, False, refusal["message"])
        _d.store.save(_d.WIDGET_ID, db)
    return refusal


def _a_send_to(action, payload) -> dict:
    # Writing to a PERSON who has not written (V2-683): WHO and WHICH channel resolve in `outbound.py`; an
    # unresolved one is a refusal saying what is missing — words to the WRONG person cannot be taken back.
    later, bad = _d._held.when(payload)       # `at`/`in_minutes`: it leaves then, as a draft's send does (V2-800)
    if bad:
        return {"ok": False, "error": bad, "message": _say("when_unclear", "I don't understand when: tell me the time, or in how long.")}
    db = _d.load_db()
    t = _d._outbound.resolve_target(payload)
    if not t.get("ok"):
        return _unresolved(db, t)
    # FORWARDING: `attach_from` names a message on the card (`n`, `messageId`, or `{}` for the open one) whose files
    # travel with this send. Asked for and absent is a refusal, never a mail announcing a missing attachment.
    atts = []
    if "attach_from" in payload:
        ref = payload.get("attach_from")
        ref = ref if isinstance(ref, dict) else ({"n": ref} if str(ref or "").strip() else {})
        atts = _d._forward_files.attachments_of(db, ref)
        if not atts:
            return {"ok": False, "error": "no_attachment",
                    "message": _say("no_attachments", "That message has no attachments I can send — open it or tell me which one.")}
    # Files the operator picked in the card (uploads) travel the same way, on every platform.
    if payload.get("files"):
        atts += [p for p in _d._media.local_paths(_d.store.data_dir(_d.WIDGET_ID), payload.get("files"))
                 if p not in atts]
    # A chat message is written on screen before it leaves (`_composing`); an email is a document, not a
    # line typed into a conversation, and goes straight out.
    seen = not later and t.get("platform") != "email" and bool(str(t.get("chatId") or "").strip())
    send_at = later or (_d.time.time() + _d._compose_seconds(payload.get("text")) if seen else 0.0)
    order = _d._outbound.enqueue(db, t, payload.get("text"), subject=str(payload.get("subject") or ""),
                              objective=str(payload.get("objective") or ""), attachments=atts,
                              playbook=str(payload.get("playbook") or ""),
                              not_before=send_at, scheduled=bool(later), ref=_d._outbound.ref_for(payload))
    if order.get("already_sent"):
        # The same message to the same chat a moment ago is one send: reported as done, never queued again.
        _d.store.save(_d.WIDGET_ID, db)
        return {"ok": True, "result": {"to": t.get("name"), "channel": t.get("platform"), "ref": order.get("ref"),
                                       "attachments": len(atts), "already_sent": True}}
    if seen:
        db["active_chat"] = {"platform": t.get("platform"), "chatId": t.get("chatId")}
        db["composing"] = {"ref": order.get("ref"), "platform": t.get("platform"), "chatId": t.get("chatId"),
                           "name": t.get("name") or "", "text": str(payload.get("text") or ""),
                           "started": _d.time.time(), "send_at": send_at}
    _d.store.save(_d.WIDGET_ID, db)
    # V2-849 D1 — the send went to a person he just CHOSE when asked «which one?»: the word he used becomes that
    # person's, so the same word is not asked again. Learned only when the send is queued, never on a lookup.
    learned = _d._outbound._directory().answered_id(t.get("contactId"))
    return {"ok": True, "result": {"to": t.get("name"), "channel": t.get("platform"),
                                   "ref": order.get("ref"), "attachments": len(atts),
                                   **({"learned": learned} if learned else {}),
                                   **({"scheduled_for": later} if later else {})}}


def _a_forward(action, payload) -> dict:
    # FORWARD = a send to a person carrying the files of a message that arrived: one name for what he asks, so the
    # model does not reach for `reply` (to the sender) and lose the files.
    src = {k: payload[k] for k in ("n", "messageId", "from") if payload.get(k) not in (None, "")}
    db0 = _d.load_db()
    orig = _d._outbound._message_ref(db0, src) or {}
    subj = str(payload.get("subject") or "").strip() or (f"Fwd: {orig.get('subject')}" if orig.get("subject") else "Fwd")
    text = str(payload.get("text") or "").strip() or subj
    # The channel is the one he names («por WhatsApp»); with none named it is the contact's own channel, chosen
    # exactly as `send_to` chooses it (`directory.channel_for`: preferred, connected) — never mail by default.
    channel = str(payload.get("channel") or payload.get("platform") or "").strip().lower()
    return _d.apply_action("send_to", {"contact": payload.get("contact") or payload.get("to"),
                                    **({"channel": channel} if channel else {}),
                                    "text": text, "subject": subj, "attach_from": src,
                                    **{k: v for k, v in payload.items() if k == ORDER_REF}})
