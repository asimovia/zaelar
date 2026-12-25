"""Each arrival and network attempt has one private observer event with a bounded outcome."""
from __future__ import annotations

import asyncio
from email.message import EmailMessage
from types import SimpleNamespace

import pytest

import bus
from connectors.messaging import calls, ingest


@pytest.fixture
def rows(monkeypatch):
    bus.reset()
    out: list[dict] = []
    import voice.observer as obs

    def fake_emit(kind, label, text="", role="", extra=None, piece=None, src=None):
        out.append({"kind": kind, "src": src, "label": label, "text": text, "role": role, **(extra or {}),
                    **({"piece": piece} if piece else {})})
    monkeypatch.setattr(obs, "emit", fake_emit)
    yield out
    bus.reset()


def test_an_inbound_message_is_one_row_with_sender_subject_and_a_bounded_excerpt(rows):
    body = "Hola, te paso la factura de octubre. " * 20
    ingest.publish_msg("email", {"messageId": "m1", "chatId": "ana@example.org", "senderName": "Ana",
                                 "subject": "Factura octubre", "body": body, "attachments": ["a.pdf"],
                                 "password": "never-here"})
    assert len(rows) == 1
    r = rows[0]
    assert (r["kind"], r["label"], r["platform"], r["op"]) == ("connector", "📨 email", "email", "inbound")
    assert r["src"] == "connectors/email/service/inbound.py"
    assert r["message_id"] and r["thread_id"] and r["event_id"]
    assert r["attachments"] == 1 and r["group"] is False
    assert not r["text"] and not any(v in str(r) for v in ("Ana", "example.org", "Factura", "Hola", "never-here"))
    assert "body" not in r and "password" not in r, "neither headers nor excerpts travel"


def test_a_group_message_names_its_chat_and_a_feed_leaves_nothing(rows):
    ingest.publish_msg("whatsapp", {"messageId": "w1", "chatId": "1@g.us", "senderName": "Luis", "chatName": "Familia",
                                    "isGroup": True, "body": "hola"})
    ingest.publish_msg("whatsapp", {"messageId": "w2", "chatId": "status@broadcast", "body": "a status"})
    assert [r["label"] for r in rows] == ["📨 whatsapp"]
    assert rows[0]["thread_id"] and "Familia" not in str(rows) and rows[0]["group"] is True


def test_the_email_seam_records_a_reply_that_left_and_a_send_that_did_not(rows, monkeypatch):
    from connectors.email.mailbox import smtp

    class _Smtp:
        def send_message(self, msg): pass
        def quit(self): pass
    ok_self = SimpleNamespace(_connect_smtp=lambda: _Smtp(), _smtp_login=lambda s: None)
    msg = EmailMessage(); msg["To"] = "ana@example.org"; msg["In-Reply-To"] = "<x@y>"
    assert smtp._SmtpMixin._deliver(ok_self, msg, "<id>") == (True, "<id>")

    def _refuse():
        raise ConnectionRefusedError("smtp down")
    bad_self = SimpleNamespace(_connect_smtp=_refuse, _smtp_login=lambda s: None)
    msg2 = EmailMessage(); msg2["To"] = "luis@example.org"
    ok, info = smtp._SmtpMixin._deliver(bad_self, msg2, "<id2>")
    assert ok is False and "smtp down" in info
    a, b = rows
    assert (a["label"], a["op"], a["ok"], a["destination"]) == ("📤 email · reply · ✅", "reply", True, "email")
    assert (b["label"], b["op"], b["ok"], b["destination"]) == ("📤 email · send · ⚠️", "send", False, "email")
    assert a["thread_id"] != b["thread_id"] and "example.org" not in str(rows) and "smtp down" not in str(rows)
    assert b["error"] == "unavailable" and isinstance(b["ms"], int)


def test_the_whatsapp_seam_records_the_bridge_call_and_its_real_cause(rows, monkeypatch):
    from connectors.whatsapp import client
    from connectors.whatsapp.service import outbound

    async def send_ok(chat_id, text, reply_to=None):
        return {"messageId": "wa-1"}
    monkeypatch.setattr(client, "send_message", send_ok)
    assert asyncio.run(outbound._send("34600@s.whatsapp.net", "hola", [], reply_to="m9")) == {"messageId": "wa-1"}

    async def send_bad(chat_id, text, reply_to=None):
        raise client.BridgeError("bridge", status=503, error="not connected")
    monkeypatch.setattr(client, "send_message", send_bad)
    with pytest.raises(client.BridgeError):
        asyncio.run(outbound._send("34600@s.whatsapp.net", "hola", []))
    a, b = rows
    assert (a["platform"], a["op"], a["ok"], a["destination"]) == ("whatsapp", "reply", True, "whatsapp")
    assert "34600" not in str(rows) and a["provider_id"]
    assert (b["op"], b["ok"], b["error"]) == ("send", False, "unavailable")


