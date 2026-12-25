"""widgets/check/ids.py — the row contract (V2-965 P3): a row is named by its id; a position is the screen's alias.

One declaration, two surfaces. A worker has no screen, so every act that touches an existing row names it by the
row's STABLE id — the `id` its collection declares, the key `rows.list` returns — and the operator's voice or hand
reaches the same act with words or a place that `refs.resolve` turns into that id against the card's `ref_index`.
What a manifest must say, read off the files (nothing runs):

    position   no act's payload declares a place (`n`, `index`) as a key
    col_id     no collection's `id` is a place
    via        an act a collection names as its `delete`/`patch` declares that collection's id as its `ref`
    ref        a closed `ref` (it names a row) is a key some collection declares as its `id`
    worker     `"worker": false` only on an act of HIS surface: a view (`view`, `on`) or the card's own bookkeeping
               (`internal`) — a data op hidden from the worker leaves it no door
    index      a widget with a closed `ref` publishes its rows in screen order (`ref_index` in data.py)

Who reads it: the install door (`static.run`, every draft — a new widget, a fork, his own), the catalog load
(`runtime`, what is ALREADY installed: a fork cut before the rule, a custom widget on an account) and the repo's shape
test (the shipped widgets, against a list of today's debts that only shrinks). A shipped widget's own debts are
inherited by its fork; anything else is new and refused at the door. An installed widget that carries a new one keeps
working for him (his screen resolves places) and loses only the offending acts on the worker's surface, said once in
the log and to the worker when it calls one — never converted by position, because a place read later names whatever
sits there now (P1's rule for stored calls).
"""
from __future__ import annotations

import ast
import json
import os

from loguru import logger

#: The payload keys that are a place on a screen, never a row's name.
PLACES = frozenset({"n", "index"})
#: What makes an act HIS surface — the only acts `"worker": false` may close (CRIT-K26): a view, the card's own
#: bookkeeping, a control of his player (`player`: what sounds on his speaker now — V2-965 P2), or an act worth only by
#: his word of this moment (`his_word`: a worker has none of it — V2-981).
HIS_SURFACE = ("view", "on", "internal", "player", "his_word")


def _manifest(folder: str) -> dict:
    try:
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as fh:
            man = json.load(fh)
        return man if isinstance(man, dict) else {}
    except (OSError, ValueError) as e:
        logger.debug(f"widgets.check.ids: manifest unreadable in {folder}: {e!r}")
        return {}


