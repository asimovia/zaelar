"""The Shortcut's learned feed: a phrase the model resolved into the SAME declared fast call, met, becomes a row of the
ONE table (`shortcut.py`, written by `shortcut_learn.py`) for that account and language — never a second table, never an executor of its own.

  · a whole utterance whose run answered him with ONE declared act, met, no read and no refusal before it, is a
    candidate; on its `PROMOTE`-th identical resolution it is a row, and the next time it runs with no model call;
  · a learned row is reproducible from the phrase alone: every argument an enum value, an action name, or a widget
    whose DECLARED name or alias is in the phrase — a free value (a payload, a name, a time) is never learned, and a
    widget the phrase does not name is never learned either;
  · the same phrase resolved to a different call is disqualified for good; a negated phrase or a bare stop never
    learns; a shipped row always wins over a learned one;
  · words that may ANSWER us never learn: a run after a reply that offered (`offers`) or that was shown our line as a
    question (`route.asked_once`) is no candidate — the facts the engine holds, never his words;
  · while a phrase is counting, ANY other resolution of it (another call, an ungrounded one, a read first, no act, an
    unmet act) disqualifies it; an active row is left alone (a row not ready goes to the model legitimately);
  · a learned hit that misses, or whose next turn OF THE SAME ACCOUNT acts differently on its target, retires its row;
  · each language learns its own rows; every learn, hit, retire and disqualify leaves one `shortcut` event.
"""
from __future__ import annotations

import pytest

from conversation.ports import Done, ToolCall
from nucleo.conversation_host import shortcut, shortcut_learn

ACCT = "a1"


@pytest.fixture
def world(monkeypatch):
    """The store door (`memory.api.kv_*`) on a dict, the screen with the agenda open, the observer into a list."""
    from nucleo.acts import frontend
    from nucleo.conversation_host import acts
    kv: dict = {}
    monkeypatch.setattr("memory.api.kv_get", lambda k, default=None: kv.get(k, default))
    monkeypatch.setattr("memory.api.kv_set", lambda k, v: kv.__setitem__(k, v))
    monkeypatch.setattr(acts, "_open", lambda: ["agenda", "timer"])
    monkeypatch.setattr(frontend, "action_mode_now", lambda *a, **k: "fast")
    lang = {"code": "es"}
    monkeypatch.setattr("i18n.langs.current_code", lambda: lang["code"])
    said: list = []
    monkeypatch.setattr("voice.observer.emit", lambda kind, label, **kw: said.append((kind, (kw.get("extra") or {}))))
    from nucleo.conversation_host import route
    route.reset()
    shortcut.forget()
    yield {"kv": kv, "lang": lang, "said": said}
    shortcut.forget()
    route.reset()


_n = {"run": 0}


def _run(text, tool, args, *, done="met", outcome="answered", read=False, refused=False, command=None, acct=ACCT,
         offers=False, asked=False, more=(), sole=True):
    """One run as the manager's telemetry tells it (the shapes the gateway emits: `claimed` args as text, `_shown`)."""
    from nucleo.conversation_host import route
    _n["run"] += 1
    run = f"run{_n['run']}"
    ev = [("conv_run", "input", {"refs": {"run": run}, "account": acct, "text": [text]})]
    if read:
        ev.append(("conv_effect", "read", {"refs": {"run": run}, "tool": "w_read"}))
    if refused:
        ev.append(("conv_effect", "refused", {"refs": {"run": run}, "tool": tool, "reason": "w_reason"}))
    if command:
        ev.append(("conv_run", "command", {"refs": {"run": run}, "command": command, "tool": tool}))
    for i, (t, a) in enumerate(([(tool, args)] if tool else []) + list(more)):
        eff = f"eff{_n['run']}_{i}"
        ev.append(("conv_effect", "claimed", {"refs": {"run": run, "effect": eff}, "tool": t,
                                              "args": {k: str(v)[:200] for k, v in a.items()}}))
        ev.append(("conv_effect", "receipt", {"refs": {"run": run, "effect": eff}, "state": "provider_accepted",
                                              "status": "ok", **({"done": done} if done else {})}))
    if outcome == "answered":
        ev.append(("conv_run", "command", {"refs": {"run": run}, "command": "reply", "offers": offers, "sole": sole, "work": "action"}))
    if asked:
        route._last_said["carrier"] = run              # OPEN showed this run our last line as a question
    ev.append(("conv_run", "ended", {"refs": {"run": run}, "account": acct, "outcome": outcome}))
    for k, lab, p in ev:
        shortcut_learn.listen(k, lab, p)


