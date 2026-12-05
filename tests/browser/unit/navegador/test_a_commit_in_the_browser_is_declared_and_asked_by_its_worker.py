"""A browser act that commits him is stopped by what it IS, decided by the one consent rule, and asked by its worker.

What he lived (2026-12-03, a search for the earliest inspection slot): the browser's own gate read the page with word
tables, judged a plate typed into a search form to be a submit of his identity, held the worker's call, asked him by
itself with a sentence made of two templates — twice per question, three questions — and let the question lapse in
silence. The worker never asked, never ended its turn, and his answer had nobody to resume.

And what a first cut of the fix did (measured with the real model, a made-up shop): with the act left to the worker's
own declaration, the worker pressed «confirm and pay» without declaring it and the payment left with no question.

Now the browser returns the FACTS of the act and the door reads them (`widgets/navegador/click_gate`): the decision
model says what the act is among the vocabulary's declared types, only a proven step runs as a step, the one consent
rule decides a commit, and the worker asks. Nothing in the browser waits for him or speaks to him. The variants are
another act type and another language of his words; the last tests are the disarms.
"""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

from memory import db as memdb
from memory import tasks_store as ts
from widgets.navegador import click_gate

PAY = {"tag": "button", "role": "button", "label": "Confirm and pay 22.90", "submit": True, "form": True,
       "method": "post", "target": "/order", "fields": "name, address", "title": "Your order", "page": "shop.example/pay"}
LOOK = {"tag": "button", "role": "button", "label": "See free slots", "submit": True, "form": True, "method": "post",
        "target": "/api/slots", "fields": "plate, station", "title": "Book a slot", "page": "garage.example/slots"}
FIELD = {"tag": "input", "role": "input", "type": "text", "label": "", "submit": False, "form": True, "method": "post",
         "target": "/order", "fields": "name, address", "title": "Your order", "page": "shop.example/pay"}
SIZE = {"tag": "select", "role": "select", "type": "", "label": "S M L XL", "submit": False, "form": True,
        "method": "post", "target": "/order", "fields": "size", "title": "Blue shirt", "page": "shop.example/shirt"}
TICK = dict(FIELD, type="checkbox", label="I accept the terms")
NOTHING = {"tag": "body", "role": "body", "label": "", "submit": False, "form": False}
LINK = {"tag": "a", "role": "a", "label": "Next page", "submit": False, "form": False, "method": "",
        "target": "/search?p=2", "fields": "", "title": "Results", "page": "market.example/search"}


class _El:
    def __init__(self, f):
        self.f = f

    async def evaluate(self, _js):
        return dict(self.f) if self.f is not None else None


def _go(args, f=None, enter=False):
    return asyncio.run(click_gate.may_act("t1", args, None, _El(f) if f is not None else None, enter=enter))


@pytest.fixture
def row(tmp_path, monkeypatch):
    from nucleo import consent, dispatch
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    monkeypatch.setattr(consent, "_overrides_path", lambda: tmp_path / "consent.json")
    consent._reset_for_tests()
    reads: list = []
    # the decision model, as the measured one answers these facts: the page's own facts in, one declared type out
    says = {PAY["label"]: "payment.authorize", LOOK["label"]: click_gate.STEP}

    def read(f, task_id=""):
        reads.append((f or {}).get("label"))
        return says.get((f or {}).get("label"), "")
    monkeypatch.setattr(click_gate, "read", read)

    def make(uid: str, heard: str):
        ts.task_put({"id": uid, "title": heard[:60], "goal": heard, "state": "running", "created_at": int(time.time())})
        ts.task_patch(uid, progress={"card": {"heard": heard}})
        monkeypatch.setattr(dispatch, "record_by_nav_task",
                            lambda _t: SimpleNamespace(task_id="9", uid=uid, nav_task="t1"))
        _on("https://shop.example/pay")
        return reads
    return make


def test_a_step_runs_and_a_plain_link_is_not_even_read(row):
    reads = row("b-1", "Find the earliest inspection slot near me")
    assert _go({"ref": 14}, LOOK) == (True, ""), "looking something up with his plate is a step: nobody is asked"
    assert _go({"ref": 3}, LINK) == (True, "") and reads == [LOOK["label"]], "a link opens an address: no round trip"


