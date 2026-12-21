"""Half a thought is not answered (node 13.35, v3.1 §1.6 ter).

The provider says whether it closed its transcript with a sentence end (`terminal`, from the language pack's marks —
the package only sees the boolean). After a close with NO mark he goes on most of the time: the batch is not eligible
for `nonterminal_start_ms`; an end nobody knows (no final at the cap, a stalled stream: `terminal` None) waits alike
(`E.may_go_on`); only after a close with a mark does the run start at once. A READY reply goes out
`complete_grace_ms` after the close of the batch's last voice entry whatever the marks or the model read of his thought
(INI-080 change 1); if his words come back within the grace on a device that contributed to the batch, the batch
waits for them and both travel in one prompt; a text has no grace. A provider's eager hint decides nothing.

The publication hold looks at EVERY device that contributed an entry (P3 seed 60): he resumes on the device that is
not the last entry's, and nothing is said; a device that contributed nothing does not hold.

The model may say, with a `no_reply`, that something is missing (`complete: false`, §1.6 quater): that silent close
waits `incomplete_grace_ms` for his rest and closes silent only then. A reply is never held by the field.

A voice never stops anything by itself: what he says while a run is in course is an entry that substitutes it, and the
model decides. A voice that cut our line and ended with no word resumes that line once, from the last word heard —
unless an entry with words came first, or the line was stopped by us.
"""
from __future__ import annotations

import pytest

from conversation.config import Config
from conversation.ear import signals as S
from conversation.mouth import SayEnded
from conversation.ports import Command, Done
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness


def _run_clock(h: Harness, until: int, step: int = 100) -> None:
    """Time passes on the live timer: a pump every `step`."""
    t = h.clock.mono
    while t < until:
        t = min(until, t + step)
        h.at(t).pump()


def _say_times(h: Harness) -> list[int]:
    return [p["t_ms"] for k, lab, p in h.tel.events if k == "conv_mouth" and lab == "say"]


def _started(h: Harness) -> list[int]:
    return [p["t_ms"] for k, lab, p in h.tel.events if k == "conv_run" and lab == "started"]


@pytest.mark.parametrize("back_ms", [500, 900])
def test_after_a_close_with_no_mark_he_goes_on_and_nothing_is_said(store, back_ms):
    h = Harness(store, grace=True)
    closed = h.utter([(["w1", "w2"], 0)], terminal=False)
    _run_clock(h, closed + back_ms)
    if back_ms < h.conv.cfg.nonterminal_start_ms:
        assert not _started(h), "a run started inside the no-mark wait"
    h.utter([(["w3", "w4"], 0)], terminal=True, at=closed + back_ms)
    _run_clock(h, h.clock.mono + 4000)
    assert len(h.mouth.orders) == 1
    said = h.model.calls[-1].prompt.input
    assert "«w1 w2»" in said and "«w3 w4»" in said
    assert _say_times(h)[0] >= closed + back_ms


def test_after_a_close_with_no_mark_and_back_at_three_seconds_the_answer_went_at_its_start(store):
    h = Harness(store, grace=True)
    closed = h.utter([(["w1"], 0)], terminal=False)
    _run_clock(h, closed + 3000)
    start = h.conv.cfg.nonterminal_start_ms                                # the mark decides the start, never the wait
    assert _say_times(h) and abs(_say_times(h)[0] - (closed + start)) <= 100
    h.utter([(["w2"], 0)], terminal=True, at=closed + 3000)
    _run_clock(h, h.clock.mono + 4000)
    assert len(h.mouth.orders) == 2 and "«w2»" in h.model.calls[-1].prompt.input


@pytest.mark.parametrize("terminal", [False, True, None])
def test_with_nobody_going_on_the_answer_goes_at_its_grace_once(store, terminal):
    h = Harness(store, grace=True)
    closed = h.utter([(["w1"], 0)], terminal=terminal)
    _run_clock(h, closed + 9000)
    said = _say_times(h)
    when = max(h.conv.cfg.complete_grace_ms, h.conv.cfg.nonterminal_start_ms if terminal is not True else 0)
    assert len(said) == 1 and abs(said[0] - (closed + when)) <= 100


