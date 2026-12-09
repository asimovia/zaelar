"""Write access to the engine's project notes, for harness code that FILES work (the incidents inbox, the
use-case workspaces).

The notes (`.meshkore/`) are a MeshKore project database local to the maintainer's machine; they never travel
in this repository. Their own tool, `.meshkore/tool/meshkore.py`, is the only door: nothing here opens the
database files. Where the notes are absent (a public clone) `available()` is False and callers file nothing.
Tests that only READ notes use `tests/_project.py`, which skips instead.
"""
from __future__ import annotations

import importlib.util
from functools import lru_cache
from pathlib import Path
from typing import Any

ENGINE = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=None)
def _load(tool: str):
    spec = importlib.util.spec_from_file_location("_meshkore_tool_" + str(abs(hash(tool))), tool)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Notes:
    """One project (`root` holds its `.meshkore/`), written as `actor`."""

    def __init__(self, root: Path, actor: str):
        self.root, self.actor = Path(root), actor

    @property
    def tool(self) -> Path:
        return self.root / ".meshkore" / "tool" / "meshkore.py"

    def available(self) -> bool:
        return self.tool.is_file() and (self.root / ".meshkore" / "project.db").is_file()

    def run(self, *argv: str) -> tuple[int, Any]:
        return _load(str(self.tool)).call(self.root, ["--actor", self.actor, *argv])

    def call(self, *argv: str) -> Any:
        code, res = self.run(*argv)
        if code != 0:
            raise RuntimeError(f"meshkore {' '.join(argv[:2])}: {res.get('error', res) if isinstance(res, dict) else res}")
        return res

    def show(self, ref: str) -> dict | None:
        code, res = self.run("show", ref)
        return res if code == 0 else None

    def query(self, kind: str, *filters: str) -> list[dict]:
        return self.call("query", kind, *filters)["results"]
