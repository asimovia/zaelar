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