def _learned(said, what):
    return [e for k, e in said if k == shortcut.KIND and e.get("learned") == what]


SHOW_TIMER = ("show_widget", {"widget": "timer"})


def test_a_repeated_phrase_is_learned_and_then_runs_with_no_model_call(world, store):
    """The real manager, the real gateway: twice the model opens the timer for the same words, the third time the
    table does — and the model is never asked."""
    from tests.conversation.unit.convkit import Harness
    from conversation.testing.scripted_model import reply
    from nucleo.conversation_host import acts

    class Route:
        async def take(self, account, text):
            return None

        async def shortcut(self, account, text):
            return shortcut.call(text, ACCT)

    from conversation.ports import ToolResult
    from nucleo.conversation_host.words import PackWords
    from conversation.config import Config
    h = Harness(store, grace=False, config=Config(verdicts=("met",)))
    h.conv.words = PackWords()
    h.tools.answers["show_widget"] = ToolResult("ok", {"done": "met"})
    h.conv.route = Route()
    h.conv.gw.specs = lambda: {t.name: t for t in acts.catalog()}
    emit = h.tel.emit
    h.tel.emit = lambda k, lab, p: (emit(k, lab, p), shortcut_learn.listen(k, lab, {**p, "account": ACCT}))
    h.model.default = lambda ids: ([ToolCall(f"c{len(h.model.calls)}", *SHOW_TIMER), Done()]
                                   if len(h.model.calls) % 2 else [reply("w8", sole=True, work="action"), Done()])
    phrase = "Quiero ver el temporizador ahora"
    h.typed(phrase, 100)
    h.settle(3000)
    assert len(h.model.calls) == 2 and shortcut.call(phrase, ACCT) is None      # once is not a row
    h.typed(phrase, 5000)
    h.settle(3000)
    assert len(h.model.calls) == 4 and _learned(world["said"], "learn")
    h.typed(phrase, 10000)
    h.settle(3000)
    assert len(h.model.calls) == 4                                             # the table ran it: no model
    assert [n for n, _a, _e in h.tools.calls] == ["show_widget"] * 3
    hits = [e for k, e in world["said"] if k == shortcut.KIND and e.get("origin") == shortcut.KIND]
    assert hits and hits[-1]["source"] == shortcut.LEARNED


@pytest.mark.parametrize("tool,args", [
    ("widget_action", {"widget": "timer", "action": "set", "payload": {"seconds": 60}}),   # a number
    ("show_widget", {"widget": "agenda"}),                     # a widget the phrase does not name
    ("rename_yourself", {"name": "w1"}),                       # a free text
    ("widget_action", {"widget": "timer", "action": "start", "run_at": "w2"}),            # a time
    ("fullscreen_widget", {"mode": True}),                     # a non-string value is shown as text: never grounded
    ("show_widget", {"widget": {"id": "timer"}}),
])
def test_a_call_with_a_free_value_is_never_learned(world, tool, args):
    phrase = "pon el temporizador w3"
    for _ in range(4):
        _run(phrase, tool, args)
    assert shortcut.call(phrase, ACCT) is None and not _learned(world["said"], "learn")


def test_only_a_met_lone_act_of_an_answered_run_is_a_candidate(world):
    phrase = "quiero ver el temporizador ahora"
    for kw in ({"read": True}, {"refused": True}, {"done": "unmet"}, {"done": None}, {"outcome": "no_reply"}):
        for _ in range(3):
            _run(phrase, *SHOW_TIMER, **kw)
    assert shortcut.call(phrase, ACCT) is None


def test_a_phrase_resolved_two_ways_is_disqualified(world):
    phrase = "el temporizador y la agenda"
    _run(phrase, *SHOW_TIMER)
    _run(phrase, "show_widget", {"widget": "agenda"})
    for _ in range(3):
        _run(phrase, *SHOW_TIMER)
    assert shortcut.call(phrase, ACCT) is None
    assert len(_learned(world["said"], "disqualify")) == 1 and not _learned(world["said"], "learn")


