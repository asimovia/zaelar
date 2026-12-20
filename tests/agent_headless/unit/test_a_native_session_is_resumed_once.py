"""One CLI session is resumed by ONE worker: the next session of its own row (V2-237, V2-049).

Measured by the harness on 2026-08-21 in `best-plumber-same-day` (1/5, **zero rows extracted**): three different
workers started «RESUMES native session c5ad1d9e-ad0…» — the same one — and all three died at ~400 ms; the two that
opened their own session lived. A resume entry was kept under the request's WORDS, so every escalation that read
alike took the same `native_sid`.

A resume now belongs to the row that left it: an unfinished web session is relaunched on its own row by the one
relauncher, carrying its own session id, and nothing is matched by words — a new request never takes a session.
"""
import asyncio

import pytest

from nucleo import dispatch

PETICION = "busca un fontanero que pueda venir hoy a arreglar una fuga en Madrid"


@pytest.fixture
def failed_web(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from memory import db
    from nucleo import circuit, queue

    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "test.db"))
    db.reset_db()
    monkeypatch.setattr(queue, "_remember", Mock())
    monkeypatch.setattr(queue, "_next", Mock())
    try:
        uid = queue.add("worker", PETICION, session_id="c5ad1d9e-ad0")
        assert queue.signal(uid, "start", by="owner")
        circuit.settle(row=uid, state="failed")
        yield uid
    finally:
        db.reset_db()


@pytest.mark.parametrize("dispatch_id, sid", [(0, "c5ad1d9e-ad0"), (7, "c5ad1d9e-ad0"), (7, "")])
def test_an_unfinished_web_session_goes_on_on_its_own_row(monkeypatch, dispatch_id, sid, failed_web):
    """The auto-resume is a relaunch of the SAME row, with the session and the tab that session left."""
    from nucleo.acts import errand
    from nucleo.dispatch import control
    from nucleo.workers.session import SessionRecord
    from voice import observer
    sent, events = [], []
    monkeypatch.setattr(observer, "emit", lambda topic, event, **kw: events.append(event))
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None: sent.append((req, context)) or dispatch_id)

    async def _now(_s):
        return None
    monkeypatch.setattr(control.asyncio, "sleep", _now)
    rec = SessionRecord(task_id="4", goal=PETICION, kind="web", uid=failed_web, sheet="s4", status="error", ok=False)
    rec.native_sid = sid
    entry = dispatch._resume_entry(rec, nav_tid="t9", resume={}, req=PETICION, key="4", brief=False, prev_count=0)

    async def _run():
        control._schedule_auto_resume(rec, PETICION, entry)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
    asyncio.run(_run())
    assert events.count("resume") == int(bool(dispatch_id))
    (req, ctx), = sent
    assert req == PETICION and ctx["src"] == "web_resume"
    assert ctx["task_uid"] == failed_web and ctx["sheet"] == "s4", "the resume opened another row"
    assert ctx["resume"] == {"nav_task": "t9", "native_sid": sid, "count": 1, "brief_task": ""}


def test_no_request_takes_a_session_by_its_words():
    """A resume is the row's. The store keyed by a request's words is gone, and the listener asks nobody for one."""
    from tests import voice_turn_source as _vts
    for name in ("_WEB_RESUME", "_find_resume", "_leave_resume", "_resume_restore"):
        assert not hasattr(dispatch, name), f"dispatch.{name} is back: a resume matched by words"
    src = _vts.getsource(dispatch.run_listener)
    assert 'ctx["resume"] =' not in src, "the listener hands a new request somebody else's session"


# ── the other finding from the same round: an unexplained ending ─────────────────────────────────────────────
# “A worker that dies does not leave even one event saying why”: `task|end` arrived with `text:""` and the model,
# and nothing else. The only error events in the round belonged to the worker that did NOT die, so the cause of the
# four deaths could only be seen by cross-referencing the engine log by `span=worker:N`. An unexplained ending reads
# the same as a normal ending.

class _Ending:
    """Just what `session_finish._closing` reads of a session: no usage, no cost, a backend already stopped."""
    _usage = _usage_partial = None
    _cost = None
    _model = "worker-model"
    _stopped = True

    def __init__(self):
        self.chips = []

    def _emit_chip(self, kind, *, label="", ok=True, extra=None):
        self.chips.append((kind, label, ok, dict(extra or {})))


class _Ended:
    def __init__(self, **kw):
        self.status, self.ok, self.result_summary, self.handoff = "error", False, "", ""
        self.real_model, self.ctx_tokens, self.parked, self.waiting_on = "", 0, False, ""
        self.__dict__.update(kw)


def _end_row(**kw):
    import asyncio

    from nucleo.workers import session_finish as _sf
    s = _Ending()
    asyncio.run(_sf._closing(s, _Ended(**kw)))
    return [c for c in s.chips if c[0] == "end"]


def test_la_fila_del_final_LLEVA_el_motivo_y_el_estado():
    """The ending row of a worker that did not finish carries its status and WHY (V2-237): `text:""` for a dead
    worker read the same as a normal ending. Since V2-851 F1b the row is written by `_closing`; a worker that ASKED
    ends parked and its row says it waits, not that it failed."""
    (_k, label, ok, extra), = _end_row(status="error", ok=False, result_summary="Se acabó la cuota del proveedor.")
    assert extra["status"] == "error" and not ok
    assert "Se acabó la cuota del proveedor." in label
    (_k, label, ok, extra), = _end_row(status="running", ok=False, parked=True, waiting_on="operator")
    assert extra["status"] == "waiting" and ok and "waiting for his answer" in label
    assert _end_row(status="cancelled", ok=False) == [], "a cancelled session already emitted its end"


