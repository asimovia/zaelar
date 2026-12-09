"""The architecture map, for the tests that check the code against it.

The map is data of the project notes (`.meshkore/assets/architecture/map/architecture-map.json`, doc
`architecture/map`), development only: the running engine never reads it. The Master and the web build read it from
there; these tests do too, and skip on a clone without the notes.

    from tests import _architecture as arch
    arch.MAP["pieces"]; arch.piece_for("voice/observer.py", "ambient")
"""

from __future__ import annotations

import json

import pytest

from tests import _project

PATH = _project.ROOT / ".meshkore" / "assets" / "architecture" / "map" / "architecture-map.json"
UNMAPPED = "unmapped"

if not PATH.is_file():
    pytest.skip(_project.ABSENT, allow_module_level=True)

MAP: dict = json.loads(PATH.read_text(encoding="utf-8"))


def _index() -> dict:
    files: dict[str, list] = {}
    dirs: dict[str, object] = {}
    emits: dict[str, set] = {}
    for p in MAP.get("pieces") or []:
        pid = p.get("id")
        if not pid:
            continue
        emits[pid] = set(p.get("emits") or [])
        for path in p.get("paths") or []:
            path = str(path).strip("/")
            (files if path.endswith(".py") else dirs).setdefault(path, []).append(pid)
    routes: dict[str, object] = {}
    for path, val in (MAP.get("emitters") or {}).items():
        if path.startswith("_"):
            continue
        path = str(path).strip("/")
        if path.endswith(".py"):
            routes[path] = val
        else:
            dirs[path] = val
    return {"files": files, "routes": routes, "dirs": sorted(dirs.items(), key=lambda kv: -len(kv[0])), "emits": emits}


_IDX = _index()


def known(piece: str) -> bool:
    return piece in _IDX["emits"]


def _choose(val, kind: str):
    if isinstance(val, str):
        return val
    if isinstance(val, dict):
        return val.get(kind) or val.get("*")
    if isinstance(val, list) and val:
        emits = _IDX["emits"]
        return (next((c for c in val if kind and kind in emits.get(c, ())), None)
                or next((c for c in val if emits.get(c)), None) or val[0])
    return None


def _entry(rel: str):
    if rel in _IDX["routes"]:
        return _IDX["routes"][rel]
    if rel in _IDX["files"]:
        return _IDX["files"][rel]
    for d, val in _IDX["dirs"]:
        if rel == d or rel.startswith(d + "/"):
            return val
    return None


def piece_for(rel: str, kind: str = "") -> str:
    """The piece of an event of `kind` emitted from engine file `rel` (`UNMAPPED` when the map does not draw it).
    Order: the emitters table's exact file, then a piece's own file, then the deepest folder of either. The Master
    does the same at read time (`cloud/backoffice/src/pieceOf.js`)."""
    return _choose(_entry(rel), kind) or UNMAPPED


def of_event(ev: dict) -> str:
    """The piece an event stands for as the Master reads it: its declared `piece` if the map draws it, else the one
    of its source module."""
    pc = str(ev.get("piece") or "")
    if pc:
        return pc if known(pc) else UNMAPPED
    return piece_for(str(ev.get("piece_src") or ""), str(ev.get("kind") or "")) if ev.get("piece_src") not in (None, "", "?") else UNMAPPED