def test_a_learned_row_never_beats_a_shipped_one(world):
    shipped = shortcut.index("es")["abre la agenda"]
    for _ in range(3):
        _run("abre la agenda", "close_widget", {"widget": "agenda"})
    assert shortcut.index("es", ACCT)["abre la agenda"] == shipped and not _learned(world["said"], "learn")
    world["kv"][shortcut.store_key(ACCT, "es")] = {"abre la agenda": {
        "tool": "close_widget", "args": {"widget": "agenda"}, "state": shortcut.ACTIVE, "seen": 9}}
    shortcut.forget()
    got = shortcut.call("abre la agenda", ACCT)
    assert got.name == "show_widget" and shortcut.index("es", ACCT)["abre la agenda"]["source"] == "shipped"


@pytest.mark.parametrize("phrase", ["no quiero ver el temporizador", "para", "para para"])
def test_a_negated_phrase_or_a_bare_stop_is_never_learned(world, phrase):
    for _ in range(4):
        _run(phrase, *SHOW_TIMER)
    assert shortcut.call(phrase, ACCT) is None and not _learned(world["said"], "learn")


def _learn(phrase, tool, args):
    for _ in range(shortcut_learn.PROMOTE):
        _run(phrase, tool, args)
    assert shortcut.call(phrase, ACCT) is not None


def test_an_undo_retires_the_row_for_good(world):
    phrase = "quiero ver el temporizador ahora"
    _learn(phrase, *SHOW_TIMER)
    _run(phrase, *SHOW_TIMER, command="shortcut", outcome="no_reply")          # the learned hit
    _run("w4", "close_widget", {"widget": "timer"})                            # his next turn undoes it
    assert shortcut.call(phrase, ACCT) is None and len(_learned(world["said"], "retire")) == 1
    for _ in range(3):
        _run(phrase, *SHOW_TIMER)
    assert shortcut.call(phrase, ACCT) is None                                 # never learned again


def test_the_same_act_again_or_another_target_keeps_the_row(world):
    phrase = "quiero ver el temporizador ahora"
    _learn(phrase, *SHOW_TIMER)
    _run(phrase, *SHOW_TIMER, command="shortcut", outcome="no_reply")
    _run("w5", "show_widget", {"widget": "agenda"})                            # another card: not a correction
    assert shortcut.call(phrase, ACCT) is not None and not _learned(world["said"], "retire")


@pytest.mark.parametrize("miss", ["shortcut_missed", "shortcut_unmet"])
def test_a_learned_hit_that_misses_retires_its_row(world, miss):
    phrase = "quiero ver el temporizador ahora"
    _learn(phrase, *SHOW_TIMER)
    _run(phrase, *SHOW_TIMER, command=miss)
    assert shortcut.call(phrase, ACCT) is None and _learned(world["said"], "retire")


def test_a_second_language_learns_its_own_rows_another_widget(world):
    """The variant beyond the recorded case: English, the calendar (its declared name in English), a widget act."""
    world["lang"]["code"] = "en"
    _learn("i want to see my calendar right now", "show_widget", {"widget": "agenda"})
    _learn("give the timer a break", "widget_action", {"widget": "timer", "action": "pause"})
    got = shortcut.call("I want to see my calendar, right now!", ACCT)
    assert got.name == "show_widget" and got.args == {"widget": "agenda"}
    assert shortcut.call("give the timer a break", ACCT).args == {"widget": "timer", "action": "pause"}
    world["lang"]["code"] = "es"
    assert shortcut.call("i want to see my calendar right now", ACCT) is None
    world["lang"]["code"] = "en"
    assert shortcut.call("i want to see my calendar right now", "a2") is None   # and each account its own


