"""Node 2.460 — the queue's `move` reads a SLOT («first», «el primero», «al final», a digit) under `to`, and a refusal
names the half that is missing — the video or the slot — in the session's language.

Video-queue use case, ES round of 2026-10-11 (engine 3.36+d6f4a99f): «El que está sonando ahora, ese ponlo el primero»
→ the slot was the half he HAD said and the card asked for it. Since V2-965 the video is its id: «the one playing» is
the row whose hint says so in the card's `ref_index`, turned into that id by `refs` — never words read here.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from widgets.youtube import data as yt
from widgets.youtube import move_refs as mv

from ._video_queue_scene import queue, titles  # noqa: F401 — `queue` is a fixture

_ENGINE = pathlib.Path(__file__).resolve().parents[4]
#: The ES round's queue at turn 5: the fourth video was playing.
ES_QUEUE = ["Diego Maradona 👑 Prime Argentina Skills, Goals, Dribbling & Tricks",
            "Opus - Live Is Life | Maradona Calentamiento 1989", "Los Goles Inolvidables de Diego Maradona",
            "Maradona - Anubiis x Hades 66 x  (Video Oficial)"]


PLAYING = "VID00000003"                                 # the scene's 4th row, the one playing


@pytest.mark.parametrize("payload", [
    {"videoId": PLAYING, "to": "first"},
    {"videoId": PLAYING, "to": "el primero"},
    {"videoId": PLAYING, "to": "al principio de la cola"},
    {"videoId": PLAYING, "to": "top"},
])
def test_the_playing_video_goes_first_however_the_slot_is_spelled(queue, payload):
    queue(ES_QUEUE, pos=3)
    r = yt.apply_action("move", payload)
    assert r["ok"], r
    assert titles()[0] == ES_QUEUE[3]
    assert yt._load()["pos"] == 0                       # it keeps playing, now from the first slot


def test_an_end_an_ordinal_and_a_clamped_digit_are_slots(queue):
    queue(ES_QUEUE, pos=3)
    assert yt.apply_action("move", {"videoId": "VID00000000", "to": "al final"})["ok"]
    assert titles()[-1] == ES_QUEUE[0]
    assert yt.apply_action("move", {"videoId": "VID00000001", "to": "3rd"})["position"] == 3
    assert yt.apply_action("move", {"videoId": "VID00000002", "to": 99})["position"] == 4   # beyond the queue is its end


@pytest.mark.parametrize("payload, code", [
    ({"to": 1}, "missing_item"),                        # the VIDEO is missing: ask for it, not for the slot
    ({"videoId": "VID00000001"}, "missing_position"),
    ({"videoId": "VID00000001", "to": "la luna"}, "bad_position"),
    ({"videoId": "VID00000000", "to": 1}, "already_there"),          # nothing would change: refused, so the repair reads his words
    ({"videoId": "VID00000001", "before": "VID00000002"}, "already_there"),
])
def test_a_refusal_names_the_missing_half(queue, payload, code):
    queue(ES_QUEUE, pos=3)
    r = yt.apply_action("move", payload)
    assert r["ok"] is False and r["error"] == code, r
    assert r["say"] == f"widgets.youtube.move_{code}"
    assert titles() == ES_QUEUE


def test_every_refusal_speaks_in_both_product_languages():
    es = json.loads((_ENGINE / "i18n/genesis/es/ui.json").read_text(encoding="utf-8"))
    en = json.loads((_ENGINE / "i18n/genesis/en/ui.json").read_text(encoding="utf-8"))
    for code in mv._REFUSALS:
        key = f"widgets.youtube.move_{code}"
        assert es.get(key) and en.get(key), key
        assert es[key] != en[key]


def test_the_one_playing_is_a_row_the_index_marks_and_refs_names_by_its_id(queue, monkeypatch):
    from widgets import refs
    queue(ES_QUEUE, pos=3)
    monkeypatch.setattr(yt, "_face", lambda db: "cola")
    rows = yt.ref_index()
    assert rows[0]["id"] == PLAYING and rows[0]["no"] == 1, "the face paints the playing row first"
    monkeypatch.setattr(refs, "_ref_index", lambda w: rows)
    monkeypatch.setattr(refs, "_exposes_ref_index", lambda w: True)
    assert refs.resolve_ids("youtube", "move", {"videoId": "VID00000000", "after": "1"}).needs == refs.UNTYPED
    got = refs.resolve_ids("youtube", "move", {"videoId": "VID00000000", "after": rows[0]["id"]})   # by its id (S1)
    assert got.ok and got.payload["after"] == PLAYING
