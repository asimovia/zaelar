"""V2-850 · the people he talks to on WhatsApp are in his directory: the import reads the CHAT book, not only the
address book.

Measured on his own engine (2026-11-04): the bridge's address book held 4 contacts — a linked device is told almost
nothing of the phone's contacts — while its chat book named 200+ conversations. «Unai Garmendia» and «Neka Lurra»
existed only there, so «pregunta a Unai si ha probado Zaelar» could never reach the Unai he writes to: fourteen
«Unai» rows from an old Google import came back instead, none of them reachable on WhatsApp.

  · a named one-to-one chat is a person: name, the chat to reach them, and when they last talked (so the directory
    reads them as ACTIVE, closest first);
  · a group, a feed, or a chat named only by its number is not;
  · the import is the contacts card's own merge, so a chat already folded in is matched, never duplicated.
"""
from __future__ import annotations

import asyncio
import re
import time

import pytest

from connectors.whatsapp.service import directory as wa


def _chat(jid, name, ts=None, group=False):
    return {"id": jid, "name": name, "isGroup": group, "ts": ts if ts is not None else time.time() - 86400}


def test_a_named_chat_is_a_person_and_the_rest_are_not():
    p = wa.person_of_chat(_chat("100000000000747@lid", "Unai Garmendia"))
    assert p["name"] == "Unai Garmendia" and p["phone"] == "", "a @lid is not a phone number"
    ch = p["channels"][0]
    assert ch["chatId"] == "100000000000747@lid" and ch["source"] == "chat" and ch["last_seen"] > 0
    assert wa.person_of_chat(_chat("34600000001@s.whatsapp.net", "Rowan Lee"))["phone"] == "+34600000001"
    assert wa.person_of_chat(_chat("120363000@g.us", "Familia", group=True)) is None
    assert wa.person_of_chat(_chat("status@broadcast", "Status")) is None
    assert wa.person_of_chat(_chat("100000000000272@lid", "100000000000272")) is None, "a number is not a name"


def test_the_chat_book_is_read_page_by_page(monkeypatch):
    pages = [{"chats": [_chat("1@lid", "Neka Lurra", 300), _chat("2@g.us", "Grupo", 290, group=True)],
              "complete": False},
             {"chats": [_chat("3@lid", "Unai Garmendia", 200)], "complete": True}]
    asked = []

    async def get_chats(before=None, limit=20):
        asked.append(before)
        return pages[len(asked) - 1]
    monkeypatch.setattr(wa.client, "get_chats", get_chats)
    people = asyncio.run(wa.chat_people(set()))
    assert [p["name"] for p in people] == ["Neka Lurra", "Unai Garmendia"] and asked == [None, 290.0]
    asked.clear()
    assert asyncio.run(wa.chat_people({"1@lid", "3@lid"})) == [], "the address book already gave them"


@pytest.fixture
def ct(tmp_path, monkeypatch):
    """ISOLATED store — never the operator's real directory."""
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    from widgets import directory
    directory._WINDOW.clear()
    from widgets.contactos import data as d
    db = d.load_db()
    for i, n in enumerate(["Psm Unai Bastida", "Unai Elorza", "Unai Herran"]):
        db["contacts"].append({"id": f"g{i}", "kind": "person", "name": n, "channels": [],
                               "phone": f"+34 611 000 {i:03d}"})   # reachable, as imported rows are (V2-854)
    d.store.save(d.WIDGET_ID, db)
    yield d, directory
    directory._WINDOW.clear()


def test_imported_he_is_the_unai_he_talks_to(ct):
    d, directory = ct
    from widgets.contactos import imports
    db = d.load_db()
    rows = [wa.person_of_chat(_chat("100000000000747@lid", "Unai Garmendia"))]
    assert imports.merge_contacts(db, rows, source="whatsapp")["added"] == 1
    assert imports.merge_contacts(db, rows, source="whatsapp")["added"] == 0, "the same chat is matched, not doubled"
    d.store.save(d.WIDGET_ID, db)
    hits = directory.resolve("Unai")
    assert hits[0]["name"] == "Unai Garmendia" and directory.level(hits[0]) >= directory.ACTIVE
    from widgets.messages.outbound import targets
    t = targets.resolve_target({"contact": "Unai Garmendia", "text": "¿has probado Zaelar?"})
    assert t["ok"] is True and t["platform"] == "whatsapp" and t["chatId"] == "100000000000747@lid"


