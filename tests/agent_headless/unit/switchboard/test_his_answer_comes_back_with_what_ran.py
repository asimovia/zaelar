"""His answer to a one-step question of ours comes back with what ran — no cover, no `is` (node 2.1885, V2-950 P4).

`task_say` handed his words to the answer door and came back «delivered» with a cover line («Got it…»): the act ran
later, out of sight, and what it did never reached the reply — and the cover was said even before a «no». Now, on a
consent question of the manager's own (an inline row), `task_say` waits for the answer door (`deliver(wait=)`) and
its receipt carries what happened: his yes — the act's receipt (what went, whether it can be undone) and its `done`;
his no — `done: cancelled`, nothing ran; anything else — the same, with the act that did not run handed back to the
model (`not_done`, INI-042 E1) and never the question again. No cover: the reply says it. And the model's `is` is gone: only his words, as he said them, reach the door.

Over every action a manifest declares `confirm` or `fans_out`, ES and EN.

Disarm: the old «delivered» receipt (no wait, `says: cover`) → red.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.cli import worker_api
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (  # noqa: F401
    _lang, _say_to, door)
from tests.agent_headless.unit.switchboard.test_the_models_yes_is_never_his import ASKED, NO, YES, _question

NOT_IT = {"es": "sí, bórralo", "en": "yes, delete it"}


def _decides(uid, entry, text, choice):
    """The double of the answer door's one read (`inline_answer.rerun`): its decision, on the entry before it runs."""
    from nucleo.cli.worker_api_answer import decision
    from nucleo.request import inline_answer
    inline_answer._decided(uid, entry, decision(str(entry.get("question") or ""), text, choice, entry.get("options")))


@pytest.fixture
def ran(door, monkeypatch):
    """The act behind the question, recorded; its receipt says what went and that it can be undone."""
    got = []

    async def _rerun(uid, entry, text, choice=None):
        got.append(text)
        _decides(uid, entry, text, choice)
        from nucleo import circuit
        circuit.settle(row=uid, verdict="met", outcome="ran")
        return {"ok": True, "removed": 3, "undo": "restore", "done": "met"}
    from nucleo.request import inline_ask
    monkeypatch.setattr(inline_ask, "rerun", _rerun)
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))
    return got


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED)
def test_his_yes_comes_back_with_what_the_act_did(ran, monkeypatch, wid, action, lang):
    _lang(monkeypatch, lang)
    r = _say_to(_question(wid, action), YES[lang], monkeypatch)
    assert r.status == "ok" and ran == [YES[lang]], (wid, action, r.data)
    assert r.data["answered"] == "yes" and r.data["done"] == "met", r.data
    assert r.data["ran"].get("removed") == 3 and r.data["ran"].get("undo") == "restore", r.data
    assert "says" not in r.data, "no cover: the reply says what ran"


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED)
def test_his_no_comes_back_as_nothing_done_with_no_cover(ran, monkeypatch, wid, action, lang):
    _lang(monkeypatch, lang)
    r = _say_to(_question(wid, action), NO[lang], monkeypatch)
    assert r.status == "ok" and r.data["answered"] == "no" and r.data["done"] == "cancelled", r.data
    assert "says" not in r.data and "ran" not in r.data, "a «no» is never covered, and nothing is said done"


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED[:3])
def test_anything_else_is_not_done_never_the_question_again(ran, monkeypatch, wid, action, lang):
    """INI-042 E1: it was «the question again, said by its gate» — a loop when his words asked for something else."""
    _lang(monkeypatch, lang)
    p = _question(wid, action)
    r = _say_to(p, NOT_IT[lang], monkeypatch)
    assert r.status == "ok" and (r.data["answered"], r.data["done"]) == ("no", "cancelled"), r.data
    assert r.data["not_done"]["action"] == action and "asked" not in r.data and "says" not in r.data, r.data


