"""An open GROUP is one platform-agnostic model (widgets/mensajeria/groups.py): `{id, platform, name, members, messages,
files}`, with its members asked of the connector through the chat list's own queue and answered on the group's list
row. And a group the app just created is in what the brain reads of the card, before any message is — a read that
only saw the inbox concluded a created group had failed.
"""
from __future__ import annotations

import time

import pytest

from connectors.messaging import store as msgstore
from widgets import store as wstore
from widgets.mensajeria import data, inbox_read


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


def _group(platform, cid, name):
    msgstore.add_chats(platform, {"chats": [{"chatId": cid, "name": name, "kind": "group", "ts": time.time()}],
                                  "before": None})


@pytest.mark.parametrize("platform,cid,member", [
    ("whatsapp", "1203@g.us", {"id": "11@lid", "phone": "34600000001", "name": "Quentin Vale", "admin": "admin"}),
    ("telegram", "-1009", {"id": "77", "handle": "orla_q", "name": "Orla Quist", "admin": "owner"}),
])
def test_opening_a_group_asks_its_members_and_shows_them_in_one_shape(platform, cid, member):
    _group(platform, cid, "Lighthouse trip")
    data.apply_action("open", {"platform": platform, "chatId": cid})
    asks = [o for o in data.load_db().get("pending_chats") or [] if o.get("chatId")]
    assert asks == [{"platform": platform, "chatId": cid}], "opening a group asks who is in it, once"
    assert data.view_data()["group"]["members_loading"] is True

    msgstore.add_chats(platform, {"chats": [{"chatId": cid, "kind": "group", "members": [member]}], "chatId": cid})
    v = data.view_data()
    g = v["group"]
    assert {k: g[k] for k in ("id", "platform", "name", "tab")} == {
        "id": cid, "platform": platform, "name": "Lighthouse trip", "tab": "chat"}
    assert g["members"] == [member] and g["members_known"] and not g["members_loading"]
    assert isinstance(g["messages"], list) and isinstance(g["files"], list)
    assert v["chat_list"][platform]["complete"] is False, "a chat's info answer never moves the list's cursor"

    data.apply_action("open", {"tab": "members"})
    assert data.view_data()["group"]["tab"] == "members", "a tab is a screen of the SAME open group"
    assert data.apply_action("open", {"tab": "nonsense"})["ok"] is False


def test_a_group_just_created_is_in_what_the_brain_reads_of_the_card():
    _group("whatsapp", "4455@g.us", "Lighthouse trip")
    answer = inbox_read.read_query("¿se ha creado el grupo?")
    assert "Lighthouse trip" in answer and "grupo" in answer, answer
    assert "4455" not in answer, "the read names the group, never its address"
