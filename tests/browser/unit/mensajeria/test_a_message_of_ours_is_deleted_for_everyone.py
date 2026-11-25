"""A message WE sent is deleted for everyone by one declared act (`unsend`).

Measured 2026-11-25: a message left twice and he could not take the second one back — the card had no act for it and
the bridge no endpoint. `unsend` names the chat (`contact`) and finds the message itself: the LAST one we sent there,
or the last one carrying `text`, known to its connector by a real id. It is an order to the connector (`msg.trash`):
the WhatsApp bridge revokes the message's key (`/delete`), the echo takes it out of the conversation and settles the
order's outbox row; WhatsApp's refusal settles it failed with its own reason. It asks once, with the words it found.
The bridge is vendored JS with no harness of its own, so its seam is pinned in source, comment-stripped.
"""
from __future__ import annotations

import asyncio
import pathlib
import re

import pytest

BRIDGE = pathlib.Path("connectors/whatsapp/bridge/bridge.js")
CHAT = "34600000001@s.whatsapp.net"
KEY = f"whatsapp|{CHAT}"


@pytest.fixture
def box(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.contactos import data as cd
    from widgets.mensajeria import data as md
    cd.apply_action("add_contact", {"name": "Quinn", "email": "quinn@example.com"})
    cid = cd.load_db()["contacts"][0]["id"]
    cd.apply_action("set_channel", {"contactId": cid, "platform": "whatsapp", "handle": "+34600000001"})
    db = md.load_db()
    db["platforms"] = {"whatsapp": {"status": "connected"}, "email": {"status": "connected"}}
    db.setdefault("threads", {})[KEY] = {"name": "Quinn", "msgs": [
        {"id": "w_A1", "dir": "out", "body": "See you at five, Quinn.", "ts": 10.0},
        {"id": "w_B2", "dir": "in", "body": "ok", "ts": 11.0},
        {"id": "w_C3", "dir": "out", "body": "See you at five, Quinn", "ts": 12.0},
        {"id": "sent:1795635000", "dir": "out", "body": "w_no id came back", "ts": 13.0}]}
    store.save("mensajeria", db)
    return md


def test_it_takes_back_the_last_message_of_ours_that_has_a_real_id(box):
    r = box.apply_action("unsend", {"contact": "Quinn"})
    assert r["ok"] and r["result"]["text"] == "See you at five, Quinn", r
    db = box.load_db()
    order = db["pending_trash"][0]
    assert (order["platform"], order["chatId"], order["messageId"]) == ("whatsapp", CHAT, "w_C3"), order
    row = next(o for o in db["outbox"] if o["ref"] == order["ref"])
    assert row["kind"] == "unsend" and row["state"] == "queued" and row["name"] == "Quinn", row


def test_the_words_he_names_choose_the_message_and_only_one_of_ours(box):
    assert box.apply_action("unsend", {"contact": "Quinn", "text": "five, quinn."})["ok"]
    assert box.load_db()["pending_trash"][0]["messageId"] == "w_A1"
    no = box.apply_action("unsend", {"contact": "Quinn", "text": "ok"})          # hers: never ours to delete
    assert no["ok"] is False and no["error"] == "no_message", no
    assert len(box.load_db()["pending_trash"]) == 1


def test_another_channel_is_a_declared_refusal_that_names_it(box):
    no = box.apply_action("unsend", {"contact": "Quinn", "channel": "email"})
    assert no["ok"] is False and no["error"] == "unsupported" and "pending_trash" not in box.load_db(), no
    assert "mail" in no["message"].lower(), no
    from widgets.mensajeria.actions.send import would_refuse
    assert would_refuse("unsend", {"contact": "Quinn", "channel": "email"})["error"] == "unsupported"
    assert would_refuse("unsend", {"contact": "Quinn"}) is None


def test_it_asks_once_with_the_words_and_the_chat_it_found(box):
    from nucleo.workers import exit_risk
    from widgets import effects
    assert effects.leaves("mensajeria", "unsend") and exit_risk.asks_by_itself("mensajeria", "unsend", {"contact": "Quinn"})
    q = exit_risk.ready_question("mensajeria", "unsend", {"contact": "Quinn"})
    assert "See you at five, Quinn" in q and "Quinn" in q.replace("See you at five, Quinn", ""), q


def test_the_echo_takes_it_out_of_the_conversation_and_settles_its_row(box, monkeypatch):
    from connectors.messaging import store as msgstore
    from widgets.mensajeria.owner import apply as owner_apply
    ref = box.apply_action("unsend", {"contact": "Quinn"})["result"]["ref"]
    monkeypatch.setattr(msgstore, "load", box.load_db)
    monkeypatch.setattr(msgstore, "save", lambda db: box.store.save("mensajeria", db) or db)
    me = type("O", (), {"_gone_sub": object(), "_drain": lambda self, sub: [
        {"platform": "whatsapp", "ref": ref, "chatIds": [CHAT], "messageId": "w_C3"}]})()
    owner_apply._Apply._apply_chats_gone(me)
    db = box.load_db()
    assert [m["id"] for m in db["threads"][KEY]["msgs"]] == ["w_A1", "w_B2", "sent:1795635000"], "the chat stays"
    assert next(o for o in db["outbox"] if o["ref"] == ref)["state"] == "sent"


# ── the connector ──────────────────────────────────────────────────────────────────────────────────────────────────
class _Inbox:
    def __init__(self, orders):
        self._orders = orders

    def drain(self):
        out, self._orders = self._orders, []
        return out


def test_the_connector_deletes_it_through_the_bridge_and_a_refusal_is_the_orders_answer(monkeypatch):
    from connectors.messaging import group_leave, ingest
    from connectors.whatsapp import client, service as wa
    from connectors.whatsapp.service import leave
    posted, gone, failed = [], [], []

    async def fake(method, path, *, body=None, timeout=15.0):
        posted.append((method, path, body))
        if body["messageId"] == "w_old":
            raise client.BridgeError("POST /delete → 500", status=500, error="w_too late")
        return {"success": True, "deleted": body["messageId"]}
    monkeypatch.setattr(client, "_request", fake)
    monkeypatch.setattr(group_leave, "publish_chats_gone",
                        lambda p, ids, ref="", message_id="": gone.append((p, list(ids), ref, message_id)))
    monkeypatch.setattr(ingest, "publish_send_failed", lambda order, reason: failed.append((order["ref"], reason)))
    monkeypatch.setattr(wa, "_trash_inbox", _Inbox([
        {"platform": "whatsapp", "chatId": CHAT, "messageId": "w_C3", "ref": "w_r1"},
        {"platform": "whatsapp", "chatId": CHAT, "messageId": "w_old", "ref": "w_r2"}]))
    asyncio.run(leave._drain_unsends())
    assert posted[0] == ("POST", "/delete", {"chatId": CHAT, "messageId": "w_C3"})
    assert gone == [("whatsapp", [CHAT], "w_r1", "w_C3")] and failed == [("w_r2", "w_too late")]


def test_the_bridge_revokes_the_key_of_a_message_of_ours():
    src = re.sub(r"//[^\n]*", "", BRIDGE.read_text(encoding="utf-8"))
    body = src[src.index("app.post('/delete'"):]
    body = body[:body.index("app.post(", 10)]
    assert re.search(r"delete:\s*\{\s*remoteJid:\s*chatId,\s*fromMe:\s*true,\s*id:\s*messageId\s*\}", body), body
    assert "chatId and messageId are required" in body
