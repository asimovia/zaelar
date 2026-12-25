#
# ingest.py — STATELESS messaging v2 "Hive" layer (EPIC-v2, V2-008). The central-diagram reshape: connectors stop
# TRIAGING and STORING state; they only READ their source and PUBLISH events to bus/ (Nervous System). Triage and
# the UI store move up to the `mensajeria` widget (owner backed), and durable CONTENT goes to central memory. The
# three signals that connect connector <-> widget live here:
#
#   • connector.msg     — a NORMALIZED inbound message (platform-agnostic payload), triaged by the widget.
#   • connector.status  — link state + QR for a platform, reflected by the widget in its card.
#   • msg.mark_read     — widget order to the right connector to mark-read in its app (routed by platform).
#
# STRANGLER-FIG: gated on BRAIN=nucleo. Under any other brain (a baseline), connectors keep their
# usual DIRECT path (service.py -> triage+store+notify), intact and live-verified. The v2 path runs in parallel,
# without regression, until cutover. See EPIC §2 (migration invariants).
#
import logging
import os

import bus

_log = logging.getLogger("zaelar.messaging.ingest")

TOPIC_MSG = "connector.msg"
TOPIC_STATUS = "connector.status"
TOPIC_MARK_READ = "msg.mark_read"
TOPIC_MARK_UNREAD = "msg.mark_unread"   # widget asks to put a message back to UNREAD in its app (email today)
TOPIC_REPLY = "msg.reply"          # V2-051: widget asks to SEND a reply; that platform's connector sends it
# V2-683 — writing to a PERSON who has not written to us. Deliberately NOT `msg.reply`: that one carries a
# `chatId` that exists because somebody already wrote, and this one carries a `to` the connector still has to
# RESOLVE into a conversation. Sharing the topic would mean every drain guessing which of the two it got.
TOPIC_SEND = "msg.send"
TOPIC_SEND_FAILED = "msg.send_failed"   # the send could not be made: the caller (and the operator) are told
TOPIC_ARCHIVE = "msg.archive"      # V2-543: widget asks to ARCHIVE in the real mailbox (email today)
TOPIC_TRASH = "msg.trash"          # V2-543: widget asks to DELETE in the real mailbox (email today)
# V2-546 — the three signals that make the widget FOLLOW the real app instead of drifting from it. Until these
# existed every connector was inbound-only and read state travelled one way (widget → app), so a chat the
# operator had answered on his phone kept sitting here looking pending.
TOPIC_MSG_OUT = "connector.msg_out"    # the OPERATOR wrote, in his own app: joins the conversation, not the inbox
TOPIC_READ = "connector.read"          # the operator read this chat elsewhere: a watermark, not a list
TOPIC_HISTORY_ASK = "msg.history"      # widget asks a connector for OLDER messages of one chat
TOPIC_HISTORY = "connector.history"    # the connector answers with them
# V2-624 — the operator asking a connector to go and PULL, right now, platform-wide: «chupar más mensajes».
# Distinct from msg.history (one chat, backwards) — this is «conversations with activity in a window», and it
# is answered with connector.history events per chat, so everything it brings lands in threads as scrollback,
# never in triage: pulling the past must not interrupt anybody.
TOPIC_FETCH = "msg.fetch"
# V2-714 — the operator asking a connector for its ADDRESS BOOK, not its messages: «quiero todos mis
# contactos juntos en un sitio». Deliberately its own pair of topics rather than a flavour of `msg.fetch`:
# that one is answered with `connector.history` per chat and lands in conversations, and a contact is not a
# message. The connector answers `connector.contacts` with people and groups already normalised to the
# shape `widgets/contactos/imports.py` folds in — and it NEVER writes to the store itself, which is the
# same boundary `gcontacts.py` keeps.
TOPIC_CONTACTS_ASK = "msg.contacts"
TOPIC_CONTACTS = "connector.contacts"
# The CHAT LIST of a platform — every conversation the account has, newest first, one page at a time —
# independent of what triage kept. Its own pair: a chat row is neither a message (`connector.history`) nor a
# person (`connector.contacts`).
TOPIC_CHATS_ASK = "msg.chats"
TOPIC_CHATS = "connector.chats"
# Creating a GROUP: {platform, ref, name, members: [{to, chatId, name}], text}. Answered with a chat-list row
# for the new group (`connector.chats`) and, when it fails, `msg.send_failed` with the reason.
TOPIC_GROUP = "msg.group"
# The MAILBOX as a mail client sees it (email): {platform, folder, before, limit} asks for one page of a folder's
# headers, {platform, folder, open: uid} for one message whole. Its own pair: a folder row is neither a chat row
# (`connector.chats`) nor scrollback (`connector.history`) — it is the server's folder, unfiltered.
TOPIC_MAILBOX_ASK = "msg.mailbox"
TOPIC_MAILBOX = "connector.mailbox"
TOPIC_MAILBOX_MOVED = "connector.mailbox_moved"   # the mailbox may hold something else now: whoever keeps rows of it looks


