#
# service/ — WhatsApp connector ENGINE integrated into zaelar (unified store in connectors/messaging). Runs in the
# server lifespan (gated by WA_ENABLED, always-on). Starts the bridge (observe), then LISTENS to its push stream: reads state+QR, triages
# new messages with the SHARED LOCAL model, and WRITES the UNIFIED messaging store
# (widgets/_data/mensajeria.json, platform="whatsapp") — the same one Telegram also writes. Also drains operator
# orders (pending_read for its platform) by calling the bridge (actual mark-read).
#
# Boundary: triage runs in this engine and never through an outside agent (privacy + voice ACP invariant).
#
# FACADE: the inboxes, the dedup sets and the loop live here; the drains, by concern, in the sibling modules, each
# reading this module back at call time (`_svc.…`) — one source.
#
import asyncio

from loguru import logger

from connectors.messaging import ingest, store
from connectors.whatsapp import client, config
from connectors.whatsapp.bridge_proc import bridge

PLATFORM = "whatsapp"

_task: asyncio.Task | None = None
_seen: set[str] = set()          # already shown messageIds (to avoid resurrecting what the operator removed)
_published: set[str] = set()     # v2 stateless: messageIds already published to bus (dedup before widget triage)
_mark_inbox = None               # v2 stateless: msg.mark_read subscription (created in the loop; see ingest.py)
_reply_inbox = None              # V2-521: msg.reply subscription (created in the loop)
_send_inbox = None               # V2-683: msg.send — writing to somebody who has not written
_history_inbox = None            # V2-546: msg.history subscription (created in the loop)
_contacts_inbox = None           # V2-714: msg.contacts subscription
_chats_inbox = None              # msg.chats: one page of the chat list
_group_inbox = None              # msg.group: creating a group
_group_leave_inbox = None        # msg.group_leave: leaving a group
_trash_inbox = None              # msg.trash: a message of ours deleted for everyone (`unsend`)
_unread_inbox = None             # msg.mark_unread: «déjalo como no leído»
_held: list[dict] = []           # V2-854 F4: sends that failed on the LINK, retried once on the next reconnect
_account_id = ""  # Authenticated sender for orders that do not name an existing message.
_connected_at: float = 0.0       # when the bridge last became connected (the retry's trigger)


def enabled() -> bool:
    # UI-MANAGED CONFIG: store (written by the UI when clicking "Connect WhatsApp") wins; if it says nothing, fall
    # back to WA_ENABLED (back-compat / power-user). See config/connectors.py.
    from config import connectors as _store
    return _store.enabled("whatsapp")


def _set_status(status: str, qr=None, detail=None, own: str = "") -> None:
    try:
        if ingest.v2_enabled():
            ingest.publish_status(PLATFORM, status, qr, detail, own=own)   # stateless: widget reflects state+QR+reason
        else:
            store.set_platform_status(PLATFORM, status, qr, detail, own=own)
    except Exception as e:
        logger.debug(f"WhatsApp set_status: {e}")


def _note(text: str) -> None:
    """The result of an order he gave this connector (a send that failed, a fetch done), said once out of turn — a
    matter of his order, never a note in the next turn's prompt (V2-851 F4). The connector seam carries no task id:
    the notice is of kind `whatsapp`, the fact its identity (`task_event.identity`)."""
    from nucleo.events import task_event
    task_event.told(text, kind="whatsapp")


