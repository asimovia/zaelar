"""A browser act that commits him is DECLARED by whoever drives the tab and decided by the one consent rule; when it
needs his yes the act goes back to the worker, who asks him and is resumed with his answer.

What he lived (2026-12-03, a search for the earliest inspection slot): the browser's own gate read the page, judged a
plate typed into a search form to be a submit of his identity, held the worker's call, asked him by itself with a
sentence made of two templates — twice per question, three questions — and let the question lapse in silence. The
worker never asked, never ended its turn, and his answer had nobody to resume.

Now nothing in the browser reads the page to guess, waits for him or speaks to him (`widgets/navegador/click_gate`).
The variants are another act type and another language of his words; the last test is the disarm.
"""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from memory import db as memdb
from memory import tasks_store as ts
from widgets.navegador import click_gate


@pytest.fixture
def row(tmp_path, monkeypatch):
    from nucleo import consent, dispatch
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    monkeypatch.setattr(consent, "_overrides_path", lambda: tmp_path / "consent.json")
    consent._reset_for_tests()

    def make(uid: str, heard: str):
        ts.task_put({"id": uid, "title": heard[:60], "goal": heard, "state": "running", "created_at": int(time.time())})
        ts.task_patch(uid, progress={"card": {"heard": heard}})
        monkeypatch.setattr(dispatch, "record_by_nav_task", lambda _t: SimpleNamespace(task_id="9", uid=uid))
        return uid
    return make


def test_a_step_of_the_browsing_declares_nothing_and_runs(row):
    row("b-1", "Find the earliest inspection slot near me")
    assert click_gate.may_act("t1", {"ref": 14}) == (True, "")
    assert click_gate.may_act("t1", {"x": 300, "y": 220, "text": "1234 KKS", "submit": True}) == (True, "")


@pytest.mark.parametrize("cls", click_gate.COMMITS)
def test_a_declared_commit_goes_back_to_its_worker_with_what_to_do(row, cls):
    row("b-2", "Find the earliest inspection slot near me")
    ok, told = click_gate.may_act("t1", {"ref": 14, "commits": cls})
    assert not ok and cls in told
    assert "bridge ask" in told and "END YOUR TURN" in told and "--confirmed-by" in told, \
        "the worker is told how the question is asked and how his yes comes back"


@pytest.mark.parametrize("heard, cited", [
    ("Book the earliest slot at the Solsona station, go ahead and confirm it", "go ahead and confirm it"),
    ("Reserva la primera cita en Solsona y confírmala sin preguntarme", "confírmala sin preguntarme")])
def test_his_own_words_on_the_task_are_his_yes(row, heard, cited):
    row("b-3", heard)
    assert click_gate.may_act("t1", {"commits": "web.commit", "confirmed_by": cited}) == (True, "")
    ok, _told = click_gate.may_act("t1", {"commits": "web.commit", "confirmed_by": "yes, pay with my card"})
    assert not ok, "a sentence he never said on this task confirms nothing"


def test_a_tab_no_task_owns_cannot_commit(monkeypatch):
    from nucleo import dispatch
    monkeypatch.setattr(dispatch, "record_by_nav_task", lambda _t: None)
    ok, told = click_gate.may_act("t1", {"commits": "web.commit", "confirmed_by": "go ahead"})
    assert not ok and "no task" in told


def test_the_door_stands_before_every_route_to_the_mouse_and_the_keyboard(row, monkeypatch):
    """Wired once, in `agent_act`: a refused commit moves nothing, on every route."""
    import asyncio

    from widgets.navegador.owner import browser_steps
    row("b-4", "Find the earliest inspection slot near me")

    class _Tab(browser_steps._StepsMixin):
        task_id, refs = "t1", {14: object()}

        async def ensure(self):
            return SimpleNamespace(url="https://example.org/")
    for action, args in (("click", {"ref": 14}), ("click_at", {"x": 1, "y": 2}), ("press", {"key": "Enter"}),
                         ("type", {"ref": 14, "text": "x", "submit": True}),
                         ("type_at", {"x": 1, "y": 2, "text": "x", "submit": True})):
        ok, told = asyncio.run(_Tab().agent_act(action, {**args, "commits": "web.commit"}))
        assert not ok and "needs his yes" in told, action


def test_disarmed_without_the_rule_a_declared_commit_would_run(row, monkeypatch):
    from nucleo import consent
    row("b-5", "Find the earliest inspection slot near me")
    monkeypatch.setattr(consent, "decide_act", lambda cls, **kw: {"verdict": consent.RUN, "why": "disarmed"})
    assert click_gate.may_act("t1", {"commits": "payment.authorize"}) == (True, "")
