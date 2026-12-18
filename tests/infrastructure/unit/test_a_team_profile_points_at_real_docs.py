"""A team member's `context` is what that agent reads before working — and it had decayed.

Same shape as `test_context_points_at_real_docs.py`, one table over. Each member of the project notes carries a
`context` list: the notes that member starts with. Nothing loads them at runtime in this repo, so a renamed note
breaks nothing — the next session just starts without the context the pointer existed to give.

Measured on the first run (2026-08-29): **12 dead pointers across 8 of the 9 profiles**, written against a layout
that no longer existed.

**Skips on a clone without the notes** (`tests/_project.py`): the team lives in the local project database, which
never travels in this repository.
"""
import pytest

from tests import _project

pytestmark = _project.skip_if_absent

ROOT = _project.ROOT


def _members() -> list[dict]:
    return _project.query("member") if _project.available() else []


@pytest.mark.parametrize("member", [m["id"] for m in _members()])
def test_every_context_pointer_of_a_member_exists(member):
    rec = _project.record(member)
    refs = list(rec.get("context") or []) + list((rec.get("extra") or {}).get("refs") or [])
    dead = [r for r in refs if not _project.exists(r) and not (_project.ENGINE / r).exists()]
    assert not dead, (
        f"«{member}» starts its agent with {dead}, which does not exist. A pointer to nowhere is worse than none: "
        f"nothing fails, the agent simply works without that context.")


def test_there_are_members_to_check():
    """Sensitivity: if the query stopped finding them, the test above would pass empty and silently."""
    assert len(_members()) >= 5


def test_the_use_case_tester_carries_what_it_needs_to_start():
    """The profile that lets the measurement resume from an empty context: the map, harness, stages and marker."""
    body = _project.doc("use-case-tester")
    for piece in ("tests/run_testmap.py", "tests.use_cases.lab", "tests.use_cases.e2e.agent.run",
                  "tests/use_cases/STATUS.md", "43921", "43922"):
        assert piece in body, f"the profile does not say «{piece}», which it needs to start"


@pytest.mark.parametrize("member", ["use-case-tester", "dev-main", "dev-memory", "dev-mobile"])
def test_the_two_that_talk_know_THROUGH_WHERE(member):
    """The tester measures and the developer fixes; they coordinate through a private cluster. A profile that does
    not say where its credentials are falls back to copy-paste by the operator. The POINTER is checked, never a
    value."""
    body = _project.doc(member)
    assert "cluster-use-cases.env" in body, f"«{member}» does not say where the cluster credentials are"
    for var in ("MESHKORE_UC_CLUSTER_ID", "MESHKORE_UC_TOKEN"):
        assert var in body, f"«{member}» does not name {var}"
    assert (ROOT / ".meshkore/credentials/cluster-use-cases.env").exists(), (
        "the credential file the profiles cite is not in the store")


def test_the_MEMORY_profile_says_where_to_start():
    """The profile that lets memory work resume from an empty context: the module design, the operator's REAL
    database (only touched in a copy), the sandboxes with the turn's EVIDENCE, and the inherited backend trap."""
    body = _project.doc("dev-memory")
    for piece in ("zaelar-memory", "memory/_data/zaelar.db", "sandbox.db", "events",
                  "ZAELAR_EMBED_BACKEND", "test_memory_owes_nucleo_nothing.py",
                  "mem_processor.py", "python -m tests run memory"):   # the one runner (2026-12-16), no second path
        assert piece in body, f"the profile does not say «{piece}», which it needs to start"
