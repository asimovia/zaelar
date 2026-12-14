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


# ── The README's generated blocks ───────────────────────────────────────────────────────────────────────────────
# `README.md` shows two copies of owned data: the architecture drawing (owner: this map's `views.architecture`) and the
# model table (owner: `config/models.default.json`). Each sits between `<!-- generated: tests/_architecture.py <fn> -->`
# and `<!-- /generated -->`; `test_the_architecture_map_matches_the_code.py` requires the block to equal what these
# functions render, and its failure prints the block to paste. Nothing writes the README: the test compares.

def _mm(text: str) -> str:
    return str(text).replace('"', "#quot;").replace("|", "#124;")


def _box(label: str) -> str:
    head, sep, tail = str(label).partition(" — ")
    return _mm(f"{head}<br/>{tail}" if sep else head)


def readme_mermaid(view: str = "architecture") -> str:
    """The README's architecture drawing: the map's view `view`, rendered as a mermaid flowchart."""
    v = MAP["views"][view]
    names = {p["id"]: p.get("name") or p["id"] for p in (MAP.get("pieces") or []) + (MAP.get("external") or [])
             + (MAP.get("planned") or [])} | {z["id"]: z.get("name") or z["id"] for z in MAP.get("zones") or []}
    dashed = ("decided", "retiring")
    lines = ["```mermaid", "flowchart LR"]
    frame = v["frame"]
    inner = [(i, names.get(i, i), None) for i in v.get("inside") or []]
    inner += [(b["id"], b["label"], b.get("status")) for b in v["outside"] if b.get("in_frame")]
    outer = [(b["id"], b["label"], b.get("status")) for b in v["outside"] if not b.get("in_frame")]
    lines.append(f'    subgraph {frame["id"]}["{_box(frame["label"])}"]')
    lines += [f'        {i}["{_box(label)}"]' + (f":::{st}" if st in dashed else "") for i, label, st in inner]
    lines.append("    end")
    lines += [f'    {i}["{_box(label)}"]' + (f":::{st}" if st in dashed else "") for i, label, st in outer]
    for e in v["edges"]:
        a, b = (e["to"], e["from"]) if e["dir"] == "b>a" else (e["from"], e["to"])
        arrow = "-.->" if e.get("status") in dashed else "-->"
        if e["dir"] == "both":
            arrow = "<" + arrow
        label = f'|"{_mm(e["label"])}"|' if e.get("label") else ""
        lines.append(f"    {a} {arrow}{label} {b}")
    used = {st for _, _, st in inner + outer if st in dashed}
    lines += [f"    classDef {st} stroke-dasharray: 5 5" for st in dashed if st in used]
    lines.append("```")
    return "\n".join(lines)


def _rung(seat: dict | None) -> str:
    if not seat or seat.get("provider") in (None, "", "off"):
        return "off" if seat else "—"
    return f'`{seat["provider"]}`' + (f' · `{seat["model"]}`' if seat.get("model") else "")


def _keys(*seats) -> str:
    keys = list(dict.fromkeys(s["key_env"] for s in seats if s and s.get("key_env")))
    return " · ".join(f"`{k}`" for k in keys) or "—"


def readme_models() -> str:
    """The README's model table: every service of `config/models.default.json`, its optional lead rung on a row of its
    own, then its default and its stand-in."""
    table = json.loads((_project.ENGINE / "config" / "models.default.json").read_text(encoding="utf-8"))
    rows = ["| Piece | Default | Stand-in | Key |", "|---|---|---|---|"]
    for svc in table["services"].values():
        head, sep, tail = str(svc.get("label", "")).partition(" — ")
        piece = f"**{head}**" + (f" — {tail}" if sep else "")
        if svc.get("lead"):
            rows.append(f'| {piece} · lead, when its key is set | {_rung(svc["lead"])} | — | {_keys(svc["lead"])} |')
        rows.append(f'| {piece} | {_rung(svc.get("titular"))} | {_rung(svc.get("failover"))} '
                    f'| {_keys(svc.get("titular"), svc.get("failover"))} |')
    return "\n".join(rows)
