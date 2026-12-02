"""An act's answer carries the revision it was built at, as a data read does (V2-955 M6).

A card that paints the answer of its own act and a host that paints what it reads are two painters of one view; the
revision is how either knows which of two views is the later one, so a view never goes backwards on screen. The read
was stamped already (V2-884); the answer was not. Pinned here: the answer of an act through the route has the same
stamp a read made right after it has, and a later change of the store is a higher one.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from widgets import server_api
from widgets import store as wstore
from widgets.mensajeria import data


@pytest.fixture
def card(tmp_path, monkeypatch):
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(wstore, "_last_hash", {})
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    db = data.load_db()
    db.setdefault("platforms", {})["telegram"] = {"status": "connected"}
    wstore.save("mensajeria", db)


def _body(resp):
    return json.loads(resp.body)


def test_the_answer_and_the_read_after_it_say_the_same_revision_and_a_later_change_a_higher_one(card):
    async def go():
        answer = _body(await server_api.widget_action("mensajeria", {"action": "show_view", "payload": {"platform": "all", "kind": "groups"}}))
        read = _body(await server_api.widget_data("mensajeria"))
        db = data.load_db()
        db.setdefault("platforms", {})["whatsapp"] = {"status": "connected"}
        wstore.save("mensajeria", db)
        return answer, read, _body(await server_api.widget_data("mensajeria"))
    answer, read, later = asyncio.run(go())
    assert "inbox" in answer and answer.get("_rev"), "the answer of an act is a view with its revision"
    assert answer["_rev"] == read["_rev"], (answer["_rev"], read["_rev"])
    assert later["_rev"]["epoch"] == answer["_rev"]["epoch"] and later["_rev"]["rev"] > answer["_rev"]["rev"]


def test_the_revision_is_on_the_screens_road_only_never_in_what_the_brain_reads(card):
    """The route is the screen's; the brain, a worker and a held act read the act's result from `_dispatch`."""
    async def go():
        return await server_api._dispatch("mensajeria", "show_view", {"platform": "all", "kind": "groups"})
    result = asyncio.run(go())
    assert isinstance(result, dict) and "inbox" in result and "_rev" not in result


@pytest.mark.parametrize("answer", [{"ok": True, "_rev": {"epoch": "its own", "rev": 7}}, ["a", "list"], "done", None],
                         ids=["already_stamped", "a_list", "a_string", "nothing"])
def test_an_answer_that_is_stamped_or_is_no_dict_is_left_as_it_is(card, monkeypatch, answer):
    async def _answers(wid, action, data):
        return answer
    monkeypatch.setattr(server_api, "_dispatch", _answers)
    out = _body(asyncio.run(server_api.widget_action("mensajeria", {"action": "show_view", "payload": {}})))
    assert out == answer
