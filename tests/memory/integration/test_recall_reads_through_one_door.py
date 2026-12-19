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


def test_stored_widget_values_keep_their_type_and_source(monkeypatch, tmp_path):
    import json
    from widgets import read, rows, store
    from nucleo.conversation_host import tools_read

    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(read, "resolve", lambda name: name)
    monkeypatch.setattr(rows, "declared", lambda wid: {"items": {"id": "key"}})
    records = [{"key": 801, "value": 1.234, "date": "2026-10-19", "version": "v4.5.6"},
               {"key": "002", "value": "9,50"}, {"key": "003", "value": "1.234"},
               {"key": "004", "value": "2.345", "source_locale": "es"},
               {"key": "005", "value": "-2,345", "source_locale": "en"},
               {"key": "006", "value": None}, {"key": "007", "value": False}]
    path = tmp_path / "sample" / "state.json"
    path.parent.mkdir()
    original = json.dumps({"items": records})
    path.write_text(original)
    result = tools_read._widget({"widget": "sample", "query": {"collection": "items"}})
    assert result.data["rows"] == records
    assert set(result.evidence[0].numbers) == {1.234, 9.5, 2345, -2345, 7, 0}
    assert rows.select("sample", "items", {"value<": 100}) == [records[i] for i in (0, 1, 4)]
    assert path.read_text() == original


def test_ordering_a_quantity_never_falls_back_to_lexical_order():
    from widgets.rows import matches

    assert matches({"x": "9,50"}, {"x<": 100})
    assert matches({"x": "12 345,6789"}, {"x>": "12345.6788"})
    assert matches({"x": 10**28 + 1}, {"x>": 10**28})
    assert matches({"x": "1.234", "source_locale": "en"}, {"x<": 2})
    assert matches({"x": "1.234", "source_locale": "es"}, {"x>": 100})
    for value in (None, False, "", "1.234", "1,234", "002", "v2.1", "2026-01-01"):
        assert not matches({"x": value}, {"x<": 100})
        assert not matches({"x": value}, {"x>=": 100})
    assert matches({"day": "2026-01-01"}, {"day<": "2026-12-01"})
    assert not matches({"id": "002"}, {"id": 2})


def test_memory_keeps_json_numbers_distinct_from_prose_and_our_words():
    from nucleo.conversation_host import tools_read

    raw = '{"tag":"w_measure","value":1.234,"other":"1.234","id":789}'
    memapi.write_now(raw, kind="fact", level="long")
    got = tools_read._recall({"query": "w_measure", "where": "memory"})
    assert got.evidence[0].numbers == (1.234,)
    assert memapi.recall("w_measure", where="memory")["his"] == raw


def test_mixed_recall_only_applies_a_declared_convention_to_its_own_text(monkeypatch):
    from nucleo.conversation_host import tools_read

    records = ['{"source_locale":"es","x":["1.234","-1,234 %",1.234]}',
               '{"source_locale":"xx","x":"2.345","y":9007199254740993}',
               'w_note 42']
    monkeypatch.setattr(memapi, "recall", lambda *a, **kw: {"lines": [], "his": "\n".join(records), "ours": "91"})
    evidence, = tools_read._recall({"query": "w_note"}).evidence
    assert set(evidence.numbers) == {1234, -1.234, 1.234, 9007199254740993, 42}
    assert evidence.percents == (-1.234,)
    assert type(evidence).from_json(evidence.to_json()).numbers == evidence.numbers


def test_canonical_values_are_exact_before_projection_and_never_grant_a_rounded_figure():
    from decimal import Decimal
    from nucleo.conversation_host import figures, tools_read

    records = [{"value": "1.234", "unit": "m"}, {"value": "12.50", "unit": "%"},
               {"value": "9.50", "unit": "EUR", "source_locale": "es"},
               {"value": "1.234567890123456789", "unit": "m"}, {"id": 789, "value": "2.345"}]
    exact = figures.structured(records)
    assert [str(n) for n in exact["numbers"]] == ["1.234", "12.50", "9.50", "1.234567890123456789"]
    assert exact["percents"] == (Decimal("12.50"),)
    evidence, = tools_read._record_evidence("memory", records)
    assert evidence.numbers == (1.234, 12.5, 9.5)
    assert evidence.percents == (12.5,)
    assert not figures.structured({"value": "1.234", "unit": "m"}, id_field="value")["numbers"]


