"""«Read me the chapter» reads it to the END, and «go on» goes on from where it stopped (INI-042 H3).

Live 2026-11-30: asked to read a story chapter aloud, every chunk was ONE model turn of 232–394 characters (the reply
budget is two short sentences), the agent stopped after each one, and nothing knew the reading was half done — the
sheet had no act that reads. Now `documento:read` makes the sheet PRODUCE on the audio channel, as music does
(`runtime`: the global stop, the stopped-agent gate, and a receipt that SOUNDS): it walks its paragraphs
one `/voice/say` each, so the echo guard reads the paragraph that sounds; the place and the card's focus move as each
one ends whole; his voice over one, a stop, or his voice already up before the next ends it with the place kept;
`resume` goes on from there. The chapter is never a line of ours.

Disarms (each turns this red): drop `_a_read` → no act; drop the manifest's `runtime` → not a producer; say the
chapter in one `/voice/say` → one payload; move the place before the paragraph ends → a cut paragraph is skipped;
read on past «his_voice» → a paragraph starts over his voice; save outside the reading's own check → an edit is lost; `resume` from the start → «go on» starts over.
"""
from __future__ import annotations

import asyncio
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[4]
BODY = "\n\n".join(["# w_Chapter three", "w_It was a **dark** night.", "w_The [wolf](http://x) came.",
                    "w_And it left.", "## w_End", "w_The end."])
SAID = ["w_Chapter three", "w_It was a dark night.", "w_The wolf came.", "w_And it left.", "w_End", "w_The end."]


class _Voice:
    """The voice's `passage` door, one paragraph per call: `cut_at` (1-based) is cut by his voice, `busy_at` finds him
    speaking before it begins; `on_say(n)` runs while the n-th sounds."""
    def __init__(self, cut_at=None, busy_at=None, on_say=None):
        self.said, self.cut_at, self.busy_at, self.on_say = [], cut_at, busy_at, on_say

    async def passage(self, text):
        if len(self.said) + 1 == self.busy_at:
            return "his_voice"
        self.said.append(text)
        if self.on_say:
            self.on_say(len(self.said))
        return "cut" if len(self.said) == self.cut_at else "played"


@pytest.fixture
def doc(tmp_path, monkeypatch):
    from widgets import store
    from widgets.documento import aloud
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    walks = []
    monkeypatch.setattr(aloud, "voice", lambda: True)
    monkeypatch.setattr(aloud, "start", lambda walk: walks.append(walk))
    from widgets.documento import data as d
    assert d.apply_action("show", {"body": BODY, "title": "w_Tale"})["ok"]
    d.walks = walks
    return d


def _walk(d, voice, monkeypatch):
    """The walk the act started, run through the REAL store: every step it saves, it reads back."""
    from nucleo.conversation_host import voice_mouth
    from widgets.documento import aloud
    monkeypatch.setattr(voice_mouth, "passage", voice.passage)
    asyncio.run(aloud.run(d.walks[-1]))
    return d.view_data()["reading"]


def test_the_manifest_makes_the_reading_a_producer():
    from widgets import producers
    m = json.loads((ROOT / "widgets/documento/manifest.json").read_text())
    assert m["actions"]["read"]["direct"] is True and {"from", "resume"} <= set(m["actions"]["read"]["payload"])
    assert m["actions"]["stop_reading"]["internal"] is True
    assert m["runtime"]["suspend"] == "stop_reading"      # no `output`: the agent's voice says it, not the card's screen
    assert producers.starts_production("documento", "read")              # its receipt SOUNDS: no reply over it


def test_it_reads_from_the_passage_to_the_end_a_paragraph_at_a_time(doc, monkeypatch):
    got = doc.apply_action("read", {"from": "the wolf came"})
    assert got["ok"] and got["paragraphs"] == 4 and "say" not in got              # never a line of ours
    assert doc.view_data()["reading"] == {"on": True, "at": 2}
    v = _Voice()
    assert _walk(doc, v, monkeypatch) == {"on": False, "at": 6} and v.said == SAID[2:]        # said, never markdown
    assert doc.view_data()["focus"]["text"] == "w_The end."                       # the card followed the voice


