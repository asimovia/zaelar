"""What the agent says about a video's SOUND comes from the card's state, never from its intention (V2-831 V2).

Demo smoke 2, V2: «play the second one» → the model called `play_result` only and said «Here it is, the fifth flight
test — unmuting so you can hear it» while the player stayed MUTED (autoplay policy; the op's own result said
`muted`). The card's usage told the model «usa 'unmute' para que se oiga», and the model narrated the act instead of
calling it. The widget's usage — the one place this house keeps rails — now makes a sound claim follow the state the
card returns (`muted`, `audio_blocked`) and the call actually made.

Since INI-042 #53 (node 4.621) what the card returns is the PLAYER's report, not the store's order: an act's answer
carries the player's `playing`/`muted`/`volume` and the fact `audio_blocked`, each «unconfirmed» while the player has
not confirmed it or while this very act asked for it. The second test reads that answer, not the source.

Disarm: put the old usage sentence back, or make `_bump` answer the store's `muted` → red.
"""
from __future__ import annotations

import json
import pathlib

import pytest

_MANIFEST = pathlib.Path(__file__).resolve().parents[4] / "widgets" / "youtube" / "manifest.json"


def test_a_sound_claim_follows_the_cards_returned_state():
    usage = json.loads(_MANIFEST.read_text(encoding="utf-8"))["usage"]
    assert "di solo lo que devuelve el widget" in usage, "the usage no longer ties a sound claim to the card's answer"
    assert "`muted`" in usage and "`audio_blocked`" in usage and "`unconfirmed`" in usage
    assert "LLAMA a 'unmute'" in usage, "the usage no longer says that hearing it takes a CALL"
    # a blocked sound is the card's state (`audio_blocked`), not an errand for him: the usage never sends him to tap
    assert "toque" not in usage and "dile al operador que lo toque" not in usage and "tap" not in usage.lower(), "the usage asks him to tap"
    # kept short: every char of a card's usage rides every turn it is open (`test_the_turn_prompt_has_a_ceiling`)


def _player(monkeypatch, surfaces):
    from widgets import state_render
    monkeypatch.setattr(state_render, "read", lambda app: {"surfaces": surfaces})


@pytest.mark.parametrize("cmd", ["captions_on", "sort_list"])
def test_the_card_answers_the_players_word_never_the_order(monkeypatch, cmd):
    """The store says «not muted» (the order); the player says muted and audio blocked: the answer is the player's."""
    from widgets.youtube import helpers
    _player(monkeypatch, [{"fields": {"playing": True, "muted": True, "volume": 40}, "pending": [], "unknown": [],
                           "facts": ["audio_blocked"]}])
    r = helpers._bump({"videoId": "abc", "muted": False, "paused": False}, cmd)
    assert r["muted"] is True and r["audio_blocked"] is True and r["volume"] == 40


def test_nothing_heard_from_the_player_is_unconfirmed_never_the_order(monkeypatch):
    from widgets.youtube import helpers
    _player(monkeypatch, [])
    r = helpers._bump({"videoId": "abc", "muted": False, "paused": False}, "captions_on")
    assert {r[k] for k in ("playing", "muted", "volume", "audio_blocked")} == {helpers.UNCONFIRMED}


def test_the_field_this_act_asked_for_is_unconfirmed_in_its_own_answer(monkeypatch):
    """`unmute` asks the player for `muted: false`; inside the call the player cannot have answered it yet."""
    from widgets.youtube import helpers
    _player(monkeypatch, [{"fields": {"playing": True, "muted": True, "volume": 40}, "pending": [], "unknown": [],
                           "facts": []}])
    r = helpers._bump({"videoId": "abc", "muted": False, "paused": False}, "unmute")
    assert r["muted"] == helpers.UNCONFIRMED and r["audio_blocked"] == helpers.UNCONFIRMED and r["playing"] is True