def test_task_say_is_is_a_veto_never_a_yes_maker():
    """V2-950 P4 removed `is` as a yes-maker; INI-042 H2 brings it back as a no-only veto: it can say `yes` or `other`,
    never `no`, and it decides nothing without his words (`consent_ask.vouched_yes`)."""
    from nucleo.conversation_host.declared import declared
    ts = declared()["acts"]["task_say"]
    assert ts["schema"]["properties"]["is"]["enum"] == ["yes", "other"], "the model's `is` can only agree or veto"
    assert "task_say" in declared()["cover"]["never_before"], "no cover said before an answer"
    from nucleo.conversation_host import config
    assert "task_say" in config.build()[0].cover_never_before, "the manager reads it as data"


@pytest.fixture
def slow(door, monkeypatch):
    """The act behind the question takes longer than the answer's wait: it runs on the real answer door, on a server
    loop of its own, held until the test lets it finish."""
    import threading
    from nucleo import dispatch
    from nucleo.switchboard import act
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    monkeypatch.setattr(dispatch, "_LOOP", loop, raising=False)
    monkeypatch.setattr(act, "ANSWER_S", 0.2)
    gate, got = threading.Event(), []

    async def _rerun(uid, entry, text, choice=None):
        got.append(text)
        _decides(uid, entry, text, choice)
        await asyncio.get_running_loop().run_in_executor(None, gate.wait, 5)
        from nucleo import circuit
        circuit.settle(row=uid, verdict="met", outcome="ran")
        return {"ok": True, "removed": 3}
    from nucleo.request import inline_ask
    monkeypatch.setattr(inline_ask, "rerun", _rerun)
    yield got, gate
    gate.set()
    loop.call_soon_threadsafe(loop.stop)


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED[:3])
def test_a_yes_still_running_past_the_wait_is_under_way_never_the_question_again(slow, monkeypatch, wid, action, lang):
    """#386 condition 1: the act outlives the answer's wait — his yes is already running on its `approved` row, so the
    reply says it is under way (`started`), never asks the question again; the act runs once."""
    got, gate = slow
    _lang(monkeypatch, lang)
    p = _question(wid, action)
    r = _say_to(p, YES[lang], monkeypatch)
    assert r.status == "ok" and r.data["answered"] == "yes" and r.data["done"] == "started", r.data
    assert "asked" not in r.data and "says" not in r.data, "the question asked again while his yes runs"
    gate.set()
    from tests.waiting import until_sync
    until_sync(lambda: _not_waiting(p), "his yes's act to end", timeout_s=5)
    assert got == [YES[lang]], got


def _not_waiting(p: dict) -> bool:
    from nucleo.circuit import asker
    return asker.artefact(p["key"]).get("result") is not None


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("answer", ["yes", "no"])
def test_the_hosts_exact_answer_says_what_was_done_as_task_say_does(ran, monkeypatch, answer, lang):
    """#386 condition 2: the host's exact-answer path (P6) says the same receipt as `task_say`: his yes — the card's
    done line; his no — nothing was done. Never the bare acknowledgement."""
    from i18n import langs
    from nucleo.conversation_host import routing
    from nucleo.switchboard import board
    from nucleo.circuit import asked_last
    _lang(monkeypatch, lang)
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
    p = _question(*ASKED[0])
    monkeypatch.setattr(board, "open_processes", lambda: [p])
    asked_last.reset()
    import time
    now = time.monotonic()
    asked_last.ours(now, now, True, p["ask_id"])                     # the mouth delivered it last…
    time.sleep(0.002)
    asked_last.began(time.time())                                    # …then he spoke (P3)
    said = {"yes": YES, "no": {"es": "No.", "en": "No."}}[answer][lang]
    line = routing.answered(said)
    spec = langs.spec(lang)
    piece = (spec.acted_removed.split("{card}")[-1].strip() if answer == "yes" else spec.said_no)
    assert line and piece and piece in line, (line, piece)
    if answer == "no":       # INI-083: his no is its own line in his language, never told as an answer that was lost
        assert line == spec.said_no and spec.acted_not_done not in line, line
    assert ran == [said], ran                                        # his words reached the door, once


