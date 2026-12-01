"""Telegram: what an admin of a group of his changes (V2-955 M5c) — its title, its description, a member's role, its
invite link revoked. One order (`op: edit`) of the group queue, one call of Telegram per change; the group's chat
row echoed with the order's `ref` is its receipt, a failure is said once with its DECLARED reason
(`ingest.NOT_ADMIN`, `ingest.NO_LINK`), read off the error's class and never off its sentence.

A basic group and a supergroup take different calls for the title and for reading the full chat: ONE mapping,
here (`_title`, `_full`). The description and a role take one call for both (the library's `edit_admin` picks it).
A change Telegram answers as «not modified» already is so: it is the receipt, never a failure.

The link is never created here: revoking READS the group's existing link from its full info and revokes that one;
a group with none has nothing to revoke (`NO_LINK`). Exporting a link would MAKE a new one — and on a basic group
replace the primary — so nothing here exports.
"""
from __future__ import annotations

from loguru import logger

from connectors.messaging import ingest, link_box

#: Telegram's own errors that mean «only its admins may do this» (its error classes, by name).
NOT_ADMIN = ("ChatAdminRequiredError", "RightForbiddenError")
OWNER = "UserCreatorError"                 # «that is the owner»: another fact, with its own reason
ALREADY = "ChatNotModifiedError"
ONLY_ADMINS = "only the admins of that group can change it"
THE_OWNER = "that person is the group's owner, whose role cannot be changed"


def _basic(entity) -> bool:
    return type(entity).__name__ == "Chat"


def _title(entity, group, title: str):
    from telethon.tl.functions import channels, messages
    return (messages.EditChatTitleRequest(chat_id=entity.id, title=title) if _basic(entity)
            else channels.EditTitleRequest(channel=group, title=title))


def _full(entity, group):
    from telethon.tl.functions import channels, messages
    return messages.GetFullChatRequest(chat_id=entity.id) if _basic(entity) else channels.GetFullChannelRequest(channel=group)


def _role(client, entity, group, peer, admin: bool):
    """A member made admin, or no longer one. A basic group has ONE admin switch. A supergroup's admin is a set of
    rights, and the library's `is_admin=True` would grant every one of them («add new admins», «remain anonymous»):
    what he is given is the set the catalogue DECLARES (`abilities.group.admin_rights`), each right named."""
    if _basic(entity):
        return client.edit_admin(group, peer, is_admin=admin)
    from connectors import catalog
    declared = (catalog.abilities("telegram").get("group") or {}).get("admin_rights") or []
    if admin and not declared:
        raise RuntimeError("no admin rights are declared for this platform")
    return client.edit_admin(group, peer, is_admin=False, **({str(r): True for r in declared} if admin else {}))


async def _do(coro) -> None:
    try:
        await coro
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ != ALREADY:
            raise                                   # «not modified» already is so; anything else is the order's failure


async def _peer(client, m: dict):
    cid = str((m or {}).get("chatId") or "").strip()
    return await client.get_input_entity(int(cid) if cid.lstrip("-").isdigit() else str((m or {}).get("to") or "").strip())


async def edit(order: dict, client, refresh=None) -> None:
    """Apply one `edit` order. `refresh(cid)`: the chat's info asked again after a role change, so its row shows it."""
    from telethon.tl.functions import messages
    cid, name = str(order.get("chatId") or ""), str(order.get("name") or "")
    title, about = order.get("set_name"), order.get("set_description")
    try:
        group = await client.get_input_entity(int(cid) if cid.lstrip("-").isdigit() else cid)
        entity = await client.get_entity(group)
        if title:
            await _do(client(_title(entity, group, str(title))))        # as he said it: the platform refuses what it will not take
        if about is not None:
            await _do(client(messages.EditChatAboutRequest(peer=group, about=str(about))))
        for r in order.get("set_roles") or []:
            await _do(_role(client, entity, group, await _peer(client, r), str(r.get("role")) == "admin"))
        if order.get("set_revoke_link"):
            full = await client(_full(entity, group))
            link = getattr(getattr(getattr(full, "full_chat", None), "exported_invite", None), "link", "")
            if not link:
                ingest.publish_send_failed(order, "that group has no invite link", ingest.NO_LINK)
                return
            await _do(client(messages.EditExportedChatInviteRequest(peer=group, link=link, revoked=True)))
            link_box.drop("telegram", cid)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Telegram: the group {name} was not changed: {type(e).__name__}")
        kind = type(e).__name__
        code = ingest.NOT_ADMIN if kind in NOT_ADMIN else ingest.IS_OWNER if kind == OWNER else ""
        why = ONLY_ADMINS if code == ingest.NOT_ADMIN else THE_OWNER if code else "Telegram refused that change"
        ingest.publish_send_failed(order, f"{why} ({order.get('change') or 'edit'})", code)
        return
    ingest.publish_chats("telegram", [{"chatId": cid, **({"name": str(title)} if title else {}), "kind": "group",
                                        "ref": str(order.get("ref") or ""),
                                        **({"description": str(about)} if about is not None else {})}])   # the echo
    if order.get("set_roles") and refresh is not None:
        await refresh(cid)
