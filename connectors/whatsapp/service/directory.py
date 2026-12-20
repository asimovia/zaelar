#
# directory.py — the ACCOUNT as the bridge knows it: address book (V2-714), chat list, pairing history into the
# archive, new groups, «mark as unread» and mark-read.
#
import time

from loguru import logger

from connectors.messaging import ingest, store
from connectors.messaging.store.media import sending
from connectors.whatsapp import client
from connectors.whatsapp import service as _svc

PLATFORM = _svc.PLATFORM


#: The JID suffixes whose digits ARE a phone number — the same set `widgets/directory._PHONE_JID` reads names by.
_PHONE_JIDS = ("@s.whatsapp.net", "@c.us")


def _fold(s: str) -> str:
    return " ".join(s.split()).casefold()


def _wa_person(c: dict) -> dict | None:
    """One WhatsApp contact as the normalised row `widgets/contactos/imports.py` folds in.

    The NAME is the one HE saved (`name`); `notify` — the nickname the other person set for themselves —
    only fills a blank, and `nameKind` says which it is (`saved` | `self` | `number`). The nickname is never an
    identity key either: it changes whenever they feel like it and two strangers share it all the time
    (`imports.match` says the same thing from its side).
    """
    jid = str(c.get("id") or "").strip()
    if not jid or "@g.us" in jid:
        return None                      # a group arrives as a GROUP, not as a person
    # V2-849 — the JID's digits are a phone only on a phone JID: a `@lid` (linked identity) is not a number, and
    # «+<lid>» as `phone` linked strangers by suffix and never the Google row he saved.
    phone = str(c.get("phoneNumber") or "").strip().split("@", 1)[0] \
        or (jid.split("@")[0] if jid.endswith(_PHONE_JIDS) else "")
    if phone and not phone.startswith("+"):
        phone = f"+{phone}"
    names = [("saved", str(c.get("name") or "").strip()), ("self", str(c.get("verifiedName") or "").strip()),
             ("self", str(c.get("notify") or "").strip()), ("number", phone)]
    kind, name = next(((k, n) for k, n in names if n), ("", ""))
    if not name:
        return None
    # The other names this platform has for him, so a nickname he says finds the person he saved under another one.
    seen, known_as = {_fold(name)}, []
    for _k, n in names[:3]:
        if n and _fold(n) not in seen:
            seen.add(_fold(n))
            known_as.append(n)
    row = {"name": name, "kind": "person", "phone": phone, "nameKind": kind, "knownAs": known_as,
           "channels": [{"platform": "whatsapp", "handle": phone or jid, "chatId": jid}],
           "externalIds": {"whatsapp": jid}}
    if c.get("imgUrl") and str(c["imgUrl"]) != "changed":
        row["avatar"] = str(c["imgUrl"])
    return row


async def _drain_contacts() -> None:
    """Hand over the address book when the contacts widget asks (V2-714).

    ⚠️ This platform cannot be asked for «everything» — the bridge reports what its socket has told it so
    far and flags `partial`. The card says «sincronizando, N hasta ahora» rather than a total, because a
    total we cannot know is the kind of promise this engine has already paid for three times."""
    if _svc._contacts_inbox is None:
        return
    for _order in _svc._contacts_inbox.drain():
        people, groups, err, partial = [], [], "", True
        try:
            got = await client.get_contacts()
            for c in got.get("contacts") or []:
                row = _wa_person(c)
                if row:
                    people.append(row)
            for g in got.get("groups") or []:
                subject = str(g.get("subject") or "").strip()
                gid = str(g.get("id") or "").strip()
                if not subject or not gid:
                    continue
                # Members are NOT enumerated here: the bridge knows a group's subject from its traffic,
                # not its roster, and inventing an empty roster would read as «nobody is in it».
                groups.append({"name": subject, "platform": "whatsapp", "subtype": "group",
                               "externalIds": {"whatsapp": gid},
                               "channels": [{"platform": "whatsapp", "chatId": gid}],
                               "members": [], "membersKnown": False})
            partial = bool(got.get("partial", True))
            people += await chat_people({str(r["externalIds"]["whatsapp"]) for r in people})
        except Exception as e:  # noqa: BLE001
            err = f"WhatsApp no me dejó leer los contactos: {e}"
            logger.warning(err)
        ingest.publish_contacts("whatsapp", people, groups, partial=partial, error=err)
        logger.info(f"WhatsApp contactos → {len(people)} personas, {len(groups)} grupos (parcial={partial})")


