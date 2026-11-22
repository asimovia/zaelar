"""A parked errand's question that nobody SAID rides the next reply (three-tasks-at-once EN, 2026-10-15).

The game was parked on «If I've got this right, you're asking me to BUILD you a new card…». With no live speaker the
gate's question fell back to a note for the model, and the reply that should carry it said only the car report's
refinement. He never heard it, so «make that one jump higher» went to the car report. Now the gate records whether
the question was spoken; one that was not rides the next reply once — unless that reply already names the errand.
"""
import asyncio
from types import SimpleNamespace

import pytest

from nucleo.dispatch import confirm as DC

GAME = "Build a small playable platform game widget, Super Mario style, with jumping"


@pytest.fixture
def park(monkeypatch):
    """The gate parks through its one door; whether the delivery SPOKE it is written on the question's row."""
    from nucleo import dispatch

    def _park(spoken: bool) -> str:
        async def deliver(rec):
            return spoken
        monkeypatch.setattr(dispatch, "_deliver_confirm", deliver)
        rec = SimpleNamespace(uid="", task_id="t1", result_summary="")
        task = SimpleNamespace(kind="code", trusted=True, context={})
        asyncio.run(DC.park("t1", rec, lambda uid: DC.remember_code_change("t1", GAME, task, uid=uid)))
        return DC.pending_confirm("t1")["question"]
    return _park


def test_an_unsaid_question_rides_the_next_reply_once(park):
    q = park(spoken=False)
    assert DC.owed_question("Got it — pure electrics only on the car report.") == q
    assert DC.owed_question("Done.") == "", "said once, never nagged"


def test_a_question_that_was_spoken_is_not_repeated(park):
    park(spoken=True)
    assert DC.owed_question("Got it — pure electrics only on the car report.") == ""


def test_a_reply_that_names_the_errand_already_carries_it(park):
    park(spoken=False)
    assert DC.owed_question("Want me to build the platform game widget first?") == ""
    assert DC.owed_question("Done.") == ""
