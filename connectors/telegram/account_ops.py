#
# account_ops.py — what the operator does with his Telegram ACCOUNT beyond reading and replying: the chat list
# (`msg.chats`), creating and leaving a group (`msg.group`, `msg.group_leave`), «mark as unread»
# (`msg.mark_unread`), sending files, and the history walk's tick. Extracted from service.py when it crossed the size ratchet — split along a real seam, never a
# raised ceiling. Every function reads the connection and the inboxes from `service` AT CALL TIME (`_svc.…`), so
# the loop that owns them, and a test that replaces them, stay the single source.
#
import time

from loguru import logger

from connectors.messaging import ingest, store
from connectors.telegram import service as _svc


async def _drain_unread() -> None:
    """Put dialogs back to unread («déjalo como no leído»), as the app's «Mark as unread» does."""
    if _svc._unread_inbox is None:
        return
    from telethon.tl.functions.messages import MarkDialogUnreadRequest
    from telethon.tl.types import InputDialogPeer
    for k in _svc._unread_inbox.drain():
        try:
            peer = await _svc._client.get_input_entity(int(k.get("chatId")))
            await _svc._client(MarkDialogUnreadRequest(peer=InputDialogPeer(peer), unread=True))
            logger.info(f"Telegram: chat {k.get('chatId')} marcado como no leído")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Telegram: no pude marcar como no leído {k.get('chatId')}: {e}")
            _svc._note(f"[SISTEMA] No pude dejar como no leído ese chat de Telegram ({e}). Díselo al operador.")


async def _members(order: dict, peers: list, name: str) -> None:
    """Add people to a group of his, or remove them (`kick_participant`); the group's chat row echoed with the order's
    `ref` is its receipt, and a failure is said once, plainly."""
    from telethon.tl.functions.channels import InviteToChannelRequest
    cid = str(order.get("chatId") or "")
    try:
        group = await _svc._client.get_input_entity(int(cid) if cid.lstrip("-").isdigit() else cid)
        if order["op"] == "add":
            await _svc._client(InviteToChannelRequest(group, peers))
        else:
            for peer in peers:
                await _svc._client.kick_participant(group, peer)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Telegram: no pude cambiar los miembros de {name}: {e}")
        ingest.publish_send_failed(order, "Telegram refused to change the group")
        return
    ingest.publish_chats("telegram", [{"chatId": cid, "name": name, "kind": "group", "ts": time.time(),
                                        "preview": "", "ref": str(order.get("ref") or "")}])   # the order's echo


async def _drain_groups() -> None:
    """Create the groups the operator asked for, as Telegram's «New group» does today: a supergroup with these
    people invited. Members arrive resolved (an id we hold, or a @username / phone Telethon resolves)."""
    if _svc._group_inbox is None:
        return
    from telethon.tl.functions.channels import CreateChannelRequest, InviteToChannelRequest
    for order in _svc._group_inbox.drain():
        name = str(order.get("name") or "").strip()[:128]
        if order.get("op") == "edit":                  # its name, description, a role, its link revoked (V2-955 M5c)
            from connectors.telegram import group_edit
            await group_edit.edit(order, _svc._client, _chat_info)
            continue
        peers, unknown = [], []
        for m in order.get("members") or []:         # each one on its own: one Telegram cannot reach is NAMED
            cid = str((m or {}).get("chatId") or "").strip()
            ref = int(cid) if cid.lstrip("-").isdigit() else str((m or {}).get("to") or "").strip()
            try:
                if ref:
                    peers.append(await _svc._client.get_input_entity(ref))
            except Exception as e:  # noqa: BLE001 — an id this session never met, a handle that does not exist
                logger.warning(f"Telegram: no encuentro a {ref} para el grupo {name}: {e}")
                unknown.append(str((m or {}).get("name") or (m or {}).get("to") or ref))
        if unknown:
            ingest.publish_send_failed(order, "Telegram cannot reach " + ", ".join(unknown))
            continue
        if order.get("op") in ("add", "remove"):       # who is in one of his groups: the same order, its group named
            await _members(order, peers, name)
            continue
        try:
            res = await _svc._client(CreateChannelRequest(title=name, about="", megagroup=True))
            channel = res.chats[0]
            if peers:
                await _svc._client(InviteToChannelRequest(channel, peers))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Telegram: no pude crear el grupo {name}: {e}")
            ingest.publish_send_failed(order, "Telegram refused to create it")   # the receipt: his ONE line
            continue
        from telethon import utils
        gid = utils.get_peer_id(channel)
        logger.info(f"Telegram: grupo creado {gid} con {len(peers)} miembro(s)")
        ingest.publish_chats("telegram", [{"chatId": str(gid), "name": name, "kind": "group", "created": time.time(),
                                            "ts": time.time(), "preview": "", "ref": str(order.get("ref") or "")}])
        text, files = str(order.get("text") or "").strip(), order.get("attachments") or []
        if text or files:
            try:
                await _send(gid, text, files)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"Telegram: grupo creado, primer mensaje no enviado: {e}")
        # INI-071 B9: no success note — the chat row above is the receipt the circuit confirms (one act, one door)


