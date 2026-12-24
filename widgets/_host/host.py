"""One installed widget: its folder passed by the gate, its rows, its process, and each call as one transaction."""
from __future__ import annotations

import threading
from pathlib import Path

from widgets._host import schema as S
from widgets._host.check import check
from widgets._host.ctx import ANSWERS
from widgets._host.doors import ASKS, CHANGES, PAINT, Doors, Nowhere, fitted
from widgets._host.folder import LOGIC, MANIFEST, Folder, part
from widgets._host.rules import Report
from widgets._host.runner import Broken, Runner
from widgets._host.store import Store

def _body(row: dict | None) -> dict | None:
    """The row without its revision: writing the same again changes nothing."""
    return row and {k: v for k, v in row.items() if k != "rev"}


class NotAWidget(Exception):
    """The gate refuses the folder. `found` says why, line by line."""

    def __init__(self, found: list):
        super().__init__("\n".join(map(str, found)))
        self.found = found


class Widget:
    """`inst` names the installation, which outlives its versions. `granted`: the entries of `uses` he said yes to."""

    def __init__(self, root: str | Path, store: Store, inst: str, granted: set[str] | None = None, world=None,
                 zone: str = "UTC", lang: str = "en"):
        if found := check(root):
            raise NotAWidget(found)
        folder = Folder(root, Report())
        self.manifest = folder.json[MANIFEST].value
        self.packs = {n[5:7]: v.value for n, v in folder.json.items() if n.startswith("i18n/")}
        self.store, self.inst, self.zone, self.lang = store, inst, zone, lang
        self.granted = set(part(self.manifest, "uses")) if granted is None else granted
        self.world = world or Nowhere()
        ours = self.manifest["id"].startswith(S.AUTHOR_OURS + ".")
        self.runner = Runner({n[:-3].replace("/", "."): t for n, t in folder.text.items() if n == LOGIC or n.startswith("logic/")},
                             must_seal=not ours)
        self.turn = threading.Lock()            # one call at a time: each sees what the one before left

    # ── what the host asks of it ─────────────────────────────────────────────────────────────────────────────────

    def act(self, name: str, fields: dict, now: int, call: str = "") -> dict:
        """One act. `call` is the identity of the order: the same one twice is done once."""
        spec = part(self.manifest, "acts", name)
        if not spec or S.GONE in spec:
            return {"ok": False, "error": "no_act"}
        try:
            args = fitted(spec.get("in", {}), fields, True, f"the act `{name}`")
        except ValueError as e:
            return {"ok": False, "error": "bad_fields", "facts": {"why": str(e)}}
        return self.once(call, name, args, CHANGES if spec["effect"] in ("write", "send") else ASKS, now, "act_s", spec)

    def deliver(self, event: dict, now: int, call: str) -> dict:
        """An event for `on`. `call` is the identity of the event."""
        return self.once(call, "on", [event], CHANGES, now, "event_s", {})

    def view(self, now: int, q: dict | None = None) -> dict:
        return self.paint("view", [q or {}], now)

    def state(self, now: int) -> dict:
        return fitted(self.reported(), self.paint("state", [], now), True, "`state`")

    def reported(self) -> dict:
        return {n: s for n, s in part(self.manifest, "state").items() if not (isinstance(s, dict) and s.get("per"))}

    # ── how it is run ────────────────────────────────────────────────────────────────────────────────────────────

    def paint(self, fn: str, args: list, now: int) -> dict:
        with self.turn:
            return self.run(fn, args, Doors(self, PAINT, now), S.FLOORS["act_s"][0])

    def run(self, fn: str, args, doors: Doors, budget_s: float):
        settings = {n: s["default"] for n, s in part(self.manifest, "data", "settings").items()}
        settings.update((n, v) for n, v in self.store.settings(self.inst).items() if n in settings)
        return self.runner.call({"fn": fn, "args": args, "now": doors.now, "zone": self.zone, "lang": self.lang, "settings": settings},
                                doors, budget_s)

    def once(self, call: str, fn: str, args, reach: str, now: int, budget: str, spec: dict) -> dict:
        """Runs it and commits what it asked for together with its answer, or commits nothing."""
        call = call or self.store.mint()
        with self.turn:
            if (before := self.store.answered(self.inst, call)) is not None:
                return before
            doors = Doors(self, reach, now)
            try:
                got = self.run(fn, args, doors, S.FLOORS[budget][0])
            except Broken as e:
                return {"ok": False, "error": "broken", "facts": {"why": str(e)}}
            answer = self.read(got, spec, fn)
            if answer.get("ok") and not self.proved(spec, doors):
                return {"ok": False, "error": "not_done"}
            if answer.get("ok") and reach == CHANGES:
                self.store.commit(self.inst, call, doors.changes, doors.outgoing, answer)
            return answer

    @staticmethod
    def read(got: object, spec: dict, fn: str) -> dict:
        """The answer, if it has one of the shapes of the contract. `on` may answer nothing: it went well."""
        if got is None and fn == "on":
            return {"ok": True}
        bad = {"ok": False, "error": "broken", "facts": {"why": f"`{fn}` answered none of the known shapes"}}
        if not isinstance(got, dict):
            return bad
        kind = "ask" if "ask" in got else "send" if "send" in got else "done" if got.get("ok") is True else "refused"
        if not set(got) <= set(ANSWERS[kind][0]) or kind == "send" and spec.get("effect") != "send":
            return bad
        if kind == "refused" and (got.get("ok") is not False or got.get("error") not in spec.get("errors", [])):
            return bad
        return got

    @staticmethod
    def proved(spec: dict, doors: Doors) -> bool:
        """Did what the act declares in `done` happen? It is read from the intents, never from the function's word."""
        for key, value in spec.get("done", {}).items():
            coll = key.partition(".")[2]
            stored = doors.seen.get(coll, {})
            happened = {"removed" if row is None else "changed" if id in stored else "added"
                        for (c, id), row in doors.changes.items() if c == coll and _body(row) != _body(stored.get(id))}
            if key == "job" and value not in doors.jobs or coll and value not in happened:
                return False
        return True

    def sentence(self, key: str, facts: dict | None = None) -> str:
        """A sentence of `text` in his language, or in English, with its blanks filled."""
        text = part(self.packs.get(self.lang, {}), "text").get(key) or part(self.packs["en"], "text").get(key)
        if text is None:
            raise ValueError(f"`i18n` has no text `{key}`")
        facts = facts or {}
        if isinstance(text, dict):
            text = text["one" if facts.get("n") == 1 else "other"]
        for name, value in facts.items():
            text = text.replace("{" + name + "}", str(value))
        return text

    def close(self) -> None:
        self.runner.end()
