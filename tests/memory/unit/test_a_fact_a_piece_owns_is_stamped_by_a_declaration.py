"""The owner of a fact is a DECLARATION, never a word (V2-967-T5).

Origin first: a task pill takes the owner of the collection its declared end state names, when that collection is a
registered record. Else the distiller's verdict `about: <kind>`, offered the registered kinds in its prompt's tail (a
new kind appears there without code); a kind that is not registered stamps nothing. Two owners and a kind nobody
registered, in two languages of the pill.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from memory import api as memapi
from memory import db as memdb
from memory import embeddings as mememb
from memory import record_kinds
from nucleo.memory_agent import ingest, owner
from nucleo.memory_agent.processor import distill, distill_prompt


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    monkeypatch.setattr(mememb, "_mem_cfg", lambda: {"embed_provider": "hash", "embed_model": ""})
    mememb.reset()
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    record_kinds.forget()
    assert memapi.register_record_kind("wappointment", "wagenda.meetings") == ""
    assert memapi.register_record_kind("wcontact", "wbook.contacts") == ""
    yield
    record_kinds.forget()
    memdb.reset_db()
    mememb.reset()


def _meta(text: str, about) -> dict:
    atom = distill._pill({"text": text, "dest": "long", "kind": "fact", "about": about})
    asyncio.run(ingest._write_atom(atom, raw=text))
    return json.loads(memdb.get_db().query_one("SELECT meta FROM memories WHERE text=?", (text,))["meta"])


@pytest.mark.parametrize("text, about, owned", [
    ("Su dentista es el martes 5 a las 17:00.", "wappointment", "wagenda.meetings"),
    ("Oscar's number is new.", "WContact", "wbook.contacts"),
    ("Le gusta el pádel.", "wsport", None),            # a kind nobody registered owns nothing
    ("He lives in Leeds.", None, None),
])
def test_the_distillers_verdict_stamps_only_a_registered_kind(text, about, owned):
    assert _meta(text, about).get("owner") == owned


def test_the_distiller_is_offered_the_registered_kinds_in_its_tail_only():
    tail = distill_prompt.render("hola", {})
    assert "wappointment (wagenda.meetings)" in tail and "wcontact (wbook.contacts)" in tail
    assert "wappointment" not in distill_prompt._SYSTEM                 # the cached prefix is unchanged


@pytest.mark.parametrize("done_when, owned", [
    ({"widget": "wagenda", "collection": "meetings", "expect": "present"}, "wagenda.meetings"),
    ({"all": [{"widget": "wbook::c1", "collection": "contacts"}, {"widget": "results", "field": "view"}]},
     "wbook.contacts"),
    ({"widget": "wagenda", "collection": "projects"}, ""),           # a collection with no record owns nothing
    ({"all": [{"widget": "wagenda", "collection": "meetings"}, {"widget": "wbook", "collection": "contacts"}]}, ""),
])
def test_the_origin_is_the_record_the_declared_end_state_names(done_when, owned):
    assert owner.of_done_when(done_when) == owned


def test_a_task_pill_carries_the_owner_of_what_the_task_acted_on(monkeypatch):
    from nucleo.circuit import ledger, spec
    from types import SimpleNamespace
    monkeypatch.setattr(spec, "of_task", lambda uid: {"done_when": {"widget": "wagenda", "collection": "meetings"}})
    ledger.remembered(SimpleNamespace(uid="t1", title="w_cita w_dentista", goal="", verdict="met", kind="book"))
    row = memdb.get_db().query_one("SELECT meta FROM memories WHERE text LIKE '[task:t1]%'")
    assert row and json.loads(row["meta"]).get("owner") == "wagenda.meetings"


def test_the_backfill_takes_the_origin_then_the_same_verdict_and_only_stamps_when_applied(monkeypatch):
    from nucleo.circuit import spec
    from nucleo.memory_agent import owner_backfill

    async def verdict(text, state=None):
        return [{"about": "wappointment"}] if "w_dentista" in text else [{"about": None}]
    monkeypatch.setattr(distill, "process", verdict)
    monkeypatch.setattr(spec, "of_task", lambda uid: {"done_when": {"widget": "wbook", "collection": "contacts"}}
                        if uid == "t9" else None)
    said = memapi.write_now("w_dentista el w_cinco", kind="fact", level="long")
    task = memapi.write_now("[task:t9] w_oscar w_guardado", kind="result", level="mid", meta={"task_id": "t9"})
    mine = memapi.write_now("w_tiene un w_perro", kind="fact", level="long")
    dry = asyncio.run(owner_backfill.run())
    assert dry["ids"] == sorted([said, task]) and dry["origin"] == 1 and dry["verdict"] == 1 and not dry["stamped"]
    assert len(memapi.ownerless()) == 3                                 # a dry run writes nothing
    done = asyncio.run(owner_backfill.run(apply=True))
    assert done["stamped"] == 2 and [r["id"] for r in memapi.ownerless()] == [mine]
    assert memapi.unstamp_owners(done["ids"]) == 2 and len(memapi.ownerless()) == 3
