"""Authenticated text can answer a single complete question without trusting the device label."""
import pytest

from nucleo.conversation_host.voice_session import ENDPOINT
from tests.agent_headless.unit.turn.test_current_answer_scope import _reply, _say, clock, door, lang, store, _asked, ASKED


@pytest.mark.parametrize("source", [ENDPOINT, "left"])
@pytest.mark.parametrize("case", ["single", "multiple", "cut", "interrupted", "overlap", "different_screen"])
def test_typed_question(store, clock, lang, door, source, case):
    if case == "multiple":
        _asked(*ASKED[1], told=False)
    aid = _asked(*ASKED[0], told=False)
    _say(clock, aid, endpoint=source, whole=case != "cut")
    if case == "interrupted":
        _say(clock, "", endpoint="left")
    if case == "different_screen":
        _say(clock, "", endpoint="other")
    clock.t += -1 if case == "overlap" else 1
    _reply(store, clock, lang)
    assert [r[0] for r in door] == ([aid] if case == "single" else [])


def test_unreadable_owner_cannot_accept_a_typed_reply(store, clock, lang, door, monkeypatch):
    from nucleo.circuit import ledger
    aid = _asked(*ASKED[0], told=False)
    _say(clock, aid, endpoint="left")
    clock.t += 1
    original = ledger.store().tasks_where

    def unavailable(*args, **kwargs):
        if kwargs.get("strict"):
            raise OSError("read failed")
        return original(*args, **kwargs)

    monkeypatch.setattr(ledger.store(), "tasks_where", unavailable)
    _reply(store, clock, lang)
    assert not door


@pytest.mark.parametrize("multiple", [True, False])
def test_model_choice_needs_the_same_typed_owner(clock, lang, door, multiple):
    from conversation.manager.before_model import observation, answer, Answer
    from nucleo.circuit import asked_last, asker
    from nucleo.request import consent_ask
    from nucleo.switchboard import act, board
    if multiple:
        _asked(*ASKED[1], told=False)
    row, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    _say(clock, aid, endpoint=ENDPOINT)
    clock.t += 1
    asked_last.began(clock.t)
    entry = asker.artefact(row)
    target = dict(key=row, state=board.WAITING, ask_id=aid)
    text = "Sí, adelante" if lang == "es" else "Yes, go ahead"
    token = observation.set({"origin": (round(clock.t * 1000), "left"), "typed": True})
    approval = answer.set(Answer(aid, entry["gen"], text, "yes", "clear"))
    try:
        assert consent_ask.interpreted(target, entry, text, "yes", "answers") == ("retry" if multiple else "yes")
        assert act.deliver(target, text, observed=entry, proven="yes") is not multiple
        assert bool(door) is not multiple
    finally:
        answer.reset(approval)
        observation.reset(token)


def test_grouped_text_never_inherits_a_global_question(store, clock, lang, door):
    from conversation.manager.before_model import observation, answer, Answer
    from conversation.ports import Done
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Config, Harness
    from nucleo.circuit import asked_last, asker
    from nucleo.request import consent_ask
    from nucleo.switchboard import act, board
    _asked(*ASKED[1], told=False)
    row, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    _say(clock, aid, endpoint=ENDPOINT)
    clock.t += 1
    asked_last.began(clock.t)
    entry = asker.artefact(row)
    target = dict(key=row, state=board.WAITING, ask_id=aid)
    results = []

    def choose(ids):
        run = observation.get()
        text = run["words"]
        results.append((run["origin"], consent_ask.interpreted(target, entry, text, "yes", "answers"),
                        act.deliver(target, text, observed=entry, proven="yes")))
        return [reply("Which one?"), Done()]

    h = Harness(store, config=Config(collect_ms=350), grace=False)
    h.model.default = choose
    h.typed("Sí," if lang == "es" else "Yes,", round(clock.t * 1000))
    h.typed("adelante" if lang == "es" else "go ahead", round(clock.t * 1000) + 10)
    h.settle(3000)
    assert results == [(None, "retry", False)]
    assert not door
