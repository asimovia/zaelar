import asyncio
from types import SimpleNamespace
import pytest
from nucleo.circuit import answer_claim as A, asker, ledger
from nucleo.cli import worker_api, worker_api_answer as wa, worker_api_retained as wr
from tests.agent_headless.unit.asked_row import seed
from tests.agent_headless.unit.workers.test_a_parked_errand_waits_on_its_own_row import gate  # noqa: F401 — fixture

U = "claim-row"
Q = "claim-row-q1"


@pytest.fixture
def row(monkeypatch):
    worker_api._ACTS.pop(Q, None)
    entry = seed(
        U,
        dict(
            uid=U,
            ask_id=Q,
            corr_id=Q,
            question="Do it?",
            options=["Yes", "No"],
            action="sample",
            retained={"action": "sample", "payload": {}},
            state="pending",
        ),
    )
    yield entry
    ledger.store().task_forget(U)
    worker_api._ACTS.pop(Q, None)


def q2():
    asker.ask(U, dict(uid=U, ask_id="q2", question="Other?", retained={}))


def test_old_write(row):
    q2()
    asker.keep(U, {**row, "said": True})
    assert asker.artefact(U)["ask_id"] == "q2"


@pytest.mark.parametrize("known", [True, False])
def test_late_receipt(row, monkeypatch, known):
    async def run(*a):
        q2()
        return {"ok": True} if known else {"ok": False, "outcome": "unknown"}

    monkeypatch.setattr(wa, "_run_retained", run)
    assert asyncio.run(wa.answer(Q, "Yes", choice=0, resume=False)) is known
    assert (asker.artefact(U)["ask_id"], ledger.store().task_get(U)["state"]) == ("q2", "waiting")


@pytest.mark.parametrize("resume", [False, True])
def test_failed_dispatch(row, monkeypatch, resume):
    from nucleo.cli import worker_api_resume
    briefs = []
    def launch(uid, entry):
        briefs.append(worker_api_resume.rebrief(ledger.store().task_get(uid), entry))
    monkeypatch.setattr(worker_api_resume, "resume_soon", launch)
    calls = []

    async def run(*a):
        calls.append(True)
        raise OSError("lost receipt")

    monkeypatch.setattr(worker_api, "_exec_allow", run)
    monkeypatch.setattr("nucleo.workers.exit_risk.his_own_words", lambda *a: True)
    result = asyncio.run(wa.answer(Q, "Yes", choice=0, resume=resume))
    before = A.stage(Q, U)
    current = ledger.store().task_get(U)
    assert current["state"] == "running" and not current["waiting_for"]
    assert not asyncio.run(wa.answer(Q, "Yes", choice=0, resume=resume))
    assert len(briefs) == int(resume)
    if resume:
        assert "do not send again" in briefs[0]
    asyncio.run(wr.confirm_retained(SimpleNamespace(uid=U)))
    assert (result, before, len(calls)) == (False, "unknown", 1)


def test_confirm_twice(row, monkeypatch):
    calls = []

    async def run(*a):
        calls.append(True)
        return {"ok": False}

    monkeypatch.setattr(wa, "_run_retained", run)
    monkeypatch.setattr(wr, "_run_retained", run)
    monkeypatch.setattr("nucleo.workers.exit_risk.his_own_words", lambda *a: True)
    assert asyncio.run(wa.answer(Q, "Yes", choice=0, resume=False))
    assert A.stage(Q, U) == "done"
    asyncio.run(wr.confirm_retained(SimpleNamespace(uid=U)))
    assert len(calls) == 1


def test_store_write_failure(row, monkeypatch):
    real = ledger.store().artifact_move

    def move(uid, slot, new, **kw):
        if new.get("state") == "answered":
            return None
        return real(uid, slot, new, **kw)

    monkeypatch.setattr(ledger.store(), "artifact_move", move)
    result = asyncio.run(wa.answer(Q, "No", choice=1, resume=False))
    assert (result, asker.artefact(U)["state"], ledger.store().task_get(U)["state"]) == (False, "pending", "waiting")


