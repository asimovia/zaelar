"""Every key a card's JS sends with an act is declared on that act (CRIT-K55/K74, V2-965 P2) — every built-in widget.

Class: one declaration, two surfaces. A key the operator's button sends that its act does not declare is read by
nobody, or refused at the one funnel when a worker or his voice sends it: the buttons and the voice drift apart. P1
guarded messaging alone; the row contract itself (no place, ref keyed by a collection's id, W✗ only on his surface)
is `widgets/check/ids.py` and its shape test.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "widgets"


def _widgets():
    for man in sorted(ROOT.glob("*/manifest.json")):
        yield man.parent, json.loads(man.read_text(encoding="utf-8"))


# A card fires an act through `ctx.action("x", {...})` or a thin helper of its own (`call(ctx, "x", {...})`,
# `fire(ctx, "x", {...})`, `act("x", {...})`); the literal object is what the act receives.
_CALL = re.compile(r"\b(?:action|call|fire|act)\(\s*(?:[\w.]+\s*,\s*)?\"(\w+)\"\s*,\s*\{([^{}]*)\}")
_KEY = re.compile(r"(?:^|,)\s*(\w+)\s*(?::|(?=,|$))")
_LITERALS = {"null", "true", "false", "undefined"}


def test_every_key_a_cards_js_sends_is_declared_on_its_act():
    from widgets import contract
    bad, seen = [], 0
    for folder, m in _widgets():
        acts = m.get("actions") or {}
        files = sorted(folder.glob("js/*.js")) + sorted(folder.glob("*.js"))
        for f in files:
            for act, body in _CALL.findall(f.read_text(encoding="utf-8")):
                spec = acts.get(act)
                if not isinstance(spec, dict):
                    continue
                declared = set(spec.get("payload") or {}) | set(spec.get("types") or {}) \
                    | set(spec.get("screen_only") or []) | contract._ENGINE_KEYS
                for key in _KEY.findall(body.strip()):
                    seen += 1
                    if not key.startswith("_") and key not in declared and key not in _LITERALS:
                        bad.append(f"{folder.name}/{f.name}: {act}.{key}")
    assert seen > 50, "the parser read nothing: the ratchet would pass blind"
    assert not bad, f"keys a card's JS sends that its act does not declare (read by nobody, or refused): {bad}"
