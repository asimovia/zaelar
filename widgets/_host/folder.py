"""A widget's folder, read once: its files, its JSON with lines, its Python parsed. Nothing in it is run."""
from __future__ import annotations

import ast
from pathlib import Path

from widgets._host import schema
from widgets._host.located import BadJson, Located
from widgets._host.rules import Report

MANIFEST, LOGIC, VIEW, PHRASES = "widget.json", "logic.py", "view.js", "phrases.json"
REQUIRED = [name for name, (needed, _) in schema.FOLDER.items() if needed]


def has_place(name: str) -> bool:
    """Is this a file the contract names? `<name>` stands for a name and `<language>` for its two letters."""
    folder, slash, last = name.rpartition("/")
    stem, _, kind = last.partition(".")
    return name in schema.FOLDER or (
        f"{folder}/<name>.{kind}" in schema.FOLDER and schema.is_name(stem)
        or f"{folder}/<language>.{kind}" in schema.FOLDER and len(stem) == 2 and schema.is_name(stem))


class Folder:
    def __init__(self, root: str | Path, report: Report):
        self.root, self.report = Path(root), report
        self.text: dict[str, str] = {}
        self.json: dict[str, Located] = {}
        self.python: dict[str, ast.Module] = {}
        self._read()
        for name in self.text:
            if name.endswith(".json"):
                self._parse_json(name)
            elif name.endswith(".py"):
                self._parse_python(name)

    def _read(self) -> None:
        add, total, files = self.report.add, 0, 0
        for p in sorted(self.root.rglob("*")):
            name = p.relative_to(self.root).as_posix()
            if p.is_symlink():
                add("W101", name, 1, "a link", "put the file itself in the folder")
                continue
            if p.is_dir() or "__pycache__" in p.parts:
                continue
            files, size = files + 1, p.stat().st_size
            total += size
            if not has_place(name):
                add("W101", name, 1, "the contract has no place for this file", "remove it; decisions go in `notes.md`")
                continue
            if size > schema.LIMITS["file_bytes"][0]:
                add("W102", name, 1, f"{size} bytes", f"split it: a file holds {schema.LIMITS['file_bytes'][0]}")
                continue
            try:
                self.text[name] = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                add("W101", name, 1, "it is not UTF-8 text", "save it as UTF-8")
        if files > schema.LIMITS["files"][0]:
            add("W102", MANIFEST, 1, f"{files} files", f"the folder holds {schema.LIMITS['files'][0]}")
        if total > schema.LIMITS["folder_bytes"][0]:
            add("W102", MANIFEST, 1, f"{total} bytes in all", f"the folder holds {schema.LIMITS['folder_bytes'][0]}")
        for name in REQUIRED:
            if not (self.root / name).is_file():
                add("W101", name, 1, "the file is missing", "add it; `widgets/_host/template/` has one to start from")

    def _parse_json(self, name: str) -> None:
        try:
            self.json[name] = Located(self.text[name])
        except BadJson as e:
            self.report.add("W103", name, e.line, str(e), "correct the JSON")

    def _parse_python(self, name: str) -> None:
        try:
            self.python[name] = ast.parse(self.text[name])
        except (SyntaxError, ValueError) as e:
            self.report.add("W301", name, getattr(e, "lineno", None) or 1, f"Python cannot read it: {e}", "correct the syntax")

    @property
    def manifest(self) -> Located | None:
        got = self.json.get(MANIFEST)
        return got if got and isinstance(got.value, dict) else None

    def logic_parts(self) -> set[str]:
        return {n[len("logic/"):-3] for n in self.python if n.startswith("logic/")}


def part(value: object, *path) -> dict:
    """The object at `path`, or an empty one: a wrong kind is reported once, where it is declared."""
    for key in path:
        value = value.get(key) if isinstance(value, dict) else None
    return value if isinstance(value, dict) else {}