#: When the bridge is asked what changed in the address book (a rename, a number learned behind a `@lid`): at every
#: connect, then on the pulse's row (the `background` cadence of `connectors/catalog/whatsapp.json`).
_changes_since: float | None = None      # None = never asked: the first pass takes the whole book (a catch-up)


async def _drain_contact_changes() -> None:
    """Push the contacts that CHANGED on the platform since the last pass, without waiting for an import.

    Without this a rename on the phone only reached the directory when he pressed «import» again. Never raises."""
    global _changes_since
    try:
        got = await client.get_contacts(since=_changes_since or 0)
        people = [r for c in (got or {}).get("contacts") or [] if (r := _wa_person(c))]
        if people:
            from connectors.messaging import contacts_bus
            contacts_bus.push(PLATFORM, people)
            logger.debug(f"WhatsApp: {len(people)} changed contact(s) → directory")
        now = (got or {}).get("now")
        if isinstance(now, (int, float)) and now > 0:
            _changes_since = float(now)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"WhatsApp: contact changes not read: {e}")


#: How deep the chat book is read on an import: pages × rows, newest first.
CHAT_PAGES, CHAT_PAGE = 20, 200


def person_of_chat(c: dict) -> dict | None:
    """A one-to-one chat as a person (V2-850): its name, how to reach it, and when they last talked.

    A linked device is told almost nothing of the phone's address book (measured 2026-11-04: 4 contacts, against
    200+ named chats) — the names WhatsApp shows him live on the CHATS. «Pablo Lastra» and «Neka Lurra» existed only
    there, so «pregunta a Pablo» could never reach the Pablo he talks to. A group, a feed, or a chat whose only name is
    its own number is not a person here."""
    jid = str(c.get("id") or "").strip()
    name = str(c.get("name") or "").strip()
    if not jid or c.get("isGroup") or "@g.us" in jid or ingest.is_feed(jid):
        return None
    if not name or name == jid.split("@")[0] or not any(ch.isalpha() for ch in name):
        return None
    row = _wa_person({"id": jid, "name": name, "phoneNumber": str(c.get("phoneNumber") or "")})
    if row:   # the name this chat shows travels on the CHANNEL: an import never renames the person he has
        row["channels"][0].update({"source": "chat", "volume": 1, "last_seen": float(c.get("ts") or 0), "name": name})
    return row


async def chat_people(known: set, pages: int = CHAT_PAGES) -> list[dict]:
    """Every named one-to-one chat of the book that the address book did not already give. Never raises."""
    out, before = [], None
    try:
        for _ in range(max(1, pages)):
            got = await client.get_chats(before=before, limit=CHAT_PAGE)
            chats = got.get("chats") or []
            for c in chats:
                row = person_of_chat(c)
                if row and row["externalIds"]["whatsapp"] not in known:
                    known.add(row["externalIds"]["whatsapp"])
                    out.append(row)
            if got.get("complete") or not chats:
                break
            before = min(float(c.get("ts") or 0) for c in chats) or None
            if before is None:
                break
    except Exception as e:  # noqa: BLE001 — the address book still goes in
        logger.warning(f"WhatsApp: la lista de chats no se pudo leer para los contactos: {e}")
    return out


def _count(v) -> int | None:
    """The chat's unread counter as the bridge holds it, or None when the bridge was never told one — an unknown
    counter is not «nothing unread», and the inbox reconciles pending messages against a known one."""
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _chat_row(c: dict) -> dict | None:
    """A chat-book row in the platform-agnostic shape of `ingest.publish_chats`."""
    cid = str(c.get("id") or "").strip()
    if not cid:
        return None
    return {"chatId": cid, "name": str(c.get("name") or cid.split("@")[0]),
            "kind": "group" if c.get("isGroup") else "person", "unread": _count(c.get("unread")),
            "ts": float(c.get("ts") or 0), "preview": str(c.get("preview") or ""),
            "mediaType": str(c.get("mediaType") or ""), "fromMe": bool(c.get("fromMe")),
            "archived": bool(c.get("archived")), "pinned": bool(c.get("pinned")), "muted": bool(c.get("muted")),
            "lastId": str(c.get("lastId") or "")}


