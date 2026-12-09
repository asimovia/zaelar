"""Write access to the engine's project notes, for harness code that FILES work (the incidents inbox, the
use-case workspaces).

The notes (`.meshkore/`) are a MeshKore project database local to the maintainer's machine; they never travel
in this repository. Their own tool, `.meshkore/tool/meshkore.py`, is the only door: nothing here opens the
database files. Where the notes are absent (a public clone) `available()` is False and callers file nothing.
Tests that only READ notes use `tests/_project.py`, which skips instead.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

ENGINE = Path(__file__).resolve().parent.parent


def _holds_notes(folder: Path) -> bool:
    mk = folder / ".meshkore"
    return (mk / "tool" / "meshkore.py").is_file() and (mk / "project.db").is_file()


def notes_root() -> Path:
    """The folder whose `.meshkore/` holds the project notes this run should use.

    In order: `ZAELAR_NOTES` (that folder, or the `.meshkore/` inside it); this checkout; the MAIN checkout of the
    same repository (`git rev-parse --git-common-dir`), which is where the notes live when the run is in a git
    worktree (a worktree has no `.meshkore/` of its own: it is ignored, so it never travels in a checkout). When
    none holds notes, this checkout: callers then see `available()` False and skip, with one reason.
    """
    candidates: list[Path] = []
    if env := os.environ.get("ZAELAR_NOTES", "").strip():
        p = Path(env).expanduser()
        candidates.append(p.parent if p.name == ".meshkore" else p)
    candidates.append(ENGINE)
    try:
        out = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ENGINE,
                             capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            candidates.append(Path(out.stdout.strip()).parent)
    except (OSError, subprocess.SubprocessError):
        pass
    return next((c for c in candidates if _holds_notes(c)), ENGINE)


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
