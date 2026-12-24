"""V2-980-T8 · An act that asks his yes (`confirm`) says in its NAME or its HINT what it destroys. The change judge
reads act names alone (`nucleo/request/asked.py`) and the conversation reads the hint only with the widget open; a
destructive act both are silent about is picked for a request it does not fit («stop sharing» → delete the file).

The words below are a test vocabulary, not a product table: they only say «this text names a loss».

Varied: a hint that names the loss passes; a hint that does not is seen (disarm).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

WIDGETS = Path(__file__).resolve().parents[4] / "widgets"
LOSS = re.compile(r"(delet|cancel|send|remov|clear|eras|discard|trash|forget|wipe|trim)", re.I)
#: confirm acts that still say no loss in name or hint — owned elsewhere or to be named; may only SHRINK
STILL_SILENT = {("agenda", "drop_project"), ("cycling", "restore_ride")}


def _confirm_acts():
    for f in sorted(WIDGETS.glob("*/manifest.json")):
        for name, a in (json.loads(f.read_text()).get("actions") or {}).items():
            if isinstance(a, dict) and a.get("confirm"):
                yield f.parent.name, name, a.get("hint") or ""


def _silent(acts):
    return {(w, n) for w, n, h in acts if not LOSS.search(f"{n} {h}")}


def test_every_confirm_act_names_its_loss():
    silent = _silent(_confirm_acts())
    assert silent <= STILL_SILENT, f"say what it destroys in its name or hint: {sorted(silent - STILL_SILENT)}"
    assert STILL_SILENT <= silent, f"named now — take it off STILL_SILENT: {sorted(STILL_SILENT - silent)}"


def test_the_ones_that_lose_more_than_their_name_says_carry_a_hint():
    hints = {(w, n): h for w, n, h in _confirm_acts()}
    for key in [("cycling", "discard"), ("musica", "delete_playlist"), ("youtube", "clear_history"),
                ("youtube", "delete_list")]:
        assert LOSS.search(hints.get(key, "")), (key, "its hint says what is lost")


def test_disarm_a_hint_that_names_no_loss_is_seen():
    assert _silent([("w", "archive_it", "keeps it for later")]) == {("w", "archive_it")}
