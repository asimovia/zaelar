"""Measure the literal route against the presentation on the originating screen."""
import pytest
from tests.conversation.unit.convkit import Harness
from nucleo.circuit import asked_last
from nucleo.conversation_host import routing
from tests.agent_headless.unit.turn.test_an_entry_is_bound_to_the_question_presented_to_it import clock, _say
from tests.agent_headless.unit.turn.test_his_exact_answer_answers_before_the_model import lang, door, store, world, _asked, ASKED, SAID


def _reply(store, clock, lang, h=None):
    h = h or Harness(store, grace=False)
    h.conv.route = routing.HostRoute()
    h.typed(SAID[lang][0], round(clock.t * 1000), ep="left")
    return h.settle(3000)


@pytest.mark.parametrize("other", ["left", "right"])
def test_origin(store, clock, lang, door, other):
    a, b = [_asked(*item, told=False) for item in ASKED[:2]]
    _say(clock, a, endpoint="left")
    _say(clock, b, endpoint=other)
    clock.t += 1
    asked_last.began(clock.t, iv="entry", endpoint="left")
    expected = a if other == "right" else b
    assert asked_last.bound("entry")["ask_id"] == expected
    h = Harness(store, grace=False)
    h.conv.route = routing.HostRoute()
    h.utter([([SAID[lang][0]], 0)], ep="left", at=round(clock.t * 1000))
    h.settle(3000)
    assert [x[0] for x in door] == [expected]


@pytest.mark.parametrize("count", [1, 2])
def test_a_replacement_cannot_inherit_the_presented_question(store, clock, lang, door, count):
    from nucleo.circuit import asker
    from nucleo.request import consent_ask
    row, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    _say(clock, aid, endpoint="left")
    clock.t += 1
    asked_last.began(clock.t, iv="entry", endpoint="left")
    before = asker.artefact(row)
    replacement = {**before, "question": "Second?", "retained": {**before["retained"], "payload": {"n": 7}}}
    assert asker.ask(row, replacement)
    if count == 2:
        assert asker.ask(row, {**before, "question": "Third?", "retained": {**before["retained"], "payload": {"n": 8}}})
    assert asker.artefact(row)["ask_id"] == aid
    assert asker.artefact(row)["gen"] != before["gen"]
    h = _reply(store, clock, lang)
    assert not door
    _say(clock, aid, endpoint="left")
    clock.t += 1
    _reply(store, clock, lang, h)
    assert [x[0] for x in door] == [aid]


@pytest.mark.parametrize("reason", ["cut", "overlap", "elsewhere", "intervening"])
def test_no_implicit_recipient(store, clock, lang, door, reason):
    question = _asked(*ASKED[0], told=False)
    _say(clock, question, endpoint="right" if reason == "elsewhere" else "left", whole=reason != "cut")
    if reason == "intervening":
        _say(clock, "", endpoint="left")
    clock.t += 1
    asked_last.began(clock.t, iv="unrelated", endpoint="right")
    if reason == "overlap":
        clock.t -= 2
    _reply(store, clock, lang)
    assert not door


@pytest.mark.parametrize("answer", [0, 1])
def test_model_cannot_redirect_a_literal_but_can_send_an_instruction(clock, lang, door, answer):
    from conversation.manager.before_model import observation
    from nucleo.circuit import asker
    from nucleo.request import consent_ask
    from nucleo.switchboard import act, board
    row, first = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    second = _asked(*ASKED[1], told=False)
    _say(clock, first, endpoint="left")
    _say(clock, second, endpoint="left")
    entry = asker.artefact(row)
    target = dict(key=row, state=board.WAITING, ask_id=first)
    token = observation.set({"origin": (round(clock.t * 1000) + 1, "left")})
    try:
        assert not act.deliver(target, SAID[lang][answer], observed=entry, proven=("yes", "no")[answer])
        assert not door
        assert act.deliver(target, "Change the first order", observed=entry, reads=act.CHANGES)
        assert [x[0] for x in door] == [first]
    finally:
        observation.reset(token)


