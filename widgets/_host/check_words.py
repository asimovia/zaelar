"""`i18n/` and `phrases.json`: every word a person reads or says, in each language."""
from __future__ import annotations

import re

from widgets._host import schema as S
from widgets._host.folder import PHRASES, Folder, part

_BLANK = re.compile(r"\{([^{}]*)\}")


class Words:
    def __init__(self, folder: Folder, named: set[str], every_key_seen: bool):
        self.f, self.m, self.report = folder, folder.manifest.value, folder.report
        self.named, self.closed = named, every_key_seen
        self.packs = {n[5:7]: v for n, v in folder.json.items() if n.startswith("i18n/") and isinstance(v.value, dict)}

    def bad(self, code: str, lang: str, path: tuple, what: str, fix: str) -> None:
        self.report.add(code, f"i18n/{lang}.json", self.packs[lang].line(*path), what, fix)

    def run(self) -> None:
        if str(self.m.get("id", "")).startswith(S.AUTHOR_OURS + "."):
            for lang in S.LANGS_OURS:
                if lang not in self.packs and lang != "en":
                    self.report.add("W101", f"i18n/{lang}.json", 1, "the file is missing", "a widget of ours speaks both languages")
        wanted = self.wanted()
        said = {lang: self.pack(lang, wanted) for lang in self.packs}
        for lang in said:
            if lang != "en" and "en" in said:
                self.compare(lang, said["en"], said[lang])
        if self.f.json.get(PHRASES):
            Phrases(self.f, set(self.packs)).run()

    def wanted(self) -> dict[tuple, str]:
        """path in the pack → who needs it."""
        out: dict[tuple, str] = {("name",): "the widget", ("about",): "the widget"}
        for act, a in part(self.m, "acts").items():
            if not isinstance(a, dict):
                continue
            if S.GONE in a:
                out[("text", str(a[S.GONE]))] = f"the gone act `{act}`"
                continue
            if a.get("hand") != "screen":
                out[("acts", act, "hint")] = f"the act `{act}`"
            if a.get("effect") == "send":
                out |= {("acts", act, "fields", f): f"the question of `{act}`" for f in part(a, "in")}
            out |= {("errors", e): f"an error of `{act}`" for e in a.get("errors") or [] if isinstance(e, str)}
        out |= {("collections", c): "counting its rows" for c in part(self.m, "data", "collections")}
        out |= {("settings", s): "the settings screen" for s in part(self.m, "data", "settings")}
        return out | {("text", k): "the code" for k in self.named}

    def pack(self, lang: str, wanted: dict[tuple, str]) -> dict[tuple, object]:
        value = self.packs[lang].value
        for k in value:
            if k not in S.I18N:
                self.bad("W201", lang, (k,), f"`i18n` has no key `{k}`", f"its keys are {', '.join(S.I18N)}")
        said = {k: v for k, v in self.leaves(lang, value) if k[0] in S.I18N}
        names = said.get(("aliases",), [])
        if not (isinstance(names, list) and all(isinstance(x, str) for x in names)):
            self.bad("W201", lang, ("aliases",), "`aliases` is not a list of names", 'write `["one", "two"]`')
            del said[("aliases",)]
        for path, who in wanted.items():
            if path not in said:
                self.bad("W401", lang, path[:-1], f"`{'.'.join(path)}` is missing, and {who} needs it", "write it")
        optional = {("acts", a, "fields", f) for a, s in part(self.m, "acts").items() for f in part({"x": s}, "x", "in")}
        optional |= {("acts", a, "hint") for a in part(self.m, "acts")} | {("aliases",)}
        for path in said:
            if path not in wanted and path not in optional and (path[0] != "text" or self.closed):
                self.bad("W401", lang, path, f"nobody uses `{'.'.join(path)}`", "remove it")
        for path, v in said.items():
            self.length(lang, path, v)
        return said

    def leaves(self, lang: str, value: dict):
        """Each sentence with its path. A plural is one sentence."""
        def walk(v, path):
            if isinstance(v, dict) and set(v) != set(S.PLURAL):
                for k, x in v.items():
                    yield from walk(x, path + (k,))
            elif path == ("aliases",) or isinstance(v, str) or (isinstance(v, dict) and all(isinstance(x, str) for x in v.values())):
                yield path, v
            else:
                self.bad("W201", lang, path, f"`{'.'.join(path)}` is not a sentence", "write a text, or `{one, other}`")
        yield from walk(value, ())

    def length(self, lang: str, path: tuple, v: object) -> None:
        kind = {"name": "name", "about": "about", "aliases": "alias", "acts": "hint", "errors": "sentence", "text": "sentence"}.get(path[0], "label")
        for text in v if isinstance(v, list) else v.values() if isinstance(v, dict) else [v]:
            most = S.WORDS["label" if "fields" in path else kind]
            if not text.strip() or len(text) > most:
                self.bad("W403", lang, path, f"`{'.'.join(path)}` has {len(text)} characters", f"from 1 to {most}")

    def compare(self, lang: str, first: dict, other: dict) -> None:
        for path in first.keys() - other.keys():
            self.bad("W402", lang, path[:-1], f"`{'.'.join(path)}` is in English and not here", "translate it")
        for path in other.keys() - first.keys():
            self.bad("W402", lang, path, f"`{'.'.join(path)}` is here and not in English", "add it there, or remove it")
        for path in first.keys() & other.keys():
            if blanks(first[path]) != blanks(other[path]):
                self.bad("W402", lang, path, f"`{'.'.join(path)}` has other blanks than in English", f"use {', '.join(sorted(blanks(first[path]))) or 'none'}")