async def _loop() -> None:
    global _mark_inbox, _reply_inbox, _send_inbox, _history_inbox, _contacts_inbox, _chats_inbox, _group_inbox
    global _unread_inbox, _connected_at, _group_leave_inbox, _trash_inbox
    _set_status("starting", None)
    if _contacts_inbox is None:
        _contacts_inbox = ingest.ContactsInbox(PLATFORM)   # V2-714: the address book
    if _chats_inbox is None:
        _chats_inbox = ingest.ChatsInbox(PLATFORM)         # the chat list
    if _group_inbox is None:
        _group_inbox = ingest.GroupInbox(PLATFORM)         # new groups
    if _group_leave_inbox is None:
        from connectors.messaging import group_leave
        _group_leave_inbox = group_leave.GroupLeaveInbox(PLATFORM)   # groups he leaves
    if _trash_inbox is None:
        _trash_inbox = ingest.TrashInbox(PLATFORM)         # messages of ours he takes back
    if _unread_inbox is None:
        _unread_inbox = ingest.MarkUnreadInbox(PLATFORM)   # back to unread
    if ingest.v2_enabled() and _mark_inbox is None:
        _mark_inbox = ingest.MarkReadInbox(PLATFORM)     # subscription in THIS loop (server) -> direct delivery
        _reply_inbox = ingest.ReplyInbox(PLATFORM)       # V2-521: dictated replies, same delivery path
        _send_inbox = ingest.SendInbox(PLATFORM)         # V2-683: opening a conversation
        _history_inbox = ingest.HistoryAskInbox(PLATFORM)  # V2-546: "load previous"
    try:
        await bridge.start()
    except Exception as e:
        # The reason travels to the card. An «off» with no reason is how a bridge that could never start in a
        # container stayed invisible: the card said «Preparando la conexión…» forever.
        logger.error(f"WhatsApp: no se pudo arrancar el bridge: {e}")
        _set_status("error", None, str(e))
        return
    global _demand_task
    if _demand_task is None or _demand_task.done():
        _demand_task = asyncio.create_task(_serve_demands())
    await _listen()


#: A dropped push stream is reopened after this, doubling up to `_BACKOFF_MAX_S` while it keeps dropping.
_BACKOFF_S, _BACKOFF_MAX_S = 2.0, 120.0
_up = asyncio.Event()            # the bridge is connected to WhatsApp: his orders are served only then
_demand_task: "asyncio.Task | None" = None


async def _listen() -> None:
    """The connector LISTENS (T-pulse-one-waker): the bridge pushes (`client.events`) and each burst drains what it
    names. A stream that drops is reopened with a growing backoff, through `bridge.start` (which relaunches a bridge
    that died and reuses one that answers)."""
    backoff = _BACKOFF_S
    while True:
        try:
            async for kinds in client.events():
                backoff = _BACKOFF_S
                try:
                    await _on_event(kinds)
                except Exception as e:  # noqa: BLE001 — one bad pass never closes the stream
                    logger.debug(f"WhatsApp event {sorted(kinds)}: {e}")
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 — the line dropped: reopen it, a little later each time
            logger.info(f"WhatsApp: push stream dropped ({type(e).__name__}); reopening in {int(backoff)} s")
        _up.clear()
        _set_status("connecting", None)
        await asyncio.sleep(backoff)
        backoff = min(_BACKOFF_MAX_S, backoff * 2)
        try:
            await bridge.start()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"WhatsApp: bridge not restarted: {e}")


async def _on_event(kinds: set) -> None:
    """One burst from the bridge. `open` (a fresh stream) and a connect drain everything once: what queued while
    nobody listened."""
    global _connected_at, _account_id
    full = "open" in kinds
    if full or "status" in kinds:
        h = await client.health()
        _account_id = ingest.account_ref(PLATFORM, (h or {}).get("me"))
        if (h or {}).get("status") != "connected":
            _up.clear()
            _set_status("connecting", (h or {}).get("qr"))
            if _held:
                await retry_held(0.0)              # nothing is sent while down; an expired hold is still said
            return
        if not _up.is_set():
            import time as _time
            logger.info("WhatsApp conectado — escuchando tu buzón")
            _connected_at, full = _time.time(), True
            _up.set()
            _background_row()
        _set_status("connected", None, own=str((h or {}).get("me") or ""))   # its own chat: «to me»
    if not _up.is_set():
        return
    for kind, fn in (("messages", _ingest_new), ("reads", _drain_external_reads), ("sync", _drain_sync),
                     ("contacts", _drain_contact_changes)):
        if full or kind in kinds:
            try:
                await fn()
            except Exception as e:  # noqa: BLE001
                logger.debug(f"WhatsApp {kind}: {e}")
    if _held:
        await retry_held(_connected_at)        # after the inbound pass: the record has the phone's echoes