def test_start_uses_checked_revision(row, monkeypatch):
    ok, mine = A.claim(U, Q, channel="words")
    assert ok
    real = A._to

    def changed(*a, **k):
        art = asker.artefact(U)
        asker.keep(U, {**art, "retained": {**art["retained"], "n": 99}})
        return real(*a, **k)

    monkeypatch.setattr(A, "_to", changed)
    assert A.start(U, Q, row["retained"], by=A.holder(mine)) != ""


def test_other_wait(row):
    ledger.waiting(U, "other")
    assert ledger.store().task_get(U)["ask_id"] == Q
    assert A.claim(U, Q, channel="words")[0] is not True


def test_other_owner(row):
    import contextvars

    ok, mine = A.claim(U, Q, channel="words")
    assert ok
    assert A.start(U, Q, by=A.holder(mine)) == ""
    art = asker.artefact(U)
    asker.keep(U, {**art, "state": "approved", "answer": "Yes"}, by=A.holder(mine))
    approved = asker.artefact(U)
    assert not contextvars.Context().run(A.write, U, {**approved, "state": "answered", "answer": "No"})


def test_decline_after_supersession(row, monkeypatch):
    orig = wa._refusal

    def swap(*a, **kw):
        verdict = orig(*a, **kw)
        q2()
        return verdict

    monkeypatch.setattr(wa, "_refusal", swap)
    accepted = asyncio.run(wa.answer(Q, "No", choice=1, resume=False))
    assert (accepted, asker.artefact(U)["ask_id"], ledger.store().task_get(U)["state"]) == (False, "q2", "waiting")


def test_refused_reservation(row, monkeypatch):
    orig = A.start

    def swap(*a, **kw):
        q2()
        return orig(*a, **kw)

    monkeypatch.setattr(A, "start", swap)
    accepted = asyncio.run(wa.answer(Q, "Yes", choice=0, resume=False))
    assert (accepted, asker.artefact(U)["ask_id"], ledger.store().task_get(U)["state"]) == (False, "q2", "waiting")


def test_lose_after_release(row, monkeypatch):
    import contextvars

    orig = A._move

    def lose(*a, **kw):
        monkeypatch.setattr(A, "_move", orig)
        ok, c = contextvars.Context().run(A.claim, U, Q, channel="button")
        assert ok and A.release(U, Q, by=A.holder(c))
        return False

    monkeypatch.setattr(A, "_move", lose)
    assert A.claim(U, Q, channel="words") == (None, {})


def test_store_failure_cache(row, monkeypatch):
    worker_api._ACTS[Q] = row
    real = ledger.store().artifact_move

    def move(uid, slot, new, **kw):
        if new.get("state") == "answered":
            return None
        return real(uid, slot, new, **kw)

    monkeypatch.setattr(ledger.store(), "artifact_move", move)
    asyncio.run(wa.answer(Q, "No", choice=1, resume=False))
    assert worker_api._ACTS[Q]["state"] == asker.artefact(U)["state"]


def test_no_lock_recovery(row, monkeypatch):
    from nucleo import one_engine, runtime_ids

    assert A.claim(U, Q, channel="words")[0]
    monkeypatch.setattr(one_engine, "_held", None)
    monkeypatch.setattr(runtime_ids, "boot_id", lambda: "another")
    assert A.reconcile() == []
    assert A.stage(Q, U) == A.ACCEPTED


def test_new_generation_stale_archive(row):
    ok, c = A.claim(U, Q, channel="words")
    assert ok and not A.start(U, Q, by=A.holder(c))
    q2()
    A.settle(U, Q, A.holder(c), True)
    files = ledger.store().artifact_get(U, A.GENS_SLOT)
    assert files[row["gen"]]["claim"]["state"] == "done"