async def _drain_sync() -> None:
    """The history the phone sends at pairing, into the communications archive — and nowhere else: it is the
    account's past, not news (connectors/messaging/history.py, mode «at_link»)."""
    rows = await client.get_sync()
    if not rows:
        return
    from connectors.messaging import archive, history
    by_chat: dict[str, list[dict]] = {}
    for m in rows:
        by_chat.setdefault(str(m.get("chatId")), []).append(m)
    n = 0
    for chat_id, msgs in by_chat.items():
        entries = [e for e in (_svc._history_entry(m) for m in msgs) if e.get("ts")]
        # V2-936: what the phone sends at pairing is the first import — its DAY bound applies. Not the per-chat
        # one: this history arrives once, and asking the phone for it again later is a notification on it.
        entries = history.within_first_import(entries, per_chat=False)
        n += archive.record(PLATFORM, chat_id, entries, chat_name=str(msgs[0].get("chatName") or ""),
                            is_group=bool(msgs[0].get("isGroup")))
    logger.info(f"WhatsApp: pairing history → {n} new message(s) archived from {len(by_chat)} chat(s)")


async def _drain_unread() -> None:
    """Put chats back to unread on the phone («déjalo como no leído»). Told once on failure, never retried."""
    if _svc._unread_inbox is None:
        return
    for k in _svc._unread_inbox.drain():
        try:
            await client.mark_unread(k)
            logger.info(f"WhatsApp: chat {k.get('chatId')} marcado como no leído")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"WhatsApp: no pude marcar como no leído {k.get('chatId')}: {e}")
            _svc._note(f"[SISTEMA] No pude dejar como no leído ese chat de WhatsApp ({e}). Díselo al operador.")


async def _members(order: dict, members: list[str], name: str) -> None:
    """Add people to a group of his, or remove them; the group's chat row echoed with the order's `ref` is its receipt,
    and a failure names who (`group_failure`)."""
    gid = str(order.get("chatId") or "")
    try:
        await client.group_participants(gid, str(order["op"]), members)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"WhatsApp: no pude cambiar los miembros de {name}: {e}")
        ingest.publish_send_failed(order, group_failure(order, e))
        return
    logger.info(f"WhatsApp: grupo {gid}: {order['op']} {len(members)} miembro(s)")
    ingest.publish_chats(PLATFORM, [{"chatId": gid, "name": name, "kind": "group", "ts": time.time(), "preview": "",
                                     "ref": str(order.get("ref") or "")}])      # the order's echo


def group_failure(order: dict, e: Exception) -> str:
    """Why a group was not created, in words he can hear: WHO has no phone WhatsApp knows (by the names the order
    carries), or that WhatsApp refused it — never the bridge's request, status or JSON (2026-11-21: he heard
    «POST /group → 500 {"error":"bad-request"}»)."""
    unknown = set((getattr(e, "data", None) or {}).get("unknown") or [])
    if unknown:
        names = [str(m.get("name") or m.get("to") or "?") for m in order.get("members") or []
                 if str((m or {}).get("chatId") or "") in unknown or _svc._jid((m or {}).get("to")) in unknown]
        if getattr(e, "error", "") == "not_taken":
            return "WhatsApp did not take the change for " + ", ".join(names or ["someone"])
        return "WhatsApp has no phone number for " + ", ".join(names or ["someone in the group"])
    return "WhatsApp refused to change the group" if order.get("op") else "WhatsApp refused to create it"