def account_ref(platform, own):
    """Scope message links to the authenticated connector account, independently of message content."""
    import hashlib
    return hashlib.sha256(f"{platform}:{own}".encode()).hexdigest()[:24] if own else ""


def v2_enabled() -> bool:
    """Is the stateless v2 path active? Follows the brain (nucleo -> yes) unless explicitly overridden by env
    (`ZAELAR_MSG_V2=0|1`, power-user fallback, NEVER configured by the end user). Connectors and the widget owner
    consult this single predicate to choose the path — zero divergence between pieces."""
    env = os.getenv("ZAELAR_MSG_V2")
    if env is not None:
        return env == "1"
    try:
        from config.v2 import active_brain
        return active_brain() == "nucleo"
    except Exception:
        return False


#: Conversation ids that are a FEED, not a conversation: WhatsApp's statuses and broadcast lists, its channels
#: (V2-847). Read by the platform's own address grammar. A status arrived as a «chat», took the top of the list
#: when fresh, and a reply to «chat 1» went to it. Telegram drops its channels at the source (`history.py`).
FEED_SUFFIXES = ("@broadcast", "@newsletter")


def is_feed(chat_id) -> bool:
    """Is this conversation id a feed (never a person or a group he can talk to)?"""
    return str(chat_id or "").strip().endswith(FEED_SUFFIXES)


def publish_msg(platform: str, msg: dict) -> None:
    """Publish a normalized inbound message. `msg` = {senderName, chatName?, isGroup, body, messageId, chatId,
    senderId} (the SAME shape triage already understood). Loop-agnostic (emit_sync). Never raises. A feed's post is
    not a message to him and is not published (`is_feed`)."""
    if is_feed((msg or {}).get("chatId")):
        return
    import time
    from connectors.messaging import calls
    began = time.monotonic()
    try:
        bus.emit_sync(TOPIC_MSG, {**(msg or {}), "platform": platform})
    except Exception:
        calls.inbound(platform, msg or {}, ok=False, began=began)
        return
    calls.inbound(platform, msg or {}, began=began)       # the arrival itself, on the timeline (never raises)


def publish_status(platform: str, status: str, qr=None, detail=None, own: str = "") -> None:
    """Publish a platform's link state + QR + human message (`detail`) (the widget reflects it in its card: loader
    with detail while connecting, error card with reason if it fails). An account seen linked tells the contacts.
    `own`: the address of the account the connector is signed into on that platform — where «send it to me» goes
    (V2-965); the connector says it, nothing guesses it."""
    if status == "connected":
        __import__("widgets.contactos.sources", fromlist=["_"]).linked_now(platform)
    try:
        bus.emit_sync(TOPIC_STATUS, {"platform": platform, "status": status, "qr": qr, "detail": detail,
                                         **({"own": str(own)} if own else {})})
    except Exception:
        pass


def publish_mark_read(key: dict) -> None:
    """Widget asks to mark-read: {platform, chatId, messageId, senderId}. That platform's connector drains it from
    its `MarkReadInbox` and marks it in its app."""
    try:
        bus.emit_sync(TOPIC_MARK_READ, dict(key or {}))
    except Exception:
        pass


def publish_mark_unread(key: dict) -> None:
    """Widget asks to mark-UNREAD: {platform, chatId, messageId, senderId}. Email drains it and takes \\Seen off."""
    try:
        bus.emit_sync(TOPIC_MARK_UNREAD, dict(key or {}))
    except Exception:
        pass


def publish_reply(key: dict) -> None:
    """Widget asks to SEND a reply (V2-051): {platform, chatId, to, messageId, subject, msgid, text}. That platform's
    connector (email today) drains it from its `ReplyInbox` and sends it in its app (SMTP)."""
    try:
        from connectors.messaging import calls
        calls.handoff(bus, TOPIC_REPLY, dict(key or {}), "queued")
    except Exception:
        pass


