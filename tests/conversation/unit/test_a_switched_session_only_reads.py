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

import pytest

from conversation.ports import Done, ToolCall, ToolResult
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


def test_the_widget_guides_reach_the_answer_in_both_languages(monkeypatch):
    from i18n import langs, packs
    for code in packs.PRESET:
        monkeypatch.setattr(langs, "current_language", lambda: langs.LANGUAGES[code])
        for topic in ("cycling", "stories"):
            reply = _call(tools_read.ReadTools(), "about_self", {"topic": topic})
            assert reply.status == "ok"
            assert reply.data["topic"] == topic
            assert reply.data["card"] == packs.preset("self", code)["topics"][topic]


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


def test_offer_proof_is_scoped_to_the_presented_candidate(monkeypatch, store):
    from conversation.manager import claims
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    from search.result import Candidate
    from voice import observer

    traces = []
    monkeypatch.setattr(observer, "emit", lambda *a, **k: traces.append((a, k)))
    rows = [Candidate("A", "https://shop.example/private", price="400 EUR"),
            Candidate("B", "https://shop.example/private", price="510 EUR")]
    tools = tools_read.ReadTools(find=lambda *a, **k: SearchResult("private", answer="400 and 510", candidates=rows))
    result = _call(tools, "web_search", {"query": "private"})
    assert len(result.evidence) == 2
    a, b = result.evidence
    proof = {e.id: type(e).from_json(e.to_json()) for e in result.evidence}
    fact = {"candidate_id": b.candidate_id, "set_id": b.set_id, "entity": "B", "metric": "price", "period": b.period, "unit": "EUR", "value": 510, "evidence_id": b.id}
    assert b.period and b.source == "search:https://shop.example/private"
    assert not claims.check([claims.Claim.from_args(fact)], proof)
    for wrong in ({"evidence_id": a.id, "value": 400}, {"value": 400}, {"value": 509}, {"unit": "USD"}, {"period": "old"}):
        assert claims.check([claims.Claim.from_args({**fact, **wrong})], proof)
    rows.reverse()
    _call(tools, "web_search", {"query": "next"})
    selected = result.data["candidates"][1]["candidate_id"]
    assert _call(tools, "web_search", {"candidate_id": selected}).data["candidates"][0]["title"] == "B"
    assert traces and "private" not in repr(traces)
    h = Harness(store, shadow=True)
    h.tools.answers["search"] = result
    plan = [[ToolCall("c1", "search", {"query": "q"}), Done()],
            [reply("wrong", [{**fact, "value": 400}]), Done()], [reply("corrected", [fact]), Done()]]
    h.model.default = lambda ids: plan.pop(0)
    h.typed("q", 1)
    h.at(1000).pump()
    assert [o.text for o in h.mouth.orders] == [f"B · 510 EUR · {b.period}"]


@pytest.mark.parametrize("drop", [True, False])
def test_offer_proof_cannot_be_dropped_or_relabelled_in_repair(store, monkeypatch, drop):
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    from search.result import Candidate
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    got = _call(tools_read.ReadTools(find=lambda *a, **k: SearchResult("q", candidates=[
        Candidate("A", price="400 EUR"), Candidate("B", price="510 EUR")])), "web_search", {"query": "q"})
    a, b = [row["fact"] for row in got.data["candidates"]]
    h = Harness(store, shadow=True)
    h.tools.answers["search"] = got
    plan = [[ToolCall("c1", "search", {}), Done()]]
    if drop:
        plan.extend([[reply("B 400 EUR", [{**b, "value": 400}]), Done()], [reply("B 400 EUR"), Done()]])
    else:
        plan.append([reply("B 400 EUR", [a]), Done()])
    h.model.default = lambda ids: plan.pop(0)
    h.typed("q", 1)
    h.at(1000).pump()
    assert [o.text for o in h.mouth.orders] == ([] if drop else [f"A · 400 EUR · {a['period']}"])


