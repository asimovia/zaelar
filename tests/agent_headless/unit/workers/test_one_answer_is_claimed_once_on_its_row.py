"""ONE answer per question, a state of the question itself, and its act runs only as it was asked (V2-979 step 5).

The answer door claimed an answer with a set in this process's memory: a restart forgot it, a second process never saw
it, and the button and his voice could race for the same question. Now the claim is a field of the question's own
artefact on its row (`answer_claim`): its generation (`gen`, minted when it is asked), its revision (`rev`, grows on
every write) and `claim` — accepted by <channel, entry> → started (the reservation, written before the act runs) →
done | unknown. Every move is ONE compare-and-set on the generation and revision its caller read, and taking or
reserving also needs, in the same statement, the row still waiting on that question: whoever loses reads «already
answered» with the holder; a question cancelled, replaced or moved under his yes runs nothing and consumes nothing.
Only the holder moves its claim or marks the question answered. A question replaced while its act ran is filed by its
generation first. A boot that holds the one-engine lock reconciles what an EARLIER boot left: accepted is released,
started is unknown — never run again blind; a boot beside a live engine settles nothing. A store that fails is no
answer given. A door called with no row and no artefact runs nothing. The claim names its entry by id, never by his
words. `answer_soon` returning True means accepted: how far it went is the claim's own receipt. Each with its disarm.

The race is two PROCESSES: each has its own memory (`worker_api._ACTS`); only the row is shared.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import threading

import pytest

from nucleo.circuit import answer_claim, asker, ledger
from nucleo.cli import worker_api
from nucleo.cli import worker_api_answer as wa
from nucleo.request import consent_ask as ca, inline_ask as ia
from tests.agent_headless.unit.workers.test_an_irreversible_act_waits_for_his_yes_on_its_row import (  # noqa: F401
    TURNS, _ask, world)

A = answer_claim
_REAL_TO = A._to


@pytest.fixture
def two_processes(world, monkeypatch):
    """Two answerers that share only the row. Each reads the question at the door (`_refusal`: «pending») and is held
    right AFTER that read, before anything is marked, until the other has read it too or has ended — so without the
    claim both ALWAYS read «pending» and run, and with it the loser never reaches the door. No clock decides."""
    cv, met = threading.Condition(), threading.local()
    world["at_door"], world["ended"] = 0, 0
    real = wa._refusal

    def _refusal(*a, **k):
        why = real(*a, **k)
        if not getattr(met, "done", False):
            met.done = True
            with cv:
                world["at_door"] += 1
                cv.notify_all()
                assert cv.wait_for(lambda: world["at_door"] >= 2 or world["ended"] >= 1, timeout=60), "a thread hung"
        return why
    monkeypatch.setattr(wa, "_refusal", _refusal)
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


def _disarm_inline_reservation(monkeypatch):
    """The inline decision write also checks the reservation. Disable both checks only in negative controls."""
    from nucleo.request import inline_answer
    monkeypatch.setattr(wa, "_approve", lambda *a: True)
    monkeypatch.setattr(ia, "take", lambda *a, **k: True)
    monkeypatch.setattr(inline_answer, "_decided", lambda *a: True)


def _no_claim(monkeypatch):
    """Disarm: the claim of the old door — every caller wins it."""
    monkeypatch.setattr(A, "claim", lambda uid, ask_id, **k: (True, {}))
    monkeypatch.setattr(A, "holder", lambda c: "disarmed")
    _disarm_inline_reservation(monkeypatch)
    monkeypatch.setattr(A, "start", lambda uid, ask_id, act=None, **k: "")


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
    assert A.stage(ask_id, row) == A.DONE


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
def _restart(monkeypatch):
    """A new process: nothing in memory, another boot, and it holds the one-engine lock (it is the only engine)."""
    from nucleo import one_engine, runtime_ids
    worker_api._ACTS.clear()
    monkeypatch.setattr(one_engine, "owns_lock", lambda: True)
    monkeypatch.setattr(runtime_ids, "_PROCESS", A.token())
    monkeypatch.setattr(one_engine, "_held", object())


def _accepted_then_cut(world, monkeypatch, lang):
    row, ask_id = _ask(world, lang)
    assert A.claim(row, ask_id, channel="words")[0]                    # accepted; the process dies before its act
    _restart(monkeypatch)
    return row, ask_id


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_a_claim_cut_before_its_act_is_released_at_boot_and_runs_once(world, monkeypatch, lang):
    row, ask_id = _accepted_then_cut(world, monkeypatch, lang)
    assert (row, ask_id, "released") in A.reconcile()
    assert asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0)) is True
    assert asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0)) is False
    assert len(world["dispatched"]) == 1


def test_disarm_without_the_boots_reconcile_a_cut_claim_holds_the_question_for_ever(world, monkeypatch):
    _row, ask_id = _accepted_then_cut(world, monkeypatch, "en")
    assert asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0)) is False
    assert world["dispatched"] == [], "a claim no boot released still holds his question"


def test_a_boot_settles_only_the_claims_of_an_earlier_boot(world):
    """The claim of THIS boot is a live answer, not one a restart cut: the reconcile leaves it. Disarm: the boot
    stamp is not compared → its own live claim is released under it → red."""
    from nucleo import one_engine
    row, ask_id = _ask(world, "en")
    A.claim(row, ask_id, channel="words")
    real, one_engine._held = one_engine._held, object()
    try:
        assert A.reconcile() == [] and A.stage(ask_id, row) == A.ACCEPTED
    finally:
        one_engine._held = real


_HOLD = ("import sys; from nucleo import one_engine; assert one_engine.hold('a') is None; "
         "print('held', flush=True); sys.stdin.read()")


def test_a_boot_beside_a_live_engine_settles_nothing(world, monkeypatch, tmp_path):
    """B boots while A — another PROCESS — holds the real one-engine lock: B releases nothing of A's. Once A is gone
    and B holds the lock, B settles what A left. Disarm: reconcile without the lock check → red."""
    from nucleo import one_engine, runtime_ids
    monkeypatch.setenv("ZAELAR_LOCK_DIR", str(tmp_path))
    monkeypatch.setattr(one_engine, "_held", None)
    a = subprocess.Popen([sys.executable, "-c", _HOLD], cwd=os.getcwd(), env={**os.environ},
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert a.stdout.readline().strip() == "held", "A did not take the lock"
        row, ask_id = _ask(world, "en")
        assert A.claim(row, ask_id, channel="words")[0]               # A's live answer (as A wrote it)
        monkeypatch.setattr(runtime_ids, "_PROCESS", A.token())           # B: another boot
        assert one_engine.hold("b") is not None and one_engine._held is None, "B took a lock A holds"
        assert A.reconcile() == [] and A.stage(ask_id, row) == A.ACCEPTED, "B settled a live engine's answer"
    finally:
        a.stdin.close()
        a.wait(30)
    try:
        assert one_engine.hold("b") is None                            # A is gone: B is the engine now
        assert (row, ask_id, "released") in A.reconcile()
    finally:
        if one_engine._held is not None:
            one_engine._held.close()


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
            m.setattr(A, name, lambda *a, **k: False)
        with pytest.raises(Cut):
            asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0))
    _restart(monkeypatch)
    return row, ask_id


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_a_claim_cut_while_its_act_ran_is_unknown_and_never_run_again(world, monkeypatch, lang):
    row, ask_id = _started_then_cut(world, monkeypatch, lang)
    assert A.stage(ask_id, row) == A.STARTED
    assert (row, ask_id, A.UNKNOWN) in A.reconcile()
    assert asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0)) is False
    assert len(world["dispatched"]) == 1, "an act a restart cut ran again blind"


def test_disarm_a_cut_reservation_released_at_boot_leaves_his_act_open_to_a_blind_second_run(world, monkeypatch):
    row, ask_id = _started_then_cut(world, monkeypatch, "en")
    monkeypatch.setattr(A, "_to", lambda uid, a, frm, state, by, **k: _REAL_TO(   # the boot releases a reservation
        uid, a, frm, "" if state == A.UNKNOWN else state, by, **k))
    A.reconcile()
    assert A.stage(ask_id, row) == "", "the cut test cannot see a reservation released"


def test_the_boot_reconciles_the_claims_before_anything_runs_again():
    """Disarm: the reconcile moves after the queue's relaunch (or out of the boot) → red."""
    import inspect

    from server.boot import brain
    src = inspect.getsource(brain.dispatcher)
    assert "answer_claim.reconcile()" in src and src.index("answer_claim.reconcile()") < src.index(
        "nucleo_queue_boot.at_boot()")