async def _drain_groups() -> None:
    """Create the groups the operator asked for. Members arrive resolved (a JID, or a phone that `_jid` turns
    into one); the new group is handed back as a chat-list row, and a first message goes in if there was one."""
    if _svc._group_inbox is None:
        return
    for order in _svc._group_inbox.drain():
        members = [m for m in (str((x or {}).get("chatId") or "").strip() or _svc._jid((x or {}).get("to"))
                               for x in order.get("members") or []) if m]
        name = str(order.get("name") or "").strip()
        if order.get("op") == "edit":                    # its name, description, a role, its link revoked (V2-955 M5c)
            from connectors.whatsapp.service import group_edit
            await group_edit.edit(order, _svc._jid, _chat_info)
            continue
        if order.get("op") in ("add", "remove"):         # who is in one of his groups: the same order, its group named
            await _members(order, members, name)
            continue
        with sending(order) as files:
            if files is None:
                continue
            try:
                got = await client.create_group(name, members)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"WhatsApp: no pude crear el grupo {name}: {e}")
                ingest.publish_send_failed(order, group_failure(order, e))   # the order's receipt is the ONE line he hears
                continue
            gid = str((got or {}).get("id") or "")
            if not gid:      # no group id back is no group: the order's receipt says it failed, never that it left
                logger.warning(f"WhatsApp: el puente no devolvió el id del grupo {name}")
                ingest.publish_send_failed(order, "WhatsApp did not create it")
                continue
            logger.info(f"WhatsApp: grupo creado {gid} con {len(members)} miembro(s)")
            ingest.publish_chats(PLATFORM, [{"chatId": gid, "name": name, "kind": "group", "ts": time.time(), "created": time.time(),
                                             "preview": "", "ref": str(order.get("ref") or "")}])   # the order's echo
            text = str(order.get("text") or "").strip()
            if gid and (text or files):
                try:
                    await _svc._send(gid, text, files)
                except Exception as e:  # noqa: BLE001
                    logger.warning(f"WhatsApp: grupo creado, primer mensaje no enviado: {e}")
        # INI-071 B9: no success note — the chat row above is the receipt the circuit confirms (one act, one door)


async def _chat_info(cid: str) -> None:
    """One group's members, answered as its chat-list row (`members`), the same door a page answers through."""
    try:
        got = await client.get_chat(cid)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"WhatsApp chat info: {e}")
        ingest.publish_chats(PLATFORM, [], chat_id=cid, error=str(e))
        return
    members = [{"id": str(m.get("id") or ""), "phone": str(m.get("phone") or ""), "name": str(m.get("name") or ""),
                "admin": str(m.get("admin") or ""), **({"me": True} if m.get("me") else {})}
               for m in got.get("members") or [] if isinstance(m, dict)]
    row = {"chatId": cid, "kind": "group" if got.get("isGroup") else "person", "members": members}
    if isinstance(got.get("canWrite"), bool):     # V2-955 M5a: an admins-only group says whether HE may write
        row.update(can_write=got["canWrite"], can_write_at=time.time())
    if got.get("isGroup") and got.get("name"):
        row["name"] = str(got["name"])
    ingest.publish_chats(PLATFORM, [row], chat_id=cid)


async def _drain_chats() -> None:
    """Serve one page of the chat list. WhatsApp keeps no server-side list a linked device can page through:
    the bridge answers from the book it has been told since pairing (see `client.get_chats`)."""
    if _svc._chats_inbox is None:
        return
    for order in _svc._chats_inbox.drain():
        if order.get("link"):                      # the group's invite link, asked for by his Info screen
            from connectors.whatsapp.service import group_edit
            await group_edit.link(order)
            continue
        if order.get("chatId"):                    # one chat's info screen (its members), not a page of the list
            await _chat_info(str(order["chatId"]))
            continue
        before = order.get("before")
        try:
            limit = max(1, min(100, int(order.get("limit") or 20)))
            got = await client.get_chats(before, limit)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"WhatsApp chat list: {e}")
            ingest.publish_chats(PLATFORM, [], before=before, error=str(e))
            continue
        rows = [r for c in got.get("chats") or [] if (r := _chat_row(c))]
        nxt = min((r["ts"] for r in rows if r["ts"]), default=None)
        ingest.publish_chats(PLATFORM, rows, before=before, next_before=nxt,
                             complete=bool(got.get("complete")))
        logger.info(f"WhatsApp: chat list page → {len(rows)} of {got.get('known')} known")


async def _drain_reads() -> None:
    v2 = ingest.v2_enabled()
    keys = (_svc._mark_inbox.drain() if _svc._mark_inbox else []) if v2 else store.take_pending_read(PLATFORM)
    if not keys:
        return
    # The bridge expects {chatId, messageId, senderId}; the key adds `platform` -> remove it before sending.
    payload = [{"chatId": k.get("chatId"), "messageId": k.get("messageId"), "senderId": k.get("senderId"),
                **({"accountId": k["accountId"]} if k.get("accountId") else {})} for k in keys]
    try:
        await client.mark_read(payload)
    except Exception as e:
        logger.warning(f"WhatsApp mark-read falló (reintento luego): {e}")
        if v2:
            ingest.retry_later(ingest.publish_mark_read, keys)
        else:
            store.requeue_pending_read(keys)
