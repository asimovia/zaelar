"""The Route's first stage, FlashBrain.Shortcut: a verbatim utterance is the SAME declared call the model would make.

  · every row of every shipped pack names a declared act, with arguments its schema allows and — a widget's act —
    one its manifest declares FAST with its `fills` present (checked here, at load);
  · a phrase holding a negator, or made only of the conversation's stop words, is never a row (it would shadow the
    model's stop): «para», «stop», the packs' `stop_keyterms`;
  · an ambiguous word maps to the reversible act: «para el temporizador» / «stop the timer» PAUSE it;
  · it runs only on the screen it is for: the widget it acts on is open, and his rule does not hold it;
  · the manager runs the hit through its gateway (an effect reserved on his entries, at the host's door) and ends
    the run with origin `shortcut`, no model; an act that is not `ok`, and a miss, go to the model unchanged.
"""
from __future__ import annotations

import pytest

from conversation.ports import Done, ToolCall, ToolResult
from nucleo.conversation_host import shortcut

CODES = ("es", "en")


@pytest.mark.parametrize("code", CODES)
def test_every_row_of_the_pack_is_a_declared_fast_call(code):
    rows = shortcut.rows(shortcut.pack(code))
    assert len(rows) > 100                                   # the pack is read, not silently empty
    bad = {p: why for p, r in rows.items() if (why := shortcut.problem(r["tool"], r["args"]))}
    assert not bad, bad


def test_a_call_its_manifest_does_not_make_fast_is_never_a_row():
    assert "not direct" in shortcut.problem("widget_action", {"widget": "agenda", "action": "clear_all"})
    assert "not direct" in shortcut.problem("widget_action", {"widget": "agenda", "action": "invite"})
    assert "fills" in shortcut.problem("widget_action", {"widget": "timer", "action": "set_timer"})
    assert shortcut.problem("widget_action", {"widget": "timer", "action": "set_timer", "payload": {"seconds": 60}}) == ""
    assert "declares no" in shortcut.problem("widget_action", {"widget": "timer", "action": "w9"})
    assert "not a declared" in shortcut.problem("start_task", {"request": "w1"})
    assert "not a declared" in shortcut.problem("send_message", {"to": "w2", "text": "w3"})


@pytest.mark.parametrize("code", CODES)
def test_a_bare_stop_or_a_negated_phrase_is_never_a_row(code):
    from i18n import langs
    tree = shortcut.pack(code)
    rows = shortcut.rows(tree)
    stops = list(tree["bare_stops"]) + list(langs.spec(code).stop_keyterms)
    for s in stops:
        assert shortcut.normalize(s) not in rows, s
        assert shortcut.normalize(f"{s} {s}") not in rows, s
    for p in rows:
        assert not shortcut.refused(p, tree), p
    planted = dict(tree, calls=[{"says": [tree["bare_stops"][0], f"{tree['negators'][0]} w4 w5"],
                                 "tool": "arrange_canvas", "args": {}}], grids=[])
    assert shortcut.rows(planted) == {}


def test_an_ambiguous_stop_of_the_timer_is_the_reversible_act():
    es, en = shortcut.rows(shortcut.pack("es")), shortcut.rows(shortcut.pack("en"))
    pause = {"tool": "widget_action", "args": {"widget": "timer", "action": "pause"}}
    reset = {"tool": "widget_action", "args": {"widget": "timer", "action": "remove_timer"}}
    assert es["para el temporizador"] == pause and en["stop the timer"] == pause
    assert es["quita el temporizador"] == reset and en["cancel the timer"] == reset
    assert es["cierra el temporizador"]["tool"] == "close_widget"           # closing the card is its own words


def _screen(monkeypatch, open_ids, mode="fast"):
    from nucleo.acts import frontend
    from nucleo.conversation_host import acts
    monkeypatch.setattr(acts, "_open", lambda: list(open_ids))
    monkeypatch.setattr(frontend, "action_mode_now", lambda *a, **k: mode)
    monkeypatch.setattr("i18n.langs.current_code", lambda: "es")
    emitted = []
    monkeypatch.setattr("voice.observer.emit", lambda kind, label, **kw: emitted.append((kind, kw.get("extra"))))
    return emitted