# ── the act runs only as it was asked ────────────────────────────────────────────────────────────────────────────
def _between_yes_and_act(monkeypatch, do):
    real = A.start

    def _start(uid, ask_id, act=None, by=""):
        do(uid)
        return real(uid, ask_id, act, by=by)
    monkeypatch.setattr(A, "start", _start)


def _moved_to(uid: str, **payload) -> None:
    art = asker.artefact(uid)
    art["retained"] = {**art["retained"], "payload": {**(art["retained"].get("payload") or {}), **payload}}
    asker.keep(uid, art)


def _blind_start(monkeypatch, *, waits: bool = True):
    """Disarm: the reservation without the act checked again (and, `waits=False`, without the row read with it)."""
    monkeypatch.setattr(A, "start", lambda uid, a, act=None, by="": "" if _REAL_TO(
        uid, a, (A.ACCEPTED,), A.STARTED, by, waits=waits) else A.GONE)
    _disarm_inline_reservation(monkeypatch)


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
def test_an_act_whose_destination_moved_after_the_question_does_not_run_and_is_asked_again(world, monkeypatch, lang, tmp_path):
    from i18n import langs
    from widgets import store
    from widgets.agenda import data as agenda
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    db = agenda.load_db()
    for key in ("work", "home"):
        db.setdefault("taskLists", []).append({"id": key, "name": key.title()})
        db.setdefault("tasks", []).append({"id": "t-" + key, "title": key, "listId": key})
    store.save("agenda", db)
    row, ask_id = _ask_list(world, lang)
    with monkeypatch.context() as m:
        _between_yes_and_act(m, lambda uid: _moved_to(uid, list="home"))
        asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0))
    assert world["dispatched"] == [], "an act that moved ran on the yes to what it was"
    again = asker.artefact(row)
    assert again.get("ask_id") != ask_id and again.get("state") == "pending", "the row does not ask again"
    worker_api._ACTS.clear()
    assert again["question"].strip()
    assert asyncio.run(worker_api.answer(str(again["ask_id"]), TURNS[lang][2], choice=0)) is True
    assert [d[2].get("list") for d in world["dispatched"]] == ["home"], "his yes to it now does not run it as it is"


