"""A group is created with PHONE jids, and a group that could not be made names WHO, in one line (2026-11-21).

## What was seen

The operator's «create a WhatsApp group between X, Y and Z» reached his yes and then the bridge: `POST /group → 500
{"error":"bad-request"}`. WhatsApp addresses most chats by `@lid` now, and `groupCreate` takes PHONE jids. He then
heard it TWICE — the connector's own note worded as «Listo: no se pudo…» and the order's receipt with the bridge's
request, status and JSON read out.

## What is pinned here

The bridge sends each participant as the phone its session mapping knows, and names back (422 `no_phone`) the ones
with none. The connector's reason names those people by the order's names, never the bridge's words; the order's
receipt is the ONE line he hears (no note of the connector's own). Telegram the same: a member its session cannot reach
is named, and nothing is created.
"""
from __future__ import annotations

import asyncio
import pathlib
import re

import pytest

from connectors.messaging import ingest

LID = "10000000000001@lid"
PHONE = "34600000101@s.whatsapp.net"


class _Inbox:
    def __init__(self, orders):
        self._orders = orders

    def drain(self):
        out, self._orders = self._orders, []
        return out


@pytest.fixture
def heard(monkeypatch):
    out = {"failed": [], "notes": [], "chats": []}
    monkeypatch.setattr(ingest, "publish_send_failed", lambda order, reason, code="": out["failed"].append(reason))
    monkeypatch.setattr(ingest, "publish_chats", lambda p, rows, **k: out["chats"].append(rows))
    return out


def _order(*members):
    return {"platform": "whatsapp", "ref": "r1", "name": "w_trip",
            "members": [{"chatId": c, "to": c, "name": n} for c, n in members]}


def test_whatsapp_names_who_has_no_phone_and_says_it_once(monkeypatch, heard):
    from connectors.whatsapp import client, service as wa
    monkeypatch.setattr(wa, "_note", lambda text: heard["notes"].append(text))

    async def create(name, members):
        raise client.BridgeError("POST /group → 422: {...}", status=422, error="no_phone", data={"unknown": [LID]})
    monkeypatch.setattr(client, "create_group", create)
    monkeypatch.setattr(wa, "_group_inbox", _Inbox([_order((LID, "w_ana"), (PHONE, "w_luis"))]))
    asyncio.run(wa._drain_groups())
    assert len(heard["failed"]) == 1 and "w_ana" in heard["failed"][0] and "w_luis" not in heard["failed"][0]
    assert not re.search(r"POST|/group|422|500|\{", heard["failed"][0])          # never the bridge's words
    assert heard["notes"] == []                                                  # the receipt is the one line


def test_whatsapp_a_refusal_with_no_one_to_name_is_said_plainly(monkeypatch, heard):
    from connectors.whatsapp import client, service as wa
    monkeypatch.setattr(wa, "_note", lambda text: heard["notes"].append(text))

    async def create(name, members):
        raise client.BridgeError('POST /group → 500: {"error":"bad-request"}', status=500, error="bad-request")
    monkeypatch.setattr(client, "create_group", create)
    monkeypatch.setattr(wa, "_group_inbox", _Inbox([_order((PHONE, "w_luis"))]))
    asyncio.run(wa._drain_groups())
    assert heard["failed"] and not re.search(r"POST|/group|500|bad-request|\{", heard["failed"][0])
    assert heard["notes"] == []


def test_the_bridge_creates_a_group_with_phone_jids_and_names_the_ones_it_cannot():
    raw = pathlib.Path("connectors/whatsapp/bridge/bridge.js").read_text(encoding="utf-8")
    assert "// ZAELAR-PATCH (group members by phone)" in raw
    src = re.sub(r"//[^\n]*", "", raw)
    i = src.index("app.post('/group',")
    body = src[i:src.index("app.post('/group/leave'")]
    for needle in ("await phoneJid(p)", "status(422).json({ error: 'no_phone', unknown })",
                   "sock.groupCreate(String(subject).slice(0, 100), phones)"):
        assert needle in body, needle
    fn = src[src.index("async function phoneJid("):]
    fn = fn[:fn.index("\n}\n")]
    assert "lidToPhone[jidUser(jid)]" in fn and "getPNForLID" in fn and "@s.whatsapp.net" in fn


class _TgClient:
    def __init__(self, unknown=()):
        self.unknown, self.created = set(unknown), []

    async def get_input_entity(self, ref):
        if ref in self.unknown:
            raise ValueError(f"Could not find the input entity for PeerUser(user_id={ref})")
        return ("peer", ref)

    async def __call__(self, request):
        self.created.append(type(request).__name__)
        raise AssertionError("nothing is created when someone cannot be reached")


def test_telegram_names_who_it_cannot_reach_and_creates_nothing(monkeypatch, heard):
    pytest.importorskip("telethon")
    from connectors.telegram import service as tg              # the service first: account_ops imports through it
    from connectors.telegram import account_ops
    monkeypatch.setattr(tg, "_note", lambda text: heard["notes"].append(text))
    cli = _TgClient(unknown={5550001})
    monkeypatch.setattr(tg, "_client", cli)
    monkeypatch.setattr(tg, "_group_inbox", _Inbox([{"platform": "telegram", "ref": "r2", "name": "w_trip", "members": [
        {"chatId": "5550001", "name": "w_ana"}, {"chatId": "5550002", "name": "w_luis"}]}]))
    asyncio.run(account_ops._drain_groups())
    assert len(heard["failed"]) == 1 and "w_ana" in heard["failed"][0] and "w_luis" not in heard["failed"][0]
    assert cli.created == [] and heard["notes"] == []


@pytest.mark.parametrize("platform", ["whatsapp", "telegram"])
def test_a_changed_first_attachment_stops_group_creation(monkeypatch, heard, tmp_path, platform):
    from unittest.mock import AsyncMock
    from connectors.messaging.store.media import Reviewed, attachment_ref

    monkeypatch.setattr("connectors.messaging.store.media._media_dir", lambda: str(tmp_path))
    path = tmp_path / "up_file"
    path.write_bytes(b"approved")
    files = [str(path)]
    order = {**_order((PHONE, "Member")), "platform": platform, "attachments": Reviewed(files, attachment_ref(files))}
    path.write_bytes(b"different")
    if platform == "whatsapp":
        from connectors.whatsapp import client, service
        create = AsyncMock(return_value={})
        monkeypatch.setattr(client, "create_group", create)
        drain = service._drain_groups
    else:
        pytest.importorskip("telethon")
        from connectors.telegram import service, account_ops
        create = AsyncMock(side_effect=RuntimeError("unexpected create"))
        monkeypatch.setattr(service, "_client", create)
        drain = account_ops._drain_groups
    monkeypatch.setattr(service, "_group_inbox", _Inbox([order]))
    asyncio.run(drain())
    create.assert_not_awaited()
    assert heard["failed"] == ["held:attachment_changed"]