def test_order_uses_canonical_values_only_in_their_declared_unit():
    from widgets.rows import matches, quantity

    length = {"value": "1.234", "unit": "m"}
    price = {"value": "9.50", "unit": "EUR", "source_locale": "es"}
    assert matches(length, {"value<": 2})
    assert matches(price, {"value<": 10})
    assert str(quantity(price)) == "9.50"
    assert matches({"x": length}, {"x<": {"value": "1.234000000000000001", "unit": "m"}})
    assert not matches({"x": length}, {"x<": {"value": "2", "unit": "km"}})
    assert not matches({"x": "1.234"}, {"x<": 2})
    assert not matches({"x": True}, {"x<": length})
    assert not matches({"id": "1.234"}, {"id<": length})
    assert not matches({"x": {"value": True, "unit": "m"}}, {"x<": 2})


@pytest.mark.parametrize("selector", ["where", "ids", "except"])
def test_identity_selectors_never_fold_opaque_keys_or_change_human_search(monkeypatch, selector):
    from widgets import rows

    monkeypatch.setattr(rows, "spec", lambda *args: {"id": "key"})
    records = [{"key": k, "title": "Café"} for k in ("Café", "café", "Cafe", " Café ", 0, "0")]
    for record in records:
        key = record["key"]
        clause = {"where": {"key": key}, "ids": [key], "except": {"key!": [key]}}[selector]
        assert rows.group("w", "items", {selector: clause}, records) == [record]
    assert rows.group("w", "items", {"where": {"title~": " CAFE "}}, records) == records
    assert not rows.matches({"id": "X"}, {"id": "x"})
    assert not rows.matches({"id": False}, {"id": 0})
    assert rows.matches({"value": "9.50", "unit": "m"}, {"value": "9.50"}, id_field="value")
    assert not rows.matches({"value": "9.50", "unit": "m"}, {"value": 9.5}, id_field="value")
    collision = [{"key": "x", "id": "y"}, {"key": "y"}]
    assert rows.group("w", "items", {"ids": ["y"]}, collision) == [collision[1]]


def test_quantity_equality_respects_units_scale_and_boolean_types():
    from widgets.rows import matches

    price = {"value": "9.50", "unit": "EUR", "source_locale": "es"}
    assert matches(price, {"value": 9.5})
    assert not matches(price, {"value!=": [9.5, 11]})
    assert matches({"price": price}, {"price": {"unit": "EUR", "value": "9.500"}})
    assert not matches({"price": price}, {"price": {"value": "9.50", "unit": "USD"}})
    assert matches({"value": "1.234", "unit": "m"}, {"value": 1.234})
    assert not matches({"value": False}, {"value": 0})
    assert matches({"value": False}, {"value!=": 0})
    assert not matches({"value": "0", "unit": "m"}, {"value": False})
    assert matches({"value": "0", "unit": "m"}, {"value!=": False})


@pytest.mark.parametrize("op", ["patch", "delete", "put"])
@pytest.mark.parametrize("field", ["id", "key"])
def test_writing_a_planned_zero_never_changes_a_boolean_key(monkeypatch, op, field):
    import asyncio
    from copy import deepcopy
    from widgets import rows, store

    state = {"items": [{field: False}, {field: 0}]}
    monkeypatch.setattr(rows, "declared", lambda wid: {"items": {"id": field}})
    monkeypatch.setattr(store, "load", lambda *args: deepcopy(state))
    monkeypatch.setattr(store, "save", lambda wid, db: state.update(db))
    payload = {"collection": "items", "ids": [0], "set": {"x": 1}, "row": {field: 0, "x": 1}}
    assert rows.plan("sample", op, payload)["n"] == 1
    result = asyncio.run(rows.apply("sample", op, payload))
    assert result["done"] == 1
    assert len(state["items"]) == (1 if op == "delete" else 2)
    assert state["items"][0][field] is False and "x" not in state["items"][0]
    if op != "delete":
        assert type(state["items"][1][field]) is int and state["items"][1]["x"] == 1


@pytest.mark.parametrize("key", [0, False, ""])
def test_dispatch_preserves_the_planned_selector_even_when_falsy(monkeypatch, key):
    import asyncio
    from widgets import rows, server_api, store

    calls = []

    async def dispatch(wid, action, payload):
        calls.append(payload)

    monkeypatch.setattr(server_api, "dispatch_raw", dispatch)
    monkeypatch.setattr(rows, "declared", lambda wid: {"items": {"id": "key", "via": {"delete": "remove"}}})
    monkeypatch.setattr(store, "load", lambda *a: {"items": [{"key": key, "id": "other", "title": "fallback"}]})
    result = asyncio.run(rows.apply("sample", "delete", {"collection": "items", "ids": [key]}))
    assert result["done"] == 1 and calls[0]["key"] is key


