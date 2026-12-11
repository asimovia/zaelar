"""A question that never sounded is shown on his screen, and so it is TOLD: his yes answers it (V2-965 live test).

Live (v3.221): a worker asked his yes for three mails. The question was claimed for the manager's voice (the claim
paints nothing: its mouth writes the line), the voice ended `unknown` without beginning, and the mouth — a notice
never started — wrote nothing and noted nothing; back to `owed`, with his screen already open and no push device,
nobody showed it. `asked_last` never knew it: his «Sí, mándalos.» two seconds later found no open question he had
heard (no hand-back, the answer door «undecided»), and after a new client of the same account it was the same.

The mouth still writes nothing for a line that never began (decided: «its other way shows it once»). That other way
now acts at once: released to `owed` with a screen of his open, the line is drained to THAT screen — painted once,
`shown`, and a question there is noted TOLD; a screen that connects later drains an owed question the same way.
Exact sequences: the ask claimed → its voice never began → released → his yes 2 s later answers it; the ask owed →
a new client of the same account → his yes answers it. No screen open: it stays owed for its next screen. A notice
that is no question is shown and notes nothing.

Disarm: drop the release's drain → the first case is red; drop the drain's note → both cases are red.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from nucleo.circuit import asked_last


@pytest.fixture
def ledger(monkeypatch):
    from nucleo import runstate
    from nucleo.pulse import notice_claim, notices
    from voice import proactive
    monkeypatch.setattr(runstate, "stopped", lambda: False)
    monkeypatch.setattr(notices, "push", lambda row: 0)
    shown = []
    monkeypatch.setattr("voice.observer.emit", lambda kind, label, **kw: shown.append((kind, kw.get("text"))))
    held = {"v": True}
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: held["v"])

    async def no_voice(title, text, **kw):
        return False
    monkeypatch.setattr(proactive, "notify", no_voice)
    screen = {"open": True}
    from nucleo.conversation_host import owed
    monkeypatch.setattr(owed, "_screen_open", lambda: screen["open"])
    asked_last.reset()
    yield notices, shown, held, screen
    asked_last.reset()


def _he_answers_after() -> None:
    time.sleep(0.002)
    asked_last.began(time.time())


def _claimed_then_never_sounded(notices, key: str, text: str = "w_ready: shall I send it?") -> None:
    from nucleo.conversation_host.owed import NoticesOwed
    r = asyncio.run(notices.notify("zaelar", text, key=key))
    assert r["state"] == "claimed", r                                    # the manager's voice holds it
    NoticesOwed().release(key)                                           # its voice ended unknown, never began


def test_a_question_whose_voice_never_began_is_shown_on_the_open_screen_and_told(ledger):
    notices, shown, _held, _screen = ledger
    _claimed_then_never_sounded(notices, "ask:q1")
    _he_answers_after()                                                  # «Sí, mándalos.» 2 s later
    assert asked_last.last("q1"), "the question on his screen was never told: his yes finds nothing open"
    assert notices.by_key("ask:q1")["state"] == "shown" and ("notify", "w_ready: shall I send it?") in shown
    assert notices.drain_to_screen() == 0, "shown once"


def test_no_screen_open_it_stays_owed_for_the_next(ledger):
    notices, _shown, _held, screen = ledger
    screen["open"] = False
    _claimed_then_never_sounded(notices, "ask:q2")
    assert notices.by_key("ask:q2")["state"] == "owed" and not asked_last.last("q2")


def test_a_notice_that_asks_nothing_is_shown_and_notes_no_question(ledger):
    notices, _shown, _held, _screen = ledger
    _claimed_then_never_sounded(notices, "task:t1:abc", "w_done")
    _he_answers_after()
    assert notices.by_key("task:t1:abc")["state"] == "shown" and not asked_last.last("t1")


def test_an_owed_question_drained_to_a_new_screen_is_told(ledger):
    notices, _shown, held, _screen = ledger
    held["v"] = False                                                    # the old room is gone: owed, not claimed
    r = asyncio.run(notices.notify("zaelar", "w_ready: shall I send it?", key="ask:q3"))
    assert r["state"] == "owed", r
    assert notices.drain_to_screen("web:new") == 1                       # a new client of the same account
    _he_answers_after()
    assert asked_last.last("q3"), "the question painted on the new screen was never told"
