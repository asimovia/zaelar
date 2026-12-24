"""`view.js` and `view/`: modules the host can join into the frame's one script, and mistakes that running would not show.

What a view must not reach (the network, storage, other windows, `eval`) is not read here: the frame prevents it, and it is
proved by painting. This only helps who writes a view.
"""
from __future__ import annotations

from widgets._host import catalog
from widgets._host.folder import VIEW, Folder, part
from widgets._host.js import Token, tokens

_END = Token("end", "", 0)


def _speaks(text: str) -> bool:
    """Has it a word? Two letters together: a sign, a unit or a number is not a sentence."""
    return any(a.isalpha() and b.isalpha() for a, b in zip(text, text[1:]))


class View:
    def __init__(self, folder: Folder):
        self.f, self.m, self.report = folder, folder.manifest.value, folder.report
        self.words: set[str] = set()
        self.all_literal = True

    def run(self) -> None:
        renders = False
        for name, source in self.f.text.items():
            if name.endswith(".js"):
                self.name, self.t = name, tokens(source)
                for i in range(len(self.t)):
                    self.read(i)
                renders = renders or name == VIEW and any(self.are(i, "export", "function", "render", "(") for i in range(len(self.t)))
        if VIEW in self.f.text and not renders:
            self.report.add("W501", VIEW, 1, "there is no `render`", "write `export function render(root, data, host) { … }`")

    def at(self, i: int) -> Token:
        return self.t[i] if 0 <= i < len(self.t) else _END

    def are(self, i: int, *words: str) -> bool:
        return all(self.at(i + n).kind in ("name", "sign") and self.at(i + n).text == w for n, w in enumerate(words))

    def bad(self, code: str, i: int, what: str, fix: str) -> None:
        self.report.add(code, self.name, self.t[i].line, what, fix)

    def read(self, i: int) -> None:
        if self.t[i].kind != "name" or self.are(i - 1, "."):
            if self.t[i].text in catalog.TEXT:
                self.sentence(i)
        elif self.are(i, "import"):
            self.imported(i)
        elif self.are(i, "export") and self.at(i + 1).text in ("default", "*", "{"):
            self.bad("W501", i, "only a named `export function` or `export const` can be joined", "name what you export")
        elif self.are(i, "host", ".") and self.at(i + 2).kind == "name":
            self.host(i, self.at(i + 2).text)
        elif self.t[i].text in catalog.TEXT:
            self.sentence(i)

    def host(self, i: int, name: str) -> None:
        if name not in catalog.HOST:
            self.bad("W504", i, f"`host` has no `{name}`", f"it has {', '.join(catalog.HOST)}")
        if name not in ("t", "part", "act") or not self.are(i + 3, "("):
            return
        said = self.at(i + 4)
        if name == "t" and said.kind == "text":
            self.words.add(said.text)
        elif name == "t":
            self.all_literal = False
        elif said.kind == "text" and name == "part" and said.text not in (part(self.m, "screen").get("parts") or []):
            self.bad("W208", i, f"the part `{said.text}` is not declared", "add it to `screen.parts`")
        elif said.kind == "text" and name == "act" and said.text not in part(self.m, "acts"):
            self.bad("W208", i, f"there is no act `{said.text}`", "name one of `acts`")

    def sentence(self, i: int) -> None:
        """`x.title = "…"` in an element, or `{title: "…"}` in the props of a kit piece."""
        set_to = self.are(i - 1, ".") and self.are(i + 1, "=") or self.at(i - 1).text in ("{", ",") and self.are(i + 1, ":")
        value = self.at(i + 2)
        if not set_to or value.kind not in ("text", "template"):
            return
        said = [value.text] if value.kind == "text" else [t.text for t in self.t if t.group == value.group]
        if any(map(_speaks, said)):
            self.bad("W503", i, "a sentence is written in the code", 'put it in `i18n` and write `host.t("key")`')

    def imported(self, i: int) -> None:
        names, j = [], i + 2
        while self.at(j).kind == "name" or self.are(j, ","):
            names += [] if self.are(j, ",") or self.are(j, "as") or self.are(j - 1, "as") else [self.at(j).text]
            j += 1
        if not (self.are(i + 1, "{") and self.are(j, "}", "from") and self.at(j + 2).kind == "text"):
            self.bad("W501", i, "an import the host cannot join", 'write `import { one, two } from "kit"`')
            return
        source = self.at(j + 2).text
        if source == "kit":
            for n in names:
                if n not in catalog.KIT:
                    self.bad("W504", i, f"the kit has no `{n}`", f"it has {', '.join(catalog.KIT)}")
        elif not self.own(source):
            self.bad("W501", i, f"`{source}` is not a module of this widget", 'import from "kit" or from a file under `view/`')

    def own(self, source: str) -> bool:
        """`./view/x.js` from `view.js`, `./x.js` from a file under `view/`."""
        path = source.removeprefix("./") if self.name == VIEW else "view/" + source.removeprefix("./")
        return source.startswith("./") and path != VIEW and path in self.f.text