def test_offer_proof_same_name_versions_and_non_price_facts(monkeypatch):
    from conversation.manager import claims
    from search.result import Candidate
    trace = []
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: trace.append(k["extra"]))
    rows = [Candidate("Same", price="400 EUR"), Candidate("Same", price="510 EUR")]
    tools = tools_read.ReadTools(find=lambda *a, **k: SearchResult("q", candidates=rows))
    first = _call(tools, "web_search", {"query": "q"})
    second = _call(tools, "web_search", {"query": "q"})
    a, b = [r["fact"] for r in first.data["candidates"]]
    proof = {e.id: e for e in (*first.evidence, *second.evidence)}
    for wrong in ({**a, "candidate_id": b["candidate_id"]}, {**a, "set_id": second.data["set_id"]},
                  {**b, "derived": True, "metric": "Price", "evidence_id": a["evidence_id"],
                   "op": "sum", "operands": [400], "value": 400}):
        assert claims.check([claims.Claim.from_args(wrong)], proof)
    for row in (a, b):
        _call(tools, "web_search", {"candidate_id": row["candidate_id"]})
    assert len({t["event_id"] for t in trace}) == 4
    assert trace[2]["cause_id"] == trace[3]["cause_id"] == trace[0]["event_id"]
    assert trace[2]["candidate_id"] != trace[3]["candidate_id"]
    rows[:] = [Candidate("Shop", rating="4.7", phone="600 00 00 01", subtitle="18 units")]
    got = _call(tools, "web_search", {"query": "q"})
    assert any("600000001" in e.identifiers for e in got.evidence)
    assert {4.7, 18} <= {n for e in got.evidence for n in e.numbers}


def test_offer_proof_does_not_replace_a_rating_with_a_price(store, monkeypatch):
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    from search.result import Candidate
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    got = _call(tools_read.ReadTools(find=lambda *a, **k: SearchResult("q", candidates=[
        Candidate("Store", rating="4.7", phone="600 00 00 01", price="400 EUR")])), "web_search", {"query": "q"})
    rating = next(e for e in got.evidence if 4.7 in e.numbers)
    fact = {"metric": rating.metric, "entity": rating.entity, "candidate_id": rating.candidate_id,
            "set_id": rating.set_id, "value": 4.7, "evidence_id": rating.id}
    h = Harness(store, shadow=True)
    h.tools.answers["search"] = got
    plan = [[ToolCall("c1", "search", {}), Done()], [reply("Rating 4.7", [fact]), Done()]]
    h.model.default = lambda ids: plan.pop(0)
    h.typed("q", 1)
    h.at(1000).pump()
    assert [o.text for o in h.mouth.orders] == ["Rating 4.7"]


@pytest.mark.parametrize("kind", ["invented", "mixed", "compare", "superseded"])
def test_offer_proof_keeps_independent_reads_and_only_the_latest_revision(store, monkeypatch, kind):
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    from nucleo.conversation_host import boot
    from search.result import Candidate
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    a = Candidate("A", "https://a.example", subtitle="400 EUR", rating="4.7")
    b = Candidate("B", "https://b.example", price="510 EUR")
    rows = [a]
    tools = tools_read.ReadTools(find=lambda *a, **k: SearchResult("q", candidates=rows, answer="18 units"))
    first = _call(tools, "web_search", {"query": "q"})
    assert any(18 in e.numbers for e in first.evidence)
    price = first.data["candidates"][0]["fact"]
    rating = next(e for e in first.evidence if 4.7 in e.numbers)
    rows[:] = [b if kind != "superseded" else Candidate("A", a.url, price="510 EUR")]
    second = _call(tools, "web_search", {"query": "q"})
    fresh = second.data["candidates"][0]["fact"]
    h = Harness(store, shadow=True)
    h.conv.figures = boot.readers()["figures"]
    h.tools.answers.update(search=first, market_data=second)
    plan = [[ToolCall("c1", "search", {}), Done()], [ToolCall("c2", "market_data", {}), Done()]]
    cites = {"invented": [], "mixed": [price, {**price, "metric": rating.metric, "unit": "", "value": 4.7,
             "evidence_id": rating.id}], "compare": [price, fresh], "superseded": [price]}[kind]
    if kind == "superseded":
        plan.append([reply("ready"), Done()])
    plan.extend([[reply("B 509 EUR", cites), Done()]] * 2)
    h.model.default = lambda ids: plan.pop(0)
    h.typed("q", 1)
    h.at(1000).pump()
    if kind == "superseded":
        h.typed("q2", 2300)
        h.at(3300).pump()
    text = " ".join(o.text for o in h.mouth.orders)
    assert "failed:" not in text and "509" not in text
    if kind == "compare":
        assert "400 EUR" in text and "510 EUR" in text
    elif kind == "mixed":
        assert "400 EUR" in text and "4.7" in text
    else:
        assert "400 EUR" not in text