def test_replacement_during_presentation_check(store, clock, lang, door, monkeypatch):
    import asyncio
    from nucleo.circuit import asker
    from nucleo.conversation_host import mouth
    from nucleo.request import consent_ask
    from tests.agent_headless.unit.turn.test_an_entry_is_bound_to_the_question_presented_to_it import _mouth, _q
    row, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    before = asker.artefact(row)
    wall = _mouth(monkeypatch, clock)

    def already_checked(order):
        assert asker.ask(row, {**before, "question": "Next?"}) == aid
        return False

    monkeypatch.setattr(mouth, "withdrawn", already_checked)
    from dataclasses import replace
    asyncio.run(wall.say(replace(_q("s1", aid, endpoint="left", channels=("text",)), ask_gen=before["gen"])))
    clock.t += 1
    _reply(store, clock, lang)
    assert not door


def test_replacement_before_the_mouth(store, clock, lang, door, monkeypatch):
    import asyncio
    from dataclasses import replace
    from nucleo.circuit import asker
    from nucleo.request import consent_ask
    from tests.agent_headless.unit.turn.test_an_entry_is_bound_to_the_question_presented_to_it import _mouth, _q
    row, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    before = asker.artefact(row)
    order = replace(_q("s1", aid, endpoint="left", channels=("text",)), text=before["question"], ask_gen=before["gen"])
    assert asker.ask(row, {**before, "question": "Next?"}) == aid
    asyncio.run(_mouth(monkeypatch, clock).say(order))
    clock.t += 1
    _reply(store, clock, lang)
    assert not door


def test_a_closed_question_cannot_be_announced_again(monkeypatch):
    from dataclasses import replace
    from nucleo.conversation_host import mouth
    from nucleo.cli import worker_api_answer, worker_api_asks
    from tests.agent_headless.unit.turn.test_an_entry_is_bound_to_the_question_presented_to_it import _q
    order = replace(_q("s1", "same"), ask_gen="generation")
    monkeypatch.setattr(worker_api_answer, "_entry", lambda _: {"gen": "generation", "state": "answered"})
    monkeypatch.setattr(worker_api_asks, "open_asks", lambda **kw: [])
    assert mouth.withdrawn(order)


def test_question_lookup_is_independent_of_the_first_page(world):
    from nucleo.circuit import asker
    from nucleo.cli.worker_api_asks import open_asks
    for i in range(52):
        uid = asker.open_row(f"Goal {i}", kind="generic")
        world["rows"].append(uid)
        assert asker.ask(uid, {"ask_id": f"page-{i}", "question": f"Question {i}?"})
    hidden = next(f"page-{i}" for i in range(52) if f"page-{i}" not in {a["ask_id"] for a in open_asks()})
    from nucleo.switchboard import board
    from nucleo.cli.worker_api_answer import _entry
    assert _entry(hidden)["ask_id"] == hidden
    assert any(p["ask_id"] == hidden for p in board.open_processes(ask_id=hidden))
    assert asked_last.question(hidden)["asked"] == f"Question {hidden.split('-')[1]}?"


def test_unanswered_turn_displaces_implicit_consent(store, clock, lang, door):
    """Even a failed turn with no playback separates an old question from the next reply."""
    question = _asked(*ASKED[0], told=False)
    _say(clock, question, endpoint="left")
    clock.t += 1
    h = Harness(store, grace=False)
    h.conv.route = routing.HostRoute()
    h.typed("Another request", round(clock.t * 1000), ep="left")
    h.settle(3000)
    clock.t += 5
    _reply(store, clock, lang, h)
    assert not door
    _say(clock, question, endpoint="left")
    clock.t += 1
    _reply(store, clock, lang, h)
    assert [x[0] for x in door] == [question]


@pytest.mark.parametrize("batch", [False, True])
def test_turn_already_in_progress_does_not_consume_a_later_question(store, clock, lang, door, batch):
    question = _asked(*ASKED[0], told=False)
    onset = round(clock.t * 1000)
    clock.t += 1
    _say(clock, question, endpoint="left")
    asked_last.entered({"origin": None if batch else (onset, "left"), "first_ms": onset})
    clock.t += 1
    _reply(store, clock, lang)
    assert [x[0] for x in door] == [question]
