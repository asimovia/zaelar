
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

