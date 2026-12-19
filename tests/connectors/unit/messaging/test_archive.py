"""The canonical communications archive (V2-628 F0): the one copy that does not expire.

Before it, every message body was written twice (thread store, msg pill) and both copies expire by design —
a question about a message from a month ago was unanswerable from any store we control. These tests pin the
F0 contract: every write seam lands in the archive, the archive is idempotent under retries and re-fetches,
and a row is still findable when every expiring view has already dropped it.
"""
import time

import pytest

from connectors.messaging import archive
from connectors.messaging import store as msgstore
from memory import db as memdb
from memory import embeddings as mememb


@pytest.fixture(autouse=True)
def _hash_backend(monkeypatch):
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    mememb.reset()
    yield
    mememb.reset()


@pytest.fixture(autouse=True)
def fresh_memory(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    yield
    memdb.reset_db()


@pytest.fixture(autouse=True)
def isolated_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "_db_path", lambda: str(tmp_path / "archive.db"))
    archive.reset()
    yield
    archive.reset()


@pytest.fixture
def isolated_widget_store(monkeypatch):
    state = {"db": msgstore._empty()}
    monkeypatch.setattr(msgstore, "load", lambda: state["db"])
    monkeypatch.setattr(msgstore, "save", lambda db: state.update(db=db) or db)
    yield state


def test_an_inbound_message_outlives_every_expiring_view(isolated_widget_store):
    msgstore.upsert_items("whatsapp", [{
        "messageId": "m1", "chatId": "g9", "senderName": "Marta", "chatName": "Cole 5ºB",
        "isGroup": True, "body": "reunión del comedor el jueves", "urgencia": "media",
        "dirigido_a_mi": False, "ts": time.time(),
    }])
    # Simulate every view expiring: the UI store is wiped entirely.
    isolated_widget_store["db"] = msgstore._empty()
    rows = archive.search(sender="Marta")
    assert rows and rows[0]["body"] == "reunión del comedor el jueves"
    assert rows[0]["direction"] == "in" and rows[0]["platform"] == "whatsapp"


def test_the_same_message_twice_is_one_row():
    msg = {"messageId": "m7", "body": "hola", "ts": 1000.0, "from": "Ana"}
    assert archive.record("telegram", "c1", [msg]) == 1
    assert archive.record("telegram", "c1", [msg]) == 0
    assert archive.stats()["messages"] == 1


def test_an_outbound_reply_lands_and_answers_replied(isolated_widget_store):
    t0 = time.time()
    msgstore.record_outbound("whatsapp", "g9", {"messageId": "o1", "body": "voy yo al comedor",
                                                "ts": t0 + 5}, name="Cole 5ºB")
    assert archive.replied("whatsapp", "g9", after_ts=t0) is None
    row = archive.later("whatsapp", "g9", after_ts=t0)
    assert row is not None and row["direction"] == "out" and row["body"] == "voy yo al comedor"
    assert archive.later("whatsapp", "g9", after_ts=t0 + 10) is None


def test_a_history_landing_is_archived_with_its_chat_label(isolated_widget_store):
    msgs = [{"id": "h1", "who": "Luis", "body": "¿reservamos el hotel?", "ts": 500.0, "dir": "in"},
            {"id": "h2", "who": "yo", "body": "reservo yo mañana", "ts": 600.0, "dir": "out"}]
    msgstore.add_history("telegram", "trip", msgs, name="Viaje Semana Santa", is_group=True)
    rows = archive.search(chat="Viaje")
    assert {r["msg_id"] for r in rows} == {"h1", "h2"}
    assert all(r["chat_name"] == "Viaje Semana Santa" and r["is_group"] == 1 for r in rows)
    assert {r["direction"] for r in rows} == {"in", "out"}
    # A re-fetch of the same window (the 60s-cache / load_more overlap case) inserts nothing twice.
    msgstore.add_history("telegram", "trip", msgs, name="Viaje Semana Santa", is_group=True)
    assert archive.stats()["messages"] == 2


def test_search_walks_text_and_filters():
    now = time.time()
    archive.record("email", "school", [
        {"messageId": "e1", "from": "CRA EL VALLE", "body": "menú del comedor de octubre", "ts": now - 40 * 86400},
        {"messageId": "e2", "from": "CRA EL VALLE", "body": "excursión al museo", "ts": now - 3 * 86400},
        {"messageId": "e3", "from": "Banco", "body": "su recibo", "ts": now - 2 * 86400},
    ], direction="in", chat_name="CRA EL VALLE")
    assert [r["msg_id"] for r in archive.search(q="comedor")] == ["e1"]
    last_month = archive.search(sender="valle", since=now - 30 * 86400)
    assert [r["msg_id"] for r in last_month] == ["e2"], "sender is case-insensitive and `since` bounds the window"
    assert len(archive.search(platform="email")) == 3


