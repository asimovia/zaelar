"""The engine's project notes, for the tests that check code against them.

The notes (`.meshkore/`: docs, criteria, initiatives, tasks, team) are a MeshKore project database that lives on the
maintainer's machine and never travels in this repository. Its own tool, `.meshkore/tool/meshkore.py`, is the only
door to it. A test that reads a note asks here: on a clone without the notes it skips with one reason, instead of
each test inventing its own check.

    from tests import _project
    body = _project.doc("context/glossary")          # skips when the notes are absent
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.notes import ENGINE, _load, notes_root

# The folder whose `.meshkore/` holds the notes: this checkout, the main checkout when run from a git worktree,
# or `ZAELAR_NOTES` (see `tests/notes.py::notes_root`).
ROOT = notes_root()
TOOL = ROOT / ".meshkore" / "tool" / "meshkore.py"
DB = ROOT / ".meshkore" / "project.db"
ABSENT = "the project notes (.meshkore/) are local to the maintainer's machine and not in this clone"


def available() -> bool:
    return TOOL.is_file() and DB.is_file()


def require() -> None:
    if not available():
        pytest.skip(ABSENT)


skip_if_absent = pytest.mark.skipif(not available(), reason=ABSENT)


def _tool():
    return _load(str(TOOL))


def call(*argv: str) -> Any:
    """Run one tool command in process; returns its result (the `--json` shape). Raises on an error."""
    require()
    code, res = _tool().call(ROOT, list(argv))
    if code != 0:
        raise LookupError(f"meshkore {' '.join(argv)}: {res}")
    return res


def exists(ref: str) -> bool:
    require()
    code, _ = _tool().call(ROOT, ["show", ref])
    return code == 0


def doc(ref: str) -> str:
    """The body of one record (a doc, an initiative, a member, a task)."""
    return call("show", ref)["body"]


def record(ref: str) -> dict:
    return call("show", ref)


def query(kind: str, *filters: str) -> list[dict]:
    """Records of one kind (`doc`, `initiative`, `task`, `member`, `module`), optionally `field=value` filters."""
    return call("query", kind, *filters)["results"]


def config(key: str) -> str:
    return call("config", "get", key)["text"]


def scratch(folder: Path) -> Path:
    """A fresh, empty project in `folder` (made by the same tool), for tests of code that WRITES notes.
    Returns `folder`, the directory holding its `.meshkore/`. Skips on a clone without the notes."""
    require()
    folder.mkdir(parents=True, exist_ok=True)
    code, res = _tool().call(folder, ["init", "scratch"])
    if code != 0:
        raise RuntimeError(f"meshkore init: {res}")
    return folder
