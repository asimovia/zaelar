"""A remark commissions nothing. Only a reply to the last suggestion carries assistant context.
There is no start question (INI-098 N2): an offer of ours is a sentence, never a parked row, and it starts nothing by
itself; his reply to it is read with it (`asked.read(suggestion=…)`).
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.acts import errand
from nucleo.conversation_host import acts_life, acts_tasks, routing
from nucleo.request import asked
from nucleo.request import kind as _kind

SAID = {"es": "Uf, el temporizador se ve muy soso", "en": "Ugh, the timer looks really dull"}
KINDS = [k for k, _m in _kind._KINDS]
CLASSES = [c[0] for c in errand._CLASSES]
NOT_HIS = [asked.NOT_REQUESTED, asked.UNCLEAR, "", "I think so"]          # a verdict, a doubt, no answer, no verdict


def _widgets() -> list[str]:
    from widgets import runtime
    return sorted(m["id"] for m in runtime.catalog())


@pytest.fixture
def started(monkeypatch):
    got: list = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None, **k: got.append(dict(context or {})) or 7)
    return got


def _reader(monkeypatch, verdict: str, seen: list | None = None) -> None:
    monkeypatch.setattr(asked, "_ask", lambda system, user: (seen.append(system + user) if seen is not None else None)
                        or verdict)


def _say(monkeypatch, lang: str) -> None:
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    monkeypatch.setitem(routing._last, "said", SAID[lang])


def _offers() -> list[dict]:
    from nucleo.dispatch import confirm as dc
    return [p for p in dc.parked() if p.get("offered")]


@pytest.mark.parametrize("lang", sorted(SAID))
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("cls", CLASSES)
def test_a_task_he_did_not_ask_for_goes_back_to_the_model_and_its_own_offer_parks_nothing(started, monkeypatch, lang,
                                                                                          kind, cls):
    from nucleo.cli import worker_api
    _say(monkeypatch, lang)
    if not _kind.judged({_kind.KEY: {"choice": kind, "confidence": 1.0}}):
        # INI-103-T2: only the work no later question protects (CRIT-C4, a widget built or changed) is read before it
        # starts; any other kind's act on the world asks his yes at its own door — the model's call decides
        _reader(monkeypatch, asked.NOT_REQUESTED)
        got = acts_tasks._start({"request": "w_find a place for dinner", "kind": kind, "class": cls})
        assert got.status == "ok", got.data
        return
    for verdict in NOT_HIS:
        _reader(monkeypatch, verdict)
        got = acts_tasks._start({"request": "w_find a place for dinner", "kind": kind, "class": cls,
                                 "widget": f"w-{verdict}"})        # a widget each: one row builds one widget
        assert got.status == "refused" and got.data["reason"] == acts_tasks.NOT_ASKED, (verdict, got.data)
        assert "says" not in got.data and "asked" not in got.data, "no line of ours is said for it"
    assert started == [] and _offers() == [], "work started or parked with no order of his"
    _reader(monkeypatch, asked.NOT_REQUESTED)
    got = acts_tasks._start({"request": "w_find a place for dinner", "kind": kind, "class": cls,
                             "ask": "w_shall I look for a place?"})   # a stale offer field: no start question (N2)
    assert got.status == "refused" and "asked" not in got.data, got.data
    assert started == [] and _offers() == [], "the model's own offer parked a row or started work"
    assert not [x for x in worker_api.open_asks() if x["question"] == "w_shall I look for a place?"]


@pytest.mark.parametrize("lang", sorted(SAID))
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("cls", CLASSES)
def test_his_order_starts_the_task_unasked_and_the_reader_never_sees_the_models_text(started, monkeypatch, lang,
                                                                                      kind, cls):
    seen: list = []
    _say(monkeypatch, lang)
    _reader(monkeypatch, asked.REQUESTED, seen)
    got = acts_tasks._start({"request": "w_SECRET the model's own words", "kind": kind, "class": cls})
    assert got.status == "ok" and not _offers(), got.data
    if errand.asks_first(cls, confirmed=False, verdict={"choice": cls, "confidence": 1.0}):
        # a class that asks before it starts (money, his accounts) is asked in THIS turn, by its gate — never an offer
        assert started == [] and got.data["says"] == "door" and got.data["asked"], got.data
    else:
        assert len(started) == 1
        assert _kind.sure_order(started[0]) is (kind in (_kind.BUILD, _kind.CHANGE)), "a widget's work he asked for: unasked"
    if _kind.judged({_kind.KEY: {"choice": kind, "confidence": 1.0}}):     # read only where nothing asks him later
        assert seen and SAID[lang] in seen[0] and "w_SECRET" not in seen[0], "the reader reads HIS words, never the model's"
    else:
        assert not seen, "a kind whose act asks him at its own door is not read before it starts (INI-103-T2)"


def test_a_reader_with_no_words_of_his_starts_nothing(started, monkeypatch):
    monkeypatch.setitem(routing._last, "said", "")
    _reader(monkeypatch, asked.REQUESTED)
    got = acts_tasks._start({"request": "w_book a table", "kind": "web", "class": "none"})
    assert started == [] and got.status == "refused" and not _offers(), "no words of his: nothing starts unasked"


def test_disarm_the_order_stamped_by_the_call_starts_a_remark(started, monkeypatch):
    _say(monkeypatch, "en")
    _reader(monkeypatch, asked.NOT_REQUESTED)
    monkeypatch.setattr(asked, "read", lambda *a, **k: asked.REQUESTED)      # the call taken as his order again
    acts_tasks._start({"request": "w_book a table", "kind": "web", "class": "none"})
    acts_tasks._start({"request": "w_redo the timer", "kind": _kind.CHANGE, "class": "none"})
    assert len(started) == 2 and _kind.sure_order(started[1]), "the remark test cannot see work started by the call"


# ── an order completed over two turns (follow-up a): «find me a table» → «for how many?» → «for two» ────────────────
BEFORE = {"es": ("Búscame mesa para cenar en Lisboa.", "Para dos."), "en": ("Find me a table for dinner in Lisbon.", "For two.")}


@pytest.mark.parametrize("lang", sorted(BEFORE))
def test_the_reader_reads_a_short_answer_with_the_request_it_completes(monkeypatch, lang):
    import time
    from nucleo import his_words
    order, answer = BEFORE[lang]
    his_words.note("w_an hour ago", ts=time.time() - asked.BEFORE_S - 60)
    his_words.note(order, ts=time.time() - 20)
    his_words.note(answer)
    monkeypatch.setitem(routing._last, "said", answer)
    seen: list = []
    _reader(monkeypatch, asked.REQUESTED, seen)
    asked.read(routing.said(), "start_task")
    assert f"HIS PREVIOUS WORDS: «{order}»" in seen[0] and f"«{answer}»" in seen[0], seen
    assert "w_an hour ago" not in seen[0], "a sentence outside the window is not this exchange"


def test_disarm_a_reader_without_his_previous_sentence_reads_the_answer_alone(monkeypatch):
    import time
    from nucleo import his_words
    order, answer = BEFORE["en"]
    his_words.note(order, ts=time.time() - 20)
    monkeypatch.setitem(routing._last, "said", answer)
    monkeypatch.setattr(asked, "_before", lambda said: "")
    seen: list = []
    _reader(monkeypatch, asked.REQUESTED, seen)
    asked.read(routing.said(), "start_task")
    assert "HIS PREVIOUS WORDS: «" not in seen[0], "the two-turn test cannot see the answer read alone"


@pytest.mark.parametrize("lang", sorted(BEFORE))
def test_the_reader_sees_the_end_of_a_long_batch_where_his_order_is(monkeypatch, lang):
    """INI-042 H2: five sentences of 76 s that ended in «Find it for me» were cut to their first 600 characters, the
    order fell outside and the errand he asked for was parked as an offer. The reader reads the END of his words.
    Disarm: `said[:600]` again → the order is not in what the reader sees → red."""
    from nucleo import his_words
    order = BEFORE[lang][0]
    batch = " ".join(["I was thinking about the trip and everything we still have to sort out before we go."] * 12
                     + [order])
    his_words.note(batch)
    monkeypatch.setitem(routing._last, "said", batch)
    seen: list = []
    _reader(monkeypatch, asked.REQUESTED, seen)
    assert asked.read(routing.said(), "start_task") == asked.REQUESTED
    assert order in seen[0], "the order at the end of a long batch never reaches the reader"


def test_a_question_about_his_ability_is_read_as_a_doubt_never_as_an_order():
    """INI-042 H9: «¿tienes posibilidades de reservarme…?» only asked whether it could; the reader's instruction read any
    «can you…?» as an order and a booking started. The instruction it is asked with names a question about the
    ABILITY as `unclear` (one offer). Measured on the real seat: 94/94 over 23 phrases ES/EN, two passes.
    Disarm: drop that clause from `INSTRUCTION` → red."""
    seen: list = []
    from unittest import mock
    with mock.patch.object(asked, "_ask", lambda system, user: seen.append(system) or asked.UNCLEAR):
        assert asked.read("¿Tienes posibilidades de reservarme un sitio para comer?", "start_task") == asked.UNCLEAR
    unclear = next(line for line in seen[0].splitlines() if line.startswith("- unclear"))
    assert "CAN" in unclear and "POSSIBLE" in unclear, "a question about the ability must read as a doubt"


# ── a reply to our suggestion: its acceptance starts THAT suggestion, by identity (INI-098 A5) ───────────────────────
OFFERED = {"es": ("¿Quieres que compare tres rutas en tren de Madrid a Lisboa para el viernes?", "sí"),
           "en": ("Shall I compare three train routes from Madrid to Lisbon for Friday?", "go ahead")}


@pytest.fixture
def launched(monkeypatch):
    got: list = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain",
                        lambda req, context=None, **k: got.append((req, dict(context or {}))) or 7)
    return got


def _replying_to(monkeypatch, lang: str, verdicts: dict) -> list:
    """His reply of this turn follows our suggestion; the reader's verdict pinned per work it is read against."""
    offer, words = OFFERED[lang]
    monkeypatch.setattr(routing, "_last", {"said": words, "suggestion": offer})
    seen: list = []
    monkeypatch.setattr(asked, "_ask", lambda system, user: seen.append(user) or verdicts[offer in user])
    return seen