def test_resume_cas_loss(row, monkeypatch):
    orig = wr._keep

    def keep(*a, **kw):
        result = orig(*a, **kw)
        q2()
        return result

    monkeypatch.setattr(wr, "_keep", keep)
    asyncio.run(wa.answer(Q, "No", choice=1, resume=False))
    assert (asker.artefact(U)["ask_id"], ledger.store().task_get(U)["state"]) == ("q2", "waiting")


def test_claim_before_call(row):
    from nucleo.request import inline_ask

    seed(
        U,
        dict(
            uid=U,
            ask_id=Q,
            corr_id=Q,
            inline=True,
            question="Which?",
            consent="ask_which",
            retained={"widget": "agenda", "action": "add", "slot": "which", "candidates": ["one", "two"]},
        ),
    )
    assert inline_ask.claim("agenda", "add", {"which": "one"}) == (U, False)
    assert A.stage(Q, U) != "done"


def test_late_revision(row):
    old = asker.artefact(U)
    asker.keep(U, {**old, "reminder": {"enabled": False}})
    asker.keep(U, {**old, "said": True})
    assert asker.artefact(U)["reminder"]["enabled"] is False


def test_second_same_context(row):
    from nucleo.request import inline_ask

    assert inline_ask.take(U, Q)
    assert not inline_ask.take(U, Q)


def test_durable_decline_does_not_run_on_new_row(row, monkeypatch):
    moves = []
    real = A._move

    def move(uid, art, claim, **kw):
        if claim.get("state") == "started":
            moves.append("reserve")
        return real(uid, art, claim, **kw)

    monkeypatch.setattr(A, "_move", move)
    assert asyncio.run(wa.answer(Q, "No", choice=1, resume=False))
    assert A.stage(Q, U) == "done" and not moves


def test_replaced_wait_before_publish(row, monkeypatch):
    from nucleo.circuit import ask_trace

    real = ask_trace.superseded

    def race(*args):
        monkeypatch.setattr(ask_trace, "superseded", real)
        q2()

    monkeypatch.setattr(ask_trace, "superseded", race)
    asker.ask(U, dict(uid=U, ask_id="old", question="First?", retained={}))
    assert asker.artefact(U)["ask_id"] == ledger.store().task_get(U)["ask_id"] == "q2"


def test_replaced_wait_before_resume(row, monkeypatch):
    def race(*args):
        q2()
        return True

    declined = []
    monkeypatch.setattr(wa, "_answered", race)
    original = wa._declined
    before = []

    def record(*args, **kwargs):
        if asker.artefact(U)["ask_id"] != Q:
            declined.append(args)
        else:
            before.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(wa, "_declined", record)
    asyncio.run(wa.answer(Q, "No", choice=1, resume=False))
    assert len(before) == 1
    assert not declined and ledger.store().task_get(U)["state"] == "waiting"
    assert asker.artefact(U)["ask_id"] == "q2" and not asker.artefact(U).get("declined")
    assert asker.answered(U)[Q]["declined"]


def test_no_stale_approval_after_reservation(row, monkeypatch):
    real = A.start

    def race(*args, **kwargs):
        result = real(*args, **kwargs)
        asker.keep(U, {**asker.artefact(U), "reminder": {"enabled": False}})
        return result

    monkeypatch.setattr(A, "start", race)
    assert not asyncio.run(wa.answer(Q, "Yes", choice=0, resume=False))
    assert asker.artefact(U)["reminder"]["enabled"] is False


def test_a_lost_reservation_blocks_the_call(row, monkeypatch):
    from nucleo.request import inline_ask

    seed(
        U,
        dict(
            uid=U,
            ask_id=Q,
            corr_id=Q,
            inline=True,
            question="Which?",
            consent="ask_which",
            retained={"widget": "agenda", "action": "add", "slot": "which", "candidates": ["one", "two"]},
        ),
    )
    monkeypatch.setattr(A, "claim", lambda *a, **k: (None, {}))
    assert inline_ask.claim("agenda", "add", {"which": "one"}) == (U, None)


