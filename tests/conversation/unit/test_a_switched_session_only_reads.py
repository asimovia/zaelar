"""A switched session only reads (node 13.41, v3.1 B4).

The catalogue is five reads — the world (search), a widget, his memory, the agent itself, the catalogue — and every
class is DERIVED: a tool with a type of the event vocabulary is that type's (leaving, or a local write), one with no
type is a read only when all it declares is reading. The search door gets the model's proposal and no judge, so the
turn's classifier is never asked; recall leaves no reinforcement; a door that fails is a `failed` result the model
sees; a call to anything else is refused by the gateway. Each result carries one text evidence with its figures. Which provider answered — after a relay too — reaches the
run's `model_done`.
"""
from __future__ import annotations

import asyncio

from conversation.ports import Done, ToolResult
from conversation.types import EffectClass
from nucleo.conversation_host import tools_read
from nucleo.conversation_host.model import DONE_KEYS, FastModel
from search.result import SearchResult, Source


def _call(tools, name, args):
    return asyncio.run(tools.call(name, args, effect_id=None, idempotency_key=None, deadline_mono_ms=10 ** 12))


def test_the_catalogue_is_six_reads_and_every_class_is_derived():
    cat = tools_read.catalog()
    assert [t.name for t in cat] == ["web_search", "read_widget", "read_state", "recall", "about_self", "find_tool"]
    assert all(t.effect_class is EffectClass.READ for t in cat)
    assert {t.name for t in cat if t.core} == {"web_search", "find_tool"}
    assert tools_read.derive("messaging.send_new", True) is EffectClass.LEAVES      # a declared leaving type
    assert tools_read.derive("", False) is EffectClass.WRITE                        # declares more than reading


def test_a_question_about_itself_reads_its_card_and_its_live_facts(monkeypatch):
    """«Which version are you?» (2026-12-03: answered from his memory and the web). The read gives the entry's card in
    his language and the live facts it names, the build among them; the topic is a closed enum of the catalogue.
    Disarm: return `{"entry": e}` from `_about` → red."""
    from nucleo.self import about, snapshot
    monkeypatch.setattr(snapshot, "build", lambda: "199")
    monkeypatch.setattr(snapshot, "host", lambda: {"kind": "hosted"})
    got = _call(tools_read.ReadTools(), "about_self", {"topic": "where_it_lives"})
    assert got.status == "ok" and got.data["live"] == {"host": {"kind": "hosted"}, "build": "199"}
    assert got.data["card"]["what"] and 199 in got.evidence[0].numbers
    for topic in ("overview", "not_a_topic"):       # the entry any question about itself falls on carries it too
        assert _call(tools_read.ReadTools(), "about_self", {"topic": topic}).data["live"]["build"] == "199"
    [spec] = [t for t in tools_read.catalog() if t.name == "about_self"]
    assert spec.schema["properties"]["topic"]["enum"] == about.topics() and "your version" in spec.about


def test_the_search_door_gets_the_proposal_and_no_judge():
    seen = {}

    def find(q, **kw):
        seen.update(q=q, **kw)
        r = SearchResult(query=q, route="inline_fact", answer="w1 22,5")
        r.sources = [Source(name="p1", url="https://a.example/1")]
        return r

    got = _call(tools_read.ReadTools(find=find), "web_search", {"query": "w0"})
    assert seen["judge"] is None and seen["proposal"] == "web_search" and seen["q"] == "w0"
    assert got.status == "ok" and got.data["answer"] == "w1 22,5"
    [ev] = got.evidence                                                     # one text evidence, with its figures
    assert ev.source == "search:https://a.example/1" and ev.value is None and 22.5 in ev.numbers


def test_recall_leaves_no_reinforcement(monkeypatch):
    from memory import api as memory
    seen = {}

    def query(q, **kw):
        seen.update(kw)
        return {"memories": [{"id": 7, "text": "w2"}]}

    monkeypatch.setattr(memory, "query", query)
    got = _call(tools_read.ReadTools(), "recall", {"query": "w0"})
    assert seen.get("reinforce_used") is False and got.data["lines"][0]["text"] == "w2"     # through the one door


def test_a_door_that_fails_is_a_result_and_an_unknown_name_is_rejected():
    def find(q, **kw):
        raise RuntimeError("w3")
    got = _call(tools_read.ReadTools(find=find), "web_search", {"query": "w0"})
    assert got.status == "failed" and "w3" in got.data["error"]
    assert _call(tools_read.ReadTools(), "send_message", {}).status == "rejected"


