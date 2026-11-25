#
# leave.py — LEAVING a group (`msg.group_leave`, the messaging card's `leave_group`): each chat of the order is left
# through the bridge, which also removes it from his list; the order is answered by `group_leave.leave_each`. And
# TAKING BACK a message of ours (`msg.trash`, the card's `unsend`): deleted for everyone through the bridge, answered
# the same way — gone, or the reason it could not be.
#
from loguru import logger

from connectors.messaging import group_leave, ingest
from connectors.whatsapp import client
from connectors.whatsapp import service as _svc

PLATFORM = _svc.PLATFORM


async def _leave_one(chat_id: str) -> None:
    got = await client.leave_group(chat_id) or {}
    if not got.get("left"):
        raise RuntimeError("the bridge did not say it left")
    if not got.get("deleted"):      # he is out of the group; only the chat on his phone could not be deleted
        logger.warning(f"WhatsApp: left {chat_id}, its chat was not deleted on the phone ({got.get('why') or '?'})")


async def _drain_group_leaves() -> None:
    """Leave the groups the operator asked to leave. Told once on failure, never retried."""
    if _svc._group_leave_inbox is None:
        return
    for order in _svc._group_leave_inbox.drain():
        left, failed = await group_leave.leave_each(PLATFORM, order, _leave_one)
        logger.info(f"WhatsApp: left {len(left)} group(s), {len(failed)} failed")
        # the order's receipt (`group_leave.leave_each` → `msg.send_failed`, naming each group) is the ONE line he hears


async def _drain_unsends() -> None:
    """Delete for everyone the messages of ours he asked to take back. One gone is echoed with its id
    (`connector.chats_gone` naming the message: it leaves the conversation, the chat stays); one WhatsApp refuses — it
    allows it only for a while after the send — answers its order with the bridge's own reason. Never retried."""
    if _svc._trash_inbox is None:
        return
    for key in _svc._trash_inbox.drain():
        chat, mid = str(key.get("chatId") or ""), str(key.get("messageId") or "")
        try:
            await client.delete_message(chat, mid)
        except Exception as e:  # noqa: BLE001 — the failure is the order's answer
            logger.warning(f"WhatsApp: a message was not deleted for everyone ({type(e).__name__})")
            ingest.publish_send_failed(key, str(getattr(e, "error", "") or e)[:200])
            continue
        group_leave.publish_chats_gone(PLATFORM, [chat], str(key.get("ref") or ""), message_id=mid)
