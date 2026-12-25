"""What the present engine reads of a widget, written from its `widget.json` and its words. Nobody edits it: it is made each time
the folder changes, and it goes away with the bridge.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from conversation.ports import ADD, EDIT, REMOVE
from widgets import paths
from widgets._host import schema as S
from widgets._host import catalog as tables
from widgets._host.bridge import asks, before, doubts, moves, sends
from widgets._host.folder import MANIFEST, part
from widgets.brief import TAKES_MAX

ID_CLASS = dict(zip(S.DATA["done"]["rows.<collection>"]["values"], (ADD, EDIT, REMOVE)))      # what a row went through, in the core's classes
MOUNTS = ("play", "resume")             # these verbs set something going again: he sees it
STOP = "_stop"                          # the bridge's own act, for his «stop» of everything; no widget can declare the name
UNDO = "undo"                           # the host's own act, in every widget that changes something
PAIR_MAX = 31                           # `<inner id>.<act>`: the longest the present judge of his words answers whole
_WIDTH, _HEIGHT = 380, 300              # the size a card opens at, unless its smallest is bigger
_AROUND_W, _AROUND_H = 32, 76           # what the card draws around the frame: its margins and its bar


class Unfit(Exception):
    """A widget the contract takes and this engine cannot hold."""


def packs(folder: str | Path) -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((Path(folder) / "i18n").glob("*.json"))}


def changed_in(act: dict) -> tuple[str, str]:
    """`(collection, added | changed | removed)` of what the act says it does to its rows; empty when it says none."""
    for key, value in act.get("done", {}).items():
        kind, _, coll = key.partition(".")
        if kind == "rows":
            return coll, value
    return "", ""


def id_field(act: dict) -> tuple[str, str]:
    """`(field, collection)` of the row of its own an act is about."""
    for name, text in act.get("in", {}).items():
        t = S.type_of(text)
        if t.name == "id" and not t.widget:
            return name, t.collection
    return "", ""


def row_field(act: dict) -> tuple[str, str, bool]:
    """`(field, collection, whether it may be several)` of the rows an act is about."""
    for name, text in act.get("in", {}).items():
        t = S.type_of(text)
        one = t.item if t.name == "list" else t
        if one and one.name == "id" and not one.widget:
            return name, one.collection, one is not t
    return "", "", False


def label_field(spec: dict) -> str:
    """The field a row of the collection is called by."""
    return (spec.get("says") or list(spec["fields"]))[0]


def ref_key(man: dict, coll: str) -> tuple[str, str]:
    """`(the key his words fill, the contract's own)` for a row of `coll`. A model shown rows by name sends the name: the key is
    the name's field, and `id` where an act of the collection takes that field for something else."""
    about = [(a, id_field(a)) for a in man["acts"].values()]
    own = next((k for _, (k, c) in about if c == coll), "id")
    said = label_field(part(man, "data", "collections", coll))
    return (own if any(said in a.get("in", {}) for a, (_, c) in about if c == coll) else said), own


def said_name(inner: str, name: str, act: dict, en: dict) -> str:
    """The name the present core gives an act that removes and does not say what: `remove_<one of its rows>`; empty for the rest.
    Called `stop`, his bare «stop» removed what he meant to hold."""
    coll, change = changed_in(act)
    if change != "removed" or name not in S.VERBS:
        return ""
    said = "remove_" + re.sub(r"[^a-z0-9]+", "_", part(en, "collections", coll).get("one", coll).lower()).strip("_")
    return said if len(f"{inner}.{said}") <= PAIR_MAX else ""


def stop_act(man: dict) -> str:
    """The act his «stop» runs while the widget is active: holding before ending."""
    return next((a for a in ("pause", "stop") if a in man["acts"]), "") if S.ACTIVE in part(man, "state") else ""