# ── `done` only from what the act attests; a hand-off runs elsewhere; P5's two outcomes; no decision, no line ─────────
def _door_returns(monkeypatch, result, *, decide=True, then=None):
    async def _rerun(uid, entry, text, choice=None):
        if decide:
            _decides(uid, entry, text, choice)
        else:
            entry["decision"] = None  # the answer door now pre-fills this before rerun
        if then:
            then(uid)
        return result
    from nucleo.request import inline_ask
    monkeypatch.setattr(inline_ask, "rerun", _rerun)
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED[:3])
def test_a_receipt_with_no_done_is_never_said_done(door, monkeypatch, wid, action, lang):
    _lang(monkeypatch, lang)
    _door_returns(monkeypatch, {"ok": True, "removed": 3})            # it answered ok, and attested nothing
    r = _say_to(_question(wid, action), YES[lang], monkeypatch)
    assert r.status == "ok" and r.data["done"] == "unverifiable", r.data


@pytest.mark.parametrize("leaves", [True, False])
def test_an_act_handed_on_is_under_way(door, monkeypatch, leaves):
    import widgets
    from widgets import effects
    from nucleo.request import answered_task
    from nucleo.acts import worker_note_relay
    _lang(monkeypatch, "es")
    p = _question(*ASKED[0])
    monkeypatch.setattr(effects, "leaves", lambda *a: leaves)
    monkeypatch.setattr(answered_task, "start", lambda *a, **kw: 9 if leaves else pytest.fail("unexpected start"))
    monkeypatch.setattr(worker_note_relay, "relay", lambda *a: ["w_name"] if not leaves else pytest.fail("unexpected relay"))
    monkeypatch.setattr(widgets, "dispatch_tag", lambda *a, **kw: pytest.fail("unexpected dispatch"))
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))
    r = _say_to(p, YES["es"], monkeypatch)
    assert r.status == "ok" and r.data["done"] == "started", r.data


@pytest.mark.parametrize("lang", ["es", "en"])
def test_nothing_left_to_go_is_said_as_it_already_was_so(door, monkeypatch, lang):
    from i18n import langs
    from nucleo.conversation_host import acts_widget
    _lang(monkeypatch, lang)
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
    p = _question(*ASKED[0])
    from nucleo import circuit
    _door_returns(monkeypatch, {"outcome": "already", "done": "met"},
                  then=lambda uid: circuit.settle(row=uid, state="done", why="already_so"))
    r = _say_to(p, YES[lang], monkeypatch)
    assert r.status == "ok" and r.data["outcome"] == "already", r.data
    from nucleo.circuit import asker
    line = acts_widget.ran_line(r.data, asker.artefact(p["key"]), YES[lang])
    assert langs.spec(lang).acted_already.split("{card}")[-1].strip() in line, line


def test_a_count_that_changed_is_its_new_question_said_by_its_gate(door, monkeypatch):
    from nucleo.circuit import asker
    _lang(monkeypatch, "es")
    p = _question(*ASKED[0])

    def _asks_again(uid):                                              # P5: the same row asks again with its count
        previous = asker.artefact(uid)
        assert asker.ask(uid, {"ask_id": "w_new", "question": "w_q5", "options": previous["options"],
                               "retained": {**previous["retained"], "n": 5}, "inline": True,
                               "consent": "ask_consent"}, source=(previous["gen"], previous["rev"])) == "w_new"
    _door_returns(monkeypatch, {"outcome": "asked_again", "ask_id": "w_new", "question": "w_q5"}, then=_asks_again)
    r = _say_to(p, YES["es"], monkeypatch)
    assert r.status == "failed" and r.data["asked"] == "w_q5" and r.data["ask_id"] == "w_new", r.data
    assert r.data["says"] == "door" and "done" not in r.data, r.data