def test_it_runs_only_on_the_screen_it_is_for(monkeypatch):
    _screen(monkeypatch, ["agenda"])
    assert shortcut.call("Para el temporizador.") is None                  # the timer is not on screen: the model
    assert shortcut.call("cierra el temporizador") is None
    assert shortcut.call("abre el temporizador").name == "show_widget"     # opening one needs no screen
    emitted = _screen(monkeypatch, ["timer"])
    got = shortcut.call("¡Para el temporizador!")
    assert got.name == "widget_action" and got.args == {"widget": "timer", "action": "pause"}
    assert emitted and emitted[0][0] == "shortcut" and emitted[0][1]["origin"] == "shortcut"
    _screen(monkeypatch, ["timer"], mode="confirm")                        # his rule holds it now: the model
    assert shortcut.call("para el temporizador") is None
    _screen(monkeypatch, [])
    assert shortcut.call("ponlo en pantalla completa") is None             # «it» with nothing open
    assert shortcut.call("w6 w7") is None


class _Route:
    def __init__(self, call):
        self.call, self.asked = call, []

    async def take(self, account, text):
        return None

    async def shortcut(self, account, text):
        self.asked.append(text)
        return self.call


def _harness(store, call, answer=None):
    from tests.conversation.unit.convkit import Harness
    from conversation.testing.scripted_model import reply
    h = Harness(store, grace=False)
    h.conv.route = _Route(call)
    if answer is not None:
        h.tools.answers["task.start"] = answer
    h.model.default = lambda ids: [reply("w8"), Done()]
    h.typed("w0", 100)
    h.at(1000).pump()
    return h


def test_a_hit_runs_through_the_gateway_and_no_model_answers(store):
    h = _harness(store, ToolCall("s1", "task.start", {"w": "w1"}))
    assert not h.model.calls
    assert [(n, a) for n, a, _e in h.tools.calls] == [("task.start", {"w": "w1"})]
    assert h.tools.calls[0][2]                                            # an effect reserved by the gateway
    assert any(lab == "claimed" for k, lab, p in h.tel.events if k == "conv_effect")
    cmds = [p.get("command") for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]
    assert "shortcut" in cmds
    ended = [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "ended"]
    assert ended and ended[-1]["outcome"] == "no_reply" and ended[-1]["reason"] == "shortcut"


def test_its_own_line_is_said(store):
    h = _harness(store, ToolCall("s1", "task.start", {}), ToolResult("ok", {"say": "w5"}))
    assert not h.model.calls and any("w5" in str(getattr(o, "text", "")) for o in h.mouth.orders)


@pytest.mark.parametrize("answer", [ToolResult("rejected", {"reason": "w2"}), ToolResult("failed", {"reason": "w3"})])
def test_an_act_that_is_not_ok_goes_to_the_model(store, answer):
    h = _harness(store, ToolCall("s1", "task.start", {}), answer)
    assert h.model.calls                                                  # the model answers, as without it
    cmds = [p.get("command") for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]
    assert "shortcut_missed" in cmds and "shortcut" not in cmds


@pytest.mark.parametrize("done", ["unmet", "started", "unverifiable"])
def test_an_act_whose_effect_is_not_read_back_never_speaks_its_line_the_model_does(store, done):
    """«sube el volumen» with `done: unmet` said «Subo el volumen de mi voz.» (the F-A live pass, 2026-11-25)."""
    h = _harness(store, ToolCall("s1", "task.start", {}), ToolResult("ok", {"say": "w5", "done": done}))
    assert h.model.calls and not any("w5" in str(getattr(o, "text", "")) for o in h.mouth.orders)
    cmds = [p.get("command") for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]
    assert "shortcut_unmet" in cmds and "shortcut" not in cmds
    from conversation.store.memory import MemoryStore
    h = _harness(MemoryStore(), ToolCall("s1", "task.start", {}), ToolResult("ok", {"say": "w6", "done": "met"}))
    assert not h.model.calls and any("w6" in str(getattr(o, "text", "")) for o in h.mouth.orders)


def test_the_models_repeat_of_an_unmet_shortcut_reads_its_verdict_and_sends_nothing_again(store):
    """«sube el volumen» with `done: unmet`: the model is the one to tell, and its call of that same act is the same
    gateway row — never resent — whose answer carries what the effect was read back as."""
    from tests.conversation.unit.convkit import Harness
    from conversation.testing.scripted_model import reply
    from conversation.config import Config          # the host hands its verdicts over (`Config.verdicts`, F-A)
    h = Harness(store, grace=False, config=Config(verdicts=("met", "started", "unmet", "unverifiable")))
    h.conv.route = _Route(ToolCall("s1", "task.start", {"w": "w1"}))
    h.tools.answers["task.start"] = ToolResult("ok", {"say": "w5", "done": "unmet", "why": "w_not_read_back"})
    h.model.default = lambda ids: ([ToolCall("c1", "task.start", {"w": "w1"}), Done()] if len(h.model.calls) == 1
                                   else [reply("w_said by the model"), Done()])
    h.typed("w0", 100)
    h.settle(3000)
    assert len(h.tools.calls) == 1                                        # sent once, by the shortcut
    seen = [res.data for call in h.model.calls for c, res in call.prompt.steps if c.name == "task.start"]
    assert seen and seen[-1]["done"] == "unmet" and seen[-1]["why"] == "w_not_read_back" and seen[-1]["repeat"]
    assert [o.text for o in h.mouth.orders] == ["w_said by the model"]


