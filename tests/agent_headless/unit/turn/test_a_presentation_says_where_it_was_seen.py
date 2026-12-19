"""A presentation says WHERE it was seen; a typed entry is bound on the surface it came from (V2-979 step 7).

A question on the voice is confirmed by the voice's own receipt, on the device holding it (`screens.holder`): its row
keeps that EXACT surface. A typed entry carries its device (`turns._surface`, `screens.clean`), a spoken one the
holder at its acceptance. `bound` binds by endpoint, as before, OR by that exact non-empty surface. Nothing else
gains a surface: the wall and a text line are shown by the server, never confirmed by a device, and no holder is no
surface (never a wildcard). No live reader changes: only `bound` reads it.

Sequences through the host's mouth and its voice: the same device, voice then text → bound; another device that never
showed it → abstains; two devices; a later question on that surface → the later one; a line of ours open there →
abstains; the voice changed hands while it sounded → abstains; nobody held the voice → abstains; a question only shown
as text on one device binds no other device. Each with its disarm (in the PR).
"""
from __future__ import annotations

import asyncio
import time

import pytest

from conversation.mouth import SayEnded, SayStarted
from conversation.ports import SayOrder
from nucleo.circuit import asked_last
from nucleo.conversation_host import mouth, turns
from voice import screens

DESK, PHONE = "desktop:abc", "mobile:xyz"


@pytest.fixture
def room(monkeypatch):
    from nucleo.conversation_host import route, wall
    monkeypatch.setattr(mouth, "withdrawn", lambda order: False)
    monkeypatch.setattr(wall, "ours", lambda *a, **kw: None)
    monkeypatch.setattr(route, "ours", lambda *a, **kw: None)
    monkeypatch.setattr("voice.observer.emit", lambda *a, **kw: None)
    monkeypatch.setattr("voice.trace.adopt", lambda *a, **kw: None)
    hold = {"dev": DESK}
    monkeypatch.setattr(screens, "holder", lambda: hold["dev"])
    asked_last.reset()
    yield hold
    asked_last.reset()


class _Voice:
    def __init__(self) -> None:
        self.acks = {}

    def speak(self, order, ack):
        self.acks[order.say_id] = ack
        return True

    def stop(self):
        pass


class _C:
    @staticmethod
    def now_ms() -> int:
        return 1


def _mouth():
    v = _Voice()
    return mouth.WallMouth(_C(), voice=v), v


def _spoken(m, v, say_id: str, ask_id: str, *, ended: bool = True, during=None) -> float:
    """A question on the voice, begun 10 s ago, its receipt ending it now. Returns that end (wall seconds)."""
    asyncio.run(m.say(SayOrder(say_id, "run1", "r_iv0", "¿Se lo mando?", frozenset({"voice"}), "holder", asks=ask_id)))
    for r in asked_last._ROWS:
        if r["end"] is None:
            r["start"] -= 10.0
    v.acks[say_id](SayStarted(say_id, 1))
    if during:
        during()
    end = time.time() - 0.5
    if ended:
        v.acks[say_id](SayEnded(say_id, "played", None, int(end * 1000), "holder"))
    return end


def _typed(iv: str, dev: str, at: float) -> None:
    asked_last.began(at, iv=iv, endpoint=dev, surface=turns._surface(dev))


def test_the_same_device_voice_then_text_is_bound(room):
    m, v = _mouth()
    end = _spoken(m, v, "s1", "q1")
    _typed("iv1", DESK, end + 0.3)
    assert (asked_last.bound("iv1") or {}).get("ask_id") == "q1", "his typed yes on the device that heard it was lost"


def test_a_device_that_never_showed_it_abstains(room):
    m, v = _mouth()
    end = _spoken(m, v, "s1", "q1")
    _typed("iv1", PHONE, end + 0.3)
    assert asked_last.bound("iv1") is None, "a device that never showed the question was bound to it"


def test_two_devices(room):
    m, v = _mouth()
    end = _spoken(m, v, "s1", "q1")
    _typed("iv-desk", DESK, end + 0.3)
    _typed("iv-phone", PHONE, end + 0.3)
    assert asked_last.bound("iv-desk")["ask_id"] == "q1" and asked_last.bound("iv-phone") is None


def test_a_later_question_on_that_surface_is_the_one(room):
    m, v = _mouth()
    _spoken(m, v, "s1", "q1")
    for r in asked_last._ROWS:                           # Q1 said and over well before Q2
        r["start"], r["end"] = r["start"] - 20.0, r["end"] - 15.0
    end = _spoken(m, v, "s2", "q2")
    _typed("iv1", DESK, end + 0.3)
    assert asked_last.bound("iv1")["ask_id"] == "q2"


def test_a_line_of_ours_open_there_abstains(room):
    m, v = _mouth()
    end = _spoken(m, v, "s1", "q1")
    _spoken(m, v, "s2", "", ended=False)                 # another line of ours still sounding on that device
    _typed("iv1", DESK, end + 0.3)
    assert asked_last.bound("iv1") is None, "a typed yes over a line of ours still sounding was bound"


def test_the_voice_changed_hands_while_it_sounded(room):
    m, v = _mouth()
    end = _spoken(m, v, "s1", "q1", during=lambda: room.update(dev=PHONE))
    _typed("iv-desk", DESK, end + 0.3)
    _typed("iv-phone", PHONE, end + 0.3)
    assert asked_last.bound("iv-desk") is None and asked_last.bound("iv-phone") is None, \
        "a question no single device can say it played was bound by surface"


def test_nobody_held_the_voice_is_no_surface(room):
    room["dev"] = ""
    m, v = _mouth()
    end = _spoken(m, v, "s1", "q1")
    asked_last.began(end + 0.3, iv="iv1", endpoint="", surface="")
    _typed("iv2", DESK, end + 0.3)
    assert asked_last.bound("iv2") is None and all(r["surface"] == "" for r in asked_last._ROWS)


def test_a_question_only_shown_as_text_binds_no_other_device(room):
    m, _v = _mouth()
    asyncio.run(m.say(SayOrder("s1", "run1", "r_iv0", "¿Se lo mando?", frozenset({"text"}), DESK, asks="q1")))
    assert all(r["surface"] == "" for r in asked_last._ROWS), "a line the server showed was given a device"
    _typed("iv-phone", PHONE, time.time() + 0.3)
    asked_last.began(time.time() + 0.3, iv="iv-voice", endpoint="holder", surface=turns._surface("holder"))
    assert asked_last.bound("iv-phone") is None and asked_last.bound("iv-voice") is None


def test_an_entry_from_no_known_device_never_matches_a_question_with_no_device(room):
    room["dev"] = ""                                     # the question: on the voice, no surface
    m, v = _mouth()
    end = _spoken(m, v, "s1", "q1")
    asked_last.began(end + 0.3, iv="iv1", endpoint="text:somewhere", surface="")   # his entry: no surface either
    assert asked_last.bound("iv1") is None, "two empty surfaces were taken for the same device"
