"""«Ábreme el grupo 3»: a place names the row of the list he SEES, and the act takes that row's stable id (V2-965).

The card publishes the rows on screen, in the order he sees them, each keyed by the id its acts take (`ref_index`,
`widgets/mensajeria/screen_index.py`) — the ONE place a position is read: the voice's resolver (`refs.resolve`) and the
numbered brief's tags (`screen_index.at`) turn «the third» into its `chatId`/`messageId`. With a platform's chat list
on screen the places are that list's rows under its kind filter; with the main list, the one inbox's. An act never
reads a place: an id that names nothing is refused, asking which, and nothing is written. Invented chats only.

Disarm: `list_rows` reads the main list whatever is on screen → the third group is another chat → red.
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


def _at(n, field="chatId"):
    from widgets.mensajeria import screen_index
    return screen_index.at(n, field)


@pytest.mark.parametrize("platform,kind,n,opens", [
    ("whatsapp", "group", 3, "whatsapp-4"),        # the third GROUP: Club de lectura
    ("whatsapp", "all", 2, "whatsapp-1"),          # the second row of the whole list: Proyecto Faro
    ("telegram", "channel", 2, "telegram-2"),      # the second channel: Avisos del barrio
])
def test_a_place_on_a_platform_list_names_that_row_and_opens_it_by_id(platform, kind, n, opens):
    data.apply_action("show_view", {"platform": platform, "kind": kind})
    rid = _at(n)
    assert rid == f"{platform}|{opens}", rid
    out = data.apply_action("open", {"chatId": rid})
    assert out.get("ok") is not False, out.get("error")
    assert str(data.load_db()["active_chat"]["chatId"]) == opens


def test_past_the_end_of_the_list_names_nothing():
    data.apply_action("show_view", {"platform": "whatsapp", "kind": "group"})
    assert _at(4) is None


def test_marking_a_chat_read_by_its_id_reaches_the_row_he_sees():
    data.apply_action("show_view", {"platform": "telegram", "kind": "channel"})
    db = data.load_db()
    db["items"].append({"platform": "telegram", "chatId": "telegram-2", "from": "Avisos del barrio", "body": "x",
                        "ts": time.time(), "messageId": "t1"})
    wstore.save("mensajeria", db)
    data.apply_action("readchat", {"chatId": _at(2)})
    read = data.load_db().get("pending_read") or []
    assert [k for k in read if "telegram-2" in str(k)], read
    assert not [k for k in read if "@example.com" in str(k)], "a row of the main list was marked instead"


def test_with_the_main_list_on_screen_the_place_is_the_one_inboxs():
    """V2-955 M3: the main list is the ONE inbox of the chat platforms, newest first — «abre el 2» is its second row
    (Ana Ruiz on WhatsApp, an hour old, then Noticias Tech on Telegram), and a mail is never one of its rows."""
    data.apply_action("show_view", {"platform": "all"})
    data.apply_action("open", {"chatId": _at(2)})
    active = data.load_db()["active_chat"]
    assert (active["platform"], str(active["chatId"])) == ("telegram", "telegram-0"), active


@pytest.mark.parametrize("screen", [{"platform": "all"}, {"platform": "whatsapp"}, {"platform": "whatsapp", "kind": "group"},
                                    {"platform": "telegram", "kind": "channel"}])
def test_the_index_numbers_the_rows_in_the_order_the_card_paints_them(screen):
    """The card paints `inbox` under the platform mark and the kind (`js/inbox.js`): the index's places are that order,
    one chat row per place."""
    from widgets.mensajeria import chatlist
    data.apply_action("show_view", screen)
    painted = [c["name"] for c in data.view_data()["inbox"]
               if (not screen.get("platform") or screen["platform"] == "all" or screen["platform"] in c["platforms"])
               and chatlist.matches(c, screen.get("kind") or "all") and not c["key"].startswith("d:")]
    from widgets.mensajeria import screen_index
    rows = [r for r in screen_index.ref_index() if r["field"] == "chatId"]
    assert [r["label"] for r in rows] == painted
    assert [r["no"] for r in rows] == list(range(1, len(painted) + 1))


@pytest.mark.parametrize("action", ["readchat", "hide"])
def test_a_write_by_id_names_the_chat_it_reaches_and_refuses_an_id_that_is_not_there(action):
    """Both write in his real app: they say WHICH chat — before the owner runs them, and when they ran — and an id that
    names no chat is refused, with nothing written."""
    data.apply_action("show_view", {"platform": "whatsapp", "kind": "group"})
    rid = _at(2)
    said = data.answer_action(action, {"chatId": rid})
    assert said["ok"] and said["result"]["chat"] == "Cena del jueves" and said["result"]["will"] == action
    done = data.apply_action(action, {"chatId": rid})
    assert done["ok"] and done["result"]["chat"] == "Cena del jueves"
    before = data.load_db()
    for got in (data.answer_action(action, {"chatId": "nope-9"}), data.apply_action(action, {"chatId": "nope-9"})):
        assert got["ok"] is False and got.get("asks") == "which", got
    after = data.load_db()
    assert after.get("pending_read") == before.get("pending_read")
    assert after.get("muted_channels") == before.get("muted_channels")


_WRITES = (("readchat", "chatId"), ("hide", "chatId"), ("read", "messageId"), ("dismiss", "messageId"),
           ("archive", "messageId"), ("trash", "messageId"))


@pytest.mark.parametrize("action,field", _WRITES)
@pytest.mark.parametrize("screen", [{"platform": "all"}, {"platform": "whatsapp", "kind": "group"}])
def test_a_write_on_an_id_that_names_nothing_asks_which_and_writes_nothing(action, field, screen):
    """2026-11-25, on his engine: «márcame como leído el chat 99» marked row 22 of his real WhatsApp. A write in his apps
    takes an id; one that names nothing is refused and marked as a question to him (`asks: which`), which holds every
    other act of that answer (node 13.194) — before the owner runs it and when it runs — and nothing is written. A
    PLACE is no id at all: the act does not declare `n`, and the funnel refuses it."""
    data.apply_action("show_view", screen)
    before = {k: data.load_db().get(k) for k in ("items", "pending_read", "pending_archive", "pending_trash",
                                                 "muted_channels")}
    bad = {field: "whatsapp|nope|99" if field == "messageId" else "whatsapp|nope"}
    for got in (data.answer_action(action, bad), data.apply_action(action, bad)):
        assert got and got["ok"] is False, (action, got)
        assert got.get("asks") == "which" or got.get("error") in ("no_message", "email_only"), (action, got)
    from nucleo.conversation_host.acts_widget import receipt   # the seam to the gateway: the mark survives the cut
    got = data.answer_action(action, bad)
    if got.get("asks"):
        big = {**{k: v for k, v in got.items() if k != "asks"}, "items": [{"n": i, "text": "w" * 300} for i in range(40)],
               "asks": got["asks"]}                   # the mark after a view too big to fit: the fields are cut
        assert receipt("mensajeria", big, False).get("asks") == "which", f"{action}'s mark is cut out of its receipt"
    from widgets import contract
    assert contract.guard("mensajeria", action, {"n": 2}) is not None or action in ("read", "dismiss", "readchat", "hide"), \
        f"{action} took a place"
    after = {k: data.load_db().get(k) for k in before}
    assert after == before, f"{action} wrote something for a row that is not there"
