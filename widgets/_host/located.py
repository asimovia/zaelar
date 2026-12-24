"""JSON that remembers its lines: every message of the gate points at one. Duplicate keys are an error."""
from __future__ import annotations

import json
from json.decoder import scanstring
from json.scanner import NUMBER_RE

_WORDS = {"true": True, "false": False, "null": None}


class BadJson(ValueError):
    def __init__(self, line: int, what: str):
        super().__init__(what)
        self.line = line


class Located:
    """The value, and the line where each path starts. A path is a tuple of keys and positions."""

    def __init__(self, text: str):
        self.text, self.lines = text, {}
        try:
            end, self.value = self._value(self._skip(0), ())
            if self._skip(end) != len(text):
                self._fail(self._skip(end), "something is left after the end")
        except json.JSONDecodeError as e:
            raise BadJson(e.lineno, e.msg) from None
        except RecursionError:
            raise BadJson(1, "it is nested too deep") from None

    def line(self, *path) -> int:
        while path and path not in self.lines:
            path = path[:-1]
        return self.lines.get(path, 1)

    def _fail(self, i: int, what: str):
        raise BadJson(self.text.count("\n", 0, i) + 1, what)

    def _skip(self, i: int) -> int:
        while self.text[i:i + 1] in (" ", "\t", "\r", "\n"):
            i += 1
        return i

    def _value(self, i: int, path: tuple):
        self.lines.setdefault(path, self.text.count("\n", 0, i) + 1)
        c = self.text[i:i + 1]
        if c == '"':
            value, end = scanstring(self.text, i + 1)
            return end, value
        if c == "{":
            return self._object(i, path)
        if c == "[":
            return self._array(i, path)
        for word, value in _WORDS.items():
            if self.text.startswith(word, i):
                return i + len(word), value
        m = NUMBER_RE.match(self.text, i)
        if not m:
            self._fail(i, "a value was expected")
        return m.end(), float(m[0]) if m[2] or m[3] else int(m[0])

    def _object(self, i: int, path: tuple):
        out, i = {}, self._skip(i + 1)
        while self.text[i:i + 1] != "}":
            if out:
                i = self._comma(i)
            if self.text[i:i + 1] != '"':
                self._fail(i, "a key in double quotes was expected")
            key, end = scanstring(self.text, i + 1)
            if key in out:
                self._fail(i, f"the key `{key}` is written twice")
            self.lines[path + (key,)] = self.text.count("\n", 0, i) + 1
            j = self._skip(end)
            if self.text[j:j + 1] != ":":
                self._fail(j, "`:` was expected")
            i, out[key] = self._value(self._skip(j + 1), path + (key,))
            i = self._skip(i)
        return i + 1, out

    def _array(self, i: int, path: tuple):
        out, i = [], self._skip(i + 1)
        while self.text[i:i + 1] != "]":
            if out:
                i = self._comma(i)
            i, value = self._value(i, path + (len(out),))
            out.append(value)
            i = self._skip(i)
        return i + 1, out

    def _comma(self, i: int) -> int:
        if self.text[i:i + 1] != ",":
            self._fail(i, "`,` was expected")
        return self._skip(i + 1)
