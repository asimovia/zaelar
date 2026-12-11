"""V2-965 P2 — every row act of the contacts card names its contact by `contactId`, the collection's stable id (CRIT-K74).

Class: a row act a worker could not reach or that named its row by something other than its id. An alias, a merge and a
split were `worker: false` though they name the person by her id; the card's buttons sent `contactId` to an act that
declares `contactIds`, and `remove`/`clear` keys no act declared; the A2A share named what it shares `item`, the word
for a place. Now each act declares `contactId` (or the list) as its `ref`, and a name he says is resolved to the id by
the card's `ref_index` before the act.

Varied: two people with one first name; an id that names nobody; a worker's alias by id; a group by the list key.
Invented people only.

Disarm: give `set_alias` back `"worker": false` → `test_a_worker_writes_an_alias_by_her_id` goes red.
"""
from __future__ import annotations

import pytest


@pytest.fixture
def ct(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    from widgets.contactos import data
    db = data.load_db()
    db["contacts"] += [{"id": f"c{i}", "kind": "person", "name": n, "aliases": [], "relation": ""}
                       for i, n in enumerate(("Lucía Prado", "Lucía Ferrer", "Tomás Vidal"))]
    data.store.save(data.WIDGET_ID, db)
    return data


def _row(ct, cid):
    return next(c for c in ct.load_db()["contacts"] if c["id"] == cid)


def test_a_worker_writes_an_alias_by_her_id(ct):
    from nucleo.cli import worker_policy as wp
    assert wp.classify_act("widget_data", {"widget_id": "contactos", "action": "set_alias"}) != wp.DENY
    assert ct.apply_action("set_alias", {"contactId": "c1", "alias": "Lu"}).get("ok") is not False
    assert "Lu" in _row(ct, "c1")["aliases"] and _row(ct, "c0")["aliases"] == []


def test_an_id_that_names_nobody_is_refused_and_nothing_is_written(ct):
    for act, extra in (("set_alias", {"alias": "Lu"}), ("set_channel", {"platform": "telegram", "remove": True}),
                       ("set_agent", {"agent_id": "ag1", "remove": True})):
        out = ct.apply_action(act, {"contactId": "c99", **extra})
        assert out.get("ok") is False, (act, out)
    assert all(c.get("aliases") == [] for c in ct.load_db()["contacts"] if c["id"].startswith("c"))


def test_a_name_he_says_is_her_id_and_two_of_one_name_are_asked(ct):
    from widgets import refs
    got = refs.resolve("contactos", "set_alias", "Tomás Vidal", {"alias": "Tom"})
    assert got.ok and got.payload["contactId"] == "c2", got
    assert refs.resolve("contactos", "set_alias", "Lucía", {"alias": "Lu"}).ok is False, "two Lucías: asked, never guessed"


def test_a_group_takes_its_people_by_the_list_key(ct):
    gid = ct.apply_action("create_group", {"name": "Escalada"})["result"]["group"]["groupId"]
    assert ct.apply_action("add_to_group", {"groupId": gid, "contactIds": ["c2"]}).get("ok") is not False
    assert "Escalada" in (_row(ct, "c2").get("groups") or []), _row(ct, "c2")
    assert ct.apply_action("add_to_group", {"groupId": gid, "contactIds": ["c2"], "remove": True}).get("ok") is not False
    assert "Escalada" not in (_row(ct, "c2").get("groups") or [])
