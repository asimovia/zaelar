"""Telegram: a group's invite link, READ for the screen that asked for it (V2-955 M5c).

A link is a key. It is read from the group's full info — the one that already exists — and only when he asks to see
it; exporting a link MAKES a new one (and on a basic group replaces the primary), so that happens only when the group
has none AND he asked for one to be made (`link: create`). Opening Info twice leaves the link as it was.

What is read waits in memory (`connectors/messaging/link_box`); the chat row says only THAT there is one and when, and
no log line carries it.
"""
from __future__ import annotations

import time

from loguru import logger

from connectors.messaging import ingest, link_box
from connectors.telegram.group_edit import NOT_ADMIN, _full


async def read(order: dict, client) -> None:
    cid = str(order.get("chatId") or "")
    row = {"chatId": cid, "kind": "group", "link_at": time.time(), "link_error": ""}
    try:
        group = await client.get_input_entity(int(cid) if cid.lstrip("-").isdigit() else cid)
        full = await client(_full(await client.get_entity(group), group))
        url = getattr(getattr(getattr(full, "full_chat", None), "exported_invite", None), "link", "") or ""
        if not url and order.get("link") == "create":           # none exists and he asked for one: the only export
            from telethon.tl.functions.messages import ExportChatInviteRequest
            url = getattr(await client(ExportChatInviteRequest(peer=group)), "link", "") or ""
        link_box.put("telegram", cid, url)
        row["has_link"] = bool(url)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Telegram: a group's link was not read: {type(e).__name__}")
        row["link_error"] = ingest.NOT_ADMIN if type(e).__name__ in NOT_ADMIN else "failed"
    ingest.publish_chats("telegram", [row])
