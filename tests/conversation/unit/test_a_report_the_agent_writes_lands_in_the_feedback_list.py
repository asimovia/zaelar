"""A report the agent writes with him lands in his feedback list, by the form's own door (2026-11-23).

Measured: «note it for the team» became a line on the timeline and nothing else — the feedback list, where the people
who answer reports read them, never saw it. The act now sends it through `server.feedback_api.from_agent`, the same
door the feedback form and the thumbs take (`_deliver` → `_post`), as a bug or a suggestion, with the session attached,
and its receipt says whether it left. The act's description has the agent offer it on a complaint and send it on his
yes. The example text is marked `[ZAELAR-PRUEBA]` so a report that ever leaves from a test is recognised and dropped.
"""
from __future__ import annotations

import pytest

import json
from pathlib import Path

from conversation.ports import ToolResult

EXAMPLE = "[ZAELAR-PRUEBA] Ejemplo inocuo: el agente propone un botón de prueba. Ignorar."


def _capture(monkeypatch, status=200):
    from server import feedback_api
    sent = []

    class _Resp:
        status_code = status

        def __init__(self, payload):
            self.payload = payload

        def json(self):
            if self.payload.get("amends"):
                return {"id": self.payload["amends"], "updated": True}
            return {"id": f"w_row{len(sent)}"}

    async def _post(payload):
        sent.append(payload)
        return _Resp(payload)
    monkeypatch.setattr(feedback_api, "_post", _post)
    monkeypatch.setattr(feedback_api, "_build_evidence", lambda sid: None)
    return sent


def test_the_report_goes_out_by_the_forms_door_as_a_suggestion(monkeypatch):
    from server import feedback_api
    sent = _capture(monkeypatch)
    assert feedback_api.from_agent(EXAMPLE, "idea")["ok"] is True
    assert [(p["message"], p["type"], p["session_evidence"]["marker"]["origin"]) for p in sent] == [(EXAMPLE, "idea", "agent")]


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
    assert (ok.status, ok.data) == ("ok", {"sent": True, "row": "w_row1"})
    _capture(monkeypatch, status=503)
    held = acts_tasks.run("note", {"note": EXAMPLE})
    assert isinstance(held, ToolResult) and held.status == "failed"
    assert held.data["kept"] is True and held.data["sent"] is False


def test_the_agent_is_told_to_offer_it_and_send_it_on_his_yes():
    declared = json.loads((Path(__file__).resolve().parents[3] / "nucleo/conversation_host/declared.json").read_text())
    act = declared["acts"]["note_for_support"]
    assert "offer it once" in act["about"] and "on his yes" in act["about"]
    assert act["schema"]["properties"]["kind"]["enum"] == ["issue", "idea"]


# INI-042 A1 («one up-to-date row per thing»), by IDENTITY (2026-12-05): which earlier report a new one amends is the
# model's choice, by the row id its receipt and TIMELINE showed it — never a share of words between two wordings.
# Variants: two languages and two subjects; the same words sent twice without `amends` are two rows, and a different
# subject WITH `amends` amends the row it names.
_REPORTS = [
    ("[ZAELAR-PRUEBA] La lista de chats no se actualiza: siguen saliendo los mensajes de ayer.",
     "[ZAELAR-PRUEBA] La lista de chats no se actualiza y además todos salen como no leídos."),
    ("[ZAELAR-PRUEBA] The weather widget shows yesterday's forecast after waking up.",
     "[ZAELAR-PRUEBA] The weather widget shows yesterday's forecast after waking up, and the icons are missing too."),
]


@pytest.mark.parametrize("first, fuller", _REPORTS, ids=["es-messaging", "en-weather"])
def test_a_report_amends_the_row_the_model_names_and_only_that(monkeypatch, first, fuller):
    """Disarm: the act stops passing `amends` → the fuller report opens another row (red)."""
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.input import support_note
    monkeypatch.setattr(support_note, "_write", lambda note, label, **kw: None)
    monkeypatch.setitem(routing._last, "said", "")
    sent = _capture(monkeypatch)
    got = acts_tasks.run("note", {"note": first})
    assert got.data == {"sent": True, "row": "w_row1"} and got.receipt == {"row": "w_row1", "title": first}
    again = acts_tasks.run("note", {"note": fuller, "amends": "w_row1"})
    assert again.data == {"sent": True, "row": "w_row1", "updated": True}
    assert sent[1]["amends"] == "w_row1", "the fuller report updates the row it names"
    acts_tasks.run("note", {"note": first})
    assert "amends" not in sent[2], "no row named, another row: the same words are never read as the same thing"


def test_the_note_act_declares_the_row_it_amends():
    declared = json.loads((Path(__file__).resolve().parents[3] / "nucleo/conversation_host/declared.json").read_text())
    act = declared["acts"]["note_for_support"]
    assert act["schema"]["properties"]["amends"] == {"type": "string"} and "`amends`" in act["about"]


def test_no_word_share_decides_which_row_a_report_is():
    from nucleo.input import support_note
    assert not {"SAME_SHARE", "SAME_INSIDE", "_SENT", "_same", "_words"} & set(vars(support_note))


def test_today_names_the_row_an_accepted_act_wrote(monkeypatch):
    """TIMELINE's line of an accepted act whose receipt names its row carries that row, so the model can name it later.
    Disarm: the line without the row → red."""
    from memory.api import conv
    from nucleo import queue
    from nucleo.conversation_host import memory_read
    rows = [("k1", {"id": "e1", "kind": "effect", "state": "provider_accepted", "updated_ms": 5_000,
                    "data": {"tool": "note_for_support", "args": {"note": "w_long"},
                             "receipt": {"row": "w_row7", "title": "w_title"}}}),
            ("k2", {"id": "e2", "kind": "effect", "state": "provider_accepted", "updated_ms": 6_000,
                    "data": {"tool": "show_widget", "args": {"widget": "w_x"}, "receipt": None}})]

    class _Reader:
        def __init__(self, account):
            pass

        def recent(self, items, n):
            return rows
    monkeypatch.setattr(conv, "Reader", _Reader)
    monkeypatch.setattr(queue, "recent", lambda since: [])
    lines = memory_read._ended("acct", 0)
    assert [(e["text"], e["key"]) for e in lines] == [("done · note_for_support · row w_row7 · «w_title»", "act:e1")]


def test_the_door_carries_the_row_it_amends(monkeypatch):
    from server import feedback_api
    sent = _capture(monkeypatch)
    assert feedback_api.from_agent(EXAMPLE, "issue", amends="w_old")["updated"] is True
    assert sent[0]["amends"] == "w_old"
    feedback_api.from_agent(EXAMPLE, "issue")
    assert "amends" not in sent[1], "a new report names no row"
