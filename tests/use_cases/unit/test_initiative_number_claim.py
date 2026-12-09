"""Reading the highest number closes the read side of the race; the WRITE side is the one that bites.

Three collisions on 2026-08-20 — V2-170, then V2-216 and V2-217 against the fixing agent's work — each
renumbered by hand afterwards. The window is not theoretical: between picking the number and writing the file
there are a dozen lines and another piece of disk I/O (`claim_task`), and the other agent files initiatives of
its own the whole time.

A duplicated number is the worst kind of collision here. Nothing errors, two unrelated pieces of history answer
to the same name, and every cross-reference written before the reuse silently points at the wrong one.
"""
from __future__ import annotations

import pytest

from tests import _project
from tests.use_cases.e2e.agent import initiative as I


@pytest.fixture(autouse=True)
def proj(tmp_path, monkeypatch):
    root = _project.scratch(tmp_path)
    monkeypatch.setattr(I, "PROJECT", root)
    monkeypatch.setattr(I, "_numbers_claimed_by_commits", lambda: set())
    return root


def test_two_claims_in_a_row_never_share_a_number():
    n1, p1 = I.claim_initiative("caso-a")
    n2, p2 = I.claim_initiative("caso-b")
    assert n1 != n2, "dos reservas seguidas se llevaron el mismo número"
    assert p1.exists() and p2.exists()


def test_the_record_exists_the_INSTANT_the_number_is_handed_out():
    """The whole point: if only the number came back, the window would stay open until somebody wrote."""
    n, note = I.claim_initiative("caso")
    assert note.exists(), "el número se entregó sin reservar el registro: la carrera sigue abierta"
    assert note.id == f"V2-{n:03d}" and note.row()["extra"]["uc"] == "caso"


def test_a_number_taken_under_ANOTHER_subject_is_skipped(monkeypatch):
    """This is the collision that actually happened: same number, different subject, no error anywhere. The
    other agent takes the number between our read and our write."""
    n = I._next_initiative_number()
    I._notes().call("new", "initiative", f"id=V2-{n:03d}", "title=del otro agente")
    monkeypatch.setattr(I, "_next_initiative_number", lambda: n)       # our read was taken before its write
    got, _ = I.claim_initiative("mi-caso")
    assert got > n
    assert I._notes().show(f"V2-{n:03d}")["title"] == "del otro agente"


def test_a_CLOSED_number_is_never_reissued():
    """Closed work still owns its name — reissuing it makes every older cross-reference point at the wrong
    thing, silently."""
    I._notes().call("new", "initiative", "id=V2-050", "title=cerrado", "status=done")
    got, _ = I.claim_initiative("nuevo")
    assert got > 50