def test_the_start_is_a_flag_and_a_small_part_of_the_sheet_is_never_a_new_document(doc):
    """Live 2026-12-04: «go to chapter three» also re-showed that chapter alone; «read it from the start» sent a word of
    position in `from` (`start`, then `beginning`), refused as a passage; «remove the ending» had no way through.
    Disarms: drop the `start` flag → read from the focus; drop `_part_of` → the sheet is rewritten; drop its half →
    the trim is refused."""
    part = "\n\n".join(["## w_End", "w_The end."])
    assert doc.apply_action("goto", {"text": "and it left"})["ok"]
    assert not doc.apply_action("show", {"body": part, "title": "w_Tale", "subtitle": "w_End"})["ok"]
    assert doc.view_data()["chars"] == len(BODY)                                  # the sheet stays whole
    got = doc.apply_action("read", {"start": True})
    assert got["ok"] and got["paragraphs"] == 6 and doc.view_data()["reading"]["at"] == 0
    assert "start: true" in doc.apply_action("read", {"from": "beginning"})["error"]     # a word of position is no passage
    assert doc.apply_action("show", {"body": BODY.split("\n\n## ")[0], "title": "w_Tale"})["ok"]   # the ending removed
    assert doc.view_data()["chars"] < len(BODY)
    assert doc.apply_action("show", {"body": "# w_Chapter three\n\n## w_End", "title": "w_Tale"})["ok"]   # an outline


def test_his_voice_over_a_paragraph_ends_it_and_go_on_says_that_paragraph_again(doc, monkeypatch):
    doc.apply_action("read", {})
    v = _Voice(cut_at=3)
    assert _walk(doc, v, monkeypatch) == {"on": False, "at": 2} and v.said == SAID[:3]
    assert doc.apply_action("read", {"resume": True})["ok"] and doc.view_data()["reading"] == {"on": True, "at": 2}
    v2 = _Voice()
    assert _walk(doc, v2, monkeypatch)["at"] == 6 and v2.said == SAID[2:]
    got = doc.apply_action("read", {"resume": True})
    assert not got["ok"] and got["say"] == "widgets.documento.read_finished"


def test_a_paragraph_never_starts_over_his_voice(doc, monkeypatch):
    doc.apply_action("read", {})
    v = _Voice(busy_at=3)                                                        # he speaks before the 3rd begins
    assert _walk(doc, v, monkeypatch) == {"on": False, "at": 2} and v.said == SAID[:2]


def test_an_edit_during_the_reading_is_kept_and_a_new_document_ends_it(doc, monkeypatch):
    doc.apply_action("read", {})
    v = _Voice(on_say=lambda n: n == 2 and doc.apply_action("append", {"body": "w_A new line."}))
    assert _walk(doc, v, monkeypatch) == {"on": False, "at": 7} and v.said[-1] == "w_A new line."   # read too
    assert doc.view_data()["body"].endswith("w_A new line.")
    doc.apply_action("read", {"from": "w_It was a dark night"})
    v2 = _Voice(on_say=lambda n: n == 1 and doc.apply_action("show", {"body": "w_Other.", "title": "w_O"}))
    assert _walk(doc, v2, monkeypatch)["on"] is False and v2.said == SAID[1:2]
    assert doc.view_data()["body"] == "w_Other." and doc.view_data()["title"] == "w_O"      # nothing of it lost


def test_a_stop_ends_the_walk_and_keeps_the_place(doc, monkeypatch):
    from nucleo.conversation_host import voice_mouth
    monkeypatch.setattr(voice_mouth, "stop", lambda: True)
    doc.apply_action("read", {})
    v = _Voice(on_say=lambda n: n == 2 and doc.apply_action("stop_reading", {}))
    assert _walk(doc, v, monkeypatch) == {"on": False, "at": 1} and v.said == SAID[:2]


def test_with_no_voice_or_no_text_nothing_is_read(doc, monkeypatch):
    from widgets.documento import aloud
    monkeypatch.setattr(aloud, "voice", lambda: False)
    assert not doc.apply_action("read", {})["ok"]
    monkeypatch.setattr(aloud, "voice", lambda: True)
    doc.apply_action("clear", {})
    assert not doc.apply_action("read", {})["ok"]
