"""The doors of one call, on the host's side: what a widget asks through `ctx`, allowed or refused, and nothing changed yet.

A change is an INTENT kept here. A read sees the stored rows with the intents of the same call over them. The host commits them
all when the function answers well (`host.py`), or drops them.
"""
from __future__ import annotations

import json
from typing import Protocol
from urllib.parse import urlsplit

from widgets._host import schema as S
from widgets._host.ctx import INTENTS, NEEDS, ROW_READS, ROW_WRITES, URGENCIES, WAITS, Conflict, Failed, Refused
from widgets._host.folder import part

#: what a handler may do besides reading: a paint nothing, a question may wait for the world, the rest also change
PAINT, ASKS, CHANGES = "paint", "asks", "changes"


class World(Protocol):
    """What is outside the host: the network, his accounts, other widgets. The bridge gives one; without it nothing answers."""

    def fetch(self, url: str, head: bool, hosts: list[str]) -> dict: ...
    def connector(self, family: str, op: str, args: dict) -> object: ...
    def connector_rows(self, family: str, name: str) -> dict[str, dict]: ...
    def widget_rows(self, widget: str, collection: str) -> dict[str, dict]: ...
    def media(self, inst: str, blob: str) -> dict: ...


class Doors:
    def __init__(self, widget, reach: str, now: int):
        self.w, self.m, self.reach, self.now = widget, widget.manifest, reach, now
        self.changes: dict[tuple[str, str], dict | None] = {}       # (collection, id) → the row as it will be
        self.outgoing: list[tuple[str, dict]] = []                  # what is delivered after the commit
        self.jobs: list[str] = []
        self.seen: dict[str, dict[str, dict]] = {}                  # collection → its stored rows, read once

    def __call__(self, door: list, args: list, kwargs: dict):
        name = door[0]
        if name == "rows" and len(door) == 3:
            return self.on_rows(door[1], door[2], args, kwargs)
        if name == "widget" and len(door) == 4:
            return self.others(door[1], door[2], door[3], args, kwargs)
        if name not in NEEDS or name in ("rows", "widget") or len(door) != 1:
            raise Refused(f"`ctx` has no `{name}`")
        if name in INTENTS and self.reach != CHANGES:
            raise Refused(f"`{name}` changes something, and this function does not")
        if name in WAITS and self.reach == PAINT:
            raise Refused(f"`{name}` waits for the world, and a paint does not")
        return getattr(self, "door_" + name)(*args, **kwargs)

    def entry(self, name: str) -> dict:
        """The options of an entry of `uses`, which he granted when he installed it."""
        if name not in self.w.granted:
            raise Refused(f"`{name}` is not granted")
        return part(self.m, "uses", name)

    # ── rows ─────────────────────────────────────────────────────────────────────────────────────────────────────

    def rows(self, coll: str) -> dict[str, dict]:
        """The rows of a collection as this call sees them."""
        if coll not in self.seen:
            spec = part(self.m, "data", "collections", coll)
            if coll not in part(self.m, "data", "collections") and coll not in S.HOST_COLLECTIONS:
                raise Refused(f"there is no collection `{coll}`")
            family, _, name = str(spec.get("source", "own")).removeprefix("connector:").partition(".")
            if name:
                self.entry(f"connector:{family}")
            self.seen[coll] = self.w.world.connector_rows(family, name) if name else self.w.store.rows(self.w.inst, coll)
        now = {**self.seen[coll], **{id: row for (c, id), row in self.changes.items() if c == coll}}
        return {id: row for id, row in now.items() if row is not None}

    def on_rows(self, coll: str, does: str, args: list, kwargs: dict):
        rows = self.rows(coll)
        if does in ROW_READS:
            return READS[does](rows, *args, **kwargs)
        if does not in ROW_WRITES:
            raise Refused(f"rows have no `{does}`")
        own = part(self.m, "data", "collections", coll).get("source", "own") == "own"
        if self.reach != CHANGES or coll in S.HOST_COLLECTIONS or not own:
            raise Refused(f"the rows of `{coll}` are read only here")
        return getattr(self, "row_" + does)(coll, rows, *args, **kwargs)

    def row_put(self, coll: str, rows: dict, fields: dict) -> str:
        id = self.w.store.mint()
        self.keep(coll, id, self.fitted(coll, fields, whole=True), 1)
        return id

    def row_patch(self, coll: str, rows: dict, id: str, fields: dict, if_rev: int | None = None) -> None:
        old = self.current(coll, rows, id, if_rev)
        self.keep(coll, id, {**old, **self.fitted(coll, fields, whole=False)}, old["rev"] + 1)

    def row_delete(self, coll: str, rows: dict, id: str, if_rev: int | None = None) -> None:
        if id in rows:
            self.current(coll, rows, id, if_rev)
            self.changes[coll, id] = None

    @staticmethod
    def current(coll: str, rows: dict, id: str, if_rev: int | None) -> dict:
        if id not in rows:
            raise KeyError(f"`{coll}` has no row `{id}`")
        if if_rev is not None and rows[id]["rev"] != if_rev:
            raise Conflict(f"the row `{id}` is at revision {rows[id]['rev']}")
        return rows[id]

    def keep(self, coll: str, id: str, row: dict, rev: int) -> None:
        if len(json.dumps(row, ensure_ascii=False).encode()) > S.FLOORS["row_bytes"][0]:
            raise ValueError(f"a row holds {S.FLOORS['row_bytes'][0]} bytes")
        self.changes[coll, id] = {**row, "id": id, "rev": rev}

    def fitted(self, coll: str, fields: dict, whole: bool) -> dict:
        """The fields, each of its declared type. A whole row gets `None` where an optional one is missing."""
        return fitted(part(self.m, "data", "collections", coll, "fields"), fields, whole, f"`{coll}`")

    def others(self, widget: str, coll: str, does: str, args: list, kwargs: dict):
        self.entry(f"widget:{widget}/rows/{coll}")
        if does not in ROW_READS:
            raise Refused("the rows of another widget are read only")
        return READS[does](self.w.world.widget_rows(widget, coll), *args, **kwargs)

    # ── intents ──────────────────────────────────────────────────────────────────────────────────────────────────

    def door_at(self, key: str, when: int, facts: dict | None = None, label: str = "") -> None:
        if not isinstance(key, str) or not key or not S.fits(S.Type("time"), when):
            raise ValueError("an alarm has a key and an instant in whole seconds")
        old = self.rows("_alarms").get(key, {"rev": 0})
        self.keep("_alarms", key, {"at": when, "facts": facts or {}, "label": str(label)}, old["rev"] + 1)

    def door_cancel(self, key: str) -> None:
        if key in self.rows("_alarms"):
            self.changes["_alarms", key] = None

    def door_emit(self, event: str, facts: dict | None = None) -> None:
        shape = part(self.m, "offers", "events")
        if event not in shape:
            raise Refused(f"it offers no event `{event}`")
        self.outgoing.append(("emit", {"event": event, "facts": fitted(shape[event], facts or {}, True, f"the event `{event}`")}))

    def door_say(self, key: str, facts: dict | None = None, urgency: str = "next", valid_for: int = 3600, ring: bool = False) -> None:
        most = self.entry("speak").get("per_hour")
        if urgency not in URGENCIES:
            raise ValueError(f"`urgency` is one of {', '.join(URGENCIES)}")
        if most is not None and self.w.store.spoken(self.w.inst, self.now - 3600) + sum(k == "say" for k, _ in self.outgoing) >= most:
            raise Refused(f"it may say {most} sentences in an hour")
        self.outgoing.append(("say", {"key": key, "text": self.w.sentence(key, facts), "urgency": urgency,
                                      "at": self.now, "until": self.now + int(valid_for), "ring": bool(ring)}))

    def door_job(self, name: str, cursor=None) -> str:
        id = self.w.store.mint()
        self.jobs.append(name)
        self.keep("_jobs", id, {"name": name, "state": "running", "progress": 0, "cursor": cursor, "waits": "", "tries": 0}, 1)
        return id

    # ── the rest ─────────────────────────────────────────────────────────────────────────────────────────────────

    def door_t(self, key: str, facts: dict | None = None) -> str:
        return self.w.sentence(key, facts)

    def door_fetch(self, url: str, head: bool = False) -> dict:
        if not isinstance(url, str) or any(c <= " " or c == "\\" for c in url) or urlsplit(url).scheme not in ("http", "https"):
            raise ValueError("`fetch` takes a web address")         # what two readers would take for two hosts is not one
        self.entry(f"net:{urlsplit(url).hostname}")
        return self.w.world.fetch(url, head, [e[4:] for e in self.w.granted if e.startswith("net:")])

    def door_connector(self, family: str, op: str, args: dict | None = None):
        self.entry(f"connector:{family}")
        return self.w.world.connector(family, op, args or {})

    def door_media(self, blob: str) -> dict:
        if not any(blob == v or isinstance(v, list) and blob in v for c in part(self.m, "data", "collections")
                   for row in self.rows(c).values() for v in row.values()):
            raise Refused("no row of its own holds that blob")
        return self.w.world.media(self.w.inst, blob)


