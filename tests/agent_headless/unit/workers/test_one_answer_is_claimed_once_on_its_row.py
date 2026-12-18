"""ONE answer per question, claimed on its row, and its act runs only as it was asked (V2-979 step 5).

The answer door claimed an answer with a set in this process's memory: a restart forgot it, a second process never saw
it, and the button and his voice could race for the same question. Now the claim is a row of the task store
(`answer_claim`, `answer:<ask_id>`) that moves by atomic transitions — accepted by <channel, entry> → started (the
reservation of the act's effect, written before it runs) → done —; whoever loses reads «already answered» with the
holder. Right before the act runs the door checks again that the question is still the row's, the row still waits (not
cancelled) and the act is the one asked (its terms, its count): else nothing runs and the row asks again. A boot
reconciles what a restart cut BEFORE anything runs: accepted is released, started is unknown — never run again blind.
`answer_soon` returning True means accepted: how far it went is the claim's own receipt. Each with its disarm.

The race is two PROCESSES: each has its own memory, so this process's once-per-answer lock (`inline_ask.take`) stands
for nothing between them and is opened here; only the row is shared.
"""
from __future__ import annotations

import asyncio
import threading

import pytest

from nucleo.circuit import answer_claim, asker
from nucleo.cli import worker_api
from nucleo.cli import worker_api_answer as wa
from nucleo.request import consent_ask as ca, inline_ask as ia
from tests.agent_headless.unit.workers.test_an_irreversible_act_waits_for_his_yes_on_its_row import (  # noqa: F401
    TURNS, _ask, world)


@pytest.fixture
def two_processes(world, monkeypatch):
    """Two answerers that share only the row: no in-process lock between them. Each reads the question at the door
    (`refusal`: «pending») and is held right AFTER that read, before anything is marked, until the other has read it too
    or has ended — so without the claim both ALWAYS read «pending» and run, and with it the loser never reaches the door
    and the winner goes on once the loser has ended. No clock decides who is first."""
    monkeypatch.setattr(ia, "take", lambda ask_id: True)
    cv, met = threading.Condition(), threading.local()
    world["at_door"], world["ended"] = 0, 0
    real = wa.refusal

    def _refusal(*a, **k):
        why = real(*a, **k)
        if not getattr(met, "done", False):
            met.done = True
            with cv:
                world["at_door"] += 1
                cv.notify_all()
                assert cv.wait_for(lambda: world["at_door"] >= 2 or world["ended"] >= 1, timeout=60), "a thread hung"
        return why
    monkeypatch.setattr(wa, "refusal", _refusal)
    world["cv"] = cv
    return world


