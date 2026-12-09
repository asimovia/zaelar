"""A refusal at a model's door names what the act takes, so the next call is right (INI-090 S4, V2-964 need 8).

Measured on a ride by voice with the hosted agent: «did anything recent arrive?» ended in «couldn't». The messaging
`search_archive` and `readchat`, and YouTube's `play_result`, were refused `field_unknown` at the model's door
(`contract.would_refuse`, which `server_api.brain_action` asks first) — and that refusal came back WITHOUT the act's
declared shape: `action_shape.on_refusal`, which hands it back, ran only on the funnel's result, never on the dry
door's. The same day a value the act reads from a set came back from the owner naming the field and not its set.

Class: a refusal that names no values. Now every refusal at the brain's door, whichever door refused, crosses the one
reader (`action_shape.on_refusal`): the declared payload, and the declared value set of the field it names. A widget's
own refusal that names nothing it can choose from names its rows (`peek` with no chat named and none open).

Varied: three widgets (messaging, YouTube, cycling), an undeclared key on a read and on a write, a field with a value
set named by the owner; peek ES/EN irrelevant (no words are read).
"""
from __future__ import annotations

import asyncio
import time

import pytest

from widgets import contract, server_api, store as wstore

CALLS = {
    "messaging_search": ("mensajeria", "search_archive", {"query": "w_dentist"}, "query"),
    "messaging_readchat": ("mensajeria", "readchat", {"chat": "w_Trip"}, "chat"),
    "youtube_play": ("youtube", "play_result", {"n": 2}, "n"),
}


@pytest.fixture
def ran(monkeypatch):
    got = []

    async def dispatch(wid, action, payload):
        got.append((wid, action, dict(payload)))
        return {"ok": True}
    monkeypatch.setattr(server_api, "_dispatch", dispatch)
    return got


def _declared(wid, act):
    from widgets import runtime
    return set(((runtime.get(wid) or {}).get("actions") or {}).get(act, {}).get("payload") or {})


@pytest.mark.parametrize("name", list(CALLS))
def test_an_undeclared_key_is_refused_with_the_acts_declared_keys(name, ran):
    wid, act, payload, key = CALLS[name]
    got = asyncio.run(server_api.brain_action(wid, act, payload))
    assert got.get("error") == contract.FIELD_UNKNOWN and got.get("field") == key, got
    assert set(got.get("payload") or {}) == _declared(wid, act) != set(), "the refusal hands back what the act takes"
    assert ran == [], "refused before the act runs"


def test_a_field_the_owner_names_carries_its_declared_value_set(monkeypatch):
    async def dispatch(wid, action, payload):
        return {"ok": False, "error": "no such period", "field": "part"}
    monkeypatch.setattr(server_api, "_dispatch", dispatch)
    got = asyncio.run(server_api.brain_action("cycling", "show", {"view": "stats", "part": "year"}))
    from widgets import field_types
    assert got.get("values") == list(field_types.declared("cycling", "show")["part"]), got


def test_a_refusal_that_names_its_values_keeps_them(monkeypatch):
    async def dispatch(wid, action, payload):
        return {"ok": False, "error": "x", "field": "part", "values": ["week"]}
    monkeypatch.setattr(server_api, "_dispatch", dispatch)
    got = asyncio.run(server_api.brain_action("cycling", "show", {"view": "stats", "part": "year"}))
    assert got.get("values") == ["week"], "the owner's own list wins"


@pytest.fixture
def inbox(tmp_path, monkeypatch):
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    from widgets.mensajeria import data
    now = time.time()
    db = data.load_db()
    db["threads"] = {"whatsapp|999": {"name": "w_Trip group", "isGroup": True, "touched": now,
                                       "msgs": [{"id": "m1", "dir": "in", "who": "w_Ana", "body": "x", "ts": now}]}}
    db["items"] = [{"platform": "whatsapp", "chatId": "999", "messageId": "m1", "from": "w_Trip group", "body": "x",
                    "ts": now, "urgencia": "media", "dirigido_a_mi": True}]
    wstore.save("mensajeria", db)
    return data


def test_peek_with_no_chat_named_and_none_open_names_the_chats_it_can_read(inbox):
    r = inbox.answer_action("peek", {})
    assert r["ok"] is False and r.get("field") == "name", r
    assert "w_Trip group" in (r.get("options") or []), r
