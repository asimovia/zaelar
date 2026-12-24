"""`logic.py` against the manifest: its functions, its doors, its answers. Read, never run."""
from __future__ import annotations

import ast

from widgets._host import catalog, schema as S, subset
from widgets._host.ctx import ANSWERS, INTENTS, NEEDS, ROW_READS, ROW_WRITES, STEP_ANSWERS, URGENCIES, VALUES, WAITS
from widgets._host.folder import LOGIC, Folder, part

QUIET = ("view", "state")               # handlers that only paint: neither intents nor waits
_ANSWER_KEYS = {k for shape, _ in ANSWERS.values() for k in shape}


def _text(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _arg(call: ast.Call, i: int, name: str) -> ast.AST | None:
    return call.args[i] if len(call.args) > i else next((k.value for k in call.keywords if k.arg == name), None)


class Logic:
    def __init__(self, folder: Folder):
        self.f, self.m, self.report = folder, folder.manifest.value, folder.report
        self.acts = {n: a for n, a in part(self.m, "acts").items() if isinstance(a, dict) and S.GONE not in a}
        self.colls, self.used = part(self.m, "data", "collections"), part(self.m, "uses")
        self.words: set[str] = set()        # keys of `i18n` it names
        self.all_literal = True             # false when one is computed: then no key can be called unused
        self.doors: dict[str, set[str]] = {}    # door → where it is used
        self.functions = {}                 # name → (file, node), the whole package: a name is one thing
        for file, tree in folder.python.items():
            for n in tree.body:
                if isinstance(n, ast.FunctionDef):
                    self.functions.setdefault(n.name, (file, n))

    def bad(self, code: str, file: str, node, what: str, fix: str) -> None:
        self.report.add(code, file, getattr(node, "lineno", 1), what, fix)

    def run(self) -> None:
        own = self.f.logic_parts()
        takes = {n: [a.arg for a in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)] for n, (_, fn) in self.functions.items()}
        for file, tree in self.f.python.items():
            for line, what, fix in (*subset.problems(tree, own), *subset.kept_doors(tree, takes)):
                self.report.add("W301", file, line, f"{what} is outside the subset", fix)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    self.call(file, node)
                elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "ctx" \
                        and node.attr not in NEEDS and node.attr not in VALUES:
                    self.bad("W303", file, node, f"`ctx` has no `{node.attr}`", f"it has {', '.join((*NEEDS, *VALUES))}")
        if LOGIC in self.f.python:
            self.handlers()
            self.time_and_shape()
        for name in (*self.acts, *S.HANDLERS):
            if self.functions.get(name, ("",))[0] == LOGIC:
                self.allowed(name)

    # ── functions ────────────────────────────────────────────────────────────────────────────────────────────────

    def handlers(self) -> None:
        mine = {n.name: n for n in self.f.python[LOGIC].body if isinstance(n, ast.FunctionDef)}
        for act, spec in self.acts.items():
            self.signature(mine, act, ("ctx", *part(spec, "in")), f"the act `{act}`", exact=False)
        if any(not (isinstance(s, dict) and s.get("per")) for s in part(self.m, "state").values()):
            self.signature(mine, "state", S.HANDLERS["state"][0], "`state`")
        self.signature(mine, "view", S.HANDLERS["view"][0], "the paint")
        for name in ("on", "step"):
            if name in mine:
                self.signature(mine, name, S.HANDLERS[name][0], f"`{name}`")

    def signature(self, mine: dict, name: str, wanted: tuple, what: str, exact: bool = True) -> None:
        fn = mine.get(name)
        head = f"def {name}({', '.join(wanted)}):"
        if fn is None:
            self.bad("W302", LOGIC, None, f"{what} has no function", f"write `{head}` in `{LOGIC}`")
            return
        a = fn.args
        got = [x.arg for x in (*a.posonlyargs, *a.args, *a.kwonlyargs)]
        same = got == list(wanted) if exact else got[:1] == ["ctx"] and sorted(got[1:]) == sorted(wanted[1:])
        if not same or a.vararg or a.kwarg or a.posonlyargs:
            self.bad("W302", LOGIC, fn, f"`{name}` does not take what {what} receives", f"write `{head}`; an optional field arrives as None")

    def time_and_shape(self) -> None:
        for door in ("at", "job"):
            handler = {"at": "on", "job": "step"}[door]
            if door in self.doors and handler not in self.functions:
                self.bad("W306", LOGIC, None, f"`ctx.{door}` is used and nobody hears it", f"write `def {handler}({', '.join(S.HANDLERS[handler][0])}):`")
        hears = [e for e in self.used if e.startswith("widget:") and "/event/" in e]
        if ("time" in self.m or hears) and "on" not in self.functions:
            self.bad("W306", LOGIC, None, "`time` or another widget's event arrives and nobody hears it", "write `def on(ctx, event):`")
        shape = part(self.m, "data").get("shape")
        if not isinstance(shape, int) or shape < 2:
            return
        table = next((n.value for n in self.f.python[LOGIC].body if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == S.MIGRATIONS for t in n.targets)), None)
        has = {k.value for k in table.keys if isinstance(k, ast.Constant)} if isinstance(table, ast.Dict) else set()
        for n in range(2, shape + 1):
            if n not in has:
                self.bad("W307", LOGIC, table, f"nothing takes the rows to shape {n}", f"add `{n}: <function>` to `{S.MIGRATIONS}`")

    # ── doors ────────────────────────────────────────────────────────────────────────────────────────────────────

    def call(self, file: str, node: ast.Call) -> None:
        f = node.func
        if not (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "ctx" and f.attr in NEEDS):
            return
        door, first = f.attr, _text(_arg(node, 0, ""))
        self.doors.setdefault(door, set()).add(file)
        need = NEEDS[door]
        if need and not any(e.partition(":")[0] == need for e in self.used):
            self.bad("W303", file, node, f"`ctx.{door}` is not declared", f"add a `{need}` entry to `uses`")
        elif door == "rows" and first is not None and first not in self.colls and first not in S.HOST_COLLECTIONS:
            self.bad("W208", file, node, f"there is no collection `{first}`", "name one of `data.collections`")
        elif door == "connector" and first is not None:
            self.connector(file, node, first)
        elif door == "widget" and first is not None:
            coll = _text(_arg(node, 1, "collection"))
            if coll is not None and f"widget:{first}/rows/{coll}" not in self.used:
                self.bad("W303", file, node, f"the rows `{coll}` of `{first}` are not declared", f'add `"widget:{first}/rows/{coll}": {{}}` to `uses`')
        elif door == "emit" and first is not None and first not in part(self.m, "offers", "events"):
            self.bad("W208", file, node, f"it offers no event `{first}`", "declare it in `offers.events`")
        if door in ("say", "t"):
            self.key(_arg(node, 0, "key"))
        if door == "say" and (u := _text(_arg(node, 2, "urgency"))) is not None and u not in URGENCIES:
            self.bad("W303", file, node, f"there is no urgency `{u}`", f"it is one of {', '.join(URGENCIES)}")

    def key(self, node: ast.AST | None) -> None:
        if _text(node) is None:
            self.all_literal = False
        else:
            self.words.add(_text(node))

    def connector(self, file: str, node: ast.Call, family: str) -> None:
        op, reads = _text(_arg(node, 1, "op")), catalog.CONNECTORS.get(family, {}).get("reads", {})
        if f"connector:{family}" not in self.used:
            self.bad("W303", file, node, f"the connector `{family}` is not declared", f'add `"connector:{family}": {{}}` to `uses`')
        elif op is not None and op not in reads:
            self.bad("W208", file, node, f"`{family}` has no read `{op}`", f"it has {', '.join(reads)}; what leaves goes by a `send` act")

    # ── what each handler may do ─────────────────────────────────────────────────────────────────────────────────

    def reaches(self, name: str) -> list[tuple[str, ast.FunctionDef]]:
        """The functions a handler runs, itself included: those of the package it names."""
        out, todo = {}, [name]
        while todo:
            n = todo.pop()
            if n in out or n not in self.functions:
                continue
            out[n] = self.functions[n]
            todo += [x.id for x in ast.walk(out[n][1]) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load)]
        return list(out.values())

    def allowed(self, name: str) -> None:
        effect = self.acts[name].get("effect") if name in self.acts else ("paint" if name in QUIET else "")
        for file, fn in self.reaches(name):
            for node in ast.walk(fn):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    self.door_allowed(name, effect, file, node)
        file, fn = self.functions[name]
        for node in ast.walk(fn):
            if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict) and name not in QUIET and name != "on":
                self.answer(name, effect, file, node.value)

    def door_allowed(self, name: str, effect: str, file: str, node: ast.Call) -> None:
        attr, on = node.func.attr, node.func.value
        ctx_door = isinstance(on, ast.Name) and on.id == "ctx"
        rows = isinstance(on, ast.Call) and isinstance(on.func, ast.Attribute) and on.func.attr in ("rows", "widget")
        if rows and attr not in ROW_READS + ROW_WRITES:
            self.bad("W303", file, node, f"rows have no `{attr}`", f"they have {', '.join(ROW_READS + ROW_WRITES)}")
        changes = (ctx_door and attr in INTENTS) or (rows and attr in ROW_WRITES)
        if changes and effect in ("view", "read", "send", "paint"):
            self.bad("W304", file, node, f"`{name}` changes something with `{attr}`",
                     {"paint": "a paint only reads", "send": "a `send` only prepares: the host keeps what left"}.get(effect, "a `write` act does that"))
        if ctx_door and attr in WAITS and effect == "paint":
            self.bad("W304", file, node, f"`{name}` waits for the world with `{attr}`", "keep the answer in a row, and paint the row")
        coll = _text(_arg(on, 0, "collection")) if rows else None
        kept = part(self.colls, coll).get("source", "own") if coll in self.colls else "own"
        if rows and attr in ROW_WRITES and (on.func.attr == "widget" or coll in S.HOST_COLLECTIONS or kept != "own"):
            self.bad("W304", file, node, "these rows are read only", "only its own collections change by its hand")

    def answer(self, name: str, effect: str, file: str, node: ast.Dict) -> None:
        got = {_text(k): v for k, v in zip(node.keys, node.values) if k is not None}
        step = name == "step"
        known = _ANSWER_KEYS | ({"cursor", "progress", "wait"} if step else set())
        for k in got:
            if k is not None and k not in known:
                self.bad("W305", file, node, f"an answer has no `{k}`", f"what is true goes in `facts`; the shapes are {', '.join((*ANSWERS, *(STEP_ANSWERS if step else ())))}")
        if not step and None not in got and not {"ok", "ask", "send"} & set(got) and len(got) == len(node.keys):
            self.bad("W305", file, node, f"`{name}` answers neither `ok`, `ask` nor `send`", 'write `{"ok": True, "facts": {…}}`')
        if "send" in got and effect != "send":
            self.bad("W304", file, node, f"`{name}` prepares a send and its effect is `{effect}`", "declare `send`, with its `to`")
        if "say" in got:
            self.key(got["say"])
        spec = self.acts.get(name, {})
        if (code := _text(got.get("error"))) is not None and not step and code not in (spec.get("errors") or []):
            self.bad("W305", file, node, f"`{name}` does not declare the error `{code}`", "add it to its `errors`")
        if (asked := _text(got.get("ask"))) is not None and asked not in part(spec, "in"):
            self.bad("W305", file, node, f"`{name}` asks for `{asked}`, which is not a field of it", "ask for one of `in`")
