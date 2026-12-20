"""V2-979 shadow contracts, with a stalled judge and a different actual destination."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from conversation.manager import before_model
from conversation.ports import PromptParts, ToolCall, ToolSpec
from conversation.types import EffectClass
from nucleo.conversation_host import model, routing
from tests.conversation.benchmarks.open_question import bench, score


@pytest.mark.parametrize("bound,act,value", [(None, None, "changes"), ("a", None, "gives"),
                                             ("a", "send", "yes"), ("a", "send", "option"),
                                             ("a", "send", "no"), ("a", "send", "invalid")])
def test_shadow_does_not_decide(monkeypatch, bound, act, value):
    state = {"iv": "i", "words": "original words", "run": "r", "calls": {}}
    seen, logs = [], []
    monkeypatch.setattr(routing, "binding", lambda s: bound)
    monkeypatch.setattr(model, "_question", lambda key: ("original question", act))
    monkeypatch.setattr("voice.observer.emit", lambda kind, label, extra, **kw: logs.append(extra))

    async def run():
        release = asyncio.Event()

        class Client:
            async def stream(self, messages, *, tools, on_tool_call, **kw):
                schema = tools[0]["function"]["parameters"]
                assert "reading" in schema["required"]
                assert "original question" not in str(schema)
                on_tool_call("task_say", {"task": "#2", "reading": value, "reads": "changes"})
                yield ""

            async def complete(self, messages, *, spec, **kw):
                assert kw == {"max_tokens": 8, "no_thinking": True}
                seen.append((spec, json.loads(messages[-1]["content"])))
                await release.wait()
                return "veto"

        before_model.observation.set(state)
        port = model.FastModel(client=Client(), spec="from-map")
        tool = ToolSpec("task_say", {"properties": {}}, effect_class=EffectClass.WRITE)
        events = [e async for e in port.stream(PromptParts("p", "", (), "words"), [tool], run_id="r", model_id="")]
        call, = [e for e in events if isinstance(e, ToolCall)]
        assert call.args == {"task": "#2", "reads": "changes"}
        state["calls"].pop(call.call_id)("ok", [("b", "delivered")], True)
        if act:
            await asyncio.sleep(0)
            assert not logs
            release.set()
            await asyncio.gather(*model._judges)
            await asyncio.sleep(0)
        assert not model._judges

    asyncio.run(asyncio.wait_for(run(), 2))
    assert seen == ([("from-map", {"question": "original question", "words": "original words", "act": act})] if act else [])
    row, = logs
    assert row["bound"] == bound and row["actual"] == "b" and row["cut"]
    assert row["reading"] == ("not_an_answer" if value == "invalid" else value)
    assert row["judge"] == ("veto" if act else "n/a") and "original" not in str(row)


def test_literal_trace_is_about_the_row_that_consumed(monkeypatch):
    from nucleo.circuit import asker
    from nucleo.request import consent_ask
    from nucleo.switchboard import act
    rows = []
    monkeypatch.setattr(routing, "_heard_last", lambda: {"ask_id": "last", "key": "task"})
    monkeypatch.setattr(asker, "artefact", lambda key: {"retained": {"resumes": True}})
    monkeypatch.setattr(consent_ask, "declared_answer", lambda *a: "yes")
    monkeypatch.setattr(act, "deliver", lambda *a, **k: True)
    monkeypatch.setattr("nucleo.circuit.asked_last.bound", lambda iv: {"ask_id": "first"})
    monkeypatch.setattr("voice.observer.emit", lambda kind, label, extra, **kw: rows.append(extra))
    token = before_model.observation.set({"iv": "entry", "run": "r"})
    try:
        assert routing.answered("words") == ""
    finally:
        before_model.observation.reset(token)
    row, = rows
    assert (row["actual"], row["bound"], row["reading"], row["judge"]) == ("last", "first", "n/a", "n/a")


@pytest.mark.parametrize("reading,judge,cut,agree,error", [
    ("yes", "clear", False, True, True), ("yes", "veto", False, False, False),
    ("yes", "veto", True, True, False), ("option", "veto", False, True, False)])
def test_oracle_uses_the_entry_not_the_delayed_verdict(reading, judge, cut, agree, error):
    events = [{"kind": "ask", "ask_id": "a", "t_ms": 1000},
              {"kind": "conv_inbox", "label": "accepted", "refs": {"iv": "i"}, "t_ms": 2100},
              {"kind": "task", "label": "answer_shadow", "iv": "i", "bound": "a", "actual": "b",
               "reading": reading, "judge": judge, "cut": cut, "t_ms": 4000}]
    row, = score.shadow({"events": events, "steps": [{"start": 2, "in": {"approve": 0}},
                                                     {"start": 3, "in": {"approve": 1}}]})
    assert row["mismatch"] and row["agreement"] == agree and row["shared_error"] == error


def test_button_reports_the_http_receipt():
    lab = SimpleNamespace(eng=SimpleNamespace(post=lambda *a: (409, {"ok": False})))
    row = bench._tap(lab, [{"kind": "ask", "task_id": "t", "ask_id": "q"}])
    assert row["actual"] == "q" and row["http"] == 409 and row["outcome"] is False


def test_a_failed_judge_never_grants_or_raises():
    async def fail(*a, **k):
        raise TimeoutError
    verdict, ms = asyncio.run(model._veto(SimpleNamespace(complete=fail), "from-map", "question", "words", "act"))
    assert verdict == "unknown" and ms >= 0


def test_manager_correlates_a_real_tool_receipt_and_discards_the_reading(monkeypatch):
    from conversation.store.memory import MemoryStore
    from tests.conversation.unit.convkit import Harness
    from conversation.testing.scripted_model import reply
    from conversation.ports import Done

    store = MemoryStore()
    try:
        h = Harness(store, grace=False)
        observations = []
        def script(ids):
            state = before_model.observation.get()
            state["assessments"] = {"call": ("a", "generation", "no", None)}
            state["calls"]["call"] = lambda status, rows, cut: observations.append((state["iv"], rows, status))
            return [ToolCall("call", "agenda_add", {"what": "w"}), reply("done"), Done()]
        h.model.default = script
        proofs = []
        def capture(name):
            proofs.append(before_model.answer.get())
            before_model.receipts.get().append(("a", "yes"))
        h.tools.before = capture
        h.typed("words", 0)
        h.settle(3000)
        assert observations == [("iv_000001", [("a", "yes")], "ok")]
        assert proofs == [before_model.Answer("a", "generation", "words", "no", "n/a")]
        assert before_model.answer.get() is None
        assert before_model.observation.get() is None
    finally:
        store.close()


def test_only_the_bound_held_consent_goes_to_the_judge(monkeypatch):
    from nucleo.circuit import asker
    from nucleo.cli import worker_api_asks
    monkeypatch.setattr(worker_api_asks, "open_asks", lambda: [{"ask_id": "a", "task_id": "row"}])
    art = {"ask_id": "a", "consent": "ask_fact", "question": "q", "retained": {"action": "send", "payload": "private"}}
    monkeypatch.setattr(asker, "artefact", lambda uid: art)
    assert model._question("a") == ("q", None)
    art["consent"] = "ask_consent"
    assert model._question("a") == ("q", "send")
    art["ask_id"] = "changed"
    assert model._question("a") == ("", None)


def test_an_actual_delivery_has_its_own_receipt(monkeypatch):
    from nucleo.conversation_host import acts_tasks
    from nucleo.circuit import asker
    from nucleo.switchboard import act, board
    from nucleo.request import consent_ask
    monkeypatch.setattr(acts_tasks, "numbered", lambda _: None)
    monkeypatch.setattr(board, "open_processes", lambda: [{"key": "row", "ask_id": "actual", "question": "q"}])
    monkeypatch.setattr(asker, "artefact", lambda _: {})
    monkeypatch.setattr(consent_ask, "interpreted", lambda *a: "yes")
    monkeypatch.setattr(consent_ask, "vouched_taken", lambda *a: None)
    monkeypatch.setattr(act, "deliver", lambda *a, **k: True)
    rows = []
    token = before_model.receipts.set(rows)
    try:
        assert acts_tasks.run("say", {"task": "row"}).status == "ok"
        assert rows == [("actual", "yes")]
    finally:
        before_model.receipts.reset(token)

@pytest.mark.parametrize("alerted", [False, True])
def test_constant_schema_and_missing_reading_do_not_retry_or_change_the_call(monkeypatch, alerted):
    from conversation.ports import Done

    catalog = [ToolSpec("task_say", {"properties": {"task": {"type": "string"}}, "required": ["task"]},
                        effect_class=EffectClass.WRITE)]
    original = {"task": "#1", "reads": "answers", **({"input_complete": True} if alerted else {})}
    expected = model.tools_for(catalog, alerted)[0]
    assert "reading" in expected["function"]["parameters"]["required"]
    assert catalog[0].schema["required"] == ["task"]
    calls, rows = [], []
    monkeypatch.setattr("voice.observer.emit", lambda kind, label, extra, **kw: rows.append(extra))
    monkeypatch.setattr(routing, "binding", lambda state: state["iv"])
    monkeypatch.setattr(model, "_question", lambda key: ("private " + key, None))

    class Client:
        async def stream(self, messages, *, tools, on_tool_call, **kw):
            calls.append(tools[0])
            on_tool_call("task_say", dict(original))
            yield ""

    async def run():
        port = model.FastModel(client=Client(), spec="from-map")
        for iv in ("first", "second", None):
            state = {"iv": iv, "words": "w", "run": "r", "calls": {}}
            token = before_model.observation.set(state)
            try:
                prompt = PromptParts("p", "", (), "w", alerted=alerted)
                done, call = [e async for e in port.stream(prompt, catalog, run_id="r", model_id="")]
                assert isinstance(done, Done) and isinstance(call, ToolCall)
                assert call.name == "task_say" and call.args == original
                state["calls"].pop(call.call_id)("ok", [], False)
            finally:
                before_model.observation.reset(token)

    asyncio.run(run())
    assert calls == [expected] * 3 and "private" not in str(calls)
    assert [row["reading"] for row in rows] == ["not_an_answer"] * 3