async def _drain_group_leaves() -> None:
    """Leave the groups the operator asked to leave, as Telegram's «Delete and leave» does: Telethon's
    `delete_dialog` leaves a group or channel and removes the dialog from his list. Told once on failure."""
    if _svc._group_leave_inbox is None:
        return
    from connectors.messaging import group_leave

    async def _leave_one(chat_id: str) -> None:
        entity = await _svc._client.get_input_entity(int(chat_id) if chat_id.lstrip("-").isdigit() else chat_id)
        await _svc._client.delete_dialog(entity)

    for order in _svc._group_leave_inbox.drain():
        left, failed = await group_leave.leave_each("telegram", order, _leave_one)
        logger.info(f"Telegram: left {len(left)} group(s), {len(failed)} failed")
        # the order's receipt (`group_leave.leave_each` → `msg.send_failed`, naming each group) is the ONE line he hears


async def _walk_tick() -> None:
    """The history walk (backfill.py): one page per tick, on its own task."""
    from connectors.telegram import backfill as _backfill
    await _backfill.walker.tick(_svc._client)


def can_write(entity) -> bool | None:
    """May HE post in this chat, as Telegram's own entity says (V2-955 M5a)? None when it does not say (a person, an
    unknown kind). A channel: its creator or an admin with the right to post. A group: not banned from sending, by
    his own restriction or the group's default — an admin is never."""
    if entity is None or not (hasattr(entity, "default_banned_rights") or hasattr(entity, "broadcast")):
        return None
    if getattr(entity, "left", False) or getattr(entity, "deactivated", False):
        return False
    if getattr(entity, "creator", False):
        return True
    admin = getattr(entity, "admin_rights", None)
    if getattr(entity, "broadcast", False):
        return bool(admin and getattr(admin, "post_messages", False))
    if admin:
        return True
    return not any(r is not None and getattr(r, "send_messages", False)
                   for r in (getattr(entity, "banned_rights", None), getattr(entity, "default_banned_rights", None)))


def _writable(entity) -> dict:
    cw = can_write(entity)
    return {} if cw is None else {"can_write": cw, "can_write_at": time.time()}


