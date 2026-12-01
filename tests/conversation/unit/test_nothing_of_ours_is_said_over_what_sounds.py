"""While music, a video or a reading plays, the agent says nothing of its own (INI-042 H5, operator 2026-11-30).

Live 2026-11-30: with music on, task states and message notices were spoken over it. The ONE gate is the door the
manager asks for its next owed line (`NoticesOwed.next`), reading what sounds with the reader the stop uses
(`producers.producing`, through `owed.sounding`). While something sounds a line is HELD: its voice waits, never the
line — its card is written at once where he reads, the hold is told once (`🔔 held`, naming what it waits behind), and
its claim keeps its deadline, past which it goes its written ways. When nothing sounds it is said. A reader that fails
or hangs counts as «nothing sounds»: a stuck reader never mutes the agent. Only OWED lines wait: his own words are
answered as ever, over his own music.

Disarms (each turns this red): hand the line while something sounds → it is said over the music; drop the paint →
the held line is nowhere to read; let a hanging reader block → the gate mutes the agent; consult the hold on the reply
path → his own question goes unanswered.
"""
from __future__ import annotations

import asyncio
import threading
import time

import pytest

from memory.api import notices as store
from nucleo.conversation_host import owed
from nucleo.pulse import notice_claim, notices


@pytest.fixture
def claimed(monkeypatch):
    painted, seen = [], []
    monkeypatch.setattr(notices, "push", lambda row: 1)
    monkeypatch.setattr(notices, "_targets", lambda: ["d1"])
    monkeypatch.setattr(notices, "someone_looking", lambda now=None: False)
    monkeypatch.setattr(notice_claim, "paint", lambda key: painted.append(key) or True)
    monkeypatch.setattr(notices, "_observe", lambda row, state, ch: seen.append((row["dedupe_key"], state, ch)))
    owed.set_voice_live(True)
    owed._handed.clear()
    owed._held.clear()
    yield painted, seen
    owed.set_voice_live(False)
    owed._handed.clear()
    owed._held.clear()


def _claim(key, text="w_your errand ended"):
    asyncio.run(notices.notify("t", text, key=key))
    assert store.by_key(key)["state"] == "claimed"


def test_a_line_waits_behind_what_sounds_written_at_once_and_is_said_after(claimed, monkeypatch):
    painted, seen = claimed
    _claim("h1")
    playing = ["musica"]
    monkeypatch.setattr(owed, "sounding", lambda: list(playing))
    port = owed.NoticesOwed()
    assert port.next("acct") is None and port.next("acct") is None                  # held, twice asked
    assert store.by_key("h1")["state"] == "claimed"                                  # its claim and deadline kept
    assert painted == ["h1"] and [s for s in seen if s[1] == "held"] == [("h1", "held", "musica")]   # once
    playing.clear()                                                                  # the music ended
    assert port.next("acct").key == "h1"


def test_a_reader_that_fails_or_hangs_never_mutes_the_agent(monkeypatch):
    from nucleo import dispatch
    from widgets import producers
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()
    monkeypatch.setattr(dispatch, "_LOOP", loop)
    try:
        async def hangs(**kw):
            await asyncio.sleep(30)
        monkeypatch.setattr(producers, "producing", hangs)
        t0 = time.monotonic()
        assert owed.sounding() == [] and time.monotonic() - t0 < owed.SOUNDING_WAIT_S + 1
        async def boom(**kw):
            raise RuntimeError("w_unreadable")
        monkeypatch.setattr(producers, "producing", boom)
        assert owed.sounding() == []
        async def music(**kw):
            return ["musica"]
        monkeypatch.setattr(producers, "producing", music)
        assert owed.sounding() == ["musica"]
    finally:
        loop.call_soon_threadsafe(loop.stop)
        t.join(2)


def test_his_own_words_are_answered_over_his_music(store, monkeypatch):
    from conversation.ports import Done
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    monkeypatch.setattr(owed, "sounding", lambda: (_ for _ in ()).throw(AssertionError("the reply read the hold")))
    h = Harness(store, grace=False)
    h.model.default = lambda ids: [reply("w_it is five"), Done()]
    h.typed("w_what time is it", 0)
    h.settle(3000)
    assert [o.text for o in h.mouth.orders] == ["w_it is five"]


# ── the exception: a reminder or rule of his firing stops what sounds, is said, and what it stopped comes back ──────
# Disarms: say it over the music (no `_pause`) → nothing suspended; never bring it back (no `_back`) → his music stays
# off; drop `interrupts` from the reminder's row → it waits behind the song; a producer with no `resume` is called
# anyway → `dispatch_raw` with nothing to run.

def test_a_rule_of_his_stops_what_sounds_is_said_and_puts_it_back(claimed, monkeypatch):
    calls = []
    monkeypatch.setattr(owed, "sounding", lambda: ["musica"])
    monkeypatch.setattr(owed, "_on_engine", lambda coro, wait: (coro.close(), calls.append((coro.__name__, wait)),
                                                                ["musica"])[2])
    asyncio.run(notices.notify("t", "w_take the pills", key="r1", kind="reminder", detail={"interrupts": "rule"}))
    port = owed.NoticesOwed()
    line = port.next("acct")
    assert line.key == "r1" and calls == [("suspend_all", owed.SUSPEND_WAIT_S)]   # stopped FIRST, then said
    port.settle("r1")
    assert calls[-1] == ("resume", None) and "r1" not in owed._paused              # …and brought back