def _at_once(world, *calls) -> list:
    out = [None] * len(calls)
    cv = world.get("cv") or threading.Condition()

    def _run(i, call):
        worker_api._ACTS.clear()                  # its own process: nothing of the other in memory
        try:
            out[i] = asyncio.run(call())
        finally:
            with cv:
                world["ended"] = world.get("ended", 0) + 1
                cv.notify_all()
    ts = [threading.Thread(target=_run, args=(i, c)) for i, c in enumerate(calls)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(120)
    return out


def _no_claim(monkeypatch):
    """Disarm: the claim of the old door — every caller wins it."""
    monkeypatch.setattr(answer_claim, "claim", lambda uid, ask_id, **k: (True, {}))
    monkeypatch.setattr(answer_claim, "start", lambda uid, ask_id, act=None: "")


def _button_and_voice(world, lang):
    row, ask_id = _ask(world, lang)
    return row, ask_id, _at_once(world, lambda: worker_api.answer_task(row, ask_id, ca.yes_no()[0]),
                                 lambda: worker_api.answer(ask_id, TURNS[lang][2], choice=0))


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_the_button_and_his_voice_at_once_run_one_act(two_processes, lang):
    row, ask_id, took = _button_and_voice(two_processes, lang)
    assert two_processes["at_door"] == 1, "the loser reached the door: the claim did not stop it"
    assert len(two_processes["dispatched"]) == 1, two_processes["dispatched"]
    assert sorted(took) == [False, True], took
    refused = [x for k, lab, x in two_processes["events"] if x.get("why") == wa.ANSWERED and x.get("ask_id") == ask_id]
    assert refused and refused[0].get("holder", {}).get("channel") in ("screen", "words"), "the loser is not told who"
    assert answer_claim.stage(ask_id, row) == answer_claim.DONE


def test_disarm_without_the_claim_the_button_and_his_voice_run_it_twice(two_processes, monkeypatch):
    _no_claim(monkeypatch)
    _button_and_voice(two_processes, "en")
    assert two_processes["at_door"] == 2, "the race was not held: both must read «pending»"
    assert len(two_processes["dispatched"]) == 2, "the race test cannot see two acts"


def _two_threads(world, lang):
    _row, ask_id = _ask(world, lang)
    yes = TURNS[lang][2]
    return _at_once(world, lambda: worker_api.answer(ask_id, yes, choice=0), lambda: worker_api.answer(ask_id, yes, choice=0))


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_two_answers_on_two_threads_run_one_act(two_processes, lang):
    assert sorted(_two_threads(two_processes, lang)) == [False, True]
    assert two_processes["at_door"] == 1 and len(two_processes["dispatched"]) == 1


def test_disarm_two_threads_without_the_claim_run_it_twice(two_processes, monkeypatch):
    _no_claim(monkeypatch)
    _two_threads(two_processes, "es")
    assert two_processes["at_door"] == 2 and len(two_processes["dispatched"]) == 2


# ── a restart between the claim and the act ──────────────────────────────────────────────────────────────────────
def _restart():
    worker_api._ACTS.clear()
    ia._TAKEN.clear()


def _accepted_then_cut(world, lang):
    row, ask_id = _ask(world, lang)
    assert answer_claim.claim(row, ask_id, channel="words")[0]        # accepted; the process dies before its act
    _restart()
    return row, ask_id


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_a_claim_cut_before_its_act_is_released_at_boot_and_runs_once(world, lang):
    row, ask_id = _accepted_then_cut(world, lang)
    assert (row, ask_id, "released") in answer_claim.reconcile()
    assert asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0)) is True
    assert asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0)) is False
    assert len(world["dispatched"]) == 1


def test_disarm_without_the_boots_reconcile_a_cut_claim_holds_the_question_for_ever(world):
    _row, ask_id = _accepted_then_cut(world, "en")
    assert asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0)) is False
    assert world["dispatched"] == [], "a claim no boot released still holds his question"


def _started_then_cut(world, monkeypatch, lang):
    """His yes reserved the act and the process died while it ran: nothing after the reservation is written."""
    row, ask_id = _ask(world, lang)
    from nucleo.acts import data_ops

    class Cut(BaseException):
        pass

    async def _dies(wid, action, payload, **kw):
        world["dispatched"].append((wid, action, dict(payload or {}), kw.get("row")))
        raise Cut()
    with monkeypatch.context() as m:
        m.setattr(data_ops, "dispatch_and_report", _dies)
        for name in ("done", "release", "unknown"):                    # a dead process writes nothing more
            m.setattr(answer_claim, name, lambda *a, **k: False)
        with pytest.raises(Cut):
            asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0))
    _restart()
    return row, ask_id


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_a_claim_cut_while_its_act_ran_is_unknown_and_never_run_again(world, monkeypatch, lang):
    row, ask_id = _started_then_cut(world, monkeypatch, lang)
    assert answer_claim.stage(ask_id, row) == answer_claim.STARTED
    assert (row, ask_id, answer_claim.UNKNOWN) in answer_claim.reconcile()
    assert asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0)) is False
    assert len(world["dispatched"]) == 1, "an act a restart cut ran again blind"