@pytest.mark.parametrize("answer,text,allowed", [
    ("18 units", "18 units", True), ("18 units", "B costs 18 EUR", False), ("18 units", "600 00 00 01", True),
    ("B cuesta 509", "B cuesta 509", False), ("B cuesta 400", "B cuesta 400", False), ("B costs 400 and 18 units", "B costs 400 and 18 units", False)])
def test_offer_units_do_not_prove_a_price(store, monkeypatch, answer, text, allowed):
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    from search.result import Candidate
    from nucleo.conversation_host import boot
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    got = _call(tools_read.ReadTools(find=lambda *a, **k: SearchResult("q", answer=answer, candidates=[
        Candidate("A", price="400 EUR", phone="600 00 00 01"), Candidate("B", price="510 EUR")])), "web_search", {"query": "q"})
    h = Harness(store, shadow=True)
    h.conv.figures = boot.readers()["figures"]
    h.tools.answers["search"] = got
    plan = [[ToolCall("c1", "search", {}), Done()]] + [[reply(text), Done()]] * 2
    h.model.default = lambda ids: plan.pop(0)
    h.typed("q", 1)
    h.at(1000).pump()
    assert [o.text for o in h.mouth.orders] == ([text] if allowed else [])


@pytest.mark.parametrize("a_price,b_price,expected", [
    ("400", "510", 510), ("1.299,99", "1.499,99", 1499.99), ("1,299.99", "1,499.99", 1499.99)])
def test_unitless_prices_still_require_the_right_offer(store, monkeypatch, a_price, b_price, expected):
    from conversation.manager import claims
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    from search.result import Candidate
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    got = _call(tools_read.ReadTools(find=lambda *a, **k: SearchResult("q", candidates=[
        Candidate("A", price=a_price), Candidate("B", price=b_price)], answer=f"{a_price} units")), "web_search", {"query": "q"})
    h = Harness(store, shadow=True)
    h.tools.answers["search"] = got
    b = got.data["candidates"][1].get("fact", {})
    plan = [[ToolCall("c1", "search", {}), Done()], [reply(f"B costs {a_price}"), Done()], [reply("B", [b]), Done()]]
    h.model.default = lambda ids: plan.pop(0)
    h.typed("q", 1)
    h.at(1000).pump()
    assert not plan and b["unit"] == "" and not got.data["plain_answer"]
    assert [o.text for o in h.mouth.orders] == [f"B · {expected} · {b['period']}"]
    proof = {e.id: e for e in got.evidence}
    for wrong in ({"unit": "EUR"}, {"value": expected - 1}):
        assert claims.check([claims.Claim.from_args({**b, **wrong})], proof)


