"""Widget lifecycle and deletion-confirmation tests (V2-017)."""
import asyncio

from widgets import confirm, lifecycle


def setup_function():
    confirm.reset()


# ── confirm.py ─────────────────────────────────────────────────────────────────────────────────────────
def _answer(wid: str, ok: bool) -> bool:
    """The card's button answers its row (`confirm_answer.answer_row`): the one door every answer crosses."""
    from widgets import confirm_answer
    return asyncio.run(confirm_answer.answer_row(wid, ok, lambda *_a: None)) is not None


def test_confirm_request_pending_answer(monkeypatch):
    ran = []
    monkeypatch.setattr(lifecycle, "delete_widget", lambda wid, by="": asyncio.sleep(0, {"ok": ran.append(wid) or True}))
    assert confirm.request("delete", "Meteo") == "meteo"           # normalizes to lowercase
    assert confirm.pending()["meteo"]["action"] == "delete"
    assert _answer("meteo", True) and ran == ["meteo"]
    assert "meteo" not in confirm.pending()                        # answered → no longer pending
    assert not _answer("meteo", True) and ran == ["meteo"]         # there is nothing to answer twice


def test_confirm_carries_data_op(monkeypatch):
    """V2-025: an irreversible DATA action opens a confirmation that CARRIES the mutation — when resolved, the
    caller dispatches it through apply_action (it never escalates to code)."""
    op = {"action": "drop_project", "payload": {"projectId": "p1"}}
    assert confirm.request("data", "agenda", "¿Confirmas «drop_project»?", op=op) == "agenda"
    p = confirm.pending()["agenda"]
    assert p["action"] == "data" and p["op"]["action"] == "drop_project" and p["op"]["payload"] == op["payload"]


def test_confirm_carries_the_asking_turns_trace(monkeypatch):
    """V2-090 addenda (2026-08-15): the operator's yes/no reply lands in its OWN turn/trace — a different flow
    than the one that asked, in the master's observability, unless the resolver adopts the asking turn's trace.
    `request()` keeps it on the question's row, where every reader finds it."""
    from voice import trace
    trace.adopt("")
    tid = trace.begin("borra toda la agenda", origin="turno")
    confirm.request("data", "agenda", "¿Vacío la agenda entera?", op={"action": "clear_all", "payload": {}})
    trace.adopt("")   # simulate the reply landing in a fresh turn, as the real provider does
    assert confirm.pending()["agenda"]["trace_id"] == tid
    trace.adopt("")


# ── orphaned/expired confirmations must not leave a flow stuck "EN CURSO" forever (2026-08-16) ───────────
# Real incident diagnosed live: "borra todos los datos de mi agenda." got split by the segmenter into TWO turns
# (a period-terminated fragment fired immediately, the continuation a moment later reopened as a fresh trace).
# Both asked to confirm the SAME widget's data-op; the second silently clobbered the first in `_PENDING`, and
# the first turn's flow — which had already decided, once, to stay open "while confirm pending" — never got
# revisited to close. It sat "EN CURSO" in the master forever, unanswerable, with no signal to the operator.
def test_a_second_ask_on_the_same_widget_closes_the_first_ones_flow(monkeypatch):
    from voice import observer, trace

    trace.adopt("")
    old_tid = trace.begin("borra toda la agenda", origin="turno")
    confirm.request("data", "agenda", "¿Vacío la agenda entera?", op={"action": "clear_all", "payload": {}})

    trace.adopt("")
    new_tid = trace.begin("borra toda la agenda, pasados y futuros", origin="turno")
    confirm.request("data", "agenda", "¿Vacío la agenda entera (pasados y futuros)?",
                     op={"action": "clear_all", "payload": {}})

    closes = [e for e in observer.debug_events(kind="flow") if e.get("trace") == old_tid]
    assert closes, "the FIRST ask's flow never got an explicit close — it would show EN CURSO forever"
    assert closes[-1].get("reason") == "confirm_superseded"

    # the SECOND (live) confirmation is untouched — only the orphan got closed
    p = confirm.pending().get("agenda")
    assert p and p["trace_id"] == new_tid
    trace.adopt("")


def test_answering_the_same_widget_twice_in_a_row_does_not_close_its_own_live_flow():
    """Sanity: the normal single-ask path (no supersede) must not regress — `request()` with nothing pending
    yet closes nothing."""
    from voice import observer, trace

    trace.adopt("")
    tid = trace.begin("borra toda la agenda", origin="turno")
    confirm.request("data", "agenda", "¿Vacío la agenda entera?", op={"action": "clear_all", "payload": {}})
    assert not [e for e in observer.debug_events(kind="flow") if e.get("trace") == tid]
    trace.adopt("")


def test_a_question_no_row_could_hold_is_not_asked(monkeypatch):
    """C6 — the question is a ROW or nothing: there is no in-memory gate with a clock of its own behind it. When no
    row can be written, nothing is said to wait and no overlay is painted for a yes that could reach nothing."""
    from voice import observer
    monkeypatch.setattr(confirm, "_on_its_row", lambda wid, p, trace_id="": "")     # no store could hold it
    before = len(observer.debug_events(kind="widget"))
    assert confirm.request("data", "agenda", "¿Vacío la agenda entera?",
                           op={"action": "clear_all", "payload": {}}) is None
    assert "agenda" not in confirm.pending()
    assert len(observer.debug_events(kind="widget")) == before, "an overlay for a question nobody holds"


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