def test_an_archived_dispatch_cut_before_receipt(row, monkeypatch):
    from nucleo import runtime_ids, one_engine

    ok, c = A.claim(U, Q, channel="words")
    assert ok and not A.start(U, Q, by=A.holder(c))
    q2()
    monkeypatch.setattr(one_engine, "owns_lock", lambda: True)
    monkeypatch.setattr(runtime_ids, "process_token", lambda: "new")
    monkeypatch.setattr(A, "_tell_unknown", lambda *a: None)
    assert (U, Q, A.UNKNOWN) in A.reconcile()
    assert asker.artefact(U)["ask_id"] == "q2"


def test_receipt_and_unknown_writes_both_fail(row, monkeypatch):
    calls = []
    real = ledger.store().artifact_move

    async def dispatch(*args):
        calls.append(True)
        return {"ok": True}

    def unavailable(uid, slot, new, **kw):
        if new["claim"].get("state") in (A.DONE, A.UNKNOWN):
            return None
        return real(uid, slot, new, **kw)

    monkeypatch.setattr(wa, "_run_retained", dispatch)
    monkeypatch.setattr(ledger.store(), "artifact_move", unavailable)
    for _ in range(2):
        assert not asyncio.run(wa.answer(Q, "Yes", choice=0, resume=False))
    assert len(calls) == 1 and A.stage(Q, U) == A.STARTED


def test_changed_terms_cannot_ask_over_another_generation(row, monkeypatch):
    ok, mine = A.claim(U, Q, channel="words")
    assert ok
    before = asker.artefact(U)

    def replace(*args, **kwargs):
        q2()
        return A.CHANGED

    monkeypatch.setattr(A, "start", replace)
    assert wr._moved(U, Q, before, by=A.holder(mine))["stale"] == A.GONE
    assert asker.artefact(U)["ask_id"] == "q2"


@pytest.mark.parametrize("answer,other", [("Yes", "no"), ("No", "yes")])
def test_an_absorbed_answer_does_not_announce_the_opposite(row, monkeypatch, answer, other):
    from nucleo.conversation_host import routing
    from nucleo.switchboard import act

    monkeypatch.setattr(routing, "_heard_last", lambda: {"key": U, "ask_id": Q})
    monkeypatch.setattr(act, "deliver", lambda *a, **k: True)
    row["decision"] = other
    row["claim"] = {"state": "done", "receipts": {"started": 1}}
    monkeypatch.setattr(asker, "artefact", lambda uid: row)
    assert routing.answered(answer) == ""


@pytest.mark.parametrize("kind", ["delete", "widget"])
@pytest.mark.parametrize("choice", [0, 1])
@pytest.mark.parametrize("race", ["lost", "replaced", "intact"])
def test_inline_decision_must_land_on_its_generation(row, monkeypatch, kind, choice, race):
    from unittest.mock import AsyncMock, Mock
    from nucleo import circuit
    from nucleo.acts import data_ops
    from nucleo.request import consent_ask

    retained = {"widget": "agenda", "action": "sample", "payload": {}}
    if kind == "delete":
        retained["kind"] = kind
    seed(U, dict(uid=U, ask_id=Q, question="Run?", options=["Yes", "No"], inline=True,
                 consent="ask_consent", retained=retained))
    run = AsyncMock(return_value={"ok": True})
    monkeypatch.setitem(consent_ask.ACTS, "delete", run)
    monkeypatch.setattr(data_ops, "dispatch_and_report", run)
    settle, resume = Mock(), Mock()
    monkeypatch.setattr(circuit, "settle", settle)
    monkeypatch.setattr(ledger, "resumed", resume)
    reads = Mock(wraps=wa.decision)
    monkeypatch.setattr(wa, "decision", reads)
    real, attempts = asker.keep, []

    def store(uid, entry, **kw):
        if entry.get("decision") and not kw.get("finish"):
            attempts.append(entry["decision"])
            if race == "lost":
                return False
            if race == "replaced":
                q2()
        return real(uid, entry, **kw)

    monkeypatch.setattr(asker, "keep", store)
    result = asyncio.run(wa.answer(Q, "", choice=choice))
    assert attempts == [("yes", "no")[choice]]
    if race != "intact":
        run.assert_not_awaited()
        settle.assert_not_called()
        resume.assert_not_called()
        assert not result and ledger.store().task_get(U)["state"] == "waiting"
        assert asker.artefact(U)["ask_id"] == ("q2" if race == "replaced" else Q)
    else:
        assert result and A.stage(Q, U) == A.DONE
        assert run.await_count == resume.call_count == int(choice == 0)
        assert settle.call_count == int(choice == 1 or kind == "delete")
    assert reads.call_count == 1