def test_the_import_the_card_asks_for_carries_the_chats(monkeypatch):
    """The wiring: «sync WhatsApp» on the contacts card is `_drain_contacts`, and it must hand over the chats too."""
    class _Inbox:
        def drain(self):
            return [{"platform": "whatsapp"}]

    async def get_contacts():
        return {"contacts": [{"id": "34600000001@s.whatsapp.net", "name": "Rowan Lee"}], "groups": [], "partial": True}

    async def get_chats(before=None, limit=20):
        return {"chats": [_chat("100000000000747@lid", "Unai Garmendia"), _chat("34600000001@s.whatsapp.net", "Rowan")],
                "complete": True}
    sent = []
    monkeypatch.setattr(wa._svc, "_contacts_inbox", _Inbox())
    monkeypatch.setattr(wa.client, "get_contacts", get_contacts)
    monkeypatch.setattr(wa.client, "get_chats", get_chats)
    monkeypatch.setattr(wa.ingest, "publish_contacts", lambda p, people, groups, **k: sent.append(people))
    asyncio.run(wa._drain_contacts())
    assert [p["name"] for p in sent[0]] == ["Rowan Lee", "Unai Garmendia"], "his saved name wins; the chat adds Unai"


def test_a_chat_is_linked_by_its_phone_and_found_by_either_name(ct):
    """His rule (2026-11-04): contacts are linked by phone or email. The chat «Unai Garmendia» (a @lid whose session
    mapping knows the phone) is the «Unai GT» of his address book — one person, found by both names; the row he
    made here keeps his name (titular, 2026-11-22) and the chat's name finds it too."""
    d, directory = ct
    from widgets.contactos import imports
    db = d.load_db()
    db["contacts"].append({"id": "g9", "kind": "person", "name": "Unai GT", "phone": "600 51 43 78", "channels": []})
    rows = [wa.person_of_chat({**_chat("100000000000747@lid", "Unai Garmendia"), "phoneNumber": "34600514378"})]
    got = imports.merge_contacts(db, rows, source="whatsapp")
    assert got["added"] == 0 and got["filled"] == 1, "matched by the phone, not added beside him"
    d.store.save(d.WIDGET_ID, db)
    unai = next(c for c in d.load_db()["contacts"] if c["id"] == "g9")
    assert unai["name"] == "Unai GT" and unai["channels"][0]["chatId"] == "100000000000747@lid"
    assert [c["id"] for c in directory.resolve("Unai Garmendia")] == ["g9"]
    assert directory.resolve("Unai")[0]["id"] == "g9", "the Unai he talks to comes first"
    assert [c["id"] for c in directory.resolve("Unai GT")] == ["g9"]


def test_the_bridge_hands_the_phone_of_a_linked_identity():
    import pathlib
    src = (pathlib.Path(wa.__file__).parents[1] / "bridge" / "bridge.js").read_text(encoding="utf-8")
    assert "lidToPhone[lid]" in src and "phoneNumber" in src.split("app.get('/chats'")[1].split("app.post(")[0]


def test_asked_about_the_chat_name_the_record_says_it_is_the_same_person(ct):
    d, _directory = ct
    from widgets.contactos import imports, lookup
    db = d.load_db()
    db["contacts"].append({"id": "g9", "kind": "person", "name": "Unai GT", "phone": "600 51 43 78", "channels": []})
    imports.merge_contacts(db, [wa.person_of_chat({**_chat("100000000000747@lid", "Unai Garmendia"),
                                                    "phoneNumber": "34600514378"})], source="whatsapp")
    d.store.save(d.WIDGET_ID, db)
    ans = lookup.read_query("Is there a contact named Unai Garmendia?")
    assert re.search(r"«Unai GT» \[contactId [^\]]+\] · también se llama «Unai Garmendia»", ans), "his name is shown; the chat's name says it is her"


def test_his_word_for_the_chat_names_the_contact_it_is_linked_to(ct):
    """«pregunta a Unai Garmendia…» then «sí, es él» → `send_to {contact: "Unai GT"}`: the person he named, by the
    name his chat shows — no «are you sure?» over a recipient he did name."""
    d, _directory = ct
    from widgets.contactos import imports
    from nucleo.acts import message as gate
    db = d.load_db()
    db["contacts"].append({"id": "g9", "kind": "person", "name": "Unai GT", "phone": "600 51 43 78", "channels": []})
    imports.merge_contacts(db, [wa.person_of_chat({**_chat("100000000000747@lid", "Unai Garmendia"),
                                                    "phoneNumber": "34600514378"})], source="whatsapp")
    d.store.save(d.WIDGET_ID, db)
    assert gate.is_his("Unai GT", ["Unai Garmendia"]) is True
    assert gate.is_his("Unai GT", ["ask Unai Herran"]) is False