def test_a_loose_key_the_model_adds_is_not_another_act():
    """The identity is the owner's (`consent_ask.same_act`): a key the card does not declare moves nothing."""
    asked = {"widget": "agenda", "action": "clear_list", "payload": {"list": "work"}}
    assert ca.same_act(asked, {**asked, "payload": {"list": "work", "note": "x"}})
    assert not ca.same_act(asked, {**asked, "payload": {"list": "home"}})
    assert not ca.same_act({**asked, "n": 3}, {**asked, "n": 5})


def test_disarm_an_act_checked_only_at_its_claim_runs_what_moved(world, monkeypatch):
    _row, ask_id = _ask_list(world, "en")
    _blind_start(monkeypatch)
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
    _row, ask_id = _ask(world, "es")
    monkeypatch.setattr(ca, "recount", lambda entry, **k: None)
    monkeypatch.setattr(ca, "_count_of", lambda retained: 5)
    asyncio.run(worker_api.answer(ask_id, TURNS["es"][2], choice=0))
    assert len(world["dispatched"]) == 1


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_a_question_cancelled_between_his_yes_and_its_act_does_not_run(world, monkeypatch, lang):
    from nucleo import circuit
    _row, ask_id = _ask(world, lang)
    _between_yes_and_act(monkeypatch, lambda uid: circuit.settle(row=uid, state="cancelled", by="him", why="stop"))
    asyncio.run(worker_api.answer(ask_id, TURNS[lang][2], choice=0))
    assert world["dispatched"] == []


def test_disarm_a_cancelled_row_not_read_again_runs_the_act(world, monkeypatch):
    from nucleo import circuit
    _row, ask_id = _ask(world, "en")
    _blind_start(monkeypatch, waits=False)
    _between_yes_and_act(monkeypatch, lambda uid: circuit.settle(row=uid, state="cancelled", by="him", why="stop"))
    asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0))
    assert len(world["dispatched"]) == 1


def _q2(uid: str) -> None:
    """Another question on the same row, asked between his yes to Q1 and Q1's reservation."""
    asker.ask(uid, {"ask_id": f"{uid}-q2", "question": "Q2?", "retained": {}, "kind": "ask"})


