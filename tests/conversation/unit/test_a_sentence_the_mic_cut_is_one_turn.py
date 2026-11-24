"""A sentence the mic cuts is one turn: while the device revives its capture the ear waits for it (node 13.187).

Putting headphones on mid-sentence takes the capture away for seconds (a headset gives its mic late). The provider
heard silence and ended his turn, the ear closed it, and what he said after the revive was a second turn — the first
half answered on its own, the second ending cut. Now the device says its capture stopped delivering (the tap's state,
`capture: paused`, re-sent on every heartbeat) and:
  · the voice process HOLDS only the provider's end of the turn in course (its final words and its mark go on, so the
    turn stays covered) and calls no silence of the provider a gap; a word after the revive drops the held end, and
    a held end no word followed goes when the capture is back, or at the bound;
  · the ear adds the capture's patience to every bound that waits for the provider (the cap AND the stall), counted
    from the instant it was said and never longer: the words after the revive land in the same open intervention.

The real order is the capture back FIRST, then his words: once back, both processes give his words a short grace
(`capture_back`) before a held end goes. A revive that republishes opens a new stream: the held end waits the same.

Disarms (seen red): the ear without the capture's patience → two turns (fallen voice: stalled; voice up: the cap);
the ear or the tap without the grace after back → the real order splits; the tap without the hold → the first end
reaches the ear and the halves close apart (the new-stream variant too).
"""
from __future__ import annotations

import pytest

from conversation.config import Config
from conversation.ear import signals as S
from tests.conversation.unit.earkit import D, INCOMPLETE, feed, span, states, utterances, words
from voice.engine.pipeline import ear_feed, ear_tap


def _halves(ear, *, fell: bool, back_first: bool) -> list:
    out = feed(ear, S.VadEdge(D, "rise", 0), span(1, 1, True, words("una", "frase")), S.Watermark(D, 400))
    if fell:
        out += feed(ear, S.VadEdge(D, "fall", 400))              # the VAD fell before the capture went
    out += feed(ear, S.CapturePause(D, True, 500))
    out += feed(ear, *[S.Tick(t) for t in range(1000, 4501, 250)])   # 4 s with no frame: the revive
    if back_first:                                               # the real order: the capture is back, THEN his words
        out += feed(ear, S.CapturePause(D, False, 4500), *[S.Tick(t) for t in range(4600, 5001, 100)])
    out += feed(ear, S.VadEdge(D, "rise", 5000), span(2, 1, True, words("que", "sigue", t0=5000)),
                S.Watermark(D, 5400), S.VadEdge(D, "fall", 5400))
    if not back_first:
        out += feed(ear, S.CapturePause(D, False, 5450))
    out += feed(ear, S.EotHint(D, "flux", "end", 0.9, 5500, True), S.Watermark(D, 5500), S.Tick(5600))
    return out


@pytest.mark.parametrize("back_first", [True, False], ids=["back_then_words", "words_then_back"])
@pytest.mark.parametrize("fell", [True, False], ids=["vad_fell_before_the_gap", "no_frame_no_fall"])
def test_the_two_halves_close_as_one_turn(ear, fell, back_first):
    out = _halves(ear, fell=fell, back_first=back_first)
    assert not [s for s, _iv in states(out) if s == INCOMPLETE], states(out)
    said = [u.body.text for u in utterances(out)]
    assert said == ["una frase que sigue"], f"the sentence the mic cut was split: {said}"


def test_the_capture_wait_has_its_own_bound(ear):
    """A revive that never says it is back holds nothing past the capture's patience from the instant it was said."""
    cfg = Config()
    feed(ear, S.VadEdge(D, "rise", 0), span(1, 1, True, words("una", "frase")), S.Watermark(D, 400),
         S.VadEdge(D, "fall", 400), S.CapturePause(D, True, 500))
    bound = 500 + cfg.patience_ms["capture"]
    assert not utterances(feed(ear, *[S.Tick(t) for t in range(1000, bound, 500)], S.Tick(bound - 1)))
    assert [u.body.text for u in utterances(feed(ear, S.Tick(bound)))] == ["una frase"]


def test_back_with_no_word_after_it_closes_once_its_grace_passed(ear):
    cfg = Config()
    feed(ear, S.VadEdge(D, "rise", 0), span(1, 1, True, words("una", "frase")), S.Watermark(D, 400),
         S.VadEdge(D, "fall", 400), S.CapturePause(D, True, 500), S.CapturePause(D, False, 1000))
    grace = 1000 + cfg.patience_ms["capture_back"]
    assert not utterances(feed(ear, *[S.Tick(t) for t in range(1100, grace, 100)]))
    assert [u.body.text for u in utterances(feed(ear, S.Tick(grace)))] == ["una frase"]