def test_through_the_manager_a_write_is_refused_by_the_gateway(store):
    from conversation.ports import Done as D, ToolCall
    from tests.conversation.unit.convkit import Harness
    from conversation.testing.scripted_model import reply
    h = Harness(store, grace=False)
    h.conv.tools = tools_read.ReadTools(find=lambda q, **kw: SearchResult(query=q))
    h.conv.gw.specs = lambda: {t.name: t for t in tools_read.catalog()}
    h.model.default = lambda ids: [ToolCall("c", "send_message", {"to": "w4"}), D()] \
        if len(h.model.calls) == 1 else [reply("w5"), D()]
    h.typed("w0", 100)
    h.at(1000).pump()
    refused = [p for k, lab, p in h.tel.events if k == "conv_effect" and lab == "refused"]
    assert refused and refused[0]["reason"] == "unknown_tool"


class _Relayed:
    async def stream(self, msgs, *, spec, tools, on_tool_call, metrics, role, **kw):
        metrics.update(model="m_standin", provider="p2", relayed_from="m_main", relayed_to="m_standin")
        on_tool_call("reply", {"text": "w6"})
        if False:
            yield ""


def test_which_provider_answered_reaches_the_runs_model_done(store):
    from tests.conversation.unit.convkit import Harness
    h = Harness(store, grace=False)
    h.conv.model = FastModel(_Relayed(), spec="s")
    h.typed("w0", 100)
    h.at(1000).pump()
    done = [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "model_done"]
    assert done and done[0]["usage"]["relayed_from"] == "m_main" and done[0]["usage"]["provider"] == "p2"
    assert {"model", "provider", "relayed_from", "relayed_to"} <= set(DONE_KEYS)


def test_read_widget_reads_the_widget_its_name_or_alias_declares(monkeypatch):
    """A widget is named however he named it, in any language: its manifest's names and aliases resolve it
    (`widget_read.resolve`), and a name nothing declares is a failed read naming what there is — never a guess."""
    from widgets import read as widget_read
    from widgets import runtime
    monkeypatch.setattr(runtime, "get", lambda wid: {"id": wid} if wid == "w_cal" else None)
    monkeypatch.setattr(runtime, "identify_named", lambda q, **kw: "w_cal" if q == "w_alias" else None)
    monkeypatch.setattr(runtime, "catalog", lambda: [{"id": "w_cal"}])
    monkeypatch.setattr(widget_read, "lookup", lambda wid, q: f"{wid} answers {q}")
    monkeypatch.setattr(widget_read, "read", lambda wid, **k: "w_holds")
    monkeypatch.setattr(runtime, "get", lambda wid: {"id": wid, "actions": {"w_add": {"direct": True, "payload": {"w_when": "x"}},
                                                                "w_more": {"direct": True, "on": ["w_list"]}}}
                        if wid == "w_cal" else None)
    got = _call(tools_read.ReadTools(), "read_widget", {"widget": "w_alias", "question": "w_q"})
    assert got.status == "ok" and got.data["widget"] == "w_cal" and got.data["text"] == "w_cal answers w_q"
    assert got.data["actions"] == {"any": ["w_add"], "w_list": ["w_more"]}               # all of them, by screen
    assert got.data["fields"] == "w_add: w_when"                                       # its actions come with the read
    missing = _call(tools_read.ReadTools(), "read_widget", {"widget": "w_nothing", "question": "w_q"})
    assert missing.status == "failed" and missing.data["widgets"] == ["w_cal"]


def test_his_state_by_topic_is_read_when_asked_and_only_the_declared_topics(monkeypatch):
    """What is not in every run — the connectors, what was done, the browser, every open widget — is a read by a topic
    `declared.json` declares, each with its reader; a topic nothing declares fails naming the ones there are."""
    from nucleo.conversation_host import memory_read
    from nucleo.conversation_host.declared import declared
    assert sorted(memory_read.TOPICS) == sorted(declared()["state_topics"])     # one reader per declared topic
    monkeypatch.setitem(memory_read.TOPICS, "connectors", lambda: "w_telegram connected")
    got = _call(tools_read.ReadTools(), "read_state", {"topic": "connectors"})
    assert got.status == "ok" and got.data == {"topic": "connectors", "text": "w_telegram connected"}
    other = _call(tools_read.ReadTools(), "read_state", {"topic": "w_weather"})
    assert other.status == "failed" and other.data["topics"] == declared()["state_topics"]
