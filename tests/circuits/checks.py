"""A check is data: where to read (`of`), which rows (`where`), which field (`path`), and what must hold.

    {"of": "widget:musica", "path": "yt.paused", "is": true}
    {"of": "tasks", "where": {"playbook": "message"}, "path": "0.state", "in": ["done"]}
    {"of": "sent", "len": 1}
    {"of": "turn", "path": "reply", "has": "Ferrer"}
    {"of": "events", "where": {"kind": "alert"}, "len": 0}
    {"any": [<check>, <check>]}

`of`: `widget:<id>` (its data), `tasks` (the rows), `sent` (what the messaging double accepted), `turn` (the last
answer of the text door), `events` (the engine's stream since the step began), `doors` (the consequences that
passed a door in this step, as `door[:widget:action]` strings). One operator per check; `has`/`lacks` look for a
text anywhere in the value, case-blind.
"""
from __future__ import annotations

import json


def door_key(ev: dict) -> str:
    """`widget.data:musica:play`, `worker.spawn`, `music` — one consequence, named."""
    parts = [str(ev.get("door") or ev.get("label") or "")]
    if ev.get("widget"):
        parts += [str(ev["widget"]), str(ev.get("action") or "")]
    return ":".join(p for p in parts if p)


def doors(events: list[dict]) -> list[str]:
    return [door_key(e) for e in events if e.get("kind") == "consequence" and e.get("verdict") == "pass"
            and not e.get("dry")]


def _path(value, path: str):
    for part in [p for p in str(path or "").split(".") if p]:
        if isinstance(value, list):
            try:
                value = value[int(part)]
            except (ValueError, IndexError):
                return None
        elif isinstance(value, dict):
            value = value.get(part)
        else:
            return None
    return value


def _matches(row, where: dict) -> bool:
    if not isinstance(row, dict):
        return False
    for k, want in where.items():
        got = row.get(k)
        if isinstance(want, list):
            if got not in want:
                return False
        elif isinstance(want, str) and want.startswith("~"):
            if want[1:].lower() not in str(got or "").lower():
                return False
        elif got != want:
            return False
    return True


def read(chk: dict, snap) -> object:
    """The value a check is about. `snap(source)` reads one source, fresh."""
    of = str(chk.get("of") or "")
    value = snap(of)
    if "where" in chk:
        value = [r for r in (value or []) if _matches(r, chk["where"])]
    return _path(value, chk["path"]) if chk.get("path") else value


def _text(value) -> str:
    return (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)).lower()


def holds(chk: dict, snap) -> tuple[bool, str]:
    if "any" in chk:                                   # one of several ways the same effect can show
        got = [holds(c, snap) for c in chk["any"]]
        return any(ok for ok, _ in got), "none of: " + " | ".join(what for _, what in got)
    value = read(chk, snap)
    name = chk.get("of", "?") + (f"[{chk['where']}]" if chk.get("where") else "") + (f".{chk['path']}" if chk.get("path") else "")
    shown = _text(value)[:160]
    if "is" in chk:
        return value == chk["is"], f"{name} = {shown} (want {chk['is']!r})"
    if "in" in chk:
        return value in chk["in"], f"{name} = {shown} (want one of {chk['in']})"
    if "len" in chk:
        n = len(value) if isinstance(value, (list, dict, str)) else 0
        return n == chk["len"], f"{name} has {n} (want {chk['len']})"
    if "min" in chk:
        n = len(value) if isinstance(value, (list, dict, str)) else 0
        return n >= chk["min"], f"{name} has {n} (want ≥{chk['min']})"
    if "has" in chk:
        return str(chk["has"]).lower() in _text(value), f"{name} holds «{chk['has']}»: {shown}"
    if "lacks" in chk:
        return str(chk["lacks"]).lower() not in _text(value), f"{name} must not hold «{chk['lacks']}»: {shown}"
    if "truthy" in chk:
        return bool(value) is bool(chk["truthy"]), f"{name} = {shown} (want {'something' if chk['truthy'] else 'nothing'})"
    return False, f"{name}: a check with no operator"


def undeclared(seen: list[str], may: list[str]) -> list[str]:
    """The consequences of a step that nothing declared. `may` entries are prefixes (`widget.data:musica`)."""
    return sorted({d for d in seen if not any(d == m or d.startswith(m + ":") for m in may)})
