
from nucleo.events import task_event  # noqa: E402 — the matters a task was told (V2-851 F4)
#
# test_a_parked_errand_is_still_the_errand.py — 2026-09-29, session 81095d8d.
#
# The confirm gate parks an errand and POPS its session record. The dedup compares only against `queued|running`,
# so every repetition of the order read `dedup_miss live:0` and opened ANOTHER task:
#
#     18:28:25  «i want to buy Through the Moon (2020), gime the amazon link»   → task 3, parked, question spoken
#     18:28:40  (the same text, second door)                                    → task 4, parked, question spoken
#     18:29:14  «provide the link to the product where I can buy it»           → task 5, parked, question spoken
#     18:29:40  «give me the link and don't ask me again»                      → read as a NO; task 5 discarded
#     18:29:48  «Give me the link now»                                          → task 6
#
# Four result boxes on his screen, one intention. A task waiting on him is not dead: it is the errand he is still
# talking about, and the dedup has to see it. A hit against a parked errand is FOLDED into it (the refinement
# travels with the «yes») and the brain is told which question is still waiting.
#
# Run: .venv/bin/pytest tests/agent_headless/unit/test_a_parked_errand_is_still_the_errand.py
#
import asyncio

import pytest

import bus
from memory import db as memdb
from memory import embeddings as mememb
from nucleo import dispatch
from nucleo.workers.base import WorkerBackend, WorkerEvent, WorkerSpec


# ── the parked question is read and answered on its ROW (C6): the asker's one answer door ────────────────────
def _parked_of(tid: str):
    from nucleo.dispatch import confirm as _c
    return next((p for p in _c.parked() if tid in (p["task_id"], p["uid"])), None)


def _only():
    from nucleo.dispatch import confirm as _c
    waiting = _c.parked()
    return waiting[0] if len(waiting) == 1 else None


def _answer(yes: bool, tid: str = ""):
    """His yes (`#0`) or no (`#1`), bound by the brief to the row; None when nothing waits there."""
    import asyncio
    from nucleo.cli import worker_api
    p = _parked_of(tid) if tid else _only()
    if p is None:
        return None
    return {"ok": yes} if asyncio.run(worker_api.answer(p["ask_id"], "", choice=0 if yes else 1)) else None

HIS_WORDS = "i want to buy Through the Moon (2020), gime the amazon link"
REPEAT = ('Find the Amazon listing where Richard can BUY the book "Through the Moon (2020)" — and give him the '
          "direct product link. He wants the URL of the product page where he can buy it.")
OTHER = "Reserve a table for four tonight at a restaurant in Bilbao with a terrace"


class _Task:
    def __init__(self, kind="web", trusted=True, context=None):
        self.kind, self.trusted, self.context = kind, trusted, dict(context or {})


def test_a_parked_errand_is_listed_in_the_dedup_shape():
    dispatch.remember_confirm("3", HIS_WORDS, _Task())
    assert [(p["task_id"], p["request"]) for p in dispatch.parked()] == [("3", HIS_WORDS)]


def test_a_refinement_is_folded_in_and_returns_the_waiting_question():
    dispatch.remember_confirm("3", HIS_WORDS, _Task())
    q = dispatch.absorb_refinement("3", "provide the link to the product where I can buy it")
    assert q == _only()["question"]
    assert _only()["refinements"] == ["provide the link to the product where I can buy it"]


def test_the_yes_carries_the_refinements_with_the_errand(monkeypatch):
    seen: list = []
    from nucleo.acts import errand as escalate
    monkeypatch.setattr(escalate, "escalate_to_slowbrain",
                        lambda request, context=None, **k: seen.append(request))
    dispatch.remember_confirm("3", HIS_WORDS, _Task())
    dispatch.absorb_refinement("3", "the original edition, shipped to Spain")
    _answer(True)
    assert seen and HIS_WORDS in seen[0] and "shipped to Spain" in seen[0]


def test_what_he_adds_is_kept_on_the_row():
    """Repeating the order is the opposite of forgetting it: what he adds is written on the question's ROW, so it
    travels with his yes even from another process (C6: no registry of this one holds it)."""
    from nucleo.circuit import asker
    dispatch.remember_confirm("3", HIS_WORDS, _Task())
    dispatch.absorb_refinement("3", "give me the link now")
    uid = _parked_of("3")["uid"]
    assert asker.artefact(uid)["retained"]["pending"]["refinements"] == ["give me the link now"]


