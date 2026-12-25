"""Messaging actions that WRITE to somebody: reply, draft, send_draft, cancel_send, send_to and forward.

Every module-level name of `data` is read through it (`_d.<name>`), so a patch on `data` still governs every call.
"""
from __future__ import annotations

from loguru import logger

from .. import data as _d
from widgets.contract import ORDER_REF
from ..words import say as _say
from .replies import (FILES, UNREAD, attachments, changed, delivery, draft_part, file_proof, files_asked, _NO_TARGET_FOR_THE_MODEL, _no_reply_say, _no_reply_target,  # noqa: F401 — read here
                      reply_parts, replies_shown, send_parts, sends_shown, who_of)


# Reply to a message (V2-051, V2-965): enqueue into pending_reply for the platform's connector; the exit door already
# asked. The message is named by its STABLE id (`messageId`, as `read`/`rows.list`/`search_archive` return it), never a
# position; several replies are ONE act (`replies: [{messageId, text}]`) — one question, one order, one outbox row of N.
def _a_reply(action, payload) -> dict:
    db = _d.load_db()
    parts, refused = reply_parts(db, payload)
    if refused is not None:
        return refused
    if not parts:
        return _d.view_data()                      # nothing dictated: nothing to send and nothing to claim
    if refused := changed(payload, parts, []):
        return refused
    ref = _d._outbound.ref_for(payload) or _d._outbound.new_ref()
    for target, text in parts:
        _d._outbound.enqueue_reply(db, target, text, ref=ref)
    if len(parts) > 1:
        from widgets.messages import sent as _sent
        _sent.outbox_parts(db, ref, [f"{t.get('platform')}|{t.get('chatId')}" for t, _x in parts],
                           [str(t.get("from") or t.get("who") or t.get("chatId") or "") for t, _x in parts])
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"ref": ref, "replies": len(parts),
                                   "to": [str(t.get("from") or t.get("who") or t.get("chatId") or "") for t, _x in parts]},
            **_d.view_data()}


# DRAFT then SEND (V2-611): a draft fills a visible box he reads before anything leaves; `send_draft` is the
# separate act that sends (button or «envíalo»). `reply` stays the one-shot, CONFIRM-gated path.
def _a_draft(action, payload) -> dict:
    db = _d.load_db()
    if str(payload.get("contact") or "").strip() and not payload.get("messageId"):
        return _draft_new(db, payload)
    target = _d._outbound.resolve_reply_target(db, payload.get("messageId"))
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
    if key is None and payload.get("messageId"):
        t = _d._outbound.resolve_reply_target(db, payload.get("messageId"))
        if t is not None:
            key = _d._drafts.key(t)
    draft = _d._drafts.pick(db, key)
    if payload.get("messageId") and (not key or key != draft.get("key")):
        draft = {}
    text = str(draft.get("text") or "").strip()
    files = _d._media.local_paths(_d.store.data_dir(_d.WIDGET_ID), draft.get("files"))
    if not text and not files:
        return key, draft, text, files, {"ok": False, "error": "no_draft", "message": _say("no_draft_to_send", "There is no draft to send.")}
    return key, draft, text, files, None


