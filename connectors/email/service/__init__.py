#
# connectors/email/service — Email connector ENGINE integrated into zaelar (V2-051). Runs IN PROCESS in the server
# lifespan (UI-gated), as an asyncio task. Email is the CLEANEST of the three connectors: pure stdlib
# (imaplib/smtplib), NO Node bridge (WhatsApp), and no third-party lib (Telethon). Network logic lives in `mailbox/`
# and ALWAYS runs in asyncio.to_thread (IMAP/SMTP block) → never clogs the server event loop.
#
# Flow (stateless v2 production path, BRAIN=nucleo): IMAP/SMTP login → LISTEN to INBOX (IMAP IDLE; BODY.PEEK, does
# not mark read; a server without IDLE is refreshed by the pulse)
# → publish NEW emails to the messaging widget (connector.msg), which triages/saves/notifies. Drains:
#   · msg.mark_read (MarkReadInbox) → mailbox.mark_seen (marks \Seen in IMAP).
#   · msg.reply      (ReplyInbox)   → mailbox.send_reply (SMTP with In-Reply-To/References threading).
# Direct path (when the v2 ingest is off): triages with the shared classifier and writes the store like WhatsApp/Telegram.
#
# This module is the FACADE (refactor2710-13): state, loop and lifecycle live here; the drains (`inbound`, `orders`,
# `history`) are imported back and called through these globals, so patching `service._drain_fetch` governs the loop.
#
import asyncio

from loguru import logger

from connectors.email import config
from connectors.messaging import ingest, store

PLATFORM = "email"

_task: asyncio.Task | None = None
_seen: set[str] = set()          # already-seen IMAP UIDs (seeded on connect → only triage NEW email)
_published: set[str] = set()     # v2: UIDs already published to the bus (dedup before triage in the widget)

#: How many of the UNREAD backlog are handed to the widget on connect. A triage surface is a list somebody
#: READS; the rest of the mailbox stays in the mailbox, and the total travels as a fact instead (V2-606).
BACKFILL = 30

_unread_total: int = -1          # UNSEEN in INBOX at the last connect. -1 = not measured (never guessed as 0).


def _set_unread_total(n: int) -> None:
    global _unread_total
    _unread_total = int(n)


def seed_from_mailbox(mb) -> int:
    """Decide what the widget may EVER see, and record how much mail is really waiting. Returns the unread total.

    V2-606. This used to be `_seen.update(mb.all_uids())` inline in `_loop`, under the comment «only triage email
    that arrives AFTER connecting» — so the widget could only ever show mail that arrived after the connector
    started, and `_seen` lives in memory, so every restart moved that line forward again. Measured on the
    operator's real mailbox: **1110 in INBOX, 1088 UNSEEN**, all 1110 declared already-seen on connect. The
    connector authenticated, reported «Conectado» and showed him nothing, forever.

    The line is drawn where the operator already draws it: mail he has READ is dealt with and does not come back;
    mail he has NOT read is the thing he is asking to see.

    A triage surface is not a mailbox, so only the most recent `BACKFILL` unread are handed over — and that is
    exactly why the TOTAL is recorded. Silently hiding the other thousand is the failure being replaced; the
    count is what lets the agent say «tienes 1088 sin leer» instead of «no tienes mensajes nuevos sin leer»,
    which is what it said, over a full inbox (session `43b7bf79`).

    A FUNCTION and not four lines inside `_loop` because `_loop` connects to a real server: with the decision in
    there, a test can only re-implement it, and a re-implementation proves the test works, not the product. Three
    disarms came back green before this was extracted.
    """
    read, unread = mb.inbox_split()
    if _where.get("address") != str(getattr(mb, "address", "") or "").strip():
        _seen.clear()
        _published.clear()
    if not _resume_from_cursor(mb, read, unread):
        _seen.update(read)
        if len(unread) > BACKFILL:
            _seen.update(unread[:-BACKFILL])
        logger.info(f"Email: {len(unread)} sin leer en INBOX; entran los {min(len(unread), BACKFILL)} más recientes")
    _set_unread_total(len(unread))
    return len(unread)


#: The mailbox this process reads, as the cursor knows it: its address and INBOX's `UIDVALIDITY` (V2-872 F2).
_where: dict = {"address": "", "validity": None, "pending": None}