@pytest.mark.parametrize("lang", sorted(OFFERED))
@pytest.mark.parametrize("other", ["w_book a hotel in Porto", "w_buy the tickets now", "w_SECRET another errand"])
def test_an_acceptance_starts_the_suggestion_itself_never_another_work_the_call_names(launched, monkeypatch, lang, other):
    """Measured with the real reader: a «yes» to our suggestion, with ANOTHER proposed task in the call, was read as
    his request 3 of 12 times — and that other task started. Nothing compares two texts now: what an acceptance starts
    IS the suggestion. Disarm: start the call's `request` on an acceptance again → the other work starts → red."""
    offer, _words = OFFERED[lang]
    seen = _replying_to(monkeypatch, lang, {True: asked.REQUESTED, False: asked.NOT_REQUESTED})
    got = acts_tasks._start({"request": other, "kind": "web", "class": "none"})
    assert got.status == "ok", got.data
    (req, ctx), = launched
    assert req == offer and other not in req, "work he was never offered started on his yes"
    assert len(seen) == 1 and offer in seen[0] and other not in seen[0], "the reader saw the call's own text"
    assert routing.take_suggestion() == "", "the suggestion can be accepted twice"


@pytest.mark.parametrize("lang", sorted(OFFERED))
def test_a_reply_that_does_not_accept_is_judged_by_his_words_alone(launched, monkeypatch, lang):
    """No acceptance: the call is a start like any other, and the suggestion is spent — a widget's work (CRIT-C4) is
    read against his words alone; any other kind is the model's call (INI-103-T2), its own task, never the offer.
    Disarm: an unaccepted suggestion still stands in for his order → the offer starts → red."""
    offer, _words = OFFERED[lang]
    seen = _replying_to(monkeypatch, lang, {True: asked.NOT_REQUESTED, False: asked.NOT_REQUESTED})
    got = acts_tasks._start({"request": "w_compare the trains", "kind": "build_card", "class": "none"})
    assert got.status == "refused" and launched == [] and len(seen) == 2, (got.data, seen)
    monkeypatch.setitem(routing._last, "suggestion", offer)          # his own order in the same breath: «no, book a hotel»
    seen = _replying_to(monkeypatch, lang, {True: asked.NOT_REQUESTED, False: asked.NOT_REQUESTED})
    got = acts_tasks._start({"request": "w_book a hotel", "kind": "web", "class": "none"})
    assert got.status == "ok" and [r for r, _c in launched] == ["w_book a hotel"], "his own order is the call's task"
    assert len(seen) == 1, "only the acceptance was read: the call of a kind that asks at its door decides"


