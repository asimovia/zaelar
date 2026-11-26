"""An op the card fires by itself is never offered to the model.

`ended`, `enrich_art`, `player_error`, `player_quality`, `player_adopt` are reports a card sends about itself;
the model must never call them, and listing them in every turn's prompt was paid on every turn — the same budget
the turn-prompt ceiling guards. They are declared `"internal": true` in the card's manifest, and the catalog skips
them. Declared data, not a reading of the description.
"""
from __future__ import annotations

import json
from pathlib import Path

from widgets import brief

ROOT = Path(__file__).resolve().parents[4]


def _declared_internal() -> dict[str, list[str]]:
    out = {}
    for p in sorted((ROOT / "widgets").glob("*/manifest.json")):
        acts = json.loads(p.read_text(encoding="utf-8")).get("actions") or {}
        names = [n for n, s in acts.items() if isinstance(s, dict) and s.get("internal") is True]
        if names:
            out[p.parent.name] = names
    return out


def test_the_cards_that_report_on_themselves_declare_it():
    declared = _declared_internal()
    assert {"ended", "enrich_art"} <= set(declared.get("musica", []))
    assert {"player_error", "player_quality", "player_adopt"} <= set(declared.get("youtube", []))   # V2-884 1b


def test_an_op_whose_only_object_is_a_held_row_is_named_by_that_row_not_by_the_catalog():
    """`open_draft` / `discard_draft` act only on a held draft, and a held draft reaches every turn as a pending-work
    row that names those verbs (V2-807 T-10). Naming them in the catalog too cost every turn, with or without a
    draft — part of what put the composed prompt over its ceiling. Declared data (`"row_verb": true`).

    `discard_draft` left this set on 2026-11-26 (4.635): the OPEN row of a held draft names no verbs and the widget door
    refuses a row verb, so «get rid of that draft» reached no act at all — it is an offered act now."""
    acts = json.loads((ROOT / "widgets" / "mensajeria" / "manifest.json").read_text(encoding="utf-8"))["actions"]
    row_verbs = {n for n, s in acts.items() if isinstance(s, dict) and s.get("row_verb") is True}
    assert {"open_draft"} <= row_verbs and "discard_draft" not in row_verbs
    offered = brief._offered_action_names(acts)
    assert not [o for o in offered if o.split("(")[0] in row_verbs], "a row verb is offered on every turn"
    # offered by NAME: whether it asks first is its friction (`actions.classify`), not whether it is offered
    assert {"send_draft", "draft"} <= {o.split("(")[0] for o in offered}, "the draft ops he speaks are still offered"
