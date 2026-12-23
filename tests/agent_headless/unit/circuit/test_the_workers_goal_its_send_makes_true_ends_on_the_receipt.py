"""INI-103-T15 — a worker declares its own goal for a message (`sends[name~=<the name he said>, text~=…]`): another
reading of the list the send records, more than one predicate, his spoken name. When the very call it dispatches makes
that goal true (`spec_receipt.matches_goal`), the send's exact receipt replaces it: the stored name (≠ the said one) no
longer reads «nothing sent» after the message went out. Never by the contact alone: an earlier send to the same person
does not end a new errand."""
from types import SimpleNamespace

import pytest

SAID, SAVED, TEXT = "w_anita", "w_ana_saved", "w_hello there"
CALL = {"contact": SAID, "text": TEXT}


class _Outbox:
    def __init__(self, monkeypatch):
        from widgets import rows as R
        from widgets.messages import sent as _sent
        self.db: dict = {"outbox": []}
        self._sent = _sent
        monkeypatch.setattr(R, "declared", lambda wid: {
            "outbox": {"id": "ref", "from": "view"}, "sent": {"id": "id", "from": "view"},
            "sends": {"key": "outbox", "id": "ref"}} if wid == "mensajeria" else {})
        monkeypatch.setattr(R, "_rows", lambda wid, coll: _sent.outbox_view(self.db) if (
            wid, coll) in (("mensajeria", "outbox"), ("mensajeria", "sends")) else [])

    def landed(self, ref, body, name):
        self._sent.outbox_queue(self.db, ref, "whatsapp", "346@s.whatsapp.net", "", body, name=name)
        assert self._sent.outbox_settle(self.db, ref, True)


@pytest.fixture
def outbox(tmp_path, monkeypatch):
    from memory import db as memdb
    from nucleo.circuit import spec
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    memdb.reset_db(); memdb.get_db(); spec.reset()
    yield _Outbox(monkeypatch)
    spec.reset(); memdb.reset_db()


def _task(goal):
    from nucleo import queue
    from nucleo.circuit import spec
    uid = queue.add("worker", "w_task", goal="w_task")
    queue.signal(uid, "start", by="pulse")
    spec.persist(uid, spec.open(goal, source="worker", text="w_task", task_id=uid))
    return uid


def _verdict(uid):
    from nucleo import circuit
    from nucleo.circuit import spec
    return circuit.verdict_of(SimpleNamespace(uid=uid, done_when=spec.of_task(uid)["done_when"]))[0]


def _goal(**where):
    return {"widget": "mensajeria", "collection": "sends", "where": where or {"name~": SAID, "text~": TEXT}}


def _sent(uid, outbox, ref="r1", lands=True):
    from nucleo.request import send_receipt
    before = send_receipt.end_state("mensajeria", "send_to", CALL)
    if lands:
        outbox.landed(ref, TEXT, SAVED)
    send_receipt.record_end_state(uid, "mensajeria", "send_to", CALL, done_when=before, result={"ref": ref})


@pytest.mark.parametrize("count", [None, {"min": 1}])   # a worker's goal file says «at least one»: one receipt is it
def test_the_send_its_goal_names_ends_it_on_its_receipt(outbox, count):
    uid = _task({**_goal(), **({"count": count} if count else {})})
    assert _verdict(uid) != "met"                       # the said name is not the stored one: unread as sent
    _sent(uid, outbox)
    from nucleo.circuit import spec
    assert spec.of_task(uid)["done_when"]["where"]["ref"] == "r1"
    assert _verdict(uid) == "met"


def test_an_act_that_did_not_go_out_is_not_done(outbox):
    uid = _task(_goal())
    assert _verdict(uid) != "met"                       # no act ran: the worker's goal stands, unmet
    _sent(uid, outbox, lands=False)                     # dispatched, but its row never reached «sent»
    assert _verdict(uid) != "met"


@pytest.mark.parametrize("where, count", [({"name~": SAID, "text~": "w_other words"}, None), ({"name~": "w_rowan"}, None),
                                          ({"name~": SAID, "text~": TEXT}, {"min": 2})])   # two messages: one is not it
def test_a_goal_the_call_does_not_make_true_is_kept(outbox, where, count):
    from nucleo.circuit import spec
    uid = _task({**_goal(**where), **({"count": count} if count else {})})
    outbox.landed("r0", "w_earlier", SAVED)             # an earlier send to the same person ends nothing
    _sent(uid, outbox)
    assert spec.of_task(uid)["done_when"] == {**_goal(**where), **({"count": count} if count else {})}