def test_no_decision_hands_the_question_back_never_not_done(door, monkeypatch):
    _lang(monkeypatch, "es")
    p = _question(*ASKED[0])
    _door_returns(monkeypatch, None, decide=False)
    r = _say_to(p, YES["es"], monkeypatch)
    assert r.status == "failed" and r.data["asked"] == p["question"] and "done" not in r.data, r.data


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_yes_said_under_way_leaves_its_receipt_once_when_it_ends(slow, monkeypatch, lang):
    """Said «under way», its end is owed: ONE notice with its receipt, keyed by the attempt, when the act ends."""
    from nucleo.pulse import notices
    got, gate = slow
    left = []

    async def _notify(title, text, **kw):
        left.append((text, kw.get("key")))
        return {"id": 1, "state": "said"}
    monkeypatch.setattr(notices, "notify", _notify)
    _lang(monkeypatch, lang)
    p = _question(*ASKED[0])
    r = _say_to(p, YES[lang], monkeypatch)
    assert r.data["done"] == "started", r.data
    gate.set()
    from tests.waiting import until_sync
    until_sync(lambda: left, "the owed receipt to be left", timeout_s=5)
    __import__("time").sleep(0.05)                                   # and never a second one
    assert len(left) == 1 and left[0][0] and p["ask_id"] in str(left[0][1]), left


def test_a_yes_that_ended_within_the_wait_leaves_no_notice(ran, monkeypatch):
    from nucleo.pulse import notices
    left = []

    async def _notify(*a, **kw):
        left.append(a)
    monkeypatch.setattr(notices, "notify", _notify)
    _lang(monkeypatch, "es")
    r = _say_to(_question(*ASKED[0]), YES["es"], monkeypatch)
    assert r.data["done"] == "met" and left == [], (r.data, left)


@pytest.mark.parametrize("verdict,answer", [
    ("unmet", {"ok": True, "done": "met"}),
    ("unmet", {"ok": True, "outcome": "already"}),
    ("unmet", {"ok": True, "worker": "w_owner"}),
    ("", {"ok": True, "worker": "w_owner"}),
    ("", {"ok": True, "relayed_to": ["w_owner"]}),
    ("", {"ok": True, "done": "met"}),
    ("unmet", {"ok": False, "result": {"done": "met"}}),
    ("met", {"ok": True, "done": 4}),
    ("", {"ok": True, "result": {"done": "met"}}),
])
def test_the_approved_widget_cannot_supply_its_own_verdict(door, monkeypatch, verdict, answer):
    from nucleo import circuit
    _lang(monkeypatch, "en")
    _door_returns(monkeypatch, answer, then=lambda uid: circuit.settle(row=uid, verdict=verdict) if verdict else None)
    r = _say_to(_question(*ASKED[0]), YES["en"], monkeypatch)
    assert r.data["answered"] == "yes"
    assert r.data["done"] == (verdict or "unverifiable")


def test_only_the_holder_can_stamp_a_handoff(door):
    from nucleo.circuit import asker
    key = _question(*ASKED[0])["key"]
    entry = asker.artefact(key)
    assert not asker.keep(key, {**entry, "handed_gen": entry["gen"]})
    assert not asker.artefact(key).get("handed_gen")


@pytest.mark.parametrize("when", ["before", "during", "same_id"])
def test_a_late_answer_cannot_borrow_a_replacement(door, monkeypatch, when):
    from nucleo.circuit import asker, ledger, waits
    from nucleo.conversation_host import acts_widget
    from nucleo.pulse import notices
    key = _question(*ASKED[0])["key"]
    asked = asker.artefact(key)
    old = {**asked, "state": waits.APPROVED, "decision": "yes", "result": None}
    new = {**old, "gen": "w_other", "state": "answered", "result": {"ok": True, "removed": 9},
           "ask_id": asked["ask_id"] if when == "same_id" else "w_other"}
    reads = [old] if when == "during" else []
    monkeypatch.setattr(asker, "artefact", lambda uid: reads.pop() if reads else new)
    monkeypatch.setattr(waits, "said_under_way", lambda *a: False)
    monkeypatch.setattr(ledger.store(), "task_get", lambda uid: {"verdict": "met"})
    result = acts_widget.ran(key, asked, "yes")
    assert result.get("done") == "unverifiable" and "ran" not in result, result
    monkeypatch.setattr(notices, "notify", lambda *a, **kw: pytest.fail("notice for another question"))
    asyncio.run(acts_widget._owed(key, asked)())


