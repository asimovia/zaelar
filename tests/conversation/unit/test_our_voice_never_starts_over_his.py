"""Our voice never starts while his voice is open (node 13.122, V2-941, plan v3.2 §4, R3 — commit 3).

The operator's long monologue (session c2cb9f47): the ear cut his speech, the run answered the piece, waited its 8 s
and spoke over him — twice. Now ONE predicate stands before any line by voice: an intervention of his open on that
device (the ear's, words or not). No time bound lets a line out over it.

  · a reply ready while his voice is open is parked, never dropped and never made again; its request is not swept as
    stalled; when his voice closes with nothing of his (a noise, a discard) it is said, once;
  · what he says meanwhile kills it (INI-080 change 3): its text is never said nor shown to the model, and the run of
    the new words reads both parts together and answers once; past `monologue_max_ms` the reply that waits goes to
    the wall as text, never the voice;
  · a line owed is not said over his open voice either: it keeps waiting.

Disarms seen red: the predicate ignored at publication; the sweep stalling a parked reply; the reply surviving his new words; the wall exit by voice.
"""
from __future__ import annotations

import dataclasses

import pytest

from conversation.config import Config
from conversation.ear import signals as S
from conversation.ports import Command, Done
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness


def _open(h, t, ep="d1"):
    h.hear(S.VadEdge(ep, "rise", t))


def _words(h, toks, t0, t, ep="d1", turn=77, rev=1):
    h.hear(S.WordSpan(ep, turn, rev, False, h.words(toks, t0), (t0, t)), h.beats(t, t + 240, ep))


def _close(h, toks, t0, ep="d1", turn=77):
    ws = h.words(toks, t0)
    end = ws[-1][2]
    h.hear(S.WordSpan(ep, turn, 9, True, ws, (t0, end)), S.VadEdge(ep, "fall", end + 10),
           h.beats(end, end + 300, ep), S.EotHint(ep, "flux", "end", .9, end + 300, True))
    return end + 300


def _said(h):
    return [(o.text, sorted(o.channels)) for o in h.mouth.orders]


def _ready_then_he_speaks(store, cfg=None):
    """A reply for «w1 w2» is ready and waits its grace when his voice opens again, with words, and stays open."""
    h = Harness(store, config=dataclasses.replace(cfg or Config(), complete_grace_ms=3000))   # his voice opens inside it
    h.model.default = lambda ids: [reply("w9"), Done()]
    end = h.utter([(["w1", "w2"], 0)])
    h.settle(100)
    h.t0 = end + 150
    _open(h, h.t0)
    _words(h, ["w3"], h.t0, h.t0 + 300)
    return h