def test_a_broken_archive_never_breaks_the_store(isolated_widget_store, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("disk on fire")
    monkeypatch.setattr(archive, "record_items", boom)
    monkeypatch.setattr(archive, "record", boom)
    out = msgstore.upsert_items("telegram", [{"messageId": "x1", "chatId": "c", "senderName": "Eva",
                                              "body": "sigo entrando", "urgencia": "baja"}])
    assert any(it.get("messageId") == "x1" for it in out.get("items", []))


def test_reply_link_is_one_message_in_one_chat_platform_and_account(isolated_widget_store):
    for platform, chat, account in [("telegram", "g", "a"), ("whatsapp", "h", "a"), ("whatsapp", "g", "b")]:
        archive.record(platform, chat, [{"accountId": account, "messageId": "o", "dir": "out",
                                          "replyTo": "a", "body": "other", "ts": 10}])
    msgstore.upsert_items("whatsapp", [{"accountId": "a", "messageId": mid, "chatId": "g",
                                       "body": mid, "timestamp": 1} for mid in ("a", "b")])
    msgstore.record_outbound("whatsapp", "g", {"accountId": "a", "messageId": "o", "replyTo": "b",
                                                "body": "correct", "ts": 11})
    assert archive.replied("whatsapp", "g", 1, account="a", message_id="a") is None
    assert archive.replied("whatsapp", "g", 1, account="a", message_id="b")["body"] == "correct"


def test_reply_link_uses_the_mail_header_never_an_imap_uid_or_ancestor():
    archive.record("email", "sender", [
        {"messageId": "9", "msgid": "<a@example.org>", "body": "a", "ts": 1, "accountId": "acct"},
        {"messageId": "10", "msgid": "<b@example.org>", "body": "b", "ts": 2, "accountId": "acct"},
        {"messageId": "sent", "replyTo": "<b@example.org>", "dir": "out", "body": "direct", "ts": 3,
         "references": ["<a@example.org>", "<b@example.org>"], "accountId": "acct"}])
    assert archive.replied("email", "sender", 1, message_id="9", account="acct") is None
    assert archive.replied("email", "sender", 2, message_id="10", account="acct")["body"] == "direct"


def test_reply_link_migration_preserves_legacy_rowid_fts_and_account_scopes():
    import sqlite3
    with sqlite3.connect(archive._db_path()) as conn:
        conn.executescript("""
            CREATE TABLE messages(id INTEGER PRIMARY KEY, platform TEXT, chat_id TEXT, chat_name TEXT, is_group INTEGER,
                sender TEXT, direction TEXT, ts REAL, body TEXT, media_type TEXT, msg_id TEXT, extension TEXT,
                UNIQUE(platform, chat_id, msg_id));
            CREATE VIRTUAL TABLE messages_fts USING fts5(body,sender,chat_name,content='messages',content_rowid='id');
            INSERT INTO messages VALUES(17,'whatsapp','g','',0,'','in',100,'historic','','x','kept');
            INSERT INTO messages_fts(rowid,body,sender,chat_name) VALUES(17,'historic','','');
        """)
    for _ in range(2):
        archive.reset()
        assert archive.search(q="historic")[0]["id"] == 17
    old = {"messageId": "x", "body": "historic", "ts": 100}
    assert archive.record("whatsapp", "g", [old, {**old, "accountId": "one"}]) == 0
    assert archive.record("whatsapp", "g", [{**old, "accountId": "two", "body": "separate"}]) == 1
    assert [r["id"] for r in archive.by_id("x", account="one")] == [17]
    assert not archive.search(q="historic", account="two")
    assert len(archive.search(q="separate", account="two")) == 1


def test_reply_link_same_sender_uid_two_accounts_round_trip():
    from widgets.messages import rowid
    from widgets.mensajeria.views.archive import _search_archive_answer
    items = [{"accountId": a, "messageId": "42", "chatId": "sender", "body": "sample " + a,
              "timestamp": 10, "msgid": "<same@example.org>"} for a in ("one", "two")]
    msgstore.upsert_items("email", items)
    db = msgstore.load()
    assert len(db["items"]) == 2
    matches = _search_archive_answer({"q": "sample"})["result"]["matches"]
    assert len({r["messageId"] for r in matches}) == 2
    for hit in matches:
        for source in (db, {}):
            row, error = rowid.find(source, hit["messageId"])
            assert not error and row["body"] == hit["body"] == "sample " + row["accountId"]
    assert rowid.find(db, "email|sender|42")[1]["error"] == "ambiguous_id"
    assert len(archive.chats("email")) == 2
    from widgets.messages.outbound import queue
    assert queue._send_key(items[0]) != queue._send_key(items[1])
    echo = dict(messageId="out", accountId="one", body="reply", ts=12)
    msgstore.record_outbound("email", "sender", echo)
    msgstore.record_outbound("email", "sender", dict(echo, ref="order", replyTo="<same@example.org>"))
    saved = msgstore.load()
    assert [m["accountId"] for m in saved["items"]] == ["two"]
    assert saved["threads"]["email|sender"]["msgs"][-1]["ref"] == "order"
    scoped = _search_archive_answer({"q": "sample", "accountId": "two"})["result"]
    assert [m["body"] for m in scoped["matches"]] == ["sample two"]


def test_reply_link_late_quote_is_monotone_and_duplicate_rfc_is_ambiguous():
    def put(mid, **extra):
        archive.record("email", "sender", [dict(accountId="a", messageId=mid, body="sample", ts=1, **extra)])
    put("1", msgid="<x>")
    put("out", dir="out")
    put("out", dir="out", replyTo="<x>")
    put("out", dir="out", replyTo="<y>")
    assert archive.replied("email", "sender", 1, account="a", message_id="1")["msg_id"] == "out"
    put("2", msgid="<x>")
    for mid in ("1", "2"):
        assert not archive.replied("email", "sender", 1, account="a", message_id=mid)


def test_scoped_delivery_read_round_trip_stays_in_the_mailbox(monkeypatch, isolated_widget_store):
    import asyncio
    from unittest.mock import Mock
    from types import SimpleNamespace
    from connectors.email import membership
    from connectors.email.service import inbound, orders
    from connectors.messaging import ingest
    from widgets.messages import shape
    from widgets.mensajeria.owner.apply import _Apply
    mb = SimpleNamespace(address="one", mark_seen=Mock(return_value=True))
    one, two = (ingest.account_ref("email", a) for a in ("one", "two"))
    msgstore.upsert_items("email", [dict(accountId=a, messageId="42", chatId="peer", timestamp=1, body=a)
                                    for a in (one, two)])
    keys = [shape._key(i) for i in msgstore.load()["items"]]
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(orders._svc, "_mark_inbox", SimpleNamespace(drain=lambda: keys))
    asyncio.run(orders._drain_reads(mb))
    mb.mark_seen.assert_called_once_with(["42"])
    assert {k["accountId"] for k in keys} == {one, two}
    events = []
    monkeypatch.setattr(ingest.bus, "emit_sync", lambda topic, msg: events.append(msg))
    monkeypatch.setattr(membership, "check", lambda *a: {"present": {"42"}, "flags": {"42": {"\\Seen"}}})
    asyncio.run(inbound._poll_external_flags(mb))
    assert len(events) == 1 and events[0]["accountId"] == one and events[0]["ids"] == ["42"]
    _Apply._apply_external_reads(SimpleNamespace(_read_sub=None, _drain=lambda sub: events))
    saved = msgstore.load()
    assert [r["accountId"] for r in saved["items"]] == [two]
    assert {m["accountId"] for m in saved["threads"]["email|peer"]["msgs"] if m["read"]} == {one}
    from widgets.mensajeria import mailbox
    mailbox.fold(saved, {"accountId": one, "folder": "INBOX", "gone": ["42"]})
    assert [r["accountId"] for r in saved["items"]] == [two]


def test_combined_review_drafts_keep_the_original_account_and_chain(isolated_widget_store):
    from widgets.mensajeria.actions import replies, send
    from widgets.messages import drafts
    original = dict(platform="email", chatId="peer", messageId="42", accountId="first", references="<root>")
    other = dict(original, accountId="second")
    db = {"items": [other]}
    first = drafts.write(db, original, "body", False)["key"]
    assert drafts.write(db, other, "second", False)["key"] != first
    target, part = send._draft_part(db, db["drafts"][first], "body")
    assert target["accountId"] == "first" and target["references"] == "<root>"
    proof = replies.delivery([(target, part)], [])
    for replacement in (dict(target, accountId="second"), dict(target, references="<other>")):
        assert replies.delivery([(replacement, part)], []) != proof
