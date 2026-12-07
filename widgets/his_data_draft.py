"""widgets/his_data_draft.py — what a draft WROTE, as the copy door reads it (INI-083 K1-K2). Split from `his_data`
by concern: that module compares; this one says which lines of a draft are its own.

A draft of an installed widget inherits its files. A line the same file of its base already carried — the base read
where the widget is installed, at the revision the draft's `.base` names — is not this build's copy; a base that moved
since is no base, and every line is judged (fails closed). A new widget has no base: all of it is its writing.
"""
from __future__ import annotations

import json
import os


def texts(folder: str):
    """(file, its text, decoded, the lines of it the draft inherited) for every text file of the draft; a JSON file
    also as the strings it decodes to, one per line (an escaped «ñ» is still his name), with `decoded` set: its lines
    are not the file's. What it inherited is what the same file of its base already carried (`base_of`): only the
    rest is the draft's own writing (INI-083 K1)."""
    base = base_of(folder)
    for top, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith((".", "__"))]
        for name in files:
            rel = os.path.relpath(os.path.join(top, name), folder)
            text, was = _read(os.path.join(top, name)), _read(os.path.join(base, rel)) if base else ""
            yield rel, text, False, set(was.split("\n")) if was else set()
            if name.endswith(".json"):
                try:
                    yield rel, "\n".join(_strings(json.loads(text))), True, set(_strings(json.loads(was))) if was else set()
                except ValueError as e:                   # a JSON that does not parse is level 0's to say
                    __import__("loguru").logger.debug(f"install: {name} is not JSON ({e})")


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return fh.read()                              # an image reads as noise: it carries no value of his
    except OSError as e:                                  # unread: no text of its own, said in the log
        __import__("loguru").logger.debug(f"his_data: {path} unread ({e})")
        return ""


def _strings(obj) -> list[str]:
    """Every string a decoded JSON carries, keys included, each as one line (its own newlines folded to spaces)."""
    if isinstance(obj, dict):
        return [x for k, v in obj.items() for x in (*_strings(k), *_strings(v))]
    if isinstance(obj, list):
        return [x for v in obj for x in _strings(v)]
    return [" ".join(obj.split("\n"))] if isinstance(obj, str) else []


def base_of(folder: str) -> str:
    """The widget this draft was taken from, read where it is installed (the catalog), never in the draft — and only
    while it is still the revision the draft's `.base` names; otherwise "" and every line is the draft's own (fails
    closed). A new widget has no base: all of it is its writing (INI-083 K1)."""
    from widgets import install, paths
    src = paths.dir_for(os.path.basename(os.path.abspath(folder))) or ""
    named = _read(os.path.join(folder, install.BASE)).strip()
    return src if src and named and install.revision(src) == named else ""
