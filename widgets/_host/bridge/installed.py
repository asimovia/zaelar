"""One installed widget, answering the questions the present core asks a card by name (`@answers`)."""
from __future__ import annotations

import json
import os
import re
import shutil
import time
import unicodedata

from loguru import logger

from widgets._host import schema as S
from widgets._host.bridge import alarms, asks, before, catalog, doubts, mail, moves, sends, told
from widgets._host.folder import MANIFEST, part
from widgets._host.host import Widget
from widgets._host.runner import Broken
from widgets._host.store import Store

NO_ROW = "none"                         # an id nobody has: the widget says in its own words that there is none
_COPIED = ("id", "rev")
NAMED = 60                              # rows of a connector he may name: the last he saw


def _stamp(folder: str) -> tuple:
    return tuple(sorted((p, os.path.getmtime(os.path.join(d, p))) for d, _, names in os.walk(folder) for p in names if "__pycache__" not in d))


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold()))


def answers(fn):
    """The present core asks for it by its name."""
    fn.answers = True
    return fn


class Live:
    def __init__(self, inner: str, folder: str, place: str):
        from nucleo.runtime_ids import new_id
        from widgets import store
        self.inner, self.folder, self.place, self.stamp = inner, folder, place, _stamp(folder)
        self.lock = store.mutating(inner)               # the card's own lock: every action already comes holding it
        path = os.path.join(place, "rows.db")
        self.new = not os.path.exists(path)
        self.rows = Store(path, lambda: new_id(inner[:3]))
        with open(os.path.join(folder, MANIFEST), encoding="utf-8") as fh:
            uses = set(part(json.load(fh), "uses"))
        # `paths.contract_dir` gives only a folder that ships with the engine: it is ours, and granted what it asks for
        self.widget = Widget(folder, self.rows, inner, author=S.AUTHOR_OURS, granted=uses,
                             world=mail.World(self.rows, inner))
        self.mail = f"connector:{mail.FAMILY}" in uses
        self.outside = any(u.startswith(("connector:", "net:")) for u in uses)
        self.man = self.widget.manifest
        self.colls = list(part(self.man, "data", "collections"))
        self.own = [c for c in self.colls if part(self.man, "data", "collections", c).get("source", "own") == "own"]
        self.sending = doubts.sends_by_a_road(self.man)
        self.back: dict[str, float] = {}                # row → when the bin was found to hold it, and give it back
        self.asked: dict[str, list[str]] = {}           # call → the digests of what its question said
        self.said_as = {catalog.said_name(inner, n, a, self.widget.packs["en"]): n for n, a in self.man["acts"].items() if S.GONE not in a}
        with self.lock:
            if self.new:
                self._bring()
            self.settle()

    def stale(self, folder: str) -> bool:
        return folder != self.folder or not os.path.exists(os.path.join(self.place, "rows.db")) or (
            os.path.getmtime(os.path.join(folder, MANIFEST)) != dict(self.stamp).get(MANIFEST))

    def close(self) -> None:
        self.widget.close()
        self.rows.close()

    def _bring(self) -> None:
        """What he had in the card this one takes the place of, once; the old file stays beside, as it was."""
        from widgets import store
        old = before.OLD.get(self.inner)
        kept = os.path.join(self.place, "state.json")
        if old and os.path.isfile(kept):
            shutil.copy2(kept, os.path.join(self.place, "before_contract.json"))
            for act, fields in old(store.load(self.inner, {}), int(time.time())):
                if not (got := self.widget.act(act, fields, int(time.time()))).get("ok"):
                    logger.warning(f"widgets: {self.inner} did not take what the old card held: {got}")

    def now(self) -> int:
        from config import settings
        from i18n import runtime
        self.widget.zone, self.widget.lang = settings.user_zone() or "UTC", runtime.active_code() or "en"
        return int(time.time())

    # ── after each change ────────────────────────────────────────────────────────────────────────────────────────

    def settle(self) -> None:
        """What a change leaves to do: its clocks, what it says, and the copy the present core reads."""
        from widgets import store
        now = self.now()
        jobs: dict[str, int] = {}
        for _ in range(3):                              # a cancelled alarm is told to the widget, which may set another
            jobs, cancelled = alarms.follow(self.inner, self.rows.rows(self.inner, "_alarms"), self.name)
            for a in cancelled:
                event = {"type": "time.cancelled", "key": a["id"], "facts": a["facts"]}
                self.widget.deliver(event, now, f"cancelled:{a['id']}:{a['at']}:{a['rev']}", ("_alarms", a["id"]))
            if not cancelled:
                break
        was = self.sending and doubts.there(self.inner)
        store.save(self.inner, self.copy(now, jobs))
        if self.sending and doubts.there(self.inner) != was:
            from nucleo import pending_work
            from widgets import runtime
            runtime.invalidate()                        # the acts about them are offered, or no longer
            pending_work.forget_cache()
        self.tell(now)

    def copy(self, now: int, jobs: dict[str, int]) -> dict:
        pending = self.rows.rows(self.inner, "_alarms").values()
        return {**{c: list(self.rows.rows(self.inner, c).values()) for c in self.own},
                "_alarms": [{"id": a["id"], "at": a["at"], "label": a["label"] or self.name(a), "job": jobs.get(a["id"])} for a in pending],
                **({doubts.OUTBOX: doubts.rows(self), asks.ORDERS: asks.orders(self)} if self.sending else {}), "_state": self.state(now)}

    def rows_of(self, coll: str) -> dict[str, dict]:
        """The rows he may name: its own, or the last he saw of a connector's."""
        return self.rows.rows(self.inner, coll) if coll in self.own else self.rows.letters.rows(self.inner, mail.account(), latest=NAMED)

    def hear(self) -> int:
        """Tells the widget what its connector said, each once, and leaves what that changed. One it breaks on is not told again."""
        those = self.rows.letters.heard(self.inner)
        if not those:
            return 0
        with self.lock:
            now = self.now()
            for number, event, facts in those:
                self.widget.deliver({"type": "connector", "family": mail.FAMILY, "event": event, "facts": facts}, now, f"heard:{number}")
                self.rows.letters.told(number)
            self.settle()
        return len(those)

    def state(self, now: int) -> dict:
        """What it says of itself; nothing while it cannot say it."""
        try:
            return self.widget.state(now) if part(self.man, "state") else {}
        except (Broken, ValueError) as e:
            logger.warning(f"widgets: {self.inner} does not say its state ({e})")
            return {}

    def tell(self, now: int) -> None:
        for number, _, kind, body in self.rows.waiting():
            if kind == "suspended":
                body = {**body, "text": self.in_words("suspended"), "urgency": "next", "ring": False}
            if kind in ("say", "suspended", "host"):
                told.tell(self.name(), self.inner, number, body, now, lambda n=number: self.rows.delivered(n))
            else:                                       # an event for other widgets, or the end of a job: nobody listens yet
                self.rows.delivered(number)

    def name(self, _alarm: dict | None = None) -> str:
        return self.widget.name()

    def in_words(self, what: str, /, **facts: str) -> str:
        """What the host says of a widget, in his language: the widget has no word for it."""
        from i18n import runtime
        text = runtime.text(f"widgets.host.{what}")
        for name, value in {"name": self.name(), **facts}.items():
            text = text.replace("{" + name + "}", value)
        return text

    def alarm(self, id: str) -> dict | None:
        return self.rows.rows(self.inner, "_alarms").get(id)

    def beat(self, at: int) -> None:
        """An alarm is due. The scheduler counts whole seconds and may be a little early: it is as if it were time."""
        with self.lock:
            self.widget.beat(max(self.now(), at))
            self.settle()

    def keep_up(self) -> bool:
        """Now and then: a clock that is missing, an alarm whose time went by and nobody brought, a sentence still to be told.
        False when there was nothing to look at."""
        due = self.rows.rows(self.inner, "_alarms").values()
        if not due and not self.rows.waiting():
            return False
        with self.lock:
            now = self.now()
            if any(a["at"] < now - alarms.LATE_S and not alarms.waits(self.inner, a) for a in due):
                self.widget.beat(now)
            self.settle()
        return True

    # ── what an act is about ─────────────────────────────────────────────────────────────────────────────────────

    def of(self, action: str) -> str:
        """The widget's own act behind a name the generated manifest gives."""
        return catalog.stop_act(self.man) if action == catalog.STOP else self.said_as.get(action, action)

    def ends(self, action: str) -> bool:
        """An act of the host on what nobody knows about."""
        return self.sending and action in doubts.ENDS

    def calls(self, action: str, payload: dict) -> tuple[list[dict], dict | None]:
        """The fields of each call this order is, or the refusal. Without a row, it is the only one there can be, or it asks which and
        does nothing: whoever left the row out may have been told one. Only the bridge's own `_stop` is for all that run."""
        every, action = action == catalog.STOP, self.of(action)
        act = self.man["acts"].get(action)
        if not act:
            return [], self.said({"ok": False, "error": "no_act"})
        key, coll = catalog.id_field(act)
        payload = {} if every else dict(payload or {})
        if key and payload.get(key) is None:            # his words come under the name the generated manifest gave it
            payload[key] = payload.get(catalog.ref_key(self.man, coll)[0])
        fields = {n: _read(S.type_of(t), payload.get(n)) for n, t in act.get("in", {}).items()}
        if not key:
            return [fields], None
        rows = self.rows_of(coll)
        if fields[key] is not None and coll not in self.own:
            rows = {**self.rows.letters.rows(self.inner, mail.account(), [str(fields[key])]), **rows}
        meant = list(rows)
        if fields[key] is not None:
            meant = self.called(coll, str(fields[key]), rows)
            if len(meant) == 1 or not meant and str(fields[key]).casefold() not in self.any_one(coll):
                return [{**fields, key: meant[0]} if meant else fields], None
            if not meant:                               # «the timer», and each has a name of its own: it names none
                fields[key], meant = None, list(rows)
        if fields[key] is None and S.type_of(act["in"][key]).optional:
            return [fields], None
        if act["effect"] == "read" and coll not in self.own and rows:     # to try each would be to ask the connector for each
            return [], self.which(coll, [rows[i] for i in meant], fields[key] is not None)
        tried = {i: self.widget.trial(action, {**fields, key: i}, self.now())[0] for i in meant}
        can = [i for i, got in tried.items() if got.get("ok") or "send" in got or got.get("error") == "bad_fields"]
        if len(can) == 1 or can and every:
            return [{**fields, key: i} for i in can], None
        if can:
            return [], self.which(coll, [rows[i] for i in can], fields[key] is not None or catalog.changed_in(act)[1] == "removed")
        first = next(iter(tried.values()), None) or self.widget.trial(action, {**fields, key: NO_ROW}, self.now())[0]
        return [], self.said(first)

    def called(self, coll: str, said: str, rows: dict[str, dict]) -> list[str]:
        """The rows he calls so: by the id, by the name each is shown with, or by the option of a question, which tells two alike apart."""
        if said in rows:
            return [said]
        self.now()                                      # they are shown in his language of this moment
        shown, said = self.index(coll, list(rows.values())), said.casefold()
        exact = [r["id"] for r in shown if said == _option(r).casefold()]
        return exact[:1] or [r["id"] for r in shown if said == r["label"].casefold()]

    def any_one(self, coll: str) -> set[str]:
        """The words for any row of a collection."""
        return {part(p, "collections", coll).get("one", coll).casefold() for p in self.widget.packs.values()}

    def label(self, coll: str) -> str:
        return catalog.label_field(part(self.man, "data", "collections", coll))

    def which(self, coll: str, rows: list[dict], waits: bool) -> dict:
        from widgets import contract
        if coll not in self.own:
            from nucleo import untrusted
            untrusted.seen()                            # their names are in what is answered
        rows = self.index(coll, rows)
        said = [r["label"] for r in rows]
        if len(set(said)) < len(said):                  # two alike are told apart by what they hold
            said = [_option(r) for r in rows]
        no = {"ok": False, "error": contract.SELECTOR_MISSING, "message": contract._spoken("; ".join(said[:5])), "options": [_option(r) for r in rows]}
        if waits or not self.he_named(coll, rows):      # several called so, an act that removes, or one he did not say: nothing more until he does
            return {**no, **contract.ASKS_WHICH}
        # the call left out the row he did say: as a question to him, the core held the call that put it right
        return {**no, "detail": f"his words name one of these: call again with it in `{catalog.ref_key(self.man, coll)[0]}`"}

    def he_named(self, coll: str, shown: list[dict]) -> bool:
        """His last words hold the whole name of one of these rows, accents too («te» is not «té»). The word for any row names none."""
        from nucleo import his_words
        said, anyone = _words(" ".join(his_words.since(0)[-1:])), self.any_one(coll)
        return any((name := _words(r["label"])) and name <= said for r in shown if r["label"].casefold() not in anyone)

    def said(self, got: dict) -> dict:
        """An answer of the widget as the present doors read one: its facts beside `ok`, a refusal with its sentence."""
        if "message" in got:                            # the host's own refusal has its words
            return got
        facts = got.get("facts") or {}
        if self.outside and _has_words(facts):          # it may hold what a stranger wrote: it is told as that, whatever it says
            from nucleo import untrusted
            facts = untrusted.fence_tree(facts)
        if got.get("ok"):
            return {"ok": True, **facts}
        if got["error"] == "suspended":
            return {"ok": False, "error": "suspended", "message": self.in_words("suspended")}
        packs = self.widget.packs
        words = part(packs.get(self.widget.lang) or {}, "errors").get(got["error"]) or part(packs["en"], "errors").get(got["error"])
        if not words:
            logger.warning(f"widgets: {self.inner} did not do it: {got}")
        return {"ok": False, "error": got["error"], **({"message": words} if words else {}), **({"detail": facts["why"]} if "why" in facts else {})}

    # ── the questions by name ────────────────────────────────────────────────────────────────────────────────────

    @answers
    def view_data(self, q: str = "") -> dict:
        try:
            view = self.widget.view(self.now(), {})
        except Broken as e:
            if not self.sending:
                raise
            logger.warning(f"widgets: {self.inner} shows nothing ({e})")    # how an order of his ended is known all the same
            view = {}
        return {**view, **({asks.ORDERS: asks.orders(self)} if self.sending else {})}

    @answers
    def apply_action(self, action: str, payload: dict) -> dict:
        asked, action = action, self.of(action)
        with self.lock:
            now = self.now()
            if self.ends(action):
                return doubts.end(self, action, payload)
            if asks.leaves(self, action):
                return asks.go(self, action, dict(payload or {}))
            if moves.changes(self.man, action):
                got = moves.go(self, action, payload)
            elif action == catalog.UNDO:
                got = self.undo(now)
            else:
                calls, refused = self.calls(asked, payload)
                if refused:
                    return refused
                group, before = self.rows.mint(), self.marked()
                done = [self.widget.act(action, f, now, f"{group}/{n}") for n, f in enumerate(calls)]
                got = self.said(next((d for d in done if not d.get("ok")), done[0]))
                if len(done) > 1 and got["ok"]:
                    got = {"ok": True, "n": len(done)}
                if got["ok"] and self.man["acts"][action]["effect"] == "write":
                    got = {"ok": True, **self.did(before), **got}
            self.settle()
            return got

    def undo(self, now: int) -> dict:
        """The last order that changed something here, all of it."""
        act, calls = self.rows.last(self.inner)
        if calls and (got := moves.undo(self, calls[0])):
            if got["ok"]:
                self.widget.undo(calls[0], now)         # it is taken off the list; his mailbox not answering leaves it there
            return got
        before = self.marked()
        back = [self.widget.undo(c, now) for c in calls]
        if not any(back):
            return {"ok": False, "error": "nothing_to_undo"}
        after = self.marked()                           # what it left: «undone» alone was taken for the act itself, done again
        there = {"there_again": len(after.keys() - before.keys()), "gone": len(before.keys() - after.keys())}
        return {"ok": True, "undone": self.hint(act), "n": sum(back), **{k: v for k, v in there.items() if v}}

    def marked(self) -> dict[str, int]:
        """Every row by id, with its revision."""
        return {i: r["rev"] for c in self.own for i, r in self.rows.rows(self.inner, c).items()}

    def did(self, before: dict[str, int]) -> dict:
        """What an order changed, counted from the rows. Never what its act is said to do, nor a row's name: a name may come from
        outside, and in this sentence it was obeyed."""
        after = self.marked()
        counts = {"added": len(after.keys() - before.keys()), "removed": len(before.keys() - after.keys()),
                  "changed": sum(before[i] != after[i] for i in after.keys() & before.keys())}
        said = ", ".join(f"{n} {how}" for how, n in counts.items() if n)
        return {"did": said} if said else {}

    def hint(self, act: str) -> str:
        return part(self.widget.packs["en"], "acts", act).get("hint", act)

    @answers
    def would_refuse(self, action: str, payload: dict) -> dict | None:
        asked, action = action, self.of(action)
        if self.ends(action):
            return doubts.meant(self, payload)[1]
        if asks.leaves(self, action):
            with self.lock:
                return asks.would(self, action, dict(payload or {}))[1]
        act = self.man["acts"].get(action)
        if not act or act["effect"] == "read":
            return None
        if moves.changes(self.man, action):
            with self.lock:
                return moves.refused(self, action, payload)
        with self.lock:
            calls, refused = self.calls(asked, payload)
            if refused:
                return refused
            got = next((g for f in calls if not (g := self.widget.trial(action, f, self.now())[0]).get("ok")), None)
            return got and self.said(got)

    @answers
    def spec_call(self, action: str, payload: dict):
        """The same call, with the row it is about and the revision it will leave: what is read afterwards to know it was done."""
        if action == catalog.STOP:                      # about no row in particular: its answer says it
            return action, payload
        action = self.of(action)
        if self.ends(action):
            return action, {**(payload or {}), **({doubts.KEY: ids} if (ids := doubts.meant(self, payload)[0]) else {})}
        if asks.leaves(self, action):
            return action, payload
        if moves.changes(self.man, action):
            with self.lock:
                return action, moves.bound(self, action, payload)
        act = self.man["acts"].get(action)
        key, coll = catalog.id_field(act) if act else ("", "")
        if not key:
            return action, payload
        with self.lock:
            out = []
            for fields in self.calls(action, payload)[0]:
                changes = {} if act["effect"] == "read" else self.widget.trial(action, fields, self.now())[1]
                row = changes.get((coll, fields[key]))
                out.append({**payload, **{k: v for k, v in fields.items() if v is not None}, **({"rev": row["rev"]} if row else {})})
        return action, out[0] if len(out) == 1 else out or payload

    # ── what the core asks before something leaves ───────────────────────────────────────────────────────────────

    @answers
    def confirm_values(self, action: str, payload: dict) -> dict:
        with self.lock:
            if moves.changes(self.man, action):
                return moves.question(self, action, payload)
            return asks.values(self, action, dict(payload or {})) if asks.leaves(self, action) else {}

    @answers
    def radius(self, action: str, payload: dict) -> int | None:
        """How much of what it would do could not be undone, for the acts that change his account. Of any other it says nothing."""
        with self.lock:
            return moves.radius(self, action, payload) if moves.changes(self.man, action) else None

    @answers
    def bound(self, action: str, payload: dict, review: bool = False) -> dict:
        with self.lock:
            if moves.changes(self.man, action):
                return moves.bound(self, action, payload)
            return asks.bound(self, action, dict(payload or {}), review) if asks.leaves(self, action) else dict(payload or {})

    @answers
    def consent_scope(self, action: str, payload: dict) -> dict:
        with self.lock:
            return {"class": asks.kind(self, action, dict(payload or {}))} if asks.leaves(self, action) else {}

    @answers
    def recipients_of(self, action: str, payload: dict) -> list[str]:
        with self.lock:
            return [a for it in asks.would(self, action, dict(payload or {}))[0] for a in sends.road(it).who(it["part"])] if asks.leaves(self, action) else []

    @answers
    def pending_rows(self) -> list[dict]:
        """What waits for his word, which every turn reads whether or not he heard the question."""
        return doubts.waiting(self) if self.sending else []

    @answers
    def ref_index(self) -> list[dict]:
        return [r for c in self.colls for r in self.index(c, list(self.rows_of(c).values()))]

    def index(self, coll: str, rows: list[dict]) -> list[dict]:
        """The rows as he may name them, the oldest first, with what tells two alike apart."""
        if coll == doubts.OUTBOX:
            return doubts.index(self, rows)
        spec = part(self.man, "data", "collections", coll)["fields"]
        kinds = {n: S.type_of(f).name for n, f in spec.items()}
        key, _ = catalog.ref_key(self.man, coll)
        one = part(self.widget.packs.get(self.widget.lang) or self.widget.packs["en"], "collections", coll).get("one", coll)
        says = self.label(coll)
        if coll not in self.own:                        # the words of a stranger, by which he names a row: none of them closes a fence
            from nucleo import untrusted
            rows = [untrusted.neutralize_tree(r) for r in rows]
        return [{"id": r["id"], "field": key, "label": str(r.get(says) or one), "no": n,
                 "hint": ", ".join(f"{f} {_short(kinds[f], r[f])}" for f in spec if f != says and r.get(f) is not None)}
                for n, r in enumerate(rows, 1)]

    @answers
    def facts(self, order: dict, known: dict, data: dict) -> dict:
        return dict(data.get("_state") or {})

    @answers
    def surface_acts(self, data: dict) -> bool:
        return False                                    # its state is the host's: a screen only paints it

    @answers
    def blank(self) -> dict:
        """His reset: every row goes, but those of a collection that is his."""
        with self.lock:
            colls = part(self.man, "data", "collections")
            gone = {(c, i): None for c in self.own if not colls[c].get("his") for i in self.rows.rows(self.inner, c)}
            gone.update({("_alarms", i): None for i in self.rows.rows(self.inner, "_alarms")})
            if gone:
                self.rows.commit(self.inner, self.rows.mint(), gone, [], {"ok": True})
            self.settle()
            return self.copy(self.now(), {})


def _option(row: dict) -> str:
    return f"{row['label']} ({row['hint']})"


def _read(t: S.Type, value):
    """A value as whoever fills a form writes it, in its declared type when it plainly is one."""
    if isinstance(value, str):
        value = value.strip()
        if not value and t.optional or not value and t.name == "id":
            return None
        if t.name in ("int", "duration", "time") and value.lstrip("-").isdigit():
            return int(value)
    if isinstance(value, float) and value.is_integer() and t.name in ("int", "duration", "time"):
        return int(value)
    return value


def _has_words(value) -> bool:
    """Is there text in it, at any depth?"""
    return isinstance(value, str) or isinstance(value, (list, dict)) and any(map(_has_words, value.values() if isinstance(value, dict) else value))


def _short(kind: str, value) -> str:
    if kind == "time":
        when = time.localtime(value)
        return time.strftime("%H:%M:%S" if when[:3] == time.localtime()[:3] else "%Y-%m-%d %H:%M", when)
    if kind == "duration":
        return f"{value // 60}:{value % 60:02d}"
    return str(value)[:40]