def _list(rows: dict, where: dict | None = None, sort: str = "", limit: int = 200) -> list[dict]:
    got = [r for r in rows.values() if all(r.get(k) == v for k, v in (where or {}).items())]
    if sort:
        field = sort.removeprefix("-")
        there = sorted((r for r in got if r.get(field) is not None), key=lambda r: r[field], reverse=sort[0] == "-")
        got = there + [r for r in got if r.get(field) is None]
    return got[:max(0, int(limit))]


READS = {"get": lambda rows, id: rows.get(id), "list": _list}


def fitted(spec: dict, fields: object, whole: bool, what: str) -> dict:
    """`fields` against their declared types. Raises `ValueError` with the first that does not fit."""
    if not isinstance(fields, dict):
        raise ValueError(f"{what} takes an object of fields")
    for name in fields:
        if name not in spec:
            raise ValueError(f"{what} has no field `{name}`")
    out = {}
    for name, form in spec.items():
        if name in fields or whole:
            text = form["type"] if isinstance(form, dict) else form
            if not S.fits(S.parse_type(text), fields.get(name)):
                raise ValueError(f"`{name}` of {what} is not `{text}`")
            out[name] = fields.get(name)
    return out


class Nowhere:
    """No bridge: nothing outside answers."""

    def __getattr__(self, name: str):
        def closed(*_a, **_k):
            raise Failed("nothing outside answers in this host")
        return closed