# ── V2-239: consuming it is not enough if the death path rebuilds it ─────────────────────────────────────────
# The harness measured the fix above AT 05dd79f, with the worktree pinned and `n_dirty=0`, and it did NOT close: session
# `0364d544-505` → workers 3 and 4, dead 2/2, lifetimes 380 and 420 ms. `take=True` consumed correctly. What failed
# was the other end of the cycle: on close, the entry was rewritten with
#
#     "native_sid": rec.native_sid or str((resume or {}).get("native_sid") or "")
#
# meaning that a worker dying BEFORE the CLI announced its session returned the INHERITED id to the entry—
# the same one that had just killed it—and the next worker took it. An id that kills must not be rebuilt.


class _Rec:
    def __init__(self, native_sid=""):
        self.native_sid = native_sid


def test_un_worker_que_MURIO_sin_sesion_propia_no_devuelve_el_id_heredado():
    ent = dispatch._resume_entry(_Rec(""), nav_tid="t9", resume={"native_sid": "0364d544-505", "nav_task": "t9"},
                                 req=PETICION, key="k1", brief=False, prev_count=1)
    assert ent["native_sid"] == "", "el id que acababa de matar al worker volvía a la entrada"


def test_una_reanudacion_que_PRENDE_conserva_su_id():
    """The other direction, and the one that supports V2-049: Claude Code's `system/init` arrives the same in a clean
    startup as in a `--resume`, so a live resumption DOES leave `native_sid`. Without this case, the fix above could
    be satisfied by always deleting the id—and that silently kills web continuity."""
    ent = dispatch._resume_entry(_Rec("nuevo-sid"), nav_tid="t9", resume={"native_sid": "viejo"},
                                 req=PETICION, key="k1", brief=False, prev_count=1)
    assert ent["native_sid"] == "nuevo-sid"


def test_la_PESTAÑA_del_navegador_si_conserva_su_respaldo():
    """The browser tab is another resource: it survives the worker that opened it and is not what was killing anyone."""
    ent = dispatch._resume_entry(_Rec(""), nav_tid="", resume={"nav_task": "t9", "native_sid": "x"},
                                 req=PETICION, key="k1", brief=False, prev_count=1)
    assert ent["nav_task"] == "t9" and ent["native_sid"] == ""


def test_el_contador_de_intentos_SIGUE_subiendo():
    """The entry still carries how many sessions the errand has had (the cap itself is the row's one count of
    relaunches, `workers/relay.tries_left`)."""
    ent = dispatch._resume_entry(_Rec(""), nav_tid="t9", resume={"native_sid": "x"},
                                 req=PETICION, key="k1", brief=False, prev_count=3)
    assert ent["count"] == 4


def test_el_criterio_ACORDADO_viaja_igual():
    ent = dispatch._resume_entry(_Rec(""), nav_tid="t9", resume={"brief_task": "b7"},
                                 req=PETICION, key="k1", brief=False, prev_count=0)
    assert ent["brief_task"] == "b7"
    rec = _Rec("")
    rec.uid = "b00t01-9"
    ent2 = dispatch._resume_entry(rec, nav_tid="t9", resume={}, req=PETICION, key="k9",
                                  brief=True, prev_count=0)
    assert ent2["brief_task"] == "b00t01-9", "V2-868: the brief travels under its errand's ROW, never the task id"

@pytest.mark.parametrize("change", ["cancelled", "done", "failed", "resumed", "receipt", "replaced", "limit", "foreign", "missing"])
def test_a_web_delay_cannot_reclaim_a_task(monkeypatch, failed_web, change):
    from threading import Event
    from unittest.mock import Mock
    from nucleo import circuit, queue
    from nucleo.circuit import ledger
    from nucleo.dispatch import control
    from nucleo.request import send_receipt
    from nucleo.workers import relay

    uid = failed_web
    rec = dispatch.SessionRecord(task_id="4", goal=PETICION, kind="web", uid=uid, status="error", ok=False)
    rec.native_sid = "other" if change == "foreign" else "c5ad1d9e-ad0"
    publish = Mock(return_value=7)
    monkeypatch.setattr(relay, "relaunch", publish)
    token = Event()
    tick = asyncio.sleep

    async def probe():
        control._schedule_auto_resume(rec, PETICION, {"native_sid": rec.native_sid})
        if change in ("cancelled", "done", "failed", "resumed"):
            assert queue.signal(uid, "reopen", by="owner")
            assert queue.signal(uid, "start", by="owner")
            if change != "resumed":
                circuit.settle(row=uid, state=change)
        elif change == "receipt":
            monkeypatch.setattr(send_receipt, "owns_the_verdict", lambda key: key == uid)
        elif change == "replaced":
            queue.deferred[uid] = token
        elif change == "limit":
            monkeypatch.setattr(circuit, "retries", lambda: 0)
        elif change == "missing":
            monkeypatch.setattr(ledger, "get", lambda key: None)
        before = ledger.get(uid)
        await tick(0)
        await tick(0)
        assert ledger.get(uid) == before

    monkeypatch.setattr(control.asyncio, "sleep", lambda delay: tick(0))
    asyncio.run(probe())
    publish.assert_not_called()
    if change == "replaced":
        assert queue.deferred[uid] is token