def test_the_telegram_seam_records_the_telethon_call(rows, monkeypatch):
    from connectors.telegram import service as _svc        # the facade first: it binds account_ops
    from connectors.telegram import account_ops

    async def send_message(peer, text, reply_to=None, parse_mode=None):
        return SimpleNamespace(id=5, chat_id=peer)
    monkeypatch.setattr(_svc, "_client", SimpleNamespace(send_message=send_message))
    sent = asyncio.run(account_ops._send(123, "hola", []))
    assert sent.id == 5
    assert rows[0]["label"] == "📤 telegram · send · ✅" and rows[0]["thread_id"] and "to" not in rows[0] and rows[0]["ok"] is True


def test_a_record_that_fails_never_takes_the_message_with_it(monkeypatch):
    import voice.observer as obs

    def boom(*a, **k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(obs, "emit", boom)
    calls.inbound("email", {"body": "x"})
    calls.sent("email", "send", ok=True, ms=1)
    bus.reset()
    sub = bus.subscribe(ingest.TOPIC_MSG)
    ingest.publish_msg("telegram", {"messageId": "m1", "body": "hola"})
    assert sub.queue.get_nowait()["messageId"] == "m1"
    bus.reset()


@pytest.mark.parametrize("returned", ["m1", "m2", None])
def test_reply_link_requires_the_provider_quote(rows, monkeypatch, returned):
    from connectors.whatsapp import service
    from connectors.whatsapp.service import outbound
    from unittest.mock import AsyncMock
    sent = []
    order = {"chatId": "g", "messageId": "m1", "accountId": "a", "text": "private"}
    send = AsyncMock(return_value={"messageId": "out", "accountId": "a", "replyTo": returned})
    monkeypatch.setattr(service, "_send", send)
    monkeypatch.setattr(service, "_published", set())
    monkeypatch.setattr(ingest, "publish_msg_out", lambda p, m: sent.append(m))
    assert asyncio.run(outbound._reply_one(order))
    assert send.await_args.kwargs["reply_to"] == "m1"
    assert sent[0].get("replyTo", "") == ("m1" if returned == "m1" else "")
    assert sent[0]["accountId"] == "a"
    assert send.await_args.kwargs["account"] == "a"


def test_reply_link_bridge_enforces_account_and_original_before_network():
    from pathlib import Path
    import subprocess
    js = Path("connectors/whatsapp/bridge/bridge.js").read_text()
    subprocess.run(["node", "--check", "connectors/whatsapp/bridge/bridge.js"], check=True)
    subprocess.run(["node", "--input-type=module", "-e", """
        import {createHash} from 'crypto';
        import assert from 'node:assert/strict';
        const MAX_RECENT_IDS = 50;
        const calls = [];
        const sock = {user:{id:'own'}, sendMessage:async (...args)=>calls.push(args)};
    """ + js[js.index("const quoteSources"):js.index("function formatOutgoingMessage")]
        + js[js.index("function getMessageContent"):js.index("mkdirSync(SESSION_DIR")] + """
        const original = {key:{remoteJid:'g', id:'m'}, message:{conversation:'private'}};
        const account = rememberQuote(original, 'g').accountId;
        const send = () => sendWithTimeout('g', {text:'test'}, 500, 'm', account);
        assert.throws(() => sendWithTimeout('g', {}, 500, 'm'), /account_changed/);
        sock.user.id = 'other';
        assert.throws(send, /account_changed/);
        sock.user.id = 'own';
        await send();
        assert.deepEqual(calls[0][2], {quoted:original});
        quoteSources.clear();
        assert.throws(send, /quoted_message_unavailable/);
        assert.equal(calls.length, 1);
    """], check=True)


def test_reply_link_account_before_mail_send_and_telegram_reply(rows, monkeypatch):
    from connectors.email.service import orders
    from connectors.telegram.service import outbound
    from unittest.mock import Mock, AsyncMock
    emitted, failed = [], []
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(ingest, "publish_msg_out", lambda p, m: emitted.append(m))
    monkeypatch.setattr(ingest, "publish_send_failed", lambda r, reason, code="": failed.append(reason))
    monkeypatch.setattr(orders.config, "signature_lines", lambda: [])
    mb = SimpleNamespace(address="own", send_message=Mock(return_value=(True, "<real>")))
    tg = SimpleNamespace(_self_id=9)
    monkeypatch.setattr(outbound._svc, "_client", tg)
    send = AsyncMock(return_value=SimpleNamespace(id=8, chat_id=3, reply_to_msg_id=7))
    monkeypatch.setattr(outbound._svc, "_send", send)
    for platform, owner, slot, own in (("email", orders, "_send_inbox", mb.address),
                                       ("telegram", outbound, "_reply_inbox", tg._self_id)):
        account = ingest.account_ref(platform, own)
        batch = [dict(chatId="3", messageId="3:7", accountId=a, text="private") for a in ("wrong", account)]
        monkeypatch.setattr(owner._svc, slot, SimpleNamespace(drain=lambda: batch))
        asyncio.run(orders._drain_sends(mb) if platform == "email" else outbound._drain_replies())
        assert emitted[-1]["accountId"] == account
    assert failed == ["account_changed"] * 2 and mb.send_message.call_count == send.await_count == 1
    assert emitted[0]["messageId"] == emitted[0]["msgid"] == "<real>"
    assert emitted[1]["replyTo"] == "3:7"
    batch[:] = [dict(batch[-1], messageId="4:7")]
    asyncio.run(outbound._drain_replies())
    assert failed[-1] == "quoted_message_unavailable" and send.await_count == 1


def test_reply_link_trace_joins_operation_parent_and_receipt_without_content(rows):
    order = {"platform": "telegram", "chatId": "private-chat", "accountId": "private-account",
             "ref": "private-order", "messageId": "private-mid", "text": "private-body"}
    ingest.publish_msg("telegram", order)
    ingest.publish_reply(order)
    ingest.publish_msg_out("telegram", dict(order, messageId="private-out", replyTo=order["messageId"]))
    original, queued, receipt = rows
    assert len({r["event_id"] for r in rows}) == 3 and "private" not in str(rows)
    assert original["message_id"] == queued["cause_id"] == receipt["cause_id"]
    assert queued["operation_id"] == receipt["operation_id"] != ""
    assert all(r["ms"] >= 0 and r["result"] and r["origin"] and r["destination"] for r in rows)


def test_combined_review_telegram_checks_the_copy_and_keeps_failures_private(rows, monkeypatch, tmp_path):
    from pathlib import Path
    from connectors import exit as door
    from connectors.messaging.store import media
    from connectors.telegram.service import outbound
    from widgets import store
    monkeypatch.setattr(store, "data_dir", lambda *a: str(tmp_path))
    path = tmp_path / "up_a"
    path.write_bytes(b"approved")
    proof = media.attachment_ref([str(path)])
    order = dict(platform="telegram", chatId="3", accountId=ingest.account_ref("telegram", 9),
                 messageId="3:7", text="private-body", attachments=[str(path)], _file_ref=proof, lane=door.WORKER)
    events, copies = [], []
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(bus, "emit_sync", lambda topic, payload: events.append((topic, payload)))
    monkeypatch.setattr(outbound._svc, "_client", SimpleNamespace(_self_id=9))

    async def submit(chat, text, files, reply_to):
        copies.append(Path(files[0]))
        assert chat == 3 and reply_to == 7 and copies[-1] != path and copies[-1].read_bytes() == b"approved"
        return SimpleNamespace(id=8, chat_id=3, reply_to_msg_id=7)

    monkeypatch.setattr(outbound._svc, "_send", submit)
    assert door.leave(door.REPLY, order)
    queued = events[-1][1]
    monkeypatch.setattr(outbound._svc, "_reply_inbox", SimpleNamespace(drain=lambda: [queued]))
    asyncio.run(outbound._drain_replies())
    assert len(copies) == 1 and not copies[0].exists() and events[-1][1]["replyTo"] == "3:7"
    path.write_bytes(b"changed")
    asyncio.run(outbound._drain_replies())
    assert len(copies) == 1 and events[-1][1]["reason"] == "held:attachment_changed"
    ingest.publish_send_failed(order, "private-error")
    assert "_file_ref" not in events[-1][1] and order["_file_ref"] == proof
    assert "private-" not in str(rows) and proof not in str(rows)
