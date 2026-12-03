"""A thought said in pieces is ONE turn: answered whole, acted on once, never spoken over (node 13.195).

The operator's dialogues of 2026-11-26 — two real sessions of a person who speaks in long thoughts with one- and
two-second pauses, replayed with every word a token and every piece at its recorded instant
(`fixtures/dialogues/`, `dialoguekit.py`). The provider closes a piece at each pause; what the manager did with the
pieces was the fault: 87 runs for some 35 requests, the same note written twelve times for five things said, a piece
run — and acted on — alone while he was still saying the rest, a reply said in the middle of his sentence.

Four mechanisms, each general, each seen red here with its guard disarmed:

  · his voice going on WITH WORDS chains the batch (`Inbox._chained`): the next piece joins it — never the hold's
    short bound, which is for a voice that brings no word;
  · an act that WENT OUT — landed, or nobody can tell — seals its run (`Running.claimed`): it is never restarted
    for his new words, which follow it as the next batch — a restart ran the act again;
  · ONE gate before a line or a further act (`hold.floor_his`): a run that acted never answers, nor acts again, past
    words of his it has not read; and while a reply waits, his next words are the model's — never a shortcut's;
  · «everything since was not his» counts from his last WORDS, never from when the reply was ready (it sounded in
    the middle of his next sentence), and the tail of a voice that closed (`no_voice`) is no evidence of it.

And a stop that stops nothing, ordered again, is the silence he asked for — never a loop to the step cap.
"""
from __future__ import annotations

import pytest

from conversation.config import Config
from conversation.ear import signals as S
from conversation.inbox.mailbox import Inbox
from conversation.manager.loop import Running
from conversation.ports import Command, Done, ToolCall
from conversation.testing.scripted_model import reply
from tests.conversation.unit import dialoguekit as K
from tests.conversation.unit.convkit import Harness
from tests.conversation.unit.test_our_voice_never_starts_over_his import (_close, _open, _ready_then_he_speaks, _said,
                                                                          _talks, _words)

#: the model's speed, (to its first order, after a receipt) in ms: the fastest measured, the usual, a slow one, a stuck one
SPEEDS = ((1200, 500), (1800, 700), (3000, 1500), (6000, 2500))
#: runs it takes at the usual speed — a ceiling that only goes down (measured before the fix: d1 22, d2 44)
RUNS = {"d1": 23, "d2": 36}
FAULTS = ("split", "twice", "over", "stale", "missed")


def _judge(name, speed=SPEEDS[1], monkeypatch=None):
    (monkeypatch or pytest.MonkeyPatch()).setattr(K, "THINK_MS", speed[0])
    K.AFTER_ACT_MS = speed[1]
    try:
        return K.verdict(K.play(name))
    finally:
        K.THINK_MS, K.AFTER_ACT_MS = 1800, 700


@pytest.mark.parametrize("speed", SPEEDS)
@pytest.mark.parametrize("name", K.NAMES)
def test_the_dialogue_is_answered_whole_once_and_never_over_him(name, speed, monkeypatch):
    v = _judge(name, speed, monkeypatch)
    assert {k: v[k] for k in FAULTS} == {k: [] for k in FAULTS}
    assert v["acts"] > 0 and v["lines"] > 0, "a judge that saw nothing done judged nothing"


@pytest.mark.parametrize("name", K.NAMES)
def test_it_takes_no_more_runs_than_before(name, monkeypatch):
    assert _judge(name, monkeypatch=monkeypatch)["runs"] <= RUNS[name]


# ── the disarms: each mechanism off, the judge sees its fault ────────────────────────────────────────────────────────

def test_disarmed_without_the_chain_a_piece_runs_alone(monkeypatch):
    """The chain only for a piece cut by its length, as it was: the first piece of a long thought runs at the bound."""
    def only_too_long(self, tx, pick):
        envs = [r["env"] for r in pick if r["kind"] == "user.utterance"]
        cut = {e.get("endpoint") for e in envs if e["body"].get("reason") == "too_long"}
        if not cut or not any(v.get("endpoint") in cut for _iv, v in tx.scan("voice_open", states=("open",))):
            return None
        return min(e["onset_ms"] for e in envs)
    monkeypatch.setattr(Inbox, "_chained", only_too_long)
    assert _judge("d2", monkeypatch=monkeypatch)["split"]


def test_disarmed_without_the_seal_an_act_runs_twice(monkeypatch):
    """A landed act that does not seal its run: his next piece restarts it, and the act goes out again."""
    monkeypatch.setattr(Running, "claimed", property(lambda self: False, lambda self, value: None))
    v = _judge("d1", monkeypatch=monkeypatch)
    assert v["twice"]


def test_disarmed_counting_not_his_from_when_the_reply_was_ready_it_sounds_over_him(monkeypatch):
    """With a slow model a reply waits long; counted from its parking, «not his» lets it out inside his next piece."""
    from conversation.manager import hold
    monkeypatch.setattr(hold, "his", lambda conv: conv.waiting is not None and setattr(conv.waiting, "not_his", 0))
    assert _judge("d1", SPEEDS[3], monkeypatch)["over"]