def test_a_reminder_of_his_is_marked_to_interrupt(monkeypatch):
    from nucleo.pulse import due
    got = {}

    async def notify(title, text, **kw):
        got.update(kw)
    monkeypatch.setattr(notices, "notify", notify)
    pulse = due.DuePulse.__new__(due.DuePulse)
    pulse._deliver = due._default_deliver
    asyncio.run(pulse._deliver_notice({"id": 7, "detail": {}}, "aviso: w_pills", "w_take them", 1))
    assert got["detail"]["interrupts"] == "rule" and got["kind"] == "reminder"


def test_what_was_suspended_comes_back_by_its_declared_resume(monkeypatch):
    from widgets import producers, server_api
    ran = []

    async def raw(wid, action, payload):
        ran.append((wid, action))
        return {"ok": True}

    async def nothing(**kw):
        return []
    monkeypatch.setattr(server_api, "dispatch_raw", raw)
    monkeypatch.setattr(producers, "producing", nothing)
    specs = {"musica": {"resume": "resume", "output": "audio"}, "w_mute": {"resume": "", "output": ""},
             "documento": {"resume": "read", "output": ""}}
    monkeypatch.setattr(producers, "spec", lambda w, *a: specs.get(w))
    out = asyncio.run(producers.resume(["musica", "w_mute", "documento"], reason="w_r"))
    assert out == ["musica", "documento"] and ran == [("musica", "resume"), ("documento", "read")]


def test_the_document_read_aloud_declares_how_it_comes_back():
    from widgets import producers
    assert producers.spec("documento")["resume"] == "read"


def _engine(monkeypatch, playing):
    """`_on_engine` stand-in: suspend_all returns what plays (and silences it), resume is recorded."""
    calls = []

    def run(coro, wait):
        name = coro.__name__
        coro.close()
        calls.append(name)
        if name == "suspend_all":
            got = list(playing)
            playing.clear()
            return got
        return None
    monkeypatch.setattr(owed, "_on_engine", run)
    monkeypatch.setattr(owed, "sounding", lambda: list(playing))
    owed._carry.clear()
    owed._paused.clear()
    return calls


def _rule(key):
    asyncio.run(notices.notify("t", f"w_{key}", key=key, kind="reminder", detail={"interrupts": "rule"}))


def test_what_he_stops_or_starts_meanwhile_is_never_brought_back(claimed, monkeypatch):
    from widgets import producers
    calls = _engine(monkeypatch, ["musica"])
    _rule("r2")
    port = owed.NoticesOwed()
    assert port.next("acct").key == "r2" and calls == ["suspend_all"]
    producers._MOVES[0] += 1                     # he said «para», or put something else on, while it was said
    port.settle("r2")
    assert calls == ["suspend_all"]              # nothing brought back over his own change


def test_two_rules_in_a_row_pause_once_and_return_once_after_the_last(claimed, monkeypatch):
    calls = _engine(monkeypatch, ["musica"])
    _rule("r3")
    _rule("r4")
    port = owed.NoticesOwed()
    first = port.next("acct").key
    port.settle(first)
    second = port.next("acct").key
    assert {first, second} == {"r3", "r4"} and calls == ["suspend_all"]     # suspended once, not back in between
    port.settle(second)
    assert calls == ["suspend_all", "resume"]                               # back once, after the last


def test_what_a_line_carried_comes_back_when_no_next_line_takes_it(claimed, monkeypatch):
    calls = _engine(monkeypatch, ["musica"])
    _rule("r5")
    _rule("r6")
    port = owed.NoticesOwed()
    first = port.next("acct").key
    port.settle(first)
    other = "r6" if first == "r5" else "r5"
    store.move(store.by_key(other)["id"], "claimed", "spoken")                # the next one went another way
    assert port.next("acct") is None and calls == ["suspend_all", "resume"]


def test_his_stop_and_his_start_move_what_sounds_a_notices_pause_does_not(monkeypatch):
    from widgets import producers

    async def nothing(**kw):
        return []
    monkeypatch.setattr(producers, "producing", nothing)
    monkeypatch.setattr(producers, "starts_production", lambda wid, action: action == "play")
    monkeypatch.setattr(producers, "spec", lambda w, *a: {"id": w, "output": ""})
    monkeypatch.setattr(producers, "all_specs", lambda: {})
    n = producers.moves()
    asyncio.run(producers.suspend_all(reason=f"{producers.NOTICE}w_k"))
    assert producers.moves() == n                                    # our own pause
    asyncio.run(producers.suspend_all(reason="w_his_stop"))
    asyncio.run(producers.enforce_exclusive("musica", "play"))
    assert producers.moves() == n + 2                                # his stop, his start
