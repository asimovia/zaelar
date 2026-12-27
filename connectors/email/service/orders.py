"""The operator's orders on his mail: mark read / unread, reply, write first, archive, trash. Each drain takes its
queue once from the inbox the facade holds and reports a failure to the card and the voice; nothing is retried in silence."""
import asyncio

from loguru import logger

from connectors.email import config
from connectors.email.mailbox.dispose import CANNOT_MOVE, LEFT_MARKED, NO_BIN
from connectors.email.mailbox.smtp import Uncertain
from connectors.messaging import ingest, store
from connectors.messaging.store.media import sending


def _tell_the_voice(text: str) -> None:
    """A mail order that failed, said once out of turn (V2-851 F4: a matter of his order, of kind `email`)."""
    from nucleo.events import task_event
    task_event.told(text, kind="email", ok=False)


def _known_id(r: dict) -> dict:
    """The Message-ID whoever ordered it wrote down before asking for the network, so that it can be looked for later."""
    return {"mid": r["mid"]} if r.get("mid") else {}


def _in_words(why: str) -> str:
    """Why a mail was not taken out of the inbox, as he hears it; '' for a reason that has no line."""
    from i18n import langs
    return str(getattr(langs.current_language(), why)) if why in (CANNOT_MOVE, LEFT_MARKED, NO_BIN) else ""


def _taken(info) -> dict:
    """What identifies a mail that left, and those it did not leave for."""
    refused = list(getattr(info, "refused", ()))
    return {"messageId": str(info), "msgid": str(info), **({"refused": refused} if refused else {})}


def _not_known(r: dict, info) -> bool:
    """The mail may have left, and whoever ordered it can look for it by its Message-ID: it is told so, and says it itself."""
    if not (r.get("mid") and isinstance(info, Uncertain)):
        return False
    logger.warning("Email: a mail left without its answer; whoever ordered it looks for it")
    ingest.publish_send_failed({**r, "platform": _svc.PLATFORM}, str(info), code=ingest.UNCERTAIN)
    return True


def _wrong_account(r: dict) -> None:
    """It was to leave from a mailbox that is not the connected one. Whoever kept its mail says it itself."""
    ingest.not_sent(r, _svc.PLATFORM, "account_changed", "send_no_account", (lambda _: None) if r.get("mail") else _tell_the_voice,
                    code=ingest.OTHER_ACCOUNT)


def _current(mb, keys):
    account = ingest.account_ref("email", getattr(mb, "address", ""))
    return [k for k in keys if (k.get("accountId") or "") == account]


async def _drain_reads(mb) -> None:
    v2 = ingest.v2_enabled()
    keys = (_svc._mark_inbox.drain() if _svc._mark_inbox else []) if v2 else store.take_pending_read(_svc.PLATFORM)
    keys = _current(mb, keys)
    if not keys:
        return
    uids = [k.get("messageId") for k in keys if k.get("messageId")]     # email messageId = IMAP UID
    ok = await asyncio.to_thread(mb.mark_seen, uids)
    if not ok:
        logger.warning("Email mark-read falló (reintento luego)")
        if v2:
            ingest.retry_later(ingest.publish_mark_read, keys)
        else:
            store.requeue_pending_read(keys)


async def _drain_unreads(mb) -> None:
    """Put mails back to UNREAD in the real mailbox (msg.mark_unread). A failure re-queues, like mark-read."""
    if _svc._unread_inbox is None:
        return
    keys = _current(mb, _svc._unread_inbox.drain())
    if not keys:
        return
    uids = [k.get("messageId") for k in keys if k.get("messageId")]
    ok = await asyncio.to_thread(mb.mark_unseen, uids)
    if not ok:
        logger.warning("Email mark-unread falló (reintento luego)")
        ingest.retry_later(ingest.publish_mark_unread, keys)


