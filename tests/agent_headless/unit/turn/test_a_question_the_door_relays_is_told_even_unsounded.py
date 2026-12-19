"""A question a door hands back, said by our reply, is TOLD even when its voice never began (V2-965 live test).

Live (v3.222): his «Sí.» → `task_say #82` → the answer door refused it as `undecided` and handed back the row's
question (`asked`, `ask_id`, `says: door`); the manager said THAT question (origin DOOR, the order's `asks`), the
voice ended `unknown` without beginning, and the mouth wrote the line on the wall as `shown` without noting it in
`asked_last` — the text path notes every shown line, this branch did not. His next «Sí.» found it undecided again,
twice. A line written on his wall is delivered: it is noted, with the question it relays.

Exact sequence: task_say → rejected + asked → our reply says it (voice never began) → his yes → taken. Varied: ES and
EN, yes and no; the line sounded (as ever); a later line of ours that never sounded still displaces it (C1).

Disarm: drop the mouth's note in the never-started branch → the first case is red.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from conversation.mouth import SayEnded, SayStarted
from nucleo.circuit import asked_last
from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.cli import worker_api_answer
from nucleo.conversation_host import mouth as M
from nucleo.conversation_host import wall
from tests.agent_headless.unit.heard import he_speaks

ANSWERS = {"es": ["Sí", "No"], "en": ["Yes", "No"]}
SAID = {"es": ("Sí.", "No."), "en": ("Yes.", "No.")}
QUESTION = {"es": "Ya está escrito: tres correos a tu propia dirección. ¿Lo mando?",
            "en": "It is written: three mails to your own address. Shall I send it?"}


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    monkeypatch.setattr("nucleo.pulse.notice_ask.still_asked", lambda ask_id: True)   # its row waits on it (V2-979)
    asked_last.reset()
    wall._reset_for_tests()
    yield
    asked_last.reset()
    wall._reset_for_tests()


class _Voice:
    def speak(self, order, ack):
        self.ack = ack
        return True


def _our_reply(text: str, asks: str, *, sounded: bool, say_id: str = "s_1") -> None:
    """The manager's DOOR line: the question the door handed back, with its row's `ask_id` (`asks`)."""
    v = _Voice()
    m = M.WallMouth(SimpleNamespace(now_ms=lambda: 5), voice=v, ack_later=lambda s: None)
    asyncio.run(m.say(SimpleNamespace(say_id=say_id, text=text, channels=frozenset({"text", "voice"}),
                                      endpoint="holder", request_id="r_iv_1", notice_key=None, asks=asks)))
    if sounded:
        v.ack(SayStarted(say_id, 1))
        v.ack(SayEnded(say_id, "played", None, 2, "holder"))
    else:
        v.ack(SayEnded(say_id, "unknown", None, 2, "holder", "unknown"))   # its voice never began


@pytest.mark.parametrize("lang", sorted(ANSWERS))
@pytest.mark.parametrize("answer", [0, 1], ids=["yes", "no"])
def test_the_relayed_question_never_sounded_is_answered_by_his_next_word(lang, answer):
    _our_reply(QUESTION[lang], "q82", sounded=False)
    he_speaks()
    got = worker_api_answer.decision(QUESTION[lang], SAID[lang][answer], options=ANSWERS[lang], ask_id="q82")
    assert got == ("yes", "no")[answer], got


def test_the_relayed_question_that_sounded_is_answered_as_ever():
    _our_reply(QUESTION["es"], "q82", sounded=True)
    he_speaks()
    assert worker_api_answer.decision(QUESTION["es"], "Sí.", options=ANSWERS["es"], ask_id="q82") == "yes"


def test_a_later_line_of_ours_that_never_sounded_still_displaces_it():
    _our_reply(QUESTION["es"], "q82", sounded=False)
    _our_reply("w_something else", "", sounded=False, say_id="s_2")
    he_speaks()
    assert worker_api_answer.decision(QUESTION["es"], "Sí.", options=ANSWERS["es"], ask_id="q82") is None
