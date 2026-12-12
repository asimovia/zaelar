"""widgets/validator_protocol.py — the widget protocol a manifest DECLARES (`protocol`), read and checked once.

One block per manifest says, in the widget's own words, where one can GO inside it (`targets`: its sections and its
items, how each item is named, which handler takes it there and which reported field confirms it), what it KEEPS
(`collections`: where each one's items live, `home`, and how they are named), and what can be DONE to them (`acts`:
one of a closed set of classes, its variants pointing at the handlers of today). The class of every handler is
DERIVED from that coverage and never written twice: named by a target → `go`; named by an act → that act's class;
listed in `internal` → `internal`. Every handler is covered exactly once.

Nothing reads this block to serve a turn until the protocol's levels do: at level 0 it is declaration and its checks.
The widget resolves its own targets; this module only says what a declaration may be.
"""
from __future__ import annotations

import json as _json
from pathlib import Path as _Path

from loguru import logger

from widgets import state_decl as _decl


#: The format's own vocabulary is declared data (`widgets/protocol_schema.json`), read once: the classes (`go` is a
#: target's, `internal` the card's bookkeeping, the rest are acts; an `add`/`edit`/`remove` names its collection), the
#: kinds of target (a SECTION of closed values, an ITEM of a collection, a STEP with no value) and the keys each block
#: may carry.
_SCHEMA = _json.loads((_Path(__file__).with_name("protocol_schema.json")).read_text(encoding="utf-8"))
CLASSES = tuple(_SCHEMA["classes"])
ACT_CLASSES = tuple(_SCHEMA["act_classes"])
ITEM_CLASSES = tuple(_SCHEMA["item_classes"])
KINDS = tuple(_SCHEMA["kinds"])
KEYS = frozenset(_SCHEMA["keys"])
TARGET_KEYS = frozenset(_SCHEMA["target_keys"])
ACT_KEYS = frozenset(_SCHEMA["act_keys"])
#: The generic resolver (`widgets/refs.py`, which scores likenesses) — allowed only as the sweep's debt: a card resolves
#: its own items (plan §4).
GENERIC_RESOLVER = "refs"
#: A target that cannot be confirmed says why in at least this many characters (as `state_decl.STATIC_WHY`).
UNREADABLE_WHY = 12


def block(man: dict) -> dict:
    """The manifest's `protocol` block, {} when it declares none."""
    p = (man or {}).get("protocol")
    return p if isinstance(p, dict) else {}


def handlers_of(spec: dict) -> list[str]:
    """The handler names a target's `via` or an act's `to` names: one string, or the values of a variant map."""
    ref = spec.get("via", spec.get("to")) if isinstance(spec, dict) else None
    if isinstance(ref, str):
        return [ref]
    if isinstance(ref, list):
        return [r for r in ref if isinstance(r, str)]
    if isinstance(ref, dict):
        return [r for r in ref.values() if isinstance(r, str)]
    return []


def class_of(man: dict) -> dict[str, set[str]]:
    """{handler: the classes its coverage gives it} — exactly one each in a valid declaration."""
    p, out = block(man), {}
    for spec in (p.get("targets") or {}).values():
        for h in handlers_of(spec):
            out.setdefault(h, set()).add("go")
    for spec in (p.get("acts") or {}).values():
        for h in handlers_of(spec):
            out.setdefault(h, set()).add(str((spec or {}).get("class") or ""))
    for h in p.get("internal") or []:
        out.setdefault(str(h), set()).add("internal")
    return out


#: The reported field that says which screen a card shows: `screen`, or `view` on a card whose screens are its views.
SCREEN_FIELDS = tuple(_SCHEMA["screen_fields"])


def screen_field(man: dict) -> str:
    """The name of the card's screen field (`SCREEN_FIELDS`), "" when it reports none."""
    rep = _decl.report_fields((man or {}).get("state"))
    return next((f for f in SCREEN_FIELDS if _decl.type_of(rep.get(f))[0] == "enum"), "")


def screens_reached(man: dict) -> set[str]:
    """The screen values (`screen_field`) some target reaches: those its `done_when` confirms (`{"field":
    "report.<screen field>", "is": …}`) and those it declares it `lands_on` when the screen alone cannot confirm it."""
    out: set[str] = set()
    field = screen_field(man)
    for spec in (block(man).get("targets") or {}).values():
        out.update(s for s in ((spec or {}).get("lands_on") or []) if isinstance(s, str))
        stack = [(spec or {}).get("done_when")]
        while stack:
            c = stack.pop()
            if isinstance(c, list):
                stack.extend(c)
            elif isinstance(c, dict):
                if c.get("field") == f"report.{field}" and isinstance(c.get("is"), str) and "{" not in c["is"]:
                    out.add(c["is"])
                elif c.get("field") == f"report.{field}" and isinstance(c.get("is"), str):
                    out.update(_values_of(spec))
                stack.extend(v for v in c.values() if isinstance(v, (dict, list)))
    return out