def manifest(folder: str | Path, in_doubt: bool = True) -> dict:
    """As the present core reads one. With nothing `in_doubt`, the acts about it are there and not offered."""
    inner, root = Path(folder).name, Path(folder)
    man = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    words = packs(root)
    en = words["en"]
    acts = {n: a for n, a in man["acts"].items() if S.GONE not in a and a["effect"] != "view"}
    out = {n: _act(inner, n, a, part(en, "acts", n), part(man, "data", "collections"), ref_key(man, id_field(a)[1])[0] if id_field(a)[1] else "")
           for n, a in acts.items()}
    said = {n: name for n, a in acts.items() if (name := said_name(inner, n, a, en))}
    out.update({name: out[n] for n, name in said.items()})
    out.update({n: {**out[n], "internal": True} for n in said})     # its own frame still asks by the contract's name
    changing = [n for n in acts if moves.changes(man, n)]
    out.update({n: {**out[n], **moves.spec(acts[n])} for n in changing})
    if changing or any(a["effect"] == "write" for a in acts.values()):
        out[UNDO] = {"direct": True, "hint": "takes back the last change made here, whatever it was", "payload": {},
                     "desc": "Takes back the last change made in this widget.",
                     "done_when": {"door": "answer", "reads": "the host puts the rows back together, or says it could not"}}
    sending = doubts.sends_by_a_road(man)
    if sending:
        if taken := sorted({*doubts.ENDS, asks.AGAIN} & acts.keys() | {asks.ORDERS} & part(man, "data", "collections").keys()):
            raise Unfit(f"names of the host: {', '.join(taken)}")
        out.update(doubts.acts(in_doubt))
        kinds = {n: tables.CONNECTORS[r[0]]["sends"][r[1]]["kind"] for n, a in acts.items() if a["effect"] == "send" and (r := doubts.road(a)) in sends.ROADS}
        out.update({n: {**out[n], **asks.spec(inner, kind, acts[n].get("in", {}))} for n, kind in kinds.items()})
        out[asks.AGAIN] = asks.again(inner, next(iter(kinds.values())), in_doubt)
    if stop_act(man):
        out[STOP] = {"direct": True, "internal": True, "hint": "stops all that runs here", "payload": {}, "desc": "Stops all that runs in this widget.",
                     "done_when": {"door": "answer", "reads": "the host says how many it stopped"}}
    if long := [f"{inner}.{n}" for n in out if len(f"{inner}.{n}") > PAIR_MAX]:
        raise Unfit(f"longer than {PAIR_MAX}: {', '.join(long)}")
    colls = {n: _collection(inner, c) for n, c in part(man, "data", "collections").items()}
    small = part(man, "screen", "min").get("compact", [0, 0])
    small = [small[0] + _AROUND_W, small[1] + _AROUND_H]
    names = [w for p in words.values() for w in (p["name"], *p.get("aliases", []))]
    return {
        "id": inner, "version": man["version"], "owner": "Zaelar", "licence": "SUL-1.0", "security": "standard",
        "icon": "icon.svg", "entry": "widget.js", "screens": "shared", "contract": man["contract"],
        "name": en["name"], "names": {lang: p["name"] for lang, p in words.items()},
        "title": en["name"], "aliases": list(dict.fromkeys(names)), "description": en["about"], "whenToUse": en["about"],
        "size": {"w": max(_WIDTH, small[0]), "h": max(_HEIGHT, small[1])}, "min": {"w": small[0], "h": small[1]},
        "state": _state(man, said), "actions": out, "protocol": _protocol(
            acts, part(man, "data", "collections"), said, bool(stop_act(man)), before.CLASSES.get(inner) if paths.is_repo_source(str(root)) else None, sending, changing),
        "positional": False,                    # its rows wear no number: a place in the list was made up, and was another row
        # with a clock of its own, the start leaves its alarms alone (`later_migrate`)
        "collections": {**colls, **({doubts.OUTBOX: doubts.collection(inner), asks.ORDERS: asks.collection(inner)} if sending else {}), "_alarms": {"id": "id", "label": "label", "clock": "job", "fields": {"label": "what rings"}, "ops": []}},
    }


def _act(inner: str, name: str, act: dict, words: dict, colls: dict, named: str) -> dict:
    fields = {n: S.type_of(t) for n, t in act.get("in", {}).items()}
    hint = words.get("hint") or name.replace("_", " ")      # only an act of the screen has none: nobody else chooses it
    out = {"direct": act["effect"] != "send", "hint": hint, "desc": hint.capitalize() + ".",
           "payload": {named if n == id_field(act)[0] else n: _says(t, colls) for n, t in fields.items()}}
    if act.get("hand") == "screen":
        out["internal"] = True
    if types := {n: k for n, t in fields.items() if (k := _kind(t))}:
        out["types"] = types
    key, _ = id_field(act)
    if key:                                 # without it the host finds the only one there can be, or asks which
        out["ref"] = {"key": named, "optional": True}
    needed = [n for n, t in fields.items() if not t.optional and t.name != "id"]
    if needed:
        out["fills"] = needed
    if takes := _takes(out["payload"], {n for n, said in out["payload"].items() if n != named and not said.startswith("optional")}):
        out["takes"] = takes
    coll, change = changed_in(act)
    if act["effect"] == "read":
        out.update(view=True, effects=["output.answer"], done_when={"door": "answer", "reads": "its answer is the product"})
    elif coll:
        row = {"added": {"expect": "added"}, "removed": {"expect": "absent", "where": {"id": "{%s}" % key}},
               "changed": {"expect": "present", "where": {"id": "{%s}" % key, "rev": "{rev}"}}}[change]
        out["done_when"] = {"widget": inner, "collection": coll, **row}
        if change == "added" or name in MOUNTS:
            out["effects"] = ["present.mount"]
    return out