def test_a_preview_cannot_supply_numeric_evidence_on_read_or_detail(monkeypatch):
    import search
    from search import web
    from nucleo.conversation_host import tools_read

    rows = [{"title": "Monitor", "snippet": "€400 " + "x" * 160 + " €510"},
            {"title": "Display €600", "snippet": "x" * 165 + " €700"}]
    monkeypatch.setattr(web, "search", lambda *a, **k: {"results": rows})
    monkeypatch.setattr("observability.evidence.exchange", lambda *a, **k: None)
    result = search.find("monitor", route="inline_fact")
    assert all(len(r["subtitle"]) == 160 for r in result.to_dict()["candidates"])
    history = {}
    read = tools_read._search({"query": "monitor"}, lambda *a, **k: result, history)
    assert len(history) == 2
    assert not read.evidence
    for ref in history:
        detail = tools_read._search({"candidate_id": ref}, None, history)
        assert not detail.evidence


def test_exact_offer_survives_detail_storage_claim_and_speech(store, monkeypatch):
    from conversation.manager import claims
    from conversation.testing.scripted_model import reply
    from conversation.types import Evidence
    from nucleo.conversation_host.words import PackWords
    from search.result import Candidate
    from tests.conversation.unit.convkit import Harness

    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    monkeypatch.setattr("i18n.spoken_lang.language_of", lambda near: "en")
    candidates = [Candidate("A", price="3 EUR"),
                  Candidate("B", price="9.007.199.254.740.993,010 EUR", source_code="es")]
    got = _call(tools_read.ReadTools(find=lambda *a, **k: SearchResult("q", candidates=candidates)),
                "web_search", {"query": "q"})
    a, b = got.data["candidates"]
    fact = b["fact"]
    assert b["position"] == 2 and fact["value"] == "9007199254740993.010"
    ev = Evidence.from_json(got.evidence[1].to_json())
    assert ev.value == fact["value"] and not claims.mismatch(claims.Claim.from_args(fact), ev)
    for wrong in ({"value": "9007199254740993.011"}, {"value": 9007199254740992},
                  {"candidate_id": a["candidate_id"]}, {"unit": "USD"}):
        assert claims.mismatch(claims.Claim.from_args({**fact, **wrong}), ev)
    h = Harness(store, shadow=True)
    h.conv.words = PackWords()
    h.tools.answers["search"] = got
    plan = [[ToolCall("c1", "search", {}), Done()], [reply("B", [fact]), Done()]]
    h.model.default = lambda ids: plan.pop(0)
    h.typed("Second one", 1)
    h.at(1000).pump()
    assert [o.text for o in h.mouth.orders] == [f"B · 9007199254740993.010 euros · {ev.period}"]


def test_old_offer_numbers_still_match_exact_decimal_claims():
    from conversation.manager import claims
    from conversation.types import Evidence

    ev = Evidence("e", "search", metric="price", value=12.5, candidate_id="c", set_id="s")
    fact = {"metric": "price", "candidate_id": "c", "set_id": "s", "evidence_id": "e"}
    for value in (12.5, "12.50"):
        assert not claims.mismatch(claims.Claim.from_args({**fact, "value": value}), ev)
    for value in (True, "12.5000000000000001", "invalid"):
        assert claims.mismatch(claims.Claim.from_args({**fact, "value": value}), ev) == "value"


def test_the_task_controls_have_their_own_guide_in_both_languages(monkeypatch):
    from i18n import langs, packs
    from nucleo.self import about
    guide = about.entry("tasks")
    assert {"tool:task_priority", "tool:task_move", "tool:task_pause"} <= set(guide["covers"])
    assert guide["id"] == "tasks"
    for code in packs.PRESET:
        monkeypatch.setattr(langs, "current_language", lambda: langs.LANGUAGES[code])
        result = _call(tools_read.ReadTools(), "about_self", {"topic": "tasks"})
        assert result.status == "ok" and result.data["topic"] == "tasks"
        assert result.data["card"] == packs.preset("self", code)["topics"]["tasks"]
        assert packs.preset("ui", code)["chat.tabTasks"] in result.data["card"]["button"]
