"""A pointer in `CLAUDE.md` that leads nowhere is worse than no pointer.

`CLAUDE.md` is the entry point every agent reads, and its value is entirely in the pointers it hands over: «for X,
read Y». When Y moves or is renamed, nothing fails — the next agent opens a missing note, shrugs, and works
without the context the pointer existed to give. Same shape as the drift `test_roadmap_closure.py` was written
for: documentation that decays silently.

The pointers are ids of notes in the local project database (`docs/…`, `context/…`; read with
`meshkore.py show <id>`, see tests/_project.py). Only the operator block is checked — the part of CLAUDE.md we
write; the MeshKore preamble above it is the standard's own text. A path written `../.meshkore/...` belongs to the
workspace root, which is another project: it is not checked here. On a clone without the notes every check skips.

On its first run this guard caught a real one: `CLAUDE.md` cited a doc that lives in the workspace root as if it
were an engine note. The sentence already said «from the workspace ROOT»; the pointer did not, so anyone reading
was sent to a note that would never be there.
"""
import re

import pytest

from tests import _project

DECISIONS = "docs/decisions"

# Note ids as they appear in the text: inside backticks, under docs/ or context/, no file extension.
_CITED = re.compile(r"`((?:docs|context)/[A-Za-z0-9_./-]+)`")

pytestmark = _project.skip_if_absent


def _ours() -> str:
    body = _project.config("operator_block")
    if _project.exists(DECISIONS):
        body += _project.doc(DECISIONS)
    return body


def _cited() -> list[str]:
    if not _project.available():
        return []
    return sorted({c.rstrip("/.") for c in _CITED.findall(_ours()) if not c.endswith("/") and "." not in c.rsplit("/", 1)[-1]})


def test_there_are_pointers_at_all():
    """If this ever goes to zero, the regex stopped matching the text's shape and the guard is asleep."""
    assert len(_cited()) >= 10


@pytest.mark.parametrize("ref", _cited())
def test_every_cited_doc_exists(ref):
    assert _project.exists(ref), (
        f"nuestra documentación manda leer `{ref}` y esa nota no existe. O se movió (arregla la cita) o se borró "
        f"(quita la cita): un puntero roto deja al siguiente agente trabajando sin el contexto que lo justifica.")


def test_the_brain_worker_doctrine_is_reachable():
    """Not one pointer among many: it is the one that decides how EVERY worker-side fix is aimed (operator,
    2026-08-20 — harden the resources, keep the reasoning open). If it stops being cited from the entry point it
    stops being applied, and the next agent goes back to shaping fixes like the failing scenario."""
    assert "docs/architecture/zaelar-brain-worker-doctrine" in _project.config("operator_block")
    text = _project.doc("docs/architecture/zaelar-brain-worker-doctrine")
    # The two halves and the ban are the load-bearing content; a doc that lost them is a different doc.
    for must in ("RESOURCES", "REASONING", "Change a word in the errand"):
        assert must in text, must