def test_an_ended_answer_does_not_spend_the_next_wait(ran, monkeypatch):
    from nucleo.circuit import asker, waits
    from nucleo.conversation_host import acts_widget
    _lang(monkeypatch, "en")
    monkeypatch.setattr(waits, "_UNDER_WAY", {})
    monkeypatch.setattr(waits, "_ENDED", set())
    p = _question(*ASKED[0])
    entry = asker.artefact(p["key"])
    assert _say_to(p, YES["en"], monkeypatch).data["done"] == "met"
    again = {**entry, "gen": "w_next", "decision": "yes", "state": waits.APPROVED, "result": None}
    monkeypatch.setattr(asker, "artefact", lambda uid: again)
    assert acts_widget.ran(p["key"], again)["done"] == "started"
    assert len(waits._UNDER_WAY) == 1


@pytest.mark.parametrize("legacy,replace", [(True, False), (True, True), (False, True)])
def test_the_queued_answer_stays_with_the_observed_question(slow, monkeypatch, legacy, replace):
    from nucleo.circuit import asker, ledger
    _lang(monkeypatch, "en")
    got, gate = slow
    gate.set()
    p = _question(*ASKED[0])
    key = p["key"]
    entry = asker.artefact(key)
    if legacy:
        entry = {k: v for k, v in entry.items() if k not in ("gen", "rev", "claim", "as_asked")}
        ledger.store().artifact_put(key, asker.ASK_SLOT, entry)
    if replace:
        send = worker_api.answer_soon

        def changed(*a, **kw):
            other = {**entry, "retained": {**entry["retained"], "payload": {"id": "w_other"}}}
            assert asker.ask(key, other) == p["ask_id"]
            assert asker.artefact(key)["gen"] != entry.get("gen")
            return send(*a, **kw)
        monkeypatch.setattr(worker_api, "answer_soon", changed)
    result = _say_to(p, YES["en"], monkeypatch)
    if replace:
        assert not got and not asker.artefact(key).get("claim")
        assert result.data.get("done") != "met"
    else:
        assert got == [YES["en"]] and asker.artefact(key)["gen"]
        assert result.data["done"] == "met" and result.data["ran"]["removed"] == 3


def test_an_unreadable_question_cannot_take_a_recovered_yes(ran, monkeypatch):
    from nucleo.circuit import asker
    _lang(monkeypatch, "en")
    p = _question(*ASKED[0])
    read = asker.artefact

    def recover(aid, text, **kw):
        monkeypatch.setattr(asker, "artefact", read)
        return asyncio.run(worker_api.answer(aid, text, observed=kw.get("observed")))
    monkeypatch.setattr(asker, "artefact", lambda uid: {})
    monkeypatch.setattr(worker_api, "answer_soon", recover)
    _say_to(p, YES["en"], monkeypatch)
    assert not ran and not read(p["key"]).get("claim")


