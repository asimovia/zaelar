"""Each turn the ear closes says how it was heard, to compare inputs (node 3.253).

A headset's microphone over a narrow-band route hears worse than the phone's own, and so may music in the room: the
only way to tell which costs what is to measure every turn with its input beside it. When the provider closes a turn
the voice process emits one `stt` «turn input» fact: the provider's end-of-turn confidence (`prob`), the words, how
far the final moved from the last interim (`moved`, 0 = the same words, 1 = none kept) and the input the person's
device declares on its participant (`zaelar.mic`, `zaelar.rate`, `zaelar.route`), `unknown` where it declares none.

Disarms (seen red): the tap without the `on_turn` call → no measure; `moved` always 0 → the rewrite is not seen.
"""
from __future__ import annotations

from types import SimpleNamespace

from voice.engine.pipeline import child_session, ear_tap, ear_feed


def _info(event: str, words: list[str], turn: int = 3, prob=None) -> dict:
    msg = {"type": "TurnInfo", "event": event, "turn_index": turn, "audio_window_start": 0.0,
           "audio_window_end": 1.0 + len(words) * 0.2, "transcript": " ".join(words),
           "words": [{"word": w, "confidence": 0.9} for w in words]}
    if prob is not None:
        msg["end_of_turn_confidence"] = prob
    return msg


def test_a_closed_turn_carries_its_confidence_its_words_and_how_far_the_final_moved():
    got = []
    tap = ear_tap.Tap(ear_tap.ENDPOINT, lambda fact: None)
    tap.on_turn = got.append
    tap.on_message(_info("Update", ["me", "estás", "oyendo"]))
    tap.on_message(_info(ear_feed.END, ["¿Estoy", "yendo?"], prob=0.83))
    assert len(got) == 1, "every closed turn is measured once"
    m = got[0]
    assert m["turn"] == 3 and m["prob"] == 0.83 and m["words"] == 2
    assert 0.5 < m["moved"] <= 1.0, f"the final rewrote the interim and the measure did not see it: {m}"

    tap.on_message(_info("Update", ["what", "time", "is", "it"], turn=4))
    tap.on_message(_info(ear_feed.END, ["What", "time", "is", "it?"], turn=4, prob=0.9))
    assert got[-1]["moved"] == 0.0, "the same words, with a capital and a question mark, did not move"


def test_the_input_is_what_the_device_declares_or_unknown():
    room = SimpleNamespace(remote_participants={
        "PA_x": SimpleNamespace(attributes={"zaelar.mic": "bt_hfp", "zaelar.rate": "16000",
                                            "zaelar.route": "bluetooth"})})
    assert child_session.input_of(room) == {"mic": "bt_hfp", "rate": "16000", "route": "bluetooth"}
    old = SimpleNamespace(remote_participants={"PA_z": SimpleNamespace(attributes={"zaelar.mic": "Pat's AirPods"})})
    assert child_session.input_of(old)["mic"] == "unknown", "a label (a person's name) from an older client is never kept"
    bare = SimpleNamespace(remote_participants={"PA_y": SimpleNamespace(attributes={})})
    assert child_session.input_of(bare) == {"mic": "unknown", "rate": "unknown", "route": "unknown"}
    assert child_session.input_of(SimpleNamespace()) == {"mic": "unknown", "rate": "unknown", "route": "unknown"}


def test_a_measure_that_fails_never_holds_up_the_end_of_his_turn():
    sent = []
    tap = ear_tap.Tap(ear_tap.ENDPOINT, sent.append)

    def boom(_m):
        raise ValueError("observer down")
    tap.on_turn = boom
    tap.on_message(_info("Update", ["hola"]))
    tap.on_message(_info(ear_feed.END, ["hola"], prob=0.9))
    assert any(f.get("t") == "eot" and f.get("kind") == "end" for f in sent), "the end of his turn was lost"
