"""One page of a group's members, read where the last one ended.

A supergroup or a channel is asked with Telegram's own offset: the page costs the same whether it is the first or
the fortieth. A basic group has no pages on Telegram's side — it answers whole, a couple of hundred at most — so
its page is cut here from that one answer. Either way: the rows, and the total Telegram counts (None when it gives
none). Telegram stops listing past a point (large groups, and sooner for who is not an admin): an offset past what
it will list answers no rows — that is the platform's cap, reported with its number by the caller, not an error.
"""
from __future__ import annotations


def member(u, p=None) -> dict:
    role = type(p if p is not None else getattr(u, "participant", None)).__name__
    name = " ".join(x for x in (getattr(u, "first_name", "") or "", getattr(u, "last_name", "") or "") if x)
    return {"id": str(u.id), "phone": str(getattr(u, "phone", "") or ""), "handle": str(getattr(u, "username", "") or ""),
            "name": name, "admin": "owner" if "Creator" in role else ("admin" if "Admin" in role else ""),
            **({"me": True} if getattr(u, "is_self", False) else {})}


async def read(client, group, offset: int, size: int, q: str = "") -> tuple[list[dict], int | None]:
    from telethon.tl import types
    from telethon.tl.functions.channels import GetParticipantsRequest
    if isinstance(group, types.InputPeerChannel):
        got = await client(GetParticipantsRequest(channel=group, filter=types.ChannelParticipantsSearch(q),
                                                  offset=offset, limit=size, hash=0))
        users = {u.id: u for u in getattr(got, "users", None) or []}
        rows = []
        for p in getattr(got, "participants", None) or []:
            uid = getattr(p, "user_id", None)
            u = users.get(getattr(getattr(p, "peer", None), "user_id", None) if uid is None else uid)
            if u is not None:
                rows.append(member(u, p))
        total = getattr(got, "count", None)
        return rows, total if isinstance(total, int) else None
    got = await client.get_participants(group, limit=offset + size, **({"search": q} if q else {}))
    total = getattr(got, "total", None)
    return [member(u) for u in list(got)[offset:]], total if isinstance(total, int) else None
