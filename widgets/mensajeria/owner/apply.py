#
# owner/apply.py — what the owner does with what the bus BROUGHT: messages he sent or read in his own app, failed
# sends, older history, chat-list and mailbox pages, the media sweep, and the triage batch.
#
from loguru import logger
from widgets.messages import rowid

from connectors.messaging import config as msgcfg
from connectors.messaging import ingest, notify
from connectors.messaging import store as msgstore


class _Apply:
    """The bus-event appliers and the triage half of `owner._Owner`."""


    def _apply_outbound(self) -> None:
        """A message the OPERATOR wrote in his own app. It joins the conversation and clears that chat's pending
        items — answering somewhere else IS having dealt with it, which is the whole report this came from."""
        for ev in self._drain(self._out_sub):
            platform = (ev or {}).get("platform")
            if not platform or ev.get("chatId") is None:
                continue
            body = dict(ev)
            body["from"] = ev.get("from") or ev.get("senderName") or ""
            # In a one-to-one chat the bridge names his own message after himself — never the chat's name (V2-819).
            chat_name = ev.get("chatName") or ""
            if not ev.get("isGroup") and chat_name and chat_name == (ev.get("senderName") or ""):
                chat_name = ""
            msgstore.record_outbound(platform, ev.get("chatId"), body, name=chat_name)
            # INFO, the far end of the trace the connector's log line starts: the message landed in the store (V2-616).
            logger.info(f"mensajeria: outbound {platform} message joined its thread ({ev.get('chatId')})")
            _f._record_left(ev)
            other = _f._reached_other(ev) if ev.get("ref") else None    # it left, but to somebody else's chat
            if ev.get("ref"):
                _f._repoint_fresh(ev)            # a conversation opened empty by an address follows its real key
                _f._settle(ev.get("ref"), True, str(ev.get("note") or ""), retried=bool(ev.get("retried")), reached=other,
                           part=f"{platform}|{ev.get('chatId')}")      # `note`: how it left, kept on its receipt
            # The directory learns WHO that conversation is (V2-693): the handle → chat id mapping the connector
            # resolved exists nowhere else, and dropping it makes one person two contacts. And every message he
            # wrote to a person counts as traffic (V2-849): closeness and the default channel read both directions.
            if not ev.get("isGroup"):
                try:
                    from widgets import directory
                    # a receipt that reached somebody else teaches nothing about the person of the order
                    directory.note_reached(platform, ev.get("chatId"), "" if other else str(ev.get("contactId") or ""),
                                           ev.get("timestamp"))
                except Exception as e:  # noqa: BLE001
                    logger.debug(f"mensajeria: no pude anotar el contacto del envío: {e}")

    def _apply_send_failures(self) -> None:
        """A send that did not leave (`msg.send_failed`, V2-819) settles the card's outbox row — the card keeps his
        text and says why — and the brain hears it once, with the OFFER of the contact's other connected channels."""
        for ev in self._drain(self._failed_sub):
            ev = ev if isinstance(ev, dict) else {}
            reason = str(ev.get("reason") or "")
            logger.warning(f"mensajeria: a {ev.get('platform')} send did not leave ({ev.get('ref')}): {reason[:120]}")
            if ev.get("disposed"):
                _f._settle(ev.get("ref"), False, reason, part=rowid.key(ev))
                continue
            if ev.get("ref"):
                _f._settle(ev.get("ref"), False, reason)
            if ev.get("code") == ingest.NO_RIGHTS and ev.get("platform") and ev.get("chatId") is not None:
                msgstore.rights_refused(ev["platform"], ev["chatId"])   # the platform said it: known from now, dated
            # The contact's other connected channels, OFFERED — never a resend through one of them on his behalf.
            if ev.get("kind") != "unsend" and ev.get("code") != ingest.UNCERTAIN:      # nothing to say again elsewhere: taken back, or it may have left
                _f._offer_after_failure(ev)

    def _apply_external_reads(self) -> None:
        for ev in self._drain(self._read_sub):
            platform = (ev or {}).get("platform")
            if not platform or ev.get("chatId") is None:
                continue
            msgstore.apply_external_read(platform, ev.get("chatId"),
                                         upto_ts=ev.get("uptoTs"), ids=ev.get("ids"), account=ev.get("accountId") or "")

    def _apply_history(self) -> None:
        """Older messages a connector fetched. An `error` is NOT swallowed: the operator pressed a button and a
        request that could not be served has to say so, or a silent no-op reads as 'there is nothing older'."""
        for ev in self._drain(self._history_sub):
            platform = (ev or {}).get("platform")
            if not platform or ev.get("chatId") is None:
                continue
            if ev.get("error"):
                _f._note(f"[SISTEMA] No pude traer los mensajes anteriores de ese chat de "
                      f"{_f._LABEL.get(platform, platform)} ({ev['error']}). Díselo al operador.")
                continue
            msgstore.add_history(platform, ev.get("chatId"), ev.get("msgs") or [],
                                 complete=bool(ev.get("complete")),
                                 name=ev.get("name") or "", is_group=ev.get("isGroup"))

    def _sweep_media(self) -> None:
        """Once an hour: downloaded media older than the operator's window leaves this device (media.py)."""
        from widgets import store as _wstore
        from widgets.messages import media as _media
        with msgstore.mutating():
            db = msgstore.load()
            if not _media.due(db):
                return
            from connectors.messaging import history as _history     # V2-936: the declared disk budget for media
            folder = _wstore.data_dir("mensajeria")
            res = _media.sweep(db, folder, budget=_history.media_budget_bytes(folder))
            msgstore.save(db)
        if res["files"] or res["messages"]:
            logger.info(f"mensajeria: media past {_media.days(db)} d or over its disk budget removed — {res['files']} file(s), "
                        f"{res['bytes'] / 1e6:.0f} MB, {res['messages']} message(s) now point to the phone")

    def _apply_chats(self) -> None:
        """One page of a platform's chat list. An error is kept on the index, so the list can say why it is
        short instead of looking like an account with no conversations. A row the connector made FOR an order of
        this card (a group it created) carries the order's `ref`: that is the order's echo, and it settles the
        order's outbox row (V2-919 M3) — its failure arrives as `msg.send_failed`, settled the same way."""
        for ev in self._drain(self._chats_sub):
            platform = (ev or {}).get("platform")
            if platform:
                first = ev.get("before") is None and not ev.get("chatId")
                if first and _chatlist().paced_answer(msgstore.load(), platform):
                    with _paced():
                        msgstore.add_chats(platform, ev)
                else:
                    msgstore.add_chats(platform, ev)
                if ev.get("error"):
                    logger.warning(f"mensajeria: {platform} chat list page failed: {ev['error']}")
                for row in ev.get("chats") or []:
                    if isinstance(row, dict) and row.get("ref"):
                        _f._settle(row["ref"], True)
                        _f._land_in_created(platform, row)       # ordered from «Nuevo grupo»: he lands in it

    def _follow_lists(self) -> None:
        """The chat lists follow the platforms on the owner's own beat, not only when the card is read: a chat whose
        messages never reach triage (a group he wrote in from his phone, a muted channel) still moves its row and its
        unread counter, and the card opens on the list as the platform has it. Bounded by `chatlist.REFRESH_S` (one
        store read per window) and on the engine's own clock; nothing while the agent is switched off."""
        import time as _t
        if _t.monotonic() - getattr(self, "_lists_at", float("-inf")) < _chatlist().REFRESH_S:
            return
        self._lists_at = _t.monotonic()
        try:
            from nucleo import runstate
            if runstate.stopped():
                return
        except Exception as e:  # noqa: BLE001 — an unreadable switch is «on», as the background scheduler reads it
            logger.debug(f"mensajeria owner: run state unreadable ({e!r})")
        from widgets import store as _wstore
        with _paced(), _wstore.mutating(msgstore.WIDGET_ID):
            db = msgstore.load()
            if _chatlist().refresh(db, by="beat"):
                msgstore.save(db)

    def _apply_chats_gone(self) -> None:
        """Chats he LEFT (`leave_group`, `connector.chats_gone`): they leave the card, and the order's outbox row is
        crossed off — settled sent once every chat it named is gone. A chat that could not be left arrives as
        `msg.send_failed` and settles the row failed, naming it."""
        for ev in self._drain(self._gone_sub):
            ev = ev if isinstance(ev, dict) else {}
            platform, ids = str(ev.get("platform") or ""), [str(c) for c in ev.get("chatIds") or []]
            if not platform or not ids:
                continue
            if ev.get("disposed"):       # mails moved out of his inbox (`archive`/`trash` of N): parts of ONE order
                if ev.get("ref"):
                    _f._settle(ev["ref"], True, part=rowid.key({**ev, "chatId": ids[0]}))
                continue
            if ev.get("messageId"):      # ONE message of ours deleted for everyone (`unsend`): the chat stays
                msgstore.drop_message(platform, ids[0], ev["messageId"])
                if ev.get("ref"):
                    _f._settle(ev["ref"], True)
                continue
            msgstore.drop_chats(platform, ids)
            logger.info(f"mensajeria: {len(ids)} {platform} chat(s) gone from his account ({ev.get('ref')})")
            if ev.get("ref"):
                _f._settle(ev["ref"], True, gone=(platform, ids))

    def _apply_mailbox(self) -> None:
        """A mail folder page, or one message read whole, for the email section (mailbox.py)."""
        events = [ev for ev in self._drain(self._mailbox_sub) if (ev or {}).get("platform") == "email"]
        if not events:
            return
        from .. import mailbox as _mbx
        with msgstore.mutating():
            db = msgstore.load()
            for ev in events:
                _mbx.fold(db, ev)
                if ev.get("error"):
                    logger.warning(f"mensajeria: mail folder {ev.get('folder')!r} answered with {ev['error']}")
            msgstore.save(db)

    def _apply_status(self) -> None:
        """Reflect pending connector.status events into the UI store; the owner is the only writer."""
        q = self._status_sub.queue if self._status_sub else None
        if q is None:
            return
        while True:
            try:
                ev = q.get_nowait()
            except Exception:
                break
            platform = (ev or {}).get("platform")
            if platform:
                msgstore.set_platform_status(platform, ev.get("status", "off"), ev.get("qr"), ev.get("detail"),
                                             own=str(ev.get("own") or ""))

    async def _triage_quietly(self) -> None:
        try:
            await self._triage_batch()
        except Exception as e:  # noqa: BLE001
            logger.debug(f"mensajeria owner triage: {e}")

    async def _triage_batch(self) -> None:
        """Drain the accumulated incoming-message batch, triage it, surface relevant items, save them to UI store
        and memory, and notify. Grouped by platform for upsert and notification."""
        from .. import triage_agent

        q = self._msg_sub.queue if self._msg_sub else None
        if q is None:
            return
        batch: list[dict] = []
        while True:
            try:
                batch.append(q.get_nowait())
            except Exception:
                break
        if not batch:
            return
        # What was ALREADY taken in never reaches the model again (V2-872 F2): a source re-delivers what is still
        # unread on its server on every connect, and the durable ledger used to drop it only after it was classified.
        # Same predicate as the store guard below (`new_among`), asked first.
        taken = msgstore.load()
        fresh = [m for m in batch if msgstore.new_among(taken, (m or {}).get("platform"), [m])]
        if len(fresh) < len(batch):
            logger.info(f"mensajeria: {len(batch) - len(fresh)} already taken in, not triaged again")
        batch = fresh
        if not batch:
            return

        verdicts = await triage_agent.classify(batch, msgcfg.operator_name() or None)
        # STORING IS NOT NOTIFYING (V2-607), two questions in this order:
        #   1. what is NEW  → all of it goes into its channel's section, unread, whatever the policy says
        #   2. of that, what may INTERRUPT → the policy decides (silent by default)
        db = msgstore.load()
        by_platform: dict[str, list[dict]] = {}
        for v in verdicts:
            who, group = _f._origin(v)
            v["from"], v["group"] = who, group
            by_platform.setdefault(v.get("platform") or "?", []).append(v)
        for platform, batch_items in by_platform.items():
            if platform == "?":
                continue
            items = msgstore.new_among(db, platform, batch_items)
            if not items:
                continue
            msgstore.upsert_items(platform, items)   # UI store + memory dump (kind='msg')
            notice = notify.deserving(items)
            logger.info(f"mensajeria: +{len(items)} from {platform} ({len(notice)} avisan)")
            if notice:
                await notify.announce(_f._LABEL.get(platform, platform), notice)


def _chatlist():
    from .. import chatlist
    return chatlist


def _paced():
    """The engine's own clock (`observability/identity.paced`): what the beat does for nobody is not activity."""
    try:
        from observability import identity
        return identity.paced()
    except Exception:  # noqa: BLE001
        import contextlib
        return contextlib.nullcontext()


from .. import owner as _f  # noqa: E402 — the facade: a patch on `owner.<name>` governs the calls above

