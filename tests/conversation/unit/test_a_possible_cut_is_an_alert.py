"""A transport alert carries no verdict about the thought (13.4)."""
import pytest

from conversation.ear import signals as S
from conversation.gateway import seal
from conversation.ports import Command, Done, ToolCall
from conversation.testing.scripted_model import reply
from nucleo.conversation_host import model, routing
from tests.conversation.unit.convkit import ACCT, Harness


def _alert(h, words, gap=True):
    h.hear(S.VadEdge("d1", "rise", 10))
    if words:
        spans = h.words(words, 10)
        h.hear(S.WordSpan("d1", 1, 1, False, spans, (10, spans[-1][2])))
    if gap:
        h.hear(S.LinkGap("d1", 4000))
    else:
        h.hear(S.Watermark("d1", 800), S.VadEdge("d1", "fall", 800))
    h.settle(15000)


@pytest.mark.parametrize("gap", [True, False])
def test_model_reads_a_whole_thought_and_its_act_seals_the_capture(store, gap):
    h = Harness(store, grace=False)
    h.model.default = lambda ids: [ToolCall("c", "agenda_add", {"what": "w3", "input_complete": True}),
                                  reply("w_done", complete=True), Done()]
    _alert(h, ["w1", "w2"], gap)
    prompt = h.model.calls[0].prompt
    assert prompt.alerted and ("possible cut (link_gap)" if gap else "possible cut (stalled)") in prompt.input
    assert "w1 w2" in prompt.input
    assert [(n, a) for n, a, eid in h.tools.calls if eid] == [("agenda_add", {"what": "w3"})]
    iv = store.snapshot(ACCT).get(seal.T, "iv_000001")
    assert iv["phase"] == "sealed" and iv["reviewed"]
    assert [o.text for o in h.mouth.orders] == ["w_done"]
    h.typed("w4", 16000)
    h.settle(20000)
    assert "VOICE LOST" not in h.model.calls[-1].prompt.state


@pytest.mark.parametrize("verdict", [{}, {"input_complete": False}, {"input_complete": "true"}])
def test_an_unconfirmed_answer_never_takes_a_shortcut_or_an_effect(store, monkeypatch, verdict):
    h = Harness(store, grace=False)
    fast = []
    monkeypatch.setattr(routing, "answered", lambda text: fast.append(text) or "w_wrong")
    monkeypatch.setattr(routing, "_last", {})
    h.conv.route = routing.HostRoute()
    h.model.default = lambda ids: [ToolCall("c", "delete_all", verdict),
                                  ToolCall("d", "delete_all", {"input_complete": True}),
                                  reply("w_missing", complete=False), Done()]
    _alert(h, ["yes"])
    assert routing.said() == "yes" and not fast and not h.tools.calls
    assert [o.text for o in h.mouth.orders] == ["w_missing"]
    assert [p["reason"] for k, lab, p in h.tel.events if k == "conv_effect" and lab == "refused"] == ["unsealed"] * 2
    assert store.snapshot(ACCT).get(seal.T, "iv_000001")["phase"] != "sealed"


def test_no_words_cannot_be_approved(store):
    h = Harness(store, grace=False)
    h.model.default = lambda ids: [ToolCall("c", "delete_all", {"input_complete": True}),
                                  reply("w_missing", complete=False), Done()]
    _alert(h, [])
    assert "No words received." in h.model.calls[0].prompt.input and "«»" not in h.model.calls[0].prompt.input
    assert not h.tools.calls and [o.text for o in h.mouth.orders] == ["w_missing"]


def test_a_missing_end_is_the_models_question(store):
    h = Harness(store, grace=False)
    h.model.script["iv_000001"] = [[Command("no_reply", {"complete": False})], [reply("w_ask", complete=False)]]
    _alert(h, ["w1"])
    assert not h.tools.calls and [o.text for o in h.mouth.orders] == ["w_ask"]


def test_only_alerted_effects_need_the_reading(store):
    tools = Harness(store, grace=False).tools.catalog()
    def schemas(alerted):
        return {f["function"]["name"]: f["function"]["parameters"] for f in model.tools_for(tools, alerted)}
    ordinary, alert = schemas(False), schemas(True)
    assert "input_complete" not in ordinary["agenda_add"].get("properties", {})
    assert "input_complete" in alert["agenda_add"]["required"]
    assert "complete" in alert["reply"]["required"] and alert["search"] == ordinary["search"]


@pytest.mark.parametrize("words", [[], ["w_fragment"]])
@pytest.mark.parametrize("verdict", [{}, {"input_complete": False}, {"input_complete": True}])
@pytest.mark.parametrize("voice", [True, False])
def test_an_earlier_loss_neither_blocks_nor_lends_words_to_a_whole_order(store, words, verdict, voice):
    h = Harness(store, grace=False)
    h.live = False
    h.model.default = lambda ids: [ToolCall("c", "agenda_add", {"what": "w3", **verdict}),
                                   reply("w_done", complete=False), Done()]
    h.hear(S.VadEdge("d1", "rise", 10))
    if words:
        spans = h.words(words, 10)
        h.hear(S.WordSpan("d1", 1, 1, False, spans, (10, spans[-1][2])))
    h.hear(S.LinkGap("d1", 4000))
    if voice:
        h.utter([(["w_whole"], 0)], ep="d2", at=4100)
    else:
        h.typed("w_whole", 4100)
    h.live = True
    h.settle(15000)
    prompt = h.model.calls[0].prompt
    assert prompt.alerted and "w_whole" in prompt.input
    assert [(name, args) for name, args, eid in h.tools.calls if eid] == [("agenda_add", {"what": "w3"})]
    iv = store.snapshot(ACCT).get(seal.T, "iv_000001")
    assert (iv["phase"] == "sealed") == bool(words and verdict.get("input_complete"))


def test_a_wordless_loss_does_not_replace_the_latest_words(store):
    h = Harness(store, grace=False)
    h.live = False
    h.model.default = lambda ids: [ToolCall("c", "agenda_add", {"what": "w3"}),
                                   reply("w_done", complete=True), Done()]
    h.typed("w_whole", 10)
    h.hear(S.VadEdge("d1", "rise", 20), S.LinkGap("d1", 4100))
    h.live = True
    h.settle(15000)
    prompt = h.model.calls[0].prompt
    assert prompt.alerted and "w_whole" in prompt.input
    assert [(name, args) for name, args, eid in h.tools.calls if eid] == [("agenda_add", {"what": "w3"})]
    snap = store.snapshot(ACCT)
    lost, = (r["env"]["body"]["intervention_id"] for _, r in snap.scan("inbox") if r["kind"] == "user.utterance")
    assert snap.get(seal.T, lost)["phase"] != "sealed"