def _resume_from_cursor(mb, read, unread) -> bool:
    """Seed from where an EARLIER process left this mailbox (`connectors/email/cursor.py`). True when it applied.

    Everything at or under the cursor was dealt with before and is seen; everything above it arrived since — while the
    engine slept too — and is handed over, read on his phone or not: the cursor says what THIS engine has dealt with,
    the server's flags say what HE has read, and a rule over arriving mail must see every message once. Bounded like the
    first connect (`BACKFILL` newest). No cursor, a renumbered folder or a non-numeric UID: False, first-connect rules."""
    from connectors.email import cursor
    address = str(getattr(mb, "address", "") or "").strip()
    _where.update(address=address, validity=None, pending=None)
    if not address or not hasattr(mb, "inbox_validity"):
        return False
    validity = mb.inbox_validity()
    _where["validity"] = validity
    parts = cursor.split(cursor.load(address), validity, set(read) | set(unread))
    if parts is None:
        return False
    old, new = parts
    _seen.update(old)
    if len(new) > BACKFILL:
        _seen.update(new[:-BACKFILL])
    logger.info(f"Email: {len(new)} new since the last process (cursor); {min(len(new), BACKFILL)} handed over")
    return True


def advance_cursor() -> None:
    """Move the mailbox's cursor to what an EARLIER poll handed over (called once per poll, after it).

    It TRAILS delivery on purpose: the value saved is what `_seen` held a whole poll earlier, so everything under it was
    published at least one poll interval ago and consumed from the bus (the triage batch, the event router) — a cursor
    written at publish time would lose a message to a stop in between. A stop inside that window re-delivers at most
    the last poll or two, and both consumers drop a message they already took before any model call."""
    from connectors.email import cursor
    address, validity = _where.get("address"), _where.get("validity")
    if not address or not validity:
        return
    nums = cursor.numeric(_seen)
    high = nums[-1] if nums else None
    if _where.get("pending") is not None:
        cursor.save(address, validity, _where["pending"])
    _where["pending"] = high


def unread_total() -> int:
    """UNSEEN messages in the operator's INBOX as of the last connect, or -1 if we have not measured it.

    -1 and 0 are DIFFERENT and the difference is the whole point: «no lo sé» must never render as «no tienes
    ninguno», which is the sentence the agent said over 1088 unread mails.
    """
    return _unread_total


async def reseed() -> int:
    """Forget this connector's own memory of what it already delivered — called when Reset blanks the widget's
    store, so mail this connector handed over once does not become invisible FOREVER.

    `_seen`/`_published` are populated once at connect (`seed_from_mailbox`) and again on every real delivery
    (`_ingest_new`), and are otherwise cleared ONLY by `stop()` (a full disconnect). Reset
    (`widgets/reset.py` → `widgets/mensajeria/data.py::blank()`) wipes the widget's `items` AND its durable
    `taken` ledger, but it is a WIDGET-side operation and never touches a connector's own process state — so a
    message this connector already delivered once stays in `_seen` forever, and `fetch_new(seen=_seen, ...)`
    (`mailbox/reads.py`) skips it on every future poll. The widget forgot it; the connector still insists it was
    already handed over — genuinely unread mail vanishes from view until the engine restarts (which is the only
    thing that currently calls `stop()`).

    Measured live on the operator's engine: 1081 real unread in Gmail, zero reaching the widget, `taken` holding
    no `email:*` entry at all — exactly this. Releases only the most recent `BACKFILL` unread, the SAME shape
    `seed_from_mailbox` already produces on a fresh connect, so this cannot flood the widget with the whole
    backlog at once; the next poll tick's `_ingest_new` redelivers them normally, straight into the
    freshly-blanked store."""
    if not (_task and not _task.done()):
        return -1
    mb = config.mailbox()
    if mb is None:
        return -1
    ok, why = await asyncio.to_thread(mb.test_connection)
    if not ok:
        return -1
    read, unread = await asyncio.to_thread(mb.inbox_split)
    recent = set(unread[-BACKFILL:])
    _seen.difference_update(recent)
    _published.difference_update(recent)
    _set_unread_total(len(unread))
    return len(unread)
_shown: set[str] = set()         # direct path: messageIds already surfaced
_mark_inbox = None               # v2: msg.mark_read subscription (created in THIS loop)
_reply_inbox = None              # v2: msg.reply subscription (created in THIS loop)
_send_inbox = None               # V2-683: msg.send — writing to somebody who has not written
_unread_inbox = None             # msg.mark_unread — put a mail back to unread (the rehearsal rule)
_archive_inbox = None            # V2-543: msg.archive subscription
_trash_inbox = None              # V2-543: msg.trash subscription
_history_inbox = None            # V2-546: msg.history subscription ("load previous")
_fetch_inbox = None              # V2-624: msg.fetch subscription (platform-wide pull)
_mailbox_inbox = None            # msg.mailbox subscription (a folder page, or one message, for the card)


def enabled() -> bool:
    return config.enabled()


def _set_status(status: str, qr=None, detail=None) -> None:
    try:
        if ingest.v2_enabled():
            ingest.publish_status(PLATFORM, status, qr, detail, own=config.address())   # the account: «to me»
        else:
            store.set_platform_status(PLATFORM, status, qr, detail, own=config.address())
    except Exception as e:
        logger.debug(f"Email set_status: {e}")