async def _drain_replies(mb) -> None:
    """Drain pending replies (V2-051): send by SMTP with threading. v2 path only (widget owner enqueues in
    pending_reply → publishes msg.reply to the bus). Marks the original read after replying."""
    if not ingest.v2_enabled() or _svc._reply_inbox is None:
        return
    for r in _svc._reply_inbox.drain():
        account = ingest.account_ref("email", getattr(mb, "address", ""))
        if r.get("accountId") and r["accountId"] != account:
            _wrong_account(r)
            continue
        to = (r.get("to") or r.get("chatId") or "").strip()
        text = r.get("text") or ""
        # V2-611 — the signature is appended EXACTLY ONCE, HERE, at the one place a real SMTP send happens.
        # It can never double up with Gmail's own: that auto-append is a client-side feature of Gmail's web
        # compose UI, and we never touch it — this is a raw SMTP send, the same mechanism a mail client uses
        # to talk to the SERVER, not to Gmail's own interface. The widget that queued `r` never saw the
        # signature and never will (V2-557: widget.js touches no network, and a data-op is not where account
        # content belongs) — it is connector state, read fresh so an edit applies to the very next send.
        text = config.signed(text)
        subject = r.get("subject") or ""
        in_reply_to = r.get("msgid") or ""
        unthreaded = ""
        if not in_reply_to and str(r.get("messageId") or "").isdigit():   # V2-965: a reply by id threads, always
            in_reply_to = await asyncio.to_thread(mb.message_id_of, str(r["messageId"]))
            if not in_reply_to:          # unread: it still leaves, and its receipt says it left outside its thread
                unthreaded = "sent outside its thread: the original's Message-ID could not be read"
                logger.warning(f"Email: reply to UID {r['messageId']} leaves unthreaded (Message-ID unread)")
        # V2-680 — reply-ALL travels as a list of addresses, decided in the widget and resolved from the
        # ORIGINAL message's own recipients. An empty list is a plain reply, which is every other caller.
        cc = [str(a) for a in (r.get("cc") or []) if str(a).strip()]
        with sending(r, _tell_the_voice) as paths:
            if paths is None:
                continue
            files = store.sendable(paths)
            extra = {"attachments": files, **_known_id(r)} if files else _known_id(r)
            if r.get("references"):
                extra["references"] = r["references"]
            ok, info = await asyncio.to_thread(mb.send_reply, to, subject, text, in_reply_to, cc, **extra)
        if ok:
            logger.info(f"Email: respuesta enviada a {to}")
            # V2-546 — record it in the conversation. Unlike WhatsApp and Telegram, sent mail does not come
            # back through the INBOX (it goes to the Sent folder), so nothing would ever echo it: without this
            # the operator's own reply would be the one message missing from the thread.
            import time as _t
            ingest.publish_msg_out(_svc.PLATFORM, {
                "chatId": to, **_taken(info), "accountId": account, "replyTo": in_reply_to,
                "references": [*(r.get("references") or []), in_reply_to] if in_reply_to else [],
                "ref": r.get("ref") or "",       # V2-819: the card that sent it hears it left
                "from": "", "body": text, "timestamp": _t.time(), **({"note": unthreaded} if unthreaded else {})})
            # V2-847 — no note tells the model this send happened: the echo below settles the request's row, and the
            # line he hears is the connector's receipt (`nucleo/request/send_receipt.py`). A note that ordered «confirm it» named whatever `to` held
            # and was spoken as the person he meant — one door for what an act did, never a second one.
            uid = r.get("messageId")
            if uid:
                await asyncio.to_thread(mb.mark_seen, [uid])
        elif not _not_known(r, info):
            logger.warning(f"Email: fallo al enviar a {to}: {info}")
            ingest.publish_send_failed({**r, "platform": _svc.PLATFORM}, str(info), getattr(info, "code", ""))   # V2-819: and the card hears why
            _tell_the_voice(f"[SISTEMA] No se pudo enviar el email a {to} ({info}). Avísale al operador.")


