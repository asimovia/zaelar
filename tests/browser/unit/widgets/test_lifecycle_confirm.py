"""Widget lifecycle and deletion-confirmation tests (V2-017)."""
import asyncio

from nucleo.request import consent_ask
from widgets import lifecycle


# ── the consent entry (`consent_ask.ask_consent`) ─────────────────────────────────────────────────────────
def _answer(wid: str, ok: bool) -> bool:
    """The card's button answers its row (`confirm_answer.answer_row`): the one door every answer crosses."""
    from widgets import confirm_answer
    return asyncio.run(confirm_answer.answer_row(wid, ok, lambda *_a: None, (consent_ask.open_for_widget(wid) or {}).get("ask_id"))) is not None


def _retained(wid: str) -> dict:
    from nucleo.circuit import asker
    return asker.artefact(consent_ask.open_for_widget(wid)["task_id"]).get("retained") or {}


def test_confirm_request_pending_answer(monkeypatch):
    ran = []
    monkeypatch.setattr(lifecycle, "delete_widget", lambda wid, by="": asyncio.sleep(0, {"ok": ran.append(wid) or True}))
    assert consent_ask.ask_consent("meteo", "delete", {}, "¿Borro el tiempo?", kind="delete")[1]
    assert _retained("meteo")["kind"] == "delete"
    from widgets import confirm_answer
    for stale in ("", "previous"):
        assert asyncio.run(confirm_answer.answer_row("meteo", True, lambda *_: None, stale)) is None
        assert ran == []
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