def test_a_place_to_write_in_takes_the_text_and_only_its_enter_is_read(row):
    """Typing clicks the element first: into a field that is a step by the page's structure (no round trip); the
    Enter on it sends its form, and that is read. A key with nothing focused goes to the page."""
    reads = row("b-1b", "Buy me the blue mug")
    assert _go({"ref": 7, "text": "Ana"}, FIELD) == (True, "") and _go({"key": "Tab"}, NOTHING) == (True, "")
    assert _go({"ref": 5, "value": "M"}, SIZE) == (True, "") and _go({"ref": 6}, TICK) == (True, "")
    assert _go({"ref": 9}, dict(PAY, method="get", label="Go to checkout")) == (True, "")
    assert _go({"ref": 9}, dict(PAY, method="", target="/search", label="Go")) == (True, ""), "no method, an address"
    assert reads == [], "a control that only HOLDS a value, and a form sent by GET, activate nothing: nobody is asked"
    ok, _told = _go({"ref": 7, "text": "Ana", "submit": True}, FIELD, enter=True)
    assert not ok and reads == [""], "the Enter that sends the form is read like any act that can send"


def test_a_payment_its_worker_did_not_declare_is_stopped_by_the_facts(row):
    row("b-2", "Buy me the blue mug, I'll confirm the amount")
    ok, told = _go({"ref": 14}, PAY)
    assert not ok and "payment.authorize" in told and PAY["label"] in told, "the fact is what stops it, and it is told"
    assert "bridge ask" in told and "END YOUR TURN" in told and "--for payment.authorize" in told
    ok, _told = _go({"ref": 14, "commits": click_gate.STEP}, PAY)
    assert not ok, "calling a payment a step does not make it one"


@pytest.mark.parametrize("cls", click_gate.COMMITS)
def test_a_declared_commit_goes_back_to_its_worker_with_what_to_do(row, cls):
    reads = row("b-3", "Find the earliest inspection slot near me")
    ok, told = _go({"ref": 14, "commits": cls}, LOOK)
    assert not ok and cls in told and reads == [], "a declared commit is already the stricter reading: nothing to read"


@pytest.mark.parametrize("heard, cited", [
    ("Book the earliest slot at the Solsona station, go ahead and confirm it", "go ahead and confirm it"),
    ("Reserva la primera cita en Solsona y confírmala sin preguntarme", "confírmala sin preguntarme")])
def test_his_own_words_on_the_task_are_his_yes(row, heard, cited):
    row("b-4", heard)
    assert _go({"commits": "web.commit", "confirmed_by": cited}) == (True, "")
    ok, _told = _go({"commits": "web.commit", "confirmed_by": "yes, pay with my card"})
    assert not ok, "a sentence he never said on this task confirms nothing"


def _on(url: str) -> None:
    """The task's tab is on `url` now (the browser's own record of it)."""
    from widgets.navegador.tasks import store
    store.ensure("t1")
    store._f._tasks["t1"]["url"] = url


def _asks(uid: str, question: str, kind: str = "payment.authorize"):
    """The worker asks him through the bridge for one act (`bridge ask … --for`): the door fixes the act's identity."""
    from nucleo.cli import worker_api_asks
    from nucleo.workers.session import SessionRecord
    rec = SessionRecord(task_id="9", goal="x", kind="web", uid=uid)
    rec.nav_task = "t1"
    act, why = click_gate.asked_for(rec, kind)
    assert act is not None, why
    return worker_api_asks._register_ask(rec, question, act_for=act)


def _answers(ask_id: str, text: str) -> bool:
    from nucleo.cli import worker_api_answer
    return asyncio.run(worker_api_answer.answer(ask_id, text, resume=False))


@pytest.mark.parametrize("question, yes, but, no", [
    ("Shall I pay 22.90 € for the blue mug on shop.example?", "Yes", "Yes, but only if shipping is free", "No"),
    ("¿Pago 22,90 € por la taza azul en shop.example?", "Sí", "Sí, pero solo si el envío es gratis", "No")])