def publishes_index(folder: str) -> bool:
    """Does data.py define or re-export `ref_index` (the rows in the order the screen shows them)?"""
    try:
        with open(os.path.join(folder, "data.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
    except (OSError, SyntaxError, ValueError) as e:
        logger.debug(f"widgets.check.ids: data.py unreadable in {folder}: {e!r}")
        return False
    for n in tree.body:                                   # defined there, or bound there by an import (a re-export)
        if isinstance(n, ast.FunctionDef) and n.name == "ref_index":
            return True
        if isinstance(n, ast.ImportFrom) and any((a.asname or a.name) == "ref_index" for a in n.names):
            return True
    return False


def _ref(spec: dict) -> tuple[str, bool]:
    from widgets import refs
    declared = refs.spec_of(spec)
    return declared["key"], declared["open"]


def problems(man: dict, publishes: bool, hosts: bool = False) -> list[dict]:
    """Every breach of the row contract in one manifest: `{rule, act, say}`; `act` is "" for a widget-level one."""
    cols = {c: s for c, s in (man.get("collections") or {}).items() if isinstance(s, dict)}
    ids = {str(s.get("id") or "") for s in cols.values()} - {""}
    out: list[dict] = []
    for c, s in sorted(cols.items()):
        if s.get("id") in PLACES:
            out.append({"rule": "col_id", "act": f"@{c}", "say": f"collection `{c}` is keyed by a place "
                        f"(`{s['id']}`): key it by the row's own stable id"})
    named_by: dict[str, list[tuple[str, str]]] = {}
    for c, s in cols.items():
        for verb, act in (s.get("via") or {}).items() if isinstance(s.get("via"), dict) else ():
            if verb in ("delete", "patch") and isinstance(act, str):
                named_by.setdefault(act, []).append((c, str(s.get("id") or "")))
    closed = False
    for name, spec in sorted((man.get("actions") or {}).items()):
        if not isinstance(spec, dict):
            continue
        key, is_open = _ref(spec)
        closed = closed or bool(key and not is_open)
        for place in sorted(PLACES & set(spec.get("payload") or {})):
            out.append({"rule": "position", "act": name, "say": f"act `{name}` takes a place (`{place}`): name the "
                        f"row by its collection's id; a place is only the screen's alias (`ref_index`)"})
        for c, cid in named_by.get(name, ()):
            if cid and key != cid:
                out.append({"rule": "via", "act": name, "say": f"act `{name}` changes rows of `{c}` but its `ref` is "
                            f"`{key or 'none'}`: declare \"ref\": \"{cid}\" (the collection's id)"})
        if key and not is_open and key not in ids:
            out.append({"rule": "ref", "act": name, "say": f"act `{name}` names a row by `{key}`, which no collection "
                        f"declares as its `id`: key it by a collection's id, or declare the ref `open` when it takes "
                        f"words the widget resolves itself"})
        if spec.get("worker") is False and not any(spec.get(k) for k in HIS_SURFACE if hosts or k != "his_word"):
            out.append({"rule": "worker", "act": name, "say": f"act `{name}` is closed to the worker but is not a view "
                        f"(`view`/`on`) nor `internal`: a data op is never `\"worker\": false` — the worker reaches "
                        f"what the hand reaches"})
    if closed and not publishes:
        out.append({"rule": "index", "act": "", "say": "the widget names rows by a closed `ref` but data.py "
                    "publishes no `ref_index`: publish the rows in the order the screen shows them"})
    return out


def of_folder(folder: str) -> list[dict]:
    return problems(_manifest(folder), publishes_index(folder))      # a file: `his_word` is the host's to say, and it writes no file


def key(p: dict) -> str:
    """One breach as a stable string: `<rule>:<act>`."""
    return f"{p['rule']}:{p['act']}"


def inherited(wid: str) -> set[str]:
    """The breaches the SHIPPED widget of this id still carries (V2-965 P2 empties them): a fork may keep them."""
    from widgets import paths
    folder = os.path.join(paths.BUILTIN_ROOT, wid)
    if wid.startswith((".", "_")) or not os.path.isfile(os.path.join(folder, "manifest.json")):
        return set()
    return {key(p) for p in of_folder(folder)}


def new_in(folder: str, wid: str) -> list[dict]:
    """What a folder breaches beyond what the shipped widget of its id already does — what the door refuses."""
    old = inherited(wid)
    return [p for p in of_folder(folder) if key(p) not in old]


_LOADED: dict[tuple, frozenset] = {}


def judge(wid: str, folder: str) -> frozenset:
    """The acts of the installed widget in `folder` closed to the worker by a new breach — read once per manifest
    version and said once in the log. A folder of the engine's source is never judged here (its debts are the
    shape test's shrinking list, emptied by V2-965 P2)."""
    from widgets import paths
    if not folder or paths.is_repo_source(folder):
        return frozenset()
    try:
        sig = (folder, os.path.getmtime(os.path.join(folder, "manifest.json")))
    except OSError:
        return frozenset()
    if sig not in _LOADED:
        bad = new_in(folder, wid)
        if bad:
            logger.warning(f"widgets: «{wid}» predates the row contract (V2-965) — its row acts are closed to the "
                           f"worker until it is rebuilt: {'; '.join(p['say'] for p in bad)} ({folder})")
        _LOADED[sig] = frozenset(p["act"] for p in bad if p["rule"] in ("position", "via", "ref"))
    return _LOADED[sig]


def installed() -> dict[str, list[str]]:
    """Every installed widget outside the engine's source that breaches the contract beyond its shipped twin:
    `{id: [what]}` — the release's migration step lists them (`python -m widgets.check --installed`)."""
    from widgets import paths
    out = {}
    for wid, folder in paths.iter_folders():
        if not paths.is_repo_source(folder) and (bad := new_in(folder, wid)):
            out[wid] = [p["say"] for p in bad]
    return out


def closed_to_worker(wid: str, act: str) -> str | None:
    """Why the worker may not run `act` of the installed widget `wid`, or None. His hand and voice keep the act (his
    screen resolves the place); the worker, which has none, is told what to do instead."""
    from widgets import paths
    if act not in judge(wid, paths.dir_for(wid or "") or ""):
        return None
    return (f"«{act}» of «{wid}» names its row by a place or by a key no collection declares (the widget was built "
            f"before the row contract): a worker has no screen, so it cannot run it. Read the widget's rows "
            f"(rows.list) and use an act that takes their id, or say in your report that «{wid}» must be rebuilt.")