class Whole(bytes):
    """A mail that travels in an order. Whoever writes the order down (the log of every event) writes its size, never what it says."""

    def __repr__(self) -> str:
        return f"<a mail of {len(self)} bytes>"

    def __str__(self) -> str:
        return repr(self)


def publish_send(order: dict) -> None:
    """Widget asks to OPEN a conversation and send (V2-683): {ref, platform, to, chatId, text, subject?}.
    That platform's connector drains it from its `SendInbox`, resolves `to` into a real conversation, sends,
    and echoes `connector.msg_out` carrying the same `ref` — which is what binds the new thread to whatever
    asked for it."""
    try:
        from connectors.messaging import calls
        order = dict(order or {})
        if order.get("mail"):
            order["mail"] = Whole(order["mail"])
        calls.handoff(bus, TOPIC_SEND, order, "queued")
    except Exception:
        pass


#: The declared reasons a connector may put on a failed order (`code`): what the platform's refusal MEANS, read by
#: the connector off its own platform's error — a card never matches a platform's error text.
NO_RIGHTS = "cannot_write"          # the platform refused the send because he may not write in that chat
NOT_ADMIN = "not_admin"
IS_OWNER = "is_owner"              # the change was asked on the group's owner, whose role nobody changes             # the platform refused a change to a group because he is not one of its admins
UNCERTAIN = "uncertain"             # it may have left: neither sent nor refused, and whoever ordered it looks for it and says it
NO_CONNECTION = "no_connection"     # the server could not be reached, or went before the text of the message
NO_ACCESS = "no_access"             # it does not let him in
NOT_TO_THEM = "not_to_them"         # it takes nothing for those he wrote to
TOO_BIG = "too_big"
REFUSED = "refused"                 # it said no, and not why
HELD = "held"                       # the one door does not let it out by the road it was given (`connectors/exit`)
FILE_CHANGED = "not_written"        # a file is not the one he said yes to: it has to be prepared again
OTHER_ACCOUNT = "other_account"     # the order was for one that is not the connected one
NO_LINK = "no_link"                 # the group has no invite link to revoke


def publish_send_failed(order: dict, reason: str, code: str = "") -> None:
    """The send did not happen. A failure that only logs reads, from the outside, exactly like a success —
    and the order is NOT requeued: one honest «no pude» beats a message retried forever at somebody. `code`: the
    declared reason, when the connector knows what the refusal means (`NO_RIGHTS`)."""
    try:
        from connectors.messaging import calls
        order = dict(order or {})
        for own in ("_file_ref", "mail"):
            order.pop(own, None)
        calls.handoff(bus, TOPIC_SEND_FAILED, {**order, "reason": str(reason or "")[:300],
                                          **({"code": str(code)} if code else {})}, "failed")
    except Exception:
        pass


def not_sent(order: dict, platform: str, reason: str, line: str, say, code: str = "") -> None:
    """An order that was turned down before it was tried: answered as failed, and he hears it by `say`, the connector's own voice, in the
    language's `line`. It is not kept to leave later."""
    publish_send_failed({**order, "platform": platform}, reason, code)
    from connectors import catalog
    from i18n import langs
    say(str(getattr(langs.current_language(), line)).format(
        platform=catalog.abilities(platform).get("label") or platform,
        name=order.get("name") or order.get("to") or order.get("chatId") or "?"))


def file_changed(order: dict, say=None) -> None:
    """A file of the order is not the one he said yes to. With no `say`, whoever follows the order tells him (a group: its receipt)."""
    why = "held:attachment_changed"
    if say:
        not_sent(order, str(order.get("platform") or ""), why, "send_file_changed", say, FILE_CHANGED)
    else:
        publish_send_failed(order, why, FILE_CHANGED)