def test_a_replaced_refusal_cannot_veto_the_next_generation(row, monkeypatch):
    from nucleo import circuit
    from nucleo.cli import worker_api_resume
    from unittest.mock import Mock
    resume = Mock()
    monkeypatch.setattr(worker_api_resume, "resume_soon", resume)
    real = wa._declined

    def replace(*args, **kwargs):
        q2()
        return real(*args, **kwargs)

    monkeypatch.setattr(wa, "_declined", replace)
    assert not asyncio.run(wa.answer(Q, "No", choice=1))
    assert not circuit.declined(U) and not asker.answered(U)
    assert asker.artefact(U)["ask_id"] == "q2" and ledger.store().task_get(U)["state"] == "waiting"
    resume.assert_not_called()


@pytest.mark.parametrize("replace", [False, True])
def test_legacy_question_acquires_its_generation_with_the_claim(row, monkeypatch, replace):
    from unittest.mock import AsyncMock

    store = ledger.store()
    legacy = {k: v for k, v in row.items() if k not in ("gen", "rev", "claim", "as_asked")}
    store.artifact_put(U, asker.ASK_SLOT, legacy)
    dispatch = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(wa, "_run_retained", dispatch)
    if replace:
        move = store.artifact_move

        def race(uid, slot, payload, **kw):
            if (payload.get("claim") or {}).get("state") == A.ACCEPTED:
                asker.ask(U, dict(uid=U, ask_id=Q, question="Other?", retained={"action": "other"}))
            return move(uid, slot, payload, **kw)

        monkeypatch.setattr(store, "artifact_move", race)
    took = asyncio.run(wa.answer(Q, "Yes", choice=0, resume=False))
    art = asker.artefact(U)
    if replace:
        assert not took and art["question"] == "Other?" and not art.get("claim")
        dispatch.assert_not_awaited()
    else:
        assert took and art["gen"] and art["rev"] and art["as_asked"] == legacy["retained"]
        assert A.stage(Q, U) == A.DONE and art["result"]["ok"]
        assert not asyncio.run(wa.answer(Q, "Yes", choice=0, resume=False))
        dispatch.assert_awaited_once()


def test_direct_start_reserves_and_survives_restart(gate, monkeypatch):
    from nucleo import one_engine, runtime_ids
    from nucleo.dispatch import confirm as dc
    from nucleo.request import inline_ask

    aid = gate.park()
    uid, entry = gate.asked[0]
    stages = []
    launch = dc._relaunch

    def observe(parked):
        stages.append(A.stage(aid, uid))
        launch(parked)

    monkeypatch.setattr(dc, "_relaunch", observe)
    result = asyncio.run(inline_ask.rerun(uid, entry, "", choice=0))
    assert stages == [A.STARTED]
    assert A.stage(aid, uid) == A.DONE
    assert asker.artefact(uid)["result"] == result == {"ok": True, "row": uid}
    monkeypatch.setattr(worker_api, "_ACTS", {})
    monkeypatch.setattr(one_engine, "owns_lock", lambda: True)
    monkeypatch.setattr(runtime_ids, "process_token", lambda: "next-boot")
    A.reconcile()
    asyncio.run(inline_ask.rerun(uid, entry, "", choice=0))
    assert len(gate.launched) == 1