def _dialog_row(dialog) -> dict:
    """One dialog in the platform-agnostic shape of `ingest.publish_chats`."""
    msg = dialog.message
    mtype = _svc._tg_media_type(msg) if msg is not None else None
    kind = "channel" if dialog.is_channel and not dialog.is_group else ("group" if dialog.is_group else "person")
    muted = False
    try:
        until = dialog.dialog.notify_settings.mute_until
        muted = bool(until) and (until.timestamp() if hasattr(until, "timestamp") else float(until)) > time.time()
    except Exception as e:  # noqa: BLE001 — a dialog without notify settings is simply not muted
        logger.debug(f"Telegram dialog mute state unreadable: {type(e).__name__}")
    return {"chatId": str(dialog.id), "name": dialog.name or "", "kind": kind,
            "unread": int(dialog.unread_count or 0), "ts": dialog.date.timestamp() if dialog.date else 0.0,
            "preview": ((getattr(msg, "message", "") or "") if msg is not None else "")[:160],
            "mediaType": mtype or "", "fromMe": bool(getattr(msg, "out", False)),
            "archived": bool(getattr(dialog, "archived", False)), "pinned": bool(dialog.pinned), "muted": muted,
            "forum": bool(getattr(dialog.entity, "forum", False)),
            "lastId": str(getattr(msg, "id", "") or ""), **_writable(dialog.entity)}


def _page() -> int:
    """A page of a group's members, as this platform's catalogue entry declares it (`abilities.members.page`)."""
    from connectors import catalog
    try:
        return max(1, int((catalog.abilities("telegram").get("members") or {}).get("page") or 50))
    except (TypeError, ValueError):
        return 50


def _member(u) -> dict:
    role = type(getattr(u, "participant", None)).__name__
    name = " ".join(x for x in (getattr(u, "first_name", "") or "", getattr(u, "last_name", "") or "") if x)
    return {"id": str(u.id), "phone": str(getattr(u, "phone", "") or ""), "handle": str(getattr(u, "username", "") or ""),
            "name": name, "admin": "owner" if "Creator" in role else ("admin" if "Admin" in role else ""),
            **({"me": True} if getattr(u, "is_self", False) else {})}


async def _chat_info(cid: str, ask: dict | None = None) -> None:
    """One PAGE of a group's members as Telegram lists them, answered as its chat-list row (`members`) through the door
    a page of chats answers by, with what the page is (`ingest.publish_chats(members=)`): the group's total, the
    offset it continues from, or the search it answers (Telegram searches a group's participants on its side). A
    group whose members Telegram does not let him list — a broadcast channel he does not administer, a group that
    hides them — answers `hidden`, never an empty list; fewer rows than asked short of the total is the platform's
    cap, said with its number. The library pages only from the start, so a later page is read from 0 and its tail
    kept — bounded by what one chat may keep."""
    ask = ask if isinstance(ask, dict) else {}
    q, offset, size = str(ask.get("q") or "").strip(), max(0, int(ask.get("offset") or 0)), _page()
    info, members, entity = {**({"q": q} if q else {}), **({"offset": offset} if offset else {})}, [], None
    try:
        group = await _svc._client.get_input_entity(int(cid) if cid.lstrip("-").isdigit() else cid)
        try:
            entity = await _svc._client.get_entity(group)      # who may write, read fresh as the chat is opened
        except Exception as e:  # noqa: BLE001 — the members still answer; who may write stays as it was
            logger.debug(f"Telegram chat info: entity unreadable: {type(e).__name__}")
        kind = "channel" if getattr(entity, "broadcast", False) else "group"
        runs_it = bool(getattr(entity, "creator", False) or getattr(entity, "admin_rights", None))
        if kind == "channel" and not runs_it:                  # a channel lists its readers only to who runs it
            ingest.publish_chats("telegram", [{"chatId": cid, "kind": kind, "members": [], **_writable(entity)}],
                                 chat_id=cid, members={**info, "hidden": True})
            return
        got = await _svc._client.get_participants(group, limit=offset + size, **({"search": q} if q else {}))
        members = [_member(u) for u in list(got)[offset:]]
        total = getattr(got, "total", None)
        if isinstance(total, int) and not q:
            info["total"] = total
            if len(members) < size and offset + len(members) < total:
                info["cap"] = offset + len(members)            # the platform stopped listing short of the total
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ == "ChatAdminRequiredError":       # Telegram's own «only its admins may list them»
            ingest.publish_chats("telegram", [{"chatId": cid, "members": [], **_writable(entity)}], chat_id=cid,
                                 members={**info, "hidden": True})
            return
        logger.warning(f"Telegram chat info: {e}")
        ingest.publish_chats("telegram", [], chat_id=cid, error=str(e), members=info or None)
        return
    ingest.publish_chats("telegram", [{"chatId": cid, "kind": kind, "members": members, **_writable(entity)}],
                         chat_id=cid, members=info or None)


