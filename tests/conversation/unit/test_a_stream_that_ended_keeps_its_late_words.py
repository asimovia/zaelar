"""A provider stream that ended keeps its late words: the sentence he was saying is ONE entry, never two.

Measured on a hosted engine (2 of 641 voice entries in six days, each the same long sentence accepted twice, 250 ms
apart, the first run cut and started again): he released the microphone mid-sentence; the provider's stream ended and
the next one began — a declared gap, what the ear was hearing ended incomplete with its words. Then the ENDED stream's
socket flushed its last message, and the tap, one per device, read it as the NEW stream's: a new epoch, so a turn the
ear had never seen, with the whole sentence in it — a second intervention. The new stream's own first message then
looked like a reconnect (its turn number and its clock «went backwards»): a second gap, and the same words accepted
again. Now each stream hands its messages under its own epoch, and a late one is sent as the ended stream's.

Disarms (each seen red): `on_message` ignoring `epoch` → the late final is a new turn and the ear accepts the sentence
twice; `_late` sending the end too → an end of a dead stream reaches the device's open voice; `install_stt` handing
no epoch → the same as the first.
"""
from __future__ import annotations

from conversation.ear import signals as S
from tests.conversation.unit.earkit import INCOMPLETE, feed, states
from voice.engine.pipeline import ear_feed, ear_tap

SENTENCE = ["léelo", "todo", "seguido", "y", "no", "pares"]


def _info(event: str, toks: list[str], turn: int, end: float = 3.0) -> dict:
    return {"type": "TurnInfo", "event": event, "turn_index": turn, "audio_window_start": 0.0, "audio_window_end": end,
            "transcript": " ".join(toks), "end_of_turn_confidence": 0.9,
            "words": [{"word": w, "confidence": 0.9, "start": 0.2 * i, "end": 0.2 * i + 0.1} for i, w in enumerate(toks)]}


def _cut_mid_sentence(sent: list):
    """Stream A hears the sentence; the mic is released, stream B begins; A's socket flushes its final afterwards."""
    tap = ear_tap.Tap(ear_tap.ENDPOINT, sent.append)
    tap.new_stream()
    a = tap.epoch
    tap.on_message(_info("Update", SENTENCE, turn=3), a)
    tap.new_stream()
    b = tap.epoch
    assert tap.on_message(_info(ear_feed.END, SENTENCE, turn=3), a) == a, "an ended stream stays the ended stream"
    assert tap.on_message({"type": "Connected"}, b) == b
    tap.on_message(_info("Update", ["otra", "cosa"], turn=0, end=0.6), b)
    return tap, a, b


def test_a_late_message_is_sent_as_the_ended_streams():
    sent: list = []
    _tap, a, b = _cut_mid_sentence(sent)
    assert [f["t"] for f in sent].count("gap") == 1, "one hole: the stream that ended mid-sentence, said once"
    late = [f for f in sent if f.get("t") == "words" and f.get("final")]
    assert [(f["epoch"], f["turn"]) for f in late] == [(a, 3)], "its final keeps its own epoch and its own turn number"
    assert not [f for f in sent if f.get("t") == "eot" and f.get("kind") == "end"], "a dead stream ends nothing now"
    new = [f for f in sent if f.get("t") == "words" and f["epoch"] == b]
    assert [w[0] for w in new[-1]["words"]] == ["otra", "cosa"], "and the new stream is read as itself"


def test_the_sentence_is_one_entry_for_the_ear(ear):
    """The same facts through the body's reader and the arbiter: ONE intervention ends, incomplete, with his words."""
    from nucleo.conversation_host import ear_in
    sent: list = []
    _cut_mid_sentence(sent)
    out = []
    for fact in sent[:next(i for i, f in enumerate(sent) if f.get("epoch") != sent[0].get("epoch") and f.get("t") == "words"
                           and not f.get("final"))]:
        fact = {**fact, "boot": "late-words", "stream": ear_tap.ENDPOINT}
        if fact.get("t") == "words":
            fact["turn"] = ear_in._turn_of(fact)
        out += feed(ear, [s for s in ear_in.signals(fact)])
        out += feed(ear, S.Tick(int(fact.get("arrived") or fact.get("t_ms") or 0)))
    ended = [iv for state, iv in states(out) if state == INCOMPLETE]
    assert len(ended) == 1, f"the sentence the mic cut was entered {len(ended)} times: {states(out)}"


class _Stream:
    def __init__(self):
        self.got = []

    def _process_stream_event(self, data):
        self.got.append(data)


class _Stt:
    _zaelar_stream_class = _Stream

    def stream(self, *a, **kw):
        return _Stream()


def test_each_stream_hands_its_messages_under_its_own_epoch():
    sent: list = []
    tap = ear_tap.Tap(ear_tap.ENDPOINT, sent.append)
    stt = ear_tap.install_stt(_Stt(), tap)
    first = stt.stream()
    first._process_stream_event(_info("Update", SENTENCE, turn=3))
    a = tap.epoch
    second = stt.stream()                                        # the next stream begins: the first one is over
    first._process_stream_event(_info(ear_feed.END, SENTENCE, turn=3))     # …and flushes afterwards
    second._process_stream_event(_info("Update", ["otra"], turn=0, end=0.3))
    finals = [f for f in sent if f.get("t") == "words" and f.get("final")]
    assert [f["epoch"] for f in finals] == [a] and tap.epoch != a
    assert [f["t"] for f in sent].count("gap") == 1
    assert first.got and second.got, "the plugin's own path still gets every message"