def test_his_yes_to_the_question_that_asked_for_the_payment_allows_it_once(row, monkeypatch, question, yes, but, no):
    """Money asks even with a clear order (the ADN's `ask_at`). His yes counts only as the answer to the question that
    asked for THIS act (`--for`, its site fixed by the door): asked BEFORE trying it or AFTER the door handed it back,
    it is one question, and the act runs once with nothing cited. A second payment asks again."""
    from i18n import langs
    from nucleo.circuit import asked_last
    monkeypatch.setattr(asked_last, "last", lambda ask_id: True)
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec("es" if yes == "Sí" else "en"))
    row("b-9", "Buy me the blue mug")
    pay = {"commits": "payment.authorize"}
    assert _answers(_asks("b-9", question), yes)            # asked BEFORE trying the act
    assert _go(pay) == (True, ""), "his yes to that question is taken at the first try, nothing cited"
    ok, told = _go(pay)
    assert not ok and "--for payment.authorize" in told, "that yes was to THAT payment: a second one is asked again"
    _answers(_asks("b-9", question), but)                    # a yes with a condition is no declared answer (V2-931)
    ok, told = _go(pay)
    assert not ok and "--for payment.authorize" in told, "a yes with a condition grants nothing: he is asked again"
    assert _answers(_asks("b-9", question), no)
    ok, told = _go(pay)
    assert not ok and "said no" in told, "his no to the question for this act refuses it"


def test_a_yes_to_another_question_or_to_start_never_pays(row, monkeypatch):
    """His go-ahead to START, and a plain yes to another question of the worker (the size), grant no payment — even
    cited; and a yes for a payment on ANOTHER site is not a yes for this one. The door tried first hands it back."""
    from nucleo.circuit import ask_trace, asked_last
    from nucleo.cli import worker_api_asks
    from nucleo.workers.session import SessionRecord
    monkeypatch.setattr(asked_last, "last", lambda ask_id: True)
    row("b-13", "Buy me the blue mug")
    ask_trace.keep_answer({"uid": "b-13", "retained": {"kind": "start"}}, "Yes")      # his go-ahead to START
    rec = SessionRecord(task_id="9", goal="x", kind="web", uid="b-13")
    assert _answers(worker_api_asks._register_ask(rec, "Size M?"), "Yes")             # another question: the size
    ok, told = _go({"commits": "payment.authorize", "confirmed_by": "Yes"})            # tried first, citing it
    assert not ok and "--for payment.authorize" in told, "no question asked for this act: he is asked"
    _on("https://other.example/pay")
    assert _answers(_asks("b-13", "Shall I pay 9 € on other.example?"), "Yes")
    _on("https://shop.example/pay")
    assert not _go({"commits": "payment.authorize"})[0], "his yes was for a payment on another site"


@pytest.mark.parametrize("kind, why", [("money.pay_everything", "no declared"), ("messaging.unsend", "own door")])
def test_a_question_names_only_a_declared_act_of_the_browser(row, kind, why):
    """`--for` takes a type of the ONE vocabulary; an act of a widget is asked by its own door when it is done."""
    from nucleo.workers.session import SessionRecord
    row("b-14", "Buy me the blue mug")
    rec = SessionRecord(task_id="9", goal="x", kind="web", uid="b-14")
    rec.nav_task = "t1"
    act, told = click_gate.asked_for(rec, kind)
    assert act is None and why in told
    _on("")
    assert click_gate.asked_for(rec, "payment.authorize")[0] is None, "with no page open the act has no site"


def test_his_yes_to_a_payment_outlives_the_session_that_asked_and_is_spent_by_the_act_alone(row, monkeypatch):
    """Measured (INI-083 A18, a worker frozen as the round holding his «Yes» to a 22,90 € payment began): the restart
    asked «shall I confirm the payment?» again — nothing had been paid, and he had to say yes twice. His yes stays on
    the row until the act of THAT payment runs: every relaunch tells the new session it stands, the door takes it
    once, and only the act spends it — never a relaunch, and never for another payment."""
    from nucleo.acts import errand
    from nucleo.circuit import asked_last, asker
    from nucleo.cli.worker_api_resume import rebrief, standing_answer
    from nucleo.workers import relay
    from nucleo.workers.handoff import BRIEF_KEY
    from nucleo.workers.session import SessionRecord
    monkeypatch.setattr(asked_last, "last", lambda ask_id: True)
    row("b-22", "Buy me the blue mug")
    assert _answers(_asks("b-22", "Shall I confirm the payment of 22,90 €?"), "Yes")
    sent = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None: sent.append(context) or 7)

    rec = SessionRecord(task_id="9", goal="Buy me the blue mug", kind="web", uid="b-22", status="error", ok=False)
    rec.error_class = "stalled"
    relay.restart_stalled(rec)                                   # the real restart of a silent session…
    told = sent[-1][BRIEF_KEY]
    assert "22,90" in told and "«Yes»" in told and "do NOT ask it again" in told and "payment.authorize" in told
    relaunched = lambda: relay.baton(rec, "context_handoff").get(BRIEF_KEY, "")   # noqa: E731 — …and any other cause
    assert "22,90" in relaunched() and "22,90" in relaunched(), "a relaunch spends nothing: it still stands"
    assert "22,90" in rebrief(ts.task_get("b-22"), {}), "a session resumed after its process died is told too"
    assert _go({"commits": "payment.authorize"}) == (True, ""), "the restarted session repeats the act: taken, unasked"
    assert standing_answer("b-22") == "" and "22,90" not in relaunched(), "the act ran: his yes is spent"
    ok, _told = _go({"commits": "payment.authorize"})
    assert not ok, "it never allows another payment"
    asker.keep("b-22", {**asker.artefact("b-22"), "answer": "No", "declined": True})
    assert standing_answer("b-22") == "", "a no stands for nothing"