def _takes(payload: dict, asked: set) -> str:
    """The fields of an act in few characters, for the line every turn carries: what must come first, «?» on what may be left out. A
    name is whole or it is not there, and «…» says there are more."""
    names = sorted((n if n in asked else n + "?" for n in payload), key=lambda n: n.endswith("?"))
    while len(said := ", ".join(names)) > TAKES_MAX:
        names = [n for n in names if n != "…"][:-1] + ["…"]
    return said


def _says(t: S.Type, colls: dict) -> str:
    """A field in a few words, for who fills it."""
    said = {"text": f"text, {t.size} characters at most", "int": f"whole number, {t.low} to {t.high}", "enum": " | ".join(t.words),
            "id": f"the name or the id of one of {t.collection}", "time": "seconds since 1970", "date": "YYYY-MM-DD", "duration": "seconds"}.get(t.name, t.name)
    if t.name == "list" and t.item:
        said = f"list, {t.size} at most: {_says(t.item, colls)}"
    return f"optional: {said}" if t.optional else said


def _kind(t: S.Type):
    return {"bool": "bool", "int": "int", "list": "list"}.get(t.name) or (list(t.words) if t.name == "enum" else None)


def _collection(inner: str, spec: dict) -> dict:
    return {"id": "id", "prefix": inner[:3], "label": label_field(spec), "ops": ["list"],
            "fields": {n: (f["type"] if isinstance(f, dict) else f) for n, f in spec["fields"].items()}}


def _state(man: dict, said: dict) -> dict:
    report = {}
    for name, spec in part(man, "state").items():
        if isinstance(spec, dict) and spec.get("per"):
            continue
        t = S.type_of(spec)
        kind = {"bool": "bool", "int": f"int:{t.low}-{t.high}", "enum": "enum:" + "|".join(t.words), "text": f"text:{min(t.size, 60)}"}.get(t.name)
        if kind:
            report[name] = {"type": kind, "follows": name}
            if t.name == "bool" or t.name == "int" and t.low == 0:
                report[name]["rest"] = t.name == "int" and 0       # at nothing, it takes no words of the state's line
    if (act := stop_act(man)) and S.ACTIVE in report:
        report[S.ACTIVE]["stop"] = {"act": STOP, "when": True, "said": said.get(act, act)}
    if not report:
        return {"static": "it declares no state of its own"}
    return {"order": {n: f"_state.{n}" for n in report}, "report": report}


def _protocol(acts: dict, colls: dict, said: dict, stops: bool, was: dict | None = None, sending: bool = False, changing: list = ()) -> dict:
    """What each act does, by class: the present core reads his words against it. A widget that takes the
    place of an old card has its classes from there (`was`, of `before.CLASSES`), and what is new in it is what it does. In any
    other, a verb of the host handles work in course, but for one that removes what is `his`."""
    out = {}
    screen = [n for n, a in acts.items() if a.get("hand") == "screen"]
    for name, act in acts.items():
        coll, change = changed_in(act)
        if name in screen:
            continue
        if act["effect"] == "read":
            out[name] = {"class": "read", "to": name}
        elif coll and (name not in was if was is not None else
                       name not in S.VERBS or change == "removed" and (name not in S.ENDS_WORK or colls[coll].get("his"))):
            out[name] = {"class": ID_CLASS[change], "collection": coll, "to": name}
        elif was and name in was:
            out[name] = {"class": was[name], "to": name}
        else:
            out[name] = {"class": "control", "to": name}
        if name in said:
            out[name].update(by=id_field(act)[0], to={name: name, said[name]: said[name]})
    for name in changing:                   # a change of what is his: his words are read before it runs
        out[name] = {"class": REMOVE if moves.way(acts[name])[1] == "trash" else EDIT, "collection": row_field(acts[name])[1], "to": name}
    if changing or any(a["effect"] == "write" for a in acts.values()):
        out[UNDO] = {"class": "control", "to": UNDO}
    if sending:
        out.update(doubts.classes(EDIT))
    return {"collections": {n: {"home": "zaelar", "named_by": ["id", "name"]} for n in [*colls, *[doubts.OUTBOX, asks.ORDERS] * sending]}, "targets": {}, "acts": out, "internal": [*screen, *[STOP] * stops]}