def test_a_phrase_that_answers_us_never_learns(world):
    """«vale, hazlo» after our offer or our question, resolved twice to the same argument-free act, is not learned —
    by the facts the engine holds (the previous reply's `offers`, OPEN showing our question), never his words; the
    same act ordered by a phrase that stands alone is."""
    for _ in range(3):
        _run("w1", None, {}, offers=True)                                      # our reply offered something
        _run("vale hazlo", "arrange_canvas", {})
    for _ in range(3):
        _run("venga", "arrange_canvas", {}, asked=True)                        # our last line asked him
    assert shortcut.call("vale hazlo", ACCT) is None and shortcut.call("venga", ACCT) is None
    assert not _learned(world["said"], "learn")
    _run("w2", None, {})                                                        # a reply that offered nothing
    _learn("pon orden en la pantalla", "arrange_canvas", {})


@pytest.mark.parametrize("other", [
    dict(tool="show_widget", args={"widget": "agenda"}),                       # another call, not even grounded
    dict(tool="close_widget", args={"widget": "timer"}),                       # another grounded call
    dict(tool="show_widget", args={"widget": "timer"}, read=True),             # the same call after a read
    dict(tool=None, args={}),                                                   # no act at all
    dict(tool="show_widget", args={"widget": "timer"}, done="unmet"),          # the same act, not met
    dict(tool="show_widget", args={"widget": "timer"}, more=[("arrange_canvas", {})]),   # several acts
])
def test_any_other_resolution_of_a_counting_phrase_disqualifies_it(world, other):
    phrase = "quiero ver el temporizador ahora"
    _run(phrase, *SHOW_TIMER)
    _run(phrase, other.pop("tool"), other.pop("args"), **other)
    for _ in range(3):
        _run(phrase, *SHOW_TIMER)
    assert shortcut.call(phrase, ACCT) is None and _learned(world["said"], "disqualify")


def test_an_active_row_is_left_alone_by_the_models_other_resolutions(world):
    phrase = "quiero ver el temporizador ahora"
    _learn(phrase, *SHOW_TIMER)
    _run(phrase, "close_widget", {"widget": "timer"})                          # not ready, say: the model's, legitimately
    assert shortcut.call(phrase, ACCT) is not None and not _learned(world["said"], "disqualify")


def test_only_the_same_accounts_next_run_corrects_a_learned_hit(world):
    phrase = "quiero ver el temporizador ahora"
    _learn(phrase, *SHOW_TIMER)
    _run(phrase, *SHOW_TIMER, command="shortcut", outcome="no_reply")
    _run("w6", "close_widget", {"widget": "timer"}, acct="a2")                  # another account: not his correction
    assert shortcut.call(phrase, ACCT) is not None
    _run("w7", "close_widget", {"widget": "timer"})
    assert shortcut.call(phrase, ACCT) is None and _learned(world["said"], "retire")


@pytest.mark.parametrize("sole", [None, False, "true", 1])
@pytest.mark.parametrize("phrase,call", [
    ("abre el temporizador y ordena la pantalla", SHOW_TIMER),
    ("pause the timer and close its window", ("widget_action", {"widget": "timer", "action": "pause"})),
])
def test_one_receipt_does_not_cover_a_compound_request(world, phrase, call, sole):
    for _ in range(3):
        _run(phrase, *call, sole=sole)
    assert shortcut.call(phrase, ACCT) is None
    assert not _learned(world["said"], "learn")


@pytest.mark.parametrize("state", [shortcut.ACTIVE, shortcut_learn.COUNTING])
def test_only_fresh_complete_observations_can_activate_an_old_mapping(world, state):
    phrase = "quiero ver el temporizador ahora"
    world["kv"][shortcut.store_key(ACCT, "es")] = {phrase: {
        "tool": "show_widget", "args": {"widget": "timer"}, "state": state, "seen": 1}}
    shortcut.forget()
    assert shortcut.call(phrase, ACCT) is None
    _run(phrase, *SHOW_TIMER)
    assert shortcut.call(phrase, ACCT) is None
    _run(phrase, *SHOW_TIMER)
    shortcut.forget()
    assert shortcut.call(phrase, ACCT).name == "show_widget"


def test_missing_scope_breaks_the_chain_of_complete_observations(world):
    phrase = "quiero ver el temporizador ahora"
    _run(phrase, *SHOW_TIMER)
    _run(phrase, *SHOW_TIMER, sole=None)
    _run(phrase, *SHOW_TIMER)
    assert shortcut.call(phrase, ACCT) is None
    assert _learned(world["said"], "disqualify")