def test_nothing_parked_under_that_id_absorbs_nothing():
    assert dispatch.absorb_refinement("nope", "x") == ""


# ── the WIRING: the real listener, a real `escalate.requested` ───────────────────────────────────────────

@pytest.fixture(autouse=True)
def _hash_backend(monkeypatch):
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    monkeypatch.delenv("FAST_API_KEY", raising=False)
    mememb.reset()
    yield
    mememb.reset()


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    yield
    memdb.reset_db()


class _FakeBackend(WorkerBackend):
    name = "fake"

    def __init__(self):
        self._alive = False
        self._spec: WorkerSpec | None = None

    async def start(self, prompt: str, *, spec: WorkerSpec) -> None:
        self._spec, self._alive = spec, True

    async def send(self, text: str) -> None:
        pass

    async def events(self):
        tid = self._spec.task_id if self._spec else ""
        yield WorkerEvent(task_id=tid, type="spawned", backend=self.name)
        yield WorkerEvent(task_id=tid, type="result", backend=self.name, data={"summary": "done", "ok": True})
        self._alive = False
        yield WorkerEvent(task_id=tid, type="done", backend=self.name)

    async def stop(self, *, grace: float = 3.0) -> None:
        self._alive = False

    @property
    def alive(self) -> bool:
        return self._alive

    def native_session_id(self) -> str:
        return ""


def _drive(monkeypatch, *, parked: tuple[str, str] | None, request: str, context: dict | None = None):
    from nucleo.acts import errand as escalate

    rows: list = []

    def _fake_emit(kind, label, **kw):
        if kind == "task" and label in ("dedup", "dedup_miss"):
            rows.append((label, kw.get("extra") or {}))
    monkeypatch.setattr("voice.observer.emit", _fake_emit)
    monkeypatch.setattr(dispatch, "get_backend", lambda *a, **k: _FakeBackend())
    monkeypatch.setattr(dispatch, "about_a_live_errand", lambda *a, **k: "")
    task_event.drain()

    async def run():
        bus.reset(); escalate.reset()
        dispatch._SESSIONS.clear()
        if parked:
            dispatch.remember_confirm(parked[0], parked[1], _Task())
        stop = asyncio.Event()
        task = asyncio.create_task(dispatch.run_listener(stop))
        await asyncio.sleep(0.05)
        escalate.escalate_to_slowbrain(request, context={"kind": "web", **(context or {})})
        await asyncio.sleep(0.3)
        stop.set(); await asyncio.sleep(0.05); task.cancel()

    asyncio.run(run())
    dispatch._SESSIONS.clear()
    return rows, task_event.drain()



@pytest.mark.parametrize("race", ["replace", "edit", "claim", "reserved", "resume", "expired", "failure"])
def test_a_parked_detail_needs_its_own_wait(fresh_db, monkeypatch, race):
    from nucleo.circuit import answer_claim, asker, ledger
    from nucleo.dispatch import confirm

    aid = dispatch.remember_confirm("3", HIS_WORDS, _Task())
    uid = _only()["uid"]
    store = ledger.store()
    find = confirm._find

    def change(tid):
        if race == "reserved":
            assert answer_claim.claim(uid, aid, channel="screen")[0]
            return find(tid)
        p = find(tid)
        entry = asker.artefact(uid)
        if race == "replace":
            assert asker.ask(uid, {"ask_id": aid, "question": "Other?", "retained": {"kind": "start",
                                   "pending": {"request": OTHER}}}) == aid
            assert asker.artefact(uid)["gen"] != entry["gen"]
        elif race == "edit":
            entry["retained"]["pending"]["refinements"] = ["w_first"]
            assert asker.keep(uid, entry)
        elif race == "claim":
            assert answer_claim.claim(uid, aid, channel="screen")[0]
        elif race == "expired":
            store.task_patch(uid, deadline=1)
        elif race == "resume":
            store.task_patch(uid, state="running")
            assert store.task_get(uid)["state"] == "running"
        else:
            monkeypatch.setattr(store, "artifact_move", lambda *a, **k: None)
        return p
    monkeypatch.setattr(confirm, "_find", change)
    receipt = dispatch.absorb_refinement("3", "w_late")
    saved = asker.artefact(uid)["retained"]["pending"]
    assert saved.get("refinements", []) == (["w_first"] if race == "edit" else [])
    assert not receipt


