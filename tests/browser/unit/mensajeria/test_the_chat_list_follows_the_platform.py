"""The messaging card's lists follow the platforms, not the snapshot taken the last time a platform was entered.

Three readings of one class — the card drew what it had stored and nothing brought it back to the platform:
  * reading the card (or asking about messages) asks every connected platform for its first page again, bounded;
  * the inbox's conversations are ordered by their newest message, as the platform's own list, not by urgency rank;
  * a platform's unread counter (absolute: the trailing N of the chat) retires pending messages read elsewhere,
    the state a missed live read receipt would have carried.
"""
from __future__ import annotations

import time

import pytest

from connectors.messaging import store as msgstore
from widgets import store as wstore
from widgets.mensajeria import chatlist, data, inbox_read


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    from nucleo import consent
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    consent._reset_for_tests()
    db = data.load_db()
    db.setdefault("platforms", {})["telegram"] = {"status": "connected"}
    db["platforms"]["whatsapp"] = {"status": "connected"}
    wstore.save("mensajeria", db)
    yield
    consent._reset_for_tests()


def _item(platform, chat, mid, ts, urg="baja", **kw):
    return {"platform": platform, "chatId": chat, "messageId": mid, "from": chat, "body": mid, "ts": ts,
            "urgencia": urg, "dirigido_a_mi": True, **kw}


def _with_items(items):
    db = data.load_db()
    db["items"] = items
    wstore.save("mensajeria", db)


def _first_page_asks():
    return sorted(o["platform"] for o in data.load_db().get("pending_chats") or [] if o.get("before") is None)


def test_reading_the_card_asks_every_connected_platform_once_per_window():
    data.view_data()
    assert _first_page_asks() == ["telegram", "whatsapp"], "showing the card asks each platform's first page"
    data.view_data()
    assert _first_page_asks() == ["telegram", "whatsapp"], "an ask in flight is not queued twice"
    msgstore.add_chats("telegram", {"chats": [], "before": None, "complete": True})
    data.view_data()
    assert _first_page_asks() == ["telegram", "whatsapp"], "answered just now: no new ask inside REFRESH_S"


def test_a_question_about_messages_asks_too_and_a_disconnected_platform_is_not_asked():
    db = data.load_db()
    db["platforms"]["whatsapp"] = {"status": "connecting"}
    wstore.save("mensajeria", db)
    inbox_read.read_query("¿tengo mensajes nuevos?")
    assert _first_page_asks() == ["telegram"], "nothing drains an order for a platform that is not connected"


def test_the_inbox_lists_conversations_newest_first_whatever_their_urgency():
    now = time.time()
    _with_items([_item("whatsapp", "old@g.us", "a", now - 30 * 86400, urg="alta"),
                 _item("telegram", "-100", "b", now - 3600, urg="baja"),
                 _item("whatsapp", "mid@s", "c", now - 5 * 86400, urg="media"),
                 _item("whatsapp", "mid@s", "d", now - 2 * 86400, urg="baja")])
    chats = data.view_data()["chats"]
    assert [c["chatId"] for c in chats] == ["-100", "mid@s", "old@g.us"]
    assert [c["n"] for c in chats] == [1, 2, 3]
    assert chats[1]["lastBody"] == "d", "a chat's row shows its newest pending message"


def test_the_platform_unread_counter_retires_messages_read_elsewhere():
    now = time.time()
    _with_items([_item("whatsapp", "fam@g.us", f"m{i}", now - 3600 * (10 - i)) for i in range(6)]
                + [_item("whatsapp", "work@s", "w1", now - 7200), _item("whatsapp", "new@s", "n1", now - 60)])
    msgstore.add_chats("whatsapp", {"before": None, "chats": [
        {"chatId": "fam@g.us", "unread": 2, "ts": now - 3600 * 5},     # m0..m5 ≤ row ts; the newest 2 still unread
        {"chatId": "work@s", "unread": 0, "ts": now - 7200},            # read on the phone
        {"chatId": "new@s", "unread": 0, "ts": now - 600},              # the pending one arrived after this snapshot
        {"chatId": "x@s", "unread": None, "ts": now}]})                 # unknown counter: touches nothing
    left = sorted(it["messageId"] for it in data.load_db()["items"])
    assert left == ["m4", "m5", "n1"]


def test_an_unknown_counter_never_empties_a_chat():
    now = time.time()
    _with_items([_item("whatsapp", "a@s", "a1", now - 60)])
    from connectors.whatsapp.service import directory
    row = directory._chat_row({"id": "a@s", "ts": now})
    assert row["unread"] is None, "a bridge row without a counter is not «nothing unread»"
    msgstore.add_chats("whatsapp", {"before": None, "chats": [row]})
    assert [it["messageId"] for it in data.load_db()["items"]] == ["a1"]