@pytest.mark.parametrize("failure", ["unknown", "exception", "write", "replacement", "unpromised"])
def test_uncertain_inline_receipt(door, monkeypatch, failure):
    from i18n import langs
    from nucleo.circuit import asker, waits
    from nucleo.conversation_host import acts_widget
    from nucleo.pulse import notices
    from nucleo.request import inline_ask
    from nucleo.cli import worker_api_answer
    _lang(monkeypatch, "en")
    uid = _question(*ASKED[0])["key"]
    asked = asker.artefact(uid)
    key = asked["ask_id"], asked["gen"]
    calls, left = [], []

    async def notify(title, text, **kw):
        if not kw["key"].startswith("answer_refused:"):
            left.append((text, kw["key"]))

    async def dispatch(uid, e, text, choice=None):
        calls.append(True)
        if failure != "unpromised":
            assert waits.said_under_way(key, acts_widget._owed(uid, asked))
        if failure == "replacement":
            assert asker.ask(uid, dict(uid=uid, ask_id="next", question="Which one?"))
        if failure == "exception":
            raise OSError("lost")
        return {"ok": False, "outcome": "unknown"}

    if failure == "write":
        monkeypatch.setattr(worker_api_answer, "_receipt", lambda *a: False)
    monkeypatch.setattr(notices, "notify", notify)
    monkeypatch.setattr(inline_ask, "rerun", dispatch)
    for _ in range(2):
        assert not asyncio.run(worker_api.answer(key[0], "yes", choice=0))
    assert calls == [True]
    assert key not in waits._UNDER_WAY
    if failure == "unpromised":
        fast = acts_widget.ran(uid, asked, "yes")
        assert fast["outcome"] == "unknown" and fast["done"] == "unverifiable"
    if failure in ("replacement", "unpromised"):
        assert not left
    else:
        assert len(left) == 1 and key[1] in left[0][1]
        assert left[0][0] == langs.current_language().effect_unknown.format(what=langs.current_language().acted_what)


@pytest.mark.parametrize("route", ["task", "literal"])
@pytest.mark.parametrize("lang", ["es", "en"])
def test_fast_uncertain_answer(door, monkeypatch, route, lang):
    from i18n import langs
    from nucleo.conversation_host import routing
    from nucleo.switchboard import board
    from nucleo.request import inline_ask
    calls = []

    async def lost(uid, entry, text, choice=None):
        calls.append(True)
        return {"ok": False, "outcome": "unknown"}

    _lang(monkeypatch, lang)
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
    monkeypatch.setattr(inline_ask, "rerun", lost)
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, **kw: asyncio.run(
        worker_api.answer(a, t, choice=kw.get("choice"), observed=kw.get("observed"), addressed=True)))
    p = _question(*ASKED[0])
    monkeypatch.setattr(board, "open_processes", lambda: [p])
    if route == "literal":
        spec = langs.spec(lang)
        assert routing.answered(YES[lang]) == spec.effect_unknown.format(what=spec.acted_what)
    else:
        result = _say_to(p, YES[lang], monkeypatch)
        assert result.data.get("outcome") == "unknown" and "asked" not in result.data
        assert result.data["done"] == "unverifiable"
    assert calls == [True]


@pytest.mark.parametrize("lang", ["es", "en"])
def test_his_no_to_a_workers_held_act_is_told_at_once(door, monkeypatch, lang):
    """INI-103-T2: «No.» to a worker's held send was taken by the answer door and the manager said nothing — the
    worker's act was not recorded as done yet. Taken, his no runs nothing: it is told at once, in his language.
    Disarm (seen red): the no told only once the claim is `done` → an empty line."""
    from i18n import langs
    from nucleo.circuit import asker
    from nucleo.conversation_host import routing
    from nucleo.request import consent_ask
    from nucleo.switchboard import act
    _lang(monkeypatch, lang)
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
    entry = {"ask_id": "w_q", "gen": "w_g", "state": "pending", "options": consent_ask.yes_no(),
             "retained": {"widget": "mensajeria", "action": "send_to"}}
    monkeypatch.setattr(routing, "_heard_last", lambda: {"key": "w_row", "ask_id": "w_q", "observed": entry})
    monkeypatch.setattr(asker, "artefact", lambda uid: {**entry, "decision": "no"})     # no claim: nothing ran
    monkeypatch.setattr(act, "deliver", lambda *a, **k: True)
    assert routing.answered("No.") == langs.spec(lang).said_no