def test_disarmed_a_grant_never_spent_would_pay_twice(row, monkeypatch):
    from nucleo.circuit import ask_trace, asked_last
    monkeypatch.setattr(asked_last, "last", lambda ask_id: True)
    row("b-15", "Buy me the blue mug")
    monkeypatch.setattr(ask_trace, "spend", lambda uid, kind, ref: True)
    assert _answers(_asks("b-15", "Shall I pay 22.90 €?"), "Yes")
    assert _go({"commits": "payment.authorize"}) == (True, "") and _go({"commits": "payment.authorize"}) == (True, "")


def test_a_form_that_declares_neither_method_nor_address_is_read(row):
    """The commonest form of a payment sheet or a sign-up today: a `<form>` with no method and no action, sent by the
    page's script. It is not «a form sent by GET»: its button is read like any button."""
    reads = row("b-12", "Buy me the blue mug")
    ok, told = _go({"ref": 14}, dict(PAY, method="", target=""))
    assert not ok and reads == [PAY["label"]] and "payment.authorize" in told


def test_an_act_nobody_could_read_fails_closed(row):
    """The decision model is off, or the page could not be read: every act that is not a step by structure is a commit
    and waits for his yes — calling it a step changes nothing. A link and a place to write in still run."""
    row("b-5", "Find the earliest inspection slot near me")
    unknown = dict(LOOK, label="Continue")                       # nobody chose
    for args, f in (({"ref": 14}, unknown), ({"ref": 14, "commits": click_gate.STEP}, unknown), ({"ref": 14}, None)):
        ok, told = _go(args, f)
        assert not ok and "web.commit" in told and "needs his yes" in told, (args, f)
    assert _go({"ref": 3}, LINK) == (True, "") and _go({"ref": 7, "text": "Ana"}, FIELD) == (True, "")


def test_a_tab_no_task_owns_cannot_commit(row, monkeypatch):
    from nucleo import dispatch
    row("b-6", "x")
    monkeypatch.setattr(dispatch, "record_by_nav_task", lambda _t: None)
    ok, told = _go({"ref": 14}, PAY)
    assert not ok and "no task" in told


def test_the_door_stands_before_every_route_to_the_mouse_and_the_keyboard(row):
    """Wired in `browser_steps`: every route hands the door the element it is about, and a refused act moves nothing."""
    from widgets.navegador.owner import browser_steps
    row("b-7", "Buy me the blue mug")
    moved: list = []

    class _Page:
        url = "https://shop.example/pay"
        keyboard = SimpleNamespace(press=lambda *a, **k: moved.append("key"), type=lambda *a, **k: _none())

        async def evaluate(self, _js, _arg=None):
            return dict(PAY)

    async def _none():
        return None

    class _Tab(browser_steps._StepsMixin):
        task_id, refs, mouse = "t1", {14: _El(PAY)}, None

        async def ensure(self):
            return _Page()

        async def _capture(self):
            return None
    for action, args in (("click", {"ref": 14}), ("click_at", {"x": 1, "y": 2}), ("press", {"key": "Enter"}),
                         ("press", {"key": "Space"}), ("type", {"ref": 14, "text": ""}),
                         ("type_at", {"x": 1, "y": 2, "text": ""})):
        ok, told = asyncio.run(_Tab().agent_act(action, dict(args)))
        assert not ok and "payment.authorize" in told and moved == [], action


