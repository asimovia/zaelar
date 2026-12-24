"""One installed widget: its folder passed by the gate, its rows, its process, and each call as one transaction."""
from __future__ import annotations

import ast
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

FAILURES, WITHIN_S = 3, 600                     # so many in so long, and it is suspended
NOT_ITS_FAULT = ("Refused", "Failed", "Conflict")       # the world said no: the widget did not break
STEP_TRIES = 3          # a step that breaks is tried again; what it had asked for never happened


def _body(row: dict | None) -> dict | None:
    """The row without its revision: writing the same again changes nothing."""
    return row and {k: v for k, v in row.items() if k != "rev"}


class NotAWidget(Exception):
    """The gate refuses the folder. `found` says why, line by line."""

    def __init__(self, found: list):
        super().__init__("\n".join(map(str, found)))
        self.found = found


class Widget:
    """`inst` names the installation, which outlives its versions. `author`: who made it, as the installation knows it and never as the
    folder says; only ours may run without a wall. `granted`: the entries of `uses` he said yes to; with none said,
    none. `suspended`: it broke too often, and nothing of it runs until it is opened again."""

    def __init__(self, root: str | Path, store: Store, inst: str, *, author: str, granted: frozenset[str] | set[str] = frozenset(), world=None,
                 zone: str = "UTC", lang: str = "en"):
        if found := check(root):
            raise NotAWidget(found)
        folder = Folder(root, Report())
        self.manifest = folder.json[MANIFEST].value
        self.packs = {n[5:7]: v.value for n, v in folder.json.items() if n.startswith("i18n/")}
        self.store, self.inst, self.zone, self.lang = store, inst, zone, lang
        self.granted = granted
        self.world = world or Nowhere()
        if (said := self.manifest["id"].partition(".")[0]) != author:
            raise NotAWidget([f"the folder says it is by `{said}`, and it was installed as `{author}`'s"])
        self.runner = Runner({n[:-3].replace("/", "."): t for n, t in folder.text.items() if n == LOGIC or n.startswith("logic/")},
                             must_seal=author != S.AUTHOR_OURS)
        self.hears = any(isinstance(n, ast.FunctionDef) and n.name == "on" for n in folder.python[LOGIC].body)
        self.failures: list[int] = []
        self.suspended = False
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
        return self.once(call, name, args, CHANGES if spec["effect"] == "write" else ASKS, now, "act_s", spec)

    def trial(self, name: str, fields: dict, now: int) -> tuple[dict, dict]:
        """What the act would answer and change, with nothing kept."""
        spec = part(self.manifest, "acts", name)
        try:
            args = fitted(spec.get("in", {}), fields, True, f"the act `{name}`")
        except ValueError as e:
            return {"ok": False, "error": "bad_fields", "facts": {"why": str(e)}}, {}
        with self.turn:
            if self.suspended:
                return {"ok": False, "error": "suspended"}, {}
            doors = Doors(self, CHANGES if spec["effect"] == "write" else ASKS, now)
            try:
                got = self.read(self.run(name, args, doors, S.FLOORS["act_s"][0]), spec, name)
            except Broken as e:
                return {"ok": False, "error": "broken", "facts": {"why": str(e)}}, {}
        if got.get("ok") and not self.proved(spec, doors):
            return {"ok": False, "error": "not_done"}, {}
        return got, doors.changes

    def undo(self, call: str, now: int) -> bool:
        """Takes back what an act changed, its alarms with it, and tells the widget. False when it is too late."""
        with self.turn:
            back = self.store.undo(self.inst, call)
        if back:
            self.deliver({"type": "undone", "act": back[0], "rows": back[1]}, now, f"undone:{call}")
        return back is not None

    def deliver(self, event: dict, now: int, call: str, spent: tuple[str, str] | None = None,
                instead: list | None = None) -> dict:
        """An event for `on`, and for the jobs that wait for one of its type. `call` is the identity of the event;
        `spent`, the row of the host that goes with it; `instead`, what is told if the widget could not take it: it is spent all the same."""
        got = {"ok": True}
        if self.hears:
            got = self.once(call, "on", [event], CHANGES, now, "event_s", {}, {spent: None} if spent else {})
            if spent and got.get("error") in ("broken", "suspended"):
                self.store.commit(self.inst, call, {spent: None}, instead or [], got)
        elif spent:
            self.store.commit(self.inst, call, {spent: None}, [], got)
        waiting = {("_jobs", id): {**job, "state": "running", "waits": "", "rev": job["rev"] + 1}
                   for id, job in self.store.rows(self.inst, "_jobs").items() if job["waits"] == event["type"]}
        if waiting and self.store.answered(self.inst, f"wakes:{call}") is None:
            self.store.commit(self.inst, f"wakes:{call}", waiting, [], {"ok": True})
        return got

    def beat(self, now: int) -> None:
        """What time brings: each alarm that is due, the oldest first, and one step of each job that goes on. An alarm is brought
        once: if the widget breaks on it, he hears its label."""
        due = sorted((a for a in self.store.rows(self.inst, "_alarms").values() if a["at"] <= now), key=lambda a: a["at"])
        for a in due:
            event = {"type": "time.due", "key": a["id"], "at": a["at"], "facts": a["facts"], "late": now - a["at"]}
            self.deliver(event, now, f"due:{a['id']}:{a['at']}:{a['rev']}", ("_alarms", a["id"]),
                         [("say", {"key": "", "text": a["label"] or self.name(), "urgency": "now", "at": now, "until": now + WITHIN_S, "ring": True})])
        for id, job in self.store.rows(self.inst, "_jobs").items():
            if job["state"] == "running" and not self.suspended:
                self.step(id, job, now)

    def step(self, id: str, job: dict, now: int) -> None:
        """One step: what it wrote and its cursor commit together, so that a restart goes on from the last."""
        def after(got: dict) -> tuple[dict, list]:
            if "cursor" in got:
                row = {**job, "cursor": got["cursor"], "progress": got.get("progress", job["progress"]), "tries": 0,
                       "waits": got.get("wait", ""), "state": "waiting" if "wait" in got else "running"}
                return row, []
            row = {**job, "state": "done" if got["ok"] else "failed", "progress": 1 if got["ok"] else job["progress"]}
            return row, [("job", {"id": id, "name": job["name"], **got})]

        call = f"step:{id}:{job['rev']}"
        given = {k: job[k] for k in ("id", "name", "cursor", "progress")}
        got = self.once(call, "step", [given], CHANGES, now, "event_s", {}, after=after, of=("_jobs", id, job["rev"]))
        if got.get("error") == "broken":        # nothing of the step is left; the third time it is the end
            last = job["tries"] >= STEP_TRIES - 1
            row = {**job, "tries": job["tries"] + 1, "state": "failed" if last else "running", "rev": job["rev"] + 1}
            self.store.commit(self.inst, call, {("_jobs", id): row}, [("job", {"id": id, "name": job["name"], **got})] if last else [], got)

    def view(self, now: int, q: dict | None = None) -> dict:
        return self.paint("view", [q or {}], now)

    def state(self, now: int) -> dict:
        return fitted(self.reported(), self.paint("state", [], now), True, "`state`")

    def reported(self) -> dict:
        return {n: s for n, s in part(self.manifest, "state").items() if not (isinstance(s, dict) and s.get("per"))}

    # ── how it is run ────────────────────────────────────────────────────────────────────────────────────────────

    def paint(self, fn: str, args: list, now: int) -> dict:
        with self.turn:
            if self.suspended:
                raise Broken("Suspended", "it broke too often")
            try:
                return self.run(fn, args, Doors(self, PAINT, now), S.FLOORS["act_s"][0])
            except Broken as e:
                self.broke(e.kind, now)
                raise

    def broke(self, kind: str, now: int) -> None:
        """One failure of its own more. The third in ten minutes stops it alone, and he is told."""
        if kind in NOT_ITS_FAULT:
            return
        self.failures = [t for t in self.failures if t > now - WITHIN_S] + [now]
        if len(self.failures) >= FAILURES and not self.suspended:
            self.suspended = True
            self.runner.end()
            self.store.commit(self.inst, self.store.mint(), {}, [("suspended", {"until": now + 86400})], {"ok": True})

    def run(self, fn: str, args, doors: Doors, budget_s: float):
        settings = {n: s["default"] for n, s in part(self.manifest, "data", "settings").items()}
        settings.update((n, v) for n, v in self.store.settings(self.inst).items() if n in settings)
        return self.runner.call({"fn": fn, "args": args, "now": doors.now, "zone": self.zone, "lang": self.lang, "settings": settings},
                                doors, budget_s)

    def once(self, call: str, fn: str, args, reach: str, now: int, budget: str, spec: dict, first: dict | None = None,
             after=None, of: tuple | None = None) -> dict:
        """Runs it and commits what it asked for together with its answer, or commits nothing. `first`: rows of the host that change
        before it runs. `after(answer)`: the row of the host that changes with its answer, `of` that place, and what is told."""
        call = call or self.store.mint()
        with self.turn:
            if (before := self.store.answered(self.inst, call)) is not None:
                return before
            if self.suspended:
                return {"ok": False, "error": "suspended"}
            doors = Doors(self, reach, now)
            doors.changes.update(first or {})
            try:
                answer, kind = self.read(self.run(fn, args, doors, S.FLOORS[budget][0]), spec, fn), "Shape"
            except Broken as e:
                answer, kind = {"ok": False, "error": "broken", "facts": {"why": str(e)}}, e.kind
            if answer.get("error") == "broken":
                if fn != "step":                        # a step has its own tries
                    self.broke(kind, now)
                return answer
            if answer.get("ok") and not self.proved(spec, doors):
                return {"ok": False, "error": "not_done"}
            if after:
                row, told = after(answer)
                doors.changes = doors.changes if answer.get("ok", True) else {}         # a step that refuses leaves nothing of its own
                doors.changes[of[0], of[1]] = {**row, "rev": of[2] + 1}
                self.store.commit(self.inst, call, doors.changes, doors.outgoing + told if answer.get("ok", True) else told, answer)
            elif answer.get("ok") and reach == CHANGES:
                self.store.commit(self.inst, call, doors.changes, doors.outgoing, answer, fn if spec else "")
            return answer

    @staticmethod
    def read(got: object, spec: dict, fn: str) -> dict:
        """The answer, if it has one of the shapes of the contract. `on` may answer nothing: it went well."""
        if got is None and fn == "on":
            return {"ok": True}
        bad = {"ok": False, "error": "broken", "facts": {"why": f"`{fn}` answered none of the known shapes"}}
        if not isinstance(got, dict):
            return bad
        if fn == "step" and "cursor" in got:
            return got if set(got) <= {"cursor", "progress", "wait"} and got.get("wait", "time") in S.EVENTS else bad
        if fn == "step":
            spec = {"errors": [got.get("error")]}               # it is told to the job, not to him: any code will do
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

    def name(self) -> str:
        return (self.packs.get(self.lang) or self.packs["en"])["name"]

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
