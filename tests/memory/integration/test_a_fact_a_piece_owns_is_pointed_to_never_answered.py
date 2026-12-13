"""A fact a piece owns is answered only from that piece's read; memory points to it (V2-967-T5).

A pill whose `meta.owner` names a `<widget>.<collection>` — stamped from the act it came from, or from the distiller's
verdict over the registered record kinds — comes back from recall as ONE pointer per owner, never its value: a stale
«dentist on the 5th» never answers a question the agenda owns. Every result names, in one line, the kinds memory does
not answer, so an empty recall is never «none» about them. Variant: two owners (the agenda, the address book) and a
connector-fed one (the sends), plus a pill with no owner that still answers. HIM never carries an owned fact either,
and the backfill stamps the owner only and is undone by the ids it printed.
"""
from __future__ import annotations

import pytest

from memory import api as memapi
from memory import db as memdb
from memory import embeddings as mememb
from memory import record_kinds


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    monkeypatch.setattr(mememb, "_mem_cfg", lambda: {"embed_provider": "hash", "embed_model": ""})
    mememb.reset()
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    record_kinds.forget()
    for kind, owner in (("wappointment", "wagenda.meetings"), ("wcontact", "wbook.contacts"),
                        ("wsend", "wmessages.sends")):
        assert memapi.register_record_kind(kind, owner) == ""
    yield
    record_kinds.forget()
    memdb.reset_db()
    mememb.reset()


def test_an_owned_fact_comes_back_as_its_owner_never_its_value():
    memapi.write_now("w_dentista el w_cinco de w_marzo", kind="fact", level="long", meta={"owner": "wagenda.meetings"})
    memapi.write_now("w_dentista w_cambiado al w_nueve", kind="event", level="long", meta={"owner": "wagenda.meetings"})
    memapi.write_now("w_dentista w_favorito es w_ruiz", kind="pref", level="long")
    got = memapi.recall("w_dentista", where="own")
    owned = [x for x in got["lines"] if x["lane"] == "owner"]
    assert [x["owner"] for x in owned] == ["wagenda.meetings"]               # one pointer for the two rows
    assert "w_cinco" not in got["text"] and "w_nueve" not in got["text"]     # never the value, not even as a hint
    assert "w_cinco" not in got["his"] and "wagenda.meetings" not in got["his"]   # a pointer is no evidence
    assert "w_ruiz" in got["text"]                                           # what no piece owns still answers


def test_every_owner_points_to_itself_and_the_result_names_what_memory_does_not_answer():
    memapi.write_now("w_telefono de w_oscar w_600", kind="fact", level="long", meta={"owner": "wbook.contacts"})
    memapi.write_now("w_telefono w_enviado a w_oscar", kind="result", level="mid", meta={"owner": "wmessages.sends"})
    got = memapi.recall("w_telefono w_oscar", where="own")
    assert sorted(x["owner"] for x in got["lines"] if x["lane"] == "owner") == ["wbook.contacts", "wmessages.sends"]
    assert "w_600" not in got["text"]
    for kind, owner in record_kinds.owners().items():
        assert f"{kind} → {owner}" in got["owned"] and got["owned"] in got["text"]


def test_an_empty_recall_still_names_the_kinds_it_does_not_answer():
    empty = memapi.recall("w_dentista", where="own")
    assert not empty["lines"] and "wappointment → wagenda.meetings" in empty["owned"]


def test_him_never_carries_an_owned_fact():
    from memory._prompt.reads import salient_long
    memapi.write_now("w_dentista el w_cinco", kind="fact", level="long", importance=0.9, meta={"owner": "wagenda.meetings"})
    memapi.write_now("w_tiene un w_perro", kind="fact", level="long", importance=0.9)
    texts = [m["text"] for m in salient_long(limit=8)]
    assert any("w_perro" in t for t in texts) and not any("w_cinco" in t for t in texts)


def test_the_backfill_stamps_the_owner_only_and_is_undone_by_its_ids():
    mid = memapi.write_now("w_dentista el w_cinco", kind="fact", level="long")
    other = memapi.write_now("w_tiene un w_perro", kind="fact", level="long")
    assert {r["id"] for r in memapi.ownerless()} >= {mid, other}
    assert memapi.stamp_owners({mid: "wagenda.meetings", other: "w_not.registered"}) == 1
    assert mid not in {r["id"] for r in memapi.ownerless()}
    assert memapi.recall("w_dentista", where="own")["lines"][0]["lane"] == "owner"
    assert memapi.unstamp_owners([mid]) == 1
    assert "w_cinco" in memapi.recall("w_dentista", where="own")["text"]