def test_recall_keeps_multiline_containers_whole_among_other_entries(monkeypatch):
    import json
    from nucleo.conversation_host import tools_read

    records = ["w_note 42", json.dumps({"id": 789, "value": 1.234}, indent=2),
               json.dumps([{"id": 765, "value": "9.50", "unit": "EUR"}], indent=2), "w_other 19"]
    monkeypatch.setattr(memapi, "recall", lambda *a, **kw: {"lines": [], "his": "\n".join(records), "ours": "91"})
    evidence, = tools_read._recall({"query": "w_note"}).evidence
    assert set(evidence.numbers) == {42, 1.234, 9.5, 19}


def test_a_json_prefix_does_not_consume_a_prose_entry():
    from nucleo.conversation_host import tools_read

    line = '[17] w_note 39'
    evidence, = tools_read._record_evidence("memory", line + '\n{"id":999,"value":1.234}')
    assert set(evidence.numbers) == {17, 39, 1.234}


@pytest.mark.parametrize("op,amount", [("", 9.5), ("!=", 10), ("<", 10), ("<=", 9.5), (">", 9), (">=", 9.5)])
def test_a_filter_requiring_a_unit_can_only_delete_a_comparable_row(monkeypatch, op, amount):
    import asyncio
    from copy import deepcopy
    from widgets import rows, store

    protected = [{"x": 9.5}, {"x": {"value": "9.50", "unit": "USD"}}, {"x": "9,50"},
                 {"x": {"value": "9,50", "unit": "EUR"}}, {"x": None}, {}]
    match = {"x": {"value": "9.50", "unit": "EUR"}}
    state = {"items": protected + [match]}
    monkeypatch.setattr(rows, "declared", lambda wid: {"items": {}})
    monkeypatch.setattr(store, "load", lambda *args: deepcopy(state))
    monkeypatch.setattr(store, "save", lambda wid, db: state.update(db))
    clause = {"x" + op: {"value": str(amount), "unit": "EUR"}}
    payload = {"collection": "items", "where": clause}
    assert rows.plan("sample", "delete", payload)["rows"] == [match]
    result = asyncio.run(rows.apply("sample", "delete", payload))
    assert result["done"] == 1 and state["items"] == protected


def test_an_unknown_amount_cannot_widen_a_negative_or_excluded_selection(monkeypatch):
    from widgets import rows

    monkeypatch.setattr(rows, "declared", lambda wid: {"items": {}})
    eur = {"value": "1.234", "unit": "EUR"}
    records = [{"x": x} for x in (eur, {"value": "2", "unit": "EUR"}, 1.234, "1.234", None)]
    assert rows.group("w", "items", {"except": {"x": eur}}, records) == records[1:2]
    assert rows.group("w", "items", {"except": {"x!=": eur}}, records) == records[:1]
    assert not rows.matches({"x": eur}, {"x!=": ["1.234", 2]})
    assert not rows.matches({"x": "1.234"}, {"x!=": 1234})
    assert not rows.matches({"x": 1.234}, {"x!=": "1.234"})
    assert not rows.matches({"x": 1.234}, {"x!=": eur})
    assert not rows.matches({"x": "1.234"}, {"x!=": "1,234"})
    assert not rows.matches({"x": "1.234"}, {"x!=": "1234"})
    assert not rows.matches({"x": 9.5}, {"x!=": [eur, 10]})
    assert rows.matches({"x": eur}, {"x!=": 2})
    assert not rows.matches({}, {"x!=": 10})
    assert not rows.matches({"x": "9,50"}, {"x!=": 9.5})
    assert not rows.matches({"x": "9,50"}, {"x": 9.5})


@pytest.mark.parametrize("field,key,bound", [("id", 1, 10), ("id", "2", "10"), ("key", "A", "B")])
def test_opaque_keys_have_no_order_that_can_authorize_deletion(monkeypatch, field, key, bound):
    import asyncio
    from widgets import rows, store

    writes = []
    record = {field: key}
    monkeypatch.setattr(rows, "declared", lambda wid: {"items": {"id": field}})
    monkeypatch.setattr(store, "load", lambda *args: {"items": [record]})
    monkeypatch.setattr(store, "save", lambda wid, db: writes.append(db))
    for clause in ("except", "where"):
        payload = {"collection": "items", clause: {field + "<": bound}}
        result = asyncio.run(rows.apply("sample", "delete", payload))
        assert not writes and result["error"] == rows.NOTHING_MATCHED
    assert rows.plan("sample", "delete", {"collection": "items", "where": {field: key}})["rows"] == [record]