class _PlatformInbox:
    """Base: per-platform subscription to a topic; drain() returns (and consumes) ONLY events for ITS platform. Each
    connector creates its own IN ITS LOOP (inside `_loop()`) and drains it on each tick — state does not live in the
    connector (v2 stateless). Events from other platforms are discarded on drain (no leakage)."""

    _TOPIC = ""

    def __init__(self, platform: str):
        self.platform = platform
        self._sub = bus.subscribe(self._TOPIC)
        self._held: list = []            # what `wait` took off the queue to see it arrive: first in line, kept

    def drain(self) -> list[dict]:
        out: list[dict] = [ev for ev in self._held if (ev or {}).get("platform") == self.platform]
        self._held.clear()
        q = self._sub.queue
        while True:
            try:
                ev = q.get_nowait()
            except Exception:
                break
            if (ev or {}).get("platform") == self.platform:
                out.append(ev)
        return out

    def pending(self) -> bool:
        """Is anything waiting (for any platform — `drain` discards the rest)? Lets a polling connector WAKE
        for an on-demand order instead of sleeping through its interval."""
        try:
            return bool(self._held) or not self._sub.queue.empty()
        except Exception:  # noqa: BLE001
            return False

    async def wait(self) -> None:
        """Until something is waiting: a LISTENER's await, no interval. What it takes off the queue to see it arrive is
        held first in line, so `drain` keeps the order and loses nothing; a cancel between the two cannot happen (no
        await in between)."""
        if self.pending():
            return
        self._held.append(await self._sub.queue.get())

    def close(self) -> None:
        try:
            self._sub.close()
        except Exception:
            pass


NAP_STEP_S = 0.5

#: A failed order is re-queued after this: a listener awaits its queue, so a re-queue at once would retry in a loop.
RETRY_AFTER_S = 30.0
#: How many times one order is tried in all; past it, it is dropped and said in the log.
RETRY_MAX = 3


def retry_later(publish, orders) -> None:
    """Re-queue failed `orders` (each through `publish`) `RETRY_AFTER_S` from now, each carrying its attempt count
    (`_attempt`): after `RETRY_MAX` tries in all it is dropped with a log line. The one seam for «retry later» in a
    connector that listens: bounded, never a loop of its own."""
    import asyncio
    later = []
    for o in orders or []:
        n = int((o or {}).get("_attempt") or 1)
        if n >= RETRY_MAX:
            _log.warning(f"{(o or {}).get('platform') or 'connector'}: an order dropped after {n} tries: "
                         f"{ {k: v for k, v in (o or {}).items() if k in ('chatId', 'messageId')} }")
            continue
        later.append({**o, "_attempt": n + 1})
    if later:
        asyncio.get_running_loop().call_later(RETRY_AFTER_S, lambda: [publish(o) for o in later])


async def wait_any(inboxes) -> None:
    """Until one of `inboxes` holds an order — a listener's await on the operator's queues, with no interval at all
    (T-pulse-one-waker). The waits that did not win are cancelled; nothing they took is lost. With no queue at all it
    waits until cancelled: a listener that returned at once would spin."""
    import asyncio
    live = [i for i in inboxes if i is not None]
    if not live:
        await asyncio.Future()                 # no queue: no order can come; waits until cancelled, never spins
    if any(i.pending() for i in live):
        return
    tasks = [asyncio.ensure_future(i.wait()) for i in live]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks:
            t.cancel()


async def nap(total: float, inboxes) -> None:
    """A polling connector's sleep between ticks, cut short the moment one of `inboxes` holds an order: a queued send,
    reply or history fetch is the operator waiting, and it must not wait out the interval. One seam for every
    connector — the interval stays each connector's, the wake is the same."""
    import asyncio
    loop = asyncio.get_running_loop()
    end = loop.time() + max(0.0, float(total))
    while loop.time() < end:
        if any(i is not None and i.pending() for i in inboxes):
            return
        await asyncio.sleep(min(NAP_STEP_S, max(0.0, end - loop.time())))


def publish_archive(key: dict) -> None:
    """Widget asks to ARCHIVE in the real app (V2-543): {platform, chatId, messageId, senderId}. That platform's
    connector (email today) drains it and moves the mail out of the inbox for real."""
    try:
        bus.emit_sync(TOPIC_ARCHIVE, dict(key or {}))
    except Exception:
        pass


def publish_trash(key: dict) -> None:
    """Widget asks to DELETE in the real app (V2-543). Irreversible on the platform side — the widget's action
    is confirm-gated before it ever reaches here."""
    try:
        bus.emit_sync(TOPIC_TRASH, dict(key or {}))
    except Exception:
        pass


class MarkReadInbox(_PlatformInbox):
    """Per-platform subscription to `msg.mark_read`. Replaces `store.take_pending_read(platform)` in the v2 path."""
    _TOPIC = TOPIC_MARK_READ


class MarkUnreadInbox(_PlatformInbox):
    """Per-platform subscription to `msg.mark_unread`."""
    _TOPIC = TOPIC_MARK_UNREAD