def test_a_refused_reservation_consumes_nothing_and_leaves_the_new_question_whole(world, monkeypatch):
    """Q1's reservation finds Q2 on the row (GONE): nothing runs, nothing resumes, Q2 is untouched and still open.
    Disarm: the reservation's refusal is taken as an act that moved (`stale` ignored) → it resumes → red."""
    from nucleo.cli import worker_api_resume
    resumed = []
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda uid, e: resumed.append(uid))
    monkeypatch.setattr(ledger, "resumed", lambda uid, **k: resumed.append(uid))
    row, ask_id = _ask(world, "en")
    _between_yes_and_act(monkeypatch, _q2)
    assert asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0)) is False
    q2 = asker.artefact(row)
    assert q2["ask_id"] == f"{row}-q2" and q2.get("state") == "pending" and not (q2.get("claim") or {}).get("state")
    assert world["dispatched"] == [] and resumed == [], resumed
    assert (ledger.store().task_get(row) or {}).get("ask_id") == f"{row}-q2"


def test_a_store_error_at_the_reservation_leaves_his_question_to_answer_again(world, monkeypatch):
    """The reservation's write fails: nothing ran, the claim is released and his question still waits."""
    from memory import tasks_store
    row, ask_id = _ask(world, "en")
    real = tasks_store.artifact_move
    with monkeypatch.context() as m:
        m.setattr(tasks_store, "artifact_move", lambda t, s, p, **k: None if (p.get("claim") or {}).get(
            "state") == A.STARTED else real(t, s, p, **k))
        assert not asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0))
    assert world["dispatched"] == [] and A.stage(ask_id, row) == ""
    worker_api._ACTS.clear()
    assert asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0)) is True and len(world["dispatched"]) == 1


# ── accepted is not done ─────────────────────────────────────────────────────────────────────────────────────────
def _soon_then_stages(world, monkeypatch, lang):
    from nucleo import dispatch
    from nucleo.acts import data_ops
    monkeypatch.setattr(dispatch, "_LOOP", None, raising=False)
    row, ask_id = _ask(world, lang)
    seen = {}

    async def _act(wid, action, payload, **kw):
        seen["while_it_runs"] = A.stage(ask_id, row)
        world["dispatched"].append((wid, action, dict(payload or {}), kw.get("row")))
        return {"ok": True}
    monkeypatch.setattr(data_ops, "dispatch_and_report", _act)

    async def _go():
        took = wa.answer_soon(ask_id, TURNS[lang][2], choice=0)
        for _ in range(10000):                    # until its act ran: counted in loop turns, never in seconds
            if A.stage(ask_id, row) in (A.DONE, A.UNKNOWN) and world["dispatched"]:
                break
            await asyncio.sleep(0)
        seen["after_it_ran"] = A.stage(ask_id, row)
        return took
    took = asyncio.run(_go())
    stages = [x.get("stage") for k, lab, x in world["events"] if x.get("cat") == "answer_claim" and x.get("ask_id") == ask_id]
    return took, seen, stages


@pytest.mark.parametrize("lang", sorted(TURNS))
def test_answer_soon_true_is_accepted_never_done_until_its_act_ran(world, monkeypatch, lang):
    took, seen, stages = _soon_then_stages(world, monkeypatch, lang)
    assert took is True and seen["while_it_runs"] == A.STARTED, seen
    assert seen["after_it_ran"] == A.DONE and len(world["dispatched"]) == 1
    assert stages == [A.ACCEPTED, A.STARTED, A.DONE], stages


def test_disarm_a_reservation_written_done_reads_done_before_its_act_ended(world, monkeypatch):
    monkeypatch.setattr(A, "start", lambda uid, a, act=None, by="": "" if _REAL_TO(
        uid, a, (A.ACCEPTED,), A.DONE, by) else A.GONE)
    _disarm_inline_reservation(monkeypatch)
    _took, seen, _stages = _soon_then_stages(world, monkeypatch, "en")
    assert seen["while_it_runs"] == A.DONE, "the stage test cannot see «done» said too early"


def test_an_inline_act_that_raises_after_its_reservation_is_unknown_never_answered(world, monkeypatch):
    """Its act was reserved and raised: whether it went out is not known — unknown, the question not marked answered,
    and a second answer runs nothing. Disarm: the exception is taken as an answer (`True`) → it reads done → red."""
    async def _raises(uid, e, text, choice=None, **kw):
        world["dispatched"].append(("inline", uid))
        raise RuntimeError("the door broke after it began")
    monkeypatch.setattr(ia, "rerun", _raises)
    row, ask_id = _ask(world, "en")
    assert not asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0))
    assert A.stage(ask_id, row) == A.UNKNOWN and asker.artefact(row).get("state") != "answered"
    worker_api._ACTS.clear()
    assert asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0)) is False and len(world["dispatched"]) == 1


