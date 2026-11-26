"""No time the ear is given lies in the future, and an old cut line is no line to stop (node 13.107).

Read from a recorded session. One provider message mapped its audio 36 s past its own arrival: the ear's clock jumped
with it, an intervention was cut as «too long» at its first word, every entry was sealed in the future, and each wait
that counts from a seal (the grace of a ready reply, the start of the next batch) froze until the wall clock caught up
— his next three orders waited 37 s. The stream's origin now moves back when a message would map past its arrival.

In the same session «cancel everything and close every screen» was taken as a stop that had cut a line of ours — one
his voice had cut minutes before — so a stop that ended nothing stood, and the order closed in silence. Only a line
cut within the window it could still be given back in counts.
"""
from __future__ import annotations

from conversation.mouth import SayEnded, SayStarted
from conversation.ports import Done
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness
from voice.engine.pipeline import ear_feed


def _msg(event, turn, words=(), end_s=0.0):
    return {"event": event, "turn_index": turn, "audio_window_start": 0.0, "audio_window_end": end_s,
            "words": [{"word": w, "start": a, "end": b, "confidence": 1.0} for w, a, b in words]}


def _times(facts: list[dict]) -> list[int]:
    out = []
    for f in facts:
        out += [f.get("through", 0), f.get("t_ms", 0), *(f.get("window") or ()), *(x for w in f.get("words") or () for x in w[1:3])]
    return out


def test_a_message_whose_audio_maps_past_its_arrival_moves_the_origin_back():
    clock, turns = ear_feed.StreamClock(), ear_feed.Turns()
    ear_feed.from_turninfo(_msg("StartOfTurn", 1, [("w1", 0.1, 0.3)], end_s=0.4), stream="d1", clock=clock,
                           turns=turns, now_ms=10_000)
    jump = ear_feed.from_turninfo(_msg("Update", 1, [("w1", 0.1, 0.3), ("w2", 36.0, 36.4)], end_s=36.6),
                                  stream="d1", clock=clock, turns=turns, now_ms=11_000)     # 36 s of audio in 1 s
    assert max(_times(jump)) <= 11_000
    after = ear_feed.from_turninfo(_msg("Update", 1, [("w3", 37.0, 37.2)], end_s=37.4), stream="d1", clock=clock,
                                   turns=turns, now_ms=11_900)
    assert max(_times(after)) <= 11_900 and after[-1]["through"] == 11_800     # the origin stays where it was moved


def test_a_stream_that_maps_behind_its_arrival_is_left_alone():
    clock, turns = ear_feed.StreamClock(), ear_feed.Turns()
    ear_feed.from_turninfo(_msg("StartOfTurn", 1, [("w1", 0.1, 0.3)], end_s=0.4), stream="d1", clock=clock,
                           turns=turns, now_ms=10_000)
    late = ear_feed.from_turninfo(_msg("Update", 1, end_s=1.0), stream="d1", clock=clock, turns=turns, now_ms=12_500)
    assert late[-1]["through"] == 10_600                 # latency is not a clock error: the audio time stands


def _cut_then_wait(store, wait_ms: int) -> bool:
    h = Harness(store, grace=False)
    h.model.default = lambda ids: [reply("w1 w2 w3 w4 w5 w6"), Done()]
    ack, h.mouth.ack = h.mouth.ack, None                  # the voice acknowledges by hand: his voice cuts the line
    h.utter([(["q1", "q2"], 0)])
    h.settle(2000)
    order = h.mouth.orders[-1]
    ack(SayStarted(order.say_id, h.clock.mono))
    ack(SayEnded(order.say_id, "cut", 3, h.clock.mono, "d1", "agent_estimate"))
    h.mouth.ack = ack
    h.at(h.clock.mono + wait_ms)
    return h.conv.speaker.stop(None, "stop", h.clock.mono)


def test_a_line_his_voice_just_cut_is_a_line_to_stop_and_an_old_one_is_not(store):
    assert _cut_then_wait(store, 500) is True
    assert _cut_then_wait(store, Harness(store, grace=False).conv.cfg.resume_cut_within_ms + 60_000) is False