@pytest.mark.parametrize("verdict", ["separate", "unknown", "missing", "stale", "no_turn"])
def test_an_unrelated_order_cannot_restate_a_parked_start(fresh_db, monkeypatch, verdict):
    from conversation.manager import before_model as bm
    from nucleo.circuit import asker
    from nucleo.conversation_host import acts_amend, acts_tasks, routing
    dispatch.remember_confirm("3", HIS_WORDS, _Task(context={"initial": True}))
    uid = _only()["uid"]
    old = asker.artefact(uid)
    aid = old["ask_id"]
    monkeypatch.setattr(routing, "said", lambda: "w_new")
    monkeypatch.setattr(acts_tasks, "_say_one", lambda *a: pytest.fail("unverified amendment"))
    proof = bm.Answer(aid, "old" if verdict == "stale" else old["gen"], "w_new", "changes",
                      "edit" if verdict == "stale" else verdict)
    token = bm.answer.set(None if verdict in ("missing", "no_turn") else proof)
    scope = bm.observation.set(None if verdict == "no_turn" else {"words": "w_new"})
    log = bm.receipts.set([])
    try:
        result = acts_amend.amend(uid, {}, "w_new")
        separate = verdict == "separate"
        assert result.status == ("refused" if separate else "failed")
        assert bm.receipts.get() == [(aid, "separate" if separate else "retry")]
        assert asker.artefact(uid) == old
    finally:
        bm.receipts.reset(log)
        bm.observation.reset(scope)
        bm.answer.reset(token)


@pytest.mark.parametrize("view", ["missing", "running", "bounded"])
def test_a_hidden_question_never_falls_through_to_worker_input(fresh_db, monkeypatch, view):
    from conversation.manager import before_model as bm
    from nucleo.circuit import asker, ledger
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.switchboard import board
    from nucleo.queue.sweep import CARRIED
    dispatch.remember_confirm("3", HIS_WORDS, _Task())
    uid = _only()["uid"]
    old = asker.artefact(uid)
    aid = old["ask_id"]
    row = dict(ledger.get(uid), owner=next(iter(CARRIED)))
    monkeypatch.setattr(acts_tasks, "numbered", lambda _: row)
    def listing(*, ask_id=""):
        if view == "bounded" and ask_id == aid:
            return [dict(key=uid, state=board.WAITING, ask_id=aid, gen=old["gen"])]
        return [dict(key=uid, state=board.RUNNING, dispatch="live")] if view == "running" else []
    monkeypatch.setattr(board, "open_processes", listing)
    monkeypatch.setattr(dispatch, "relay_his_words", lambda *a, **k: pytest.fail("unvalidated input"))
    monkeypatch.setattr(routing, "said", lambda: OTHER)
    token = bm.answer.set(bm.Answer(aid, old["gen"], OTHER, "changes", "separate"))
    try:
        result = acts_tasks.run("say", {"task": uid, "reads": "changes"})
        assert result.data["delivered"] is False
        assert result.data["reason"] == ("independent_request" if view == "bounded" else "uncertain_answer")
        assert asker.artefact(uid) == old
    finally:
        bm.answer.reset(token)


@pytest.fixture
def verified_edit(monkeypatch):
    from conversation.manager import before_model as bm
    from nucleo.circuit import asker
    from nucleo.conversation_host import routing
    monkeypatch.setattr(routing, "said", lambda: "w_detail")
    tokens = []
    def bind(uid):
        art = asker.artefact(uid)
        tokens.append(bm.answer.set(bm.Answer(art["ask_id"], art["gen"], "w_detail", "changes", "edit")))
    yield bind
    for token in reversed(tokens):
        bm.answer.reset(token)


def test_failed_context_update_does_not_forward_an_amendment(fresh_db, monkeypatch, verified_edit):
    from nucleo.circuit import ledger
    from nucleo.conversation_host import acts_amend, acts_tasks
    dispatch.remember_confirm("3", HIS_WORDS, _Task())
    uid = _only()["uid"]
    verified_edit(uid)
    monkeypatch.setattr(ledger.store(), "artifact_move", lambda *a, **k: None)
    monkeypatch.setattr(acts_tasks, "_say_one", lambda *a: pytest.fail("forwarded after failed write"))
    r = acts_amend.amend(uid, {}, "w_detail")
    assert r.status == "failed" and r.data["delivered"] is False


