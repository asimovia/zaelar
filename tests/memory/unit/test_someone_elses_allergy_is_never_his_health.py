"""His always-shown health line holds HIS facts only (INI-084 T1).

The class: whose a fact is. The writer's health guard read any text, so a contact's note «alérgica al marisco» was
pinned and stamped `critical='health'` like his own, and the health line read the stamp with no lane: someone else's
allergy would have entered the one line of his prompt that is never cut. Now the guard never stamps a piece's record
entry, the line reads only his own lane (no message he received, no dialogue row, no record entry), and the engine's
start clears the stamp from entries written before.

Varied: ES and EN; a contact's note, a message he received, and his own sentence; a base that already holds a stamped
entry. Disarm: the line without its lane condition, and «a stamped entry from before» goes red.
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
           "msg": "[telegram] Ana Duarte: soy alérgica a los frutos secos"},
    "en": {"his": "I am allergic to penicillin.", "hers": "allergic to shellfish",
           "msg": "[telegram] Ana Duarte: I am allergic to peanuts"},
}


def _line() -> str:
    return " | ".join(memory.critical_facts(limit=8))


@pytest.mark.parametrize("lang", sorted(CASES))
def test_his_allergy_is_in_his_line_and_hers_never(book, lang):
    c = CASES[lang]
    writer.insert_memory(c["his"], kind="fact", level="long", meta={"source": "voice"})
    vega = add(book, name="Nora Vega", notes=c["hers"])
    writer.insert_memory(c["msg"], kind="msg", level="long", meta={"source": "telegram"})
    entry = {p["slot"]: p for p in contact_pills()}[f"contact:{vega}"]
    assert c["hers"] in entry["text"], "the note is in her line, where it belongs"
    row = memdb.get_db().query("SELECT pinned, meta FROM memories WHERE id=?", (entry["id"],))[0]
    assert not row["pinned"] and "critical" not in json.loads(row["meta"] or "{}"), "an entry is never stamped"
    line = _line()
    assert c["his"].rstrip(".") in line, line
    assert c["hers"] not in line and "Ana Duarte" not in line, line


def test_a_stamped_entry_from_before_is_never_in_his_line_and_the_start_clears_it(book):
    lucia = add(book, name="Lucía Ferrer", notes="alérgica al marisco")
    entry = {p["slot"]: p for p in contact_pills()}[f"contact:{lucia}"]
    db = memdb.get_db()
    db.execute("UPDATE memories SET pinned=1, meta=json_set(meta,'$.critical','health') WHERE id=?", (entry["id"],))
    assert "marisco" not in _line(), "the line reads his lane only, stamp or no stamp"
    assert records.drain()["unstamped"] == 1
    row = db.query("SELECT pinned, meta FROM memories WHERE id=?", (entry["id"],))[0]
    assert not row["pinned"] and "critical" not in json.loads(row["meta"])
    assert records.drain()["unstamped"] == 0
