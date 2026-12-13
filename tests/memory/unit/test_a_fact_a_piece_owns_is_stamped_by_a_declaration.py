"""The owner of a fact is a DECLARATION, never a word (V2-967-T5).

Origin first: a task pill takes the owner of the collection its declared end state names, when that collection is a
registered record. Else ONE small verdict over the WRITTEN pill, after its write and outside the distiller's turn (its
prompt is unchanged, and the next turn sees the pill as before): it picks `<kind>.<field>` among the fields each registered record declares, and the stamp is kept only
when that field is declared. The field that names an entry (its `label`) is never offered, so a pill that only
mentions a person owns nothing. Variant: the agenda and the address book, a field nobody declared, a label, his own
kinds (never asked), and the backfill through the same verdict.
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
    assert memapi.register_record_kind("appointment", "agenda.meetings") == ""
    assert memapi.register_record_kind("contact", "contactos.contacts") == ""
    yield
    record_kinds.forget()
    memdb.reset_db()
    mememb.reset()


def _answers(monkeypatch, answer):
    """The verdict's model answers `answer` and counts its calls."""
    calls = []

    async def post(url, payload, timeout_s):
        calls.append(payload["messages"][-1]["content"])
        return {"choices": [{"message": {"content": json.dumps({"owner": answer})}}]}
    monkeypatch.setattr(distill, "_post", post)
    return calls


def _meta(text: str, kind: str = "fact", dest: str = "long") -> dict:
    async def write():
        await ingest._write_atom({"text": text, "dest": dest, "kind": kind}, raw=text)
        await asyncio.gather(*owner.PENDING)
    asyncio.run(write())
    return json.loads(memdb.get_db().query_one("SELECT meta FROM memories WHERE text=?", (text,))["meta"])


def test_the_offer_is_each_records_declared_fields_never_the_one_that_names_it():
    assert {"date", "startTime", "location"} <= set(owner.fields("agenda.meetings"))
    assert {"phone", "email", "address"} <= set(owner.fields("contactos.contacts"))
    assert "title" not in owner.fields("agenda.meetings") and "name" not in owner.fields("contactos.contacts")


@pytest.mark.parametrize("text, answer, owned", [
    ("Su dentista es el martes 5 a las 17:00.", "appointment.startTime", "agenda.meetings"),
    ("Oscar's number is 600 111 222.", "contact.phone", "contactos.contacts"),
    ("Nora Vega le prestó una grapadora.", "contact.name", None),        # the label names her: no value of hers
    ("Le gusta el pádel.", "appointment.colour", None),                  # a field nobody declared
    ("He lives in Leeds.", None, None),
])
def test_the_verdict_stamps_only_a_declared_field(monkeypatch, text, answer, owned):
    _answers(monkeypatch, answer)
    assert _meta(text).get("owner") == owned


def test_his_own_kinds_are_never_asked_and_the_distiller_is_not_told(monkeypatch):
    calls = _answers(monkeypatch, "appointment.date")
    assert _meta("Prefiere trato directo.", kind="pref").get("owner") is None
    assert _meta("Se llama Marta.", kind="profile", dest="state").get("owner") is None
    assert not calls
    assert "appointment" not in distill_prompt.render("hola", {})       # the distiller's prompt is unchanged


@pytest.mark.parametrize("done_when, owned", [
    ({"widget": "agenda", "collection": "meetings", "expect": "present"}, "agenda.meetings"),
    ({"all": [{"widget": "contactos::c1", "collection": "contacts"}, {"widget": "results", "field": "view"}]},
     "contactos.contacts"),
    ({"widget": "agenda", "collection": "projects"}, ""),           # a collection with no record owns nothing
    ({"all": [{"widget": "agenda", "collection": "meetings"}, {"widget": "contactos", "collection": "contacts"}]}, ""),
])
def test_the_origin_is_the_record_the_declared_end_state_names(done_when, owned):
    assert owner.of_done_when(done_when) == owned


def test_a_task_pill_carries_the_owner_of_what_the_task_acted_on(monkeypatch):
    from nucleo.circuit import ledger, spec
    from types import SimpleNamespace
    monkeypatch.setattr(spec, "of_task", lambda uid: {"done_when": {"widget": "agenda", "collection": "meetings"}})
    ledger.remembered(SimpleNamespace(uid="t1", title="w_cita w_dentista", goal="", verdict="met", kind="book"))
    row = memdb.get_db().query_one("SELECT meta FROM memories WHERE text LIKE '[task:t1]%'")
    assert row and json.loads(row["meta"]).get("owner") == "agenda.meetings"


def test_the_backfill_takes_the_origin_then_the_same_verdict_and_only_stamps_when_applied(monkeypatch):
    from nucleo.circuit import spec
    from nucleo.memory_agent import owner_backfill

    async def verdict(text):
        return "agenda.meetings" if "w_dentista" in text else ""
    monkeypatch.setattr(owner, "verdict", verdict)
    monkeypatch.setattr(spec, "of_task", lambda uid: {"done_when": {"widget": "contactos", "collection": "contacts"}}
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


def test_the_pill_is_written_before_its_verdict_and_stamped_after(monkeypatch):
    """The next turn's distiller is offered what was just written (`correction_targets`): the verdict never holds the
    write back. A row written while its verdict is still running carries no owner yet, and gets it when it ends."""
    gate = asyncio.Event()

    async def slow(text):
        await gate.wait()
        return "agenda.meetings"
    monkeypatch.setattr(owner, "verdict", slow)

    async def run():
        await ingest._write_atom({"text": "w_cita el w_martes", "dest": "long", "kind": "fact"}, raw="x")
        await memapi.drain(5.0)
        row = memdb.get_db().query_one("SELECT meta FROM memories WHERE text='w_cita el w_martes'")
        before = json.loads(row["meta"]).get("owner")
        gate.set()
        await asyncio.gather(*owner.PENDING)
        return before
    assert asyncio.run(run()) is None
    row = memdb.get_db().query_one("SELECT meta FROM memories WHERE text='w_cita el w_martes'")
    assert json.loads(row["meta"]).get("owner") == "agenda.meetings"