class ArchiveInbox(_PlatformInbox):
    """Per-platform subscription to `msg.archive` (V2-543)."""
    _TOPIC = TOPIC_ARCHIVE


class TrashInbox(_PlatformInbox):
    """Per-platform subscription to `msg.trash` (V2-543)."""
    _TOPIC = TOPIC_TRASH


class ReplyInbox(_PlatformInbox):
    """Per-platform subscription to `msg.reply` (V2-051). The connector drains and SENDS the reply in its app."""
    _TOPIC = TOPIC_REPLY


class SendInbox(_PlatformInbox):
    """Per-platform subscription to `msg.send` (V2-683): OPEN a conversation with somebody and write to them."""
    _TOPIC = TOPIC_SEND


class HistoryAskInbox(_PlatformInbox):
    """Per-platform subscription to `msg.history` (V2-546): the widget asking for OLDER messages of one chat."""
    _TOPIC = TOPIC_HISTORY_ASK


class ContactsInbox(_PlatformInbox):
    """Per-platform subscription to `msg.contacts` (V2-714): the operator asking this connector to hand
    over its address book. Answered once with a `connector.contacts` event carrying everything it can see;
    a platform that can only see part of it says so in `partial` rather than pretending to a total."""
    _TOPIC = TOPIC_CONTACTS_ASK


def publish_contacts_ask(platform: str) -> None:
    """Widget asks a connector for its contacts and groups."""
    try:
        bus.emit_sync(TOPIC_CONTACTS_ASK, {"platform": platform})
    except Exception:
        pass


def publish_contacts(platform: str, contacts: list, groups: list, *, partial: bool = False,
                     error: str = "") -> None:
    """A connector answering with its address book, normalised. `partial` is not cosmetic: WhatsApp cannot
    be asked for «everything», it can only report what its socket has told it so far, and a count presented
    as a total when it is not is the class of promise this engine has already paid for three times."""
    try:
        bus.emit_sync(TOPIC_CONTACTS, {"platform": platform, "contacts": list(contacts or []),
                                       "groups": list(groups or []), "partial": bool(partial),
                                       "error": str(error or "")})
    except Exception:
        pass


class FetchInbox(_PlatformInbox):
    """Per-platform subscription to `msg.fetch` (V2-624): the operator asking this connector to PULL now —
    conversations with activity inside a time window. The connector answers with `connector.history` events
    per chat (or one honest error naming what its transport allows)."""
    _TOPIC = TOPIC_FETCH


def publish_fetch(order: dict) -> None:
    """Widget asks a connector to pull recent activity: {platform, since_hours}."""
    try:
        bus.emit_sync(TOPIC_FETCH, dict(order or {}))
    except Exception:
        pass


# ── V2-546 publishers ───────────────────────────────────────────────────────
def publish_msg_out(platform: str, msg: dict) -> None:
    """A message the OPERATOR sent from his own app. Same normalized shape as an inbound one; the widget appends
    it to the conversation and treats the chat as seen. It is deliberately NOT `connector.msg`: that topic feeds
    triage and notification, and being told about one's own message is neither news nor a decision."""
    if is_feed((msg or {}).get("chatId")):
        return
    try:
        from connectors.messaging import calls
        calls.handoff(bus, TOPIC_MSG_OUT, {**(msg or {}), "platform": platform}, "receipt")
    except Exception:
        pass


def publish_read(platform: str, chat_id, upto_ts: float | None = None, ids=None, *, account="") -> None:
    """The operator read this chat somewhere else. `upto_ts` is a WATERMARK (the shape every platform's read
    receipt actually has); `ids` is for the one source that can only speak per-message (IMAP flags)."""
    try:
        bus.emit_sync(TOPIC_READ, {"platform": platform, "chatId": chat_id,
                                   **({"accountId": account} if account else {}), "uptoTs": upto_ts, "ids": list(ids or []) or None})
    except Exception:
        pass


def publish_history_ask(order: dict) -> None:
    """Widget asks a connector for older messages: {platform, chatId, beforeTs, beforeId, limit}."""
    try:
        bus.emit_sync(TOPIC_HISTORY_ASK, dict(order or {}))
    except Exception:
        pass