def test_disarm_a_cut_reservation_released_at_boot_leaves_his_act_open_to_a_blind_second_run(world, monkeypatch):
    row, ask_id = _started_then_cut(world, monkeypatch, "en")
    monkeypatch.setattr(answer_claim, "unknown", lambda uid, a: answer_claim.release(uid, a, ran_nothing=True))
    answer_claim.reconcile()
    assert answer_claim.stage(ask_id, row) == "", "the cut test cannot see a reservation released"


def test_the_boot_reconciles_the_claims_before_anything_runs_again():
    """Disarm: the reconcile moves after the queue's relaunch (or out of the boot) → red."""
    import inspect

    from server.boot import brain
    src = inspect.getsource(brain.dispatcher)
    assert "answer_claim.reconcile()" in src and src.index("answer_claim.reconcile()") < src.index(
        "nucleo_queue_boot.at_boot()")


# ── the act runs only as it was asked ────────────────────────────────────────────────────────────────────────────
def _between_yes_and_act(monkeypatch, do):
    real = answer_claim.start

    def _start(uid, ask_id, act=None):
        do(uid)
        return real(uid, ask_id, act)
    monkeypatch.setattr(answer_claim, "start", _start)


def _moved_to(uid: str, **payload) -> None:
    art = asker.artefact(uid)
    art["retained"] = {**art["retained"], "payload": {**(art["retained"].get("payload") or {}), **payload}}
    asker.keep(uid, art)


LISTS = {"es": ("vacía la lista del trabajo", "¿Vacío la lista del trabajo?"),
         "en": ("clear the work list", "Clear the work list?")}


def _ask_list(world, lang: str) -> tuple[str, str]:
    """A held act with a DECLARED destination: the agenda's `clear_list` of one list."""
    from nucleo.request import model as rq
    words, question = LISTS[lang]
    rq.begin(words)
    row, ask_id = ca.ask_consent("agenda", "clear_list", {"list": "work"}, question, text=words)
    assert row and ask_id, "the question found no row"
    world["rows"].append(row)
    return row, ask_id


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_an_act_whose_destination_moved_after_the_question_does_not_run_and_is_asked_again(world, monkeypatch, lang):
    row, ask_id = _ask_list(world, lang)
    with monkeypatch.context() as m:
        _between_yes_and_act(m, lambda uid: _moved_to(uid, list="home"))
        asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0))
    assert world["dispatched"] == [], "an act that moved ran on the yes to what it was"
    again = asker.artefact(row)
    assert again.get("ask_id") != ask_id and again.get("state") == "pending", "the row does not ask again"
    _restart()
    assert asyncio.run(worker_api.answer(str(again["ask_id"]), TURNS[lang][2], choice=0)) is True
    assert [d[2].get("list") for d in world["dispatched"]] == ["home"], "his yes to it now does not run it as it is"


def test_a_loose_key_the_model_adds_is_not_another_act():
    """The identity is the owner's (`consent_ask._same_act`): a key the card does not declare moves nothing."""
    asked = {"widget": "agenda", "action": "clear_list", "payload": {"list": "work"}}
    assert ca.same_act(asked, {**asked, "payload": {"list": "work", "note": "x"}})
    assert not ca.same_act(asked, {**asked, "payload": {"list": "home"}})
    assert not ca.same_act({**asked, "n": 3}, {**asked, "n": 5})


def test_disarm_an_act_checked_only_at_its_claim_runs_what_moved(world, monkeypatch):
    row, ask_id = _ask_list(world, "en")
    monkeypatch.setattr(answer_claim, "stands", lambda uid, ask_id, act=None: "")
    _between_yes_and_act(monkeypatch, lambda uid: _moved_to(uid, list="home"))
    asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0))
    assert world["dispatched"], "the moved-act test cannot see an act run although it moved"


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_a_count_that_moved_after_the_question_does_not_run_and_is_asked_again(world, monkeypatch, lang):
    row, ask_id = _ask(world, lang)
    art = asker.artefact(row)
    art["retained"]["n"] = art["as_asked"]["n"] = 3   # the question said three
    asker.keep(row, art)
    monkeypatch.setattr(ca, "_count_of", lambda retained: 5)
    monkeypatch.setattr(ca, "ask_again", lambda entry, **k: {"outcome": "asked_again", "ask_id": "again", "question": "q"})
    asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0))
    assert world["dispatched"] == []


