"""The words of a JavaScript file, in order, each with its line: names, strings, templates, regular expressions, signs.

It understands no grammar. It is enough to say which import, which `host.t(…)` or which text is written in a view, and
never takes a comment or a string for code.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Token:
    kind: str               # name · number · text · template · regex · sign
    text: str               # without its quotes
    line: int
    group: int = 0          # template: the pieces of one template share it
    at: int = 0             # where it begins and ends in the source, its quotes with it
    end: int = 0


class _Reader:
    def __init__(self, source: str):
        self.s, self.i, self.out = source, 0, []
        self.open: list[list[int]] = []         # templates whose `${` is being read: [group, braces open inside]
        self.groups = 0

    def add(self, kind: str, end: int, skip: int = 0, group: int = 0) -> None:
        """The token from here to `end`; `skip` signs at each side are not its text."""
        self.out.append(Token(kind, self.s[self.i + skip:end - skip], self.s.count("\n", 0, self.i) + 1, group, self.i, end))
        self.i = end

    def closing(self, i: int, stops: tuple[str, ...]) -> int:
        """The first of `stops` from `i` that is not escaped, or the end."""
        while i < len(self.s) and not self.s.startswith(stops, i):
            i += 2 if self.s[i] == "\\" else 1
        return min(i, len(self.s))

    def template(self, group: int) -> None:
        """One piece, from its opening sign to the closing one or to `${`."""
        end = self.closing(self.i + 1, ("`", "${"))
        self.out.append(Token("template", self.s[self.i + 1:end], self.s.count("\n", 0, self.i) + 1, group, self.i, end))
        if self.s.startswith("${", end):
            self.open.append([group, 0])
        self.i = end + (2 if self.s.startswith("${", end) else 1)

    def regex(self) -> None:
        i, inside = self.i + 1, False
        while i < len(self.s) and self.s[i] != "\n" and (inside or self.s[i] != "/"):
            inside = self.s[i] == "[" or inside and self.s[i] != "]"
            i += 2 if self.s[i] == "\\" else 1
        self.add("regex", min(i + 1, len(self.s)), 1)

    def divides(self) -> bool:
        """Is this `/` a division? It is after a value; after a sign or `return`, a regular expression begins."""
        last = self.out[-1] if self.out else None
        if last is None or last.kind == "name" and last.text == "return":
            return False
        return last.kind != "sign" or last.text in ")]}"

    def word(self) -> None:
        i = self.i
        while i < len(self.s) and (self.s[i].isalnum() or self.s[i] in "_$"):
            i += 1
        self.add("number" if self.s[self.i].isdigit() else "name", i)

    def sign(self, c: str) -> None:
        if self.open:
            if c == "}" and not self.open[-1][1]:
                return self.template(self.open.pop()[0])
            self.open[-1][1] += (c == "{") - (c == "}")
        self.add("sign", self.i + 1)

    def read(self) -> list[Token]:
        while self.i < len(self.s):
            c = self.s[self.i]
            if c.isspace():
                self.i += 1
            elif self.s.startswith("//", self.i):
                end = self.s.find("\n", self.i)
                self.i = len(self.s) if end < 0 else end
            elif self.s.startswith("/*", self.i):
                end = self.s.find("*/", self.i + 2)
                self.i = len(self.s) if end < 0 else end + 2
            elif c in "\"'":
                self.add("text", min(self.closing(self.i + 1, (c, "\n")) + 1, len(self.s)), 1)
            elif c == "`":
                self.groups += 1
                self.template(self.groups)
            elif c == "/" and not self.divides():
                self.regex()
            elif c.isalnum() or c in "_$":
                self.word()
            else:
                self.sign(c)
        return self.out


def tokens(source: str) -> list[Token]:
    return _Reader(source).read()