def blanks(v: object) -> set[str]:
    return set().union(*(set(_BLANK.findall(t)) for t in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else [v])), set())


#: what each key of a phrase is, before anything in it is read
_KINDS = {name: (str if key["kind"] == "text" else list if key["kind"] == "list" else dict)
          for name, key in S.DATA["keys"]["phrase"].items()}


class Phrases:
    def __init__(self, folder: Folder, langs: set[str]):
        self.at, self.m, self.report = folder.json[PHRASES], folder.manifest.value, folder.report
        self.langs = set(S.LANGS_OURS) if str(self.m.get("id", "")).startswith(S.AUTHOR_OURS + ".") else langs
        self.colls, self.state = part(self.m, "data", "collections"), part(self.m, "state")

    def bad(self, code: str, path: tuple, what: str, fix: str) -> None:
        self.report.add(code, PHRASES, self.at.line(*path), what, fix)

    def closed(self, value: object, table: dict, path: tuple) -> dict:
        if not isinstance(value, dict):
            self.bad("W201", path, "it is not an object", f"it holds {', '.join(table)}")
            return {}
        for k in value:
            if k not in table:
                self.bad("W201", path + (k,), f"there is no key `{k}` here", f"the keys are {', '.join(table)}")
        for k, (needed, says) in table.items():
            if needed and k not in value:
                self.bad("W202", path, f"it lacks `{k}`", f"add it: {says}")
        return value

    def run(self) -> None:
        cases = self.closed(self.at.value, {"cases": (True, "the phrases")}, ()).get("cases")
        if not isinstance(cases, list) or not cases:
            self.bad("W601", ("cases",), "there are no phrases", "write real ones, with what must be true at the end")
            return
        seen, quiet = set(), False
        for i, raw in enumerate(cases):
            path = ("cases", i)
            c = self.closed(raw, S.PHRASE, path)
            wrong = [k for k, kind in _KINDS.items() if k in c and not isinstance(c[k], kind)]
            for k in wrong:
                self.bad("W201", path + (k,), f"`{k}` is not what it should be", f"it holds {S.PHRASE[k][1]}")
            c = {k: v for k, v in c.items() if k not in wrong}
            name = str(c.get("id"))
            if name in seen:
                self.bad("W205", path + ("id",), f"the id `{name}` is there twice", "one case, one id")
            seen.add(name)
            self.case(c, path)
            quiet = quiet or bool(c.get("same")) and not (c.get("end") or c.get("asks") or c.get("via") or part(c, "reply").get("mentions"))
        if not quiet:
            self.bad("W602", ("cases",), "every phrase asks for something", "add one that sounds like his and is not: only `same`, no `end`")

    def case(self, c: dict, path: tuple) -> None:
        for where, said in [(("say",), c.get("say")), *((("before", i), b) for i, b in enumerate(c.get("before") or []))]:
            missing = self.langs - set(said) if isinstance(said, dict) else self.langs
            if where[0] in c and missing:
                self.bad("W402", path + where, f"it is not said in {', '.join(sorted(missing))}", 'write `{"en": "…"}`, with every language of `i18n`')
        if not any(c.get(k) for k in ("end", "same", "asks", "reply")):
            self.bad("W601", path, "nothing says what must be true", "add `end`, `same`, `asks` or `reply`")
        for coll, rows in part(c, "given").items():
            self.rows(coll, rows, path + ("given", coll), exact=True)
        for key, value in part(c, "end").items():
            kind, _, name = key.partition(".")
            if self.place(key, path + ("end", key)) and kind == "rows":
                self.rows(name, value, path + ("end", key), exact=False)
        for key in c.get("same") or []:
            self.place(key, path + ("same",))
        acts = part(self.m, "acts")
        if "via" in c and c["via"] not in acts:
            self.bad("W208", path + ("via",), f"there is no act `{c['via']}`", "name one of `acts`, or leave it out")
        if "asks" in c and not any(c["asks"] in part({"x": a}, "x", "in") for a in acts.values()):
            self.bad("W208", path + ("asks",), f"no act has the field `{c['asks']}`", "name a field")
        if "reply" in c:
            r = self.closed(c["reply"], S.REPLY, path + ("reply",))
            if "claims" in r and r["claims"] not in list(S.CLAIMS):
                self.bad("W201", path + ("reply", "claims"), f"`claims` is not `{r['claims']}`", f"one of {', '.join(S.CLAIMS)}")

    def place(self, key: object, path: tuple) -> bool:
        kind, _, name = str(key).partition(".")
        if name in {"rows": {**self.colls, **S.HOST_COLLECTIONS}, "state": self.state}.get(kind, {}):
            return True
        self.bad("W208", path, f"there is no `{key}` to look at", "write `rows.<collection>` or `state.<field>`")
        return False

    def rows(self, coll: str, rows: object, path: tuple, exact: bool) -> None:
        if coll in S.HOST_COLLECTIONS and not exact and isinstance(rows, list):
            known = S.HOST_COLLECTIONS[coll][1]
            for i, f in ((i, f) for i, r in enumerate(rows) if isinstance(r, dict) for f in r if f not in known):
                self.bad("W208", path + (i, f), f"`{coll}` has no field `{f}`", f"its fields are {', '.join(known)}")
            return
        fields = part(self.colls, coll, "fields")
        if coll not in self.colls or not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            self.bad("W601", path, f"these are not rows of `{coll}`", "write a list of rows of one of its collections")
            return
        for i, row in enumerate(rows):
            for f, v in row.items():
                spec = fields.get(f)
                text = spec.get("type") if isinstance(spec, dict) else spec
                try:
                    kind = S.Type("id") if f == "id" else S.parse_type(text)
                except S.BadType:
                    self.bad("W208", path + (i, f), f"`{coll}` has no field `{f}`", f"its fields are {', '.join(fields)}")
                    continue
                if kind.name == "text" and isinstance(v, dict) and self.langs <= set(v):    # one text for each language
                    if all(isinstance(x, str) for x in v.values()):
                        continue
                offset = kind.name == "time" and isinstance(v, str) and S.is_offset(v)
                partial = not exact and kind.name == "text" and isinstance(v, str) and v.lstrip("!").startswith("~")
                if not (offset or partial or S.fits(kind, v)):
                    self.bad("W210", path + (i, f), f"`{f}` is not a value of its type", f"it is `{text}`")