def _values_of(target: dict) -> list[str]:
    """A section's values, the ones its `{placeholder}` in `done_when` stands for."""
    v = (target or {}).get("values")
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def _resolver_ok(r) -> bool:
    if r == GENERIC_RESOLVER:
        return True
    mod, sep, fn = str(r or "").partition(":")
    return bool(sep) and _decl.is_name(fn) and bool(mod) and all(_decl.is_name(p) for p in mod.split("/"))


def resolver_of(wid: str, target: dict):
    """The card's own function a target's `resolver` names, or None (the generic one, or not found)."""
    r = str((target or {}).get("resolver") or "")
    if r == GENERIC_RESOLVER or ":" not in r:
        return None
    from widgets import hooks
    mod, _sep, fn = r.partition(":")
    if not hooks.has(wid, fn, module=mod):
        logger.debug(f"protocol: {wid}'s resolver «{r}» is not there")
        return None
    return lambda *a, **k: hooks.call(wid, fn, *a, module=mod, wait=hooks.READ_S, strict=True, **k)


def _on(spec) -> list:
    on = (spec or {}).get("on") if isinstance(spec, dict) else None
    return [x for x in on if isinstance(x, str)] if isinstance(on, list) else []


def _names(v) -> bool:
    return isinstance(v, list) and bool(v) and all(_decl.is_name(x) for x in v)


def _target_problem(name: str, t: dict, cols: dict, targets: dict, acts: dict) -> str | None:
    if not isinstance(t, dict) or set(t) - TARGET_KEYS:
        return f"protocol.targets.{name}: an object with {sorted(TARGET_KEYS)}"
    kind = t.get("kind")
    if kind not in KINDS:
        return f"protocol.targets.{name}.kind is one of {KINDS}"
    if kind == "section" and not _names(t.get("values")):
        return f"protocol.targets.{name}: a section lists its closed `values` (names)"
    if kind == "item":
        col = cols.get(t.get("collection"))
        if col is None:
            return f"protocol.targets.{name}: an item names a declared `collection`"
        named = t.get("named_by", col.get("named_by"))
        if not _names(named) or set(named) - set(col.get("named_by") or []):
            return f"protocol.targets.{name}.named_by narrows its collection's `named_by`"
    if kind == "item" and not _resolver_ok(t.get("resolver")):
        return (f"protocol.targets.{name}.resolver names the card's own function that resolves the item "
                f"(`<module path>:<function>` inside the card), or `{GENERIC_RESOLVER}` while the sweep owes one")
    if kind != "item" and "resolver" in t:
        return f"protocol.targets.{name}: only an item is resolved; a {kind} names its values"
    if "his_own" in t and (kind != "section" or not isinstance(t["his_own"], bool)):
        return f"protocol.targets.{name}.his_own (a section that also takes his own names) is true or false"
    if t.get("under") is not None and t.get("under") not in targets:
        return f"protocol.targets.{name}.under names another target"
    hs = handlers_of(t)
    if not hs or not isinstance(t.get("via"), (str, list)):
        return f"protocol.targets.{name}.via names the handler (or handlers) that take the card there"
    if (bad := next((h for h in hs if h not in acts), None)) is not None:
        return f"protocol.targets.{name}.via «{bad}» is not one of the card's actions"
    args = t.get("args", {})
    if not isinstance(args, dict) or not all(isinstance(v, str) and v for v in args.values()):
        return f"protocol.targets.{name}.args maps a way of naming (or `value`) to the handler's payload field"
    if kind != "step" and not args:
        return f"protocol.targets.{name}.args says which payload field carries the value or the name"
    allowed = {"value"} if kind == "section" else set(t.get("named_by") or cols.get(t.get("collection"), {}).get("named_by") or [])
    if kind != "step" and set(args) - allowed:
        return f"protocol.targets.{name}.args keys are {sorted(allowed)}"
    if "with" in t and not _names(t.get("with")):
        return f"protocol.targets.{name}.with lists the handler's payload fields that narrow where it goes (a filter)"
    if len(hs) > 1:
        ons = [set(_on(acts.get(h))) for h in hs]
        if not all(ons) or any(a & b for i, a in enumerate(ons) for b in ons[i + 1:]):
            return (f"protocol.targets.{name}.via names several handlers: each declares the screens it is `on`, and "
                    f"no two share one — else they are two targets")
    if "lands_on" in t and not _names(t.get("lands_on")):
        return f"protocol.targets.{name}.lands_on lists the screens (values of its screen field) it takes the card to"
    dw, why = t.get("done_when"), t.get("done_when_unreadable")
    if ("done_when" in t) == ("done_when_unreadable" in t):
        return (f"protocol.targets.{name}: `done_when` (the reported field that confirms it, the circuit's grammar) "
                f"or `done_when_unreadable` (why the card cannot confirm it) — one of the two")
    if "done_when" in t and (not isinstance(dw, (dict, list)) or not dw):
        return f"protocol.targets.{name}.done_when is a clause of the circuit's grammar"
    if "done_when_unreadable" in t and not (isinstance(why, str) and len(why.strip()) >= UNREADABLE_WHY):
        return f"protocol.targets.{name}.done_when_unreadable says why, as a sentence"
    return None


