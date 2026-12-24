"""A widget's own screen writes only keys its act declares, so the undeclared-key rule (`contract.undeclared`) never
refuses the card's own buttons: tapping a chat, typing in a box, its Send. The rule was written for the model's calls;
the screen goes through the same door, so every key a screen writes is declared once, in the act it writes to.

Read statically from every widget's JS: each call with a literal act name and an object literal — `ctx.action("<act>",
{…})` or through a wrapper the widget defines that forwards its name to `ctx.action` (`act(ctx, "open", {tab, ask})`,
`act("update_task", {…})`), found per widget — and its top-level keys.
Limits: not seen — a key that only arrives through a spread (`...x`) or a payload passed as a variable
(`ctx.action("leave_group", payload)`, `ctx.action("remove_from_group", out)`: the group sheet's acts
themselves are not checked here, only their question through `open`), an act named by a variable, a wrapper defined in another widget's folder or
returned by a factory without a name (`actOf(el)(…)` is seen only through its own name)."""
from __future__ import annotations

import glob
import json
import os
import re

from widgets import contract

_FORWARD = re.compile(r'ctx\.action\(\s*[A-Za-z_]\w*\s*[,)]')
_BINDS = re.compile(r'(?:function\s+(\w+)\s*\(|(?:const|let|var)\s+(\w+)\s*=)')


def _wrappers(src: str) -> set:
    """Names bound to a function that forwards a variable act name to `ctx.action`: the NEAREST binding on that line
    or the two above it (`function act(ctx, name, p){ return ctx.action(name, p) }`, `const act = (n, p) => …`)."""
    lines, out = src.split("\n"), set()
    for n, line in enumerate(lines):
        if _FORWARD.search(line):
            for back in range(n, max(-1, n - 3), -1):
                found = [a or b for a, b in _BINDS.findall(lines[back].split("ctx.action(")[0] if back == n
                                                           else lines[back])]
                if found:
                    out.add(found[-1])
                    break
    return out


def _call_re(src: str):
    names = sorted(_wrappers(src) | {"ctx.action"})
    alt = "|".join(re.escape(n) for n in names)
    return re.compile(r'(?<![\w.])(?:' + alt + r')\(\s*(?:ctx\s*,\s*)?"(\w+)"\s*,\s*\{')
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


def _calls(src: str, wrappers: str = ""):
    for m in _call_re(wrappers or src).finditer(src):
        i = j = m.end()
        depth = 1
        while depth and j < len(src):
            depth += {"{": 1, "}": -1}.get(src[j], 0)
            j += 1
        yield m.group(1), _keys(src[i:j - 1])


def _refused(root: str, drop: tuple = (), undeclare: tuple = ()) -> list:
    """Every screen key its act refuses, and every act a screen calls that its manifest does not declare (the door
    refuses it, `contract.unknown_act`); `drop` removes `(widget, act, key)` declarations and `undeclare` removes
    `(widget, act)` acts, for the negative controls."""
    out = []
    for folder in sorted(glob.glob(os.path.join(root, "*", "manifest.json"))):
        wid = os.path.basename(os.path.dirname(folder))
        try:
            acts = json.load(open(folder, encoding="utf-8")).get("actions") or {}
        except (OSError, ValueError):
            continue
        if not isinstance(acts, dict):
            continue
        acts = {a: spec for a, spec in acts.items() if (wid, a) not in undeclare}
        srcs = {js: open(js, encoding="utf-8").read()
                for js in sorted(glob.glob(os.path.join(os.path.dirname(folder), "**", "*.js"), recursive=True))}
        wrappers = "\n".join(srcs.values())          # a wrapper one file exports is called from another
        for js, src in srcs.items():
            for act, keys in _calls(src, wrappers):
                spec = acts.get(act)
                if act not in acts and not act.startswith("rows."):
                    out.append(f"{wid}.{act} ({os.path.basename(js)}): the act is not declared")
                    continue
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
    """Negative control: without its declaration, a row's «hide here» (`dismiss` with the message's `messageId`) is
    caught. (`open`'s `chatId` is its own ref since V2-965: a filled ref is never refused.)"""
    assert any("mensajeria.dismiss" in b and "messageId" in b
               for b in _refused(_ROOT, drop=(("mensajeria", "dismiss", "messageId"),)))
    assert _keys("platform: p, chatId: c, ...rest, nested: {a: 1, b: 2}") == ["platform", "chatId", "nested"]


def test_the_scan_sees_a_screen_act_the_manifest_does_not_declare():
    """Negative control: without its declaration, an act a card calls by name is caught — the door would refuse the
    card's own button."""
    assert any(b.startswith("timer.pause ") and "not declared" in b
               for b in _refused(_ROOT, undeclare=(("timer", "pause"),)))