# ── one generation, one holder, one writer of «answered», a store that fails ─────────────────────────────────────
def _b_read_while_a_finished(world, monkeypatch, between=None):
    """B reads the open question and is held right after that read; A takes it, reserves it and ends it (or `between`
    runs: what else happens on the row meanwhile); then B resumes with what it read. No clock: B waits on A's end."""
    row, ask_id = _ask(world, "en")
    real, read, go, out = A._read, threading.Event(), threading.Event(), {}

    def _read(uid):
        got = real(uid)
        if threading.current_thread().name == "B" and not read.is_set():
            read.set()
            assert go.wait(60), "A never ended"
        return got
    monkeypatch.setattr(A, "_read", _read)
    b = threading.Thread(name="B", target=lambda: out.update(b=A.claim(row, ask_id, channel="screen")))
    b.start()
    assert read.wait(60)
    rev = int(real(row).get("rev") or 0)
    if between is not None:
        a = between(row, ask_id)
    else:
        took, a = A.claim(row, ask_id, channel="words")
        assert took and A.start(row, ask_id, by=A.holder(a)) == ""
        assert A.done(row, ask_id, "approved", by=A.holder(a))
    go.set()
    b.join(60)
    return row, ask_id, a, out["b"], rev


def test_two_callers_that_read_the_same_question_take_it_once(world, monkeypatch):
    row, ask_id, a, (b_took, b_holder), _rev = _b_read_while_a_finished(world, monkeypatch)
    assert b_took is False, "B took the question over A's finished answer"
    assert A.holder(b_holder) == A.holder(a)
    now = A.held(row, ask_id)
    assert now["state"] == A.DONE and A.holder(now) == A.holder(a)


def _gen_only(monkeypatch):
    """Disarm: the move compares the generation alone — not the revision its caller read."""
    from memory import tasks_store
    real = tasks_store.artifact_move
    monkeypatch.setattr(tasks_store, "artifact_move", lambda t, sl, p, expect=None, **k: real(
        t, sl, p, expect=None if expect is None else {k_: v for k_, v in expect.items() if k_ == "$.gen"}, **k))


def test_disarm_a_move_that_compares_only_the_generation_lets_b_overwrite_a(world, monkeypatch):
    _gen_only(monkeypatch)
    _row, _ask_id, _a, (b_took, _b), _rev = _b_read_while_a_finished(world, monkeypatch)
    assert b_took is True, "the revision test cannot see B overwrite A's DONE"


def _a_releases_then_c_finishes(row, ask_id):
    """A takes the question and releases it unconsumed; C takes it, reserves it and ends it."""
    took, a = A.claim(row, ask_id, channel="words")
    assert took and A.release(row, ask_id, by=A.holder(a), ran_nothing=True)
    assert A.stage(ask_id, row) == "", "a released claim reads as no answer taken"
    took, c = A.claim(row, ask_id, channel="screen")
    assert took and A.start(row, ask_id, by=A.holder(c)) == ""
    assert A.done(row, ask_id, "approved", by=A.holder(c))
    return c


def test_a_release_and_a_new_take_never_bring_back_a_revision_already_read(world, monkeypatch):
    row, ask_id, c, (b_took, _b), rev = _b_read_while_a_finished(world, monkeypatch, _a_releases_then_c_finishes)
    assert b_took is False, "B overwrote C's DONE after A released and C finished"
    now = A.held(row, ask_id)
    assert now["state"] == A.DONE and A.holder(now) == A.holder(c)
    assert int(asker.artefact(row)["rev"]) > rev, "the revision went back to one B had already read"


def test_disarm_a_release_with_a_move_by_generation_lets_b_overwrite_c(world, monkeypatch):
    _gen_only(monkeypatch)
    _row, _a, _c, (b_took, _b), _rev = _b_read_while_a_finished(world, monkeypatch, _a_releases_then_c_finishes)
    assert b_took is True, "the release test cannot see B overwrite C"