def test_the_model_answers_an_unmet_shortcut_with_its_receipt_in_front_without_asking_for_it(store):
    """The model need not call the act again to know it ran and was not read back: the first request carries it."""
    h = _harness(store, ToolCall("s1", "task.start", {"w": "w1"}), ToolResult("ok", {"say": "w5", "done": "unmet"}))
    first = h.model.calls[0].prompt.steps
    assert [(c.name, res.data.get("done")) for c, res in first] == [("task.start", "unmet")]
    assert len(h.tools.calls) == 1 and not any("w5" in str(getattr(o, "text", "")) for o in h.mouth.orders)


def test_a_miss_goes_to_the_model(store):
    h = _harness(store, None)
    assert h.conv.route.asked == ["w0"] and h.model.calls and not h.tools.calls


def test_a_shortcut_close_of_a_running_countdown_goes_to_the_model(store, monkeypatch):
    """The Auditor's F2 inside the pack: «cierra el temporizador» is a grid row `close_widget(timer)`; with the
    countdown running the real canvas door answers `live_work`, so the hit ends `shortcut_missed` and the model
    answers — a row never hides a running countdown."""
    from nucleo.conversation_host import acts
    from widgets import producers, state_render
    monkeypatch.setattr(acts, "_open", lambda: ["timer"])
    monkeypatch.setattr(producers, "all_specs", lambda: {})
    monkeypatch.setattr(state_render, "stops_now", lambda app: [("timer", "pause", "phase=running")]
                        if app == "timer" else [])
    applied = []
    monkeypatch.setattr("nucleo.acts.canvas.apply", lambda *a, **k: applied.append(a) or True)
    monkeypatch.setattr("i18n.langs.current_code", lambda: "es")
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: None)
    hit = shortcut.call("cierra el temporizador")
    assert hit is not None and hit.name == "close_widget"
    from tests.conversation.unit.convkit import Harness
    h = Harness(store, grace=False)
    h.conv.route, h.conv.tools = _Route(hit), acts.HostTools()
    h.conv.gw.specs = lambda: {t.name: t for t in acts.catalog()}
    from conversation.testing.scripted_model import reply
    h.model.default = lambda ids: [reply("w8"), Done()]
    h.typed("cierra el temporizador", 100)
    h.at(1000).pump()
    cmds = [(p.get("command"), p.get("status")) for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]
    assert ("shortcut_missed", "failed") in cmds and h.model.calls and applied == []


@pytest.mark.parametrize("code,phrase", [("es", "abre el mapa"), ("en", "show me the map")])
def test_opening_a_widget_can_also_name_a_view_in_front(monkeypatch, code, phrase):
    from tests.on_screen import show
    from widgets import runtime

    cards = ["agenda", "w_new::one"]
    emitted = _screen(monkeypatch, cards)
    monkeypatch.setattr("i18n.langs.current_code", lambda: code)
    get = runtime.get
    manifest = {"state": {"report": {"screen": {"type": "enum:home|map|timer"}}}}
    monkeypatch.setattr(runtime, "get", lambda w: manifest if w == "w_new" else get(w))
    show("desktop:t", cards, full=cards[1])
    assert shortcut.call(phrase) is None and not emitted
    assert not shortcut.ready("show_widget", {"widget": "timer"}, cards)
    assert shortcut.ready("show_widget", {"widget": "agenda"}, cards)
    show("desktop:t", cards)
    assert shortcut.call(phrase).args == {"widget": "map"}


@pytest.mark.parametrize("done", ["met", None])
def test_a_silent_action_is_history_on_the_next_turn(store, done):
    receipt = {"act_class": "go", **({"done": done} if done else {})}
    h = _harness(store, ToolCall("s1", "task.start", {}), ToolResult("ok", receipt))
    assert not h.model.calls
    h.conv.route = _Route(None)
    h.typed("w_next", 2000)
    h.at(3000).pump()
    turns = h.model.calls[-1].prompt.conversation
    assert any(t.role == "user" and "[handled earlier without a reply] «w0»" in t.text for t in turns)
    assert not any(t.role == "agent" for t in turns)
    assert len(h.tools.calls) == 1