@pytest.fixture
def people(monkeypatch):
    """The directory as the action resolves it: the name he said and the saved one are one person."""
    from widgets import directory
    ids = {SAID: "c1", SAVED: "c1", "w_rowan": "c2"}
    monkeypatch.setattr(directory, "subject_id", lambda name, platform="": ids.get(name, ""))
    return ids


def _resolved(uid, outbox, ref="r1", lands=True, earlier=False):
    """The call after his «which person?»: it carries the SAVED name, the goal still the one he said."""
    from nucleo.request import send_receipt
    call = {"contact": SAVED, "text": TEXT}
    before = send_receipt.end_state("mensajeria", "send_to", call)
    if earlier:
        outbox.landed("r0", "w_another message", SAVED)   # another message to the same person, sent meanwhile
    if lands:
        outbox.landed(ref, TEXT, SAVED)
    send_receipt.record_end_state(uid, "mensajeria", "send_to", call, done_when=before, result={"ref": ref})


@pytest.mark.parametrize("field", ["title", "contact"])   # a row's field, or the recipient slot's own key
def test_the_name_he_said_is_the_person_the_call_reaches(outbox, people, field):
    from nucleo.circuit import spec
    uid = _task({"widget": "mensajeria", "collection": "sent", "where": {f"{field}~": SAID}, "count": {"min": 1}})
    _resolved(uid, outbox)
    assert spec.of_task(uid)["done_when"]["where"]["ref"] == "r1"     # this call's receipt, and only it
    assert _verdict(uid) == "met"


def test_an_earlier_send_to_the_same_person_ends_nothing(outbox, people):
    uid = _task({"widget": "mensajeria", "collection": "sent", "where": {"title~": SAID}})
    _resolved(uid, outbox, lands=False, earlier=True)   # this call's own row never settled
    assert _verdict(uid) != "met"


def test_a_goal_about_another_person_is_kept(outbox, people):
    from nucleo.circuit import spec
    goal = {"widget": "mensajeria", "collection": "sent", "where": {"title~": "w_rowan"}}
    uid = _task(goal)
    _resolved(uid, outbox)
    assert spec.of_task(uid)["done_when"] == goal


def _sheet_errand(uid, monkeypatch, tmp_path):
    from nucleo.workers.session import SessionRecord
    from widgets import store
    from widgets.results import data as _d
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "w"))
    _d._save(_d._empty(), uid)                          # an auxiliary search left its sheet empty
    return SessionRecord(task_id=uid[-2:], goal="w_task", kind="research", uid=uid, status="done", ok=True,
                         surface="lista", sheet=uid)


def test_a_send_on_its_receipt_is_not_judged_by_an_empty_sheet(outbox, monkeypatch, tmp_path):
    from nucleo.circuit import breadth
    uid = _task(_goal())
    _sent(uid, outbox)                                  # its end is now its own act's receipt
    assert breadth.delivered_nothing(_sheet_errand(uid, monkeypatch, tmp_path)) == ""


def test_a_search_with_an_empty_sheet_still_delivered_nothing(outbox, monkeypatch, tmp_path):
    from nucleo.circuit import breadth
    uid = _task({"widget": "navegador", "field": "rev", "expect": "changed"})
    assert breadth.delivered_nothing(_sheet_errand(uid, monkeypatch, tmp_path)) == breadth.NOTHING_DELIVERED


def test_a_relaunch_carries_every_answer_he_already_gave(outbox):
    from nucleo.circuit import asker, ledger
    from nucleo.cli.worker_api_resume import standing_answer
    uid = _task(_goal())
    ledger.store().artifact_put(uid, asker.ANSWERED_SLOT, {
        "a1": {"question": "Do you mean w_ana_saved?", "answer": "Yes, w_ana_saved.", "at": 1e12},
        "a2": {"question": "Shall I send it?", "answer": "Yes.", "at": 1e12, "terms": "send_to", "outcome": "held"},
        "a3": {"question": "To w_rowan?", "answer": "No.", "at": 1e12, "declined": True}})
    said = standing_answer(uid)
    assert "Do you mean w_ana_saved?" in said and "Yes, w_ana_saved." in said
    assert "Shall I send it?" not in said and "To w_rowan?" not in said   # a consent is its act's own; a no is no
