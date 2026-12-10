"""A field contract is said where the model reads it — `desc` or `hint` — not in a field nobody reads (V2-950 B2).

#362 removed the `how` field: no code read it, so what it said never reached the model. The contracts that mattered
are now in the action's `hint` (read beside its name) and its payload: what he rules out goes in `excluded`, an
appointment's own notice is `remind` and a series `repeat`, and hiding a message is not leaving its group.
"""
from __future__ import annotations

import json
import pathlib

import pytest

ENGINE = pathlib.Path(__file__).resolve().parents[4]
SAID = [("results", "criteria", "excluded"), ("agenda", "add_meeting", "remind"), ("agenda", "add_meeting", "repeat"),
        ("mensajeria", "dismiss", "leave_group"),
        # B7: a hint and a desc that contradicted each other now say the same act
        ("musica", "add_tracks", "created if missing"), ("musica", "play", "resumes"), ("youtube", "save_list", "empty list")]


@pytest.mark.parametrize("wid, action, word", SAID)
def test_the_contract_is_in_desc_or_hint(wid, action, word):
    spec = json.loads((ENGINE / "widgets" / wid / "manifest.json").read_text("utf-8"))["actions"][action]
    assert word in f"{spec.get('desc', '')} {spec.get('hint', '')}", (wid, action, word)
