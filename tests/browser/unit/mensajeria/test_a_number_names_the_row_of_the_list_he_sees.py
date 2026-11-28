"""«Ábreme el grupo 3»: a number names the row of the list he SEES, and nothing else (plan «widgets-protocolo-y-estado»
§4: the widget resolves its own targets).

With a platform's chat list on screen (WhatsApp groups, Telegram channels), `open {n}` opened the n-th row of the MAIN
list, a different conversation, and `readchat {n}` marked that other one read in his real app. Now the number counts
the rows the platform list shows, under its kind filter; with the main list on screen it is the main list's number,
as before. Invented chats only.

Disarm: `row_at` reads only the main list → the group asked by its number is another chat → red.
"""
from __future__ import annotations

import time

import pytest

from connectors.messaging import store as msgstore
from widgets import store as wstore
from widgets.mensajeria import data


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    from nucleo import consent
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    consent._reset_for_tests()
    db = data.load_db()
    db["platforms"] = {"whatsapp": {"status": "connected"}, "telegram": {"status": "connected"}}
    now = time.time()
    db["items"] = [{"n": i + 1, "platform": "email", "chatId": f"m{i}@example.com", "from": f"Correo {i}",
                    "body": "hola", "ts": now - 60 * i, "messageId": f"e{i}"} for i in range(5)]
    wstore.save("mensajeria", db)
    for platform, rows in {
        "whatsapp": [("Ana Ruiz", "person"), ("Proyecto Faro", "group"), ("Luis Gil", "person"),
                     ("Cena del jueves", "group"), ("Club de lectura", "group")],
        "telegram": [("Noticias Tech", "channel"), ("Marta Sol", "person"), ("Avisos del barrio", "channel")],
    }.items():
        msgstore.add_chats(platform, {"chats": [{"chatId": f"{platform}-{i}", "name": name, "kind": kind,
                                                 "ts": now - 3600 * (i + 1), "unread": 0}
                                                for i, (name, kind) in enumerate(rows)],
                                      "before": None, "nextBefore": None, "complete": True})
    yield
    consent._reset_for_tests()


@pytest.mark.parametrize("platform,kind,n,opens", [
    ("whatsapp", "group", 3, "whatsapp-4"),        # the third GROUP: Club de lectura
    ("whatsapp", "all", 2, "whatsapp-1"),          # the second row of the whole list: Proyecto Faro
    ("telegram", "channel", 2, "telegram-2"),      # the second channel: Avisos del barrio
])
def test_a_number_on_a_platform_list_opens_that_row(platform, kind, n, opens):
    data.apply_action("show_view", {"platform": platform, "kind": kind})
    out = data.apply_action("open", {"n": n})
    assert out.get("ok") is not False, out.get("error")
    assert str(data.load_db()["active_chat"]["chatId"]) == opens


def test_past_the_end_of_the_list_opens_nothing():
    data.apply_action("show_view", {"platform": "whatsapp", "kind": "group"})
    out = data.apply_action("open", {"n": 4})
    assert out.get("ok") is False and not data.load_db().get("active_chat")


def test_marking_a_chat_read_by_number_reaches_the_row_he_sees():
    data.apply_action("show_view", {"platform": "telegram", "kind": "channel"})
    db = data.load_db()
    db["items"].append({"platform": "telegram", "chatId": "telegram-2", "from": "Avisos del barrio", "body": "x",
                        "ts": time.time(), "messageId": "t1"})
    wstore.save("mensajeria", db)
    data.apply_action("readchat", {"n": 2})
    read = data.load_db().get("pending_read") or []
    assert [k for k in read if "telegram-2" in str(k)], read
    assert not [k for k in read if "@example.com" in str(k)], "a row of the main list was marked instead"


def test_with_the_main_list_on_screen_the_number_is_the_one_inboxs():
    """V2-955 M3: the main list is the ONE inbox of the chat platforms, newest first — «abre el 2» is its second row
    (Ana Ruiz on WhatsApp, an hour old, then Noticias Tech on Telegram), and a mail is never one of its rows."""
    data.apply_action("show_view", {"platform": "all"})
    data.apply_action("open", {"n": 2})
    active = data.load_db()["active_chat"]
    assert (active["platform"], str(active["chatId"])) == ("telegram", "telegram-0"), active


@pytest.mark.parametrize("action", ["readchat", "hide"])
def test_a_write_by_number_names_the_chat_it_reaches_and_refuses_a_row_that_is_not_there(action):
    """Both write in his real app: they say WHICH chat — before the owner runs them, and when they ran — and a number
    past the list he sees is refused, with nothing written."""
    data.apply_action("show_view", {"platform": "whatsapp", "kind": "group"})
    said = data.answer_action(action, {"n": 2})
    assert said["ok"] and said["result"]["chat"] == "Cena del jueves" and said["result"]["will"] == action
    done = data.apply_action(action, {"n": 2})
    assert done["ok"] and done["result"]["chat"] == "Cena del jueves"
    before = data.load_db()
    for got in (data.answer_action(action, {"n": 9}), data.apply_action(action, {"n": 9})):
        assert got["ok"] is False and "9" in got["error"]
    after = data.load_db()
    assert after.get("pending_read") == before.get("pending_read")
    assert after.get("muted_channels") == before.get("muted_channels")


_WRITES = ("readchat", "hide", "read", "dismiss", "archive", "trash")


@pytest.mark.parametrize("action", _WRITES)
@pytest.mark.parametrize("screen", [{"platform": "all"}, {"platform": "whatsapp", "kind": "group"}])
def test_a_write_by_number_on_a_row_that_is_not_there_names_only_that_row_and_writes_nothing(action, screen):
    """2026-11-25, on his engine: «márcame como leído el chat 99» was refused with «vuelve a llamar con el `n` de una fila
    que esté en ella», and the model marked row 22 of his real WhatsApp instead. A write in his apps by a number the
    list he sees does not have is refused naming ONLY that number and asking which — no other row named or invited —
    before the owner runs it and when it runs, and nothing is written — and the refusal is marked as a question to him
    (`asks: which`), which holds every other act of that answer (node 13.194)."""
    import re
    data.apply_action("show_view", screen)
    before = {k: data.load_db().get(k) for k in ("items", "pending_read", "pending_archive", "pending_trash",
                                                 "muted_channels")}
    for got in (data.answer_action(action, {"n": 99}), data.apply_action(action, {"n": 99})):
        assert got and got["ok"] is False, (action, got)
        assert re.findall(r"\d+", got["error"]) == ["99"], f"{action} names another row: {got['error']}"
        assert "vuelve a llamar" not in got["error"], f"{action} invites a retry on another row: {got['error']}"
        assert got.get("asks") == "which", f"{action}'s refusal is not marked as a question: it holds nothing (13.194)"
    from nucleo.conversation_host.acts_widget import receipt   # the seam to the gateway: the mark survives the cut
    big = {**{k: v for k, v in got.items() if k != "asks"}, "items": [{"n": i, "text": "w" * 300} for i in range(40)],
           "asks": got["asks"]}                       # the mark after a view too big to fit: the fields are cut
    assert receipt("mensajeria", big, False).get("asks") == "which", f"{action}'s mark is cut out of its receipt"
    after = {k: data.load_db().get(k) for k in before}
    assert after == before, f"{action} wrote something for a row that is not there"
