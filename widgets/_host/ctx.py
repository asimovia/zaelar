"""`ctx`: everything a handler can reach. These signatures are part of the contract; there is no other door.

A door that changes something records an INTENT. The intents of a call commit together when the handler returns a success,
or not at all; within the call, a read already sees what the call wrote. A door that needs an entry in `uses` raises
`Refused` without it; one whose world does not answer raises `Failed`.
"""
from __future__ import annotations

from typing import Any, Protocol

from widgets._host.schema import DATA

JSON = Any          # None, bool, int, float, str, list, dict with string keys


class Refused(Exception):
    """The door is closed: not declared in `uses`, not granted, or not open to this kind of handler."""


class Failed(Exception):
    """The world outside did not answer, or answered an error. `str()` is a short reason for the log."""


class Conflict(Exception):
    """The row is no longer at the revision named by `if_rev`."""


#: what a widget imports from the host: `from host import Refused, Failed, Conflict`
HELPERS = DATA["errors"]


class Rows(Protocol):
    """One collection. A row is a dict: its fields, plus the host's `id` and `rev`. A connector's set, another widget's
    rows and the host's own collections are read only: their last three doors raise `Refused`."""

    def get(self, id: str) -> dict | None: ...

    def list(self, where: dict | None = None, sort: str = "", limit: int = 200) -> list[dict]:
        """`where` is equality by field. `sort` is a field, `-field` for the last first; without it, oldest first."""

    def put(self, fields: dict) -> str:
        """A new row. Returns the id the host gave it."""

    def patch(self, id: str, fields: dict, if_rev: int | None = None) -> None:
        """Changes those fields only. A row that does not exist raises `KeyError`."""

    def delete(self, id: str, if_rev: int | None = None) -> None: ...


class Ctx(Protocol):
    now: int                    # whole seconds since 1970, UTC; the same through the whole call
    zone: str                   # his zone: "Europe/Madrid"
    lang: str                   # his language: "es"
    settings: dict              # every declared setting, with his value or its default

    def rows(self, collection: str) -> Rows: ...

    def fetch(self, url: str, head: bool = False) -> dict:
        """GET, or HEAD. `{"status", "headers", "text", "blob"}`: `status` is the number, also when it is an error; `headers`
        has only `content-type`, `content-length`, `etag`, `last-modified` and `retry-after`, in small letters; the body
        is `text` when its type is text, JSON or XML, else a `blob`, and the other is `None`. A body over its limit, or
        no answer, raises `Failed`. Needs `net:<host>`, also for every redirect."""

    def connector(self, family: str, op: str, args: dict | None = None) -> JSON:
        """One of the family's READS. What leaves goes out by a `send` act, never by here. Needs `connector:<family>`."""

    def widget(self, id: str, collection: str) -> Rows:
        """Another widget's rows, read only. Needs `widget:<id>/rows/<collection>`."""

    def emit(self, event: str, facts: dict | None = None) -> None:
        """One of its own `offers.events`, to the widgets that listen."""

    def say(self, key: str, facts: dict | None = None, urgency: str = "next", valid_for: int = 3600, ring: bool = False) -> None:
        """A sentence of `i18n` told to him without his asking. `urgency` is `now` or `next`. Needs `speak`."""

    def at(self, key: str, when: int, facts: dict | None = None, label: str = "") -> None:
        """An alarm: `on` hears `time.due` at that instant, also if the machine slept. The same key moves it. `label` is
        what he hears if the widget could not be run."""

    def cancel(self, key: str) -> None:
        """Takes that alarm away. One that does not exist is not an error."""

    def media(self, blob: str) -> dict:
        """The handle of a blob that came in for this widget: `{"blob", "type", "name", "bytes", "width", "height"}`. The kit's
        `picture` paints it. No address is taken: a picture from outside comes by `fetch`."""

    def job(self, name: str, cursor: JSON = None) -> str:
        """Starts long work: the host calls `step` until it ends. Returns the id of its row in `_jobs`."""

    def t(self, key: str, facts: dict | None = None) -> str:
        """A sentence of `i18n`, in his language."""


#: door → the kind of entry it needs in `uses`, "" for none
NEEDS = {name: door["needs"] for name, door in DATA["doors"].items()}
VALUES = DATA["values"]
#: the doors that record an intent: a `view`, a `read`, a `state` or a paint never uses one
INTENTS = [name for name, door in DATA["doors"].items() if door["does"] == "intent"]
#: the doors that wait for the world: a paint never uses one
WAITS = [name for name, door in DATA["doors"].items() if door["does"] == "wait"]
ROW_READS, ROW_WRITES = DATA["row_doors"]["read"], DATA["row_doors"]["write"]
URGENCIES = DATA["urgencies"]
#: what a handler may answer: one of these shapes, and no other key
ANSWERS = {name: (answer["keys"], answer["needs"]) for name, answer in DATA["answers"].items()}
STEP_ANSWERS = DATA["step_answers"]