def test_the_two_processes_wait_the_same():
    assert Config().patience_ms["capture"] == ear_tap.CAPTURE_PAUSE_MS
    assert Config().patience_ms["capture_back"] == ear_tap.CAPTURE_BACK_MS


def test_the_body_reads_the_devices_pause():
    from nucleo.conversation_host import ear_in
    assert ear_in.signals({"t": "pause", "stream": D, "on": True, "t_ms": 7}) == [S.CapturePause(D, True, 7)]


# ── the voice process ───────────────────────────────────────────────────────────────────────────────────────────────

def _info(event: str, toks: list[str], turn: int = 1) -> dict:
    return {"type": "TurnInfo", "event": event, "turn_index": turn, "audio_window_start": 0.0,
            "audio_window_end": 0.5 + 0.2 * len(toks) + turn, "transcript": " ".join(toks),
            "end_of_turn_confidence": 0.9, "words": [{"word": w, "confidence": 0.9} for w in toks]}


def _ends(sent: list) -> list:
    return [f for f in sent if f.get("t") == "eot" and f.get("kind") == "end"]


def test_the_tap_holds_only_the_end_and_lets_it_go_when_no_word_followed():
    sent = []
    tap = ear_tap.Tap(ear_tap.ENDPOINT, sent.append)
    tap.on_message(_info("Update", ["una"]))
    tap.capture(True)
    tap.on_message(_info(ear_feed.END, ["una", "frase"]))
    assert not _ends(sent), "the provider's end went through while the capture was being revived"
    assert any(f.get("t") == "words" and f.get("final") for f in sent), "the final words must go on (coverage)"
    tap.seen, tap.last_msg_ms = 1, 0
    tap.provider_quiet(10 ** 13)
    assert not [f for f in sent if f.get("t") == "gap"], "the revive's silence is not the provider's stall"
    tap.capture(False)
    assert [f["on"] for f in sent if f.get("t") == "pause"] == [True, False]
    assert not _ends(sent), "back: the held end still waits a moment for his words"
    tap._release(tap.back_until)                                 # the grace's timer
    assert len(_ends(sent)) == 1, "no word came in the grace: the held end goes"


def test_back_then_his_words_drop_the_held_end():
    """The real order: the device says its capture is back, THEN his words arrive."""
    sent = []
    tap = ear_tap.Tap(ear_tap.ENDPOINT, sent.append)
    tap.capture(True)
    tap.on_message(_info(ear_feed.END, ["una", "frase"], turn=1))
    tap.capture(False)
    tap.on_message(_info("Update", ["que", "sigue"], turn=2))
    tap.on_message(_info(ear_feed.END, ["que", "sigue"], turn=2))
    assert len(_ends(sent)) == 1, "his words after the capture came back belong to the same turn"


def test_a_revive_that_opens_a_new_stream_keeps_the_held_end_for_his_words():
    """The revive republished the capture: the provider starts a new stream, its turns from 0 again."""
    sent = []
    tap = ear_tap.Tap(ear_tap.ENDPOINT, sent.append)
    tap.new_stream()
    tap.capture(True)
    tap.on_message(_info(ear_feed.END, ["una", "frase"], turn=4))
    tap.new_stream()
    tap.capture(False)
    tap.on_message({"type": "Connected"})
    tap.on_message(_info("Update", ["que", "sigue"], turn=0))
    tap.on_message(_info(ear_feed.END, ["que", "sigue"], turn=0))
    assert not [f for f in sent if f.get("t") == "gap"], "a stream the revive opened is no hole in his words"
    assert len(_ends(sent)) == 1


def test_a_word_after_the_revive_drops_the_held_end():
    sent = []
    tap = ear_tap.Tap(ear_tap.ENDPOINT, sent.append)
    tap.capture(True)
    tap.on_message(_info(ear_feed.END, ["una", "frase"], turn=1))
    tap.on_message(_info("Update", ["que", "sigue"], turn=2))
    tap.capture(False)
    assert not _ends(sent), "he went on: the first end was not his end"
    tap.on_message(_info(ear_feed.END, ["que", "sigue"], turn=2))
    assert len(_ends(sent)) == 1