def publish_history(platform: str, chat_id, msgs: list[dict], complete: bool = False,
                    error: str = "", name: str = "", is_group=None) -> None:
    """A connector answers with older messages. `complete` = it proved there is nothing before these, so the
    widget stops offering the button. `error` travels too: a request that could not be served has to SAY so —
    a silent no-op is indistinguishable from a chat with no history.

    V2-624 — `name`/`is_group` are optional and matter for a thread BORN from a platform-wide fetch: without
    them a group pulled fresh gets named after whichever member spoke first, and a mislabeled thread reads as
    a different conversation. Both default to absent; readers only set what arrives."""
    if is_feed(chat_id):
        return
    try:
        ev = {"platform": platform, "chatId": chat_id,
              "msgs": list(msgs or []), "complete": bool(complete), "error": error or ""}
        if name:
            ev["name"] = str(name)
        if is_group is not None:
            ev["isGroup"] = bool(is_group)
        bus.emit_sync(TOPIC_HISTORY, ev)
    except Exception:
        pass


class ChatsInbox(_PlatformInbox):
    """Per-platform subscription to `msg.chats`: the widget asking for one page of this platform's chat list."""
    _TOPIC = TOPIC_CHATS_ASK


def publish_chats_ask(order: dict) -> None:
    """Widget asks a connector for a page of chats: {platform, before (unix seconds, absent = newest), limit}."""
    try:
        bus.emit_sync(TOPIC_CHATS_ASK, dict(order or {}))
    except Exception as e:  # noqa: BLE001
        _log.warning(f"chat list ask not published: {type(e).__name__}")


def publish_chats(platform: str, chats: list, *, before=None, next_before=None, complete: bool = False,
                  error: str = "", chat_id: str = "", members: dict | None = None) -> None:
    """A connector answering with one page of its chat list. Each row:
    {chatId, name, kind: person|group|channel, unread, ts, preview, mediaType, fromMe, archived, pinned, muted,
    forum, lastId, members}. `next_before` is the cursor for the next page (the connector knows it: Telegram floats
    pinned chats to the top, so «the oldest row of this page» is not it); `complete` = nothing older exists.
    `chat_id` set = the answer to ONE chat's info ask (its `members`), which never moves the list's cursor; `members`
    says what that page is (`offset`, `q`, `total`, `cap`, `hidden`: `store/members.py`)."""
    try:
        chats = [c for c in chats or [] if not (isinstance(c, dict) and is_feed(c.get("chatId")))]
        bus.emit_sync(TOPIC_CHATS, {"platform": platform, "chats": chats, "before": before,
                                    "nextBefore": next_before, "complete": bool(complete),
                                    "error": str(error or ""), **({"chatId": str(chat_id)} if chat_id else {}),
                                    **({"members": dict(members)} if members else {})})
    except Exception as e:  # noqa: BLE001
        _log.warning(f"chat list page not published: {type(e).__name__}")


class GroupInbox(_PlatformInbox):
    """Per-platform subscription to `msg.group`: the operator creating a group on this platform."""
    _TOPIC = TOPIC_GROUP


def publish_group(order: dict) -> None:
    try:
        bus.emit_sync(TOPIC_GROUP, dict(order or {}))
    except Exception as e:  # noqa: BLE001
        _log.warning(f"group order not published: {type(e).__name__}")


class MailboxInbox(_PlatformInbox):
    """Per-platform subscription to `msg.mailbox`: the card asking for a folder page or one message."""
    _TOPIC = TOPIC_MAILBOX_ASK


def publish_mailbox_ask(order: dict) -> None:
    try:
        bus.emit_sync(TOPIC_MAILBOX_ASK, dict(order or {}))
    except Exception as e:  # noqa: BLE001
        _log.warning(f"mailbox ask not published: {type(e).__name__}")


def publish_mailbox(platform: str, answer: dict) -> None:
    """A connector answering a mailbox ask: a page `{folder, folders, rows, before, nextBefore, complete, error}` or
    one message `{folder, open: {...}}`."""
    try:
        bus.emit_sync(TOPIC_MAILBOX, {"platform": platform, **dict(answer or {})})
    except Exception as e:  # noqa: BLE001
        _log.warning(f"mailbox answer not published: {type(e).__name__}")


def publish_mailbox_moved(platform: str) -> None:
    """The server said that something changed, or the line was opened again. It names nothing: who hears it asks."""
    try:
        bus.emit_sync(TOPIC_MAILBOX_MOVED, {"platform": platform})
    except Exception as e:  # noqa: BLE001
        _log.warning(f"mailbox change not published: {type(e).__name__}")
