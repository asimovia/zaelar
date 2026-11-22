"""V2-812 T-03 — inside the attention window a line is still JUDGED, the window is renewed only by an addressed
line, and a side effect from a line that was not a clear request to the agent asks first.

Measured in a car (session e52cd845, «always» mode, 30 s window): 68 of 68 lines admitted, about half of them
talk between the passengers; every handled line renewed the window, so it could not die while anybody spoke;
and «Eso es.», said after a sentence that stated something AND offered to resume a failed booking, resumed it.

The window still admits without waiting for the judge (deafness inside a conversation is the failure this
module has paid for three times), so what is tested is what an admitted line CAN DO once judged:
  · renew the window (its admission, the reply's chunks, the reply's falling edge) — only if addressed;
  · start an act that leaves, or a worker, without asking — only if it was a clear request.
And the other side of the bargain: a lone operator talking to the agent is never asked anything new, and a wake
word or a typed line is never judged at all. Spanish and English variants of every case.
"""
from __future__ import annotations

import asyncio

import pytest

from voice import attention, attention_lines
from voice import trace as _trace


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

CAR = {
    "es": {"addressed": ("Ponnos música de Shakira.", "Suena Dai Dai — Shakira."),
           "side": ("Ostras, tenéis que sacar las maletas. ¿No?", "Suena Dai Dai — Shakira."),
           "assent": ("Eso es.", "Sí, te he oído: paro con la música. ¿Quieres que retome la reserva?")},
    "en": {"addressed": ("Play us some Shakira.", "Playing Dai Dai — Shakira."),
           "side": ("Kids, you have to take the suitcases out, right?", "Playing Dai Dai — Shakira."),
           "assent": ("That's it.", "Yes, I heard you: stopping the music. Shall I resume the booking?")},
}
LONE = {
    "es": ["Pon música de Rosalía.", "Súbele el volumen.", "¿Qué tengo mañana?", "Mándale a Marta que llego tarde.",
           "Sí, mándalo.", "Búscame vuelos a Lisboa para el viernes."],
    "en": ["Play some Taylor Swift.", "Turn it up.", "What do I have tomorrow?", "Tell Marta I'm running late.",
           "Yes, send it.", "Find me flights to Lisbon on Friday."],
}


@pytest.fixture(autouse=True)
def _always(monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "always")
    monkeypatch.delenv("ZAELAR_ATTENTION_WINDOW", raising=False)
    attention.reset()
    yield
    attention.reset()
    _trace.adopt("")


def _judge_says(table: dict):
    """A judge double answering by line — the verdict the real judge returned on the same lines (V2-812)."""
    async def _judge(text, context):
        return table[text]
    return _judge


def _admit(text: str, *, context: str, now: float, trace: str):
    """The gate's caller, as `attention_turn.judge` runs it: evaluate, register the line, renew, and let the
    judgement beside the turn land."""
    async def go():
        _trace.adopt(trace)
        v = await attention.evaluate_content(text, context=context, now=now)
        assert v.directed, f"a line inside the window must still be admitted: «{text}»"
        attention.open_line(v, text=text, context=context, now=now)
        attention.note_directed(now=now)
        await asyncio.gather(*list(attention_lines._JUDGE_TASKS))
        return v
    return asyncio.run(go())


# ── the one door a worker starts through ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("lang", ["es", "en"])
def test_an_errand_from_an_assent_is_parked_on_a_question_in_his_language(lang, monkeypatch):
    from i18n import langs
    from nucleo import dispatch
    from nucleo.dispatch import confirm as dispatch_confirm
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
    attention_lines._LINES["T9"] = {"key": "T9", "text": "Eso es.", "at": 0.0, "anchor": 0.0, "recent": [],
                              "reason": "active_window", "addressed": True, "request": False, "pending": False,
                              "granted": False}
    req = "Resume yesterday's restaurant booking for two"
    task = dispatch.Task(id="77", request=req, context={"trace": "T9"})
    parked = asyncio.run(dispatch_confirm.unlicensed_gate(task, "77", req, wait_s=0.0))
    assert parked, "a worker started from a line that was not a request"
    p = _parked_of("77")
    assert p and p.get("unlicensed") and p.get("offered")
    assert p["question"] == langs.spec(lang).errand_unaddressed_confirm.format(what=req)
    assert langs.spec(lang).errand_unaddressed_confirm, f"no question in {lang}"
    # His YES relaunches through the same door with `confirmed`: it runs, and the line is his from now on.
    task2 = dispatch.Task(id="78", request=req, context={"trace": "T9", "confirmed": True})
    assert not asyncio.run(dispatch_confirm.unlicensed_gate(task2, "78", req, wait_s=0.0))
    assert attention.licence("T9") is True
def test_an_errand_from_a_request_or_with_no_line_runs():
    from nucleo import dispatch
    from nucleo.dispatch import confirm as dispatch_confirm
    attention_lines._LINES["T10"] = {"key": "T10", "text": "x", "at": 0.0, "anchor": 0.0, "recent": [],
                               "reason": "always", "addressed": True, "request": True, "pending": False,
                               "granted": False}
    for ctx in ({"trace": "T10"}, {"trace": "unknown"}, {}):
        task = dispatch.Task(id="79", request="find flights", context=ctx)
        assert not asyncio.run(dispatch_confirm.unlicensed_gate(task, "79", "find flights", wait_s=0.0)), ctx
    assert _parked_of("79") is None


def test_the_worker_door_calls_the_gate(monkeypatch):
    """Wiring: the gate exists for every worker only if `_run_session` — the one door — asks it. Run the door: a
    trusted, harmless errand reaches the gate with its own key and words, and a parked line starts nothing."""
    from nucleo import dispatch
    from nucleo.dispatch import confirm as dispatch_confirm
    from nucleo.dispatch import session as dispatch_session
    asked = []

    async def _gate(task, key, req, **kw):
        asked.append((key, req))
        return True                                   # parked: the door must stop here

    monkeypatch.setattr(dispatch_confirm, "unlicensed_gate", _gate)
    monkeypatch.setattr(dispatch, "_SESSIONS", {})
    task = dispatch.Task(id="81", request="find flights to Lisbon", kind="research", context={})
    asyncio.run(dispatch_session._run_session(task))
    assert asked == [("81", "find flights to Lisbon")], asked