def test_a_parked_context_is_saved_before_delivery(fresh_db, monkeypatch, verified_edit):
    from nucleo.conversation_host import acts_amend, acts_tasks
    dispatch.remember_confirm("3", HIS_WORDS, _Task(context={"initial": True}))
    uid = _only()["uid"]
    verified_edit(uid)
    monkeypatch.setattr(acts_tasks, "errand_context", lambda args: {"detail": "w_new"})
    monkeypatch.setattr(acts_tasks, "_say_one", lambda *a: _only()["context"])
    context = acts_amend.amend(uid, {}, "w_detail")
    assert context["initial"] and context["detail"] == "w_new"


@pytest.mark.parametrize("unreadable", [False, True])
def test_a_known_wait_never_loses_its_context_to_a_missing_listing(fresh_db, monkeypatch, unreadable, verified_edit):
    from nucleo.circuit import asker, ledger
    from nucleo.cli import worker_api
    from nucleo.conversation_host import acts_amend, acts_tasks
    dispatch.remember_confirm("3", HIS_WORDS, _Task())
    uid = _only()["uid"]
    verified_edit(uid)
    row = ledger.store().task_get(uid)
    monkeypatch.setattr(acts_tasks, "numbered", lambda which: row)
    monkeypatch.setattr(worker_api, "open_asks", lambda: [])
    monkeypatch.setattr(acts_tasks, "errand_context", lambda args: {"detail": "w_new"})
    if unreadable:
        monkeypatch.setattr(asker, "artefact", lambda key: {})
        monkeypatch.setattr(acts_tasks, "_say_one", lambda *a: pytest.fail("unreadable wait"))
        assert acts_amend.amend("#3", {}, "w_detail").status == "failed"
    else:
        monkeypatch.setattr(acts_tasks, "_say_one", lambda *a: asker.artefact(uid)["retained"]["pending"])
        assert acts_amend.amend("#3", {}, "w_detail")["context"]["detail"] == "w_new"


def test_verified_amendment_delivers_the_revised_context_once(fresh_db, monkeypatch, verified_edit):
    from conversation.manager import before_model as bm
    from nucleo.circuit import asker
    from nucleo.conversation_host import acts_amend, acts_tasks
    from nucleo.cli import worker_api
    dispatch.remember_confirm("3", HIS_WORDS, _Task(context={"initial": True}))
    uid = _only()["uid"]
    verified_edit(uid)
    old = asker.artefact(uid)
    calls = []
    def receive(aid, text, *, changes, observed, **kw):
        calls.append((aid, text, changes, observed))
        return True
    monkeypatch.setattr(worker_api, "answer_soon", receive)
    monkeypatch.setattr(acts_tasks, "errand_context", lambda args: {"detail": "w_new"})
    log = bm.receipts.set([])
    try:
        assert acts_amend.amend(uid, {}, "w_detail").data["delivered"]
        new = asker.artefact(uid)
        assert _only()["context"]["detail"] == "w_new"
        assert old["gen"] == new["gen"] and old["rev"] < new["rev"]
        assert calls == [(old["ask_id"], "w_detail", True, (uid, new))]
        assert bm.receipts.get() == [(old["ask_id"], "delivered")]
    finally:
        bm.receipts.reset(log)


def test_an_edit_bound_to_another_parked_start_leaves_both_intact(fresh_db, verified_edit):
    from nucleo.circuit import asker
    from nucleo.conversation_host import acts_amend
    dispatch.remember_confirm("3", HIS_WORDS, _Task())
    first = _only()["uid"]
    dispatch.remember_confirm("4", OTHER, _Task())
    second = _parked_of("4")["uid"]
    assert first != second
    verified_edit(second)
    before = [asker.artefact(uid) for uid in (first, second)]
    assert acts_amend.amend(first, {}, "w_detail").data["reason"] == "uncertain_answer"
    assert before == [asker.artefact(uid) for uid in (first, second)]


def test_a_replacement_cannot_absorb_an_earlier_answer(fresh_db, monkeypatch):
    from nucleo.circuit import asker
    from nucleo.cli import worker_api
    from nucleo.switchboard import act, board

    dispatch.remember_confirm("3", HIS_WORDS, _Task())
    uid = _only()["uid"]
    p = next(p for p in board.open_processes() if p["key"] == uid)
    observed = asker.artefact(uid)

    def replace(*a, **kw):
        assert asker.ask(uid, {"ask_id": p["ask_id"], "question": "Other?", "task_id": "3",
                               "retained": {"kind": "start", "pending": {"request": OTHER}}})
        return False

    monkeypatch.setattr(worker_api, "answer_soon", replace)
    assert not act.deliver(p, "w_detail", observed=observed, reads=act.CHANGES)
    assert not asker.artefact(uid)["retained"]["pending"].get("refinements")
