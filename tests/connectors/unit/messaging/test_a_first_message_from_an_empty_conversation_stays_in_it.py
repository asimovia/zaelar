"""What he writes in a conversation opened EMPTY, and the reply to it, stay in the conversation he has open
(V2-955 M5c-2c-1).

When the directory holds only an ADDRESS of a person (a handle, a phone), the empty conversation is keyed by it —
and the platform keys the chat by its own id. So his first message leaves by the road that OPENS a conversation
(the connector resolves the address; a reply to a chat that does not exist is never queued), the receipt names the
real chat, and the pointer follows it: the sent bubble and the incoming reply are in front of him and his list
has ONE row. Proved per platform with fake clients and invented people.
"""
from __future__ import annotations

import asyncio

import pytest

from connectors.messaging import ingest
from connectors.messaging import store as msgstore
from tests.outbound_lane import his_hand  # noqa: F401 — his hand on the card


class _Inbox:
    def __init__(self, rows):
        self._rows = rows

    def drain(self):
        rows, self._rows = self._rows, []
        return rows


@pytest.fixture
def card(tmp_path, monkeypatch):
    from nucleo import consent
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    consent._reset_for_tests()
    from widgets.mensajeria import data as md
    from widgets.mensajeria import owner
    db = md.load_db()
    for p in ("telegram", "whatsapp"):
        db.setdefault("platforms", {})[p] = {"status": "connected"}
    md.store.save(md.WIDGET_ID, db)

    def echo(platform, msg):                       # the connector's receipt, through the owner's real applier
        o = owner._Owner.__new__(owner._Owner)
        o._out_sub = object()
        o._drain = lambda sub: [{"platform": platform, **msg}]
        o._apply_outbound()
    monkeypatch.setattr(ingest, "publish_msg_out", echo)
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    md.view_data()
    yield md
    consent._reset_for_tests()


def _open_and_send(md, monkeypatch, platform, address):
    monkeypatch.setattr(md._outbound, "resolve_target", lambda p, **k: {
        "ok": True, "platform": platform, "to": address, "chatId": "", "name": "w_ana", "contactId": "c1", "known": True})
    r = md.apply_action("open", {"contact": "w_ana"})
    assert str(r["active_chat"]["chatId"]) == address, "all the directory holds is an address: the empty conversation is keyed by it"
    sent = md.apply_action("send_draft", {"chat": {"platform": platform, "chatId": address}, "text": "hola w_ana", "ref": "r1"})
    assert sent.get("ok") is not False, sent
    db = md.load_db()
    assert not db.get("pending_reply"), "a reply to a chat that does not exist is never queued"
    orders = db.get("pending_send") or []
    assert [(o["to"], o["chatId"], o["ref"], o["text"]) for o in orders] == [(address, "", "r1", "hola w_ana")]
    return orders


def _one_conversation(md, platform, real):
    view = md.view_data()
    assert str(view["active_chat"]["chatId"]) == str(real), "the pointer followed the receipt to the platform's own id"
    assert "fresh" not in md.load_db()["active_chat"]
    assert [m.get("body") for m in view["active_items"]] == ["hola w_ana"], "what he sent is in the conversation he has open"
    msgstore.add_history(platform, real, [{"id": "in1", "dir": "in", "from": "w_ana", "body": "¡hola!", "ts": 2_000_000_000}])
    view = md.view_data()
    assert [m.get("body") for m in view["active_items"]] == ["hola w_ana", "¡hola!"], "and so is the reply"
    rows = [c for c in view["inbox"] if any(str(h["chatId"]) == str(real) for h in c.get("chats") or [])]
    assert len(rows) == 1 and len(view["inbox"]) == 1, f"ONE row in his list: {[c.get('name') for c in view['inbox']]}"
    assert [r["state"] for r in md.load_db()["outbox"] if r["ref"] == "r1"] == ["sent"]