def test_only_its_holder_moves_or_releases_a_claim(world):
    row, ask_id = _ask(world, "en")
    _took, mine = A.claim(row, ask_id, channel="words")
    me = A.holder(mine)
    assert not A.release(row, ask_id, by="another")
    assert not A.release(row, ask_id, by="another", ran_nothing=True)
    assert A.start(row, ask_id, by="another") == A.GONE
    assert not A.done(row, ask_id, by="another")
    assert A.held(row, ask_id)["state"] == A.ACCEPTED, "another caller moved his claim"
    assert A.start(row, ask_id, by=me) == ""
    assert not A.unknown(row, ask_id, by="another") and not A.done(row, ask_id, by="another")
    assert A.done(row, ask_id, by=me) and A.stage(ask_id, row) == A.DONE


@pytest.mark.parametrize("disarmed", [False, True])
def test_only_the_holder_of_its_claim_marks_a_question_answered(world, monkeypatch, disarmed):
    """A writer that does not hold the claim marks it answered: nothing changes. The holder may. Disarm: `write`
    does not tell answered from pending → the writer without the claim marks it → red (asserted inverted)."""
    if disarmed:
        monkeypatch.setattr(A, "_protected", lambda *args: False)
    row, ask_id = _ask(world, "en")
    art = asker.artefact(row)
    asker.keep(row, {**art, "state": "answered", "answer": "yes"})
    after = asker.artefact(row)
    assert (after.get("state") == "answered") is disarmed, "a writer without the claim marked his question answered"
    if not disarmed:
        assert after["rev"] == art["rev"]
        _, mine = A.claim(row, ask_id, channel="words")
        asker.keep(row, {**asker.artefact(row), "state": "answered", "answer": "yes"}, by=A.holder(mine))
        assert asker.artefact(row).get("state") == "answered", "the holder could not mark it answered"


def test_a_question_replaced_while_its_act_ran_is_filed_and_its_receipt_never_closes_the_new_one(world):
    """Q1 is reserved; the row asks Q2: Q1 is filed by its generation, in the same write, and Q1's late receipt
    closes nothing of Q2. Disarm: the write that replaces it files nothing → red."""
    row, ask_id = _ask(world, "en")
    gen = asker.artefact(row)["gen"]
    _took, mine = A.claim(row, ask_id, channel="words")
    assert A.start(row, ask_id, by=A.holder(mine)) == ""
    _q2(row)
    filed = ledger.store().artifact_get(row, A.GENS_SLOT) or {}
    assert (filed.get(gen) or {}).get("claim", {}).get("state") == A.STARTED, "the replaced generation was not filed"
    assert not A.done(row, ask_id, by=A.holder(mine)), "Q1's receipt moved the row's question"
    q2 = asker.artefact(row)
    assert q2["gen"] != gen and not (q2.get("claim") or {}).get("state")


def test_the_same_acts_question_asked_again_keeps_its_generation(world):
    """C13d: the same act asked again is the same question — same id, same generation, nothing new written."""
    row, ask_id = _ask(world, "en")
    before = asker.artefact(row)
    again = ca.ask_consent("agenda", "clear_all", {}, TURNS["en"][1], text=TURNS["en"][0])
    after = asker.artefact(row)
    assert again[1] == ask_id and after["gen"] == before["gen"] and after["rev"] == before["rev"]


def test_a_row_that_is_not_there_authorises_nothing(world):
    assert A.claim("no-such-row", "no-such-question", channel="words") == (None, {})
    assert A.start("no-such-row", "no-such-question", by="anyone") == A.GONE


@pytest.mark.parametrize("uid", ["", "no-such-row"])
def test_a_door_called_with_no_row_and_no_artefact_runs_nothing(world, monkeypatch, uid):
    """A question that only this process remembers — no row, no artefact — authorises nothing, through any door.
    Disarm: the claim taken without its question (`claim` → True) → the act runs → red (asserted inverted)."""
    retained = {"widget": "agenda", "action": "clear_all", "payload": {}, "kind": "clear_all", "op": {}}
    worker_api._ACTS["ghost"] = {"corr_id": "ghost", "ask_id": "ghost", "uid": uid, "task_id": "", "inline": True,
                                 "question": TURNS["en"][1], "state": "pending", "retained": retained}
    try:
        assert not asyncio.run(worker_api.answer("ghost", TURNS["en"][2], choice=0))
        assert not ia.take(uid, "ghost")
        assert world["dispatched"] == []
    finally:
        worker_api._ACTS.pop("ghost", None)


