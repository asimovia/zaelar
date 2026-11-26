"""A voice with no word that the provider heard whole is said so, and — armed — stops holding the answer (node 13.195).

Right after his intervention closes the voice often rises again — a breath, its own tail, the room — and no word ever
comes. It is discarded only at the cap after its fall: one turn in four waited 2.7–4.5 s for it. When the provider's
watermark has passed its fall by `empty_margin_ms` with nothing in it, the ear says `heard_empty`, once. It discards
there only with `empty_discard` — off until that event has been measured against what such voices turned out to be.
A provider that lags changes nothing (the cap still bounds it); a voice still up, or one with a word, says nothing.

Disarm: `empty_margin_ms` beyond the cap → nothing is said and the discard waits for the cap.
"""
from __future__ import annotations

from conversation.config import Config
from conversation.ear import Ear
from conversation.ear import signals as S
from conversation.telemetry import Emitter
from conversation.types import Ids
from tests.conversation.unit.earkit import D, DISCARDED, beats, feed, span, states, words

RISE, FALL = 1000, 1700


def _ear(clock, telemetry, cfg: Config | None = None) -> Ear:
    return Ear("acct-test", cfg or Config(), Emitter(telemetry, clock, "acct-test"), Ids())


def _said(telemetry) -> list:
    return [e for e in telemetry.labels("conv_ear") if e == "conv_ear/heard_empty"]


def _when_discarded(ear: Ear, sigs: list) -> int | None:
    for s in sigs:
        if any(st == DISCARDED for st, _iv in states(feed(ear, s))):
            return getattr(s, "processed_through_ms", getattr(s, "t_ms", None))
    return None


def _empty_voice() -> list:
    return [S.VadEdge(D, "rise", RISE), *beats(RISE, FALL), S.VadEdge(D, "fall", FALL), *beats(FALL, FALL + 4000)]


def test_heard_whole_with_no_word_it_is_said_at_the_margin_and_discarded_when_armed(clock, telemetry):
    cfg = Config(empty_discard=True)
    at = _when_discarded(_ear(clock, telemetry, cfg), _empty_voice())
    assert at is not None and FALL + cfg.empty_margin_ms <= at <= FALL + cfg.empty_margin_ms + 240
    assert len(_said(telemetry)) == 1


def test_unarmed_it_is_said_once_and_the_cap_still_discards(clock, telemetry):
    cfg = Config()
    at = _when_discarded(_ear(clock, telemetry, cfg), _empty_voice())
    assert at is not None and at >= FALL + cfg.close_cap_ms
    assert len(_said(telemetry)) == 1


def test_a_provider_that_lags_leaves_it_to_the_cap(clock, telemetry):
    cfg = Config(empty_discard=True)
    ear = _ear(clock, telemetry, cfg)
    feed(ear, S.VadEdge(D, "rise", RISE), *beats(RISE, FALL - 100), S.VadEdge(D, "fall", FALL))
    assert not states(feed(ear, S.Tick(FALL + cfg.empty_margin_ms + 1000)))        # the watermark never passed the fall
    assert [st for st, _ in states(feed(ear, S.Tick(FALL + cfg.close_cap_ms + 10)))] == [DISCARDED]
    assert not _said(telemetry)


def test_a_voice_still_up_or_one_with_a_word_says_nothing(clock, telemetry):
    cfg = Config(empty_discard=True)
    feed(_ear(clock, telemetry, cfg), S.VadEdge(D, "rise", RISE), *beats(RISE, RISE + 2000))
    out = feed(_ear(clock, telemetry, cfg), S.VadEdge(D, "rise", RISE), span(1, 1, False, words("w1", t0=RISE + 100)),
               S.VadEdge(D, "fall", FALL), *beats(FALL, FALL + 1200))
    assert DISCARDED not in [st for st, _ in states(out)] and not _said(telemetry)


def test_disarmed_nothing_is_said_and_it_waits_for_the_cap(clock, telemetry):
    cfg = Config(empty_margin_ms=60_000, empty_discard=True)
    at = _when_discarded(_ear(clock, telemetry, cfg), _empty_voice())
    assert at is not None and at >= FALL + cfg.close_cap_ms and not _said(telemetry)