def test_telegram_a_handle_becomes_the_chat_telegram_resolved(card, monkeypatch):
    pytest.importorskip("telethon")
    from connectors.telegram import service as tg
    orders = _open_and_send(card, monkeypatch, "telegram", "@w_ana")
    seen = []

    class _Client:
        async def send_message(self, peer, text, **kw):
            seen.append(peer)
            return type("S", (), {"id": 7, "chat_id": 5550001, "date": None})()
    monkeypatch.setattr(tg, "_client", _Client())
    monkeypatch.setattr(tg, "_send_inbox", _Inbox(orders))
    asyncio.run(tg._drain_sends())
    assert seen == ["@w_ana"]
    _one_conversation(card, "telegram", 5550001)


def test_whatsapp_a_phone_becomes_the_jid_the_bridge_keys_the_chat_by(card, monkeypatch):
    from connectors.whatsapp import service as wa
    orders = _open_and_send(card, monkeypatch, "whatsapp", "34600000101")
    seen = []

    async def send(chat_id, text, files, account=""):
        seen.append((chat_id, account))
        return {"messageId": "m1", "accountId": account}
    monkeypatch.setattr(wa, "_account_id", "an-account")
    monkeypatch.setattr(wa, "_send", send)
    monkeypatch.setattr(wa, "_send_inbox", _Inbox(orders))
    asyncio.run(wa._drain_sends())
    assert seen == [("34600000101@s.whatsapp.net", "an-account")]
    _one_conversation(card, "whatsapp", "34600000101@s.whatsapp.net")


def test_disarmed_without_the_pointer_following_its_receipt_he_is_left_looking_at_an_empty_one(card, monkeypatch):
    pytest.importorskip("telethon")
    from connectors.telegram import service as tg
    from widgets.mensajeria import owner
    monkeypatch.setattr(owner, "_repoint_fresh", lambda ev: None)
    orders = _open_and_send(card, monkeypatch, "telegram", "@w_ana")

    class _Client:
        async def send_message(self, peer, text, **kw):
            return type("S", (), {"id": 7, "chat_id": 5550001, "date": None})()
    monkeypatch.setattr(tg, "_client", _Client())
    monkeypatch.setattr(tg, "_send_inbox", _Inbox(orders))
    asyncio.run(tg._drain_sends())
    view = card.view_data()
    assert str(view["active_chat"]["chatId"]) == "@w_ana" and view["active_items"] == []


def test_left_before_the_receipt_came_the_message_is_one_row_of_his_list_and_nothing_is_reopened(card, monkeypatch):
    pytest.importorskip("telethon")
    from connectors.telegram import service as tg
    orders = _open_and_send(card, monkeypatch, "telegram", "@w_ana")
    card.apply_action("close", {})

    class _Client:
        async def send_message(self, peer, text, **kw):
            return type("S", (), {"id": 7, "chat_id": 5550001, "date": None})()
    monkeypatch.setattr(tg, "_client", _Client())
    monkeypatch.setattr(tg, "_send_inbox", _Inbox(orders))
    asyncio.run(tg._drain_sends())
    view = card.view_data()
    assert view.get("active_chat") is None, "he left: nothing is opened for him"
    assert len(view["inbox"]) == 1 and any(str(h["chatId"]) == "5550001" for h in view["inbox"][0]["chats"]), view["inbox"]
    th = card.load_db()["threads"]["telegram|5550001"]
    assert [m.get("body") for m in th["msgs"]] == ["hola w_ana"] and [r["state"] for r in card.load_db()["outbox"]] == ["sent"]


def test_a_person_whose_chat_id_is_known_is_written_by_that_id(card, monkeypatch):
    monkeypatch.setattr(card._outbound, "resolve_target", lambda p, **k: {
        "ok": True, "platform": "telegram", "to": "@w_ana", "chatId": "5550001", "name": "w_ana", "contactId": "c1"})
    card.apply_action("open", {"contact": "w_ana"})
    card.apply_action("send_draft", {"chat": {"platform": "telegram", "chatId": "5550001"}, "text": "hola", "ref": "r2"})
    (order,) = card.load_db()["pending_send"]
    assert (order["to"], order["chatId"]) == ("@w_ana", "5550001") and not card.load_db().get("pending_reply")