def test_disarm_a_take_without_its_question_lets_a_ghost_run(world, monkeypatch):
    monkeypatch.setattr(A, "claim", lambda uid, ask_id, **k: (True, {}))
    monkeypatch.setattr(A, "holder", lambda c: "disarmed")
    monkeypatch.setattr(wa, "_approve", lambda *a: True)
    monkeypatch.setattr(ia, "take", lambda *a, **k: True)
    assert ia.take("no-such-row", "ghost"), "the no-row test cannot see a take that holds nothing"


def _the_store_fails(monkeypatch, how):
    from memory import tasks_store
    if how == "raises":
        real = tasks_store._db_mod.get_db

        class _Db:
            def __init__(self, db):
                self._db = db

            def cursor(self):
                raise RuntimeError("database is locked")

            def __getattr__(self, name):
                return getattr(self._db, name)
        monkeypatch.setattr(tasks_store._db_mod, "get_db", lambda: _Db(real()))
    else:                                          # it «lost», and no holder can be read: not an answer given
        monkeypatch.setattr(tasks_store, "artifact_move", lambda *a, **k: False)


@pytest.mark.parametrize("how", ["raises", "lost_with_no_holder"])
def test_a_store_that_fails_is_not_his_answer_already_given(world, monkeypatch, how):
    _row, ask_id = _ask(world, "en")
    with monkeypatch.context() as m:
        _the_store_fails(m, how)
        assert asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0)) is False
    whys = [x.get("why") for _k, _lab, x in world["events"] if x.get("ask_id") == ask_id and x.get("why")]
    assert wa.UNRECORDED in whys and wa.ANSWERED not in whys, whys
    assert world["dispatched"] == [], "an answer the store never took ran its act"
    assert asyncio.run(worker_api.answer(ask_id, TURNS["en"][2], choice=0)) is True, "his question was lost"
    assert len(world["dispatched"]) == 1


def test_the_claim_names_its_entry_by_id_never_by_his_words(world):
    from voice import trace
    row, ask_id = _ask(world, "en")
    yes = TURNS["en"][2]

    async def _his_turn():
        trace._ctx.set(("turn-7", ""))
        return await worker_api.answer(ask_id, yes, choice=0)
    assert asyncio.run(_his_turn()) is True
    by = A.held(row, ask_id)["by"]
    assert by["entry"] == "turn-7"
    traced = [x for _k, _lab, x in world["events"] if x.get("cat") == "answer_claim"]
    assert traced and not any(yes in str(x) for x in traced) and yes not in str(A.held(row, ask_id)), \
        "his words reached the claim or its trace"


def _cancelled_between_check_and_reservation(world, monkeypatch):
    """The row is cancelled AFTER its question was checked and BEFORE the reservation is written."""
    row, ask_id = _ask(world, "en")
    _took, mine = A.claim(row, ask_id, channel="words")

    def _to(uid, a, frm, state, by, **kw):
        if state == A.STARTED:
            ledger.store().task_patch(uid, state="cancelled")
        return _REAL_TO(uid, a, frm, state, by, **kw)
    monkeypatch.setattr(A, "_to", _to)
    return row, ask_id, A.start(row, ask_id, by=A.holder(mine))


def test_a_question_cancelled_while_its_act_is_reserved_runs_nothing(world, monkeypatch):
    row, ask_id, why = _cancelled_between_check_and_reservation(world, monkeypatch)
    assert why == A.GONE, "a reservation written after the row was cancelled lets its act run"
    assert A.stage(ask_id, row) == A.ACCEPTED, "the reservation of an act that may not run was kept"


@pytest.mark.parametrize("kind", ["which", "refused", "mismatch", "empty", "blank"])
def test_only_a_complete_new_consent_question_can_replace_the_original(world, monkeypatch, kind):
    from widgets import confirm_gate
    row, aid = _ask_list(world, "en")
    original = asker.artefact(row)
    verdict = {"kind": "ask", "question": "  "} if kind == "blank" else {"kind": kind}
    monkeypatch.setattr(confirm_gate, "decide", lambda *args: verdict)
    monkeypatch.setattr(confirm_gate, "own_question", lambda *args: "Generic fallback?")
    _between_yes_and_act(monkeypatch, lambda uid: _moved_to(uid, list="missing"))
    assert not asyncio.run(worker_api.answer(aid, TURNS["en"][2], choice=0))
    assert not world["dispatched"]
    current = asker.artefact(row)
    assert all(current[k] == original[k] for k in ("ask_id", "gen", "question", "state"))
    assert not A.stage(aid, row)