@pytest.mark.parametrize("lang", sorted(OFFERED))
def test_an_accepted_suggestion_that_moves_money_still_asks_first(launched, monkeypatch, lang):
    """His yes to our suggestion is his order, never his yes to the question a money class asks before it starts."""
    offer, _words = OFFERED[lang]
    _replying_to(monkeypatch, lang, {True: asked.REQUESTED, False: asked.NOT_REQUESTED})
    got = acts_tasks._start({"request": "w_pay", "kind": "web", "class": "moves_money"})
    if errand.asks_first("moves_money", confirmed=False, verdict={"choice": "moves_money", "confidence": 1.0}):
        assert launched == [] and got.data.get("says") == "door" and got.data.get("asked"), got.data


@pytest.mark.parametrize("lang,words", [("es", "sí"), ("es", "vale"), ("en", "yes"), ("en", "go ahead")])
def test_live_accepting_the_last_suggestion(store, started, monkeypatch, lang, words):
    """Use both configured models. Only the worker launch is a recorder."""
    import os
    if os.getenv("ZAELAR_TEST_ADMISSION_LIVE") != "1":
        pytest.skip("explicit live conversation run only")
    from nucleo.conversation_host import route
    from nucleo.conversation_host.model import FastModel
    from tests.conversation.benchmarks import flashbrain_bench as fb, turn_bench
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    monkeypatch.setattr(asked, "_ask", asked._model)
    prior, offer = {
        "es": ("Voy a Lisboa.", "¿Quieres que compare tres rutas en tren de Madrid a Lisboa para el viernes?"),
        "en": ("I'm going to Lisbon.", "Shall I compare three train routes from Madrid to Lisbon for Friday?"),
    }[lang]
    monkeypatch.setattr(route, "_last_said", dict(route._last_said))
    monkeypatch.setattr(routing, "_last", {})
    from conversation.ports import Done
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    h = Harness(store, grace=False)
    h.conv.route = host = routing.HostRoute()
    h.model.default = lambda ids: [reply(offer, offers=True), Done()]
    h.typed(prior, 0)
    h.at(1000).pump()
    h.settle()
    line, = h.mouth.orders
    route.ours(line.text, line.run_id)
    asyncio.run(host.take(h.conv.account, words))
    assert routing._last["suggestion"] == offer
    monkeypatch.setattr(asked, "_before", lambda said: prior)
    _, catalog, prefix = fb._catalog_and_prefix()
    prompt = fb.parts_of({"conversation": [{"role": "user", "text": prior}, {"role": "assistant", "text": offer}],
                          "input": words}, prefix)
    calls = asyncio.run(turn_bench._first(FastModel(), prompt, catalog, "accept"))
    assert isinstance(calls, list), calls
    assert [name for name, _ in calls].count("start_task") == 1, [name for name, _ in calls]
    result = acts_tasks._start(next(args for name, args in calls if name == "start_task"))
    assert len(started) == 1 and not result.data.get("asked"), result.data


def test_only_the_next_reply_to_the_delivered_suggestion_can_accept_it(monkeypatch):
    from nucleo.conversation_host import route
    monkeypatch.setattr(route, "_last_said", dict(route._last_said))
    monkeypatch.setattr(routing, "_last", {})
    host = routing.HostRoute()
    for account, run, age, expected in [("other", "a", 0, ""), ("owner", "b", 0, ""),
                                        ("owner", "a", 500, ""), ("owner", "a", 0, "Compare trains?")]:
        host.suggest("owner", "a")
        route.ours("Compare trains?", run)
        route._last_said["at"] -= age
        asyncio.run(host.take(account, "reply"))
        assert routing.take_suggestion() == expected
        assert not routing.take_suggestion()
        asyncio.run(host.take("owner", "another"))
        assert not routing.take_suggestion()
