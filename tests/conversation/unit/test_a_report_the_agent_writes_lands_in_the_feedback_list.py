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
    monkeypatch.setattr(support_note, "_SENT", [])
    monkeypatch.setattr(support_note, "_write", lambda note, label, **kw: None)
    monkeypatch.setitem(routing._last, "said", "")
    _capture(monkeypatch)
    ok = acts_tasks.run("note", {"note": EXAMPLE, "kind": "idea"})
    assert (ok.status, ok.data) == ("ok", {"sent": True})
    _capture(monkeypatch, status=503)
    monkeypatch.setattr(support_note, "_SENT", [])
    held = acts_tasks.run("note", {"note": EXAMPLE})
    assert isinstance(held, ToolResult) and held.status == "failed"
    assert held.data["kept"] is True and held.data["sent"] is False


def test_the_agent_is_told_to_offer_it_and_send_it_on_his_yes():
    declared = json.loads((Path(__file__).resolve().parents[3] / "nucleo/conversation_host/declared.json").read_text())
    act = declared["acts"]["note_for_support"]
    assert "offer it once" in act["about"] and "on his yes" in act["about"]
    assert act["schema"]["properties"]["kind"]["enum"] == ["issue", "idea"]


def test_the_same_report_said_again_is_not_sent_twice(monkeypatch):
    """«Yes, that, note it» after it was sent: the model re-words the same report, and the act sends it once."""
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.input import support_note
    monkeypatch.setattr(support_note, "_write", lambda note, label, **kw: None)
    monkeypatch.setattr(support_note, "_SENT", [])
    monkeypatch.setitem(routing._last, "said", "")
    sent = _capture(monkeypatch)
    first = "[ZAELAR-PRUEBA] Al arrancar tarda mucho en decir las primeras palabras: pide un saludo fijo e instantáneo."
    again = "[ZAELAR-PRUEBA] Sugerencia: al arrancar tarda demasiado en las primeras palabras; un saludo instantáneo fijo."
    other = "[ZAELAR-PRUEBA] La agenda no se abre en el móvil."
    assert acts_tasks.run("note", {"note": first}).data == {"sent": True}
    assert acts_tasks.run("note", {"note": again}).data == {"sent": True, "already": True}
    assert acts_tasks.run("note", {"note": other}).data == {"sent": True}
    assert [p["message"] for p in sent] == [first, other]


def test_his_addition_to_the_report_is_sent(monkeypatch):
    """The same report with words of HIS this turn that the last one lacked is an addition: it goes (the whole report,
    as the act asks); his bare «yes, that» adds none of his words to the report, and stays once."""
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.input import support_note
    monkeypatch.setattr(support_note, "_write", lambda note, label, **kw: None)
    monkeypatch.setattr(support_note, "_SENT", [])
    sent = _capture(monkeypatch)
    first = "[ZAELAR-PRUEBA] La agenda tarda mucho en abrirse en el móvil por la mañana."
    monkeypatch.setitem(routing._last, "said", "apunta para el equipo que la agenda tarda mucho en abrirse en el móvil por la mañana")
    acts_tasks.run("note", {"note": first})
    monkeypatch.setitem(routing._last, "said", "sí, eso, apúntalo")
    assert acts_tasks.run("note", {"note": first.replace("tarda mucho", "tarda bastante")}).data["already"] is True
    added = "[ZAELAR-PRUEBA] La agenda tarda mucho en abrirse en el móvil por la mañana y también por la tarde."
    monkeypatch.setitem(routing._last, "said", "y añade que también pasa por la tarde")
    assert acts_tasks.run("note", {"note": added}).data == {"sent": True, "updated": True}
    assert [p["message"] for p in sent] == [first, added]
    assert "amends" not in sent[0] and sent[1]["amends"] == "w_row1", "the addition updates the row, never opens one"


# INI-042 A1 (2026-11-30, «one up-to-date row per thing»). Measured 2026-11-26, one session: a WhatsApp complaint, then
# «the chat list is not in sync» re-worded four times, then «open the email opened WhatsApp», then the sync one again
# — ten rows for four things. Paraphrased from those rows: each thing keeps ONE row, the newest wording in it.
_BURST = [
    ("sync", "[ZAELAR-PRUEBA] El widget de mensajería no se ve actualizado: al entrar en el chat sí aparecen los últimos mensajes, pero en la lista general de chats sigue mostrando mensajes de ayer."),
    ("sync", "[ZAELAR-PRUEBA] En el widget de mensajería la lista de chats no se actualiza: sigue mostrando mensajes de ayer como últimos recibidos, aunque al entrar en el chat sí aparecen los últimos mensajes. Además todos salen como no leídos."),
    ("email", "[ZAELAR-PRUEBA] Al pedir «ábreme el email» se abrió el widget de mensajería en WhatsApp, no en el apartado de email."),
    ("sync", "[ZAELAR-PRUEBA] Problema de sincronización en el widget de mensajería: la lista de chats no se actualiza, en la lista general siguen como último mensaje los de ayer y todos salen como no leídos."),
]


