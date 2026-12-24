"""`widget.json` against the schema: keys, types, names, and that everything named exists."""
from __future__ import annotations

import keyword

from widgets._host import catalog, schema as S
from widgets._host.folder import MANIFEST, Folder, part

TAKEN = set(S.HANDLERS) | {S.MIGRATIONS, "ctx", "host", "logic"}


class Manifest:
    def __init__(self, folder: Folder):
        self.at, self.m = folder.manifest, folder.manifest.value
        self.report = folder.report

    def bad(self, code: str, path: tuple, what: str, fix: str) -> None:
        self.report.add(code, MANIFEST, self.at.line(*path), what, fix)

    # ── the shape ────────────────────────────────────────────────────────────────────────────────────────────────

    def closed(self, value: object, table: dict, path: tuple, where: str) -> dict:
        """The value as an object that has only the keys of `table`, and all the required ones."""
        if not isinstance(value, dict):
            self.bad("W201", path, f"{where} is not an object", f"it holds {', '.join(table)}")
            return {}
        for k in value:
            if k not in table:
                self.bad("W201", path + (k,), f"{where} has no key `{k}`", f"its keys are {', '.join(table)}")
        for k, (needed, says) in table.items():
            if needed and k not in value:
                self.bad("W202", path, f"{where} lacks `{k}`", f"add it: {says}")
        return value

    def objects(self, value: object, path: tuple, where: str) -> dict:
        if not isinstance(value, dict):
            self.bad("W201", path, f"{where} is not an object", "write `{}` when it is empty")
            return {}
        return value

    def words(self, value: object, path: tuple, where: str) -> list:
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            self.bad("W201", path, f"{where} is not a list of names", 'write `["one", "two"]`')
            return []
        return value

    def flag(self, holder: dict, key: str, path: tuple) -> None:
        if key in holder and not isinstance(holder[key], bool):
            self.bad("W201", path + (key,), f"`{key}` is not true or false", "write true, or leave it out")

    def type(self, text: object, path: tuple) -> S.Type | None:
        try:
            kind = S.parse_type(text)
        except S.BadType as e:
            self.bad("W204", path, str(e), "write the type as the table of types says")
            return None
        inner = kind.item or kind
        if inner.name == "id":
            self._refers(inner, path)
        return kind

    def _refers(self, kind: S.Type, path: tuple) -> None:
        if kind.widget:
            entry = f"widget:{kind.widget}/rows/{kind.collection}"
            if entry not in part(self.m, "uses"):
                self.bad("W208", path, f"an id of `{kind.widget}` that `uses` does not name", f'add `"{entry}": {{}}` to `uses`')
        elif kind.collection not in part(self.m, "data", "collections"):
            self.bad("W208", path, f"there is no collection `{kind.collection}`", "name one of `data.collections`")

    def field(self, value: object, table: dict, path: tuple, where: str) -> tuple[S.Type | None, dict]:
        """A field written short (`"text:40"`) or as an object."""
        if isinstance(value, str) and "default" not in table:
            return self.type(value, path), {}
        got = self.closed(value, table, path, where)
        kind = self.type(got["type"], path + ("type",)) if "type" in got else None
        self.formers(got, path, where)
        return kind, got

    def names(self, holder: dict, path: tuple, what: str, limit: str = "fields") -> None:
        most = S.LIMITS[limit][0]
        if len(holder) > most:
            self.bad("W102", path, f"{len(holder)} {limit}", f"there is room for {most}")
        for n in holder:
            if not S.is_name(n) or (what == "argument" and (keyword.iskeyword(n) or n == "ctx")):
                self.bad("W205", path + (n,), f"`{n}` is no name for a {what}", "2 to 32 small letters, digits or `_`; for a field of an act, not a word of Python")

    def formers(self, holder: dict, path: tuple, where: str) -> None:
        if "was" in holder:
            self.words(holder["was"], path + ("was",), f"`was` of {where}")

    def unique_was(self, holder: dict, path: tuple) -> None:
        """A former name leads to one place: it is neither alive nor claimed twice."""
        seen = set(holder)
        for name, spec in holder.items():
            for old in part({"x": spec}, "x").get("was") or []:
                if isinstance(old, str) and old in seen:
                    self.bad("W205", path + (name, "was"), f"`{old}` already leads somewhere", "a former name belongs to one thing")
                seen.add(old) if isinstance(old, str) else None

    # ── key by key ───────────────────────────────────────────────────────────────────────────────────────────────

    def run(self) -> None:
        m = self.closed(self.m, S.TOP, (), "`widget.json`")
        self.identity(m)
        self.uses(m.get("uses", {}))
        self.data(m.get("data", {}))
        self.state(m.get("state", {}))
        self.acts(m.get("acts", {}))
        if "time" in m:
            t = self.closed(m["time"], S.TIME, ("time",), "`time`")
            self.flag(t, "always", ("time",))
            if "every" in t and (S.seconds(t["every"]) or 0) < S.FLOORS["period_s"][0]:
                self.bad("W201", ("time", "every"), f"`{t['every']}` is not a period of a minute or more", 'write it `"15m"`')
        self.screen(m.get("screen", {}) if "screen" in m else None)
        self.offers(m.get("offers", {}))

    def identity(self, m: dict) -> None:
        for key, well, fix in (("id", S.is_widget_id, "write it `author.name`, small letters"),
                               ("version", S.is_version, 'write it `"1.0.0"`'), ("contract", lambda v: S.is_version(v, 2), f'write `"{S.MAJOR}.{S.MINOR}"`')):
            if key in m and not well(m[key]):
                self.bad("W205" if key == "id" else "W201", (key,), f"`{key}` is not well written", fix)
            elif key == "contract" and key in m:
                major, minor = map(int, m[key].split("."))
                if major != S.MAJOR or minor > S.MINOR:
                    self.bad("W203", (key,), f"it asks for contract {m[key]} and this host runs {S.MAJOR}.{S.MINOR}",
                             "update the host, or ask for what it runs")

    def uses(self, value: object) -> None:
        for entry, options in self.objects(value, ("uses",), "`uses`").items():
            path = ("uses", entry)
            head, _, rest = entry.partition(":")
            allowed: tuple = ()
            if entry == "speak":
                allowed = S.USES["speak"][0]
                n = part({"o": options}, "o").get("per_hour")
                top = S.LIMITS["per_hour"][0]
                if not S.fits(S.Type("int", low=1, high=top), n):
                    self.bad("W202", path, "`speak` needs `per_hour`", f"a number from 1 to {top}")
            elif head == "net" and S.is_host_name(rest):
                pass
            elif head == "connector" and rest:
                if rest not in catalog.CONNECTORS:
                    self.bad("W208", path, f"there is no connector `{rest}`", f"there are {', '.join(catalog.CONNECTORS)}")
            elif head == "widget" and self._other(rest):
                pass
            else:
                self.bad("W201", path, f"`uses` has no entry `{entry}`", f"its entries are {', '.join(S.USES)}")
            for k in self.objects(options, path, f"`{entry}`"):
                if k not in allowed:
                    self.bad("W201", path + (k,), f"`{entry}` has no option `{k}`", "write `{}`" if not allowed else f"it has {', '.join(allowed)}")

    @staticmethod
    def _other(rest: str) -> bool:
        bits = rest.split("/")
        return len(bits) == 3 and bool(S.is_widget_id(bits[0])) and bits[1] in ("rows", "event") and bool(S.is_name(bits[2]))

    def data(self, value: object) -> None:
        d = self.closed(value, S.KEPT, ("data",), "`data`") if "data" in self.m else {}
        if "shape" in d and not S.fits(S.Type("int", low=1, high=10**6), d["shape"]):
            self.bad("W201", ("data", "shape"), "`shape` is not a whole number from 1", "write 1, and raise it with each migration")
        colls = self.objects(d.get("collections", {}), ("data", "collections"), "`collections`")
        self.names(colls, ("data", "collections"), "collection", "collections")
        self.unique_was(colls, ("data", "collections"))
        for name, spec in colls.items():
            self.collection(name, spec, ("data", "collections", name))
        settings = self.objects(d.get("settings", {}), ("data", "settings"), "`settings`")
        self.names(settings, ("data", "settings"), "setting")
        self.unique_was(settings, ("data", "settings"))
        for name, spec in settings.items():
            path = ("data", "settings", name)
            kind, got = self.field(spec, S.SETTING, path, f"the setting `{name}`")
            if kind and "default" in got and not S.fits(kind, got["default"]):
                self.bad("W210", path + ("default",), f"the default of `{name}` is not a value of its type", "write one that is")

    def collection(self, name: str, spec: object, path: tuple) -> None:
        c = self.closed(spec, S.COLLECTION, path, f"the collection `{name}`")
        fields = self.objects(c.get("fields", {}), path + ("fields",), "`fields`")
        self.names(fields, path + ("fields",), "field")
        self.unique_was(fields, path + ("fields",))
        for f, kind in fields.items():
            if f in S.ROW_KEYS:
                self.bad("W205", path + ("fields", f), f"`{f}` is the host's, in every row", "name the field otherwise")
            self.field(kind, {k: v for k, v in S.FIELD.items() if k != "from"}, path + ("fields", f), f"the field `{f}`")
        for f in self.words(c.get("says", []), path + ("says",), "`says`"):
            if f not in fields:
                self.bad("W208", path + ("says",), f"`says` names `{f}`, which is not a field", "name one of `fields`")
        self.flag(c, "his", path)
        self.formers(c, path, f"`{name}`")
        source = c.get("source", "own")
        if source != "own":
            family, _, chosen = str(source).removeprefix("connector:").partition(".")
            sets = catalog.CONNECTORS.get(family, {}).get("sets", {})
            if not str(source).startswith("connector:") or chosen not in sets:
                self.bad("W208", path + ("source",), f"there is no source `{source}`", "write `own` or `connector:<family>.<set>`")
            elif f"connector:{family}" not in part(self.m, "uses"):
                self.bad("W208", path + ("source",), f"`uses` does not name `connector:{family}`", f'add `"connector:{family}": {{}}`')

    def state(self, value: object) -> None:
        fields = self.objects(value, ("state",), "`state`")
        self.names(fields, ("state",), "state field")
        for name, spec in fields.items():
            _, got = self.field(spec, S.STATE, ("state", name), f"the state field `{name}`")
            self.flag(got, "private", ("state", name))
            if "per" in got and got["per"] != "screen":
                self.bad("W201", ("state", name, "per"), f"`per` is not `{got['per']}`", 'write `"screen"`, or leave it out')

    def screen(self, value: object) -> None:
        if value is None:
            return
        s = self.closed(value, S.SCREEN, ("screen",), "`screen`")
        sizes = {k: (True, "`[width, height]`") for k in S.SIZES}
        for size, pair in (self.closed(s["min"], sizes, ("screen", "min"), "`min`") if "min" in s else {}).items():
            low, high = S.SIZES.get(size, (0, None))
            ok = isinstance(pair, list) and len(pair) == 2 and all(S.fits(S.Type("int", low=80, high=4000), n) for n in pair)
            if not ok or pair[0] < low or (high and pair[0] > high):
                self.bad("W201", ("screen", "min", size), f"the minimum of `{size}` is not a width of that size and a height",
                         f"`{size}` is {low} to {high or 'any'} wide")
        for p in self.words(s.get("parts", []), ("screen", "parts"), "`parts`"):
            if p not in catalog.PARTS:
                self.bad("W208", ("screen", "parts"), f"there is no part `{p}`", f"there are {', '.join(catalog.PARTS)}")

    def offers(self, value: object) -> None:
        o = self.closed(value, S.OFFERS, ("offers",), "`offers`") if "offers" in self.m else {}
        colls = part(self.m, "data", "collections")
        for c in self.words(o.get("read", []), ("offers", "read"), "`read`"):
            if c not in colls:
                self.bad("W208", ("offers", "read"), f"it offers `{c}`, which is not a collection", "name one of its own")
        events = self.objects(o.get("events", {}), ("offers", "events"), "`events`")
        self.names(events, ("offers", "events"), "event")
        for e, facts in events.items():
            for f, kind in self.objects(facts, ("offers", "events", e), f"the event `{e}`").items():
                self.type(kind, ("offers", "events", e, f))

    # ── acts ─────────────────────────────────────────────────────────────────────────────────────────────────────

    def acts(self, value: object) -> None:
        acts = self.objects(value, ("acts",), "`acts`")
        self.names(acts, ("acts",), "act", "acts")
        self.unique_was(acts, ("acts",))
        for name, spec in acts.items():
            path = ("acts", name)
            if name in TAKEN:
                self.bad("W205", path, f"`{name}` is a name of the host", "name the act by its verb and its object")
            elif name not in S.VERBS and (len(name) > S.ACT_NAME_MAX or not S.is_act_name(name)):
                self.bad("W206", path, f"the act `{name}`", f"write `verb_object`, {S.ACT_NAME_MAX} characters at most, or one of "
                                                            f"{', '.join(S.VERBS)}")
            if isinstance(spec, dict) and S.GONE in spec:
                if len(spec) > 1 or not isinstance(spec[S.GONE], str):
                    self.bad("W201", path, "a gone act keeps only the key of its reason", 'write `{"gone": "<key>"}`')
                continue
            self.act(name, self.closed(spec, S.ACT, path, f"the act `{name}`"), path)
        alive = {n for n, a in acts.items() if isinstance(a, dict) and S.GONE not in a}
        for verb in sorted(alive & set(S.ENDS_WORK)):
            spec = part(self.m, "state").get(S.ACTIVE)
            if spec not in ("bool", {"type": "bool"}):
                self.bad("W209", ("acts", verb), f"`{verb}` ends work in course and nothing says when there is any",
                         f'add `"{S.ACTIVE}": "bool"` to `state`')

    def act(self, name: str, a: dict, path: tuple) -> None:
        fields = self.objects(a.get("in", {}), path + ("in",), "`in`")
        self.names(fields, path + ("in",), "argument")
        self.unique_was(fields, path + ("in",))
        for f, spec in fields.items():
            _, got = self.field(spec, S.FIELD, path + ("in", f), f"the field `{f}`")
            if "from" in got and got["from"] != "composed":
                self.bad("W201", path + ("in", f, "from"), f"`from` is not `{got['from']}`", 'write `"composed"`, or leave it out')
        self.formers(a, path, f"`{name}`")
        for e in self.words(a.get("errors", []), path + ("errors",), "`errors`"):
            if not S.is_name(e):
                self.bad("W205", path + ("errors",), f"`{e}` is no name for an error", "small letters, digits and `_`")
        if "hand" in a and a["hand"] != "screen":
            self.bad("W201", path + ("hand",), f"`hand` is not `{a['hand']}`", 'write `"screen"`, or leave it out')
        effect = a.get("effect")
        if "effect" in a and (not isinstance(effect, str) or effect not in S.EFFECTS):
            self.bad("W201", path + ("effect",), f"there is no effect `{effect}`",
                     S.LATER.get(effect) if isinstance(effect, str) and effect in S.LATER else f"it is one of {', '.join(S.EFFECTS)}")
            return
        if effect:
            self.agrees(name, a, effect, path)

    def agrees(self, name: str, a: dict, effect: str, path: tuple) -> None:
        done = self.objects(a.get("done", {}), path + ("done",), "`done`")
        if effect in ("write", "send") and not done:
            self.bad("W207", path, f"nothing proves that `{name}` was done",
                     '`"done": {"parts": "accepted"}`' if effect == "send" else '`"done": {"rows.<collection>": "added"}`, `changed` or `removed`')
        if effect in ("view", "read") and "done" in a:
            self.bad("W207", path + ("done",), f"a `{effect}` changes nothing to prove", "remove `done`")
        for key, value in done.items():
            self.proof(key, value, effect, path + ("done", key))
        if (effect == "send") != ("to" in a):
            self.bad("W207", path, "`to` goes with `send`, and only with it", "say the connector and the op, or remove it")
        elif effect == "send":
            to = self.closed(a["to"], {"connector": (True, "the family"), "op": (True, "one of its sends")}, path + ("to",), "`to`")
            family, op = str(to.get("connector")), to.get("op")
            sends = catalog.CONNECTORS.get(family, {}).get("sends", {})
            if op not in list(sends):
                self.bad("W208", path + ("to",), f"`{family}` has no send `{op}`", f"it has {', '.join(sends) or 'none'}")
            elif f"connector:{family}" not in part(self.m, "uses"):
                self.bad("W208", path + ("to",), f"`uses` does not name `connector:{family}`", f'add `"connector:{family}": {{}}`')

    def proof(self, key: str, value: object, effect: str, path: tuple) -> None:
        colls = part(self.m, "data", "collections")
        kind, _, coll = key.partition(".")
        if effect == "send":
            ok = key == "parts" and value == "accepted"
        elif kind == "rows" and coll:
            ok = value in S.DONE_ROWS
            if coll not in colls:
                self.bad("W208", path, f"there is no collection `{coll}`", "name one of `data.collections`")
        else:
            ok = key == "job" and isinstance(value, str)
        if not ok:
            self.bad("W207", path, f"`{key}: {value}` proves nothing of a `{effect}`",
                     '`{"parts": "accepted"}`' if effect == "send" else '`{"rows.<c>": "added"|"changed"|"removed"}` or `{"job": "<name>"}`')