# ── the gate, on its own ─────────────────────────────────────────────────────────────────────────────────────────────

def _acts(h):
    return [name for name, _args, effect in h.tools.calls if effect]


def test_a_run_that_acted_is_not_restarted_when_he_goes_on(store):
    """He orders, the act lands, and he speaks again before the reply: the act is never run again. His new words are
    the next batch, and ONE answer — the second run's — answers both."""
    h = Harness(store)
    spoke = {}

    def speaks_again():
        spoke["t"] = h.clock.mono + 50
        _open(h, spoke["t"])
        _words(h, ["w5"], spoke["t"], spoke["t"] + 300)

    first = [ToolCall("a1", "agenda_add", {"what": "w1"}), speaks_again, reply("w8", complete=True), Done()]
    second = [reply("w9", complete=True), Done()]
    calls = iter([first, second])
    h.model.default = lambda ids: next(calls)
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(600)
    assert _acts(h) == ["agenda_add"] and h.mouth.orders == []
    h.at(_close(h, ["w5", "w6"], spoke["t"])).pump()
    h.settle(6000)
    assert _acts(h) == ["agenda_add"], "the act went out again"
    assert [text for text, _ch in _said(h)] == ["w9"]
    assert "conv_run/superseded" not in h.tel.labels() and h.conv.waiting is None
    closed = [lab for k, lab, _p in h.tel.events if k == "conv_close"]
    assert closed == ["answered", "answered"]


class _Shortcut:
    """The host's doors before the model: nothing open takes his words; the phrase `w3 w4` is a declared act."""

    async def take(self, account, text):
        return None

    async def shortcut(self, account, text):
        return ToolCall("sc1", "agenda_add", {"what": text}) if text == "w3 w4" else None


def _a_reply_waits_then_he_says_a_shortcut(store):
    h = _ready_then_he_speaks(store, cfg=Config(intervention_max_ms=60_000))
    h.conv.route = _Shortcut()
    _talks(h, 4000)
    assert h.conv.waiting is not None and h.mouth.orders == []
    h.at(_close(h, ["w3", "w4"], h.t0)).pump()
    h.settle(8000)
    return h


def test_while_a_reply_waits_his_next_words_are_the_models_never_a_shortcuts(store):
    """A reply waits for his voice and what he says next is, verbatim, a shortcut. Whether his new words replace the
    reply, add to it or leave it standing is a judgement: the model reads both and answers once. A shortcut's silent
    act would leave the waiting reply to be said AFTER his order was carried out (the dialogues, 08:10)."""
    h = _a_reply_waits_then_he_says_a_shortcut(store)
    assert _acts(h) == [] and len(h.model.calls) == 2
    assert "a reply of yours waits" in h.model.calls[1].prompt.input
    assert [text for text, _ch in _said(h)] == ["w9"] and h.conv.waiting is None
    assert [lab for k, lab, _p in h.tel.events if k == "conv_close"] == ["answered", "answered"]


def test_disarmed_a_shortcut_under_a_waiting_reply_lets_the_stale_reply_out(store, monkeypatch):
    from conversation.manager import hold
    monkeypatch.setattr(hold, "answered_by_model", lambda conv: False)
    h = _a_reply_waits_then_he_says_a_shortcut(store)
    assert _acts(h) == ["agenda_add"] and len(h.model.calls) == 1
    assert [text for text, _ch in _said(h)] == ["w9"], "the reply to his first words, said after his order was done"


def test_an_act_that_may_have_gone_seals_the_run_like_one_that_landed(store):
    """The act was sent and its answer never came (the adapter raised): nobody can say it did not happen. He speaks
    again: the run is not restarted — a second run reading «it never happened» could order it again — and the act is
    sent once."""
    h = Harness(store)
    h.tools.raises["agenda_add"] = RuntimeError("w0")
    spoke = {}

    def speaks_again():
        spoke["t"] = h.clock.mono + 50
        _open(h, spoke["t"])
        _words(h, ["w5"], spoke["t"], spoke["t"] + 300)

    calls = iter([[ToolCall("a1", "agenda_add", {"what": "w1"}), speaks_again, reply("w8", complete=True), Done()],
                  [reply("w9", complete=True), Done()]])
    h.model.default = lambda ids: next(calls)
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(600)
    h.at(_close(h, ["w5", "w6"], spoke["t"])).pump()
    h.settle(6000)
    assert _acts(h) == ["agenda_add"] and "conv_run/superseded" not in h.tel.labels()
    first = h.model.calls[0].key
    assert len(h.model.calls) == 2 and first not in h.model.calls[1].key.split("+"), "the old batch was run again"


