"""Widget lifecycle and deletion-confirmation tests (V2-017)."""
import asyncio

from nucleo.request import consent_ask
from widgets import lifecycle


# ── the consent entry (`consent_ask.ask_consent`) ─────────────────────────────────────────────────────────
def _answer(wid: str, ok: bool) -> bool:
    """The card's button answers its row (`confirm_answer.answer_row`): the one door every answer crosses."""
    from widgets import confirm_answer
    return asyncio.run(confirm_answer.answer_row(wid, ok, lambda *_a: None)) is not None


def _retained(wid: str) -> dict:
    from nucleo.circuit import asker
    return asker.artefact(consent_ask.open_for_widget(wid)["task_id"]).get("retained") or {}


def test_confirm_request_pending_answer(monkeypatch):
    ran = []
    monkeypatch.setattr(lifecycle, "delete_widget", lambda wid, by="": asyncio.sleep(0, {"ok": ran.append(wid) or True}))
    assert consent_ask.ask_consent("meteo", "delete", {}, "¿Borro el tiempo?", kind="delete")[1]
    assert _retained("meteo")["kind"] == "delete"
    assert _answer("meteo", True) and ran == ["meteo"]
    assert consent_ask.open_for_widget("meteo") is None             # answered → no longer pending
    assert not _answer("meteo", True) and ran == ["meteo"]         # there is nothing to answer twice


def test_confirm_carries_data_op(monkeypatch):
    """V2-025: an irreversible DATA action opens a confirmation that CARRIES the mutation — when resolved, the
    caller dispatches it through apply_action (it never escalates to code)."""
    assert consent_ask.ask_consent("agenda", "drop_project", {"projectId": "p1"}, "¿Confirmas «drop_project»?")[1]
    ret = _retained("agenda")
    assert ret["action"] == "drop_project" and ret["payload"]["projectId"] == "p1"


def test_a_question_no_row_could_hold_is_not_asked(monkeypatch):
    """C6 — the question is a ROW or nothing: there is no in-memory gate with a clock of its own behind it. When no
    row can be written, nothing is said to wait."""
    from nucleo.request import model as _rq
    monkeypatch.setattr(consent_ask, "_own_row", lambda *a, **k: "")     # no store could hold it
    monkeypatch.setattr(_rq, "current", lambda: None)
    assert consent_ask.ask_consent("agenda", "clear_all", {}, "¿Vacío la agenda entera?") == ("", "")
    assert consent_ask.open_for_widget("agenda") is None


def test_delete_widget_unknown_is_safe():
    res = asyncio.run(lifecycle.delete_widget("no_existe_xyz"))
    assert res["ok"] is False


# ── code.py: a DELETE request must never CREATE (that was the bug) ──────────────────────────────────────
def test_code_delete_never_creates(monkeypatch):
    from nucleo.agentes import code
    from nucleo.dispatch import Task

    # 2026-08-31: resolves against the REAL shipped catalog (the operator's personal meteo widget left it)

    async def _fake_delete(widget_id, src="system"):                                   # V2-039: provenance
        return {"ok": True, "id": widget_id, "title": widget_id}

    created = {"called": False}

    def _fake_generate(*a, **k):
        created["called"] = True
        return {"ok": True, "id": "basura"}

    monkeypatch.setattr(lifecycle, "delete_widget", _fake_delete)
    from widgets import generator
    monkeypatch.setattr(generator, "generate_widget", _fake_generate)

    task = Task(id="1", request="borra el widget del reloj", kind="code")
    wr = asyncio.run(code.run(task))
    assert wr.meta.get("deleted") is False         # V2-781 T531: a worker never deletes; that is a confirmed act
    assert created["called"] is False                              # the generator was NEVER called

