"""V2-980-T8 · «A list of X» is routed by ONE hint in Music (`play`: a list of X is a search). Two hints that both
claim it, each naming a different action, contradict each other in front of the model."""
from __future__ import annotations

from widgets import runtime


def test_only_one_hint_routes_a_list_of_x():
    acts = (runtime.get("musica") or {}).get("actions") or {}
    claim = [a for a, s in acts.items() if isinstance(s, dict) and "a list of x" in str(s.get("hint") or "").lower()]
    assert len(claim) <= 1, f"{claim} all claim «a list of X»"