def test_a_run_that_acted_acts_no_more_once_he_has_said_something_it_has_not_read(store):
    """Two acts in one answer, and between them he says a whole sentence («not the second one», for all it knows): the
    first stands, the second is held — his words are the next batch's to read."""
    h = Harness(store)

    def says_a_sentence():
        t = h.clock.mono + 50
        _open(h, t)
        _words(h, ["w5"], t, t + 300)
        h.at(_close(h, ["w5", "w6"], t))

    calls = iter([[ToolCall("a1", "agenda_add", {"what": "w1"}), says_a_sentence,
                   ToolCall("a2", "delete_all", {"what": "w2"}), reply("w8", complete=True), Done()],
                  [reply("w9", complete=True), Done()]])
    h.model.default = lambda ids: next(calls)
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(8000)
    assert _acts(h) == ["agenda_add"], "the second act went out over words of his nobody had read"
    held = [p.get("reason") for k, lab, p in h.tel.events if k == "conv_effect" and lab == "refused"]
    assert held == ["person_speaking"]


def test_an_act_held_by_his_words_tells_the_model_it_was_held_never_refused_by_the_widget(store):
    """Cloud session of 2026-12-03: «mark them all done except the police one», the list was shown, he spoke on, and
    the three acts that followed came back `refused: person_speaking` with nothing beside the reason. The model tried
    again twice and then told him «the agenda refused the action» — the agenda had been asked nothing. The hold now
    says what it is: held, by words of his not read yet; not to be called again in this answer; never a widget's
    refusal. Disarm: drop `person_speaking` from `outbox.WHY` → the step carries the bare reason."""
    h = Harness(store)

    def says_a_sentence():
        t = h.clock.mono + 50
        _open(h, t)
        _words(h, ["w5"], t, t + 300)
        h.at(_close(h, ["w5", "w6"], t))

    calls = iter([[ToolCall("a1", "agenda_add", {"what": "w1"}), says_a_sentence,
                   ToolCall("a2", "delete_all", {"what": "w2"}), Done()],
                  [reply("w8", complete=True), Done()], [reply("w9", complete=True), Done()]])
    h.model.default = lambda ids: next(calls)
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(8000)
    told = [res for call in h.model.calls for c, res in call.prompt.steps if c.name == "delete_all"]
    assert told and told[0].status == "refused" and told[0].data["reason"] == "person_speaking"
    why = told[0].data.get("why", "")
    assert "HELD, not refused by the widget" in why and "Do not call this act again" in why, told[0].data


def test_the_tail_of_a_voice_that_closed_is_not_evidence_that_nothing_is_his(store):
    """The ear opens a voice at every close with his voice still up and throws it away at once when it was the tail
    (`no_voice`). That is no sign of a background: with him speaking on, the waiting reply is never said for it."""
    h = _ready_then_he_speaks(store, cfg=Config(not_his_ms=3000, intervention_max_ms=60_000))
    _talks(h, 1000)
    assert h.conv.waiting is not None
    h.conv._discarded(S.VoiceDiscarded("d1", "iv_tail", h.clock.mono, "no_voice"))
    _talks(h, 4000)
    assert h.mouth.orders == [] and h.conv.waiting.not_his == 0


# ── a stop that stops nothing ────────────────────────────────────────────────────────────────────────────────────────

class _Stops:
    async def stop(self, scope, endpoint):
        return 0


def test_a_stop_that_stops_nothing_ordered_again_is_silence(store):
    """«Be quiet» with nothing sounding: told once that nothing was running, the model orders the stop again. He asked
    for silence: the batch closes stopped, nothing said — never six refusals and «I lost that»."""
    h = Harness(store, grace=False)
    h.conv.stops = _Stops()
    h.model.default = lambda ids: [Command("stop_voice", {}), Done()]
    h.utter([(["w1"], 0)], terminal=True)
    h.settle(3000)
    cmds = [p.get("command") for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]
    assert cmds.count("stop_refused") == 1 and "max_steps" not in cmds
    assert [p.get("outcome") for k, lab, p in h.tel.events if k == "conv_run" and lab == "ended"] == ["stopped"]
    assert h.mouth.orders == [] and len(h.model.calls) == 2


def test_a_waiting_reply_never_goes_out_between_a_batch_leaving_the_inbox_and_its_run(store, monkeypatch):
    """The pump takes his new words out of the inbox and starts their run as a task; until that task takes its first
    step nothing is «pending» and no run is «current». A second pump (the timer's) landing in that gap said the
    waiting reply ahead of the words that were about to answer it (measured live, 2026-11-26)."""
    from conversation.manager import hold
    h = _ready_then_he_speaks(store, cfg=Config(intervention_max_ms=60_000))
    _talks(h, 1000)
    assert h.conv.waiting is not None
    monkeypatch.setattr(hold, "open_on", lambda conv, *eps: None)       # his voice closed
    h.at(h.clock.mono + 10_000)
    assert hold.due(h.conv, h.clock.now_ms()) == "voice"
    h.conv._run_task = object()                                         # a batch dequeued, its run not started yet
    assert hold.due(h.conv, h.clock.now_ms()) is None