def _talks(h, ms, step=250):
    """He keeps talking for `ms`: his words grow, the intervention stays open."""
    for i, t in enumerate(range(h.clock.mono, h.clock.mono + ms, step)):
        _words(h, ["w3"] + [f"w{j}" for j in range(4, 5 + i // 8)], h.t0, t, rev=2 + i)
        h.at(t).pump()


def test_a_ready_reply_never_starts_over_his_open_voice(store):
    h = _ready_then_he_speaks(store, cfg=Config(intervention_max_ms=60_000))
    _talks(h, 35_000)                       # past the 8 s hold, the 20 s window and a request's 30 s liveness
    assert h.mouth.orders == [] and "conv_close/stalled" not in h.tel.labels()
    assert any(k == "conv_run" and lab == "held" and p.get("waits_for") == "voice_open" for k, lab, p in h.tel.events)
    assert len(h.model.calls) == 1, "the ready reply is never made again"


def _ended_with_his_voice_up(store):
    h = Harness(store, grace=False, config=Config(intervention_max_ms=60_000))
    h.model.default = lambda ids: [reply("w9"), Done()]
    t = 10
    _open(h, t)
    ws = h.words(["w1", "w2"], t)
    end = ws[-1][2]
    h.hear(S.WordSpan("d1", 1, 1, True, ws, (t, end)), h.beats(end, end + 300),
           S.EotHint("d1", "flux", "end", .9, end + 300, True))           # the provider ends the turn, his voice still up
    h.t0 = end + 300
    return h


def test_a_piece_is_not_run_while_his_voice_goes_on_with_words(store):
    """His voice went on at the end of turn (the ear's successor) and it brings WORDS: he is still saying his thought.
    The first piece does not run at the hold's bound — a run there read, and acted on, half of it (the operator's
    dialogues, 2026-11-26) — and once he ends, both pieces reach the model in ONE prompt."""
    h = _ended_with_his_voice_up(store)
    _talks(h, 12_000)                       # well past the hold's bound
    assert h.model.calls == [] and h.mouth.orders == []
    h.at(_close(h, ["w3", "w4"], h.t0)).pump()
    h.settle(500)
    assert len(h.model.calls) == 1 and len(h.model.calls[0].key.split("+")) == 2


def test_a_line_owed_waits_even_when_the_onset_was_lost(store):
    """The manager's own note of his voice (`speaking_on`) missed it; the ear's open intervention still holds."""
    from conversation.ports import OwedLine
    h = Harness(store, grace=False)

    class Owed:
        taken = 0

        def next(self, account):
            self.taken += 1
            return OwedLine("k1", "w5")

        def release(self, key):
            pass

        def settle(self, key):
            pass

        def owe(self, *a):
            pass
    h.conv.owed = Owed()
    _open(h, 100)
    _words(h, ["w3"], 100, 400)
    h.conv.speaking_on.clear()
    h.at(500).pump()
    assert h.conv.owed.taken == 0 and h.mouth.orders == []


def test_what_he_adds_kills_the_parked_reply_and_one_run_answers_all_of_it(store):
    """INI-080 change 3: his new words kill the reply that waits (its text is never said, never shown to the model) and
    the run of the new words reads both parts together: one answer."""
    h = _ready_then_he_speaks(store)
    h.model.default = lambda ids: [reply("w8"), Done()]
    _talks(h, 1000)
    h.at(_close(h, ["w3", "w4"], h.t0)).pump()
    h.settle(6000)
    assert _said(h) == [("w8", ["text", "voice"])]
    last = h.model.calls[-1].prompt.input
    assert "w1 w2" in last and "w3 w4" in last and "w9" not in last       # both parts; nothing of a reply of ours
    assert [lab for lab, _ in h.closes()] == ["answered", "answered"] and h.conv.waiting is None


def test_a_chunk_the_model_answers_with_nothing_says_nothing_and_never_runs_again(store):
    h = _ready_then_he_speaks(store)
    h.model.default = lambda ids: [Command("no_reply", {"reason": "w0"}), Done()]
    _talks(h, 1000)
    h.at(_close(h, ["w3", "w4"], h.t0)).pump()
    h.settle(6000)
    assert _said(h) == [] and h.conv.waiting is None
    calls = len(h.model.calls)
    h.settle(6000)
    assert len(h.model.calls) == calls, "a chunk closed with no reply never runs again"


def test_nothing_is_said_over_him_while_he_goes_on_after_a_chunk_that_added_nothing(store):
    """He goes on talking for 25 s after a chunk the model closed with nothing: nothing of ours sounds over him."""
    h = _ready_then_he_speaks(store, cfg=Config(intervention_max_ms=60_000))
    h.model.default = lambda ids: [Command("no_reply", {"reason": "w0"}), Done()]
    h.at(_close(h, ["w3", "w4"], h.t0)).pump()
    h.settle(500)
    h.t0 = h.clock.mono + 50
    _open(h, h.t0)
    _talks(h, 25_000)
    assert h.mouth.orders == [], "said over him after a chunk of his that added nothing"


@pytest.mark.parametrize("order, dropped", [("stop_voice", True), ("stop_all", True)])
def test_a_stop_drops_the_reply_that_waits_but_stopping_what_plays_leaves_it(store, order, dropped):
    """R3-B: his «para» while a reply waits for his voice: it is never said after — but stopping what plays is no stop
    of our answer."""
    h = _ready_then_he_speaks(store)
    h.model.default = lambda ids: [Command(order, {}), Done()]
    h.at(_close(h, ["w_para"], h.t0)).pump()
    h.settle(6000)
    assert (_said(h) == []) is dropped
    if dropped:
        assert "stopped" in [lab for lab, _ in h.closes()] and h.conv.waiting is None


def test_the_buttons_stop_drops_the_reply_that_waits(store):
    from conversation.types import ControlOp
    from tests.conversation.unit.inboxkit import control
    h = _ready_then_he_speaks(store)
    h.conv.give(control(ControlOp.STOP, h.clock.mono, "k1", endpoint="d1"))
    assert h.conv.waiting is None
    h.model.default = lambda ids: [reply("w10"), Done()]     # what he says after is answered on its own
    h.hear(S.VadEdge("d1", "fall", h.clock.mono + 10))
    h.settle(6000)
    assert "w9" not in [t for t, _ in _said(h)] and "stopped" in [lab for lab, _ in h.closes()]


def test_past_the_monologue_ceiling_it_goes_to_the_wall_as_text(store):
    h = _ready_then_he_speaks(store, cfg=Config(monologue_max_ms=5000, intervention_max_ms=60_000))
    _talks(h, 6000)
    assert _said(h) == [("w9", ["text"])]


def test_a_line_owed_waits_for_his_voice_to_close(store):
    from conversation.ports import OwedLine
    h = Harness(store, grace=False)

    class Owed:
        def __init__(self):
            self.taken = 0

        def next(self, account):
            self.taken += 1
            return OwedLine("k1", "w5")

        def release(self, key):
            pass

        def settle(self, key):
            pass

        def owe(self, *a):
            pass
    h.conv.owed = Owed()
    _open(h, 100)
    h.settle(2000)
    assert h.conv.owed.taken == 0 and h.mouth.orders == []


def _rises_mid_run(store, *, with_word):
    """A run is thinking when his voice rises — with a word or without. What the run's interrupt says at that point."""
    h = Harness(store)
    seen = {}

    def rises():
        t = h.clock.mono + 10
        _open(h, t)
        if with_word:
            _words(h, ["w3"], t, t + 300)
        seen["interrupt"] = h.conv.current.interrupt

    h.model.script["iv_000001"] = [[rises, reply("w9"), Done()]]
    h.utter([(["w1", "w2"], 0)])
    h.settle(200)
    return h, seen


@pytest.mark.parametrize("with_word", [False, True])
def test_a_rise_with_no_word_cuts_no_run_and_only_its_words_do(store, with_word):
    """INI-080 change 2: a voice with no word (a breath, the room, the tail of the piece before) holds our SAY but
    stops no run; the first word is what cuts it. One store each: a second harness on the first one's store would
    recover its open voice as an entry of its own."""
    h, seen = _rises_mid_run(store, with_word=with_word)
    assert seen["interrupt"] == ("resumed" if with_word else None) and (with_word or not h.mouth.orders)


def test_a_reply_waiting_its_grace_is_held_by_the_rise_and_cut_only_by_the_word(store):
    """INI-080 change 2, the cell between the rise and the first word: the run ended and its reply waits its grace. The
    rise alone leaves it standing and said by nobody; the first word, decided with the state of that moment, parks it."""
    h = Harness(store, config=dataclasses.replace(Config(), complete_grace_ms=3000))
    h.model.default = lambda ids: [reply("w9"), Done()]
    end = h.utter([(["w1", "w2"], 0)])
    h.settle(100)
    t = end + 150
    _open(h, t)
    assert h.conv.current is not None and h.conv.current.parked is not None and h.conv.current.interrupt is None
    assert h.mouth.orders == []
    _words(h, ["w3"], t, t + 300)
    h.settle(500)
    assert h.mouth.orders == [] and (h.conv.waiting is not None or h.conv.current is None
                                     or h.conv.current.interrupt is not None)
    assert not h.conv._onsets, "the decision was taken once, at the word"


def _dead_reply_then_his_words(store):
    h = _ready_then_he_speaks(store)
    h.model.default = lambda ids: [reply("w8"), Done()]
    _talks(h, 1000)
    h.at(_close(h, ["w3", "w4"], h.t0)).pump()
    h.settle(30_000)                                   # long enough for the sweep and for a line owed to be said
    return h


def test_a_dead_reply_leaves_no_orphan_request_and_no_line_owed(store):
    """INI-080 change 3, R1: the run whose reply died hands its requests to the run that reads its batch: one answer,
    both requests closed answered, nothing swept as stalled, no fixed line owed."""
    h = _dead_reply_then_his_words(store)
    assert [t for t, _ in _said(h)] == ["w8"] and not any(o.run_id.startswith("owed:") for o in h.mouth.orders)
    assert [lab for lab, _ in h.closes()] == ["answered", "answered"]


def test_a_no_reply_on_a_batch_that_carries_a_dead_reply_is_asked_once(store):
    """R2: a requeued entry that was owed a reply is never lost to a `no_reply` on the first read: asked once; a second
    `no_reply` is the model's final judgement. Even one that judges the words not his: the entry was owed."""
    h = _ready_then_he_speaks(store)
    rounds = iter([[Command("no_reply", {"reason": "w0", "not_his": True}), Done()], [reply("w8"), Done()]])
    h.model.default = lambda ids: next(rounds)
    _talks(h, 1000)
    h.at(_close(h, ["w3", "w4"], h.t0)).pump()
    h.settle(6000)
    assert [t for t, _ in _said(h)] == ["w8"]
    cmds = [p.get("command") for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]
    assert "no_reply_on_requeued" in cmds


def test_an_acted_runs_dead_reply_is_said_once_and_waits_while_his_words_are_queued(store):
    """R3: the run acted, his new words kill its reply; the next run answers all of it once, the act goes out once, and
    the dead reply is not dropped while his words are still to run."""
    from conversation.ports import ToolCall
    h = Harness(store, config=dataclasses.replace(Config(), complete_grace_ms=3000))
    calls = iter([[ToolCall("a1", "agenda_add", {"what": "w1"}), reply("w7"), Done()], [reply("w8"), Done()]])
    h.model.default = lambda ids: next(calls)
    end = h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(100)
    t = end + 150
    _open(h, t)
    _words(h, ["w3"], t, t + 300)
    h.at(_close(h, ["w3", "w4"], t)).pump()
    h.settle(30_000)
    acts = [n for n, _a, eff in h.tools.calls if eff]
    assert acts == ["agenda_add"] and [x for x, _ in _said(h)] == ["w8"] and h.conv.waiting is None


def test_disarmed_a_dead_reply_that_only_requeues_loses_what_he_asked_to_a_no_reply(store, monkeypatch):
    """Without the hand-back the batch carries no mark of the entry that was owed a reply: a `no_reply` on the first
    read that judges the words not his stands and the reply is lost (a plain `no_reply` on his turn is asked once by
    the general rule, CRIT-CT6)."""
    from conversation.manager import hold
    monkeypatch.setattr(hold, "give_back", lambda conv, w: conv.inbox.requeue(list(w.batch_ids)))
    h = _ready_then_he_speaks(store)
    rounds = iter([[Command("no_reply", {"reason": "w0", "not_his": True}), Done()], [reply("w8"), Done()]])
    h.model.default = lambda ids: next(rounds)
    _talks(h, 1000)
    h.at(_close(h, ["w3", "w4"], h.t0)).pump()
    h.settle(6000)
    assert [t for t, _ in _said(h)] == []


class _Discards:
    def __init__(self):
        self.refs = []

    def pair(self, account, said, answered, *, ref, channel="voice"):
        pass

    def discard(self, ref):
        self.refs.append(ref)


def test_a_reply_that_can_no_longer_be_said_gives_back_what_the_host_declared_on_it(store):
    """INI-080: the parked reply dies on his new words and a stop drops one that waits: the host is told at once, so
    the opener it carried is owed again without the in-flight window."""
    h = _ready_then_he_speaks(store)
    h.conv.record = rec = _Discards()
    waiting = h.conv.waiting.run_id if h.conv.waiting is not None else h.conv.current.run_id
    h.model.default = lambda ids: [reply("w8"), Done()]
    _talks(h, 1000)
    h.at(_close(h, ["w3", "w4"], h.t0)).pump()
    h.settle(3000)
    assert rec.refs.count(waiting) == 1 and waiting in rec.refs


def test_disarmed_without_the_hand_back_the_declaration_stays_until_the_guard(store, monkeypatch):
    from conversation.manager import hold
    monkeypatch.setattr(hold, "unsaid", lambda conv, w: None)
    h = _ready_then_he_speaks(store)
    h.conv.record = rec = _Discards()
    h.model.default = lambda ids: [reply("w8"), Done()]
    _talks(h, 1000)
    h.at(_close(h, ["w3", "w4"], h.t0)).pump()
    h.settle(3000)
    assert rec.refs == []