def _act_problem(name: str, a: dict, cols: dict, acts: dict) -> str | None:
    if not isinstance(a, dict) or set(a) - ACT_KEYS:
        return f"protocol.acts.{name}: an object with {sorted(ACT_KEYS)}"
    if a.get("class") not in ACT_CLASSES:
        return f"protocol.acts.{name}.class is one of {ACT_CLASSES}"
    if a.get("class") in ITEM_CLASSES and a.get("collection") not in cols:
        return f"protocol.acts.{name}: an {a.get('class')} names the declared `collection` it acts on"
    to = a.get("to")
    if isinstance(to, dict):
        if not _decl.is_name(a.get("by")) or not to or not all(_decl.is_name(k) for k in to):
            return f"protocol.acts.{name}: variants are `by` (the field) and `to` {{variant name: handler}}"
    elif not isinstance(to, str) or "by" in a:
        return f"protocol.acts.{name}.to is one handler, or a variant map with its `by`"
    if (bad := next((h for h in handlers_of(a) if h not in acts), None)) is not None:
        return f"protocol.acts.{name}.to «{bad}» is not one of the card's actions"
    return None


def problem(man: dict) -> str | None:
    """Why a manifest's `protocol` block is wrong, or None (also None when it declares none: that is the sweep's debt,
    held by its test, not a broken manifest)."""
    if "protocol" not in (man or {}):
        return None
    p = man.get("protocol")
    if not isinstance(p, dict) or set(p) - KEYS:
        return f"protocol is an object with {sorted(KEYS)}"
    acts = man.get("actions") if isinstance(man.get("actions"), dict) else {}
    cols = p.get("collections") or {}
    if not isinstance(cols, dict):
        return "protocol.collections maps a name to {home, named_by}"
    families = set(__import__("widgets.access", fromlist=["x"]).families(man)) | {"zaelar"}
    for cname, c in cols.items():
        if not _decl.is_name(cname) or not isinstance(c, dict) or set(c) - {"home", "named_by"}:
            return f"protocol.collections.{str(cname)[:40]}: a name with {{home, named_by}}"
        if c.get("home") not in families:
            return f"protocol.collections.{cname}.home is `zaelar` or one of the connector shelves in its uses {sorted(families - {'zaelar'})}"
        if not _names(c.get("named_by")):
            return f"protocol.collections.{cname}.named_by lists how an item is named (name, number, id, …)"
        if "number" in c["named_by"] and ((man.get("collections") or {}).get(cname) or {}).get("legacy") == "<counter>":
            return f"protocol.collections.{cname}: integer ids never also offer a position (`number`): «3» names one"
    targets, p_acts = p.get("targets") or {}, p.get("acts") or {}
    if not isinstance(targets, dict) or not isinstance(p_acts, dict):
        return "protocol.targets and protocol.acts map a name to its declaration"
    for tname, t in targets.items():
        if not _decl.is_name(tname):
            return f"protocol.targets: «{str(tname)[:40]}» is not a name"
        if (bad := _target_problem(tname, t, cols, targets, acts)):
            return bad
    for aname, a in p_acts.items():
        if not _decl.is_name(aname):
            return f"protocol.acts: «{str(aname)[:40]}» is not a name"
        if (bad := _act_problem(aname, a, cols, acts)):
            return bad
    internal, card_only = p.get("internal", []), p.get("card_only", [])
    if not isinstance(internal, list) or any(h not in acts for h in internal):
        return "protocol.internal lists the card's own actions that only the card fires"
    if not isinstance(card_only, list) or not all(_decl.is_name(s) for s in card_only):
        return "protocol.card_only lists the screens only the card itself reaches"
    covered = class_of(man)
    if (twice := sorted(h for h, cs in covered.items() if len(cs) > 1)):
        return f"protocol: {twice[:5]} are covered by more than one class — each handler is ONE of {CLASSES}"
    if (bare := sorted(set(acts) - set(covered))):
        return f"protocol: {bare[:8]} are covered by no target, act or `internal` — every action has ONE class"
    return None
