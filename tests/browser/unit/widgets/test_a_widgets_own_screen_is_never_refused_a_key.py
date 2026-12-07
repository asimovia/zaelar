"""A widget's own screen writes only keys its act declares, so the undeclared-key rule (`contract.undeclared`) never
refuses the card's own buttons: tapping a chat, typing in a box, its Send. The rule was written for the model's calls;
the screen goes through the same door, so every key a screen writes is declared once, in the act it writes to.

Read statically from every widget's JS: each `ctx.action("<act>", {…})` with a literal act name, its top-level keys.
Limits: a key that only arrives through a spread (`...x`) or an act named by a variable is not seen here."""
from __future__ import annotations

import glob
import json
import os
import re

from widgets import contract

_CALL = re.compile(r'ctx\.action\(\s*"(\w+)"\s*,\s*\{')
_KEY = re.compile(r'["\']?(\w+)["\']?\s*(?::|$)')


def _keys(body: str) -> list:
    """The top-level keys of an object literal's body; spreads are skipped."""
    parts, tok, depth = [], "", 0
    for ch in body:
        depth += ch in "{[(" and 1 or ch in "}])" and -1 or 0
        if ch == "," and depth == 0:
            parts.append(tok); tok = ""  # noqa: E702
        else:
            tok += ch
    parts.append(tok)
    return [m.group(1) for raw in parts if (p := raw.strip()) and not p.startswith("...") and (m := _KEY.match(p))]


def _calls(src: str):
    for m in _CALL.finditer(src):
        i = j = m.end()
        depth = 1
        while depth and j < len(src):
            depth += {"{": 1, "}": -1}.get(src[j], 0)
            j += 1
        yield m.group(1), _keys(src[i:j - 1])


def _refused(root: str, drop: tuple = ()) -> list:
    """Every screen key its act refuses; `drop` removes `(widget, act, key)` declarations, for the negative control."""
    out = []
    for folder in sorted(glob.glob(os.path.join(root, "*", "manifest.json"))):
        wid = os.path.basename(os.path.dirname(folder))
        try:
            acts = json.load(open(folder, encoding="utf-8")).get("actions") or {}
        except (OSError, ValueError):
            continue
        if not isinstance(acts, dict):
            continue
        for js in sorted(glob.glob(os.path.join(os.path.dirname(folder), "**", "*.js"), recursive=True)):
            for act, keys in _calls(open(js, encoding="utf-8").read()):
                spec = acts.get(act)
                if not isinstance(spec, dict):
                    continue
                spec = {**spec, "payload": {k: v for k, v in (spec.get("payload") or {}).items()
                                            if (wid, act, k) not in drop},
                        "screen_only": [k for k in spec.get("screen_only") or [] if (wid, act, k) not in drop]}
                got = contract.undeclared(wid, act, spec, {k: "x" for k in keys})
                if got and got.get("error") == contract.FIELD_UNKNOWN:
                    out.append(f"{wid}.{act} ({os.path.basename(js)}): {got.get('field')}")
    return sorted(set(out))


_ROOT = os.path.dirname(contract.__file__)


def test_no_widget_screen_writes_a_key_its_act_refuses():
    bad = _refused(_ROOT)
    assert not bad, f"a widget's own screen is refused these keys — declare them in its act: {bad}"


def test_the_scan_sees_a_screen_key_the_act_does_not_declare():
    """Negative control: without its declaration, the chat list's tap (`open` with `chatId`) is caught."""
    assert any("mensajeria.open" in b and "chatId" in b for b in _refused(_ROOT, drop=(("mensajeria", "open", "chatId"),)))
    assert _keys("platform: p, chatId: c, ...rest, nested: {a: 1, b: 2}") == ["platform", "chatId", "nested"]
