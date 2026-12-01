"""WhatsApp: what an admin of a group of his changes (V2-955 M5c) — its name, its description, a member's role, its
invite link revoked. One order (`op: edit`) of the group queue, one call of the bridge per change; the group's chat
row echoed with the order's `ref` is its receipt, a failure is said once with its DECLARED reason: the bridge
answers WhatsApp's «only admins» as 403 `not_admin`, and that status — never a sentence — is what is read here.
"""
from __future__ import annotations

from loguru import logger

from connectors.messaging import ingest
from connectors.whatsapp import client

PLATFORM = "whatsapp"
ONLY_ADMINS = "only the admins of that group can change it"
_ACTION = {"admin": "promote", "member": "demote"}


def _reason(e: BaseException) -> str:
    return ingest.NOT_ADMIN if int(getattr(e, "status", 0) or 0) == 403 else ""


async def edit(order: dict, jid_of, refresh=None) -> None:
    """Apply one `edit` order. `jid_of(phone)`: the connector's own phone → JID; `refresh(gid)`: the chat's info
    asked again after a role change, so its row shows it."""
    gid, name = str(order.get("chatId") or ""), str(order.get("name") or "")
    title, about = order.get("set_name"), order.get("set_description")
    try:
        if title:
            await client.group_update(gid, subject=str(title))
        if about is not None:
            await client.group_update(gid, description=str(about))
        for r in order.get("set_roles") or []:
            who = str((r or {}).get("chatId") or "").strip() or jid_of((r or {}).get("to"))
            await client.group_participants(gid, _ACTION[str(r.get("role"))], [who])
        if order.get("set_revoke_link"):
            await client.group_revoke_invite(gid)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"WhatsApp: the group {name} was not changed: {type(e).__name__}")
        code = _reason(e)
        ingest.publish_send_failed(order, f"{ONLY_ADMINS if code else 'WhatsApp refused that change'} ({order.get('change') or 'edit'})", code)
        return
    ingest.publish_chats(PLATFORM, [{"chatId": gid, **({"name": str(title)} if title else {}), "kind": "group",
                                     "ref": str(order.get("ref") or ""),
                                     **({"description": str(about)} if about is not None else {})}])   # the echo
    if order.get("set_roles") and refresh is not None:
        await refresh(gid)