@pytest.mark.parametrize("candidate", [False, True])
@pytest.mark.parametrize("replace", [False, True])
def test_first_legacy_inline_answer_owns_only_its_question(row, monkeypatch, candidate, replace):
    from unittest.mock import AsyncMock, Mock
    from nucleo.acts import data_ops
    from nucleo.request import inline_ask

    store = ledger.store()
    legacy = {k: v for k, v in row.items() if k not in ("gen", "rev", "claim", "as_asked")}
    legacy.update(inline=True, consent="ask_which" if candidate else "ask_consent",
                  retained={"widget": "agenda", "action": "add", "slot": "which", "candidates": ["one", "two"]})
    store.artifact_put(U, asker.ASK_SLOT, legacy)
    run = AsyncMock(return_value={"ok": True, "receipt": "ours"})
    monkeypatch.setattr(data_ops, "dispatch_and_report", run)
    monkeypatch.setattr(ledger, "resumed", Mock())
    if replace:
        move = store.artifact_move

        def race(uid, slot, payload, **kw):
            if (payload.get("claim") or {}).get("state") == A.ACCEPTED:
                asker.ask(U, dict(uid=U, ask_id=Q, question="Other?", retained={"action": "other"}))
            return move(uid, slot, payload, **kw)

        monkeypatch.setattr(store, "artifact_move", race)
    if candidate:
        reservation = {}
        got = inline_ask.claim("agenda", "add", {"which": "one"}, reservation=reservation)
        assert got == (U, None if replace else False)
        if not replace:
            assert A.stage(Q, U) == A.STARTED
            inline_ask.complete(reservation, asyncio.run(run()))
            assert inline_ask.claim("agenda", "add", {"which": "one"}) == (U, True)
    else:
        got = asyncio.run(inline_ask.rerun(U, legacy, "", choice=0))
        assert got == (None if replace else run.return_value)
        assert asyncio.run(inline_ask.rerun(U, legacy, "", choice=0)) is None
    art = asker.artefact(U)
    if replace:
        assert art["question"] == "Other?" and not art.get("claim")
        run.assert_not_awaited()
    else:
        assert art["gen"] and A.stage(Q, U) == A.DONE and art["result"] == run.return_value
        run.assert_awaited_once()


def test_a_competing_claim_explains_the_revision_change_only_for_its_question(row):
    seen = asker.artefact(U)
    won, voice = A.claim(U, Q, channel="words")
    assert won and seen["rev"] != asker.artefact(U)["rev"]
    assert A.claim(U, Q, channel="screen", observed=seen) == (False, voice)
    for stale in (dict(seen, gen="previous"), dict(seen, retained={}), dict(seen, ask_id="previous")):
        assert A.claim(U, Q, channel="screen", observed=stale) == (None, {})
    assert A.release(U, Q, by=A.holder(voice))
    assert A.claim(U, Q, channel="screen", observed=seen) == (None, {})
    assert not A.stage(Q, U)


def test_failed_receipt_preserves_follow_owner(row, monkeypatch):
    from nucleo.cli import worker_api_resume
    from nucleo.request import errand_end
    owners = []

    async def dispatched(entry, rec):
        entry["followed"] = True
        return {"ok": True}

    monkeypatch.setattr(wa, "_run_retained", dispatched)
    monkeypatch.setattr(wa, "_receipt", lambda *a: False)
    monkeypatch.setattr(errand_end, "resumes_on_receipt", lambda uid: owners.append(("receipt", uid)))
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda uid, e: owners.append(("worker", uid)))
    assert not asyncio.run(wa.answer(Q, "Yes", choice=0))
    assert owners == [("receipt", U)]
    assert asker.artefact(U)["followed"] and A.stage(Q, U) == A.UNKNOWN