@pytest.mark.parametrize("terminal", [False, None])
def test_a_piece_he_may_go_on_from_is_not_eligible_before_its_wait(store, terminal):
    """The one predicate (`E.may_go_on`): no mark and an end nobody knows wait alike; a mark runs at once. Disarm:
    `terminal is False` in the inbox → the unknown end starts at once → red."""
    h = Harness(store, grace=True)
    closed = h.utter([(["w1"], 0)], terminal=terminal)
    _run_clock(h, closed + h.conv.cfg.nonterminal_start_ms - 200)
    assert not _started(h), "a run started before the wait of a piece he may go on from"


def _cut_at_the_cap(h: Harness, toks: list[str], at: int) -> int:
    """His voice, words and no final from the provider: the ear closes it INCOMPLETE, with an end nobody knows
    (`terminal` None) — the shape of T15 («Mientras tanto, recuérdame…»)."""
    t = at + 10
    h.hear(S.VadEdge("d1", "rise", t), S.WordSpan("d1", 900 + t, 1, False, h.words(toks, t), (t, t + 300)),
           S.Watermark("d1", t + 320), S.VadEdge("d1", "fall", t + 320))
    _run_clock(h, t + 320 + h.conv.cfg.close_cap_ms + 200)
    closes = [p["t_ms"] for k, lab, p in h.tel.events if k == "conv_ear" and lab == "incomplete"]
    assert closes, "the ear did not close the piece incomplete"
    return closes[-1]