# The drains, imported back under their names (see the header): `_refresh` and `_serve_demands` call these GLOBALS.
from .errors import _auth_failure_hint, _friendly_error  # noqa: E402,F401
from .history import _drain_fetch, _drain_history, _drain_mailbox  # noqa: E402
from .inbound import (  # noqa: E402,F401
    MIRROR_RECENT_S, _ingest_new, _media_dir, _poll_external_flags, _reread_first_page, on_screen, pages_to_reread)
from .orders import _drain_disposals, _drain_reads, _drain_replies, _drain_sends, _drain_unreads  # noqa: E402


async def _loop() -> None:
    global _mark_inbox, _reply_inbox, _send_inbox, _archive_inbox, _trash_inbox, _history_inbox, _fetch_inbox
    global _unread_inbox, _mailbox_inbox
    _set_status("starting", None, "Conectando con el servidor de correo…")
    mb = config.mailbox()
    if mb is None:
        _set_status("no_creds", None, "Faltan datos: dirección de correo y contraseña de aplicación.")
        logger.warning("Email: faltan credenciales (dirección/app-password/IMAP/SMTP) — el widget lo indicará")
        return
    _set_status("starting", None, f"Verificando IMAP y SMTP de {config.imap_host()}… (puede tardar unos segundos)")
    ok, why = await asyncio.to_thread(mb.test_connection)
    if not ok:
        logger.error(f"Email: no pude conectar: {why}")
        _set_status("error", None, _friendly_error(why))     # 'error' (not 'no_creds'): configured but failed → card with reason + retry
        return
    await asyncio.to_thread(seed_from_mailbox, mb)
    if ingest.v2_enabled():
        if _mark_inbox is None:
            _mark_inbox = ingest.MarkReadInbox(PLATFORM)
        if _reply_inbox is None:
            _reply_inbox = ingest.ReplyInbox(PLATFORM)
        if _send_inbox is None:
            _send_inbox = ingest.SendInbox(PLATFORM)
        if _unread_inbox is None:
            _unread_inbox = ingest.MarkUnreadInbox(PLATFORM)
        if _archive_inbox is None:
            _archive_inbox = ingest.ArchiveInbox(PLATFORM)
        if _trash_inbox is None:
            _trash_inbox = ingest.TrashInbox(PLATFORM)
        if _history_inbox is None:
            _history_inbox = ingest.HistoryAskInbox(PLATFORM)
        if _fetch_inbox is None:
            _fetch_inbox = ingest.FetchInbox(PLATFORM)
        if _mailbox_inbox is None:
            _mailbox_inbox = ingest.MailboxInbox(PLATFORM)
    _set_status("connected", None, f"Conectado como {config.address()}.")
    logger.info(f"Email conectado ({config.address()}) — escuchando tu buzón")
    global _demand_task
    if (_demand_task is None or _demand_task.done()) and any(i is not None for i in _on_demand()):
        _demand_task = asyncio.create_task(_serve_demands(mb))
    await _listen(mb)


async def _refresh(mb) -> None:
    """What the mailbox holds now: new mail in, then what he did in his own client to what the card shows — one IMAP
    login for both (V2-950 L4). Run on every change IDLE reports and on every (re)connect, so mail that arrived while
    nothing listened comes in too."""
    from connectors.email import idle
    token, holder = mb.begin_poll()
    try:
        try:                                     # BEFORE the read: what arrives after it is past it (`idle.wait_change`)
            _where["uidnext"] = await asyncio.to_thread(idle.uidnext_now, mb)
        except Exception as e:  # noqa: BLE001 — unknown: the IDLE's own early report still covers the gap
            _where["uidnext"] = None
            logger.debug(f"Email: UIDNEXT unread: {e!r}")
        for what, fn in (("ingest", _ingest_new), ("flags", _poll_external_flags)):
            try:
                await fn(mb)
            except Exception as e:  # noqa: BLE001 — each step its own failure
                logger.debug(f"Email {what} (refresh): {e}")
    finally:
        await asyncio.to_thread(mb.close_poll, mb.end_poll(token, holder))
        ingest.publish_mailbox_moved(PLATFORM)


#: A broken IDLE line is reopened after this, doubling up to `_BACKOFF_MAX_S` while it keeps breaking.
_BACKOFF_S, _BACKOFF_MAX_S = 2.0, 300.0
_idle_hold: dict = {}            # the IDLE socket, so `stop` can close it from this side


