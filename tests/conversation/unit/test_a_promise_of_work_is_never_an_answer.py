"""A reply that promises work it neither did nor started is never closed as his answer (demo sandbox 2026-11-22, INIT).

The INIT order of a fresh sandbox (contacts, agenda, memory) came back as ONE reply — the presentation and «now I'll put
the calendar events in» — with no act and no `start_task`; the request closed `answered` and nothing was ever done (R1,
Z1 after it). Work is started only by its call (C16). The model reads its own text in the reply's `later` field (the
same kind of field as `complete`): `later: true` is refused once with the reason. If repeated without any receipt,
the request ends as a failure.

Disarm: drop the `cmd.later` branch in `conversation/manager/order._command` → red.

A start or a completed reminder still stands. On a repeated promise the host words the receipts alone,
so a successful call cannot authorize an unrelated promise and a missing action has one chance to start.
"""
from __future__ import annotations

import pytest

from conversation.ports import Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness


class _Words:
    def acted(self, acts, near, rest):
        return " ".join(a["act"] + ":" + str(a["data"].get("done", "unknown")) for a in acts)

    def line(self, key, near=""):
        return "w_lost" if key == "op_failed" else ""


def test_a_promise_is_repaired_once_into_a_question_for_missing_input(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    rounds = [[reply("w8 later", later=True), Done()], [reply("w9", needs_input=True), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["w9"]                 # the promise was never said
    steps = h.model.calls[-1].prompt.steps
    from conversation.manager import order
    assert any(res.data.get("reason") == order.NO_ACT for _c, res in steps)    # the one repair of «did not act»


def test_a_promise_twice_is_never_closed_answered(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.model.default = lambda ids: [reply("w8 later", later=True), Done()]
    h.typed("w1", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["w_lost"]             # the failure line, never the promise
    assert "answered" not in [lab for lab, _p in h.closes()]


def test_a_reply_that_promises_nothing_is_answered_as_ever(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.model.default = lambda ids: [reply("w9", later=False), Done()]
    h.typed("w1", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["w9"]


def _after_a_start(store, result, words=None, request="w1"):
    h = Harness(store, grace=False)
    h.conv.words = words or _Words()
    h.tools.answers["task.start"] = result
    rounds = [[ToolCall("t1", "task.start", {"request": "w"})], [reply("w8 on it", later=True), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed(request, 10)
    h.settle(2000)
    return [o.text for o in h.mouth.orders]


def test_a_task_this_answer_started_is_no_unstarted_promise(store):
    said = _after_a_start(store, ToolResult("ok", data={"task": 1, "started": "w"}, receipt={"delivered": True}))
    assert said == ["task.start:started"]


def test_an_act_whose_receipt_says_started_is_no_unstarted_promise(store):
    """An act that only begins work lands with the verdict `done: started` and no `started` field (a task resumed, a
    task reopened): the reply «it is on its way, I will tell you» is no unstarted promise. A receipt whose verdict is
    anything else still blocks. Disarm: read only the `started` field → red."""
    said = _after_a_start(store, ToolResult("ok", data={"task": "#3", "resumed": True, "done": "started"}))
    assert said == ["task.start:started"]


def test_an_unverified_act_is_said_as_such(store):
    assert _after_a_start(store, ToolResult("ok", data={"task": "#3", "done": "unverifiable"})) == ["task.start:unverifiable"]


def test_an_act_that_landed_met_keeps_the_promise(store):
    """A notice set in this answer (`done: met`) is what «I'll tell you at eight» promises: nothing is left unstarted."""
    said = _after_a_start(store, ToolResult("ok", data={"widget": "w", "done": "met"}))
    assert said == ["task.start:met"]


@pytest.mark.parametrize("res", [ToolResult("refused", data={"reason": "w"}), ToolResult("unknown", data={"state": "claimed"}),
                                  ToolResult("unknown", data={"done": "met", "started": "w"})])
def test_a_start_that_did_not_land_still_blocks_the_promise(store, res):
    said = _after_a_start(store, res)
    assert said == ["task.start:unverifiable"]


def test_another_receipt_cannot_pay_for_a_missing_start(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met"})
    h.tools.answers["task.start"] = ToolResult("ok", data={"done": "started", "task": 7})
    rounds = [[ToolCall("a", "agenda_add", {"what": "w1"})], [reply("unbacked", later=True), Done()],
              [ToolCall("b", "task.start", {"request": "w2"})], [reply("backed"), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert [name for name, _, _ in h.tools.calls] == ["agenda_add", "task.start"]
    # Both receipts are available, but no link proves they cover every outstanding request.
    assert [o.text for o in h.mouth.orders] == ["agenda_add:met task.start:started"]


def test_a_handoff_does_not_close_the_turn_over_another_order(store):
    from conversation.ports import COVER
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["task.start"] = ToolResult("ok", data={"started": "w1", "task": 7, "says": COVER})
    rounds = [[ToolCall("a", "task.start", {"request": "w1"})], [reply("pending", later=True), Done()],
              [ToolCall("b", "task.start", {"request": "w2"})], [reply("started"), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert [args["request"] for _, args, _ in h.tools.calls] == ["w1", "w2"]


@pytest.mark.parametrize("status,expected", [("ok", "met"), ("unknown", "unverifiable")])
def test_a_repeated_promise_only_says_its_receipts_without_repeating_the_act(store, status, expected):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["agenda_add"] = ToolResult(status, data={"done": "met"})
    calls = [ToolCall(k, "agenda_add", {"what": "w1"}) for k in ("a", "b")]
    rounds = [[calls[0]], [reply("pending", later=True), Done()], [calls[1]], [reply("pending", later=True), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert [name for name, _, _ in h.tools.calls] == ["agenda_add"]
    assert len(h.model.calls) == 4
    assert [o.text for o in h.mouth.orders] == ["agenda_add:" + expected]


@pytest.mark.parametrize("status,expected", [("ok", "acted_already"), ("unknown", "acted_unconfirmed")])
def test_only_a_verified_receipt_can_say_already(store, monkeypatch, status, expected):
    from conversation.manager.failed import landed
    from nucleo import wording
    from nucleo.conversation_host.words import PackWords

    monkeypatch.setattr(wording, "word", lambda *args, **kwargs: kwargs["fallback"])
    monkeypatch.setattr(PackWords, "line", lambda self, key, near="": key)
    result = ToolResult(status, data={"outcome": "already", "done": "met"})
    h = Harness(store, grace=False)
    facts = landed(h.conv, [(ToolCall("a", "task.start", {}), result)])
    assert PackWords().acted(facts, rest="") == expected


def test_a_single_unnamed_receipt_cannot_confirm_the_entire_request(store, monkeypatch):
    from nucleo import wording
    from nucleo.conversation_host.words import PackWords

    monkeypatch.setattr(wording, "word", lambda *args, **kwargs: kwargs["fallback"])
    words = PackWords()
    request = "Pon un aviso y busca un vuelo"
    result = ToolResult("ok", data={"done": "met", "undo": True})
    expected = words.line("acted_unconfirmed", request).replace("{card}", words.line("acted_what", request))
    assert _after_a_start(store, result, words, request) == [expected]


@pytest.mark.parametrize("voice", [False, True])
def test_an_unknown_submission_stays_unconfirmed_if_repair_fails(store, voice):
    from conversation.config import Config

    h = Harness(store, grace=False, config=Config(verdicts=("met", "unverifiable")))
    h.conv.words = _Words()
    h.tools.answers["task.start"] = ToolResult("unknown", data={"done": "met"})

    def model(ids):
        if len(h.model.calls) == 1:
            return [ToolCall("a", "task.start", {"request": "w1"})]
        if len(h.model.calls) == 2:
            return [reply("pending", later=True), Done()]
        raise RuntimeError("repair unavailable")

    h.model.default = model
    if voice:
        h.utter([(["w1", "w2"], 0)])
    else:
        h.typed("w1 w2", 10)
    h.settle(2000)
    assert len(h.model.calls) >= 3
    if voice:
        assert any("task.start:unverifiable rest:partial" in row["text"] for row in h.owed.rows.values())
    else:
        assert [o.text for o in h.mouth.orders] == ["task.start:unverifiable"]


@pytest.mark.parametrize("rephrased", [False, True, "extra"])
@pytest.mark.parametrize("moved", [False, True])
def test_a_widget_name_cannot_disambiguate_two_orders_even_after_a_reread(store, monkeypatch, moved, rephrased):
    from conversation.ports import COVER
    from nucleo import wording
    from nucleo.conversation_host.words import PackWords
    from widgets import names

    monkeypatch.setattr(wording, "word", lambda *args, **kwargs: kwargs["fallback"])
    h = Harness(store)
    words = h.conv.words = PackWords()
    request = "Pon un aviso para hoy y otro para mañana y otro para el jueves"
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met", "undo": True})
    rounds = [[ToolCall(k, "agenda_add", {"widget": "agenda", "action": "add", "payload": {"what": k}})]
              for k in ("a", "b")[:2 if moved else 1]]
    count = len(rounds)
    extra = rounds.pop() if rephrased == "extra" else None
    rounds.append([reply("pending", later=True), Done()])
    if extra:
        rounds.append(extra)
    if rephrased:
        rounds.append([reply("all done"), Done()])
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    end = h.utter([(request.split(), 0)])
    h.at(end + 20).pump()
    assert len(h.tools.calls) == count and not [o for o in h.mouth.orders if o.origin != COVER]
    if moved:
        h.tools.now[h.tools.calls[-1][2]] = "unmet"
    h.settle()
    expected = words.line("acted_unconfirmed", request).replace("{card}", names.card_name("agenda"))
    assert [o.text for o in h.mouth.orders if o.origin != COVER] == [expected]
    if moved:
        assert any(p.get("moved") for _, _, p in h.tel.events if p.get("command") == "reread")


def _check_start(events, effect):
    # A different tool's success cannot establish that this task started.
    receipts = [(i, p) for i, (k, label, p) in enumerate(events)
                if k == "conv_effect" and label == "receipt" and p["refs"].get("effect") == effect]
    assert len(receipts) == 1
    index, receipt = receipts[0]
    assert receipt["done"] == "started" and receipt["status"] == "ok"
    assert any(k == "conv_close" and label == "answered" and p["refs"]["run"] == receipt["refs"]["run"]
               for k, label, p in events[index + 1:])


@pytest.mark.parametrize("variant", ["simple", "repeated", "combined"])
def test_spoken_request_opens_work_in_the_same_turn(tmp_path, monkeypatch, variant):
    """Opt-in diagnostic. Synthetic speech, live STT and voice model, in-memory effects. Not human acceptance."""
    import os
    if os.getenv("ZAELAR_PROMISE_AUDIO_PROBE") != "1":
        pytest.skip("requires a local Spanish voice, live STT and voice model")
    import asyncio
    from unittest.mock import patch
    import numpy as np
    from config import models
    from conversation.replay import Replay
    from conversation.testing.fakes import RecordingTools
    from tests.conversation.benchmarks import flashbrain_bench, flux_probe, stop_probe
    from tests.conversation.benchmarks.audio import flux, voices
    from tests.platform import sandbox_engine
    from widgets import store as widget_store

    monkeypatch.setenv("ZAELAR_LANGUAGE", "es")
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "probe.db"))
    monkeypatch.setattr(widget_store, "DATA_DIR", str(tmp_path))
    from nucleo.conversation_host import config
    from nucleo.conversation_host.model import FastModel
    wav, raw = tmp_path / "input.wav", tmp_path / "flux.jsonl"
    request = "Mándale un mensaje al contacto de prueba y dile que llego en diez minutos."
    # A restatement inside one utterance, not a second order to send it again.
    utterance = {"simple": request, "repeated": request + " Repito, " + request,
                 "combined": "Abre el panel de procesos y " + request.lower()}[variant]
    audio, _ = voices._say("Mónica", utterance)
    voices.write_wav(wav, np.pad(audio, (3200, 16000)))
    edges = flux.vad_edges(wav)
    assert edges
    with patch.dict(os.environ):
        stop_probe.lend_keys()
        seat = models.titular("voice_brain")
        assert os.getenv(seat["key_env"]), "voice model unavailable"
        asyncio.run(asyncio.wait_for(flux_probe.raw(wav, raw, key=flux_probe._key(
            sandbox_engine._main_checkout() / "credentials" / "zaelar.env"), cut_at_s=None, tail_s=3), 25))
        signals = flux.signals(flux.load_raw(raw), edges)
        _, catalog, prefix = flashbrain_bench._catalog_and_prefix()
        tools = RecordingTools(specs=catalog, answers={s.name: ToolResult("refused") for s in catalog})
        tools.answers["start_task"] = ToolResult("ok", data={"task": 1, "done": "started"})
        tools.answers["show_panel"] = ToolResult("ok", data={"done": "met"})
        rep = Replay(signals, config=config.build()[0], model=FastModel(spec=stop_probe.seat()),
                     tools=tools, prefix=prefix)
        rep.queue = list(signals)
        rep.run()
    events = rep.tel.events
    models_used = [(p.get("provider"), p.get("model")) for k, label, p in events
                   if k == "conv_run" and label == "model_done"]
    actions = [name for name, _, effect in tools.calls if effect]
    print("Synthetic voice diagnostic", models_used, actions,
          [(label, p.get("command"), p.get("later")) for k, label, p in events if k in ("conv_close", "conv_effect")
           or k == "conv_run" and label == "command"])
    assert set(models_used) == {(seat["provider"], seat["model"])}
    assert sorted(actions) == (["show_panel", "start_task"] if variant == "combined" else ["start_task"])
    effect = next(e for n, _, e in tools.calls if n == "start_task")
    _check_start(events, effect)
    # Disarm just the matching receipt, keeping the other action intact.
    with pytest.raises(AssertionError):
        _check_start([(k, label, p) for k, label, p in events
                      if not (k == "conv_effect" and label == "receipt" and p["refs"].get("effect") == effect)], effect)


@pytest.mark.parametrize("args", [{"work": "action"}, {"work": "action", "later": False}, {"work": "invalid"}, {}])
def test_an_action_report_needs_evidence_even_without_a_promise(store, args):
    from conversation.ports import Command
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.model.default = lambda ids: [Command("reply", {"text": "unsupported", **args}), Done()]
    h.typed("w1", 10)
    h.settle(2000)
    assert len(h.model.calls) == 2, "one repair round, then told once and ended (INI-103-T2)"
    assert not h.tools.calls
    assert "unsupported" not in [o.text for o in h.mouth.orders]
    assert "answered" not in [lab for lab, _ in h.closes()]


def test_an_action_report_with_no_act_gets_the_one_repair_round_and_then_acts(store):
    """INI-103-T2 — `work=action` with no act landed is a content error, not an end: the run takes the one repair
    round «no order» has, with its reason (`order.NO_ACT`), and the model then calls the act. Disarm (seen red): drop
    the `action_without_act` round in `order._command` → «I couldn't get that done» with nothing tried."""
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met"})
    rounds = [[reply("w_sent", work="action", later=False), Done()], [ToolCall("a", "agenda_add", {"what": "w1"})],
              [reply("w_sent", work="action", later=False), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 2)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert [c[0] for c in h.tools.calls] == ["agenda_add"], h.tools.calls
    assert [o.text for o in h.mouth.orders] == ["agenda_add:met"], [o.text for o in h.mouth.orders]
    assert any(p.get("command") == "action_without_act" for k, lab, p in h.tel.events if lab == "command")


def test_an_action_report_only_says_its_own_turn_receipts(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met"})
    rounds = [[ToolCall("a", "agenda_add", {"what": "w1"})], [reply("unrelated", work="action", later=False), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 1)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["agenda_add:met"]


def test_a_read_answer_is_conversation_and_does_not_repeat_the_read(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["search"] = ToolResult("ok", data={"result": "w9"})
    rounds = [[ToolCall("a", "search", {"q": "w1"})], [reply("w9", work="conversation"), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 1)]
    h.typed("w1", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["w9"]
    assert [name for name, _, _ in h.tools.calls] == ["search"]


def test_an_empty_reply_does_not_erase_a_declared_outstanding_action(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met"})
    rounds = [[ToolCall("a", "agenda_add", {"what": "w1"})], [reply("", later=True), Done()], [reply("both done"), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 2)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["agenda_add:met"]
    assert len(h.tools.calls) == 1


def test_a_mixed_turn_keeps_the_answer_and_speaks_the_change_from_the_receipt(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["search"] = ToolResult("ok", data={"result": "w9"})
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met"})
    rounds = [[ToolCall("a", "search", {"q": "w1"})], [ToolCall("b", "agenda_add", {"what": "w2"})],
              [reply("w9", work="mixed"), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 2)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["w9 agenda_add:met"]


@pytest.mark.parametrize("repair", ["mixed", "conversation", "call", "missing"])
def test_a_classification_repair_cannot_dispatch_an_action(store, repair):
    from conversation.ports import Command
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["search"] = ToolResult("ok", data={"result": "w9"})
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met"})
    if repair == "missing":
        bad = Command("reply", {"text": "unsupported"})
        rounds = [[ToolCall("a", "agenda_add", {"what": "w2"})], [bad, Done()], [bad, Done()]]
    else:
        last = ToolCall("b", "agenda_add", {"what": "w2"}) if repair == "call" else reply("w9", work=repair)
        rounds = [[ToolCall("a", "search", {"q": "w1"})], [reply("w9", work="mixed"), Done()], [last, Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 2)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert len(h.tools.calls) == 1 and len(h.model.calls) == 3
    assert [o.text for o in h.mouth.orders] == [{"missing": "agenda_add:met", "call": "w_lost"}.get(repair, "w9")]


@pytest.mark.parametrize("status,expected", [("ok", "met"), ("unknown", "unverifiable")])
def test_a_repair_after_a_change_cannot_repeat_or_hide_that_change(store, status, expected):
    from conversation.ports import Command
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["agenda_add"] = ToolResult(status, data={"done": "met"})
    rounds = [[ToolCall("a", "agenda_add", {"what": "w2"})], [Command("reply", {"text": "unsupported"}), Done()],
              [ToolCall("b", "agenda_add", {"what": "w2"}), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 2)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert len(h.tools.calls) == 1
    assert [o.text for o in h.mouth.orders] == [f"agenda_add:{expected}"]
    assert any(p.get("command") == "missing_work" and p.get("acted") == 1 for _, _, p in h.tel.events)


@pytest.mark.parametrize("kind", ["mixed", "action", "conversation"])
@pytest.mark.parametrize("act_class", ["go", "read"])
def test_a_verified_view_keeps_the_answer_once_without_rewording(store, kind, act_class):
    from conversation.ports import ACT_CLASS
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers["search"] = ToolResult("ok", data={"result": "w9"})
    h.tools.answers["agenda_add"] = ToolResult("ok", data={ACT_CLASS: act_class, "done": "met", "result": {"shown": "w8"}})
    rounds = [[ToolCall("a", "search", {"q": "w1"})], [ToolCall("b", "agenda_add", {"what": "w2"})]]
    if kind == "action":
        rounds.append([reply("w_status_only", work=kind), Done()])
    rounds.append([reply("w9 w8", work="conversation" if kind == "conversation" else "mixed"), Done()])
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["w9 w8"]
    assert [c[0] for c in h.tools.calls] == ["search", "agenda_add"]


@pytest.mark.parametrize("repair", ["call", "open", "missing", "later"])
def test_a_view_cannot_repeat_an_act_or_erase_an_outstanding_promise(store, repair):
    from conversation.ports import ACT_CLASS, GO
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    data = {ACT_CLASS: GO, "done": "met"}
    if repair != "open":
        data["result"] = {"shown": "w8"}
    h.tools.answers["agenda_add"] = ToolResult("ok", data=None if repair == "missing" else data)
    rounds = [[ToolCall("a", "agenda_add", {"what": "w2"})],
              [reply("w_status", work="action", later=repair == "later"), Done()],
              [ToolCall("b", "agenda_add", {"what": "w3"}) if repair == "call" else reply("w8", work="mixed"), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 2)]
    h.typed("w1", 10)
    h.settle(2000)
    assert len(h.tools.calls) == 1
    assert len(h.model.calls) == (3 if repair in ("call", "later") else 2)
    assert [o.text for o in h.mouth.orders] == ["agenda_add:" + ("unknown" if repair == "missing" else "met")]


def test_a_verified_view_does_not_replace_a_write_receipt(store):
    from dataclasses import replace
    from conversation.ports import ACT_CLASS, ADD, GO
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.specs.append(replace(next(s for s in h.tools.specs if s.name == "agenda_add"), name="view", act="a5.go"))
    h.tools.answers["view"] = ToolResult("ok", data={ACT_CLASS: GO, "done": "met", "result": {"shown": "w8"}})
    h.tools.answers["agenda_add"] = ToolResult("ok", data={ACT_CLASS: ADD, "done": "met"})
    rounds = [[ToolCall("a", "view", {"what": "w2"})], [ToolCall("b", "agenda_add", {"title": "w4"})],
              [reply("w8", work="mixed"), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 2)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    assert [o.text for o in h.mouth.orders] == ["w8 view:met agenda_add:met"]


@pytest.mark.parametrize("work", ["action", "mixed", "conversation"])
@pytest.mark.parametrize("missing", [False, True, "true"])
def test_an_action_repair_requires_a_typed_prerequisite_to_ask(store, work, missing):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    rounds = [[reply("w8", later=True, work=work), Done()],
              [reply("w9", work="conversation", needs_input=missing), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, 1)]
    h.typed("w1", 10)
    h.settle(2000)
    assert len(h.model.calls) == 2 and not h.tools.calls
    assert [o.text for o in h.mouth.orders] == ["w9" if missing is True else "w_lost"]
    assert ("answered" in [lab for lab, _ in h.closes()]) == (missing is True)


@pytest.mark.parametrize("kind", ["read", "read_silent", "read_then_stop", "prior_read", "failed_read", "prior_refused", "landed", "refused", "offer", "report", "stop", "late_stop"])
def test_a_promise_repair_uses_the_turn_outcome(store, kind):
    from conversation.ports import Command
    from tests.conversation.unit.test_his_stop_ends_what_runs_and_one_that_ends_nothing_goes_back import _Stops
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.conv.stops = _Stops(1)
    h.conv.words.line = lambda key, near="": {"acted_not_done": "w_partial", "op_failed": "w_lost"}.get(key, "")
    h.tools.answers["search"] = ToolResult("ok", data={"result": "w9"})
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"done": "met"})
    rounds = [[reply("w8", later=True, work="mixed" if "read" in kind else "action"), Done()]]
    if "read" in kind:
        if kind == "failed_read":
            h.tools.answers["search"] = ToolResult("failed")
        rounds.insert(0 if kind == "prior_read" else 1, [ToolCall("a", "search", {"q": "w1"})])
    if kind == "landed":
        rounds.append([ToolCall("a", "agenda_add", {"what": "w1"})])
    if kind in ("refused", "prior_refused"):
        rounds.insert(0 if kind == "prior_refused" else 1, [ToolCall("a", "unavailable", {})])
    if kind == "stop":
        rounds.insert(0, [Command("stop_media", {}), Done()])
    if kind in ("late_stop", "read_then_stop"):
        rounds.append([Command("stop_media", {}), Done()])
    if kind in ("read_silent", "read_then_stop"):
        rounds.append([Command("no_reply", {"reason": "w0", "not_his": True}), Done()])
    rounds.append([reply("w9", work="action" if kind == "report" else "conversation",
                         needs_input=kind == "offer", offers=kind == "offer"), Done()])
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1", 10)
    h.settle(2000)
    expected = {"prior_refused": "w_lost", "read": "w9 w_partial", "landed": "agenda_add:met", "offer": "w_lost", "report": "w_lost", "late_stop": "w_lost"}
    if kind == "stop":  # A first stop with nothing else ends the run before the promise.
        assert len(h.model.calls) == 1 and not h.mouth.orders
    else:
        assert [o.text for o in h.mouth.orders] == [expected.get(kind, "w_lost" if "read" in kind else "w9")]
    assert len(h.tools.calls) == int("read" in kind or kind == "landed")
    assert h.conv.stops.calls == (["media"] if kind == "stop" else [])
    if kind in ("report", "late_stop", "read_silent", "read_then_stop"):
        assert any(p.get("reason") == ("unverified_action" if kind == "report" else "promise_unstarted")
                   for k, label, p in h.tel.events if k == "conv_run" and label == "ended")