async def _drain_chats() -> None:
    """Serve one page of the chat list. Telegram lists the account's dialogs exactly, so this walks the real
    list, newest first, `before` (unix seconds) as the offset. Pinned dialogs float to the head of the FIRST
    page whatever their age, so the cursor for the next page is the oldest UNPINNED dialog seen, not the last
    row — or every pinned chat would push the next page back to the date it was last used."""
    if _svc._chats_inbox is None:
        return
    import datetime as _dt
    for order in _svc._chats_inbox.drain():
        if order.get("link"):                      # the group's invite link, asked for by his Info screen
            from connectors.telegram import group_link
            await group_link.read(order, _svc._client)
            continue
        if order.get("chatId"):                    # one chat's info screen (its members), not a page of the list
            await _chat_info(str(order["chatId"]), order.get("members"))
            continue
        before = order.get("before")
        try:
            limit = max(1, min(100, int(order.get("limit") or 20)))
        except (TypeError, ValueError):
            limit = 20
        offset = _dt.datetime.fromtimestamp(float(before), _dt.timezone.utc) if before else None
        rows, cursor = [], None
        try:
            async for dialog in _svc._client.iter_dialogs(limit=limit, offset_date=offset):
                rows.append(_dialog_row(dialog))
                if not dialog.pinned and dialog.date is not None:
                    cursor = dialog.date.timestamp()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Telegram chat list: {e}")
            ingest.publish_chats("telegram", rows, before=before, error=str(e))
            continue
        ingest.publish_chats("telegram", rows, before=before, next_before=cursor, complete=len(rows) < limit)
        logger.info(f"Telegram: chat list page → {len(rows)} dialog(s)")


async def _send(peer, text: str, files: list[str], reply_to=None):
    """One message as the native app sends it: the files (several photos/videos go as ONE album, the text as
    its caption), a voice note as a voice note, or the text alone. Returns the last sent Message. The one
    Telethon seam every send and reply crosses, so the connector call is recorded here (`calls.sent`)."""
    import time as _t
    from connectors.messaging import calls as _calls
    t0 = _t.monotonic()
    op = "reply" if reply_to else "send"
    files = store.sendable(files)
    try:
        sent = await _send_parts(peer, text, files, reply_to)
    except Exception as e:
        _calls.sent("telegram", op, ok=False, ms=int((_t.monotonic() - t0) * 1000), to=peer, files=len(files),
                    error=f"{type(e).__name__}: {e}")
        raise
    _calls.sent("telegram", op, ok=True, ms=int((_t.monotonic() - t0) * 1000), to=peer, files=len(files))
    return sent


async def _send_parts(peer, text: str, files: list[str], reply_to=None):
    if not files:
        return await _svc._client.send_message(peer, text, reply_to=reply_to, parse_mode=None)
    voice = [f for f in files if store.kind_of(f) == "ptt"]
    rest = [f for f in files if f not in voice]
    sent = None
    if rest:
        sent = await _svc._client.send_file(peer, rest if len(rest) > 1 else rest[0], caption=text or None,
                                       reply_to=reply_to, parse_mode=None, force_document=False)
        if isinstance(sent, list):
            sent = sent[-1] if sent else None
    for f in voice:
        sent = await _svc._client.send_file(peer, f, voice_note=True, reply_to=reply_to)
    if text and not rest:
        sent = await _svc._client.send_message(peer, text, reply_to=reply_to, parse_mode=None)
    return sent