def test_disarm_a_count_not_counted_again_runs_with_the_old_count(world, monkeypatch):
    row, ask_id = _ask(world, "es")
    monkeypatch.setattr(ca, "recount", lambda entry, **k: None)
    monkeypatch.setattr(ca, "_count_of", lambda retained: 5)
    asyncio.run(worker_api.answer(ask_id, TURNS["es"][2], choice=0))
    assert len(world["dispatched"]) == 1


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_a_question_cancelled_between_his_yes_and_its_act_does_not_run(world, monkeypatch, lang):
    from nucleo import circuit
    row, ask_id = _ask(world, lang)
    _between_yes_and_act(monkeypatch, lambda uid: circuit.settle(row=uid, state="cancelled", by="him", why="stop"))
    asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0))
    assert world["dispatched"] == []


def test_disarm_a_cancelled_row_not_read_again_runs_the_act(world, monkeypatch):
    from nucleo import circuit
    row, ask_id = _ask(world, "en")
    monkeypatch.setattr(answer_claim, "stands", lambda uid, ask_id, act=None: "")
    _between_yes_and_act(monkeypatch, lambda uid: circuit.settle(row=uid, state="cancelled", by="him", why="stop"))
    asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0))
    assert len(world["dispatched"]) == 1


# ── accepted is not done ─────────────────────────────────────────────────────────────────────────────────────────
def _soon_then_stages(world, monkeypatch, lang):
    from nucleo import dispatch
    from nucleo.acts import data_ops
    monkeypatch.setattr(dispatch, "_LOOP", None, raising=False)
    row, ask_id = _ask(world, lang)
    seen = {}

    async def _act(wid, action, payload, **kw):
        seen["while_it_runs"] = answer_claim.stage(ask_id)
        world["dispatched"].append((wid, action, dict(payload or {}), kw.get("row")))
        return {"ok": True}
    monkeypatch.setattr(data_ops, "dispatch_and_report", _act)

    async def _go():
        took = wa.answer_soon(ask_id, TURNS[lang][2], choice=0)
        for _ in range(10000):                    # until its act ran: counted in loop turns, never in seconds
            if answer_claim.stage(ask_id) in (answer_claim.DONE, answer_claim.UNKNOWN) and world["dispatched"]:
                break
            await asyncio.sleep(0)
        seen["after_it_ran"] = answer_claim.stage(ask_id)
        return took
    took = asyncio.run(_go())
    stages = [x.get("stage") for k, lab, x in world["events"] if x.get("cat") == "answer_claim" and x.get("ask_id") == ask_id]
    return took, seen, stages


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_answer_soon_true_is_accepted_never_done_until_its_act_ran(world, monkeypatch, lang):
    took, seen, stages = _soon_then_stages(world, monkeypatch, lang)
    assert took is True and seen["while_it_runs"] == answer_claim.STARTED, seen
    assert seen["after_it_ran"] == answer_claim.DONE and len(world["dispatched"]) == 1
    assert stages == [answer_claim.ACCEPTED, answer_claim.STARTED, answer_claim.DONE], stages


def test_disarm_a_reservation_written_done_reads_done_before_its_act_ended(world, monkeypatch):
    monkeypatch.setattr(answer_claim, "start", lambda uid, a, act=None: "" if answer_claim._to(
        uid, a, (answer_claim.ACCEPTED,), answer_claim.DONE) else answer_claim.GONE)
    _took, seen, _stages = _soon_then_stages(world, monkeypatch, "en")
    assert seen["while_it_runs"] == answer_claim.DONE, "the stage test cannot see «done» said too early"