def would_refuse(action: str, payload: dict) -> dict | None:
    """The refusal a send WOULD get, read before the confirmation is asked (`widgets.contract.would_refuse`): a reply
    whose number answers nothing, a draft that is not there. None when the act can run."""
    p = dict(payload or {})
    if action == "leave_group":            # every group named must be found, one by one, before he is asked
        from .leave import refusal
        return refusal(p)
    if action in ("add_to_group", "remove_from_group"):     # the group found, and every person reached
        from .groups import members_refusal
        return members_refusal(p)
    if action == "edit_group":             # the group found, what its platform declares, his people reached
        from ..group_edit import refusal as edit_refusal
        return edit_refusal(p)
    if action == "send_draft" and not _card_send_of(p):
        return draft_named(_d.load_db(), p)[4]
    if action == "unsend":                 # the message of ours it names is found before he is asked
        from .fetch import unsent
        return unsent(_d.load_db(), p)[1]
    if action == "send_to":                # who and how, read as the send will read them: a channel that is down, or
        t = _sent_to(p) if not p.get("sends") else (send_parts(p)[1] or {"ok": True})    # several people his word
        if not t.get("ok"):                # names, or one of a batch that does not resolve, is said BEFORE he is asked
            return {**t, "ok": False, "message": str(t.get("message") or t.get("error") or "")}
    if action == "reply" and not any(str(p.get(k) or "").strip() for k in ("contact", "to")):
        db = _d.load_db()
        parts, refused = reply_parts(db, p)
        if refused is not None:
            return {**refused, "message": str(refused.get("message") or _no_reply_say(db))}
        if not parts:
            return {"ok": False, "error": "no_target", "message": _no_reply_say(db)}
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
    if action == "edit_group":
        from ..group_edit import shown as edit_shown
        return edit_shown(dict(payload or {}))
    if action == "send_to" and (payload or {}).get("sends"):   # a batch: each person with her text (V2-965)
        return sends_shown(dict(payload))
    if action == "send_to":                # the person it resolves to and the channel it leaves by, as the send reads them
        t = _sent_to(dict(payload or {}))
        return {"who": str(t.get("name") or ""), "channel": _d._outbound.label(str(t.get("platform") or ""))} \
            if t.get("ok") else {}
    if action == "send_draft" and not _card_send_of(dict(payload or {})):   # the draft it names: to whom, how, its text
        _key, draft, text, _files, refused = draft_named(_d.load_db(), dict(payload or {}))
        t = draft.get("target") or {}
        return {} if refused else {"who": str(t.get("name") or t.get("to") or ""), "text": text,
                                   "item": str(draft.get("subject") or t.get("name") or t.get("to") or ""),
                                   "channel": _d._outbound.label(str(t.get("platform") or ""))}
    if action == "send_draft":             # the card's own Send: the chat it names, how, and the box's text (V2-955)
        p = dict(payload or {})
        chat = p.get("chat") if isinstance(p.get("chat"), dict) else {}
        plat, cid = str(chat.get("platform") or ""), str(chat.get("chatId") or "")
        row = (((_d.load_db().get("chat_index") or {}).get(plat) or {}).get("rows") or {}).get(cid) or {}
        return {"who": str(row.get("name") or ""), "text": str(p.get("text") or ""),
                "channel": _d._outbound.label(plat)} if cid else {}
    if action == "trash":                  # the mail it names (V2-950 P5b)
        from .fetch import asked_mail
        return asked_mail(dict(payload or {}))
    if action == "reply":                  # every person it answers, by which channel, with which text (V2-965)
        return replies_shown(dict(payload or {}))
    if action == "forward":                # what goes: the message it carries, as the forward itself finds it
        p = dict(payload or {})
        orig = _d._outbound._message_ref(_d.load_db(), {k: p[k] for k in ("messageId", "from")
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


def _draft_part(db, draft, text):
    stored = draft.get("target") or {}
    if stored.get("new"):
        return draft_part(stored, text, [], True, draft)
    from widgets.messages import rowid
    mid = rowid.key(stored) if stored.get("messageId") is not None else None
    target = _d._outbound.resolve_reply_target(db, mid) if mid else None
    return draft_part(target or stored, text, _d._drafts.cc_for(draft), False, draft)


def bound(action: str, payload: dict, *, review=False) -> dict:
    """Bind the call to its current mail, to the files it carries or, for a reviewed exit, to the complete delivery."""
    if action == "trash":
        from .fetch import bound_mail
        return bound_mail(dict(payload or {}))
    if not review:
        return _with_its_files(action, dict(payload or {}))
    payload = {k: v for k, v in payload.items() if k != FILES}      # the whole delivery says them, as they are now
    if action in ("send_to", "forward", "reply", "send_draft"):
        return {**payload, "_delivery": _send_delivery(action, payload)}
    from .. import group_edit
    from . import fetch, groups, leave, replies
    members, paths = None, ()
    if action == "create_group":
        order = groups.creation(payload)
        if order.get("ok") is False or len(order["attachments"]) != len(payload.get("files") or []):
            raise ValueError("unresolved group")
        targets, members, paths, no = order, order["members"], order["attachments"], None
    elif action in ("add_to_group", "remove_from_group", "edit_group"):
        resolve = group_edit.target if action == "edit_group" else groups._members_target
        group, changes, no = resolve(payload)
        targets = (group, changes)
        members = changes.get("roles") if action == "edit_group" else changes
    elif action == "leave_group":
        targets, no = leave.resolve(_d.load_db(), payload)
    elif action == "unsend":
        targets, no = fetch.unsent(_d.load_db(), payload)
    else:
        return dict(payload or {})
    if no or not targets:
        raise ValueError("unresolved destination")
    if members is not None and (not members or any(not (m.get("to") or m.get("chatId")) for m in members)):
        raise ValueError("unresolved member")
    return {**payload, "_delivery": replies.fingerprint(targets, paths)}


def _with_its_files(action: str, payload: dict) -> dict:
    """The call his yes runs, with the files as they are when he is asked. Only the files: a message that comes in while he answers
    changes nothing of what he said yes to."""
    if FILES in payload or "_delivery" in payload:
        return payload
    names = list(dict.fromkeys(payload.get("files") or []))
    try:
        if action in ("send_to", "forward"):
            call = {**(_forward_call(payload) if action == "forward" else payload), "files": names}
            if not names and "attach_from" not in call:
                return {**payload, FILES: files_asked([], 0)}
            paths, refused = attachments(_d.load_db(), call, review=True)
            return {**payload, FILES: UNREAD if refused else files_asked(paths, 1)}
        if action == "send_draft" and not _card_send_of(payload):
            _, draft, _, paths, _ = draft_named(_d.load_db(), payload)
            return {**payload, FILES: files_asked(paths, len(set(draft.get("files") or [])))}
        if action in ("send_draft", "create_group"):
            return {**payload, FILES: files_asked(_d._media.local_paths(_d.store.data_dir(_d.WIDGET_ID), names), len(names))}
    except Exception as e:  # noqa: BLE001 — who asks goes on with the call as it was: it says itself that it is not tied
        logger.warning(f"messaging: the files of {action} could not be read ({type(e).__name__})")
        return {**payload, FILES: UNREAD}
    return payload


def _send_delivery(action, payload):
    db = _d.load_db()
    if action == "send_draft":
        if _card_send_of(payload):
            from .. import card_send
            target, refused = card_send.check(db, payload)
            if refused:
                raise ValueError("unresolved conversation")
            part, paths = card_send.part_of(db, target, payload)
            names = payload.get("files")
        else:
            _, draft, text, paths, refused = draft_named(db, payload)
            if refused:
                raise ValueError("unresolved draft")
            part, names = _draft_part(db, draft, text), draft.get("files")
        if len(paths) != len(names or []):
            raise ValueError("unresolved attachment")
        parts = [part]
    elif action == "reply":
        parts, refused = reply_parts(db, payload)
        paths = []
    else:
        call = _forward_call(payload) if action == "forward" else payload
        parts, refused = send_parts(call)
        if not refused:
            paths, refused = attachments(db, call, review=True)
    if refused or not parts:
        raise ValueError("unresolved delivery")
    return delivery(parts, paths)


def _sent_to(p: dict) -> dict:
    """WHO and HOW a `send_to` call reaches, read-only (`outbound.resolve_target`): what the send itself will read."""
    return _d._outbound.resolve_target({**p, "text": p.get("text") or "-"})


def _card_send_of(payload: dict) -> bool:
    from .. import card_send as _card
    return bool(_card.is_card_send(payload))


def _a_send_draft(action, payload, typed: bool = False) -> dict:
    from .. import card_send as _card
    if _card.is_card_send(payload):     # V2-819: the card's own Send — its text, its conversation, answered. For later
        if payload.get("at"):           # it is a task for later (`run_at`, V2-953 #6); an older screen's `at` never leaves now
            return {"ok": False, "error": "stale_screen",
                    "message": _say("later_reload", "This screen is out of date: reload it to schedule the message.")}
        return _card.send(payload)
    db = _d.load_db()
    # The widget's button names WHICH conversation; a bare voice «envíalo» gets the most recent draft. A held NEW
    # message is named by its recipient (`contact`).
    key, draft, text, files, refused = draft_named(db, payload)
    if refused:
        return refused
    target, part = _draft_part(db, draft, text)
    if refused := changed(payload, [(target, part)], files):
        return refused
    stored = draft.get("target") or {}
    ref = _d._outbound.ref_for(payload)
    try:
        if stored.get("new"):
            order = _d._outbound.enqueue(db, stored, text, subject=str(stored.get("subject") or ""), ref=ref,
                                         attachments=files, typed=typed, **file_proof(payload, files))      # the draft screen's own button: his to repeat
            _d._drafts.forget(db, draft.get("key") or key)
            _d.store.save(_d.WIDGET_ID, db)
            return {"ok": True, "to": stored.get("name") or stored.get("to"), "text": text, "ref": order.get("ref"),
                    "attachments": len(files), **({"already_sent": True} if order.get("already_sent") else {})}
        cc = part["cc"]
        _d._outbound.enqueue_reply(db, target, text, cc=cc, attachments=files, ref=ref, typed=typed, **file_proof(payload, files))
    except _d._outbound.Held as held:          # held at the exit: nothing left, the draft stays with his text
        return _held(db, ref, stored, text, held.why, held.fact)
    _d._drafts.forget(db, draft.get("key") or key)
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "to": target.get("senderId") or target.get("chatId"), "text": text,
            "cc": list(cc), "attachments": len(files)}


def _held(db: dict, ref: str, target: dict, text: str, why: str, fact: dict | None = None) -> dict:
    """A send the exit held: the order its ref names is settled with the reason (as the card's own Send does), so
    whoever follows that ref reads «not sent» at once — never a receipt that cannot come."""
    from widgets.messages import sent as _sent
    refusal = _d._outbound.lane.refusal(why, fact)
    if ref:
        _sent.outbox_queue(db, ref, str(target.get("platform") or ""), target.get("chatId") or target.get("to") or "",
                           "", text)
        _sent.outbox_settle(db, ref, False, refusal["message"])
        _d.store.save(_d.WIDGET_ID, db)
    return refusal


def _a_send_to(action, payload) -> dict:
    # Writing to a PERSON who has not written (V2-683): WHO and WHICH channel resolve in `outbound.py`; an
    # unresolved one is a refusal saying what is missing — words to the WRONG person cannot be taken back. N new sends of
    # one errand (`sends`) are ONE act (V2-965, CRIT-C23): every person resolved first, one order, one outbox row of N.
    db = _d.load_db()
    parts, refused = send_parts(payload)
    if refused is not None:
        return _unresolved(db, refused)
    atts, refused = attachments(db, payload)
    if refused or (refused := changed(payload, parts, atts)):
        return refused
    if len(parts) > 1:
        return _send_many(db, payload, parts, atts)
    t, part = parts[0]
    # A chat message is written on screen before it leaves (`_composing`); an email is a document, not a
    # line typed into a conversation, and goes straight out.
    seen = t.get("platform") != "email" and bool(str(t.get("chatId") or "").strip())
    send_at = _d.time.time() + _d._compose_seconds(payload.get("text")) if seen else 0.0
    order = _queue(db, t, part if "_delivery" in payload else payload, payload, atts, _d._outbound.ref_for(payload), not_before=send_at)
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
                                   **({"learned": learned} if learned else {})}}


