"""A report the agent writes with him lands in his feedback list, by the form's own door (2026-11-23).

Measured: «note it for the team» became a line on the timeline and nothing else — the feedback list, where the people
who answer reports read them, never saw it. The act now sends it through `server.feedback_api.from_agent`, the same
door the feedback form and the thumbs take (`_deliver` → `_post`), as a bug or a suggestion, with the session attached,
and its receipt says whether it left. The act's description has the agent offer it on a complaint and send it on his
yes. The example text is marked `[ZAELAR-PRUEBA]` so a report that ever leaves from a test is recognised and dropped.
"""
from __future__ import annotations

import json
from pathlib import Path

from conversation.ports import ToolResult

EXAMPLE = "[ZAELAR-PRUEBA] Ejemplo inocuo: el agente propone un botón de prueba. Ignorar."


def _capture(monkeypatch, status=200):
    from server import feedback_api
    sent = []

    class _Resp:
        status_code = status

        def json(self):
            return {"id": "w_row"}

    async def _post(payload):
        sent.append(payload)
        return _Resp()
    monkeypatch.setattr(feedback_api, "_post", _post)
    monkeypatch.setattr(feedback_api, "_build_evidence", lambda sid: None)
    return sent


def test_the_report_goes_out_by_the_forms_door_as_a_suggestion(monkeypatch):
    from server import feedback_api
    sent = _capture(monkeypatch)
    assert feedback_api.from_agent(EXAMPLE, "idea")["ok"] is True
    assert sent == [{"message": EXAMPLE, "type": "idea"}]


def test_an_unknown_kind_is_a_bug_report(monkeypatch):
    from server import feedback_api
    sent = _capture(monkeypatch)
    feedback_api.from_agent(EXAMPLE, "w_anything")
    assert sent[0]["type"] == "issue"


def test_the_act_says_sent_only_when_the_door_took_it(monkeypatch):
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.input import support_note
    monkeypatch.setattr(support_note, "_write", lambda note, label, **kw: None)
    monkeypatch.setitem(routing._last, "said", "")
    _capture(monkeypatch)
    ok = acts_tasks.run("note", {"note": EXAMPLE, "kind": "idea"})
    assert (ok.status, ok.data) == ("ok", {"sent": True})
    _capture(monkeypatch, status=503)
    held = acts_tasks.run("note", {"note": EXAMPLE})
    assert isinstance(held, ToolResult) and held.status == "failed"
    assert held.data["kept"] is True and held.data["sent"] is False


def test_the_agent_is_told_to_offer_it_and_send_it_on_his_yes():
    declared = json.loads((Path(__file__).resolve().parents[3] / "nucleo/conversation_host/declared.json").read_text())
    act = declared["acts"]["note_for_support"]
    assert "offer it once" in act["about"] and "on his yes" in act["about"]
    assert act["schema"]["properties"]["kind"]["enum"] == ["issue", "idea"]