def test_disarmed_without_the_reading_an_undeclared_payment_would_run(row, monkeypatch):
    row("b-8", "Buy me the blue mug")
    monkeypatch.setattr(click_gate, "read", lambda f, task_id="": click_gate.STEP)
    assert _go({"ref": 14}, PAY) == (True, "")


def test_the_reading_asks_the_decision_model_among_the_declared_types(monkeypatch):
    """`read` itself: the candidates are the vocabulary's types plus «a step», the evidence is the page's facts, and
    only a selected step is a step — an unsure reading is the stricter commit, an absent one is nobody's."""
    from nucleo import jev
    asked: list = []

    def decide(purpose, evidence, candidates, **kw):
        asked.append((evidence, dict(candidates)))
        return decide.answer
    monkeypatch.setattr(jev, "decide", decide)
    decide.answer = {"status": "selected", "chosen": [click_gate.STEP]}
    assert click_gate.read(LOOK) == click_gate.STEP
    evidence, cands = asked[0]
    assert set(cands) == {click_gate.STEP, *click_gate.COMMITS} and "See free slots" in evidence and "POST" in evidence
    decide.answer = {"status": "selected", "chosen": ["web.commit"]}
    assert click_gate.read(PAY) == "web.commit"
    decide.answer = {"status": "abstained", "chosen": []}
    assert click_gate.read(PAY) == click_gate.UNSURE, "it looked and was not sure which commit: his stricter rule decides"
    for absent in ("unavailable", "disabled", "expired"):
        decide.answer = {"status": absent, "chosen": []}
        assert click_gate.read(PAY) == "", absent


def test_the_cli_takes_the_two_fields_on_every_verb_before_or_after_it(monkeypatch):
    """Measured: the worker wrote `select_option … --commits …` and got a usage error, then put them before the verb."""
    from nucleo.cli import nav
    sent: list = []
    monkeypatch.setattr(nav, "_act", lambda action, args: sent.append((action, args)) or {"ok": True})
    monkeypatch.setattr(nav, "_print_state", lambda res: None)
    monkeypatch.setattr(nav, "_note_source", lambda cmd, res: None)
    for argv in (["select_option", "5", "M", "--commits", "web.commit", "--confirmed-by", "go ahead"],
                 ["--commits", "web.commit", "--confirmed-by", "go ahead", "click", "14"],
                 ["press", "Enter", "--commits", "web.commit", "--confirmed-by", "go ahead"]):
        assert nav.main(argv) == 0
        assert sent[-1][1]["commits"] == "web.commit" and sent[-1][1]["confirmed_by"] == "go ahead", argv


def test_a_session_that_continues_a_row_goes_on_in_the_rows_tab(row):
    """Measured: after his yes the resumed session opened a blank tab that belonged to no task, so the act his yes
    allowed could never run. The tab is the TASK's: kept on its row when a session gets it, read by the next one."""
    from nucleo.dispatch import row_tab
    row("b-10", "Buy me the blue shirt")
    first = SimpleNamespace(uid="b-10", task_id="1")
    assert row_tab.of(first) == ""
    row_tab.keep(first, "t7")
    assert row_tab.of(SimpleNamespace(uid="b-10", task_id="2")) == "t7", "the next session of the row"
    assert row_tab.of(SimpleNamespace(uid="", task_id="3")) == ""


def test_an_anchor_dressed_as_a_button_is_read_and_his_stricter_rule_takes_an_unknown_act(row):
    """Two holes a second reading of the design found: «a link» whose address is none is a button, and an act nobody
    could read must never pass through the more permissive of his two rules. And his «no», cited, confirms nothing."""
    from nucleo import consent
    reads = row("b-11", "Buy me the blue mug, no, do not send them my details")
    fake = dict(LINK, target="#", label=PAY["label"])
    ok, told = _go({"ref": 3}, fake)
    assert not ok and reads == [PAY["label"]] and "payment.authorize" in told
    assert not _go({"commits": "web.commit", "confirmed_by": "no, do not send them my details"})[0]
    consent.set_class("payment.authorize", "allow")
    consent.set_class("web.commit", "never")
    ok, told = _go({"ref": 14}, dict(LOOK, label="Continue"))    # unread, and one of the two is forbidden
    assert not ok and "forbids" in told