def _queue(db: dict, t: dict, part: dict, payload: dict, atts: list, ref: str, *, not_before: float = 0.0) -> dict:
    """THE road a `send_to` takes into the queue — one send or each part of a batch (V2-965): this part's text and
    subject, the call's objective and playbook."""
    return _d._outbound.enqueue(db, t, part.get("text"), subject=str(part.get("subject") or ""), attachments=atts,
                                objective=str(payload.get("objective") or ""), playbook=str(payload.get("playbook") or ""),
                                not_before=not_before, ref=ref,
                                **file_proof(payload, atts))


def _send_many(db: dict, payload: dict, parts: list, atts: list) -> dict:
    """N new sends of one errand: one order `ref`, each part queued under it, ONE outbox row waiting on its N parts
    (`sent.outbox_parts`, as a batch of replies) — `sent` only when all N are."""
    from widgets.messages import sent as _sent
    ref = _d._outbound.ref_for(payload) or _d._outbound.new_ref()
    for t, p in parts:
        _queue(db, t, p, payload, atts, ref)
    _sent.outbox_parts(db, ref, [f"{t.get('platform')}|{t.get('chatId') or t.get('to')}" for t, _p in parts],
                       [str(t.get("name") or "") for t, _p in parts])
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"ref": ref, "sends": len(parts), "to": [t.get("name") for t, _p in parts],
                                   "channel": [t.get("platform") for t, _p in parts], "attachments": len(atts)}}


def _forward_call(payload) -> dict:
    # FORWARD = a send to a person carrying the files of a message that arrived: one name for what he asks, so the
    # model does not reach for `reply` (to the sender) and lose the files.
    src = {k: payload[k] for k in ("messageId", "from") if payload.get(k) not in (None, "")}
    db0 = _d.load_db()
    orig = _d._outbound._message_ref(db0, src) or {}
    subj = str(payload.get("subject") or "").strip() or (f"Fwd: {orig.get('subject')}" if orig.get("subject") else "Fwd")
    text = str(payload.get("text") or "").strip() or subj
    # The channel is the one he names («por WhatsApp»); with none named it is the contact's own channel, chosen
    # exactly as `send_to` chooses it (`directory.channel_for`: preferred, connected) — never mail by default.
    channel = str(payload.get("channel") or payload.get("platform") or "").strip().lower()
    return {"contact": payload.get("contact") or payload.get("to"),
            **({"channel": channel} if channel else {}),
            "text": text, "subject": subj, "attach_from": src,
            **{k: v for k, v in payload.items() if k in (ORDER_REF, "_delivery", FILES)}}


def _a_forward(action, payload) -> dict:
    return _d.apply_action("send_to", _forward_call(payload))