def _background_row() -> None:
    """A catch-up of the address book's changes and the pairing history by the pulse (the one waker), on the cadence
    the connector declares under `background` (`connectors/catalog/whatsapp.json`): both are pushed (`contacts`,
    `sync`), and this row only covers a notice lost with a dropped stream."""
    from connectors import catalog
    from nucleo.pulse import syncs
    spec = next((m.get("background") for m in catalog.load_manifests() if m.get("id") == PLATFORM), None)
    syncs.register(f"connector:{PLATFORM}", syncs.every_s(spec) or 8 * 3600, _background)


async def _background() -> None:
    if not _up.is_set():
        return
    await _drain_contact_changes()
    await _drain_sync()


def hold_row() -> None:
    """A send held on a link failure is retried, or said expired, by the pulse (the one waker) every `SETTLE_S`, with
    or without traffic on the bridge; the row goes once nothing is held (V2-854 F4, T-pulse-one-waker)."""
    from nucleo.pulse import syncs
    from connectors.whatsapp.service import outbound
    syncs.register(f"connector:{PLATFORM}:held", outbound.SETTLE_S, _held_turn, empty=lambda changed: not changed)


async def _held_turn() -> bool:
    from nucleo.pulse import syncs
    before = len(_held)
    await retry_held(_connected_at if _up.is_set() else 0.0)
    if not _held:
        syncs.unregister(f"connector:{PLATFORM}:held")
    return len(_held) != before


def _orders() -> tuple:
    return (_mark_inbox, _reply_inbox, _send_inbox, _history_inbox, _contacts_inbox, _chats_inbox, _group_inbox,
            _group_leave_inbox, _trash_inbox, _unread_inbox)


async def _serve_demands() -> None:
    """His orders, served the moment they arrive while the bridge is connected (a LISTENER: it awaits his queues and
    the connection, no interval). What he waits on (a reply, a send, older messages) goes first."""
    while True:
        await _up.wait()
        try:
            await ingest.wait_any(_orders())
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 — one failed wait never ends the listener
            logger.warning(f"WhatsApp: waiting for an order failed: {e!r}")
            await asyncio.sleep(_BACKOFF_S)    # a failure that repeats does not spin the event loop
        if not _up.is_set():
            continue
        for what, fn in (("reads", _drain_reads), ("replies", _drain_replies), ("sends", _drain_sends),
                         ("history", _drain_history), ("contacts", _drain_contacts), ("chats", _drain_chats),
                         ("groups", _drain_groups), ("group leaves", _drain_group_leaves), ("unsends", _drain_unsends),
                         ("unread", _drain_unread)):
            try:
                await fn()
            except Exception as e:  # noqa: BLE001
                logger.debug(f"WhatsApp {what}: {e}")


def start() -> None:
    """Start the engine as a background task (call from server lifespan if WA_ENABLED=1)."""
    global _task
    if not enabled():
        _set_status("off", None)
        logger.info("WhatsApp: desactivado (WA_ENABLED!=1)")
        return
    if _task and not _task.done():
        return
    _task = asyncio.create_task(_loop())
    logger.info("WhatsApp: motor arrancado")


async def stop() -> None:
    global _task, _demand_task
    for t in (_task, _demand_task):
        if t:
            t.cancel()
    _task = _demand_task = None
    _up.clear()
    from nucleo.pulse import syncs
    syncs.unregister(f"connector:{PLATFORM}")
    syncs.unregister(f"connector:{PLATFORM}:held")
    await bridge.stop()


# The drains by concern; the loop and the tests reach them here.
from connectors.whatsapp.service.inbound import (  # noqa: E402
    _drain_external_reads, _drain_history, _history_entry, _ingest_new, _origin)
from connectors.whatsapp.service.directory import (  # noqa: E402
    _chat_row, _drain_chats, _drain_contact_changes, _drain_contacts, _drain_groups, _drain_reads, _drain_sync,
    _drain_unread, _wa_person)
from connectors.whatsapp.service.leave import _drain_group_leaves, _drain_unsends  # noqa: E402
from connectors.whatsapp.service.outbound import (  # noqa: E402
    _drain_replies, _drain_sends, _echo_sent, _jid, _send, retry_held)