def test_a_piece_cut_at_the_cap_and_his_next_question_are_answered_once_together(store):
    """T15/16: the piece whose end nobody knows waits; his next words come inside the wait, and ONE answer carries the
    whole thought — nothing was said to the first half."""
    h = Harness(store, grace=True)
    closed = _cut_at_the_cap(h, ["w1", "w2"], 0)
    assert not _started(h)
    h.utter([(["w3", "w4"], 0)], terminal=True, at=closed + h.conv.cfg.nonterminal_start_ms // 2)
    _run_clock(h, h.clock.mono + 6000)
    assert len(h.mouth.orders) == 1 and len(h.model.calls) == 1
    said = h.model.calls[-1].prompt.input
    assert "«w1 w2»" in said and "«w3 w4»" in said


def test_a_piece_cut_at_the_cap_and_his_question_after_the_wait_supersede_the_first_answer(store):
    """He goes on past the wait, while the first half's run thinks: that run, with nothing claimed, is superseded; its
    batch goes back and the next run reads both pieces — the first answer is never said."""
    h = Harness(store, grace=True)
    went: list = []

    def he_goes_on():
        if not went:
            went.append(1)
            h.utter([(["w3", "w4"], 0)], terminal=True, at=h.clock.mono + 10)

    h.model.script["iv_000001"] = [[he_goes_on, reply("w9"), Done()]]
    _cut_at_the_cap(h, ["w1", "w2"], 0)
    _run_clock(h, h.clock.mono + h.conv.cfg.nonterminal_start_ms + 200)
    _run_clock(h, h.clock.mono + 6000)
    assert went and len(h.mouth.orders) == 1 and len(h.model.calls) == 2        # the first run's reply never went out
    assert "«w3 w4»" not in h.model.calls[0].prompt.input
    said = h.model.calls[-1].prompt.input
    assert "«w1 w2»" in said and "«w3 w4»" in said


def test_an_end_the_body_brought_with_no_mark_waits(store):
    """The door, not the kit: an end fact with no `terminal` (or with no text) crosses `ear_in` as unknown and the
    piece waits like half a sentence."""
    from nucleo.conversation_host import ear_in
    h = Harness(store, grace=True)
    t = 10
    ws = h.words(["w1"], t)
    h.hear(S.VadEdge("d1", "rise", t), S.WordSpan("d1", 1, 1, True, ws, (t, ws[-1][2])), *h.beats(t, ws[-1][2] + 300),
           S.VadEdge("d1", "fall", ws[-1][2] + 10))
    h.hear(*ear_in.signals({"t": "eot", "stream": "d1", "kind": "end", "prob": .9, "t_ms": ws[-1][2] + 300}))
    closed = ws[-1][2] + 300
    _run_clock(h, closed + h.conv.cfg.nonterminal_start_ms - 200)
    assert not _started(h)
    _run_clock(h, closed + 4000)
    assert len(_started(h)) == 1 and len(h.mouth.orders) == 1


def test_a_stop_said_over_our_line_and_cut_with_no_end_cuts_the_line_at_his_words_and_is_read_after_the_wait(store):
    """No word of his is read to stop (plan v3.2 §3): what stops our voice is his own words at the device's tap
    (`ear_tap` barge, before the ear), whatever the inbox waits; the model reads «w_stop» once, after the wait."""
    from conversation.mouth import SayEnded
    from voice.engine.pipeline import ear_tap
    from tests.conversation.unit.test_a_wordless_barge_in_gives_the_line_back import _speaking
    tap, cuts = ear_tap.Tap("d1", lambda f: None), []
    tap.on_barge, tap.min_barge_ms, tap.line = (lambda: cuts.append(1)), 500, "w1 w2 w3 w4"
    tap.playback(True, now_ms=0)
    tap.heard = ("w_stop",)
    for t in range(1000, 1000 + ear_tap.WORDLESS_BARGE_MS + 300, 30):
        tap.edges.frame(True, t)
    assert cuts, "his own words did not cut our line at the tap"
    h = Harness(store)
    sid = _speaking(h)
    h.conv.ack(SayEnded(sid, "cut", 3, 700, "d1", "agent_estimate"))     # the tap's cut, acked
    closed = _cut_at_the_cap(h, ["w_stop"], 700)
    assert len(_started(h)) == 1                                          # only our line's run so far
    _run_clock(h, closed + h.conv.cfg.nonterminal_start_ms + 2000)
    assert len(_started(h)) == 2 and "«w_stop»" in h.model.calls[-1].prompt.input


def test_a_short_order_with_its_mark_is_run_at_once(store):
    """«para.»: a piece closed with its mark never waits — the order is read at once."""
    h = Harness(store, grace=True)
    closed = h.utter([(["w1"], 0)], terminal=True)
    assert _started(h) and _started(h)[0] - closed <= 50


def test_with_a_zero_grace_the_answer_goes_at_once(store):
    h = Harness(store, config=Config(complete_grace_ms=0), grace=True)
    closed = h.utter([(["w1"], 0)], terminal=True)
    assert _say_times(h) and _say_times(h)[0] - closed <= 50


def test_after_a_close_with_a_mark_and_back_within_the_grace_nothing_is_said(store):
    h = Harness(store, grace=True)
    closed = h.utter([(["w1"], 0)], terminal=True)
    assert _started(h) and _started(h)[0] - closed <= 50                # it starts at once
    _run_clock(h, closed + 700)
    h.utter([(["w2"], 0)], terminal=True, at=closed + 700)
    _run_clock(h, h.clock.mono + 4000)
    assert len(h.mouth.orders) == 1 and "«w1»" in h.model.calls[-1].prompt.input
    assert "«w2»" in h.model.calls[-1].prompt.input


def test_an_eager_hint_decides_nothing(store):
    h = Harness(store, grace=True)
    t = 10
    h.hear(S.VadEdge("d1", "rise", t))
    ws = h.words(["w1", "w2"], t)
    h.hear(S.WordSpan("d1", 1, 1, False, ws, (t, ws[-1][2])), h.beats(ws[-1][2], ws[-1][2] + 200),
           S.EotHint("d1", "flux", "eager", .6, ws[-1][2] + 200))
    _run_clock(h, ws[-1][2] + 900)
    assert not h.model.calls and not h.mouth.orders and h.conv.ear.open_ids()


def test_a_text_has_no_grace(store):
    h = Harness(store, grace=True)
    h.typed("w1", 100)
    _run_clock(h, 600)
    assert _say_times(h) and _say_times(h)[0] <= 100 + h.conv.cfg.collect_ms + 100


def test_a_monologue_of_pieces_with_no_mark_is_answered_once_after_its_last_piece(store):
    h = Harness(store, grace=True)
    t = 0
    for i in range(12):
        t = h.utter([([f"w{i}"], 0)], terminal=i == 11, at=t + 900)
        _run_clock(h, t + 900)
    _run_clock(h, t + 6000)
    assert len(h.mouth.orders) == 1 and _say_times(h)[0] >= t
    assert all(f"«w{i}»" in h.model.calls[-1].prompt.input for i in range(12))


def test_he_goes_on_on_the_other_device_that_contributed_and_nothing_is_said(store):
    """P3 seed 60 as a fixed case: two voices close at the same instant on two devices; he goes on on the one that is
    not the batch's «last» entry — the hold looks at every device that contributed, so nothing is said and the next
    batch carries the three entries. Its mirror: a device that contributed nothing does not hold."""
    h = Harness(store, grace=False)
    h.conv.device("d2", voice_live=True, speaker_open=True)
    h.live = False
    h.utter([(["w1"], 0)], ep="d1", at=0)
    h.utter([(["w2"], 0)], ep="d2", at=0)
    once: list = []

    def he_goes_on_on_d1():                                  # d2 is the «last» entry (the tie goes to it)
        if not once:
            once.append(1)
            h.utter([(["w3"], 0)], ep="d1", at=h.clock.mono + 10)

    h.model.script["iv_000001"] = [[he_goes_on_on_d1, reply("w9"), Done()]]
    h.pump()
    assert len(h.mouth.orders) == 1 and "conv_run/held" in h.tel.labels()
    assert all(f"«{w}»" in h.model.calls[-1].prompt.input for w in ("w1", "w2", "w3"))


def test_a_device_that_contributed_nothing_does_not_hold(store):
    h = Harness(store, grace=False)
    h.conv.device("d3", voice_live=True, speaker_open=True)
    once: list = []

    def elsewhere():
        if once:
            return
        once.append(1)
        h.hear(S.VadEdge("d3", "rise", h.clock.mono + 10))

    h.model.script["iv_000001"] = [[elsewhere, reply("w9"), Done()]]
    h.utter([(["w1"], 0)], ep="d1")
    assert [o.text for o in h.mouth.orders] == ["w9"] and "conv_run/held" not in h.tel.labels()


def test_a_voice_never_stops_anything_by_itself_the_model_decides(store):
    """His words during a run are an entry that substitutes it — no control, no cancel; if the model reads them as a
    stop, it answers nothing, and the request ends silent with its reason."""
    h = Harness(store)
    went: list = []

    def he_speaks():
        if went:
            return
        went.append(1)
        h.utter([(["w8"], 0)], at=h.clock.mono + 10)

    h.model.default = lambda ids: ([he_speaks, reply("w9"), Done()] if len(ids) == 1     # the model reads his words:
                                   else [Command("no_reply", {"reason": "w_stop"}), Done()])   # «stop», it says nothing
    h.utter([(["w1"], 0)])
    assert not h.mouth.orders and not h.mouth.calls                       # no stop order reached our mouth
    assert not [lab for k, lab, p in h.tel.events if k == "conv_inbox" and p.get("kind") == "user.control"]
    assert [lab for lab, _ in h.closes()] == ["silent", "silent"]


LINE = "w1 w2. w3 w4. w5 w6."
REST = "w4. w5 w6."           # from the last whole word heard: one heard number for every reader


def _cut_line(h: Harness, heard: int) -> str:
    h.mouth.ack = None
    h.model.default = lambda ids: [reply(LINE), Done()]
    h.typed("w0", 100, ep="d1")
    h.at(600).pump()
    sid = h.mouth.orders[-1].say_id
    h.hear(S.VadEdge("d1", "rise", 700))                                 # his voice cuts our line
    h.conv.ack(SayEnded(sid, "cut", heard, 720, "d1", "agent_estimate"))
    return sid


def test_a_barge_in_with_no_word_resumes_the_cut_line_once_from_the_last_sentence_heard(store):
    h = Harness(store)
    _cut_line(h, heard=9)                                                  # «w1 w2. w3» heard: back to «w1 w2.»
    h.hear(S.VadEdge("d1", "fall", 800), S.Tick(800 + h.conv.cfg.close_cap_ms))   # a breath: no word, discarded
    h.at(3400).pump()
    assert [o.text for o in h.mouth.orders][-1] == REST and "voice" in h.mouth.orders[-1].channels
    h.at(5000).pump()
    assert len(h.mouth.orders) == 2                                        # once


def test_an_entry_with_words_first_and_no_resume(store):
    h = Harness(store)
    _cut_line(h, heard=9)
    h.mouth.ack = h.conv.ack                                               # his text is answered, and that line ends
    h.typed("w7", 750, ep="d2")
    h.hear(S.VadEdge("d1", "fall", 800), S.Tick(800 + h.conv.cfg.close_cap_ms))
    h.at(4000).pump()
    assert REST not in [o.text for o in h.mouth.orders]


def test_a_line_we_stopped_or_a_breath_too_late_is_not_resumed(store):
    h = Harness(store)
    _cut_line(h, heard=9)
    late = 720 + h.conv.cfg.resume_cut_within_ms                          # the breath ends past the window
    h.hear(S.VadEdge("d1", "fall", late - h.conv.cfg.close_cap_ms + 10), S.Tick(late + 20))
    h.at(late + 500).pump()
    assert REST not in [o.text for o in h.mouth.orders]


def test_a_line_we_stopped_is_never_resumed(store):
    from conversation.types import ControlOp
    from tests.conversation.unit.inboxkit import control
    h = Harness(store)
    h.mouth.ack = None
    h.model.default = lambda ids: [reply(LINE), Done()]
    h.typed("w0", 100, ep="d1")
    h.at(600).pump()
    sid = h.mouth.orders[-1].say_id
    h.hear(S.VadEdge("d1", "rise", 700))
    h.conv.give(control(ControlOp.STOP, 705, "k-stop", endpoint="d1"))   # the button: our stop, not his voice
    h.conv.ack(SayEnded(sid, "cut", 9, 720, "d1", "agent_estimate"))
    h.hear(S.VadEdge("d1", "fall", 800), S.Tick(800 + h.conv.cfg.close_cap_ms))
    h.at(4000).pump()
    assert REST not in [o.text for o in h.mouth.orders]


def test_with_two_voice_entries_the_latest_close_rules(store):
    """A piece with no mark then one with a mark half a second later: the batch publishes `complete_grace_ms` after
    the LAST close, never after the first."""
    h = Harness(store, grace=True)
    first = h.utter([(["w1"], 0)], terminal=False)
    h.utter([(["w2"], 0)], terminal=True, at=first + 500)
    _run_clock(h, first + 9000)
    said = _say_times(h)
    assert len(said) == 1 and said[0] >= first + 500 + h.conv.cfg.complete_grace_ms
    assert "«w1»" in h.model.calls[-1].prompt.input and "«w2»" in h.model.calls[-1].prompt.input


def test_an_entry_answered_since_the_cut_and_no_resume(store):
    """His words on another device after the cut were answered: the old line does not come back after that."""
    h = Harness(store)
    h.conv.device("d2", voice_live=True, speaker_open=True)
    _cut_line(h, heard=9)
    h.mouth.ack = h.conv.ack
    h.utter([(["w7"], 0)], ep="d2", at=900)
    h.hear(S.VadEdge("d1", "fall", 800), S.Tick(800 + h.conv.cfg.close_cap_ms))
    h.at(4000).pump()
    assert REST not in [o.text for o in h.mouth.orders]


def test_an_entry_that_comes_before_the_resume_is_said_cancels_it(store):
    h = Harness(store)
    _cut_line(h, heard=9)
    h.mouth.ack = h.conv.ack
    h.live = False                                                          # the breath is noted, nothing runs yet
    h.hear(S.VadEdge("d1", "fall", 800), S.Tick(800 + h.conv.cfg.close_cap_ms))
    h.typed("w7", 3400, ep="d2")                                            # …and his text comes first
    h.at(4000).pump()
    h.at(5000).pump()
    assert REST not in [o.text for o in h.mouth.orders]


def _parked(h: Harness) -> bool:
    return h.conv.current is not None and h.conv.current.parked is not None


def test_a_stop_during_the_grace_cancels_the_reply_waiting_for_it(store):
    from conversation.types import ControlOp
    from tests.conversation.unit.inboxkit import control
    h = Harness(store)
    closed = h.utter([(["w1"], 0)], terminal=True)
    assert _parked(h)
    h.conv.give(control(ControlOp.STOP, closed + 1000, "k-stop", endpoint="d1"))
    _run_clock(h, closed + 8000)
    assert not h.mouth.orders and [(lab, p["reason"]) for lab, p in h.closes()] == [("silent", "stopped")]


def test_a_text_during_the_grace_supersedes_the_reply_waiting_for_it(store):
    h = Harness(store)
    closed = h.utter([(["w1"], 0)], terminal=True)
    assert _parked(h)
    h.typed("w2", closed + 1000)
    _run_clock(h, closed + 9000)
    assert len(h.mouth.orders) == 1                                       # one answer, to both
    assert "«w1»" in h.model.calls[-1].prompt.input and "«w2»" in h.model.calls[-1].prompt.input


def test_the_pulse_never_touches_a_reply_still_waiting_and_it_is_said_at_its_grace(store):
    """A reply parked for its grace is no silence of the model (INI-103-T2): past `liveness_ms` the sweep and the pulse
    leave it, and it goes out once at its grace — never closed `stalled`, never given back."""
    h = Harness(store, config=Config(complete_grace_ms=8000, liveness_ms=5000))
    closed = h.utter([(["w1"], 0)], terminal=True)
    assert _parked(h)
    h.at(closed + 5500)
    h.conv.sweep()                                                         # the sweep, on its own timer
    h.conv.revive()                                                        # …and the pulse
    assert _parked(h) and h.conv.current.interrupt is None
    _run_clock(h, closed + 9000)
    assert [lab for lab, _ in h.closes()] == ["answered"]
    assert [o.text for o in h.mouth.orders] == ["ok iv_000001"] and len(h.model.calls) == 1


def test_a_line_owed_waits_while_a_reply_waits_for_its_grace(store):
    h = Harness(store)
    closed = h.utter([(["w1"], 0)], terminal=True)
    h.owed.add("n1", "w5")
    _run_clock(h, closed + 500)
    assert not h.mouth.orders                                             # neither the reply nor the line owed yet
    _run_clock(h, closed + 4000)
    assert [o.text for o in h.mouth.orders] == ["ok iv_000001", "w5"]


def test_a_noise_that_keeps_rising_resumes_the_line_once_and_never_its_resumption(store):
    """Review TC-2: a fan or an echo leak rises again and again with no word: the first wordless rise resumes the cut
    line; the resumption, cut in its turn, is never resumed — the rest is said once, not once per cycle."""
    h = Harness(store, grace=False)
    _cut_line(h, heard=9)
    t = 800
    for _ in range(5):
        h.hear(S.VadEdge("d1", "fall", t), S.Tick(t + h.conv.cfg.close_cap_ms))
        t += h.conv.cfg.close_cap_ms + 100
        h.at(t).pump()
        h.hear(S.VadEdge("d1", "rise", t + 50))
        h.conv.ack(SayEnded(h.mouth.orders[-1].say_id, "cut", 0, t + 60, "d1", "agent_estimate"))
        t += 100
    assert [o.text for o in h.mouth.orders].count(REST) == 1


# ── §1.6 quater: the model's own reading sets the grace ─────────────────────────────────────────────────────────

def _reads(h: Harness, **field) -> None:
    h.model.default = lambda ids: [reply("ok " + "+".join(ids), **field), Done()]


@pytest.mark.parametrize("complete", [True, False, None, "yes", 1])
def test_a_reply_goes_out_at_its_short_grace_whatever_the_model_read_of_the_thought(store, complete):
    """INI-080 change 1: the field never decides when a reply speaks. Disarm: the old branch (`incomplete_grace_ms` for
    a reply read as incomplete) → the reply waits 6 s → red."""
    h = Harness(store, grace=True)
    _reads(h, **({} if complete is None else {"complete": complete}))
    closed = h.utter([(["w1"], 0)], terminal=True)
    _run_clock(h, closed + 9000)
    said = _say_times(h)
    assert len(said) == 1 and abs(said[0] - (closed + h.conv.cfg.complete_grace_ms)) <= 100, said


def test_a_no_reply_read_as_incomplete_and_back_at_four_seconds_nothing_is_said_and_both_travel(store):
    h = Harness(store, grace=True)
    _silent_incomplete(h)
    closed = h.utter([(["w1"], 0)], terminal=True)
    _run_clock(h, closed + 4000)
    assert not h.mouth.orders
    _reads(h, complete=True)
    h.utter([(["w2"], 0)], terminal=True, at=closed + 4000)
    _run_clock(h, h.clock.mono + 4000)
    assert len(h.mouth.orders) == 1
    assert "«w1»" in h.model.calls[-1].prompt.input and "«w2»" in h.model.calls[-1].prompt.input


@pytest.mark.parametrize("complete", [True, False])
def test_on_a_text_the_field_changes_nothing(store, complete):
    h = Harness(store, grace=True)
    _reads(h, complete=complete)
    h.typed("w1", 100)
    _run_clock(h, 600)
    assert _say_times(h) and _say_times(h)[0] <= 100 + h.conv.cfg.collect_ms + 100


def _silent_closes(h: Harness) -> list[int]:
    return [p["t_ms"] for k, lab, p in h.tel.events if k == "conv_close" and lab == "silent"]


def _silent_incomplete(h: Harness) -> None:
    h.model.default = lambda ids: [Command("no_reply", {"reason": "w0", "complete": False}), Done()]


def test_no_reply_read_as_incomplete_closes_silent_at_its_grace(store):
    h = Harness(store, grace=True)
    _silent_incomplete(h)
    closed = h.utter([(["w1"], 0)], terminal=True)
    _run_clock(h, closed + 2000)
    assert not _silent_closes(h)                                          # not yet: he may go on
    _run_clock(h, closed + 9000)
    assert len(_silent_closes(h)) == 1 and abs(_silent_closes(h)[0] - (closed + h.conv.cfg.incomplete_grace_ms)) <= 100


def test_no_reply_read_as_incomplete_and_he_goes_on_closes_nothing_and_both_travel(store):
    h = Harness(store, grace=True)
    _silent_incomplete(h)
    closed = h.utter([(["w1"], 0)], terminal=True)
    _run_clock(h, closed + 3000)
    _reads(h, complete=True)
    h.utter([(["w2"], 0)], terminal=True, at=closed + 3000)
    _run_clock(h, h.clock.mono + 4000)
    assert not _silent_closes(h) and len(h.mouth.orders) == 1
    assert "«w1»" in h.model.calls[-1].prompt.input and "«w2»" in h.model.calls[-1].prompt.input


# ── the review of A9: a long thought, the silent close's look, the order of the graces ──────────────────────────────

def test_a_long_thought_in_pieces_is_answered_once_and_never_stalls(store):
    """Ten pieces with no mark, 4 s apart, read as incomplete: 40 s in all, past `liveness_ms`. Nothing closes a
    request by its age, so waiting for him is never stalling."""
    h = Harness(store, grace=True)
    _silent_incomplete(h)
    t = 10
    for i in range(10):
        if i == 9:
            _reads(h, complete=True)                                      # the last piece: it has what it needs
        t = h.utter([([f"w{i}a", f"w{i}b"], 0)], terminal=False, at=t) + 4000
        _run_clock(h, t)
    _run_clock(h, h.clock.mono + 12_000)
    labels = [lab for k, lab, p in h.tel.events if k == "conv_close"]
    assert labels == ["answered"] * 10 and len(h.mouth.orders) == 1
    assert all(f"«w{i}a w{i}b»" in h.model.calls[-1].prompt.input for i in range(10))


def test_waiting_for_his_pieces_is_never_revived_by_the_pulse(store):
    """A silence shorter than the grace, to see that it never fires: the pulse beats through his pieces and the silent
    close waiting for his rest, and revives nothing — it closes silent at its grace (INI-103-T2)."""
    h = Harness(store, config=Config(liveness_ms=5000), grace=True)
    _silent_incomplete(h)                                              # the close waits 6 s: longer than the silence
    t = 10
    for i in range(3):
        t = h.utter([([f"w{i}"], 0)], terminal=False, at=t) + 3000
        _run_clock(h, t)
        h.conv.revive()
    last = t - 3000
    for beat in range(last, last + 9000, 1000):
        _run_clock(h, beat)
        h.conv.revive()
    assert "conv_close/stalled" not in h.tel.labels() and "conv_run/revived" not in h.tel.labels()
    assert "revive" not in [p.get("command") for k, lab, p in h.tel.events if k == "conv_run"]
    assert set(lab for lab, _ in h.closes()) == {"silent"} and h.mouth.orders == []


@pytest.mark.parametrize("order", ["no_reply", "reply"])
def test_a_silent_close_waiting_for_its_grace_looks_for_his_voice_as_a_reply_does(store, order):
    """His voice opened in the ear with no onset reaching the manager, still open at the end of the grace: a silent
    close holds for it exactly as a reply holds right before sealing."""
    h = Harness(store, grace=True)
    cmd = (Command("no_reply", {"reason": "w0", "complete": False}) if order == "no_reply"
           else reply("w5", complete=False))
    h.model.default = lambda ids: [cmd, Done()]
    closed = h.utter([(["w1"], 0)], terminal=True)
    _run_clock(h, closed + (3000 if order == "no_reply" else 300))     # inside the grace of each
    t0 = h.clock.mono + 10
    h.conv.ear.feed(S.VadEdge("d1", "rise", t0))                      # straight into the ear: no onset
    for i in range(1, 8):
        t = t0 + 500 * i
        h.conv.ear.feed(S.WordSpan("d1", 50, i, False, h.words(["w2"] * i, t0), (t0, t)))
        _run_clock(h, t)
    assert not [lab for k, lab, p in h.tel.events if k == "conv_close"] and not h.mouth.orders
    assert any(k == "conv_run" and lab == "held" and p.get("waits_for") not in (None, "grace")
               for k, lab, p in h.tel.events)


def test_the_graces_bound_each_other_in_one_order():
    assert Config().misordered() == []
    assert Config(complete_grace_ms=7000).misordered() == ["complete_grace_ms > incomplete_grace_ms"]
    assert Config(incomplete_grace_ms=9000).misordered() == ["incomplete_grace_ms > resume_hold_max_ms"]
