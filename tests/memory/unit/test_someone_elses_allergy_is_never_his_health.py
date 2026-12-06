"""His always-shown health line holds HIS word only (INI-084 T1, P1, T2, U1).

The class: whose a fact is. The writer's health guard read any text, so a contact's note «alérgica al marisco», a
message he received or a fact a worker wrote was pinned and stamped `critical='health'` like his own, and the health
line read the stamp: someone else's allergy would have entered the one line of his prompt that is never cut. Now one
rule says what is his word (`his_word_sql`: his own lane, not written by a worker); the writer asks it before stamping,
the line reads with it, and the engine's start clears the stamp, the pin and the raised importance from every row
outside it.

Varied: ES and EN; a contact's note, a message he received, a dialogue row, a worker's fact, and his own sentence; a
base that already holds stamped rows of each foreign kind. Disarms: the guard without the rule → the message, the row
and the worker's fact are stamped; the line without it → «stamped rows from before» goes red.
"""
from __future__ import annotations

import json

import pytest

from memory import api as memory
from memory import db as memdb
from memory import writer
from nucleo.memory_agent import records
from tests.memory.unit._address_book import add, book, contact_pills  # noqa: F401 — `book` is the fixture

CASES = {
    "es": {"his": "Soy alérgico a la penicilina.", "hers": "alérgica al marisco",
           "msg": "[telegram] Ana Duarte: soy alérgica a los frutos secos",
           "conv": "Ana: es que soy alérgica al kiwi", "worker": "El cliente es alérgico al látex"},
    "en": {"his": "I am allergic to penicillin.", "hers": "allergic to shellfish",
           "msg": "[telegram] Ana Duarte: I am allergic to peanuts",
           "conv": "Ana: thing is, I'm allergic to kiwi", "worker": "The customer is allergic to latex"},
}


def _line() -> str:
    return " | ".join(memory.critical_facts(limit=8))


def _foreign(c: dict) -> dict[str, int]:
    """One row of each kind that is not his word, written through the writer's one door."""
    return {
        "msg": writer.insert_memory(c["msg"], kind="msg", level="long", meta={"source": "telegram"}),
        "conv": writer.insert_memory(c["conv"], kind="conv", level="long", meta={"source": "conv"}),
        "worker": writer.insert_memory(c["worker"], kind="fact", level="long", meta={"source": "worker:t-17"}),
    }


def test_a_worker_cannot_name_its_own_source(book):
    """The outside door ASSIGNS the source: a caller's `meta.source` never makes a worker's fact his word."""
    import asyncio
    from nucleo import memory_agent

    async def run():
        await memory.start()
        try:
            await memory_agent.remember_external({"text": "Soy alérgico al látex.", "meta": {"source": "voice"}},
                                                 source="worker:t-9")
            await asyncio.sleep(0.3)
        finally:
            await memory.stop()
    asyncio.run(run())
    row = memdb.get_db().query_one("SELECT pinned, meta FROM memories WHERE text LIKE '%látex%'")
    assert json.loads(row["meta"])["source"] == "worker:t-9" and not row["pinned"], row
    assert "látex" not in _line()


def _row(mid: int):
    r = memdb.get_db().query("SELECT pinned, importance, meta FROM memories WHERE id=?", (mid,))[0]
    return bool(r["pinned"]), r["importance"], "critical" in json.loads(r["meta"] or "{}")


@pytest.mark.parametrize("lang", sorted(CASES))
def test_his_allergy_is_in_his_line_and_hers_never(book, lang):
    c = CASES[lang]
    writer.insert_memory(c["his"], kind="fact", level="long", by="said", meta={"source": "voice", "raw": c["his"]})
    vega = add(book, name="Nora Vega", notes=c["hers"])
    foreign = _foreign(c)
    for what, mid in foreign.items():
        assert _row(mid)[0::2] == (False, False), f"a {what} is never pinned nor stamped as his health"
    entry = {p["slot"]: p for p in contact_pills()}[f"contact:{vega}"]
    assert c["hers"] in entry["text"], "the note is in her line, where it belongs"
    row = memdb.get_db().query("SELECT pinned, meta FROM memories WHERE id=?", (entry["id"],))[0]
    assert not row["pinned"] and "critical" not in json.loads(row["meta"] or "{}"), "an entry is never stamped"
    line = _line()
    assert c["his"].rstrip(".") in line, line
    assert c["hers"] not in line and "Ana" not in line and c["worker"] not in line, line


def test_stamped_rows_from_before_are_never_in_his_line_and_the_start_restores_them(book):
    c = CASES["es"]
    his = writer.insert_memory(c["his"], kind="fact", level="long", by="said", meta={"source": "voice", "raw": c["his"]})
    lucia = add(book, name="Lucía Ferrer", notes="alérgica al marisco")
    entry = {p["slot"]: p for p in contact_pills()}[f"contact:{lucia}"]
    before = {"entry": entry["id"], **_foreign(c)}
    want = {mid: _row(mid)[1] for mid in before.values()}
    db = memdb.get_db()
    for mid in before.values():   # what the guard did to them before it asked whose word they were
        db.execute("UPDATE memories SET pinned=1, importance=0.95, meta=json_set(meta,'$.critical','health') "
                   "WHERE id=?", (mid,))
    line = _line()
    assert "marisco" not in line and "kiwi" not in line and c["worker"] not in line, line
    assert records.drain()["unstamped"] == len(before)
    for what, mid in before.items():
        assert _row(mid) == (False, want[mid], False), f"the {what} is back as its writer wrote it"
    assert _row(his)[0::2] == (True, True), "his own stays his health"
    assert records.drain()["unstamped"] == 0
