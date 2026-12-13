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
    assert got["lines"][0]["relevance"] == .5                       # one of its two terms: never recency nor weight
    narrow = memapi.recall("w_telefono w_luis", where="conversation", since_ms=(now - 6 * DAY) * 1000,
                           until_ms=(now - 4 * DAY) * 1000, score_with="w_luis")
    assert narrow["lines"][0]["relevance"] == 1.0                    # a wide query finds, a narrow text scores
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
    monkeypatch.setattr(record, "_presented", lambda ref, answered: None)
    said = "w_" + "pegado " * 200
    record.MemoryRecord().pair("a", said, "w_vale", ref="run_7", channel="typed")
    text, k = wrote[0]
    assert text == f"{said}\nw_vale" and k["meta"]["u"] == said and k["ttl_days"] == 90.0 and k["kind"] == "conv"
    assert filed == ["run_7"]


def test_a_past_window_is_read_inside_itself_whatever_was_said_after_it():
    now = memclock.now()
    for n in range(3):
        with memclock.travel(now - 30 * 3600 + n * 60):
            _turn(f"w_old{n}", f"w_oldans{n}", f"o{n}")
    for n in range(20):
        with memclock.travel(now - 2 * 3600 + n * 60):
            _turn(f"w_new{n}", f"w_newans{n}", f"n{n}")
    got = memapi.recall("", k=2, where="conversation", since_ms=(now - 31 * 3600) * 1000,
                        until_ms=(now - 29 * 3600) * 1000)
    assert [x["text"] for x in got["lines"] if x["who"] == "operator"] == ["w_old0", "w_old1", "w_old2"]


def test_what_others_wrote_comes_only_when_asked_and_a_task_is_found_past_his_facts():
    memapi.ingest_message("whatsapp", "w_marta", "w_regalo para el cumple de w_ana", durable=True)
    for n in range(10):
        memapi.write_now(f"w_regalo w_ana dato {n}", kind="fact", level="long")
    memapi.write_now("w_regalo para w_ana: buscar un libro", kind="request", level="long")
    own = memapi.recall("w_regalo w_ana", where="own")
    assert not [x for x in own["lines"] if x["lane"] == "message"]
    asked = memapi.recall("w_regalo w_ana", where="messages")
    assert asked["lines"] and "from w_marta" in asked["text"]
    tasks = memapi.recall("w_regalo w_ana", where="tasks")
    assert [x["kind"] for x in tasks["lines"]] == ["request"]          # filtered before the cut, never after it
    now = memclock.now()
    by_window = memapi.recall("", where="tasks", since_ms=(now - 3600) * 1000)
    assert [x["text"] for x in by_window["lines"]] == ["w_regalo para w_ana: buscar un libro"]


def test_the_managers_recall_reads_his_own_by_default_in_his_zone(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from nucleo.conversation_host import clock, tools_read
    monkeypatch.setattr(clock.SystemClock, "zone", lambda self, ms: (600, "W_TEN"))   # not the process's zone
    start, end = tools_read._ms("2026-11-24"), tools_read._ms("2026-11-24", end=True)
    ten = timezone(timedelta(hours=10))
    assert start == int(datetime(2026, 11, 24, tzinfo=ten).timestamp() * 1000) and end == start + 86_400_000 - 1
    seen = {}
    monkeypatch.setattr(memapi, "recall", lambda q, **kw: seen.update(kw) or {"lines": [
        {"id": 1, "created": "w", "lane": "conversation", "who": "assistant", "text": "w_ours 7"}], "his": "", "ours": ""})
    got = tools_read._recall({"query": "w_q"})
    assert seen["where"] == "own" and "ours" not in got.data                  # what others wrote: only when asked


def test_a_window_with_more_turns_than_fit_comes_back_as_its_episodes_in_order_never_empty():
    now = memclock.now()
    for e, base in enumerate((30, 26, 22)):                     # three sittings, hours apart, of four turns each
        for n in range(4):
            with memclock.travel(now - base * 3600 + n * 60):
                _turn(f"w_topic{e} turn{n}", f"w_reply{e} {n}", f"e{e}n{n}")
    got = memapi.recall("", k=2, where="conversation", since_ms=(now - 31 * 3600) * 1000,
                        until_ms=(now - 20 * 3600) * 1000)
    assert [x["who"] for x in got["lines"]] == ["episode"] * 3
    assert [x["his"] for x in got["lines"]] == ["w_topic0 turn0", "w_topic1 turn0", "w_topic2 turn0"]
    assert "w_reply0" not in got["his"] and "w_reply0 0" in got["ours"]   # of an episode, only his words are evidence


def test_a_query_that_matches_nothing_in_its_window_returns_the_window():
    now = memclock.now()
    with memclock.travel(now - 26 * 3600):
        _turn("w_pon las canciones de w_indi", "w_hecho, tu lista de w_indi", "songs")
    for n in range(6):                                          # what the query does match lies outside the window
        _turn(f"w_que w_hablamos {n}", f"w_esto {n}", f"today{n}")
    got = memapi.recall("w_que w_hablamos", k=2, where="conversation", since_ms=(now - 30 * 3600) * 1000,
                        until_ms=(now - 20 * 3600) * 1000)
    assert [x["text"] for x in got["lines"]] == ["w_pon las canciones de w_indi", "w_hecho, tu lista de w_indi"]


def test_the_catalogue_names_the_default_the_tool_sends(monkeypatch):
    """V2-950 B6: the manager's `recall` leaves `where` out and the tool sends `own` (his facts, tasks and what was
    said — never what others wrote to him); its catalogue text names that default, so the model never reads «all»."""
    from nucleo.conversation_host import tools_read
    from nucleo.conversation_host.declared import declared
    sent = {}
    monkeypatch.setattr(memapi, "recall", lambda q, **kw: sent.update(kw) or {"lines": [], "his": ""})
    tools_read._recall({"query": "w_x"})
    said = declared()["reads"]["recall"]["optional"]["where"]
    assert sent["where"] == "own" and f"(`{sent['where']}`)" in said, said[:80]