async def _listen(mb) -> None:
    """The connector LISTENS (IMAP IDLE, `connectors/email/idle.py`; T-pulse-one-waker): a refresh at every
    (re)connect and at every change the server reports, nothing in between. The cursor (R30) still trails delivery: it
    advances on each refresh. A server without IDLE gets a row in the pulse's sync table (`_poll_without_idle`)."""
    from connectors.email import idle
    backoff = _BACKOFF_S
    while True:
        await _refresh(mb)
        try:
            got = await asyncio.to_thread(idle.wait_change, config.mailbox() or mb, idle.RENEW_S, _idle_hold,
                                          _where.get("uidnext"))
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 — the line broke: reopen it, a little later each time
            logger.info(f"Email: IDLE line broke ({type(e).__name__}); reopening in {int(backoff)} s")
            await asyncio.sleep(backoff)
            backoff = min(_BACKOFF_MAX_S, backoff * 2)
            continue
        backoff = _BACKOFF_S
        if got == idle.UNSUPPORTED:
            _poll_without_idle(mb)
            return


def _poll_without_idle(mb) -> None:
    """A server that cannot IDLE is refreshed by the pulse (the one waker) on the connector's declared `background`
    cadence (`connectors/catalog/email.json`), never by a loop of its own."""
    from connectors import catalog
    from nucleo.pulse import syncs
    spec = next((m.get("background") for m in catalog.load_manifests() if m.get("id") == PLATFORM), None)
    every = syncs.every_s(spec) or int(config.poll_interval())
    syncs.register(f"connector:{PLATFORM}", every, lambda: _refresh(mb))
    logger.info(f"Email: the server has no IMAP IDLE; the pulse refreshes it every {every} s")


def _on_demand() -> tuple:
    """Every queue the operator's orders arrive on: a send, a history order, a pull, a folder page, a read, a reply,
    a disposal, an unread."""
    return (_history_inbox, _send_inbox, _fetch_inbox, _mailbox_inbox, _mark_inbox, _reply_inbox, _archive_inbox,
            _trash_inbox, _unread_inbox)


_demand_task: "asyncio.Task | None" = None


def takes_orders() -> bool:
    """Is somebody there to take an order now? One given to nobody would be neither done nor answered."""
    return _demand_task is not None and not _demand_task.done()


async def _serve_demands(mb) -> None:
    """The operator's orders, served the moment they arrive (a LISTENER: it awaits his queues, no interval). Each drain
    opens its own IMAP/SMTP connection, so it runs beside the IDLE line; a queue is taken once, so nothing is done
    twice. What he waits on (a send, a history, a pull, a folder page) goes first."""
    while True:
        try:
            await ingest.wait_any(_on_demand())
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 — one failed wait never ends the listener; the drains below run anyway
            logger.warning(f"Email: waiting for an order failed: {e!r}")
            await asyncio.sleep(_BACKOFF_S)        # a failure that repeats does not spin the event loop
        for what, fn in (("sends", _drain_sends), ("history", _drain_history), ("fetch", _drain_fetch),
                         ("mailbox", _drain_mailbox), ("reads", _drain_reads), ("replies", _drain_replies),
                         ("disposals", _drain_disposals), ("unreads", _drain_unreads)):
            try:
                await fn(mb)
            except Exception as e:  # noqa: BLE001
                logger.debug(f"Email {what} (on demand): {e}")


def start() -> None:
    """Start the engine as a background task (server lifespan, if the connector is enabled from the UI)."""
    global _task
    if not enabled():
        _set_status("off", None)
        logger.info("Email: desactivado")
        return
    if not config.has_credentials():
        _set_status("no_creds", None, "Faltan datos: dirección de correo y contraseña de aplicación.")
        logger.warning("Email: activado pero faltan credenciales — el widget mostrará el formulario")
        return
    if _task and not _task.done():
        return
    _task = asyncio.create_task(_loop())
    logger.info("Email: motor arrancado")


async def stop() -> None:
    global _task, _mark_inbox, _reply_inbox, _send_inbox, _archive_inbox, _trash_inbox, _unread_inbox
    global _demand_task
    if _task:
        _task.cancel()
        _task = None
    if _demand_task:
        _demand_task.cancel()
        _demand_task = None
    sock = _idle_hold.get("sock")
    if sock is not None:                         # the IDLE thread is blocked on it: closing it lets the thread end
        try:
            sock.close()
        except OSError as e:
            logger.debug(f"Email: IDLE socket close: {e!r}")
    from nucleo.pulse import syncs
    syncs.unregister(f"connector:{PLATFORM}")
    for inbox in (_mark_inbox, _reply_inbox, _send_inbox, _archive_inbox, _trash_inbox, _unread_inbox):
        try:
            if inbox is not None:
                inbox.close()
        except Exception:
            pass
    _mark_inbox = _reply_inbox = _send_inbox = _archive_inbox = _trash_inbox = _unread_inbox = None
    _seen.clear()
    _where.update(address="", validity=None, pending=None)
    _set_unread_total(-1)
    _published.clear()
    _shown.clear()
