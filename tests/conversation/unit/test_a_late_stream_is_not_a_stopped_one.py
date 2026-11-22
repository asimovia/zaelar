"""A late stream is not a stopped one (node 13.4, adapter doc A6).

Measured on his live session over a line with 20 % packet loss: the provider's watermark ran 4-13 s behind the wall
clock while its messages kept arriving, and the stall rule — the watermark's AUDIO time against the ear's clock —
ended every intervention «stalled» about 1 s after it opened: one word per line in the chat. A stream beats when a
message ARRIVES. While his voice is up the ear never ends it by stall (the voice process says a provider that stopped,
as a gap); with his voice fallen it is stalled once no message arrived for `stall_ms`, the same bound the voice
process measures on the same messages.

Not covered here, on purpose: with his voice up and no end from the provider, the cap still counts from the last word
that ARRIVED, so an arrival gap past `close_cap_ms` with an interim pending ends the intervention `no_final` (the
boundary is pinned below).
"""
from __future__ import annotations

import pytest

from conversation.config import Config
from conversation.ear import signals as S
from tests.conversation.unit.earkit import D, INCOMPLETE, OPEN, feed, span, states, words

LAG = 4000                       # the provider's watermark this far behind the wall clock, growing (his session: 1-13 s)


def _lagging_monologue(ear, *, until: int, step: int = 1000, pauses: bool = False):
    """His voice up from 0; every `step` ms of wall time the provider delivers the next word of ONE turn as an interim,
    covering audio `LAG` ms (and more, growing) behind, with watermarks in between and the sweep's ticks. With `pauses`
    his voice falls and rises again between phrases (the ear's edges see a 250 ms breath), as it does in speech."""
    out = feed(ear, S.VadEdge(D, "rise", 0))
    toks: list[str] = []
    for n, now in enumerate(range(step, until + 1, step), start=1):
        toks.append(f"w{n:04d}")
        audio = max(0, now - LAG - 200 * n)                            # the lag grows, as it did
        ws = tuple((tok, audio - 50 * (len(toks) - i), audio - 50 * (len(toks) - i) + 40, 1.0)
                   for i, tok in enumerate(toks))
        for tick in range(now - step + 100, now, 100):
            out += feed(ear, S.Tick(tick))
            if pauses and tick == now - 500:
                out += feed(ear, S.VadEdge(D, "fall", tick - 250), S.VadEdge(D, "rise", tick))
        out += feed(ear, S.Tick(now), span(1, n, False, ws), S.Watermark(D, audio))
    return out, toks


@pytest.mark.parametrize("pauses", [False, True], ids=["voice_up", "breaths_between_phrases"])
def test_his_voice_on_a_late_stream_stays_one_intervention(ear, telemetry, pauses):
    """The 14:09 replay: 20 s of his voice, words arriving every second, the watermark 4 s behind and growing."""
    out, toks = _lagging_monologue(ear, until=20_000, pauses=pauses)
    seen = states(out)
    assert [s for s, _iv in seen] == [OPEN], seen                       # one intervention, still open
    assert not [p for _k, lab, p in telemetry.events if lab == "incomplete"]
    assert ear.open_ids() == {seen[0][1]}


def test_the_message_that_proves_the_stream_alive_is_its_beat(ear):
    """His voice fallen, no tick for longer than `stall_ms`, then a message: it is judged as the beat it is."""
    cfg = Config()
    feed(ear, S.VadEdge(D, "rise", 0), span(1, 1, False, words("w1", "w2")), S.Watermark(D, 400),
         S.VadEdge(D, "fall", 400))
    late = 400 + cfg.stall_ms + 1
    out = feed(ear, S.WordSpan(D, 1, 2, False, words("w1", "w2", "w3"), (late - 600, late)))
    assert INCOMPLETE not in [s for s, _iv in states(out)] and ear.open_ids()


def test_with_his_voice_fallen_a_silent_stream_is_stalled_at_its_bound(ear, telemetry):
    cfg = Config()
    feed(ear, S.VadEdge(D, "rise", 0), span(1, 1, False, words("w1", "w2")), S.Watermark(D, 400),
         S.VadEdge(D, "fall", 400))
    assert not states(feed(ear, S.Tick(400 + cfg.stall_ms - 1)))
    out = feed(ear, S.Tick(400 + cfg.stall_ms))
    assert [s for s, _iv in states(out)] == [INCOMPLETE] and out[0].body.reason == "stalled"


def test_with_his_voice_up_a_stopped_provider_is_the_voice_processs_gap(ear, telemetry):
    """No stall under his voice: the gap the voice process declares ends it; without one, the cap from the last word
    that arrived is the bound (the boundary left uncovered: a 2.5 s arrival gap with an interim pending)."""
    cfg = Config()
    feed(ear, S.VadEdge(D, "rise", 0), span(1, 1, False, words("w1", "w2")), S.Watermark(D, 400))
    assert not states(feed(ear, S.Tick(400 + cfg.stall_ms + 300)))            # past the stall bound: still open
    out = feed(ear, S.LinkGap(D, 400 + cfg.stall_ms + 350))
    assert [s for s, _iv in states(out)] == [INCOMPLETE] and out[0].body.reason == "link_gap"


def test_with_his_voice_up_and_no_gap_the_cap_from_the_last_word_bounds_it(ear):
    cfg = Config()
    feed(ear, S.VadEdge(D, "rise", 0), span(1, 1, False, words("w1", "w2")), S.Watermark(D, 400))
    assert not states(feed(ear, S.Tick(380 + cfg.close_cap_ms - 1)))
    out = feed(ear, S.Tick(380 + cfg.close_cap_ms))
    assert [s for s, _iv in states(out)] == [INCOMPLETE] and out[0].body.reason == "no_final"


def test_the_ears_stall_bound_is_the_voice_processs():
    """One measure, one number: both count the provider's messages arriving."""
    from voice.engine.pipeline import ear_tap
    assert Config().stall_ms == ear_tap.PROVIDER_STALL_MS