async def _drain_sends(mb) -> None:
    """Drain orders that OPEN a conversation (V2-683): a first message to somebody, by SMTP.

    The send itself is `send_reply` with no `in_reply_to` — which is what it already does for a mail that has
    no thread to continue, so nothing new reaches the network here. The differences with a reply are the two
    that matter: the subject is the errand's own (there is no «Re:» to inherit), and the echo carries the
    order's `ref`, which is what lets whatever asked for this bind the conversation it just created."""
    if not ingest.v2_enabled() or _svc._send_inbox is None:
        return
    for r in _svc._send_inbox.drain():
        account = ingest.account_ref("email", getattr(mb, "address", ""))
        if r.get("accountId") and r["accountId"] != account:
            _wrong_account(r)
            continue
        to = str(r.get("to") or r.get("chatId") or "").strip()
        text = r.get("text") or ""
        if not to or not (text.strip() or r.get("mail")):
            continue
        if not r.get("mail"):
            text = config.signed(text)
        subject = str(r.get("subject") or "").strip() or "Hola"
        # V2-718 — the same queue carries an INVITATION when the order brings one: the difference is not the
        # recipient or the words, it is that the message has a calendar object inside it that the other
        # person's client can accept. Anything without `ics` takes the byte-identical path it always took.
        ics = str(r.get("ics") or "")
        if r.get("mail"):                                # written before, and kept by whoever ordered it: it leaves as it is
            ok, info = await asyncio.to_thread(mb.send_kept, r["mail"], to, r.get("cc"))
        elif ics.strip():
            ok, info = await asyncio.to_thread(mb.send_invitation, to, subject, text, ics,
                                               str(r.get("ics_method") or "REQUEST"), None, **_known_id(r))
        else:
            # a FIRST message is a new mail, never a «Re:» (it went out as «Re: Hola» — 2026-09-28); files, if the
            # order carries them, ride with it
            with sending(r, _tell_the_voice) as paths:
                if paths is None:
                    continue
                ok, info = await asyncio.to_thread(mb.send_message, to, subject, text, store.sendable(paths), **_known_id(r))
        if ok:
            logger.info(f"Email: mensaje enviado a {to} (ref {r.get('ref')})")
            import time as _t
            # The address IS the conversation's id for email (the thread store keys on it), so unlike
            # Telegram and WhatsApp there is nothing to resolve — the echo still carries `ref` so every
            # platform binds the same way.
            ingest.publish_msg_out(_svc.PLATFORM, {
                "chatId": to, **_taken(info), "accountId": account, "ref": r.get("ref"),
                "from": "", "body": text, "timestamp": _t.time(),
                **({"replyTo": r["msgid"], "references": r.get("references") or []} if r.get("mail") and r.get("msgid") else {}),
                "chatName": r.get("name") or to})
        elif not _not_known(r, info):
            logger.warning(f"Email: fallo al escribir a {to}: {info}")
            ingest.publish_send_failed(r, str(info), getattr(info, "code", ""))
            if not r.get("mail"):                        # whoever kept it says how it ended, this too
                _tell_the_voice(f"[SISTEMA] No se pudo escribir a {r.get('name') or to} por correo ({info}). "
                                f"Avísale al operador; no lo he reintentado.")


async def _drain_disposals(mb) -> None:
    """Drain archive/delete orders (V2-543) and execute them in the REAL mailbox. The widget already removed
    the item and (for trash) the confirm gate already asked; a failure is TOLD, never silently retried — same
    policy as replies. Verify each Message-ID and report each confirmed departure before failing its order."""
    if not ingest.v2_enabled():
        return
    for inbox, verb in ((_svc._archive_inbox, "archive"), (_svc._trash_inbox, "trash")):
        if inbox is None:
            continue
        keys = [k for k in inbox.drain() if k.get("messageId") or k.get("msgid")]
        if not keys:
            continue
        label = "archivar" if verb == "archive" else "borrar"
        from connectors.email.mailbox.dispose import Unlocated
        try:
            current = _current(mb, keys)
            matches = iter(await asyncio.to_thread(mb.locate, current) if current else ())
            uids = [next(matches) if k in current else Unlocated("account changed") for k in keys]
        except Exception as e:
            uids = [Unlocated(f"IMAP: {type(e).__name__}")] * len(keys)
        lost = {i: str(u) for i, u in enumerate(uids) if isinstance(u, Unlocated)}
        found = [i for i, u in enumerate(uids) if u and i not in lost]
        if found:
            results = await asyncio.to_thread(mb.dispose_each, [keys[i] for i in found], verb)
            # Preserve input positions: a successful sibling must never settle a failed message.
            lost.update({i: why for i, (ok, why) in zip(found, results, strict=True) if not ok})
        if not lost:
            logger.info(f"Email: {label} {len(found)}/{len(keys)}")
        else:
            why = "; ".join(dict.fromkeys(lost.values()))
            logger.warning(f"Email: fallo al {label}: {why}")
            for said in dict.fromkeys(lost.values()):
                _tell_the_voice(_in_words(said) or f"[SISTEMA] No se pudo {label} el correo en el buzón real ({said}). Avísale al operador.")
        from connectors.messaging import group_leave
        for i, key in enumerate(keys):
            if not (ref := key.get("ref")):
                continue
            if i in lost:
                ingest.publish_send_failed({**key, "platform": _svc.PLATFORM, "disposed": verb}, _in_words(lost[i]) or lost[i])
            else:
                group_leave.publish_chats_gone(_svc.PLATFORM, [key.get("chatId")], ref, disposed=verb,
                                               message_id=key.get("messageId"), account_id=key.get("accountId"))


from connectors.email import service as _svc  # noqa: E402 — the facade: this module reads its inboxes back