def test_each_thing_keeps_one_row_with_its_newest_words(monkeypatch):
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.input import support_note
    monkeypatch.setattr(support_note, "_write", lambda note, label, **kw: None)
    monkeypatch.setattr(support_note, "_SENT", [])
    sent = _capture(monkeypatch)
    rows: dict = {}
    for thing, note in _BURST:
        monkeypatch.setitem(routing._last, "said", note)      # his words this turn: each version adds some
        acts_tasks.run("note", {"note": note})
        rows[sent[-1].get("amends") or f"w_row{len(sent)}"] = (thing, note)
    assert sorted(t for t, _ in rows.values()) == ["email", "sync"], rows
    assert rows["w_row1"] == _BURST[3], "the sync row now says its newest wording"
    assert [bool(p.get("amends")) for p in sent] == [False, True, False, True]


# A report dictated in two breaths: the first part went at his pause, the second is the whole thing. One long, one
# short: they share few words of the two together, yet nearly every word of the short one is in the long one.
_TWO_BREATHS = [
    ("[ZAELAR-PRUEBA] Desde el tren: no se ha conectado al altavoz del vagón y además entiende mal los mensajes.",
     "[ZAELAR-PRUEBA] Va en el tren y no se ha conectado al altavoz del vagón. Además entiende mal los mensajes que "
     "dicta: cree que el modelo debería ajustarse mejor a su manera de hablar, con algo más de margen entre frases, y "
     "pide que se estudie si hay opciones para mejorarlo o si es el límite de los modelos actuales. Quiere que lo sepan "
     "por si alguien puede revisarlo esta semana."),
    ("[ZAELAR-PRUEBA] From the train: it did not connect to the carriage speaker and it mishears messages.",
     "[ZAELAR-PRUEBA] He is on the train and it did not connect to the carriage speaker. It also mishears the messages "
     "he dictates: he thinks the model should adapt better to the way he talks, with some more room between "
     "sentences, and asks whether there are options to improve it or whether today's models stop there. He wants them "
     "to know in case somebody can review it this week."),
]


@pytest.mark.parametrize("cut, whole", _TWO_BREATHS, ids=["es", "en"])
def test_a_report_cut_at_his_pause_and_its_whole_are_one_row(monkeypatch, cut, whole):
    """One complaint became two rows: the note went at his pause, he went on, and the whole report shared too small a
    share of the two wordings together to be read as the same thing. Disarm: `SAME_INSIDE` above 1 → two rows."""
    from nucleo.conversation_host import acts_tasks, routing
    from nucleo.input import support_note
    monkeypatch.setattr(support_note, "_write", lambda note, label, **kw: None)
    monkeypatch.setattr(support_note, "_SENT", [])
    sent = _capture(monkeypatch)
    for note in (cut, whole):
        monkeypatch.setitem(routing._last, "said", note)
        acts_tasks.run("note", {"note": note})
    share = len(support_note._words(cut) & support_note._words(whole)) / len(support_note._words(cut) | support_note._words(whole))
    assert share < support_note.SAME_SHARE, "the case this covers: the shared share alone calls them different"
    assert [bool(p.get("amends")) for p in sent] == [False, True], "the whole report updates the row the cut one opened"
    monkeypatch.setitem(routing._last, "said", _BURST[2][1])
    acts_tasks.run("note", {"note": _BURST[2][1]})
    assert not sent[-1].get("amends"), "another complaint is still another row"


def test_the_door_carries_the_row_it_amends(monkeypatch):
    from server import feedback_api
    sent = _capture(monkeypatch)
    assert feedback_api.from_agent(EXAMPLE, "issue", amends="w_old")["updated"] is True
    assert sent[0]["amends"] == "w_old"
    feedback_api.from_agent(EXAMPLE, "issue")
    assert "amends" not in sent[1], "a new report names no row"
