"""A recall reads through ONE door, by where and when (prompt composer F4, node 13.191).

`memory.api.recall` is the door the manager's `recall`, the workers' route and FOCUS read through: his memory, his
tasks, the literal dialogue and his messages, lanes never fused. The dialogue lives whole and long (`dialogue_days`),
one row per turn, found by meaning in a lane of its own — never competing with his facts — and each of its lines
says who said it: only HIS words are evidence for a figure, ours are read and kept apart. A window filters for real,
but a fact with a slot is read as it was then (`as_of`), never dropped for being written later; with no window only
today's value comes back. A pill keeps the turn it came from, and that turn is not shown twice.
"""
from __future__ import annotations

import pytest

from memory import api as memapi
from memory import clock as memclock
from memory import db as memdb
from memory import embeddings as mememb

DAY = 86_400


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    monkeypatch.setattr(mememb, "_mem_cfg", lambda: {"embed_provider": "hash", "embed_model": ""})
    mememb.reset()
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    yield
    memdb.reset_db()
    mememb.reset()


def _turn(said: str, answered: str, ref: str) -> int:
    return memapi.write_now(f"{said}\n{answered}", kind="conv", level="short", importance=0.2, ttl_days=90.0,
                            meta={"source": "conv", "u": said, "a": answered, "conv": ref})


def test_the_dialogue_is_its_own_lane_said_by_who_and_only_his_words_are_evidence():
    now = memclock.now()
    with memclock.travel(now - 5 * DAY):
        _turn("w_apunta el telefono de w_luis 600123456", "w_anotado, el 600123456; otro 699000111", "run_old")
    got = memapi.recall("w_telefono w_luis", where="conversation", since_ms=(now - 6 * DAY) * 1000,
                        until_ms=(now - 4 * DAY) * 1000)
    assert [x["who"] for x in got["lines"]] == ["operator", "assistant"]
    assert "600123456" in got["his"] and "699000111" not in got["his"] and "699000111" in got["ours"]
    assert not memapi.recall("w_telefono w_luis", where="conversation", since_ms=(now - DAY) * 1000)["lines"]
    assert not [x for x in memapi.recall("w_telefono w_luis", where="memory")["lines"] if x["lane"] == "conversation"]


def test_a_fact_that_changed_is_read_as_it_was_then_and_today_only_as_it_is():
    now = memclock.now()
    with memclock.travel(now - 400 * DAY):
        memapi.write_now("w_vive en w_soria", kind="fact", level="long", slot="operator.location")
    memapi.write_now("w_vive en w_madrid", kind="fact", level="long", slot="operator.location")
    then = memapi.recall("w_vive", where="memory", until_ms=(now - 300 * DAY) * 1000)
    assert [x["text"] for x in then["lines"]] == ["w_vive en w_soria"]          # by its slot, never by when it was written
    today = memapi.recall("w_vive", where="memory")
    assert [x["text"] for x in today["lines"]] == ["w_vive en w_madrid"]       # a superseded value never comes back


def test_a_pill_names_its_turn_and_that_turn_is_not_shown_twice():
    _turn("w_mi perro se llama w_rufo", "w_que buen nombre", "run_dog")
    memapi.write_now("w_su perro se llama w_rufo", kind="fact", level="long", meta={"turn": "run_dog"})
    got = memapi.recall("w_perro w_rufo")
    assert [x["lane"] for x in got["lines"]] == ["memory"] and got["lines"][0]["turn"] == "run_dog"


def test_with_no_query_the_conversation_is_read_by_its_window_in_order():
    now = memclock.now()
    for n, ref in ((3, "r3"), (2, "r2")):
        with memclock.travel(now - n * 3600):
            _turn(f"w_said{n}", f"w_answered{n}", ref)
    got = memapi.recall("", where="conversation", since_ms=(now - 4 * 3600) * 1000)
    assert [x["text"] for x in got["lines"]] == ["w_said3", "w_answered3", "w_said2", "w_answered2"]


def test_the_host_records_the_turn_whole_for_its_days_and_hands_its_ref_to_what_is_distilled(monkeypatch):
    from nucleo.conversation_host import record
    wrote, filed = [], []
    monkeypatch.setattr(memapi, "write", lambda text, **k: wrote.append((text, k)))
    monkeypatch.setattr(record, "_ingest", lambda said, channel, ref="": filed.append(ref))
    monkeypatch.setattr(record, "_presented", lambda answered: None)
    said = "w_" + "pegado " * 200
    record.MemoryRecord().pair("a", said, "w_vale", ref="run_7", channel="typed")
    text, k = wrote[0]
    assert text == f"{said}\nw_vale" and k["meta"]["u"] == said and k["ttl_days"] == 90.0 and k["kind"] == "conv"
    assert filed == ["run_7"]
